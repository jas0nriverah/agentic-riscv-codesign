"""Retrospective single-slot PicoRV32 replay. Run from any working directory."""
import argparse
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.isaforge.features import candidate_id, parse_formula
from hw.isaforge.rtl import generate_rtl

RESULTS = ROOT / "hw/engine/results"
AREA_REV = "225b9d9fa5f0114a120e5e23bb08566cc181d994"
CAPS = (100, 250, 500, 750)
CONFIG = "PicoRV32 ENABLE_MUL=1 ENABLE_DIV=1 FAST_MUL=0"


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def historic(name):
    ref = f"{AREA_REV}:results/2026-10-13/{name}.json"
    return json.loads(subprocess.check_output(["git", "show", ref], cwd=ROOT))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def predictions():
    report = historic("evaluation")
    assert report["method"] == "nested leave-one-benchmark-out with identical-formula exclusion"
    assert report["target"] == "isolated iCE40 mapped SB_LUT4 count"
    dataset = {r["candidate_id"]: r for r in historic("dataset")}
    pred = {}
    for fold in report["folds"]:
        p = fold["held_out_benchmark"]
        assert fold["status"] == "evaluated" and p not in fold["train_benchmarks"]
        for r in fold["predictions"]:
            f, identity = r["formula"], r["candidate_id"]
            source = dataset[identity]
            assert identity == candidate_id(p, f) and (source["benchmark"], source["formula"]) == (p, f)
            assert source["measurement_source"] == "rtl_synthesis" and source["correctness_verified"]
            assert digest(generate_rtl(f).encode()) == source["rtl_sha256"]
            point = r["predicted_lut4"]
            assert point >= 0 and math.isfinite(point) and identity not in pred
            pred[identity] = point
    assert len(pred) == report["row_count"] == len(dataset)
    return pred


@dataclass(frozen=True)
class Candidate:
    program: str
    formula: str
    identity: str
    finder_rank: int
    executed_sites: int
    saved: int
    isolated_prediction: Optional[float]
    size: int = 0
    integrated_prediction: Optional[float] = None
    scalar_mul_runs: int = 0
    candidate_firmware_sha256: Optional[str] = None
    scalar_mul_service_cycles: int = 5
    implementation_id: Optional[str] = None
    replacement_kind: Optional[str] = None

    def cycle_savings(self, *, upper_bound=False):
        return estimated_cycles_saved(self.formula, self.size, self.saved,
                                      scalar_mul_runs=self.scalar_mul_runs, upper_bound=upper_bound,
                                      scalar_mul_service_cycles=self.scalar_mul_service_cycles)


def public_inventory():
    points = predictions()
    inventory = []
    for r in rows(RESULTS / "placeability.csv"):
        p, f = r["program"], r["formula"]
        assert parse_formula(f).canonical() == f
        identity = candidate_id(p, f)
        c = Candidate(p, f, identity, int(r["rank"]), int(r["placeable_sites_executed"]),
                      int(r["placeable_saved"]), points.get(identity), int(r["size"]))
        assert (c.executed_sites > 0) == (c.saved > 0)
        inventory.append(c)
    assert len({c.identity for c in inventory}) == len(inventory)
    return inventory


def shortlist(inventory):
    pools = {}
    for p in sorted({c.program for c in inventory}):
        eligible = (c for c in inventory if c.program == p and c.executed_sites)
        pools[p] = sorted(eligible, key=lambda c: (c.finder_rank, c.formula))[:10]
    return pools


def ranking(pool, policy, cap, *, cycle_estimate=None):
    if policy not in ("frequency", "area_merit", "cycle_tiebreak", "integrated_cycle", "integrated_cycle_first"):
        raise ValueError(policy)

    def priority(c):
        area = c.integrated_prediction if policy in ("integrated_cycle", "integrated_cycle_first") else c.isolated_prediction
        overshoot = max(0, area - cap) if area is not None and policy != "frequency" else 0
        cycles = 0
        if policy in ("cycle_tiebreak", "integrated_cycle", "integrated_cycle_first"):
            cycles = cycle_estimate(c) if cycle_estimate is not None else c.cycle_savings()
        if policy == "integrated_cycle_first":
            return (overshoot, -cycles, -c.saved, c.formula)
        return (overshoot, -c.saved, -cycles, c.formula)

    return sorted(pool, key=priority)


def open_build(c, r, base):
    build = Path(r["build"]).name if r.get("build") else None
    o = dict(candidate_id=c.identity, formula=c.formula, build=build,
             verified=False, failure=r["problems"] or None)
    if r["status"] != "ok":
        o["failure"] = o["failure"] or r["status"]
        return o
    assert build == digest(json.dumps([c.formula]).encode())[:12]
    receipt = json.loads((RESULTS / "builds" / (build + ".json")).read_text())
    assert receipt["id"] == build and receipt["priority"] == [c.formula]
    timing = next(x for x in receipt["rows"] if x["benchmark"] == c.program)
    assert timing["candidate_id"] == c.identity and timing["formula"] == c.formula
    b = base[c.program]
    proof = receipt["programs"][c.program]
    assert int(b["cycles"]) == proof["baseline_cycles"] == timing["baseline_cycles"]
    assert timing["candidate_cycles"] == proof["cycles"]
    assert int(r["instret_delta"]) == proof["instret_saved"] == c.saved
    assert proof["per_formula"][c.formula]["fused_sites_executed"] == c.executed_sites
    assert int(r["lut_delta"]) == receipt["luts"]["engine"] - int(b["luts"]) == receipt["luts"]["delta"]
    assert set(map(int, receipt["fmax_mhz"]["per_seed"])) == set(range(1, 11))
    clock = float(r["fmax_median"])
    assert receipt["fmax_mhz"]["median"] == clock
    ratio = proof["baseline_cycles"] / proof["cycles"]
    speed = float(r["speedup"])
    # Receipts store rounded periods (4 decimals), MHz (2) and scores (4).
    adjusted = ratio * float(timing["baseline_period_ns"]) / float(timing["candidate_period_ns"])
    assert abs(adjusted - speed) < 0.00006 and abs(ratio * min(1, clock / float(b["fmax_mhz"])) - speed) < 0.00022
    assert speed == timing["speedup"] and round(ratio, 4) == float(r["speedup_cycles_only"])
    verified = (proof["verified"] and all(p["stock_unchanged"] for p in receipt["programs"].values())
                and all(m["ok"] for m in receipt["microtest"]["runs"].values())
                and not receipt["problems"] and not r["problems"])
    o.update(verified=verified, lut_delta=int(r["lut_delta"]), cycles=proof["cycles"],
             baseline_cycles=proof["baseline_cycles"], instret_saved=c.saved, fmax_mhz=clock,
             cycle_only=ratio, speedup=speed)
    return o


def status(o, cap):
    if not o["verified"]:
        return "failed"
    if o["lut_delta"] > cap:
        return "over_budget"
    if o["speedup"] < 1:
        return "feasible_slower"
    return "feasible_tie" if o["speedup"] == 1 else "feasible_faster"


def best(opened, cap, metric="speedup"):
    valid = [o for o in opened if o["verified"] and o["lut_delta"] <= cap and o[metric] > 1]
    return min(valid, key=lambda o: (-o[metric], o["formula"]), default=None)


def trial(pool, policy, cap, allowance, measure):
    opened = [dict(measure(c)) for c in ranking(pool, policy, cap)[:allowance]]
    categories = [status(o, cap) for o in opened]
    winner = best(opened, cap)
    first_best = next((i for i, o in enumerate(opened, 1) if winner and o["candidate_id"] == winner["candidate_id"]), None)
    return dict(policy=policy, attempted=[dict(candidate_id=o["candidate_id"], formula=o["formula"], outcome=s)
                                          for o, s in zip(opened, categories)],
                spent=len(opened), failed=categories.count("failed"), infeasible=categories.count("over_budget"),
                feasible_slower=categories.count("feasible_slower"), feasible_tie=categories.count("feasible_tie"),
                selected=winner["candidate_id"] if winner else None, speedup=winner["speedup"] if winner else 1.0,
                first_best_build=first_best, no_improvement=winner is None)


def memberships(candidates):
    programs = defaultdict(list)
    for c in candidates:
        programs[c.formula].append(c.program)
    return {f: sorted(ps) for f, ps in sorted(programs.items()) if len(ps) > 1}


def compare_placement(dest, revision):
    """Account for the later rewriter's inventory without attaching old labels to it."""
    revision = subprocess.check_output(["git", "rev-parse", "--verify", revision + "^{commit}"],
                                       cwd=ROOT, text=True).strip()
    def contents(name):
        return subprocess.check_output(["git", "show", revision + ":hw/engine/results/" + name], cwd=ROOT)

    newer = list(csv.DictReader(io.StringIO(contents("placeability.csv").decode())))
    inventory = public_inventory()
    before = {c.identity: c for c in inventory}
    after = {}
    for r in newer:
        identity = candidate_id(r["program"], r["formula"])
        c = before[identity]
        after[identity] = Candidate(c.program, c.formula, identity, int(r["rank"]),
                                    int(r["placeable_sites_executed"]), int(r["placeable_saved"]), None)
    assert before.keys() == after.keys() and len(after) == len(newer)
    old_pool = {c.identity for pool in shortlist(inventory).values() for c in pool}
    new_pool = {c.identity for pool in shortlist(after.values()).values() for c in pool}
    data = dict(revision=revision, zero_executed=sum(c.executed_sites == 0 for c in after.values()),
                executed_site_memberships=sum(c.executed_sites for c in after.values()),
                identical_sweep=contents("sweep-top10-placeable.csv") == (RESULTS / "sweep-top10-placeable.csv").read_bytes(),
                removed_from_top_ten=sorted(old_pool - new_pool), added_to_top_ten=sorted(new_pool - old_pool),
                measured_rows_with_changed_expected_savings=[
                    dict(program=before[k].program, formula=before[k].formula, original=before[k].saved,
                         revised=after[k].saved) for k in sorted(old_pool) if before[k].saved != after[k].saved])
    (dest / "placement-crosscheck.json").write_text(json.dumps(data, indent=1) + "\n")


def replay(dest):
    inventory = public_inventory()
    pools = shortlist(inventory)
    sweep = {(r["program"], r["formula"]): r for r in rows(RESULTS / "sweep-top10-placeable.csv")}
    candidates = [c for pool in pools.values() for c in pool]
    assert len(candidates) == len(sweep) and {(c.program, c.formula) for c in candidates} == sweep.keys()
    base = {r["benchmark"]: r for r in rows(ROOT / "hw/results/baseline.csv")}
    assert set(base) == set(pools)
    decisions, joined = [], []
    for p, pool in pools.items():
        def measure(c):
            return open_build(c, sweep[c.program, c.formula], base)
        trials = [dict(configuration=CONFIG, program=p, cap=cap, allowance=n, **trial(pool, method, cap, n, measure))
                  for cap in CAPS for n in (1, 3) for method in ("frequency", "area_merit")]
        # Privileged audit starts after both policies have spent all their budgets.
        outcomes = [measure(c) for c in pool]
        for c, o in zip(pool, outcomes):
            joined.append(dict(configuration=CONFIG, program=p, finder_rank=c.finder_rank, executed_sites=c.executed_sites,
                               placeable_saved=c.saved, predicted_isolated_lut4=c.isolated_prediction, **o))
        for t in trials:
            cap = t["cap"]
            winner = best(outcomes, cap)
            t["oracle"] = winner["candidate_id"] if winner else None
            t["oracle_speedup"] = winner["speedup"] if winner else 1.0
            t["gap"] = round(t["oracle_speedup"] - t["speedup"], 4)
            # Counterfactual diagnoses only. Keep the original public ranking, skip
            # verified over-cap builds for free to isolate the cost of a bad area screen.
            lookup = {o["candidate_id"]: o for o in outcomes}
            order = [lookup[c.identity] for c in ranking(pool, t["policy"], cap)]
            allowed = [o for o in order if not o["verified"] or o["lut_delta"] <= cap]
            area_best = best(allowed[:t["allowance"]], cap)
            t["perfect_area_same_order_speedup"] = area_best["speedup"] if area_best else 1.0
            cycle_best = best(outcomes, cap, "cycle_only")
            t["cycle_oracle"] = cycle_best["candidate_id"] if cycle_best else None
            t["cycle_oracle_cycle_only"] = cycle_best["cycle_only"] if cycle_best else 1.0
            t["cycle_oracle_adjusted"] = cycle_best["speedup"] if cycle_best else 1.0
            decisions.append(t)
    counts = {}
    for p, pool in pools.items():
        local = [c for c in inventory if c.program == p]
        counts[p] = dict(entries=len(local), zero=sum(c.executed_sites == 0 for c in local),
                         executed_sites=sum(c.executed_sites for c in local), shortlist=len(pool))
    ok = [o for o in joined if o["verified"]]
    matched = [o for o in joined if o["predicted_isolated_lut4"] is not None]
    screens = {}
    for cap in CAPS:
        known = [o for o in matched if o["verified"]]
        screens[cap] = dict(false_accept=sum(o["predicted_isolated_lut4"] <= cap < o["lut_delta"] for o in known),
                            false_reject=sum(o["lut_delta"] <= cap < o["predicted_isolated_lut4"] for o in known),
                            actual_fit=sum(o["lut_delta"] <= cap for o in known), known=len(known))
    mul_formulas = sorted({c.formula for c in inventory if "mul" in c.formula})
    summary = dict(configuration=CONFIG, programs=counts, inventory_entries=len(inventory),
                   zero_executed_entries=sum(c.executed_sites == 0 for c in inventory),
                   inventory_executed_site_memberships=sum(c.executed_sites for c in inventory),
                   shortlist_entries=len(candidates), shortlist_executed_site_memberships=sum(c.executed_sites for c in candidates),
                   inventory_prediction_matches=sum(c.isolated_prediction is not None for c in inventory),
                   distinct_formulas=len({c.formula for c in inventory}),
                   inventory_shared=memberships(inventory), shortlist_shared=memberships(candidates),
                   distinct_builds=len({o["build"] for o in joined}), verified_rows=len(ok),
                   cycle_improvements_raw=sum(o["cycle_only"] > 1 for o in ok),
                   cycle_improvements_csv=sum(round(o["cycle_only"], 4) > 1 for o in ok),
                   cycle_improvements_reversed=sum(o["cycle_only"] > 1 and o["speedup"] < 1 for o in ok),
                   multiply_formulas=mul_formulas,
                   explicit_and_mask_and_product=sum("and(" in f or "andi(" in f for f in mul_formulas),
                   joined_prediction_rows=len(matched), joined_prediction_builds=len({o["build"] for o in matched}),
                   prediction_source_revision=AREA_REV, area_screen=screens)
    dest.mkdir(parents=True, exist_ok=True)
    for name, data in (("decisions", decisions), ("candidates", joined), ("inventory", summary)):
        (dest / (name + ".json")).write_text(json.dumps(data, indent=1, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results/pace-hardware-selection")
    parser.add_argument("--compare-placement", help="Also audit a second placement revision, independently of the replay.")
    args = parser.parse_args()
    replay(args.output)
    if args.compare_placement:
        compare_placement(args.output, args.compare_placement)
