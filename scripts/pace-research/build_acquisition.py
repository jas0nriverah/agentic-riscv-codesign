"""Price a singleton build using the joint area errors and clocks of held-out calibration cores."""

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from math import fsum
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_hardware_shortlist as archive
from hw.engine.cycle_cost import estimated_cycles_saved

STUDY = ROOT / "results/cpu-node-pace"
PROTOCOL = "3d77d13bc5dc9229f6938969af664d92e3ed1a41"
POINTS_SHA256 = "b818442879d8bc3566fd7212e1a57f47d524630d8120d15d9c343b2e4431fcfb"
POLICIES = ("point", "point_with_bound", "empirical_gain")


@dataclass(frozen=True)
class Request:
    identity: str
    formula: str
    isolated: float | None
    point_delta: float | None
    cycles_saved: int
    optimistic_saved: int
    retired_saved: int


@dataclass(frozen=True)
class Observation:
    sampled_on: str
    core: str
    formula: str
    delta: int
    residual: float
    clock_ratio: float


def export_points():
    from exact_cache import candidate, load_index, predict, resolve

    pools = archive.shortlist(archive.public_inventory())
    requests = [candidate(c.program, c.formula) for pool in pools.values() for c in pool]
    model = predict.load("base")
    columns, index, hashes = load_index(model)
    hits = [r for r in requests if r["formula"] in index]
    matrix = predict.matrix(hits, resolve(hits, columns, index))
    values, _ = predict.predict(hits, matrix, "base", {"base": model})
    points = {r["candidate_id"]: r["predicted_lut4"] for r in values}
    return dict(model_sha256=predict.MODELS["base"][0], cache_sha256=hashes, requests=[
        {**r, "isolated_lut4": points.get(r["candidate_id"])} for r in requests])


def pick(remaining, samples, stock_cycles, cap, incumbent, policy):
    """Only public requests, calibration data and the already-paid incumbent enter this decision."""
    def point_key(c):
        excess = max(0, c.point_delta - cap) if c.point_delta is not None else 0
        return excess, -c.cycles_saved, -c.retired_saved, c.formula

    ordered = sorted(remaining, key=point_key)
    if policy == "point":
        return (ordered[0], None) if ordered else (None, None)
    if policy == "point_with_bound":
        choice = next((c for c in ordered if incumbent <= 1 or
                       stock_cycles / (stock_cycles - c.optimistic_saved) >= incumbent), None)
        return choice, None
    if policy != "empirical_gain" or not samples:
        raise ValueError("Unknown policy or missing calibration")
    winner, best_gain = None, 0.0
    for c in ordered:
        projected = stock_cycles / (stock_cycles - c.cycles_saved)
        gains = []
        for s in samples:
            area = s.delta if c.isolated is None else c.isolated + s.residual
            if area <= cap:
                gains.append(max(0, projected * s.clock_ratio - incumbent))
        mean = fsum(gains) / len(samples)
        if mean > best_gain:
            winner, best_gain = c, mean
    return winner, best_gain


def calibrate(program, excluded, pools, points, baseline, measure):
    seen = {}
    for other, pool in sorted(pools.items()):
        if other == program:
            continue
        for c in pool:
            point = points[c.identity]
            if c.formula in excluded or point is None:
                continue
            o = measure(c)
            if not o["verified"]:
                continue
            ratio = min(1.0, o["fmax_mhz"] / float(baseline[other]["fmax_mhz"]))
            s = Observation(other, o["build"], c.formula, o["lut_delta"], o["lut_delta"] - point, ratio)
            previous = seen.setdefault(s.core, s)
            if (s.formula, s.delta, s.residual, s.clock_ratio) != (
                    previous.formula, previous.delta, previous.residual, previous.clock_ratio):
                raise ValueError(f"Conflicting measurements for {s.core}")
    excluded_cores = {archive.digest(json.dumps([f]).encode())[:12] for f in excluded}
    if excluded_cores & seen.keys() or not seen:
        raise ValueError(f"Invalid calibration fold for {program}")
    return list(seen.values())


def trial(pool, samples, stock_cycles, cap, allowance, policy, measure):
    remaining = list(pool)
    attempts = []
    incumbent = 1.0
    winner = None
    while remaining and len(attempts) < allowance:
        c, predicted_gain = pick(remaining, samples, stock_cycles, cap, incumbent, policy)
        if c is None:
            break
        o = measure(c.identity)
        status = archive.status(o, cap)
        attempts.append(dict(candidate_id=c.identity, core=o["build"], status=status,
                             predicted_mean_improvement=predicted_gain))
        if status == "feasible_faster" and o["speedup"] > incumbent:
            incumbent, winner = o["speedup"], o["build"]
        remaining.remove(c)
    return dict(attempts=attempts, spent=len(attempts), incumbent=incumbent, winner=winner,
                stopped_early=bool(remaining) and len(attempts) < allowance)


def replay(point_path):
    payload = point_path.read_bytes()
    if archive.digest(payload) != POINTS_SHA256:
        raise ValueError("Unexpected point table. Reproduce it with --export-points.")
    doc = json.loads(payload)
    frozen = json.loads((STUDY / "base217-cycle-first-shortlist.json").read_bytes())
    coverage = json.loads((STUDY / "portable-inference/exact-cache.json").read_bytes())
    if doc["model_sha256"] != frozen["model_sha256"] or doc["cache_sha256"] != coverage["cache_sources_sha256"]:
        raise ValueError("Different frozen estimator or feature cache")
    inventory = archive.public_inventory()
    pools = archive.shortlist(inventory)
    short = [c for pool in pools.values() for c in pool]
    if [(c.program, c.identity, c.formula) for c in short] != [
            (r["benchmark"], r["candidate_id"], r["formula"]) for r in doc["requests"]]:
        raise ValueError("Frozen predictions differ from the public shortlist identities")
    points = {r["candidate_id"]: r["isolated_lut4"] for r in doc["requests"]}
    base = {r["benchmark"]: r for r in archive.rows(ROOT / "hw/results/baseline.csv")}
    sweep = {(r["program"], r["formula"]): r for r in archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")}
    folds = json.loads((ROOT / "results/pace-cycle-selection/folds.json").read_bytes())
    index = {c.identity: c for c in short}

    @lru_cache(maxsize=None)
    def measure(c):
        return archive.open_build(c, sweep[c.program, c.formula], base)

    report = {}
    totals = {(n, method): Counter() for n in (1, 3) for method in POLICIES}
    for program, pool in pools.items():
        excluded = {c.formula for c in inventory if c.program == program}
        samples = calibrate(program, excluded, pools, points, base, measure)
        offset = folds[program]["median_offset"]
        known = [Request(c.identity, c.formula, points[c.identity],
                         max(0.0, points[c.identity] + offset) if points[c.identity] is not None else None,
                         estimated_cycles_saved(c.formula, c.size, c.saved),
                         estimated_cycles_saved(c.formula, c.size, c.saved, upper_bound=True), c.saved) for c in pool]
        stock_cycles = int(base[program]["cycles"])
        if any(not 0 <= c.cycles_saved <= c.optimistic_saved < stock_cycles for c in known):
            raise ValueError("Invalid stock-cycle model")
        decisions = []
        for cap in archive.CAPS:
            for n in (1, 3):
                arms = {method: trial(known, samples, stock_cycles, cap, n, method,
                                      lambda ident: measure(index[ident])) for method in POLICIES}
                # The oracle and baseline parity audit are outside all three policy functions.
                oracle = archive.best([measure(c) for c in pool], cap)
                best = oracle["speedup"] if oracle else 1.0
                control = next(r["cycle_first"] for r in frozen["decisions_by_program"][program]
                               if r["cap"] == cap and r["allowance"] == n)
                if ([a["candidate_id"] for a in arms["point"]["attempts"]] !=
                        [a["candidate_id"] for a in control["attempts"]] or arms["point"]["incumbent"] != control["score"]):
                    raise ValueError("Point baseline failed to reproduce")
                for method, arm in arms.items():
                    arm["oracle_gap"] = round(best - arm["incumbent"], 4)
                    tally = totals[n, method]
                    tally.update(scenarios=1, spent=arm["spent"], oracle_matches=(arm["oracle_gap"] == 0),
                                 ended_at_stock=arm["incumbent"] == 1, stopped_early=arm["stopped_early"],
                                 early_stop_below_oracle=arm["stopped_early"] and arm["oracle_gap"] > 0)
                    tally.update(a["status"] for a in arm["attempts"])
                decisions.append(dict(cap=cap, allowance=n, oracle=best, oracle_core=oracle and oracle["build"], **arms))
        report[program] = dict(candidates=[asdict(c) for c in known],
                               calibration=[asdict(s) for s in samples], decisions=decisions)
    return dict(protocol_commit=PROTOCOL, workload=archive.CONFIG, primary_unit="one physical singleton per request",
                inputs_sha256={p.name: archive.digest(p.read_bytes()) for p in
                               (point_path, STUDY / "base217-cycle-first-shortlist.json",
                                ROOT / "results/pace-cycle-selection/folds.json", archive.RESULTS / "placeability.csv",
                                archive.RESULTS / "sweep-top10-placeable.csv", ROOT / "hw/results/baseline.csv")},
                programs=report, totals={str(n): {m: dict(totals[n, m]) for m in POLICIES} for n in (1, 3)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--export-points", action="store_true")
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    print(json.dumps(export_points() if args.export_points else replay(args.replay), indent=1, allow_nan=False))
