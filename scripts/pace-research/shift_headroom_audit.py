"""Compare the two headroom rules and their actual staged costs on archived builds."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hw.engine.cycle_cost import estimated_cycles_saved

RESULTS = ROOT / "results"


def read(path):
    return json.loads(path.read_text())


def summarize(bounded, staged):
    old = read(RESULTS / "selection-iterations/headroom/replay.json")
    old_stages = read(RESULTS / "selection-iterations/routing/decisions.json")
    changes, programs = [], {}
    for a, b in zip(old["decisions"], bounded["decisions"], strict=True):
        key = {k: a[k] for k in ("program", "cap", "allowance")}
        if any(b[k] != v for k, v in key.items()) or a["current"] != b["current"]:
            raise ValueError("Unequal program, cap, allowance or fixed-prefix baseline")
        before, after = a["adaptive"], b["adaptive"]
        tally = programs.setdefault(key["program"], Counter())
        tally["scenarios"] += 1
        tally["same_endpoint"] += before["speedup"] == after["speedup"]
        if before["attempted"] != after["attempted"]:
            changes.append({**key, "before": before, "after": after})
            tally["changed_prefix"] += 1

    points = read(RESULTS / "pace-cycle-selection/points.json")
    native = RESULTS / "pace-cycle-selection/native"
    stock = int(read(native / "stock.json")["stock"]["qrduino"]["cycles"])
    requests = read(native / "requests.json")["policies"]["frequency"]
    outcomes = read(native / "pilot.json")["policies"]["frequency"]["attempts"]
    for request, outcome in zip(requests, outcomes, strict=True):
        if request["formula"] != outcome["formula"] or outcome["status"] != "verified":
            raise ValueError("Unexpected QR measurement")
        points.append({**request, "program": "qrduino", "placeable_saved": request["saved"],
                       "actual_cycles_saved": stock - outcome["cycles"]})

    checks, unequal = Counter(), []
    for row in points:
        upper = estimated_cycles_saved(row["formula"], row["size"], row["placeable_saved"], upper_bound=True)
        actual = row["actual_cycles_saved"]
        checks["measured"] += 1
        checks["matched"] += actual == upper
        checks["above_bound"] += actual > upper
        if actual != upper:
            unequal.append({"program": row["program"], "formula": row["formula"],
                            "actual_cycles_saved": actual, "modeled_upper": upper})
    stages = {n: {"before": v, "after": staged["adaptive_totals"][n]}
              for n, v in old_stages["adaptive_totals"].items()}
    return {"configuration": bounded["configuration"], "by_program": programs,
            "changed_archive_decisions": changes, "staged_costs": stages,
            "qrduino": {"before": old["qrduino"]["adaptive"], "after": bounded["qrduino"]["adaptive"]},
            "post_replay_measurement_check": {**checks, "unequal": unequal}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bounded", type=Path)
    parser.add_argument("staged", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(read(args.bounded), read(args.staged)), indent=2, allow_nan=False))
