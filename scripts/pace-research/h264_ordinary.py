"""Audit ordinary singleton finder opportunities on the shared frozen H.264 input."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import iter_unpack
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from candidates import extractCandidates, readProgram
from hw.engine.cycle_cost import cycles_per_fusion
from hw.engine.route_gate import feasible_score, read_stock_baseline
from hw.isaforge.features import candidate_id, parse_formula

STUDY = ROOT / "results/cpu-node-pace/heldout-transfer"
BUILDS = ROOT / "hw/engine/results/builds"
BASELINE = ROOT / "hw/results/baseline.csv"
FEATURE_MANIFEST = ROOT / "benchmarks/application-v8/feature-evidence-manifest.json"
PROGRAM = "h264_dec"


def digest(payload):
    return sha256(payload).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def physical_inventory():
    """Index the archived routed singleton engine cores under their exact formula."""
    baselines = {}
    inventory = {}
    for path in sorted(BUILDS.glob("*.json")):
        payload = path.read_bytes()
        report = json.loads(payload)
        slots = report["slots"]
        if len(slots) != 1:
            continue
        formula = slots[0]["formula"]
        check(parse_formula(formula).canonical() == formula
              and path.stem == report["id"] == digest(json.dumps([formula]).encode())[:12]
              and report["priority"] == [formula]
              and formula not in inventory, f"Unexpected singleton identity in {path}")
        programs = report["programs"]
        check(sorted(programs) == sorted(row["benchmark"] for row in report["rows"])
              and PROGRAM not in programs, f"Unexpected program inventory in {path}")
        area = report["luts"]
        for row in report["rows"]:
            program = row["benchmark"]
            if program not in baselines:
                baselines[program] = read_stock_baseline(BASELINE, program)
            baseline = baselines[program]
            check(row["candidate_id"] == candidate_id(program, formula)
                  and row["formula"] == formula, f"Unexpected program identity in {path}")
            feasible_score(report, baseline, program, area["delta"])
        inventory[formula] = {
            "build": path.stem,
            "receipt": str(path.relative_to(ROOT)),
            "receipt_sha256": digest(payload),
            "archived_delta_lut4": area["delta"],
            "archived_fmax_mhz": report["fmax_mhz"],
        }
    return inventory


def retained_feature_formulas(formulas):
    """Join exact formulas to the V8 feature receipts without opening labels."""
    manifest = read(FEATURE_MANIFEST)
    archive = FEATURE_MANIFEST.with_name(manifest["archive"]["path"])
    check(digest(archive.read_bytes()) == manifest["archive"]["sha256"], "V8 feature archive hash differs")
    roles = {formula: set() for formula in formulas}
    with ZipFile(archive) as member_files:
        for receipt in manifest["receipt_references"]:
            formula = receipt["formula"]
            if formula not in roles:
                continue
            check(digest(member_files.read(receipt["path"])) == receipt["sha256"], "V8 feature member hash differs")
            roles[formula].add(receipt["role"])
    expected = {"original_cache_key", "normalized_cache_key", "sog_cache_key"}
    check(all(not value or value == expected for value in roles.values()), "Incomplete formula feature receipts")
    check(all(set(read(ROOT / "models" / model / "model.json")["feature_columns"]) <= set(manifest["feature_columns"])
              for model in ("base", "coverage")), "V8 feature manifest does not cover the frozen model columns")
    return {formula for formula, value in roles.items() if value}


def audit(elf, trace, stock_receipt, objdump):
    protocol = read(STUDY / "protocol.json")
    stock = read(stock_receipt)
    payload = trace.read_bytes()
    elf_digest = digest(elf.read_bytes())
    check(elf_digest == protocol["o2_elf_sha256"] == stock["stock_elf"]["sha256"],
          "Stock ELF does not match frozen input and shared receipt")
    check(digest(payload) == stock["window"]["pcs_sha256"], "Shared kernel trace hash differs")
    pcs = [pc for pc, in iter_unpack("<I", payload)]
    check(len(pcs) == stock["window"]["retired_instructions"] and pcs[0] == 0x80000a88 and pcs[-1] == 0x80000a84
          and not ({0x80000308, 0x8000030c} & set(pcs)), "Unexpected shared trace window")
    starts = {pcs[0], pcs[-1] + 4}
    starts.update(pc for prior, pc in zip(pcs, pcs[1:]) if pc != prior + 4)
    code = readProgram(elf, str(objdump))
    found = extractCandidates(code, Counter(pcs), starts, maxSize=5)
    physical = physical_inventory()
    feature_formulas = retained_feature_formulas({row["formula"] for row in found})
    rows = []
    for rank, candidate in enumerate(found, 1):
        formula, occurrences = candidate["formula"], candidate["occurrences"]
        # Every occurrence is granted an optimistic latency. Including overlaps
        # here overcounts potential replacements and preserves the upper bound.
        upper = sum(site["blockRuns"] * max(0, cycles_per_fusion(formula, site["size"], upper_bound=True))
                    for site in occurrences)
        point = sum(site["blockRuns"] * cycles_per_fusion(formula, site["size"])
                    for site in occurrences if site["selectedForSavings"])
        rows.append(dict(finder_rank=rank, formula=formula, candidate_id=candidate_id(PROGRAM, formula),
                         size_variants=candidate["sizeVariants"], finder_sites=len(occurrences),
                         finder_saved=candidate["saved"], pc_disjoint_saved=candidate["overlapSafeSaved"],
                         modeled_cycles_saved_pc_disjoint_point=point,
                         modeled_whole_kernel_cycles_saved_upper=upper,
                         exact_v8_feature_receipts=formula in feature_formulas,
                         historical_exact_formula_core=physical.get(formula), occurrences=occurrences))
    matches = [row for row in rows if row["historical_exact_formula_core"]]
    return {
        "schema": "h264-ordinary-singleton-transfer-v1",
        "input_revision": protocol["input_revision"],
        "program": PROGRAM,
        "stock_elf_sha256": elf_digest,
        "timed_pcs_sha256": digest(payload),
        "timed_pc_count": len(pcs),
        "shared_stock_receipt_sha256": digest(stock_receipt.read_bytes()),
        "objdump_sha256": digest(objdump.read_bytes()),
        "invocation": protocol["invocation"],
        "max_finder_size": 5,
        "ordinary_formula_count": len(rows),
        "archived_routed_singletons_checked": len(physical),
        "exact_formula_core_matches": len(matches),
        "exact_formula_matches_within_archived_area_cap": sum(
            row["historical_exact_formula_core"]["archived_delta_lut4"] <= protocol["primary_cap_integrated_lut4"]
            for row in matches
        ),
        "largest_archived_match_modeled_whole_kernel_cycles_saved_upper": max(
            (row["modeled_whole_kernel_cycles_saved_upper"] for row in matches), default=0
        ),
        "largest_modeled_whole_kernel_cycles_saved_upper": max(
            (row["modeled_whole_kernel_cycles_saved_upper"] for row in rows), default=0
        ),
        "stock_cycle_speedup_ceiling": "C / (C - U), for exact kernel stock cycles C greater than U",
        "cycle_model_scope": "Sequential-MUL two-stage-shift engine cost model with five-cycle replacement. "
                             "The upper sums all positive per-occurrence maxima, including overlaps. "
                             "The point uses the finder's deterministic PC-disjoint subset. "
                             "Savings are conditional on replacing these sites. This assay measures no CPU cycles.",
        "placement": "Linked-ELF finder legality only. The retained V8 archive contains objects and sampled "
                     "static fusion verification, without byte-identical marked H.264 assembly placement.",
        "policy_comparison": "The frequency and cycle-first requests require verified executed placement. "
                             "The integrated cycle-first request also needs matching integrated-area forecasts.",
        "model_join": {
            "source": str(FEATURE_MANIFEST.relative_to(ROOT)),
            "source_sha256": digest(FEATURE_MANIFEST.read_bytes()),
            "exact_formula_feature_receipts": len(feature_formulas),
            "scope": "Matched V8 graph feature receipts cover the frozen isolated model's input column names. "
                     "No fresh inference, labels or integrated-area predictions were used.",
        },
        "physical_scope": "Exact canonical formula and verified historical singleton receipt. "
                          "No H.264 candidate execution or compatible matched stock timing was measured.",
        "candidates": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("elf", "trace", "stock-receipt", "objdump", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    check(os.sched_getaffinity(0) == {5}, "Use the frozen single CPU 5 worker")
    result = audit(args.elf, args.trace, args.stock_receipt, args.objdump)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
