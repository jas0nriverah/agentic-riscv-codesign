"""Audit frozen integrated-area calibrations for full RV32 semantic overlap."""

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
import replay_cycle_selection as selection
from hw.isaforge.features import parse_formula
from hw.isaforge.formula_equivalence import FormulaMatcher

ARCHIVE = selection.archive
FOLDS = ROOT / "results/pace-cycle-selection/folds.json"
RIDGE_DECISIONS = FOLDS.with_name("decisions.json")
RIDGE_POINTS = FOLDS.with_name("points.json")
BASE_DECISIONS = ROOT / "results/cpu-node-pace/base217-shortlist.json"
BASE_DETAILS = BASE_DECISIONS.with_name("base217-cycle-first-shortlist.json")
SWEEP = ARCHIVE.RESULTS / "sweep-top10-placeable.csv"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def arity(expression):
    """Number of distinct input ports in the original formula."""
    def inputs(node):
        if not node.children:
            return {node.value} if node.value in ("in0", "in1") else set()
        return set().union(*(inputs(child) for child in node.children))

    return len(inputs(parse_formula(expression)))


def core_overlap(formulas, training, timeout, yosys):
    matchers = {}
    for n in range(3):
        cores = {r["build"]: r["formula"] for r in training if arity(r["formula"]) == n}
        matchers[n] = FormulaMatcher(cores, yosys=yosys, timeout=timeout)
    proven, unknown = defaultdict(list), defaultdict(list)
    for formula in sorted(formulas):
        result = matchers[arity(formula)].match(formula)
        for matches, records in ((result.matches, proven), (result.unknown, unknown)):
            for match in matches:
                records[match.core_id].append(dict(held_out_formula=formula, binding=match.binding,
                                                   method=match.proof))
    return proven, unknown


def replay(yosys, *, timeout=2):
    folds, ridge_decisions, base_decisions, base_details = map(
        read, (FOLDS, RIDGE_DECISIONS, BASE_DECISIONS, BASE_DETAILS))
    require(base_decisions["published_folds_sha256"] == sha(FOLDS)
            and base_decisions["published_decisions_sha256"] == sha(RIDGE_DECISIONS)
            and base_details["baseline_sha256"] == sha(BASE_DECISIONS)
            and base_details["model_sha256"] == base_decisions["model_sha256"],
            "Frozen replay receipts disagree")
    inventory = ARCHIVE.public_inventory()
    pools = ARCHIVE.shortlist(inventory)
    sweep = ARCHIVE.rows(SWEEP)
    labels = selection.isolated_training_labels()
    baseline = {r["benchmark"]: r for r in ARCHIVE.rows(ROOT / "hw/results/baseline.csv")}
    outcomes = {(r["program"], r["formula"]): r for r in sweep}
    ridge_points = {r["candidate_id"]: r["resource_isolated_point"] for r in read(RIDGE_POINTS)
                    if r["resource_isolated_point"] is not None}
    recorded = {
        "resource_ridge": {(r["program"], r["cap"], r["allowance"]): r
                           for r in ridge_decisions["decisions"] if r["policy"] == "integrated_cycle"},
        "base217_cache_only": {(r["program"], r["cap"], r["allowance"]): r
                              for r in base_decisions["base217_decisions"]},
    }
    by_program, changes = {}, []
    for program, pool in pools.items():
        held_out = {c.formula for c in inventory if c.program == program}
        old_offset, training = selection.overhead_fold(program, held_out, sweep, labels)
        require(old_offset == folds[program]["median_offset"]
                and training == folds[program]["training_cores"]
                and len(held_out) == folds[program]["excluded_inventory_formulas"],
                f"{program} calibration differs from the frozen fold")
        proven, unknown = core_overlap(held_out, training, timeout, yosys)
        unknown_only = unknown.keys() - proven.keys()
        omitted = {r["formula"] for r in training if r["build"] in proven}
        new_offset, retained = selection.overhead_fold(program, held_out | omitted, sweep, labels)
        require(len(retained) == len(training) - len(proven), f"{program} retained core count differs")
        by_program[program] = dict(
            held_out_formulas=len(held_out), shortlist_rows=len(pool),
            original_training_cores=len(training), original_offset=old_offset,
            retained_training_cores=len(retained), semantic_offset=new_offset,
            removed_cores=[dict(**r, witnesses=proven[r["build"]]) for r in training if r["build"] in proven],
            unknown_cores=[dict(**r, witnesses=unknown[r["build"]]) for r in training if r["build"] in unknown_only],
        )

        details = base_details["candidate_details_by_program"][program]
        require(details.keys() == {c.identity for c in pool}, f"{program} base217 shortlist differs")
        base_points = {}
        for identity, detail in details.items():
            corrected = detail["predicted_lut_delta"]
            if corrected is not None:
                require(corrected > 0, f"{program} clipped prediction cannot recover base217 raw point")
                base_points[identity] = corrected - old_offset

        for model, points in (("resource_ridge", ridge_points), ("base217_cache_only", base_points)):
            before = selection.corrected(pool, points, old_offset)
            after = selection.corrected(pool, points, new_offset)
            for cap in ARCHIVE.CAPS:
                for allowance in (1, 3):
                    old_prefix = [c.identity for c in ARCHIVE.ranking(before, "integrated_cycle", cap)[:allowance]]
                    new_prefix = [c.identity for c in ARCHIVE.ranking(after, "integrated_cycle", cap)[:allowance]]
                    original = recorded[model][program, cap, allowance]
                    require(old_prefix == [a["candidate_id"] for a in original["attempted"]],
                            f"{program} {model} frozen request prefix differs")
                    if new_prefix == old_prefix:
                        continue

                    def outcome(c):
                        return ARCHIVE.open_build(c, outcomes[c.program, c.formula], baseline)

                    diagnostic = ARCHIVE.trial(after, "integrated_cycle", cap, allowance, outcome)
                    changes.append(dict(program=program, model=model, cap=cap, allowance=allowance,
                                        original=original, semantic_offset_diagnostic=diagnostic))

    return dict(
        scope="Retrospective integrated-area calibration only. Compare full RV32 output functions "
              "under identity and swap with equal original input-port counts. The diagnostic removes only "
              "proven target overlaps and leaves original model predictions fixed. Resource ridge is the "
              "original integrated-cycle comparator and base217 cache-only is a shadow replay.",
        yosys_version=subprocess.check_output([str(yosys), "-V"], text=True).strip(),
        inputs_sha256={str(p.relative_to(ROOT)): sha(p) for p in (
            FOLDS, RIDGE_DECISIONS, RIDGE_POINTS, BASE_DECISIONS, BASE_DETAILS, SWEEP,
            ARCHIVE.RESULTS / "placeability.csv",
        )},
        fits=0, builds=0, shortlist_rows=sum(map(len, pools.values())),
        prefixes_compared={model: len(rows) for model, rows in recorded.items()},
        by_program=by_program, changed_prefixes=changes,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", required=True, type=Path)
    args = parser.parse_args()
    require(len(os.sched_getaffinity(0)) == 1, "Pin the audit to one CPU")
    print(json.dumps(replay(args.yosys.resolve()), indent=2, allow_nan=False))
