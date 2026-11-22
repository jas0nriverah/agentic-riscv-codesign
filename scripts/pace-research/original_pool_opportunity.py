"""Identify unmeasured original singleton placements that could beat an archived incumbent."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_hardware_shortlist as archive
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.route_gate import feasible_score, read_stock_baseline


def scan():
    table = archive.rows(archive.RESULTS / "placeability.csv")
    short = {(r["program"], r["formula"]) for r in archive.rows(archive.RESULTS / "sweep-top10-placeable.csv")}
    by_key = {(r["program"], r["formula"]): r for r in table}
    if len(by_key) != len(table) or not short <= by_key.keys():
        raise ValueError("Inventory identities are duplicated or incomplete")
    programs = sorted({p for p, _ in by_key})
    baseline = {p: read_stock_baseline(ROOT / "hw/results/baseline.csv", p) for p in programs}
    opened = {}
    physical = {}
    measured_rows = 0
    for path in sorted((archive.RESULTS / "builds").glob("*.json")):
        core = json.loads(path.read_bytes())
        if len(core["slots"]) != 1:
            continue
        formula = core["slots"][0]["formula"]
        if core["id"] != path.stem or path.stem != archive.digest(json.dumps([formula]).encode())[:12]:
            raise ValueError(f"Unmatched physical receipt {path}")
        physical[path.stem] = formula
        if sorted(r["benchmark"] for r in core["rows"]) != programs or sorted(core["programs"]) != programs:
            raise ValueError(f"Expected exactly one measurement per program on {path.stem}")
        measured_rows += len(core["rows"])
        for row in core["rows"]:
            p = row["benchmark"]
            result = core["programs"][p]
            delta = core["luts"]["delta"]
            feasible_score(core, baseline[p], p, delta)
            if row["formula"] != formula or row["candidate_id"] != archive.candidate_id(p, formula):
                raise ValueError("Program or formula identity changed")
            key = p, formula
            actual = result["baseline_cycles"] - result["cycles"]
            if key not in by_key or not int(by_key[key]["placeable_sites_executed"]):
                if actual or result["instret_saved"]:
                    raise ValueError(f"Unexpected executable work outside public placement inventory {key}")
                continue
            r = by_key[key]
            if (result["per_formula"][formula]["fused_sites_executed"] != int(r["placeable_sites_executed"])
                    or result["instret_saved"] != int(r["placeable_saved"])):
                raise ValueError(f"Published placements differ for {key}")
            if key in opened:
                raise ValueError(f"Duplicate physical implementation for {key}")
            opened[key] = dict(build=path.stem, delta_lut4=delta, cycles_saved=actual,
                               cycles=result["cycles"], speedup=row["speedup"], median_mhz=core["fmax_mhz"]["median"])
    per_program = {}
    for p, stock in baseline.items():
        measured, unseen, extra = [], [], []
        stock_cycles = int(stock["cycles"])
        for (name, formula), r in by_key.items():
            if name != p or not int(r["placeable_sites_executed"]):
                continue
            saved, size = int(r["placeable_saved"]), int(r["size"])
            upper = estimated_cycles_saved(formula, size, saved, upper_bound=True)
            if not 0 <= upper < stock_cycles:
                raise ValueError("Cycle estimate cannot establish a finite ceiling")
            forecast = dict(formula=formula, build=archive.digest(json.dumps([formula]).encode())[:12],
                            estimated_max_cycles_saved=upper, stock_clock_ceiling=stock_cycles / (stock_cycles - upper))
            result = opened.get((p, formula))
            if result is None:
                unseen.append(forecast)
            else:
                point = estimated_cycles_saved(formula, size, saved)
                measured.append({**forecast, **result, "modeled_cycles_saved": point})
                if (p, formula) not in short:
                    extra.append(result["build"])
        cases = []
        for cap in archive.CAPS:
            feasible = [row for row in measured if row["delta_lut4"] <= cap and row["speedup"] > 1]
            incumbent = min(feasible, key=lambda row: (-row["speedup"], row["formula"]), default=None)
            speed = incumbent["speedup"] if incumbent else 1.0
            possible = [v["build"] for v in unseen if round(v["stock_clock_ceiling"], 4) > speed]
            cases.append(dict(cap=cap, archive_best_speedup=speed, archive_best_core=incumbent and incumbent["build"],
                              unmeasured_could_improve=possible))
        per_program[p] = dict(eligible=len(measured) + len(unseen), measured=measured, off_shortlist=extra,
                              unmeasured=unseen, caps=cases)
    return dict(configuration=archive.CONFIG, physical_cores=len(physical), program_core_measurements=measured_rows,
                inventory_entries=len(by_key), measured_eligible=len(opened), original_shortlist_entries=len(short),
                scope="Original historical one-formula firmware only. Hindsight screening assumes unknown cores fit "
                      "and can retain the full stock clock. Cycle ceilings are conditional on the instruction cost model.",
                programs=per_program)


if __name__ == "__main__":
    print(json.dumps(scan(), indent=1, allow_nan=False))
