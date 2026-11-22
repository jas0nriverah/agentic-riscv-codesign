"""Compare one cycle-ordered schedule with the original request order on frozen archive prefixes."""

import argparse
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from hw.engine.route_gate import SEEDS, competitive_stage, feasible_score, read, read_stock_baseline
from hw.isaforge.features import candidate_id

FREQUENCY = ROOT / "results/pace-cycle-selection/decisions.json"
CYCLE_FIRST = ROOT / "results/cpu-node-pace/base217-cycle-first-shortlist.json"
CANDIDATES = ROOT / "results/pace-hardware-selection/candidates.json"
BASELINE = ROOT / "hw/results/baseline.csv"
BUILDS = ROOT / "hw/engine/results/builds"


def measure_prefix(requests, stock, cap, observe, *, batch):
    """Expose each archived outcome to the gate only at its measurement stage."""
    incumbent = 1.0
    stock_cycles = int(stock["cycles"])
    attempts = [{"candidate_id": identity, "simulated_cycles": None} for identity in requests]

    if batch:
        for attempt in attempts:
            attempt["simulated_cycles"] = observe(attempt["candidate_id"], "simulate")
        # Within one stock baseline, increasing cycles means decreasing stock/candidate cycles.
        # Python's stable sort preserves the original request order on ties.
        attempts.sort(key=lambda attempt: attempt["simulated_cycles"])

    for attempt in attempts:
        identity = attempt["candidate_id"]
        area = None
        clocks = []
        before = incumbent
        while True:
            action = competitive_stage(
                stock_cycles,
                stock["fmax_mhz"],
                incumbent,
                cap,
                attempt["simulated_cycles"],
                area,
                clocks,
                rounded_mhz=True,
            )
            if action == "simulate":
                attempt["simulated_cycles"] = observe(identity, action)
            elif action == "map":
                area = observe(identity, action)
            elif action == "route":
                clocks.append(observe(identity, action, SEEDS[len(clocks)]))
            else:
                if action == "verify":
                    incumbent = max(incumbent, observe(identity, action))
                break
        attempt.update(
            opened_lut_delta=area,
            opened_seed_mhz=clocks,
            action=action,
            before=before,
            after=incumbent,
        )

    return {
        "best": incumbent,
        "mappings": sum(a["opened_lut_delta"] is not None for a in attempts),
        "seed_routes": sum(len(a["opened_seed_mhz"]) for a in attempts),
        "attempts": attempts,
    }


def frozen_prefixes():
    frequency = {
        (r["program"], r["cap"], r["allowance"]): (r["attempted"], r["speedup"])
        for r in read(FREQUENCY)["decisions"]
        if r["policy"] == "frequency"
    }
    cycle_first = {
        (program, r["cap"], r["allowance"]): (r["cycle_first"]["attempts"], r["cycle_first"]["score"])
        for program, rows in read(CYCLE_FIRST)["decisions_by_program"].items()
        for r in rows
    }
    if frequency.keys() != cycle_first.keys():
        raise ValueError("Frozen policies cover different scenarios")
    for policy, rows in (("frequency", frequency), ("base217_cycle_first", cycle_first)):
        for (program, cap, allowance), (attempted, published) in rows.items():
            requests = [a["candidate_id"] for a in attempted]
            if cap not in (100, 250, 500, 750) or allowance not in (1, 3):
                raise ValueError("Unexpected cap or allowance in frozen requests")
            if len(requests) > allowance or len(requests) != len(set(requests)):
                raise ValueError("Invalid charged request prefix")
            yield policy, program, cap, allowance, requests, published


def run():
    # The catalog locates builds. Measurements come from the per-build receipts.
    builds = {r["candidate_id"]: (r["program"], r["build"]) for r in read(CANDIDATES)}

    @cache
    def load_build(program, identity):
        expected_program, core = builds[identity]
        report = read(BUILDS / f"{core}.json")
        (row,) = [r for r in report["rows"] if r["benchmark"] == program]
        if (
            expected_program != program
            or report["id"] != core
            or report["priority"] != [row["formula"]]
            or row["candidate_id"] != identity
            or candidate_id(program, row["formula"]) != identity
        ):
            raise ValueError("Crossed program or build identity")
        return report

    rows = []
    for policy, program, cap, allowance, requests, published in frozen_prefixes():
        stock = read_stock_baseline(BASELINE, program)

        def observe(identity, stage, seed=None):
            report = load_build(program, identity)
            if stage == "simulate":
                proof = report["programs"][program]
                if (
                    not proof["verified"]
                    or not proof["stock_unchanged"]
                    or proof["baseline_cycles"] != int(stock["cycles"])
                    or proof["baseline_instret"] != int(stock["instret"])
                ):
                    raise ValueError("Expected verified simulation against matched stock")
                return proof["cycles"]
            if stage == "map":
                if report["luts"]["baseline"] != int(stock["luts"]):
                    raise ValueError("Mapping uses a different stock core")
                return report["luts"]["delta"]
            if stage == "route":
                return report["fmax_mhz"]["per_seed"][str(seed)]
            if stage == "verify":
                return feasible_score(report, stock, program, cap)
            raise ValueError(f"Unexpected measurement stage {stage}")

        original = measure_prefix(requests, stock, cap, observe, batch=False)
        batch = measure_prefix(requests, stock, cap, observe, batch=True)

        # Check each endpoint independently of both staged schedules.
        exhaustive = 1.0
        for identity in requests:
            report = load_build(program, identity)
            if report["luts"]["delta"] <= cap:
                exhaustive = max(exhaustive, feasible_score(report, stock, program, cap))
        if original["best"] != exhaustive or batch["best"] != exhaustive or exhaustive != published:
            raise ValueError(f"Endpoint mismatch for {policy}, {program}, +{cap} LUT4, {allowance} builds")

        rows.append({
            "policy": policy,
            "program": program,
            "cap_lut4": cap,
            "allowance": allowance,
            "charged_requests": requests,
            "published_best": published,
            "exhaustive_best": exhaustive,
            "original_order": original,
            "cycle_bound_order": batch,
        })

    totals = {}
    for policy in ("frequency", "base217_cycle_first"):
        totals[policy] = {}
        for allowance in (1, 3):
            subset = [r for r in rows if r["policy"] == policy and r["allowance"] == allowance]
            stage_totals = {
                order: {metric: sum(r[order][metric] for r in subset) for metric in ("mappings", "seed_routes")}
                for order in ("original_order", "cycle_bound_order")
            }
            totals[policy][str(allowance)] = {
                "scenarios": len(subset),
                "charged_requests": sum(len(r["charged_requests"]) for r in subset),
                **stage_totals,
                "saved": {
                    metric: stage_totals["original_order"][metric] - stage_totals["cycle_bound_order"][metric]
                    for metric in ("mappings", "seed_routes")
                },
            }

    return {
        "scope": (
            "Archival replay of charged one- and three-build prefixes. Each schedule is charged separately in "
            "each scenario. The original gate simulates and processes candidates in request order. The batch "
            "schedule simulates all charged requests in original order and then processes candidates by descending "
            "stock cycles / simulated cycles, with ties in request order. Both use the existing route gate, "
            "two-decimal archive clocks and ascending seeds. Counts are simulated measurement requests."
        ),
        "input_sha256": {
            str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest()
            for path in (FREQUENCY, CYCLE_FIRST, CANDIDATES, BASELINE)
        },
        "seeds": list(SEEDS),
        "totals": totals,
        "scenarios": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.dumps(run(), indent=1, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(payload)
    else:
        print(payload, end="")
