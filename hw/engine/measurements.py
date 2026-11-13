import argparse
import glob
import json
import os

# turns measured single-candidate builds into the measurement rows isaforge.dataset reads.
# area is the core's SB_LUT4 increase over the stock core; speedup is left out because the
# committed value is rounded and isaforge recomputes it from the timing columns
TIMING = ("baseline_cycles", "candidate_cycles", "baseline_period_ns", "candidate_period_ns")


def collect(buildFiles, candidateDir, programs):
    # one row per program and formula the finder listed for that program
    listed = {}
    for p in programs:
        with open(os.path.join(candidateDir, f"{p}.json")) as f:
            listed[p] = {c["formula"]: c for c in json.load(f)}
    rows = {p: {} for p in programs}
    for path in sorted(buildFiles):
        with open(path) as f:
            build = json.load(f)
        if len(build["slots"]) != 1 or build["problems"]:
            continue
        for row in build["rows"]:
            p = row["benchmark"]
            if p not in rows or row["formula"] not in listed[p]:
                continue
            if row["candidate_id"] in rows[p]:
                raise SystemExit(f"{p}: {row['formula']} measured by more than one build")
            rows[p][row["candidate_id"]] = {
                "candidate_id": row["candidate_id"], "benchmark": p, "formula": row["formula"],
                "measurement_source": row["measurement_source"], **{k: row[k] for k in TIMING},
                "area": build["luts"]["delta"], "build": build["id"]}
    measured = {p: sorted(r.values(), key=lambda r: r["formula"]) for p, r in rows.items()}
    # the finder entries of the measured formulas form the pool a selection run draws from
    pools = {p: [listed[p][r["formula"]] for r in measured[p]] for p in programs}
    return measured, pools


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--builds", default="hw/engine/results/builds")
    ap.add_argument("--candidates", default="generated/candidates")
    ap.add_argument("--programs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    measured, pools = collect(glob.glob(os.path.join(args.builds, "*.json")), args.candidates, args.programs)
    for p in args.programs:
        for name, value in ((f"{p}.json", measured[p]), (f"{p}.pool.json", pools[p])):
            with open(os.path.join(args.out, name), "w") as f:
                json.dump(value, f, indent=1)
                f.write("\n")


if __name__ == "__main__":
    main()
