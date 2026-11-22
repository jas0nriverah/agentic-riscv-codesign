"""Prove operand width at EDN RV32 low-word MUL sites in archived firmware."""

from __future__ import annotations

import argparse
import json
import lzma
import os

from constant_operand_sites import _decode, discover, from_flat
from hw.engine.operand_widths import prove_decoded
from constant_operand_transfer import INPUTS, ROOT, SOFTWARE, audit, check, digest, elf_text, memset_targets
from stock_double import PICO_STARTUP, SPIKE_STARTUP, replace_shifts

POLICY = ("signed16", "signed16")


def prove(words, *, entry_points=(), indirect_targets=None):
    """Run a forward fixed-point analysis over every declared entry and branch."""
    entry_points = set(entry_points)
    indirect = indirect_targets or {}
    certificate = discover(words, entry_points=entry_points, indirect_targets=indirect)
    gaps = list(certificate["analysis"]["unresolved_control_flow"])
    decoded = {pc: _decode(word) for pc, word in words.items()}
    return prove_decoded(words, decoded, entry_points, indirect, gaps)


def replay():
    bundle = (ROOT / INPUTS).read_bytes()
    prior_path = SOFTWARE + "constant-operand-transfer.json"
    prior = json.loads((ROOT / prior_path).read_bytes())
    check(digest(bundle), prior["input_sha256"], "stock input bundle")
    source = json.loads(lzma.decompress(bundle))["programs"]["edn"]
    archived, = audit({"programs": {"edn": source}, "unavailable": {}}, digest(bundle))["programs"]
    elf = bytes.fromhex(source["linked_elf"])
    text, code, entries, _ = elf_text(elf)
    flat = bytes.fromhex(source["flat_image"])
    receipt_path = SOFTWARE + "edn-stock-double.json"
    receipt_bytes = (ROOT / receipt_path).read_bytes()
    receipt = json.loads(receipt_bytes)
    provenance = receipt["provenance"]
    for field, value in (
        ("receipt_sha256", archived["receipt_sha256"]),
        ("linked_spike_flat_sha256", digest(flat)),
        ("linked_spike_elf_sha256", digest(elf)),
        ("archived_spike_commit_log_sha256", archived["stock_trace"]["uncompressed_source_sha256"]),
    ):
        check(value, provenance[field], field)
    check(flat[8:12], SPIKE_STARTUP, "stock Spike mtvec instruction")
    stock = flat[:8] + PICO_STARTUP + flat[12:]
    check(digest(stock), provenance["stock_pico_flat_sha256"], "stock PicoRV32 flat image")
    upgraded, changes = replace_shifts(stock, text["base"], text["size"])
    check(digest(upgraded), provenance["control_pico_flat_sha256"], "upgraded PicoRV32 flat image")
    check(changes, [{key: value for key, value in row.items() if key != "roi_hits"}
                    for row in receipt["sites"]], "upgraded firmware substitutions")
    offset = receipt["text"]["elf_file_offset"]
    check(elf[offset:offset + len(code)], code, "stock linked ELF text file offset")
    upgraded_spike, _ = replace_shifts(flat, text["base"], text["size"])
    upgraded_elf = elf[:offset] + upgraded_spike[:len(code)] + elf[offset + len(code):]
    check(digest(upgraded_elf), provenance["control_spike_elf_sha256"], "upgraded linked Spike ELF")
    check(receipt["lut_delta"], 0, "upgrade LUT delta")
    check(receipt["ordered_roi_matches_archived_spike"], True, "stock Pico/Spike ROI equivalence")
    check(receipt["ordered_roi_pc_traces_equal"], True, "stock/upgraded Pico ROI equivalence")
    check(receipt["roi_pc_count"], archived["stock_trace"]["instructions_between_markers"], "ROI counts")

    counts = {site["pc"]: site["roi_hits"] for site in archived["sites"]}
    variants = {}
    for name, image in (("stock_spike", flat), ("upgraded_pico", upgraded)):
        words = from_flat(image, text["base"], text["size"])
        indirect = memset_targets(source, image, words)
        result = prove(words, entry_points=entries, indirect_targets=indirect)
        check({site["pc"]: site["word"] for site in result["sites"]},
              {site["pc"]: site["word"] for site in archived["sites"]}, "preserved low MUL encodings")
        for site in result["sites"]:
            site["roi_hits"] = counts[site["pc"]]
        timed = [site for site in result["sites"] if site["roi_hits"]]
        certified = [site for site in timed if site["signed16_pair"]]
        result.update({
            "flat_sha256": digest(image), "certified_indirect_jumps": sorted(indirect),
            "timed_mul_sites": len(timed), "timed_mul_hits": sum(counts.values()),
            "certified_timed_mul_sites": len(certified),
            "certified_timed_mul_hits": sum(site["roi_hits"] for site in certified),
            "uncertified_timed_mul_sites": len(timed) - len(certified),
            "uncertified_timed_mul_hits": sum(site["roi_hits"] for site in timed
                                            if not site["signed16_pair"]),
        })
        variants[name] = result
    return {
        "schema": "isaforge.edn_narrow_multiply.v1",
        "primary_operand_policy": POLICY,
        "input_path": INPUTS,
        "input_sha256": digest(bundle),
        "source_elf_sha256": digest(elf),
        "upgraded_spike_elf_sha256": digest(upgraded_elf),
        "source_receipt": source["receipt"],
        "source_receipt_sha256": archived["receipt_sha256"],
        "roi_counts": archived["stock_trace"],
        "upgraded_receipt": receipt_path,
        "upgraded_receipt_sha256": digest(receipt_bytes),
        "assumptions": [
            "Immutable RV32IM text, declared ELF entry/function/trap roots, conventional returns and certified memset indirect targets.",
            "Branches include both successors. Registers other than x0 start unknown at function entries, linked jump targets and call continuations.",
            "Loads use their architectural extension only. Memory contents and aliasing are outside this analysis.",
            "ROI counts come from the archived reduced Spike histogram. The prior stock-double receipt records ordered ROI equivalence for the PicoRV32 image.",
        ],
        "variants": variants,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    if len(os.sched_getaffinity(0)) != 1:
        parser.error("pin the audit to one CPU with taskset")
    print(json.dumps(replay(), indent=2))


if __name__ == "__main__":
    main()
