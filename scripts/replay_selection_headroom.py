"""Replay a stock-cycle gate on follow-up builds using published receipts only."""

import argparse
import json
import math
import subprocess
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import replay_cycle_selection as cycle
import replay_hardware_shortlist as archive
from constant_multiply_probe import ProbeCache, screen

from hw.engine.cycle_cost import depends_on_input, estimated_cycles_saved, operations
from hw.engine.route_gate import competitive_stage, read_stock_baseline

RESULTS = archive.ROOT / "results"
TARGETED = RESULTS / "pace-targeted-area"
NATIVE = RESULTS / "pace-cycle-selection/native"
SHIFT_OPS = {"sll", "srl", "sra", "slli", "srli", "srai"}


@lru_cache(maxsize=4096)
def optimistic_speedup(formula, size, saved, stock_cycles, *, upper_bound=False, scalar_mul_runs=0):
    """Return the estimated cycle-only endpoint, or None when gating is disabled."""
    if stock_cycles is None or stock_cycles <= 0:
        return None
    if not upper_bound and any(node.value in SHIFT_OPS and depends_on_input(node.children[1])
           for node in operations(archive.parse_formula(formula))):
        return None
    gain = estimated_cycles_saved(formula, size, saved, upper_bound=upper_bound, scalar_mul_runs=scalar_mul_runs)
    if not 0 <= gain < stock_cycles:
        return None
    return stock_cycles / (stock_cycles - gain)


def next_build(remaining, stock_cycles, incumbent_speedup, *, upper_bound=False):
    """Take the first potential improvement in the screened order.

    Supply only unattempted, unskipped candidates in current screen order. The
    incumbent must be verified feasible, or 1.0 when retaining stock. Returns
    the next Candidate (if any) and the skipped prefix for removal and logging.
    """
    skipped = []
    for candidate in remaining:
        if incumbent_speedup <= 1:
            return candidate, skipped
        ceiling = optimistic_speedup(candidate.formula, candidate.size, candidate.saved, stock_cycles,
                                    upper_bound=upper_bound, scalar_mul_runs=candidate.scalar_mul_runs)
        if ceiling is None or ceiling >= incumbent_speedup:
            return candidate, skipped
        skipped.append({"candidate_id": candidate.identity, "formula": candidate.formula,
                        "estimated_cycle_only_speedup": ceiling, "incumbent_speedup": incumbent_speedup})
    return None, skipped


def run_policy(ordered, stock_cycles, cap, allowance, measure, *, adaptive, upper_bound=False):
    remaining = list(ordered)
    attempted, opened, skipped = [], [], []
    winner = None
    for _ in range(allowance):
        best = winner["speedup"] if winner else 1.0
        candidate, rejected = next_build(remaining, stock_cycles, best if adaptive else 1.0, upper_bound=upper_bound)
        skipped.extend(rejected)
        if candidate is None:
            break
        remaining = remaining[len(rejected) + 1:]
        outcome = measure(candidate)
        if outcome is None:
            attempted.append({"candidate_id": candidate.identity, "formula": candidate.formula,
                              "outcome": "unmeasured"})
            break
        opened.append(outcome)
        winner = archive.best(opened, cap)
        attempted.append({
            "candidate_id": candidate.identity, "formula": candidate.formula,
            "build": outcome["build"], "outcome": outcome.get("stage_stop") or archive.status(outcome, cap),
            "speedup": outcome.get("speedup"), "lut_delta": outcome.get("lut_delta"),
            "best_verified_so_far": winner["speedup"] if winner else 1.0,
        })

    complete = len(attempted) == len(opened)
    counts = Counter(entry["outcome"] for entry in attempted)
    best = winner["speedup"] if winner else 1.0
    return {
        "attempted": attempted, "skipped": skipped, "spent": len(attempted),
        "covered": len(opened), "complete": complete,
        "failed": counts["failed"], "infeasible": counts["over_budget"] + counts["stop_area"],
        "speedup": best if complete else None, "observed_best_speedup": best,
        "selected": winner["candidate_id"] if winner and complete else None,
    }


def compared(current, adaptive):
    covered = current["complete"] and adaptive["complete"]
    current_ids = {attempt["candidate_id"] for attempt in current["attempted"]}
    adaptive_ids = {attempt["candidate_id"] for attempt in adaptive["attempted"]}
    return {
        "current": current, "adaptive": adaptive,
        "new_requests": [r for r in adaptive["attempted"] if r["candidate_id"] not in current_ids],
        "original_requests_unreached": [
            r for r in current["attempted"] if r["candidate_id"] not in adaptive_ids
        ],
        "speedup_delta": round(adaptive["speedup"] - current["speedup"], 4) if covered else None,
    }


def verify_comparator(saved_row, current, probes):
    saved = saved_row["after"]
    for key in ("spent", "failed", "infeasible", "speedup", "selected"):
        assert saved[key] == current[key], (saved_row["program"], key)
    assert saved["attempted"] == [
        {key: a[key] for key in ("candidate_id", "formula", "outcome")} for a in current["attempted"]
    ]
    assert saved_row["probes"] == probes


def probe_summary(receipts):
    return {formula: {key: row.get(key) for key in ("status", "isolated_lut4", "elapsed_seconds")}
            for formula, row in receipts.items()}


def replay_archive(probe, *, upper_bound=False):
    inventory = archive.public_inventory()
    pools = archive.shortlist(inventory)
    sweep = archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")
    lookup = {(row["program"], row["formula"]): row for row in sweep}
    assert set(lookup) == {(c.program, c.formula) for pool in pools.values() for c in pool}
    baseline = {row["benchmark"]: row for row in archive.rows(archive.ROOT / "hw/results/baseline.csv")}
    points = cycle.model_points()
    isolated = cycle.isolated_training_labels()
    decisions = []

    def measure(candidate):
        return archive.open_build(candidate, lookup[candidate.program, candidate.formula], baseline)

    for program, pool in pools.items():
        offset, _ = cycle.overhead_fold(
            program, {c.formula for c in inventory if c.program == program}, sweep, isolated
        )
        public = cycle.corrected(pool, points, offset)
        stock_cycles = int(baseline[program]["cycles"])
        program_decisions = []
        for cap in archive.CAPS:
            for allowance in (1, 3):
                screened, receipts = screen(public, cap, allowance, offset, probe)
                ordered = archive.ranking(screened, "integrated_cycle", cap)
                current = run_policy(ordered, stock_cycles, cap, allowance, measure, adaptive=False)
                adaptive = run_policy(ordered, stock_cycles, cap, allowance, measure, adaptive=True, upper_bound=upper_bound)
                program_decisions.append({
                    "program": program, "cap": cap, "allowance": allowance,
                    "stock_cycles": stock_cycles, "probes": probe_summary(receipts),
                    **compared(current, adaptive),
                })

        # All decisions for this program are frozen before opening the shortlist oracle.
        outcomes = {c.identity: measure(c) for c in pool}
        for decision in program_decisions:
            cap = decision["cap"]
            oracle = archive.best(outcomes.values(), cap)
            oracle_speedup = oracle["speedup"] if oracle else 1.0
            decision["oracle_speedup"] = oracle_speedup
            for key in ("current", "adaptive"):
                decision[key]["oracle_gap"] = round(oracle_speedup - decision[key]["speedup"], 4)
            decision["skipped_actual_improvements"] = [
                {**record, "actual_speedup": outcomes[record["candidate_id"]]["speedup"]}
                for record in decision["adaptive"]["skipped"]
                if archive.best([outcomes[record["candidate_id"]]], cap)
                and outcomes[record["candidate_id"]]["speedup"] > record["incumbent_speedup"]
            ]
        decisions.extend(program_decisions)

    saved = json.loads((TARGETED / "decisions.json").read_text())
    assert saved["configuration"] == archive.CONFIG
    assert len(saved["decisions"]) == len(decisions)
    for historical, replay in zip(saved["decisions"], decisions):
        assert (historical["program"], historical["cap"], historical["build_allowance"]) == (
            replay["program"], replay["cap"], replay["allowance"]
        )
        verify_comparator(historical, replay["current"], replay["probes"])
    return decisions


def qrduino_points(spec, inventory):
    def read(path):
        return subprocess.check_output(
            ["git", "show", f"{spec['input_git_revision']}:{path}"], cwd=archive.ROOT
        )

    original = read(spec["prediction_path"])
    assert archive.digest(original) == spec["prediction_file_sha256"]
    resource = read(spec["prediction_path"].replace("v1.json", "resource.json"))
    with TemporaryDirectory() as directory:
        path = Path(directory) / "points.json"
        path.write_bytes(original)
        original_points = cycle.public_points(path, "qrduino", inventory)
        path.write_bytes(resource)
        resource_points = cycle.public_points(path, "qrduino", inventory)
    return original_points, resource_points


def placement_rows_inventory(rows, program):
    inventory = [
        archive.Candidate(program, row["formula"], archive.candidate_id(program, row["formula"]),
                          int(row["rank"]), int(row["placeable_sites_executed"]),
                          int(row["placeable_saved"]), None, int(row["size"]))
        for row in rows
    ]
    if not inventory or len(inventory) != len({c.identity for c in inventory}):
        raise ValueError("Expected a nonempty placement inventory with distinct candidate IDs")
    return inventory


def placement_inventory(path, program):
    return placement_rows_inventory([r for r in archive.rows(path) if r["program"] == program], program)


def replay_qrduino(probe, *, upper_bound=False):
    spec = json.loads((RESULTS / "pace-hardware-selection/pilot-spec.json").read_text())
    requests = json.loads((NATIVE / "requests.json").read_text())
    stock = json.loads((NATIVE / "stock.json").read_text())
    assert requests["config"] == stock["config"] == archive.CONFIG
    assert requests["placement_sha256"] == archive.digest((NATIVE / "placement.csv").read_bytes())
    assert requests["pilot_spec_sha256"] == archive.digest(
        (RESULTS / "pace-hardware-selection/pilot-spec.json").read_bytes()
    )
    program, cap, allowance = requests["program"], requests["cap"], requests["allowance"]
    assert program == "qrduino"
    stock_cycles = int(stock["stock"][program]["cycles"])
    inventory = placement_inventory(NATIVE / "placement.csv", program)
    original, resource = qrduino_points(spec, inventory)
    inventory = [replace(c, isolated_prediction=original.get(c.identity)) for c in inventory]
    pool = cycle.corrected(archive.shortlist(inventory)[program], resource, requests["median_offset"])
    screened, receipts = screen(pool, cap, allowance, requests["median_offset"], probe)
    ordered = archive.ranking(screened, "integrated_cycle", cap)
    assert [c.identity for c in ordered[:allowance]] == [
        pick["candidate_id"] for pick in requests["policies"]["integrated_cycle"]
    ]
    assert all(estimated_cycles_saved(c.formula, c.size, c.saved) == pick["estimated_cycles_saved"]
               for c, pick in zip(ordered, requests["policies"]["integrated_cycle"]))

    pilot = json.loads((NATIVE / "pilot.json").read_text())
    assert (pilot["configuration"], pilot["program"], pilot["cap"]) == (archive.CONFIG, program, cap)
    receipts_by_formula = {}
    for name in ("frequency", "area_merit"):
        for row in pilot["policies"][name]["attempts"]:
            receipts_by_formula[row["formula"]] = row
    assert len(receipts_by_formula) == pilot["physical_builds"]

    def measure(candidate):
        row = receipts_by_formula.get(candidate.formula)
        if row is None:
            return None
        return {**row, "candidate_id": candidate.identity, "verified": row["status"] == "verified",
                "build": cycle.singleton_id(candidate.formula)}

    current = run_policy(ordered, stock_cycles, cap, allowance, measure, adaptive=False)
    adaptive = run_policy(ordered, stock_cycles, cap, allowance, measure, adaptive=True, upper_bound=upper_bound)
    assert current["speedup"] == pilot["policies"]["integrated_cycle"]["best_verified"]
    return {"program": program, "cap": cap, "allowance": allowance, "stock_cycles": stock_cycles,
            "original_physical_builds": pilot["physical_builds"], "probes": probe_summary(receipts),
            **compared(current, adaptive)}


def summarize(decisions):
    cases = []
    for allowance in (1, 3):
        group = [r for r in decisions if r["allowance"] == allowance]
        row = {"allowance": allowance, "scenarios": len(group),
               "gains": sum(r["speedup_delta"] > 0 for r in group),
               "regressions": sum(r["speedup_delta"] < 0 for r in group),
               "ties": sum(r["speedup_delta"] == 0 for r in group),
               "actual_improvements_skipped": sum(len(r["skipped_actual_improvements"]) for r in group),
               "new_requests": sum(len(r["new_requests"]) for r in group),
               "original_requests_unreached": sum(len(r["original_requests_unreached"]) for r in group),
               "probe_requests_per_policy": sum(len(r["probes"]) for r in group)}
        for method in ("current", "adaptive"):
            attempted = [a for r in group for a in r[method]["attempted"]]
            row[method] = {
                "attempts": len(attempted), "unique_core_ids": len({a["build"] for a in attempted if a["build"]}),
                "attempt_outcomes": dict(sorted(Counter(a["outcome"] for a in attempted).items())),
                "at_oracle": sum(r[method]["oracle_gap"] == 0 for r in group),
                "beats_stock": sum(r[method]["speedup"] > 1 for r in group),
            }
        cases.append(row)
    return cases


def validate_completed_score(attempt, incumbent, cap):
    clocks = attempt.get("seed_mhz")
    if (
        attempt.get("verified") is not True
        or type(attempt.get("lut_delta")) is not int
        or not isinstance(clocks, list)
        or any(type(clock) not in (int, float) or not math.isfinite(clock) for clock in clocks)
    ):
        raise ValueError("Completed receipt needs verified timing and integer LUT delta")
    cycles, stock_cycles, stock_mhz = (attempt.get(key) for key in ("cycles", "stock_cycles", "stock_mhz"))
    stage = competitive_stage(stock_cycles, stock_mhz, incumbent, cap, cycles, attempt["lut_delta"], clocks)
    if stage != "verify":
        raise ValueError("Completed receipt needs a competitive ten-seed measurement")
    # The native report rounds only the final clamped-period score. Staged
    # receipts carry full-precision seed clocks and the stock CSV's clock.
    stock_period = 1000 / float(stock_mhz)
    candidate_period = max(stock_period, 1000 / median(clocks))
    expected = round(stock_cycles * stock_period / (cycles * candidate_period), 4)
    if attempt.get("speedup") != expected:
        raise ValueError("Completed speedup differs from measured cycles and ten seed clocks")


def live_decision(ordered, stock_cycles, cap, allowance, history, *, stock_mhz=None, upper_bound=False,
                  retained_input_root=False, stock_context=None, adaptive=True):
    """Validate the policy prefix and return one action using the supplied outcomes."""
    if not isinstance(history, list) or len(history) > allowance:
        raise ValueError("Attempts must be a chronological JSON list within the build allowance")
    ordered = list(ordered)
    consumed = 0
    incumbent = 1.0

    def measure(candidate):
        nonlocal consumed, incumbent
        if consumed == len(history):
            return None
        attempt = history[consumed]
        consumed += 1
        if not isinstance(attempt, dict) or attempt.get("candidate_id") != candidate.identity:
            raise ValueError(f"Attempt {consumed} must match requested candidate {candidate.identity}")
        if stock_context and any(attempt.get(key) != value for key, value in stock_context.items()):
            raise ValueError("The paid attempt must identify the same stock firmware and timed trace as its placements")
        if candidate.scalar_mul_runs and attempt.get("candidate_firmware_sha256") != candidate.candidate_firmware_sha256:
            raise ValueError("The paid attempt must identify the requested invariant multiply firmware")
        if not candidate.scalar_mul_runs and attempt.get("replacement_kind") == "invariant_mul":
            raise ValueError("Invariant multiply receipt cannot verify ordinary placement")
        if attempt.get("retained_input_root", False) is not retained_input_root:
            raise ValueError("Attempt and selection inventory use different firmware placement modes")
        verified = attempt.get("verified")
        if "action" in attempt:
            identity = (candidate.program, cap, cycle.singleton_id(candidate.formula), candidate.formula, incumbent)
            if tuple(attempt.get(k) for k in ("program", "cap", "build", "formula", "incumbent")) != identity:
                raise ValueError("Staged receipt belongs to another decision or incumbent")
            if stock_cycles is not None and attempt.get("stock_cycles") != stock_cycles:
                raise ValueError("Staged stock cycle count differs from selection")
            if stock_mhz is not None and (
                Fraction(str(attempt.get("stock_mhz"))) != Fraction(str(stock_mhz))
            ):
                raise ValueError("Staged stock clock differs from the matched selection baseline")
            action = attempt["action"]
            if action in ("stop_cycles", "stop_area", "stop_clock"):
                stage = competitive_stage(attempt["stock_cycles"], attempt["stock_mhz"], incumbent, cap,
                                          attempt["cycles"], attempt["lut_delta"], attempt["seed_mhz"])
                if stage != action or verified is True:
                    raise ValueError("Staged stopping reason differs from measured bounds")
                return {"candidate_id": candidate.identity, "formula": candidate.formula, "build": identity[2],
                        "verified": False, "lut_delta": attempt["lut_delta"], "stage_stop": stage}
            if action in ("failed_simulation", "native_error", "timeout"):
                verified = False
            elif action == "completed":
                validate_completed_score(attempt, incumbent, cap)
            elif action not in ("simulate", "map", "route", "verify"):
                raise ValueError("Unknown staged receipt action")
            elif action != "completed" and verified is not None:
                raise ValueError("Unfinished staged receipt cannot certify performance")
        elif stock_mhz is not None and verified is True:
            raise ValueError("Matched stock baseline requires staged measurements for verified attempts")
        if verified is None:
            if consumed < len(history):
                raise ValueError("A pending outcome must be the last attempt")
            return None
        if type(verified) is not bool:
            raise ValueError(f"Attempt {consumed} needs a boolean verified field")
        outcome = {"candidate_id": candidate.identity, "formula": candidate.formula,
                   "build": cycle.singleton_id(candidate.formula), "verified": verified}
        if verified:
            lut_delta, speedup = attempt.get("lut_delta"), attempt.get("speedup")
            if (type(lut_delta) is not int or type(speedup) not in (float, int)
                    or not math.isfinite(speedup) or speedup <= 0):
                raise ValueError(f"Verified attempt {consumed} needs integer lut_delta and positive speedup")
            outcome.update(lut_delta=lut_delta, speedup=speedup)
            if lut_delta <= cap:
                incumbent = max(incumbent, speedup)
        return outcome

    replay = run_policy(ordered, stock_cycles, cap, allowance, measure, adaptive=adaptive, upper_bound=upper_bound)
    if consumed != len(history):
        raise ValueError("History contains an attempt beyond the policy stopping point")
    action = {"status": "complete", "build_allowance": allowance,
              "requests_already_made": consumed, "outcomes_available": replay["covered"],
              "unrequested_build_slots": allowance - consumed,
              "observed_best_speedup": replay["observed_best_speedup"],
              "selected": replay["selected"], "skipped": replay["skipped"]}
    if any("action" in entry for entry in history):
        action["completed_stages"] = [{"candidate_id": row["candidate_id"], "outcome": row["outcome"]}
                                      for row in replay["attempted"] if row["outcome"] != "unmeasured"]
    if replay["complete"]:
        action["stopping_reason"] = "allowance_exhausted" if consumed == allowance else "no_remaining_candidates"
    else:
        identity = replay["attempted"][-1]["candidate_id"]
        candidate = next(c for c in ordered if c.identity == identity)
        gain = candidate.cycle_savings()
        request = {
            "candidate_id": candidate.identity, "formula": candidate.formula,
            "integrated_lut4_estimate": candidate.integrated_prediction, "estimated_cycles_saved": gain,
            "break_even_clock_drop_fraction": gain / stock_cycles if stock_cycles and 0 <= gain < stock_cycles else None,
            "gate_estimated_cycle_only_speedup": optimistic_speedup(candidate.formula, candidate.size,
                                                                    candidate.saved, stock_cycles, upper_bound=upper_bound,
                                                                    scalar_mul_runs=candidate.scalar_mul_runs),
        }
        if candidate.scalar_mul_runs:
            request.update(replacement_kind="invariant_mul", stock_executions=candidate.scalar_mul_runs,
                           retired_saved=0, candidate_firmware_sha256=candidate.candidate_firmware_sha256)
        if consumed == replay["covered"]:
            action.update(status="request_build", next_request=request)
        else:
            action.update(status="awaiting_outcome", pending_request=request)
    return action


def rank_next(args):
    rows = [row for row in archive.rows(args.placement) if row["program"] == args.program]
    inventory = placement_rows_inventory(rows, args.program)
    retained = cycle.retained_input_placement(rows)
    base_path = getattr(args, "base217_budget_screen", None)
    frequency = getattr(args, "placement_frequency", False)
    site_path = getattr(args, "invariant_mul_sites", None)
    if site_path is not None and not (base_path or frequency):
        raise ValueError("Choose placement frequency or the base217 budget screen for invariant multiply sites")
    pool = cycle.invariant_pool(inventory, rows, args.program, site_path, frequency=frequency)
    calibration_formulas = {c.formula for c in (*inventory, *pool)}
    offset = None
    if not frequency:
        offset, _ = cycle.overhead_fold(args.program, calibration_formulas,
                                        archive.rows(archive.RESULTS / "sweep-top10-placeable.csv"),
                                        cycle.isolated_training_labels())
    screen_info = {}
    if frequency:
        if args.original_points or args.resource_points or base_path:
            raise ValueError("The frequency policy uses only executed placement savings")
        ordered = archive.ranking(pool, "frequency", args.cap)
        receipts, screen_info = {}, {"policy": "placement_frequency"}
    elif base_path is not None:
        if args.original_points or args.resource_points:
            raise ValueError("Choose the base217 budget screen or the original/resource point pair")
        isolated, fingerprint = cycle.base_shadow_points(base_path, args.program, [*inventory, *pool], allow_empty_program=True)
        corrected = cycle.corrected(pool, isolated, offset)
        ordered = archive.ranking(corrected, "integrated_cycle_first", args.cap)
        deferred = [c for c in ordered if c.integrated_prediction is not None and c.integrated_prediction > args.cap]
        ordered = [c for c in ordered if c.integrated_prediction is None or c.integrated_prediction <= args.cap]
        receipts = {}
        screen_info = {"policy": "base217_budget_screen", "base_predictions_sha256": fingerprint,
                       "missing_points": [c.identity for c in corrected if c.identity not in isolated],
                       "predicted_over_cap": [
                           {"candidate_id": c.identity, "formula": c.formula, "integrated_point": c.integrated_prediction}
                           for c in deferred]}
    else:
        if args.original_points is None or args.resource_points is None:
            raise ValueError("Provide --original-points and --resource-points, or --base217-budget-screen")
        original = cycle.public_points(args.original_points, args.program, inventory)
        resource = cycle.public_points(args.resource_points, args.program, inventory)
        pool = archive.shortlist([replace(c, isolated_prediction=original.get(c.identity)) for c in inventory])[args.program]
        pool = cycle.corrected(pool, resource, offset)
        screened, receipts = screen(pool, args.cap, args.builds, offset, ProbeCache(args.probe_cache))
        ordered = archive.ranking(screened, "integrated_cycle", args.cap)
    history = json.loads(args.attempts.read_text()) if args.attempts else []
    stock_cycles, stock_mhz = args.stock_cycles, None
    stock_baseline = getattr(args, "stock_baseline", None)
    if stock_baseline is not None:
        baseline = read_stock_baseline(stock_baseline, args.program)
        if stock_cycles is not None and stock_cycles != int(baseline["cycles"]):
            raise ValueError("Explicit stock cycles differ from the matched baseline")
        stock_cycles, stock_mhz = int(baseline["cycles"]), baseline["fmax_mhz"]
    if base_path is not None and stock_cycles is None:
        raise ValueError("The base217 budget screen requires stock cycles or a matched stock baseline")
    upper_bound = base_path is not None or getattr(args, "cycle_upper_bound", False)
    stock_context = {key: rows[0][key] for key in ("stock_flat_sha256", "timed_pcs_sha256")} if site_path else {}
    decision = live_decision(ordered, stock_cycles, args.cap, args.builds, history, stock_mhz=stock_mhz,
                             upper_bound=upper_bound, retained_input_root=retained,
                             stock_context=stock_context, adaptive=not frequency or upper_bound)
    if retained:
        decision["retained_input_root"] = True
    if site_path is not None:
        decision["invariant_mul_sites_sha256"] = archive.digest(site_path.read_bytes())
        decision.update(stock_context)
    matched = {"stock_mhz": stock_mhz} if stock_mhz is not None else {}
    return {"program": args.program, "configuration": archive.CONFIG, "cap": args.cap,
            "stock_cycles": stock_cycles, "median_overhead": offset, **matched,
            "probes": probe_summary(receipts), **screen_info, **decision}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    replay = commands.add_parser("replay", help="Score the matched archive and the saved qrduino pilot")
    replay.add_argument("--output", type=Path, required=True)
    live = commands.add_parser("rank-next", help="Request one build from a screened shortlist")
    live.add_argument("--placement", type=Path, required=True)
    live.add_argument("--program", required=True)
    live.add_argument("--invariant-mul-sites", type=Path,
                      help="Include certified one-word replacements from hw.engine.find_invariant_multiply")
    live.add_argument("--placement-frequency", action="store_true",
                      help="Rank the same pool by executed retirement savings")
    live.add_argument("--original-points", type=Path)
    live.add_argument("--resource-points", type=Path)
    live.add_argument("--base217-budget-screen", type=Path, metavar="PREDICTIONS",
                      help="Use frozen base prediction points, defer predicted overshoots, and bound follow-up cycle savings")
    live.add_argument("--cap", type=int, required=True)
    live.add_argument("--builds", type=int, required=True, choices=(1, 2, 3))
    live.add_argument("--stock-cycles", type=int)
    live.add_argument("--stock-baseline", type=Path,
                      help="Matched stock CSV from route_gate.py; binds staged receipts to its cycle and clock values")
    live.add_argument("--attempts", type=Path, help="Chronological JSON array of requested builds and their outcomes")
    live.add_argument("--probe-cache", type=Path, default=TARGETED / "probes")
    live.add_argument("--output", type=Path, help="Write a new file or print to stdout when omitted")
    for command in (replay, live):
        command.add_argument("--cycle-upper-bound", action="store_true",
                             help="Use the maximum straight-line cycle estimate over shift operands and duplicated operations")
    args = parser.parse_args(argv)
    if args.mode == "replay":
        probe = ProbeCache(TARGETED / "probes")
        decisions = replay_archive(probe, upper_bound=args.cycle_upper_bound)
        payload = {"configuration": archive.CONFIG, "summary": summarize(decisions),
                   "decisions": decisions, "qrduino": replay_qrduino(probe, upper_bound=args.cycle_upper_bound)}
    else:
        if args.cap < 0:
            parser.error("cap must be nonnegative")
        if args.stock_cycles is not None and args.stock_cycles <= 0:
            parser.error("stock cycles must be positive")
        try:
            payload = rank_next(args)
        except (OSError, ValueError, OverflowError) as error:
            parser.error(str(error))
    if args.cycle_upper_bound or getattr(args, "base217_budget_screen", None) is not None:
        payload["headroom_rule"] = "Maximum savings in the straight-line PicoRV32 cycle model; clock ratio clamped at one"
    document = json.dumps(payload, indent=1, allow_nan=False)
    if args.output is None:
        print(document)
    else:
        with args.output.open("x") as stream:
            stream.write(document + "\n")


if __name__ == "__main__":
    main()
