"""Certify route-count limits on the realized empirical acquisition prefixes."""

import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path

from acquisition_stage_costs import archive, physical, stages, ROOT
from hw.engine.route_gate import SEEDS, competitive_stage, feasible_score


def clock_order(core):
    values = physical(core)["fmax_mhz"]["per_seed"]
    return sorted(SEEDS, key=lambda seed: (values[str(seed)], seed))


def run_prefix(program, cap, stock, requests, slow_first):
    def clock(core, report, number):
        seed = clock_order(core)[number - 1] if slow_first else number
        return report["fmax_mhz"]["per_seed"][str(seed)]

    return stages(program, cap, stock, requests, physical, clock, True)


def terminal_bound(program, cap, stock, core, incumbent):
    report = physical(core)
    cycles = report["programs"][program]["cycles"]
    area = report["luts"]["delta"]

    def gate(clocks):
        return competitive_stage(int(stock["cycles"]), stock["fmax_mhz"], incumbent, cap, cycles, area, clocks,
                                 rounded_mhz=True)

    start = gate([])
    if start in ("stop_cycles", "stop_area"):
        return 0, start
    if start != "route":
        raise ValueError(f"Unsupported initial gate {start}")
    values = report["fmax_mhz"]["per_seed"]
    # Each set of six directly tests whether any permutation could stop at six.
    # A stop at seven through nine has a six-member subset with the same two
    # middle clocks, obtained by retaining the six slowest already observed.
    six_stops = any(gate([values[str(seed)] for seed in group]) == "stop_clock"
                    for group in combinations(SEEDS, 6))
    slow = [values[str(seed)] for seed in clock_order(core)[:6]]
    if six_stops != (gate(slow) == "stop_clock"):
        raise ValueError("Slowest six did not realize the combinatorial bound")
    return (6, "stop_clock") if six_stops else (10, "verify")


def audit(decisions, original):
    bought = json.loads(decisions.read_bytes())
    archived = json.loads(original.read_bytes())
    digest = archive.digest(decisions.read_bytes())
    if digest != archived["decisions_sha256"]:
        raise ValueError("Stage costs are from a different acquisition replay")
    baseline = {r["benchmark"]: r for r in archive.rows(ROOT / "hw/results/baseline.csv")}
    trials, totals, by_program = [], Counter(), {}
    for program, rec in bought["programs"].items():
        subtotal = Counter()
        for d in rec["decisions"]:
            if d["allowance"] != 3:
                continue
            arm, cap, stock = d["empirical_gain"], d["cap"], baseline[program]
            requests = [(a["candidate_id"], a["core"]) for a in arm["attempts"]]
            cores = [core for _, core in requests]
            if len(cores) != len(set(cores)):
                raise ValueError("Prefix contains repeated physical core")
            scores = {}
            for core in cores:
                report = physical(core)
                scores[core] = (feasible_score(report, stock, program, cap)
                                if report["luts"]["delta"] <= cap else None)
            best = max([1.0, *(s for s in scores.values() if s is not None)])
            winner = arm["winner"]
            if best != arm["incumbent"] or (winner is None and best != 1) or (winner and scores[winner] != best):
                raise ValueError("Published prefix winner differs from fully verified scores")
            tied = [c for c in cores if scores[c] == best] if best > 1 else []
            reordered = sorted(requests, key=lambda row: row[1] != winner) if winner else requests
            witness = {}
            for name, order, slow in (("original", requests, False), ("winner_first", reordered, False),
                                      ("winner_and_slowest_first", reordered, True)):
                replay = run_prefix(program, cap, stock, order, slow)
                if replay["best"] != best or len(replay["attempts"]) != len(requests):
                    raise ValueError("Endpoint or charged prefix changed")
                rows = []
                for a in replay["attempts"]:
                    score = scores[a["core"]]
                    if a["action"] != "verify" and score is not None and score > a["before"]:
                        raise ValueError("Route gate pruned a competitive full score")
                    if a["after"] > a["before"] and (a["action"] != "verify" or len(a["opened_seed_mhz"]) != 10):
                        raise ValueError("Unverified score promoted")
                    rows.append(dict(core=a["core"], routes=len(a["opened_seed_mhz"]), action=a["action"]))
                witness[name] = rows
            original_case, = (r["empirical_gain"] for r in archived["programs"][program]
                              if r["allowance"] == 3 and r["cap"] == cap)
            if witness["original"] != original_case["stages"]:
                raise ValueError("Could not reproduce published gate actions")
            bounds = {core: terminal_bound(program, cap, stock, core, best) for core in cores}
            # Free stock requires no winning route. For a faster endpoint at least
            # one of the tied winners must be verified under all ten seeds.
            mins = {w: 10 + sum(n for c, (n, _) in bounds.items() if c != w) for w in tied}
            minimum = min(mins.values()) if mins else sum(n for n, _ in bounds.values())
            counts = {name: sum(row["routes"] for row in rows) for name, rows in witness.items()}
            if counts["winner_and_slowest_first"] != minimum:
                raise ValueError("Realized named winner does not attain the possible tied-winner lower bound")
            if winner and witness["winner_and_slowest_first"][0] != {"core": winner, "routes": 10, "action": "verify"}:
                raise ValueError("Winner lacks first-position ten-seed verification")
            for row in witness["winner_and_slowest_first"]:
                core = row["core"]
                if core != winner and (row["routes"], row["action"]) != bounds[core]:
                    raise ValueError("Losing candidate differs from gate lower bound")
            subtotal.update(counts)
            subtotal.update(trials=1, charged=len(cores), winners=int(best > 1), stock_only=int(best == 1))
            trials.append(dict(program=program, cap=cap, best=best, winner=winner, tied_faster_winners=tied,
                               full_feasible_scores=scores, routes=counts, stages=witness,
                               minimum_routes_by_core={c: 10 if c == winner else bounds[c][0] for c in cores},
                               minimum_routes=minimum))
        totals.update(subtotal)
        by_program[program] = dict(subtotal)
    if totals["original"] != archived["totals"]["3"]["empirical_gain"]["individual_routes"]:
        raise ValueError("Archive route count differs")
    return dict(decisions_sha256=digest, stage_costs_sha256=archive.digest(original.read_bytes()),
                scope="Fixed charged prefixes, physical cache reset for each program and cap. Archived rounded clocks.",
                totals=dict(totals), by_program=by_program, trials=trials)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    folder = ROOT / "results/cpu-node-pace/build-acquisition"
    p.add_argument("--decisions", type=Path, default=folder / "decisions.json")
    p.add_argument("--stages", type=Path, default=folder / "stage-costs.json")
    args = p.parse_args()
    print(json.dumps(audit(args.decisions, args.stages), indent=1))
