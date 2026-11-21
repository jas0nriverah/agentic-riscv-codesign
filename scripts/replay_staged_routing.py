"""Compare measurements needed for the frozen prefix under staged and exhaustive ten-seed routing."""

import argparse
import csv
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hw.engine.route_gate import SEEDS, competitive_stage, feasible_score, read
from hw.isaforge.features import candidate_id

RESULTS = ROOT / "results"
NATIVE = RESULTS / "pace-cycle-selection/native"


def replay(program, cap, stock, requests, load_report, load_clock, rounded):
    incumbent = 1.0
    attempts = []
    for identity, core in requests:
        cycles, area, clocks = None, None, []
        report = load_report(core)
        proof = report["programs"][program]
        (row,) = (r for r in report["rows"] if r["benchmark"] == program)
        if (
            candidate_id(program, row["formula"]) != identity
            or report["id"] != core
            or report["priority"] != [row["formula"]]
            or row["candidate_id"] != identity
            or proof["baseline_cycles"] != int(stock["cycles"])
            or report["luts"]["baseline"] != int(stock["luts"])
        ):
            raise ValueError("Crossed program, build or stock identity")
        initial = incumbent
        while True:
            action = competitive_stage(
                int(stock["cycles"]),
                stock["fmax_mhz"],
                incumbent,
                cap,
                cycles,
                area,
                clocks,
                rounded_mhz=rounded,
            )
            if action == "simulate":
                if not proof["verified"] or not proof["stock_unchanged"]:
                    action = "failed_simulation"
                    break
                cycles = proof["cycles"]
            elif action == "map":
                area = report["luts"]["delta"]
            elif action == "route":
                clocks.append(load_clock(core, report, len(clocks) + 1))
            else:
                if action == "verify":
                    if (
                        report["problems"]
                        or not report["microtest"]["runs"]
                        or not all(r["ok"] for r in report["microtest"]["runs"].values())
                    ):
                        action = "failed_verification"
                    else:
                        if not rounded and any(
                            round(v, 2) != report["fmax_mhz"]["per_seed"][str(i)]
                            for i, v in enumerate(clocks, 1)
                        ):
                            raise ValueError("Raw seed clock differs from final result")
                        incumbent = max(incumbent, feasible_score(report, stock, program, cap))
                break
        attempts.append(
            {
                "candidate_id": identity,
                "formula": row["formula"],
                "core": core,
                "simulated_cycles": cycles,
                "opened_lut_delta": area,
                "opened_seed_mhz": clocks,
                "action": action,
                "before": initial,
                "after": incumbent,
            }
        )
    return {"program": program, "cap": cap, "attempts": attempts, "best": incumbent}


def run(adaptive_source=None):
    archived = read(RESULTS / "pace-targeted-area/decisions.json")["decisions"]
    by_id = {r["candidate_id"]: r["build"] for r in read(RESULTS / "pace-hardware-selection/candidates.json")}
    with (ROOT / "hw/results/baseline.csv").open() as stream:
        stock = {r["benchmark"]: r for r in csv.DictReader(stream)}

    def archive_report(core):
        return read(ROOT / f"hw/engine/results/builds/{core}.json")

    def archive_clock(core, report, seed):
        return report["fmax_mhz"]["per_seed"][str(seed)]

    trials = []
    for r in archived:
        p = r["program"]
        attempts = [(a["candidate_id"], by_id[a["candidate_id"]]) for a in r["after"]["attempted"]]
        result = replay(p, r["cap"], stock[p], attempts, archive_report, archive_clock, True)
        if result["best"] != r["after"]["speedup"]:
            raise ValueError(f"Changed archived endpoint for {p} at {r['cap']}")
        result.update(allowance=r["build_allowance"], full_routing_best=r["after"]["speedup"])
        trials.append(result)
    requests = read(NATIVE / "requests.json")
    baseline = read(NATIVE / "stock.json")["stock"]["qrduino"]
    picks = requests["policies"]["frequency"]
    ids = {r["formula"]: r["build"] for r in (read(path) for path in NATIVE.glob("????????????.json"))}
    with tarfile.open(NATIVE / "evidence.tar.gz") as tar:

        def native(core, name):
            return json.load(tar.extractfile(f"work/generated/hw/engine/{core}/{name}"))

        def raw_clock(core, _, seed):
            report = native(core, f"route/seed{seed}/report.json")
            return min(c["achieved"] for c in report["fmax"].values())

        qr = replay(
            "qrduino",
            250,
            baseline,
            [(r["candidate_id"], ids[r["formula"]]) for r in picks],
            lambda core: native(core, "results.json"),
            raw_clock,
            False,
        )
    published = read(NATIVE / "pilot.json")["policies"]["frequency"]["best_verified"]
    if qr["best"] != published:
        raise ValueError("Changed qrduino endpoint")
    qr.update(allowance=3, full_routing_best=published)

    def totals(trials):
        attempts = [a for row in trials for a in row["attempts"]]
        return {
            "scenarios": len(trials),
            "charged_attempts": len(attempts),
            "mappings": sum(a["opened_lut_delta"] is not None for a in attempts),
            "route_batches_started": sum(bool(a["opened_seed_mhz"]) for a in attempts),
            "route_batches_completed": sum(len(a["opened_seed_mhz"]) == len(SEEDS) for a in attempts),
            "after_cycle_stage_seeds": 10 * sum(a["opened_lut_delta"] is not None for a in attempts),
            "after_area_stage_seeds": 10 * sum(bool(a["opened_seed_mhz"]) for a in attempts),
            "seeds_opened": sum(len(a["opened_seed_mhz"]) for a in attempts),
            "exhaustive_seeds": len(SEEDS) * len(attempts),
        }

    result = {
        "configuration": requests["config"],
        "archive_decisions": trials,
        "qrduino": qr,
        "totals": {str(n): totals([r for r in trials if r["allowance"] == n]) for n in (1, 3)}
        | {"qrduino": totals([qr])},
    }
    if adaptive_source is not None:
        combined = []
        for row in read(adaptive_source)["decisions"]:
            p = row["program"]
            prefix = row["adaptive"]["attempted"]
            staged = replay(
                p,
                row["cap"],
                stock[p],
                [(a["candidate_id"], by_id[a["candidate_id"]]) for a in prefix],
                archive_report,
                archive_clock,
                True,
            )
            if [a["after"] for a in staged["attempts"]] != [
                a["best_verified_so_far"] for a in prefix
            ] or staged["best"] != row["adaptive"]["speedup"]:
                raise ValueError("Staged evidence changed an incumbent used by the adaptive policy")
            staged.update(allowance=row["allowance"], full_routing_best=row["adaptive"]["speedup"])
            combined.append(staged)
        result["adaptive_decisions"] = combined
        result["adaptive_totals"] = {
            str(n): totals([r for r in combined if r["allowance"] == n]) for n in (1, 3)
        }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--adaptive-source", type=Path, help="Also verify every incumbent in the adaptive replay")
    args = p.parse_args()
    args.output.write_text(json.dumps(run(args.adaptive_source), indent=1, allow_nan=False) + "\n")
