"""Price unopened, bound firmware against an available verified singleton for the same program."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import replay_cycle_selection as selection
from hw.engine.cycle_cost import estimated_cycles_saved
from hw.engine.route_gate import feasible_score, read_stock_baseline


def assess(transfer, opened, cap):
    program = transfer["program"]
    baseline = read_stock_baseline(ROOT / "hw/results/baseline.csv", program)
    stock = int(baseline["cycles"])
    if (transfer["stock_cpu"]["window_cycles"] != stock or transfer["stock_cpu"]["error"] is not None
            or transfer["stock_cpu"]["exit_word"] != 1 or transfer["stock_cpu"]["instret"] != int(baseline["instret"])):
        raise ValueError("Stock trace does not match verified baseline")
    incumbent = feasible_score(opened, baseline, program, cap)
    if selection.singleton_id(opened["slots"][0]["formula"]) != opened["id"]:
        raise ValueError("Incorrect opened singleton identity")
    sizes = {r["formula"]: int(r["size"]) for r in selection.archive.rows(selection.archive.RESULTS / "placeability.csv")
             if r["program"] == program}
    decisions = []
    for row in transfer["candidates"]:
        if row["build"] == opened["id"]:
            continue
        stats = row["after"]
        executions = Counter(stats["by_logical_formula"])
        if (any(type(n) is not int or n < 0 for n in executions.values())
                or sum(executions.values()) != stats["executions"]
                or sum(n * (sizes[f] - 1) for f, n in executions.items()) != stats["retired_saved"]):
            raise ValueError("Fused site counts do not reconcile")
        potential = sum(estimated_cycles_saved(f, sizes[f], n * (sizes[f] - 1), upper_bound=True)
                        for f, n in executions.items())
        candidate_cycles = stock - potential
        ceiling = stock / candidate_cycles if 0 < candidate_cycles <= stock else None
        decisions.append({"build": row["build"], "formula": row["formula"], "optimistic_cycles_saved": potential,
                          "estimated_best_cycles": candidate_cycles, "estimated_stock_clock_ceiling": ceiling,
                          "keep": incumbent <= 1 or ceiling is None or round(ceiling, 4) >= incumbent})
    return {"program": program, "cap": cap, "opened_incumbent": opened["id"], "verified_speedup": incumbent,
            "incumbent_integrated_lut_delta": opened["luts"]["delta"], "unopened": decisions,
            "scope": "Conditional cycle-model screen with the original verified firmware available. "
                     "The clock ratio is capped at one. Each unopened request retains its own unmeasured timing."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transfer", type=Path, required=True)
    parser.add_argument("--incumbent", type=Path, required=True)
    parser.add_argument("--cap", required=True, type=int)
    args = parser.parse_args()
    print(json.dumps(assess(json.loads(args.transfer.read_bytes()), json.loads(args.incumbent.read_bytes()), args.cap),
                     indent=2, allow_nan=False))
