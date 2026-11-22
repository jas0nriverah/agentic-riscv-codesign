"""Compare the two headroom rules and their actual staged costs on archived builds."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from hw.engine.cycle_cost import estimated_cycles_saved
import replay_cycle_selection as cycle
from replay_selection_headroom import placement_inventory

RESULTS = ROOT / "results"


def read(path):
    return json.loads(path.read_text())


def stock_observations(points):
    directory = RESULTS / "cpu-node-pace/stock-shifts"
    checks = []
    for program, csv_path in (("edn", cycle.archive.RESULTS / "placeability.csv"),
                              ("huffbench", cycle.archive.RESULTS / "placeability.csv"),
                              ("qrduino", RESULTS / "pace-cycle-selection/native/placement.csv")):
        inventory = placement_inventory(csv_path, program)
        placed = {cycle.archive.candidate_id(program, r["formula"]): r for r in cycle.archive.rows(csv_path)
                  if r["program"] == program}
        pool = cycle.archive.shortlist(inventory)[program]
        estimates, provenance = cycle.stock_cycle_profile(
            directory / f"{program}-profile.json", directory / f"{program}-source.json", program,
            cycle.archive.digest(csv_path.read_bytes()), placed, inventory, pool)
        for row in points:
            if row["program"] != program:
                continue
            ident = cycle.archive.candidate_id(program, row["formula"])
            if provenance["candidates"].get(ident, {}).get("status") != "profiled":
                continue
            checks.append({"program": program, "formula": row["formula"], "candidate_id": ident,
                           "uniform_cycles_saved": estimated_cycles_saved(row["formula"], row["size"],
                                                                         row["placeable_saved"]),
                           "profiled_cycles_saved": estimates[ident], "actual_cycles_saved": row["actual_cycles_saved"]})
    return checks


def profile_sensitive_gates(bounded):
    """Check each reached adaptive gate in the frozen ordering, before opening its candidate."""
    panels = read(RESULTS / "cpu-node-pace/stock-shifts/prebuild-order-audit.json")["workloads"]
    events = []
    scenarios = [*bounded["decisions"], bounded["qrduino"]]
    for scenario in scenarios:
        program = scenario["program"]
        stock = scenario["stock_cycles"]
        eligible = {row["candidate_id"]: row for row in panels[program]["potentially_profileable_candidates"]}
        active = []
        incumbent = 1.0
        for row in scenario["adaptive"]["attempted"]:
            if incumbent > 1:
                active.append((row, incumbent, "attempt"))
            if row["outcome"] == "unmeasured":
                break
            incumbent = row["best_verified_so_far"]
        active.extend((row, row["incumbent_speedup"], "skip") for row in scenario["adaptive"]["skipped"])
        for row, incumbent, decision in active:
            candidate = eligible.get(row["candidate_id"])
            if candidate is None:
                continue
            lo, hi = candidate["modeled_cycles_saved_range"]
            if not 0 <= lo <= hi < stock:
                raise ValueError("Undefined ceiling for profiled candidate")
            low, high = stock / (stock - lo), stock / (stock - hi)
            if (high >= incumbent) != (decision == "attempt"):
                raise ValueError("Shift upper bound disagrees with recorded decision")
            events.append({"program": program, "cap": scenario["cap"], "allowance": scenario["allowance"],
                           "candidate_id": row["candidate_id"], "decision": decision, "incumbent": incumbent,
                           "min_speedup_ceiling": low, "max_speedup_ceiling": high,
                           "sensitive_to_operands": low < incumbent <= high})
    return {"scenarios": len(scenarios), "reached_eligible_gates": events,
            "sensitive_count": sum(event["sensitive_to_operands"] for event in events)}


def summarize(bounded, staged):
    old = read(RESULTS / "selection-iterations/headroom/replay.json")
    old_stages = read(RESULTS / "selection-iterations/routing/decisions.json")
    changes, programs = [], {}
    for a, b in zip(old["decisions"], bounded["decisions"], strict=True):
        key = {k: a[k] for k in ("program", "cap", "allowance")}
        if any(b[k] != v for k, v in key.items()) or a["current"] != b["current"]:
            raise ValueError("Unequal program, cap, allowance or fixed-prefix baseline")
        before, after = a["adaptive"], b["adaptive"]
        tally = programs.setdefault(key["program"], Counter())
        tally["scenarios"] += 1
        tally["same_endpoint"] += before["speedup"] == after["speedup"]
        if before["attempted"] != after["attempted"]:
            changes.append({**key, "before": before, "after": after})
            tally["changed_prefix"] += 1

    points = read(RESULTS / "pace-cycle-selection/points.json")
    native = RESULTS / "pace-cycle-selection/native"
    stock = int(read(native / "stock.json")["stock"]["qrduino"]["cycles"])
    requests = read(native / "requests.json")["policies"]["frequency"]
    outcomes = read(native / "pilot.json")["policies"]["frequency"]["attempts"]
    for request, outcome in zip(requests, outcomes, strict=True):
        if request["formula"] != outcome["formula"] or outcome["status"] != "verified":
            raise ValueError("Unexpected QR measurement")
        points.append({**request, "program": "qrduino", "placeable_saved": request["saved"],
                       "actual_cycles_saved": stock - outcome["cycles"]})

    checks, unequal = Counter(), []
    for row in points:
        upper = estimated_cycles_saved(row["formula"], row["size"], row["placeable_saved"], upper_bound=True)
        actual = row["actual_cycles_saved"]
        checks["measured"] += 1
        checks["matched"] += actual == upper
        checks["above_bound"] += actual > upper
        if actual != upper:
            unequal.append({"program": row["program"], "formula": row["formula"],
                            "actual_cycles_saved": actual, "modeled_upper": upper})
    stages = {n: {"before": v, "after": staged["adaptive_totals"][n]}
              for n, v in old_stages["adaptive_totals"].items()}
    return {"configuration": bounded["configuration"], "by_program": programs,
            "changed_archive_decisions": changes, "staged_costs": stages,
            "adaptive_operand_sensitivity": profile_sensitive_gates(bounded),
            "qrduino": {"before": old["qrduino"]["adaptive"], "after": bounded["qrduino"]["adaptive"]},
            "post_replay_measurement_check": {**checks, "unequal": unequal,
                                              "matched_stock_profiles": stock_observations(points)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bounded", type=Path)
    parser.add_argument("staged", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(read(args.bounded), read(args.staged)), indent=2, allow_nan=False))
