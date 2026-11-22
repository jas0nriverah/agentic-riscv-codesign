"""Test ordinary RV32 FENCE recognition in a separate post-holdout process."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from hw.engine import find_invariant_multiply, find_signed16_multiply, stock_rv32
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.stock_elf import read_elf

PARENT = Path(__file__).resolve().parents[1]
FROZEN = json.loads((PARENT / "h264-stock.json").read_bytes())
ORIGINAL = stock_rv32.trace_decode


def is_ordinary_fence(word):
    # fm=0, rs1=rd=x0, funct3=0, and nonempty predecessor/successor sets.
    # The empty-set HINT forms and FENCE.TSO/FENCE.I remain unsupported.
    return word & 0xF00FFFFF == 0x0000000F and bool(word & 0x0F000000) and bool(word & 0x00F00000)


def decode(word):
    if is_ordinary_fence(word):
        return "fence", None, None, None, None
    return ORIGINAL(word)


def analyze(elf, pcs):
    stock_rv32.require(os.sched_getaffinity(0) == {4}, "Pin to PACE CPU4")
    stock_rv32.require(sha256(elf).hexdigest() == FROZEN["stock_elf"]["sha256"]
                       and sha256(pcs).hexdigest() == FROZEN["window"]["pcs_sha256"],
                       "ELF or PCs differ from frozen inputs")
    stock = read_elf(elf)
    found = {}
    with patch.object(stock_rv32, "trace_decode", decode):
        for name, finder in (("signed16", find_signed16_multiply), ("invariant", find_invariant_multiply)):
            try:
                _, report = finder.analyze(elf, pcs, "h264_dec", stock.flat)
            except ValueError as error:
                found[name] = {"blocker": str(error), "eligible_sites": None, "eligible_executions": None}
                continue
            blocker = report.get("unsupported_control_flow")
            found[name] = {"eligible_sites": len(report["sites"]),
                           "eligible_executions": sum(site["runs"] for site in report["sites"]),
                           "counts_are_certified": blocker is None,
                           "blocker": blocker,
                           "sites": report["sites"]}
            match = re.search(r"at (0x[0-9a-f]+)$", blocker or "")
            if match:
                offset = int(match[1], 16) - stock.text_base
                found[name]["blocker_word"] = f"0x{int.from_bytes(stock.text[offset:offset + 4], 'little'):08x}"
    fences = []
    for offset in range(0, len(stock.text), 4):
        word = int.from_bytes(stock.text[offset:offset + 4], "little")
        if is_ordinary_fence(word):
            fences.append({"pc": f"0x{stock.text_base + offset:08x}", "word": f"0x{word:08x}"})
    formula = find_signed16_multiply.FORMULA
    timing = json.loads((PARENT / "h264-stock-picorv32-timing.json").read_bytes())
    ordinary = json.loads((PARENT / "h264-ordinary.json").read_bytes())
    shared = json.loads((PARENT.parent / "narrow-multiply/shared-decision.json").read_bytes())
    stock_cycles = timing["cycles"]["window_cycles"]
    runs = found["signed16"]["eligible_executions"]
    modeled = {}
    if runs:
        for name in ("serial", "combinational"):
            service = shared["implementations"][name]["service_cycles"]
            savings = estimated_cycles_saved(formula, 1, 0, scalar_mul_runs=runs,
                                             scalar_mul_service_cycles=service)
            modeled[name] = {"service_cycles": service, "modeled_cycles_saved": savings,
                             "stock_clock_speedup_ceiling": stock_cycles / (stock_cycles - savings),
                             "break_even_clock_ratio": (stock_cycles - savings) / stock_cycles}
    routed_exact = []
    for file in sorted((ROOT / "hw/engine/results/builds").glob("*.json")):
        report = json.loads(file.read_bytes())
        slots = report["slots"]
        if len(slots) == 1 and slots[0]["formula"] == formula:
            routed_exact.append(report["id"])
    return {"scope": "post-holdout decoder diagnostic on unchanged O2 ELF and invocation PCs",
            "stock_elf_sha256": sha256(elf).hexdigest(), "timed_pcs_sha256": sha256(pcs).hexdigest(),
            "canonical_fences_in_text": fences,
            "original_blockers": {name: result["report"]["unsupported_control_flow"]
                                  for name, result in FROZEN["finders"].items()},
            "diagnostic_finders": found,
            "timed_scalar_mul_executions": FROZEN["window"]["scalar_mul_executions"],
            "modeled_comparison": {"matched_stock_cycles": stock_cycles, "signed16": modeled,
                                   "ordinary_best_savings_ceiling": ordinary["largest_modeled_whole_kernel_cycles_saved_upper"],
                                   "ordinary_routed_match_savings_ceiling": ordinary["largest_archived_match_modeled_whole_kernel_cycles_saved_upper"]},
            "physical_evidence": {"historical_matched_ordinary_cores": ordinary["exact_formula_core_matches"],
                                  "historical_scope": "Excludes the separate shared serial campaign on allocation 7243955.",
                                  "new_h264_candidate_core_builds": 0,
                                  "historical_routed_singleton_ids_for_exact_signed16_formula": routed_exact,
                                  "h264_candidate_output_cycles_and_clocks": None}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--timed-pcs", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.elf.read_bytes(), args.timed_pcs.read_bytes()), indent=2))
