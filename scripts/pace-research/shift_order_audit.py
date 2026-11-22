"""Check whether legal RV32 register shifts can change archived prebuild requests."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import replay_cycle_selection as cycle
from replay_selection_headroom import placement_inventory
from hw.engine.cycle_cost import (
    depends_on_input,
    estimated_cycles_saved,
    operations,
    reconciled_shift_placement,
    shift_steps,
)
from hw.isaforge.features import parse_formula

archive = cycle.archive
NATIVE = ROOT / "results/pace-cycle-selection/native"
WORKLOADS = ROOT / "results/selection-iterations/workloads"
STOCK_TABLE = ROOT / "hw/results/baseline.csv"
PLACEABILITY = archive.RESULTS / "placeability.csv"
SWEEP = archive.RESULTS / "sweep-top10-placeable.csv"


def read(path):
    return json.loads(path.read_text())


def file_digest(path):
    return archive.digest(path.read_bytes())


def eligible(candidate, placement_row):
    nodes = list(operations(parse_formula(candidate.formula)))
    shifts = [n for n in nodes if n.value in ("sll", "srl", "sra")]
    return (
        len(nodes) == candidate.size and len(shifts) == 1 and depends_on_input(shifts[0].children[1])
        and reconciled_shift_placement(placement_row)
    )


def audit(program, inventory, points, placement, stock, caps, basis, sweep, isolated):
    offset, _ = cycle.overhead_fold(program, {c.formula for c in inventory}, sweep, isolated)
    pool = cycle.corrected(archive.shortlist(inventory)[program], points, offset)
    placed = {r["formula"]: r for r in archive.rows(placement) if r["program"] == program}
    bounds = {}
    estimates, variable = {}, set()
    for c in pool:
        uniform = estimated_cycles_saved(c.formula, c.size, c.saved)
        estimates[c.identity] = uniform
        bounds[c.identity] = (uniform, uniform)
        if eligible(c, placed[c.formula]):
            runs = c.saved // (c.size - 1)
            bounds[c.identity] = (
                uniform + runs * (shift_steps(0) - 5),
                uniform + runs * (shift_steps(31) - 5),
            )
            variable.add(c.identity)
    scenarios = {}
    eligible_rows = {}
    for cap in caps:
        ranked = archive.ranking(pool, "integrated_cycle", cap)
        changed_first = []
        changed_prefix = []
        for i, earlier in enumerate(ranked[:3]):
            for later in ranked[i + 1:]:
                first, second = earlier.identity, later.identity
                if first not in variable and second not in variable:
                    continue
                extremes = {first: bounds[first][0], second: bounds[second][1]}
                pair = archive.ranking(
                    (earlier, later), "integrated_cycle", cap,
                    cycle_estimate=lambda c: extremes[c.identity],
                )
                if pair[0] == later:
                    changed_prefix.append([earlier.formula, later.formula])
                    if i == 0:
                        changed_first.append([earlier.formula, later.formula])
        scenarios[cap] = {
            "first_three": [c.formula for c in ranked[:3]],
            "possible_first_request_reversals": changed_first,
            "possible_first_three_reversals": changed_prefix,
        }
        for i, c in enumerate(ranked, 1):
            if c.identity not in variable:
                continue
            lo, hi = bounds[c.identity]
            row = eligible_rows.setdefault(c.identity, {
                "candidate_id": c.identity, "formula": c.formula,
                "finder_rank": c.finder_rank, "placeable_saved": c.saved,
                "uniform_cycles_saved": estimates[c.identity], "modeled_cycles_saved_range": [lo, hi],
                "break_even_clock_drop_fraction_range": [lo / stock, hi / stock],
                "integrated_rank_by_cap": {},
            })
            row["integrated_rank_by_cap"][cap] = i
    receipt = {
        "point_basis": basis, "placement_sha256": file_digest(placement), "stock_cycles": stock,
        "shortlist_count": len(pool), "potentially_profileable_candidates": list(eligible_rows.values()),
        "caps": list(scenarios),
    }
    for key in ("possible_first_request_reversals", "possible_first_three_reversals"):
        receipt[key] = {cap: row[key] for cap, row in scenarios.items() if row[key]}
    if basis == "resource_ridge_frozen_inference":
        receipt["first_three_at_250"] = scenarios[250]["first_three"]
    return receipt


def summarize():
    sweep = archive.rows(SWEEP)
    isolated = cycle.isolated_training_labels()
    panels = {}
    inventory = archive.public_inventory()
    points = cycle.model_points()
    stock = {r["benchmark"]: int(r["cycles"]) for r in archive.rows(STOCK_TABLE)}
    for program in sorted({c.program for c in inventory}):
        subset = [c for c in inventory if c.program == program]
        panels[program] = audit(
            program, subset, points, PLACEABILITY, stock[program], archive.CAPS,
            "resource_ridge_holdout", sweep, isolated,
        )

    spec = read(ROOT / "results/pace-hardware-selection/pilot-spec.json")
    revision = spec["input_git_revision"]
    resource_ref = f"{revision}:{spec['prediction_path'].replace('v1.json', 'resource.json')}"
    payload = subprocess.check_output(["git", "show", resource_ref], cwd=ROOT)
    with TemporaryDirectory() as tmp:
        points_path = Path(tmp) / "resource.json"
        points_path.write_bytes(payload)
        for program in ("qrduino", "picojpeg", "sglib-combined"):
            if program == "qrduino":
                placement = NATIVE / "placement.csv"
                stock_cycles = int(read(NATIVE / "stock.json")["stock"][program]["cycles"])
                archived_requests = read(NATIVE / "requests.json")
            else:
                placement = WORKLOADS / f"{program}-placement.csv"
                receipt = read(WORKLOADS / f"{program}-stock-and-sites.json")
                if (
                    receipt["placement_sha256"] != file_digest(placement)
                    or not receipt["stock_observer"]["reproduced_all_archived_finder_records"]
                    or receipt["unmatched_static_legal_sites_have_unknown_runs"]
                ):
                    raise ValueError(f"Incomplete stock placement snapshot for {program}")
                stock_cycles = receipt["stock"]["window_cycles"]
                archived_requests = read(WORKLOADS / f"{program}-requests.json")
                if archive.digest(payload) != archived_requests["isolated_point_sources_sha256"]["resource"]:
                    raise ValueError(f"Frozen area predictions differ for {program}")
            subset = placement_inventory(placement, program)
            points = cycle.public_points(points_path, program, subset)
            panel = audit(
                program, subset, points, placement, stock_cycles, (250,),
                "resource_ridge_frozen_inference", sweep, isolated,
            )
            previously_ranked = [entry["formula"] for entry in archived_requests["policies"]["integrated_cycle"]]
            if previously_ranked != panel["first_three_at_250"][:len(previously_ranked)]:
                raise ValueError(f"Integrated request prefix differs for {program}")
            panels[program] = panel

    return {
        "configuration": archive.CONFIG,
        "scope": (
            "Prebuild integrated cycle order, archived +100/+250/+500/+750 LUT4 caps "
            "and +250 LUT4 for QRduino, PicoJPEG and SGLIB combined."
        ),
        "method": (
            "Freeze integrated-area overshoot, placed savings and canonical formula. For each single "
            "input-dependent register shift with unambiguous expression size and reconciled placement counts, "
            "replace the uniform five shift iterations by zero or ten. For every baseline pair touching "
            "the first three, test whether the later candidate at its maximum can precede the earlier one "
            "at its minimum."
        ),
        "potentially_profileable_definition": (
            "Formula and placement checks only. An actual profile also needs matched stock bytes, "
            "a complete operand-bearing trace, and run/PC reconciliation."
        ),
        "holdout_area_ref": f"{cycle.MODEL_REV}:{cycle.MODEL}",
        "frozen_inference_ref": resource_ref,
        "frozen_inference_sha256": archive.digest(payload),
        "archived_stock_baseline_sha256": file_digest(STOCK_TABLE),
        "integrated_area_calibration_sweep_sha256": file_digest(SWEEP),
        "shortlist_rows": sum(panel["shortlist_count"] for panel in panels.values()),
        "potentially_profileable_rows": sum(len(panel["potentially_profileable_candidates"]) for panel in panels.values()),
        "cap_scenarios": sum(len(panel["caps"]) for panel in panels.values()),
        "first_request_reversals": sum(
            len(rows) for panel in panels.values() for rows in panel["possible_first_request_reversals"].values()
        ),
        "first_three_reversals": sum(
            len(rows) for panel in panels.values() for rows in panel["possible_first_three_reversals"].values()
        ),
        "workloads": panels,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    cycle.write_json(parser.parse_args().output, summarize())
