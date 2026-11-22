"""Find cap intervals where a calibrated stop changes a decision on the measured archive."""

from functools import lru_cache
from math import ceil
import json
from pathlib import Path
import argparse

from build_acquisition import Observation, Request, ROOT, archive, trial


def compare(path):
    data = json.loads(path.read_bytes())
    pools = archive.shortlist(archive.public_inventory())
    base = {r["benchmark"]: r for r in archive.rows(ROOT / "hw/results/baseline.csv")}
    rows = {(r["program"], r["formula"]): r for r in archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")}
    result = {}
    for p, known in data["programs"].items():
        start, end = min(archive.CAPS), max(archive.CAPS)
        pool = [Request(**v) for v in known["candidates"]]
        samples = [Observation(**s) for s in known["calibration"]]
        candidates = {c.identity: c for c in pools[p]}

        @lru_cache(maxsize=None)
        def opened(i):
            c = candidates[i]
            return archive.open_build(c, rows[p, c.formula], base)

        # Outcome area enters only to delimit identical retrospective evaluation regimes.
        # Request selection still receives only the same public pool and its own reveal function.
        edges = {start, end + 1}
        for c in pool:
            cost = opened(c.identity)
            thresholds = [cost["lut_delta"]] if cost["verified"] else []
            if c.point_delta is not None:
                thresholds.append(c.point_delta)
            thresholds += [s.delta if c.isolated is None else c.isolated + s.residual for s in samples]
            edges.update(ceil(v) for v in thresholds if start < ceil(v) <= end)
        ordered = sorted(edges)
        cases = []
        for low, following in zip(ordered, ordered[1:]):
            caps = {low, following - 1}
            for n in (1, 3):
                def scores(cap):
                    cycles = int(base[p]["cycles"])
                    strict = [c for c in pool if c.point_delta is None or c.point_delta <= cap]
                    vals = []
                    for allowed, key in ((pool, "point"), (pool, "empirical_gain"), (strict, "point_with_bound")):
                        arm = trial(allowed, samples, cycles, cap, n, key, opened)
                        vals.append((arm["incumbent"], tuple(a["core"] for a in arm["attempts"])))
                    return tuple(vals)
                checks = {scores(cap) for cap in caps}
                if len(checks) != 1:
                    raise ValueError(f"Missed cap breakpoint for {p}")
                point, empirical, strict = checks.pop()
                if point[0] == empirical[0] == strict[0]:
                    continue
                cases.append(dict(low=low, high=following-1, allowance=n,
                                  point=dict(speedup=point[0], cores=point[1]),
                                  empirical=dict(speedup=empirical[0], cores=empirical[1]),
                                  strict=dict(speedup=strict[0], cores=strict[1])))
        merged = []
        for v in sorted(cases, key=lambda row: (row["allowance"], row["low"])):
            if (merged and merged[-1]["high"] + 1 == v["low"]
                    and all(merged[-1][k] == v[k] for k in ("allowance", "point", "empirical", "strict"))):
                merged[-1]["high"] = v["high"]
            else:
                merged.append(v)
        result[p] = dict(evaluated_regimes=len(edges)-1, differing_speedups=merged)
    return dict(scope="Post-replay integer cap sensitivity on [100,750]. Reuses cores and software across caps.",
                decisions_sha256=archive.digest(path.read_bytes()), programs=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decisions", type=Path)
    print(json.dumps(compare(parser.parse_args().decisions), indent=1, allow_nan=False))
