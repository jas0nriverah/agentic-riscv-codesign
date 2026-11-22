"""Replay one stock-derived seed order against the existing exact median gate."""

import csv
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from replay_staged_routing import replay
from hw.engine.route_gate import SEEDS, feasible_score, read, read_stock_baseline

RESULTS = ROOT / "results"
CRITICAL_PATHS = ROOT / "hw/dryrun/critical_paths.csv"
BASELINE = ROOT / "hw/results/baseline.csv"
FREQUENCY = RESULTS / "pace-cycle-selection/decisions.json"
CYCLE_FIRST = RESULTS / "cpu-node-pace/base217-cycle-first-shortlist.json"
INVENTORY = RESULTS / "pace-hardware-selection/candidates.json"


def stock_order(clocks):
    if set(clocks) != set(SEEDS) or any(not clock.is_finite() or clock <= 0 for clock in clocks.values()):
        raise ValueError("Expected one valid stock clock for every archived seed")
    return tuple(sorted(clocks, key=lambda seed: (clocks[seed], seed)))


def archived_stock_clocks():
    with CRITICAL_PATHS.open(newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["core"] == "stock"]
    clocks = {int(r["seed"]): Decimal(r["fmax_mhz"]) for r in rows}
    if len(rows) != len(SEEDS):
        raise ValueError("Expected ten stock route rows")
    return clocks


def published_scenarios():
    for row in read(FREQUENCY)["decisions"]:
        if row["policy"] == "frequency":
            yield "frequency", row, row["attempted"], row["speedup"], row["selected"]
    for rows in read(CYCLE_FIRST)["decisions_by_program"].values():
        for row in rows:
            outcome = row["cycle_first"]
            yield "base217_cycle_first", row, outcome["attempts"], outcome["score"], outcome["winner"]


@lru_cache(None)
def load_report(core):
    return read(ROOT / "hw/engine/results/builds" / (core + ".json"))


def exhaustive(lookup, requests, stock, program, cap):
    best, winner = 1.0, None
    scores = []
    for identity, core in requests:
        candidate = lookup[identity]
        if candidate["program"] != program or not candidate["verified"] or candidate["failure"]:
            raise ValueError("Expected a verified candidate for the archived program")
        score = candidate["speedup"]
        if candidate["lut_delta"] <= cap:
            if feasible_score(load_report(core), stock, program, cap) != max(1, score):
                raise ValueError("Published candidate score disagrees with its archived build")
            if score > best or (
                winner is not None and score == best and candidate["formula"] < lookup[winner]["formula"]
            ):
                best, winner = score, identity
        scores.append(best)
    return best, winner, scores


def run_order(program, cap, stock, requests, order, expected):
    def archive_clock(core, report, index):
        return report["fmax_mhz"]["per_seed"][str(order[index - 1])]

    result = replay(program, cap, stock, requests, load_report, archive_clock, rounded=True)
    if [a["after"] for a in result["attempts"]] != expected:
        raise ValueError("Gate changed an exhaustive prefix incumbent")
    return [
        {
            "action": a["action"],
            "mapped": a["opened_lut_delta"] is not None,
            "routed_seeds": len(a["opened_seed_mhz"]),
        }
        for a in result["attempts"]
    ]


def counts(scenarios, name, order):
    attempts = []
    all_cores, eligible_cores, mapped_cores, routes = set(), set(), set(), set()
    for scenario in scenarios:
        for core, attempt in zip(scenario["cores"], scenario[name], strict=True):
            attempts.append(attempt)
            all_cores.add(core)
            if attempt["mapped"]:
                mapped_cores.add(core)
            if attempt["routed_seeds"]:
                eligible_cores.add(core)
                routes.update((core, seed) for seed in order[:attempt["routed_seeds"]])
    eligible = sum(bool(a["routed_seeds"]) for a in attempts)
    return {
        "scenarios": len(scenarios),
        "charged_attempts": len(attempts),
        "mapping_attempts": sum(a["mapped"] for a in attempts),
        "route_eligible_attempts": eligible,
        "completed_route_attempts": sum(a["routed_seeds"] == len(SEEDS) for a in attempts),
        "all_attempt_seed_slots": len(attempts) * len(SEEDS),
        "eligible_attempt_seed_slots": eligible * len(SEEDS),
        "seed_openings": sum(a["routed_seeds"] for a in attempts),
        "distinct_cores_attempted": len(all_cores),
        "distinct_cores_mapped": len(mapped_cores),
        "distinct_route_eligible_cores": len(eligible_cores),
        "distinct_all_core_seed_pairs": len(all_cores) * len(SEEDS),
        "distinct_eligible_core_seed_pairs": len(eligible_cores) * len(SEEDS),
        "distinct_core_seed_pairs_opened": len(routes),
    }


def compare(scenarios, orders):
    totals = {name: counts(scenarios, name, order) for name, order in orders.items()}
    for key in ("mapping_attempts", "route_eligible_attempts", "eligible_attempt_seed_slots",
                "distinct_cores_mapped", "distinct_eligible_core_seed_pairs"):
        if totals["ascending"][key] != totals["stock_slowest_first"][key]:
            raise ValueError("Seed order changed work before routing")
    differences = [
        sum(a["routed_seeds"] - b["routed_seeds"]
            for a, b in zip(row["ascending"], row["stock_slowest_first"], strict=True))
        for row in scenarios
    ]
    return {
        **totals,
        "scenarios_with_fewer_seed_openings": sum(d > 0 for d in differences),
        "scenarios_with_equal_seed_openings": differences.count(0),
        "scenarios_with_more_seed_openings": sum(d < 0 for d in differences),
        "attempt_seed_openings_saved": sum(differences),
        "distinct_core_seed_pairs_saved": (totals["ascending"]["distinct_core_seed_pairs_opened"]
                                          - totals["stock_slowest_first"]["distinct_core_seed_pairs_opened"]),
    }


def run():
    clocks = archived_stock_clocks()
    orders = {"ascending": tuple(SEEDS), "stock_slowest_first": stock_order(clocks)}
    lookup = {r["candidate_id"]: r for r in read(INVENTORY)}
    scenarios = []
    for policy, published, attempts, published_score, published_winner in published_scenarios():
        program, cap = published["program"], published["cap"]
        stock = read_stock_baseline(BASELINE, program)
        if (abs(median(clocks.values()) - Decimal(stock["fmax_mhz"])) > Decimal("0.005")
                or min(clocks.values()) != Decimal(stock["fmax_min_mhz"])
                or max(clocks.values()) != Decimal(stock["fmax_max_mhz"])):
            raise ValueError("Stock seed archive disagrees with the matched baseline")
        requests = [(a["candidate_id"], lookup[a["candidate_id"]]["build"]) for a in attempts]
        best, winner, prefixes = exhaustive(lookup, requests, stock, program, cap)
        if (best, winner) != (published_score, published_winner):
            raise ValueError("Exhaustive replay disagrees with the published endpoint")
        scenarios.append({
            "policy": policy, "program": program, "cap": cap, "allowance": published["allowance"],
            "candidate_ids": [identity for identity, _ in requests], "cores": [core for _, core in requests],
            "winner": winner, "published_score": best, "shared_prefix_incumbents": prefixes,
            **{name: run_order(program, cap, stock, requests, order, prefixes) for name, order in orders.items()},
        })
    return {
        "scope": "Frozen original-archive prefixes for unscreened frequency and base217 cycle-first "
                 "(predicted overshoot, estimated cycle savings, retired savings, formula). Same cap, "
                 "request sequence, stock fallback and four-decimal verified score within each comparison.",
        "method": "One variant uses matched stock Fmax ascending, ties by seed number. Both use "
                  "competitive_stage with rounded_mhz=True for the archived two-decimal candidate clocks. "
                  "The published stock baseline and ten-seed certification are unchanged. Incumbent "
                  "and winner reconcile with the published endpoint, and every attempt's incumbent "
                  "matches full-measurement replay under both orders.",
        "counting": "Attempt counts charge repeated requests separately. Distinct counts take the union "
                    "of archived physical (build, seed) pairs within each displayed group and assume "
                    "reuse. Eligible denominators include candidates passing the same initial cycle "
                    "and area checks. All-attempt denominators also include those rejected before routing. "
                    "Matched stock seed results are already available and excluded from candidate counts. "
                    "Zero new hardware builds or routes.",
        "sources": [str(path.relative_to(ROOT)) for path in (CRITICAL_PATHS, BASELINE, FREQUENCY, CYCLE_FIRST, INVENTORY)]
                   + ["hw/engine/results/builds/<core>.json"],
        "stock_mhz_by_seed": {seed: str(clock) for seed, clock in clocks.items()},
        "seed_orders": orders,
        "totals": {
            "combined": compare(scenarios, orders),
            **{policy: {
                "combined_allowances": compare([r for r in scenarios if r["policy"] == policy], orders),
                "by_allowance": {str(n): compare(
                    [r for r in scenarios if r["policy"] == policy and r["allowance"] == n], orders
                ) for n in (1, 3)},
            } for policy in ("frequency", "base217_cycle_first")},
        },
        "scenarios": scenarios,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, allow_nan=False))
