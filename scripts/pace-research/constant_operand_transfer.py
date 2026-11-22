"""Replay the bounded stock RV32IM constant-operand MUL transfer audit."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
import lzma
import os
from pathlib import Path
import struct

from constant_operand_sites import discover, from_flat
from invariant_multiply import MEMSET_SHA, guard_entry
from tracing import COMMIT, REGISTER_VALUE

ROOT = Path(__file__).resolve().parents[2]
SOFTWARE = "results/cpu-node-pace/software/"
INPUTS = SOFTWARE + "constant-operand-stock-inputs.json.xz"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(actual, expected, context):
    if actual != expected:
        raise ValueError(f"{context}: expected {expected!r}, got {actual!r}")


def receipt_field(receipt, keys):
    field = receipt
    for key in keys:
        field = field[key]
    return field


def pc_counts(data):
    return Counter(pc for (pc,) in struct.iter_unpack("<I", data))


def elf_text(elf):
    """Read the linked executable section and entry symbols from an RV32 ELF."""
    if elf[:7] != b"\x7fELF\x01\x01\x01":
        raise ValueError("Expected a little-endian ELF32 executable")
    kind, machine, version, entry, _, shoff, flags, _, _, _, shsize, shnum, names = (
        struct.unpack_from("<HHIIIIIHHHHHH", elf, 16)
    )
    if (kind, machine, version, shsize) != (2, 243, 1, 40) or flags & 1:
        raise ValueError("Expected linked RISC-V executable without compressed instructions")
    sections = [struct.unpack_from("<10I", elf, shoff + i * shsize) for i in range(shnum)]

    def contents(section):
        offset, size = section[4:6]
        data = elf[offset:offset + size]
        check(len(data), size, "ELF section size")
        return data

    def string(table, offset):
        return table[offset:table.index(0, offset)]

    text_index, = (i for i, section in enumerate(sections) if section[2] & 4)
    text = sections[text_index]
    check(string(contents(sections[names]), text[0]), b".text", "ELF executable section")
    check(text[1:3], (1, 6), "ELF executable section attributes")
    start, size = text[3], text[5]
    if not start <= entry < start + size:
        raise ValueError("ELF entry is outside the stock executable section")
    entries = {entry}
    memset = None
    symtab, = (section for section in sections if section[1] == 2)
    check(symtab[9], 16, "ELF symbol table entry size")
    strings = contents(sections[symtab[6]])
    for index, address, length, info, _, section in struct.iter_unpack("<IIIBBH", contents(symtab)):
        if section != text_index:
            continue
        name = string(strings, index)
        if (info & 15 == 2 or name == b"crashed") and start <= address < start + size:
            entries.add(address)
        if name == b"memset":
            memset = [address, length]
    return {"base": start, "size": size, "offset": 0}, contents(text), sorted(entries), memset


def memset_targets(source, image, words):
    """Reuse the existing proof only for the identical linked memset body."""
    if "memset" not in source:
        return {}
    start, size = source["memset"]
    end = start + size
    text = source["text"]
    offset = start - text["base"] + text["offset"]
    if (digest(image[offset:offset + size]) != MEMSET_SHA
            or any(start < pc < end for pc in source["elf_function_and_entry_pcs"])):
        return {}
    targets = {start + 0x54: range(start + 0x58, start + 0x98, 4),
               start + 0xC0: range(start + 0x58, start + 0x94, 4)}
    try:
        guard_entry(words, start, end, targets)
    except ValueError:
        return {}
    return targets


def commit_counts(path, words):
    """Reduce a stock Spike log to its exact ROI histogram, checking its words."""
    counts = Counter()
    markers = []
    raw_digest = hashlib.sha256()
    with path.open("rb") as stream:
        for line in stream:
            raw_digest.update(line)
            line = line.decode("ascii")
            match = COMMIT.match(line)
            if match is None or line.split(":", 1)[0].split() != ["core", "0"]:
                raise ValueError("Expected only hart-zero Spike commits")
            address, raw, writes = match.groups()
            pc, word = int(address, 16), int(raw, 16)
            if word & 0xFFFFF07F == 0xC0202073:
                check(words.get(pc), word, f"Spike marker instruction {pc:#x}")
                rd = (word >> 7) & 31
                values = {int(reg): int(value, 16) for reg, value in REGISTER_VALUE.findall(writes)}
                markers.append(values[rd])
            elif len(markers) == 1:
                if words.get(pc) != word:
                    raise ValueError(f"Spike ROI instruction {pc:#x} disagrees with the frozen firmware")
                counts[pc] += 1
    if len(markers) != 2:
        raise ValueError("Expected two stock instret markers")
    check((markers[1] - markers[0]) % 2**32, sum(counts.values()) + 1, "Spike instret delta")
    return raw_digest.hexdigest(), markers, dict(sorted(counts.items()))


def audit(inputs, binary_sha, verify_commit=None):
    results = []
    for name, source in inputs["programs"].items():
        receipt_path = ROOT / source["receipt"]
        receipt_bytes = receipt_path.read_bytes()
        receipt = json.loads(receipt_bytes)
        image = bytes.fromhex(source["flat_image"])
        image_digest = digest(image)
        check(image_digest, receipt_field(receipt, source["image_key"]), f"{name} flat firmware")
        elf = bytes.fromhex(source["linked_elf"])
        elf_digest = digest(elf)
        check(elf_digest, source["elf_sha256"], f"{name} frozen ELF")
        elf_receipt = None
        if "elf_key" in source:
            elf_receipt = source.get("elf_receipt", source["receipt"])
            elf_record = json.loads((ROOT / elf_receipt).read_text())
            check(elf_digest, receipt_field(elf_record, source["elf_key"]), f"{name} linked ELF")
        text = source["text"]
        decoded_text, elf_code, entries, memset = elf_text(elf)
        check(decoded_text, text, f"{name} ELF executable section")
        check(entries, source["elf_function_and_entry_pcs"], f"{name} ELF entry points")
        check(memset, source.get("memset"), f"{name} ELF memset symbol")
        if elf_code != image[text["offset"]:text["offset"] + text["size"]]:
            raise ValueError(f"{name}: linked ELF text disagrees with the hash-matched flat firmware")
        words = from_flat(elf_code, text["base"], text["size"])
        indirect = memset_targets(source, image, words)
        discovery = discover(words, entry_points=source["elf_function_and_entry_pcs"],
                             indirect_targets=indirect)
        trace = source.get("trace")
        counts = None
        trace_evidence = None
        if trace is not None:
            expected_digest = receipt_field(receipt, trace["digest_key"]) if "digest_key" in trace else trace["sha256"]
            mode = trace["kind"]
            if mode == "tracked_pc_stream":
                compressed = (ROOT / trace["path"]).read_bytes()
                unpack = gzip.decompress if trace["path"].endswith(".gz") else lzma.decompress
                data = unpack(compressed)
                check(digest(data), expected_digest, f"{name} uncompressed stock PCs")
                counts = pc_counts(data)
                trace_evidence = {"pc_stream_path": trace["path"], "pc_stream_sha256": digest(compressed)}
            elif mode == "bundled_pc_stream":
                data = bytes.fromhex(trace["pc_stream"])
                check(digest(data), expected_digest, f"{name} uncompressed stock PCs")
                counts = pc_counts(data)
                trace_evidence = {"input_member": name + ".trace.pc_stream"}
            elif mode == "bundled_spike_histogram":
                check(trace["sha256"], expected_digest, f"{name} raw stock commit log")
                counts = {int(pc): count for pc, count in trace["counts"].items()}
                markers = trace["markers"]
                if (len(markers) != 2
                        or any(type(marker) is not int or not 0 <= marker < 2**32 for marker in markers)
                        or len(counts) != len(trace["counts"])
                        or any(type(value) is not int or value <= 0 for value in counts.values())):
                    raise ValueError(f"{name}: invalid frozen Spike ROI histogram or markers")
                check((markers[1] - markers[0]) % 2**32, sum(counts.values()) + 1, f"{name} marker delta")
                if "markers_key" in trace:
                    check(markers, receipt_field(receipt, trace["markers_key"]), f"{name} instret markers")
                if "trace_window" in receipt:
                    window = receipt["trace_window"]
                    check(markers, [window["instret_start"], window["instret_stop"]],
                          f"{name} historical trace window")
                if verify_commit is not None and verify_commit[0] == name:
                    actual = commit_counts(Path(verify_commit[1]), words)
                    check(actual, (expected_digest, markers, counts), f"{name} raw commit replay")
                trace_evidence = {"input_member": name + ".trace.counts", "instret_markers": markers,
                                  "raw_commit_log_retained_in_repository": False}
            else:
                raise ValueError(f"Unsupported stock trace mode {mode}")
            count = sum(counts.values())
            expected_count = receipt_field(receipt, trace["count_key"]) + trace.get("count_adjust", 0)
            check(count, expected_count, f"{name} ROI size")
            if counts.keys() - words.keys():
                raise ValueError(f"{name}: ROI executes PCs outside the frozen text section")
            trace_evidence.update({"kind": mode, "uncompressed_source_sha256": expected_digest,
                                   "digest_anchor": "prior_receipt" if "digest_key" in trace else "audit_input",
                                   "instructions_between_markers": count})
        sites = []
        for discovered in discovery["sites"]:
            site = {key: discovered[key] for key in ("pc", "word", "status")}
            site["roi_hits"] = counts.get(site["pc"], 0) if counts is not None else None
            if discovered["candidates"]:
                site["proof"] = discovered["candidates"]
            sites.append(site)
        gaps = discovery["analysis"]["unresolved_control_flow"]
        proved = [site for site in sites if site["status"] == "proved"]
        doubling_pcs = [pc for pc, word in words.items() if word & 0xFFF0707F == 0x00101013]
        doubling_hits = sum(counts.get(pc, 0) for pc in doubling_pcs) if counts is not None else None
        row = {
            "program": name,
            "variant": source["variant"],
            "coverage": "trace_matched" if counts is not None else "static_only",
            "receipt": source["receipt"],
            "receipt_sha256": digest(receipt_bytes),
            "firmware": {"input_member": name + ".flat_image", "flat_sha256": image_digest,
                         "elf_input_member": name + ".linked_elf", "source_elf_sha256": elf_digest,
                         "source_elf_identity": "prior_receipt" if elf_receipt else "collected_in_audit",
                         "source_elf_receipt": elf_receipt, "text": text, "text_sha256": digest(elf_code)},
            "stock_trace": trace_evidence,
            "static_mul_sites": len(sites),
            "roi_mul_hits": sum(site["roi_hits"] for site in sites) if counts is not None else None,
            "slli_by_one": {"static_sites": len(doubling_pcs), "roi_hits": doubling_hits,
                            "projected_cycles_saved_at_two_per_hit":
                                2 * doubling_hits if doubling_hits is not None else None},
            "generic_analysis": "abstained_unresolved_control_flow" if gaps and sites else "completed",
            "generic_proved_sites": len(proved) if not gaps or not sites else None,
            "generic_proved_roi_hits": (sum(site["roi_hits"] for site in proved)
                                       if counts is not None and (not gaps or not sites) else None),
            "matched_memset_dispatch_sites": sorted(indirect),
            "control_flow_gaps": gaps,
            "sites": sites,
        }
        if counts is None:
            row["trace_absence"] = source["trace_absence"]
        if certificate := source.get("certificate"):
            prior = json.loads((ROOT / certificate).read_text())
            check(image_digest, prior["spike_stock_flat_sha256"], f"{name} external certificate firmware")
            proof = prior["proof"]
            pc = proof["multiply_pc"]
            check(words[pc], int(prior["stock_instruction"], 16), f"{name} external certificate MUL word")
            check(counts[pc], prior["window_replacements"], f"{name} external certificate ROI hits")
            row["prior_specialized_proof"] = {
                "receipt": certificate, "pc": pc, "constant": proof["constant"],
                "formula": prior["formula"], "roi_hits": counts[pc],
            }
        results.append(row)
    results.extend({"program": name, "coverage": "unavailable", **source}
                   for name, source in inputs["unavailable"].items())
    return {
        "schema": "isaforge.constant_operand_transfer.v1",
        "input_path": INPUTS,
        "input_sha256": binary_sha,
        "scope": [
            "Existing linked RV32IM stock-core artifacts only. CRC32 is the prior joint software baseline.",
            "PC hits are retire counts strictly between the two markers. Null means unavailable or unproved.",
            "The stock input bundle preserves the flat images and the corresponding linked ELFs.",
            "The generic proof assumes immutable text, conventional returns, and the ELF entry, function and trap symbols.",
            "An identical memset body and its static entry guard certify the two computed dispatch target sets.",
            "The remaining uncertified transfers or unknown words suppress generic proofs.",
            "The two-cycle SLLI-by-one estimates count instruction occurrences before software rewrite or timing validation.",
            "No new kernel compilation, integrated simulation, hardware build, or hardware measurement.",
        ],
        "programs": sorted(results, key=lambda row: row["program"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-commit", nargs=2, metavar=("PROGRAM", "LOG"),
                        help="also verify the reduced histogram from an original Spike commit log")
    args = parser.parse_args()
    if len(os.sched_getaffinity(0)) != 1:
        parser.error("pin the audit to one CPU with taskset")
    compressed = (ROOT / INPUTS).read_bytes()
    inputs = json.loads(lzma.decompress(compressed))
    if args.verify_commit and inputs["programs"].get(args.verify_commit[0], {}).get(
            "trace", {}).get("kind") != "bundled_spike_histogram":
        parser.error("PROGRAM must have a bundled Spike ROI histogram")
    print(json.dumps(audit(inputs, digest(compressed), args.verify_commit), indent=2))


if __name__ == "__main__":
    main()
