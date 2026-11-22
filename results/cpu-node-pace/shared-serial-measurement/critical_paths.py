"""Summarize the measured serial core's internal critical path for each frozen route."""

import json
import sys
from pathlib import Path
from statistics import median


def critical_path(report):
    clock, = report["fmax"]
    domain = "posedge " + clock
    path, = (item["path"] for item in report["critical_paths"]
             if item["from"] == item["to"] == domain)
    nets = [edge["net"] for edge in path if "net" in edge]
    prefix = "genblk1.engine.unit.unit."
    carry_nets = [net for net in nets if net.startswith(prefix + "carry_")]
    return {
        "start_cell": path[0]["from"]["cell"],
        "end_cell": path[-1]["to"]["cell"],
        "carry_nets": carry_nets,
        "routing_ns": sum(edge["delay"] for edge in path if edge["type"] == "routing"),
        "total_ns": sum(edge["delay"] for edge in path),
        "routed_mhz": report["fmax"][clock]["achieved"],
    }


def summarize(directory):
    receipt = json.loads((directory / "receipt.json").read_bytes())
    if receipt["route_seeds"] != list(range(1, 11)) or receipt["status"] != "complete":
        raise ValueError("Expected a completed ten-seed measurement")
    result = {}
    for role in ("stock", "candidate"):
        paths = {}
        for seed in receipt["route_seeds"]:
            report = json.loads((directory / f"{role}-seed{seed}.json").read_bytes())
            paths[seed] = critical_path(report)
        result[role] = {
            "seeds": paths,
            "paths_with_serial_carry": sum(bool(path["carry_nets"]) for path in paths.values()),
            "median_critical_path_ns": median(path["total_ns"] for path in paths.values()),
            "median_routing_ns": median(path["routing_ns"] for path in paths.values()),
        }
    return result


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
