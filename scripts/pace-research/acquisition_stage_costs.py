"""Explain request savings using exact staged costs and a post-replay deterministic cutoff."""

import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path

from build_acquisition import POLICIES, ROOT, Request, archive, trial
from replay_staged_routing import replay as stages


@lru_cache(maxsize=None)
def physical(core):
    return json.loads((archive.RESULTS / "builds" / (core + ".json")).read_bytes())


def costs(decisions_path):
    bought = json.loads(decisions_path.read_bytes())
    stock = {r["benchmark"]: r for r in archive.rows(ROOT / "hw/results/baseline.csv")}
    shortlist = archive.shortlist(archive.public_inventory())
    lookup = {(r["program"], r["formula"]): r for r in archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")}
    results = {}
    totals = {}
    for program, rec in bought["programs"].items():
        rows = [Request(**r) for r in rec["candidates"]]
        cases = []
        by_id = {c.identity: c for c in shortlist[program]}

        def measure(identity):
            c = by_id[identity]
            return archive.open_build(c, lookup[program, c.formula], stock)

        for d in rec["decisions"]:
            cap, n = d["cap"], d["allowance"]
            # A post-hoc mechanism check: a strict point cap and the existing optimistic cycle bound.
            eligible = [c for c in rows if c.point_delta is None or c.point_delta <= cap]
            strict = trial(eligible, [], int(stock[program]["cycles"]), cap, n, "point_with_bound", measure)
            report = {"cap": cap, "allowance": n, "oracle": d["oracle"]}
            for method, arm in [*((key, d[key]) for key in POLICIES), ("strict_cap_diagnostic", strict)]:
                requests = [(a["candidate_id"], a["core"]) for a in arm["attempts"]]
                replay = stages(program, cap, stock[program], requests, physical,
                                lambda core, raw, seed: raw["fmax_mhz"]["per_seed"][str(seed)], True)
                if replay["best"] != arm["incumbent"]:
                    raise ValueError("Staging changed the fully measured score")
                counts = Counter(simulations=len(requests), maps=sum(a["opened_lut_delta"] is not None
                                 for a in replay["attempts"]), individual_routes=sum(len(a["opened_seed_mhz"])
                                 for a in replay["attempts"]), oracle_matches=int(d["oracle"] == replay["best"]))
                totals.setdefault(n, {}).setdefault(method, Counter()).update(counts)
                report[method] = {**counts, "best": replay["best"], "stages": [
                    {"core": a["core"], "action": a["action"], "routes": len(a["opened_seed_mhz"])}
                    for a in replay["attempts"]]}
            cases.append(report)
        results[program] = cases
    return dict(decisions_sha256=archive.digest(decisions_path.read_bytes()), physical_cache_reset="each program-cap trial",
                strict_cap_scope="Post-replay diagnostic on the same public pool, forecast misses remain eligible.",
                programs=results, totals=totals)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("decisions", type=Path)
    print(json.dumps(costs(p.parse_args().decisions), indent=1, allow_nan=False))
