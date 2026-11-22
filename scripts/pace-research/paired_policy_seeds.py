"""Evaluate frozen archive policy requests on matched stock/candidate route seeds."""
import csv
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
SEEDS = tuple(range(1, 11))


def load(path):
    return json.loads(path.read_text())


def replay():
    reports = {r["candidate_id"]: r for r in load(RESULTS / "pace-hardware-selection/candidates.json")}
    audit = load(RESULTS / "cpu-node-pace/base217-cycle-first-shortlist.json")
    prior = load(RESULTS / "model-evidence-audit/diagnostics.json")["hardware"]
    with (ROOT / "hw/dryrun/critical_paths.csv").open(newline="") as stream:
        stocks = {int(r["seed"]): float(r["fmax_mhz"]) for r in csv.DictReader(stream) if r["core"] == "stock"}
    assert set(stocks) == set(SEEDS) and {str(k): v for k, v in stocks.items()} == prior["stock_mhz_by_seed"]
    frequency = {(d["program"], d["cap"], d["allowance"]): d
                 for d in load(RESULTS / "pace-cycle-selection/decisions.json")["decisions"] if d["policy"] == "frequency"}
    mhz = {}
    for r in reports.values():
        if r["build"] not in mhz:
            build = load(ROOT / "hw/engine/results/builds" / (r["build"] + ".json"))
            mhz[r["build"]] = {int(k): v for k, v in build["fmax_mhz"]["per_seed"].items()}
            assert set(mhz[r["build"]]) == set(SEEDS)
        assert r["verified"] and not r["failure"]

    @lru_cache(None)
    def score(identity, subset):
        r = reports[identity]
        clocks = mhz[r["build"]]
        retention = median(clocks[k] for k in subset) / median(stocks[k] for k in subset)
        return (r["baseline_cycles"] / r["cycles"]) * min(1, retention)

    def best(ids, cap, subset):
        return max([1.0] + [score(i, subset) for i in ids if reports[i]["lut_delta"] <= cap])

    def compare(a, b, cap, group):
        deltas = [best(b, cap, subset) - best(a, cap, subset) for subset in group]
        return {"win_tie_loss": [sum(d > 1e-10 for d in deltas), sum(abs(d) <= 1e-10 for d in deltas),
                                 sum(d < -1e-10 for d in deltas)], "min_delta": round(min(deltas), 6),
                "max_delta": round(max(deltas), 6)}

    rows = []
    singles = [(s,) for s in SEEDS]
    halves = list(combinations(SEEDS, 5))
    unchanged = {}
    for program, decisions in audit["decisions_by_program"].items():
        for decision in decisions:
            cap, n = decision["cap"], decision["allowance"]
            frequency_row = frequency[program, cap, n]
            before = {"frequency": ([a["candidate_id"] for a in frequency_row["attempted"]], frequency_row["speedup"]),
                      "base217_retired_first": ([a["candidate_id"] for a in decision["retired_first"]["attempts"]],
                                                decision["retired_first"]["score"])}
            new = decision["cycle_first"]
            b = [x["candidate_id"] for x in new["attempts"]]
            for comparator, (a, old_score) in before.items():
                assert all(reports[i]["program"] == program for i in a + b)
                for ids, published in ((a, old_score), (b, new["score"])):
                    official = max([1.0] + [reports[i]["speedup"] for i in ids if reports[i]["lut_delta"] <= cap])
                    assert official == published and abs(best(ids, cap, SEEDS) - published) < 0.0004
                if set(a) == set(b):
                    counts = unchanged.setdefault(program, {})
                    counts[comparator] = counts.get(comparator, 0) + 1
                    continue
                rows.append({"program": program, "cap": cap, "builds": n, "comparator": comparator,
                             "comparator_cores": [reports[i]["build"] for i in a],
                             "cycle_first_cores": [reports[i]["build"] for i in b],
                             "published_delta": round(new["score"] - old_score, 6),
                             "single_seeds": compare(a, b, cap, singles),
                             "five_seed_subsets": compare(a, b, cap, halves)})
    assert len(rows) + sum(n for v in unchanged.values() for n in v.values()) == 2 * len(frequency) == 128
    return {"scope": "Original archive only. Freeze the base217 cycle-first requests, compare to unscreened frequency "
                     "and to base217 retired-first at the same build allowance and LUT4 cap. Positive deltas favor "
                     "cycle-first. Each subset uses the clamped ratio of matched subset median clocks, verified "
                     "candidate cycles, actual integrated LUT4, and stock fallback. The 252 overlapping five-seed "
                     "subsets are descriptive sensitivity analyses, not independent samples.",
            "paired_seeds": list(SEEDS), "stock_mhz_by_seed": stocks, "cores": len(mhz),
            "identical_request_set_endpoint_ties_by_program": unchanged, "different_request_sets": rows}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
