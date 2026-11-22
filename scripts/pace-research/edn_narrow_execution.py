"""Audit EDN low MULs and replay a certified same-layout rewrite on Spike."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import lzma
import os
from pathlib import Path
import re
from struct import pack
import subprocess
from tempfile import TemporaryDirectory

from stock_double import BASE, PICO_STARTUP, SOURCES, SPIKE_STARTUP, check, digest, export_verified, replace_shifts

SOFTWARE = SOURCES.parent / "software"
DECODE_MASK = 0xfe00707f
MUL = 0x02000033
CUSTOM = 0x0400000b
MASK = 0xffffffff
PHASES = ("before_roi", "roi", "after_roi")
METRICS = ("executions", "signed16_pairs", "unsigned16_pairs",
           "signed16_products_equal", "unsigned16_products_equal")
COMMIT = re.compile(rb"core   0: (\d+) (0x[0-9a-f]{8}) \((0x[0-9a-f]{8})\)([^\n]*)\n")
REG = re.compile(rb"\bx(\d+)\s+(0x[0-9a-f]{8})\b")
TIMEOUT = 120


def file_digest(path):
    with path.open("rb") as stream:
        hasher = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def signed16(value):
    lo = value & 0xffff
    return lo - 0x10000 if lo >= 0x8000 else lo


def scan(path, text, tohost, custom_pcs=()):
    """Reconstruct x-registers before each MUL and independently check its result."""
    regs = [0] * 32
    words = {BASE + offset: int.from_bytes(text[offset:offset + 4], "little")
             for offset in range(0, len(text), 4)}
    raw_hash = sha256()
    effect_hash = sha256()
    product_hash = sha256()
    products = defaultdict(Counter)
    markers, marker_indices, exits = [], [], []
    store_tohost = re.compile(rb"\bmem 0x%08x (0x[0-9a-f]+)\b" % tohost)
    with path.open("rb") as stream:
        for index, line in enumerate(stream, 1):
            raw_hash.update(line)
            rec = COMMIT.fullmatch(line)
            check(rec is not None, f"Malformed Spike commit at record {index}")
            privilege, address, encoding, effects = rec.groups()
            pc, word = int(address, 16), int(encoding, 16)
            effect_hash.update(privilege + b" " + address + effects + b"\n")
            writes = {int(reg): int(value, 16) for reg, value in REG.findall(effects)}
            if word & 0x7f == 0x23 and (exit_write := store_tohost.search(effects)):
                exits.append(int(exit_write[1], 16))
            if pc >= BASE:
                check(words.get(pc) == word, f"Executed word disagrees with ELF at {pc:#x}")
            rd = (word >> 7) & 31
            if word & 0xfffff07f == 0xc0202073:
                markers.append(writes[rd])
                marker_indices.append(index)
                check(len(markers) <= 2, "Unexpected additional rdinstret marker")
            form = word & DECODE_MASK
            if form in (MUL, CUSTOM):
                check((form == CUSTOM) == (pc in custom_pcs), f"Unexpected multiply form at {pc:#x}")
                a, b = regs[(word >> 15) & 31], regs[(word >> 20) & 31]
                narrow_product = signed16(a) * signed16(b) & MASK
                unsigned_product = (a & 0xffff) * (b & 0xffff) & MASK
                full_product = a * b & MASK
                expected = narrow_product if form == CUSTOM else full_product
                actual = writes[rd] if rd else 0
                check(writes == ({rd: expected} if rd else {}), f"MUL commit write differs at record {index}")
                product_hash.update(pack("<IIIII", pc, a, b, rd, actual))
                counts = products[pc, PHASES[len(markers)]]
                counts["executions"] += 1
                counts["signed16_pairs"] += int(signed16(a) & MASK == a and signed16(b) & MASK == b)
                counts["unsigned16_pairs"] += int(a <= 0xffff and b <= 0xffff)
                counts["signed16_products_equal"] += int(narrow_product == full_product)
                counts["unsigned16_products_equal"] += int(unsigned_product == full_product)
            for reg, value in writes.items():
                if reg:
                    regs[reg] = value
    check(len(markers) == 2 and markers[1] - markers[0] == marker_indices[1] - marker_indices[0],
          "Spike commit stream does not contain a complete ROI")
    check(exits == [1], "Expected one successful benchmark exit write")
    totals = {phase: sum((counts for (_, name), counts in products.items() if name == phase), Counter())
              for phase in PHASES}
    return {
        "commits_sha256": raw_hash.hexdigest(), "logged_commits": index,
        "ordered_pc_privilege_and_effects_sha256": effect_hash.hexdigest(),
        "ordered_mul_operands_and_results_sha256": product_hash.hexdigest(),
        "instret_markers": markers, "roi_commits": marker_indices[1] - marker_indices[0] - 1, "tohost_exit_word": 1,
        "mul_totals_by_phase": {phase: {metric: counts[metric] for metric in METRICS}
                                for phase, counts in totals.items()},
        "sites": [{"pc": hex(pc), "word": f"0x{words[pc]:08x}",
                   "phases": {phase: dict(products[pc, phase]) for phase in PHASES}}
                  for pc in sorted({pc for pc, _ in products})],
    }


def run_spike(spike, elf, trace, extension=None):
    command = [str(spike.resolve()), "--isa=rv32im_zicntr", "-m16", "--log-commits", f"--log={trace}"]
    if extension is not None:
        command += [f"--extlib={extension.resolve()}", "--extension=edn_narrow_mul"]
    run = subprocess.run([*command, str(elf.resolve())], capture_output=True, timeout=TIMEOUT)
    check(run.returncode == 0, f"Spike exited with {run.returncode}: {run.stderr.decode(errors='replace')}")
    return run


def patch_muls(image, offset, size, words):
    check(offset >= 0 and size > 0 and size % 4 == 0 and offset + size <= len(image),
          "Invalid executable layout")
    patched = bytearray(image)
    for pc, word in words.items():
        relative = pc - BASE
        check(0 <= relative <= size - 4 and relative % 4 == 0, f"Certified site outside aligned text at {pc:#x}")
        pos = offset + relative
        check(word & DECODE_MASK == MUL and image[pos:pos + 4] == pack("<I", word),
              f"Certified MUL encoding differs at {pc:#x}")
        patched[pos:pos + 4] = pack("<I", (word & ~DECODE_MASK) | CUSTOM)
    return bytes(patched)


def pico_startup(flat):
    check(flat[8:12] == SPIKE_STARTUP, "Spike startup instruction differs from pin")
    return flat[:8] + PICO_STARTUP + flat[12:]


def control_flats(archive, control, size):
    bundle = SOFTWARE / "constant-operand-stock-inputs.json.xz"
    transfer = json.loads((SOFTWARE / "constant-operand-transfer.json").read_bytes())
    bundle_bytes = bundle.read_bytes()
    check(digest(bundle_bytes) == transfer["input_sha256"], "Untrusted archive input bundle")
    source = json.loads(lzma.decompress(bundle_bytes))["programs"]["edn"]
    stock = bytes.fromhex(source["flat_image"])
    pins = control["provenance"]
    check(digest(stock) == archive["stock_image_sha256"] == pins["linked_spike_flat_sha256"],
          "Untrusted stock flat firmware")
    stock_pico = pico_startup(stock)
    check(digest(stock_pico) == pins["stock_pico_flat_sha256"], "Untrusted stock Pico flat firmware")
    check(control["lut_delta"] == 0, "Expected zero-LUT shift-to-add control")
    spike, _ = replace_shifts(stock, BASE, size)
    pico, _ = replace_shifts(stock_pico, BASE, size)
    check(digest(pico) == pins["control_pico_flat_sha256"] and pico_startup(spike) == pico,
          "Untrusted shift-to-add Pico flat firmware")
    check(stock[size:] == pico[size:] == spike[size:], "Shift-to-add rewrite modified data outside text")
    return spike, pico


def audit(args):
    check(len(os.sched_getaffinity(0)) == 1, "Pin this audit to one allocated CPU")
    archive_receipt = SOURCES / "edn-source.json"
    control_receipt = SOFTWARE / "edn-stock-double.json"
    archive, control = (json.loads(path.read_bytes()) for path in (archive_receipt, control_receipt))
    stock = args.stock_elf.read_bytes()
    check(digest(stock) == archive["verification"]["linked_elf_sha256"], "Untrusted stock ELF")
    offset, size = (control["text"][key] for key in ("elf_file_offset", "size"))
    tohost = int(control["observer_symbols"]["tohost"], 16)
    baseline = scan(args.stock_log, stock[offset:offset + size], tohost)
    check(baseline["commits_sha256"] == archive["stock_trace_sha256"], "Untrusted stock commit log")
    window = archive["trace_window"]
    check(baseline["instret_markers"] == [window["instret_start"], window["instret_stop"]]
          and baseline["roi_commits"] == window["trace_instructions"], "Stock ROI differs from receipt")
    result = {
        "schema": "isaforge.edn_narrow_execution.v1",
        "provenance": {"stock_receipt_sha256": file_digest(archive_receipt),
                       "stock_elf_sha256": digest(stock)},
        "stock_trace": baseline,
        "digest_format": {
            "ordered_pc_privilege_and_effects_sha256": "Spike textual privilege, PC and effects per commit, omitting the raw instruction word",
            "ordered_mul_operands_and_results_sha256": "little-endian uint32 PC, rs1 value, rs2 value, rd index, architectural result",
        },
        "scope": "Archived inputs describe observed dynamic executions. Static proof is required to rewrite a site.",
    }
    if args.proof:
        replay(args, archive, control, offset, size, tohost, baseline, result)
        result["provenance"]["control_receipt_sha256"] = file_digest(control_receipt)
    return result


def replay(args, archive, control, offset, size, tohost, baseline, result):
    proof = json.loads(args.proof.read_bytes())
    control_bytes = args.control_elf.read_bytes()
    control_hash = digest(control_bytes)
    check(control_hash == control["provenance"]["control_spike_elf_sha256"], "Untrusted shift-to-add ELF")
    check(proof["source_elf_sha256"] == result["provenance"]["stock_elf_sha256"]
          and proof["upgraded_spike_elf_sha256"] == control_hash, "Proof firmware differs from replay firmware")
    check(int(control["text"]["base"], 16) == BASE, "Unexpected linked text base")
    control_spike_flat, control_pico_flat = control_flats(archive, control, size)
    check(control_bytes[offset:offset + size] == control_spike_flat[:size],
          "Shift-to-add ELF and flat text differ")
    spike_hash = file_digest(args.spike)
    check(spike_hash == archive["verification"]["stock_spike_sha256"], "Untrusted Spike executable")
    proof_pcs = {site["pc"]: site for site in proof["variants"]["upgraded_pico"]["sites"]
                 if site["signed16_pair"] and site["roi_hits"]}
    stock_proof_pcs = {site["pc"]: (site["word"], site["roi_hits"])
                       for site in proof["variants"]["stock_spike"]["sites"]
                       if site["signed16_pair"] and site["roi_hits"]}
    check(stock_proof_pcs == {pc: (site["word"], site["roi_hits"]) for pc, site in proof_pcs.items()},
          "Stock and shift-to-add certified timed sites differ")
    check(set(proof_pcs) <= {int(site["pc"], 16) for site in baseline["sites"]},
          "Certified policies include a site absent from the archived workload")
    words = {}
    unproved_trace_only = []
    for site in baseline["sites"]:
        pc = int(site["pc"], 16)
        phases = site["phases"]
        all_pairs_fit = all(counts["executions"] == counts["signed16_pairs"]
                            for counts in phases.values() if counts)
        if pc not in proof_pcs:
            if all_pairs_fit:
                unproved_trace_only.append({"pc": site["pc"], "roi_executions": phases["roi"].get("executions", 0)})
            continue
        proof_site = proof_pcs[pc]
        check(phases["roi"].get("executions", 0) == proof_site["roi_hits"], "Certified dynamic count differs")
        check(all_pairs_fit, f"Certified site has an input outside signed16 at {pc:#x}")
        check(proof_site["word"] == int(site["word"], 16),
              f"Certified MUL encoding differs at {pc:#x}")
        words[pc] = proof_site["word"]

    result["provenance"].update({"control_elf_sha256": control_hash, "spike_sha256": spike_hash,
                                 "static_proof_sha256": file_digest(args.proof)})
    result["signed16_trace_only_sites"] = unproved_trace_only
    if not proof_pcs:
        check(not (args.emit_pico_flat or args.emit_spike_elf), "No certified sites to export")
        result["replay"] = {"status": "no_certified_sites"}
        return
    patched = patch_muls(control_bytes, offset, size, words)
    patched_spike_flat = patch_muls(control_spike_flat, 0, size, words)
    patched_pico_flat = patch_muls(control_pico_flat, 0, size, words)
    check(patched[offset:offset + size] == patched_spike_flat[:size]
          and pico_startup(patched_spike_flat) == patched_pico_flat,
          "Patched Spike and Pico layouts differ outside startup")
    check(patched[:offset] == control_bytes[:offset] and patched[offset + size:] == control_bytes[offset + size:]
          and patched_pico_flat[size:] == control_pico_flat[size:], "Patched rewrite modified data outside text")
    extension_hash = file_digest(args.extension)
    with TemporaryDirectory(prefix="isaforge-edn-narrow-execution-") as scratch:
        work = Path(scratch)
        patched_elf, control_log, patched_log = (work / name for name in ("narrow.elf", "control.log", "narrow.log"))
        patched_elf.write_bytes(patched)
        runs = [("control", args.control_elf, control_log, control_bytes, None, ()),
                ("patched", patched_elf, patched_log, patched, args.extension, proof_pcs)]
        execution = {}
        for name, elf, log, image, extension, pcs in runs:
            process = run_spike(args.spike, elf, log, extension)
            trace = scan(log, image[offset:offset + size], tohost, pcs)
            for key in ("logged_commits", "ordered_pc_privilege_and_effects_sha256",
                        "ordered_mul_operands_and_results_sha256", "instret_markers", "roi_commits"):
                check(trace[key] == baseline[key], f"{name} Spike run differs from archived stock in {key}")
            execution[name] = {
                "exit_code": process.returncode, "stdout_sha256": digest(process.stdout),
                "stderr_sha256": digest(process.stderr), **{key: value for key, value in trace.items() if key != "sites"},
            }
        check(all(execution["patched"][stream] == execution["control"][stream]
                  for stream in ("stdout_sha256", "stderr_sha256")), "Spike process output differs")
    result["provenance"].update({
        "patched_elf_sha256": digest(patched), "extension_sha256": extension_hash,
        "control_spike_flat_sha256": digest(control_spike_flat),
        "control_pico_flat_sha256": digest(control_pico_flat),
        "patched_spike_flat_sha256": digest(patched_spike_flat),
        "patched_pico_flat_sha256": digest(patched_pico_flat),
    })
    result["replay"] = {
        "status": "verified", "simulator": "Spike",
        "scope": "Whole-run functional validation through benchmark exit, patching only statically certified sites with timed hits",
        "instruction_encoding": {"match": hex(CUSTOM), "mask": hex(DECODE_MASK)},
        "patched_sites": [hex(pc) for pc in sorted(proof_pcs)],
        "patched_roi_executions": sum(site["roi_hits"] for site in proof_pcs.values()),
        "spike_timeout_seconds_per_run": TIMEOUT, "cpus": 1,
        "all_ordered_commit_effects_equal": True, "all_ordered_mul_results_equal": True,
        "hardware_builds": 0, "pico_cycles": None, "lut_delta": None, **execution,
    }
    export_verified(((args.emit_pico_flat, patched_pico_flat), (args.emit_spike_elf, patched)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock-log", type=Path, required=True)
    parser.add_argument("--stock-elf", type=Path, required=True)
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--control-elf", type=Path)
    parser.add_argument("--spike", type=Path)
    parser.add_argument("--extension", type=Path)
    parser.add_argument("--emit-pico-flat", type=Path)
    parser.add_argument("--emit-spike-elf", type=Path)
    args = parser.parse_args()
    if args.proof and not all((args.control_elf, args.spike, args.extension)):
        parser.error("--proof requires --control-elf, --spike and --extension")
    if (args.emit_pico_flat or args.emit_spike_elf) and not args.proof:
        parser.error("firmware exports require --proof and a successful Spike replay")
    print(json.dumps(audit(args), indent=2))


if __name__ == "__main__":
    main()
