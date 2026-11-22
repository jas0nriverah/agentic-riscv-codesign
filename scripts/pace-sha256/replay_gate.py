"""Replay the frozen staged gate over the measured SHA-256 singleton pair."""

import argparse
import csv
import hashlib
import json
from math import fsum
from pathlib import Path
from statistics import median
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from hw.engine.route_gate import SEEDS, competitive_stage, feasible_score, next_measurement

ARTIFACTS = ROOT / "results/cpu-node-pace/measurement"
DISCOVERY = ROOT / "results/selection-iterations/sha256/unary.json"
PRE_SIMULATION = ("manifest", "rewrite", "simulate")
FINAL_CHECKS = ("microtests", "critical_paths", "verify")


def costs(stages):
    return {
        "wall_s": fsum(stage["wall_s"] for stage in stages),
        "worker_cpu_s": fsum(stage["user_s"] + stage["system_s"] for stage in stages),
    }


def replay_order(order, cores, baseline, cap):
    best_name, best_raw, best_published = "stock", 1.0, 1.0
    history = []
    for name in order:
        core = cores[name]
        paid = []
        cycles, area, clocks = None, None, []
        while True:
            action = competitive_stage(
                int(baseline["cycles"]), baseline["fmax_mhz"], best_published, cap,
                cycles, area, clocks,
            )
            if action == "simulate":
                paid.extend(PRE_SIMULATION)
                for run in core["runs"].values():
                    if run["error"] is not None or run["exit_word"] != 1:
                        raise ValueError(f"{name} failed program verification")
                cycles = core["runs"]["fused"]["window_cycles"]
            elif action == "map":
                paid.append("map")
                area = core["lut_delta"]
            elif action == "route":
                seed = SEEDS[len(clocks)]
                paid.append(f"route_seed{seed}")
                clocks.append(core["seed_mhz"][str(seed)])
            else:
                break
        row = {
            "candidate": name, "incumbent_before_published": best_published, "action": action,
            "cycle_ceiling": int(baseline["cycles"]) / cycles, "mapped": area is not None,
            "seeds_opened": len(clocks),
        }
        if action == "verify":
            paid.extend(FINAL_CHECKS)
            verified = feasible_score(core["report"], baseline, "nettle-sha256", cap)
            raw = row["cycle_ceiling"] * min(1, median(clocks) / float(baseline["fmax_mhz"]))
            row["verified_raw_speedup"] = raw
            if raw > best_raw:
                best_name, best_raw, best_published = name, raw, verified
        skipped = [stage for stage in core["stages"] if stage not in paid]
        row["skipped_stage_names"] = skipped
        row["skipped_stage_cost"] = costs([core["stages"][stage] for stage in skipped])
        row["skipped_stage_breakdown"] = {
            name: costs([core["stages"][stage] for stage in skipped if predicate(stage)])
            for name, predicate in (
                ("map", lambda stage: stage == "map"),
                ("routes", lambda stage: stage.startswith("route_seed")),
                ("final_checks", lambda stage: stage in FINAL_CHECKS),
            )
        }
        history.append(row)
    savings = {key: sum(row["skipped_stage_cost"][key] for row in history) for key in ("wall_s", "worker_cpu_s")}
    exhaustive = costs([stage for name in order for stage in cores[name]["stages"].values()])
    stock = costs(list(cores["stock"]["stages"].values()))
    staged = {key: exhaustive[key] - savings[key] for key in savings}
    maps = sum(row["mapped"] for row in history)
    routes = sum(row["seeds_opened"] for row in history)
    return {
        "order": order, "candidate_opportunities_spent": len(history), "opened_prefixes": history,
        "winner": best_name, "winner_raw_speedup": best_raw, "winner_published_speedup": best_published,
        "candidate_mappings": maps, "candidate_seed_routes": routes,
        "mappings_with_common_stock": maps + 1, "seed_routes_with_common_stock": routes + len(SEEDS),
        "common_stock_stage_cost": stock, "exhaustive_candidate_stage_cost": exhaustive,
        "replayed_candidate_stage_cost": staged, "skipped_stage_cost": savings,
        "replayed_stage_cost_with_common_stock": {key: staged[key] + stock[key] for key in staged},
        "fraction_wall_eliminated_candidates_only": savings["wall_s"] / exhaustive["wall_s"],
        "fraction_wall_eliminated_with_common_stock": savings["wall_s"] / (exhaustive["wall_s"] + stock["wall_s"]),
    }


def masked_read_only_check(bundle, build, incumbent):
    """Expose only the original matched baseline, Sum1 report and fragment simulation."""
    prefix = f"work/generated/hw/engine/{build}"
    required = {
        "work/generated/hw/matched-stock.csv": "baseline.csv",
        f"work/generated/hw/engine/{incumbent}/results.json": "sum1-report.json",
        f"{prefix}/manifest.json": "fragment/manifest.json",
        **{f"{prefix}/runs/{mode}/nettle-sha256.json": f"fragment/runs/{mode}/nettle-sha256.json"
           for mode in ("stock", "fused")},
    }
    with TemporaryDirectory() as temp, tarfile.open(bundle, "r:xz") as archive:
        scratch = Path(temp)
        for source, destination in required.items():
            target = scratch / destination
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(source) as stream:
                target.write_bytes(stream.read())
        with (scratch / "baseline.csv").open() as stream:
            baseline, = csv.DictReader(stream)
        program = "nettle-sha256"
        published = feasible_score(
            json.loads((scratch / "sum1-report.json").read_text()), baseline, program, 250,
        )
        step = next_measurement(scratch / "fragment", baseline, program, 250, published)
    if step["action"] != "stop_cycles" or step["lut_delta"] is not None or step["seed_reports_read"]:
        raise ValueError(f"Masked read-only staged driver did not stop before mapping: {step}")
    return step


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=ARTIFACTS / "measurement.json")
    parser.add_argument("--raw-evidence", type=Path, default=ARTIFACTS / "raw-evidence.tar.xz")
    args = parser.parse_args()
    data = args.receipt.read_bytes()
    receipt = json.loads(data)
    cores = receipt["cores"]
    if receipt["status"] != "completed" or any(core["status"] != "verified" for core in cores.values()):
        raise ValueError("Replay needs all three verified native receipts")
    if json.loads(DISCOVERY.read_text())["top"][0]["formula"] != cores["sum1"]["formula"]:
        raise ValueError("The frozen stock-only discovery did not rank Sum1 first")
    stock = cores["stock"]
    baseline = {
        "cycles": stock["runs"]["stock"]["window_cycles"], "instret": stock["runs"]["stock"]["instret"],
        "fmax_mhz": stock["median_mhz"], "luts": stock["luts"],
    }
    orders = [
        replay_order(order, cores, baseline, receipt["cap"])
        for order in [["incumbent", "sum1"], ["sum1", "incumbent"]]
    ]
    if any(row["winner"] != "sum1" or row["winner_raw_speedup"] != cores["sum1"]["speedup"] for row in orders):
        raise ValueError("The replayed endpoint differs from the exhaustive measured endpoint")
    result = {
        "schema": "isaforge-pace-sha256-gate-replay-v1",
        "measurement_sha256": hashlib.sha256(data).hexdigest(),
        "cap": receipt["cap"],
        "accounting": (
            "Sum of matched recorded stages. Common stock is charged once in both orders. "
            "Replayed stage totals exclude changed-order interactions and gate overhead. "
            "Both policies pay for two candidates through simulation."
        ),
        "actual_exhaustive_elapsed_s": receipt["measurement_elapsed_s"],
        "actual_exhaustive_stage_totals": receipt["stage_totals"],
        "orders": orders,
        "masked_driver_check": masked_read_only_check(
            args.raw_evidence, cores["incumbent"]["build"], cores["sum1"]["build"],
        ),
    }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
