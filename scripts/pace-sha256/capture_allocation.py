"""Capture a running CPU-only PACE ICE allocation for an exact SHA-256 replication."""

import argparse
from datetime import datetime
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.validate_cpu_sha256 import ALLOCATION, PROTOCOL, PROTOCOL_INPUT, ROOT, load_run_inputs, read_json


def query(*command):
    return subprocess.check_output(command, text=True).strip()


def capture(directory):
    job_id = os.environ["SLURM_JOB_ID"]
    columns = ("JobIDRaw", "Account", "QOS", "Partition", "Submit", "Eligible",
               "Start", "Timelimit", "AllocCPUS", "AllocTRES", "NodeList", "State", "User")
    fields = [f"{key}%300" if key == "AllocTRES" else key for key in columns]
    lines = query("sacct", "-X", "-n", "-P", "-j", job_id, "-o", ",".join(fields)).splitlines()
    slurm, = (dict(zip(columns, line.split("|"), strict=True))
              for line in lines if line.split("|", 1)[0] == job_id)
    cluster, = (line.split("=", 1)[1].strip()
                for line in query("scontrol", "show", "config").splitlines()
                if line.startswith("ClusterName "))
    host = platform.node()
    nodes = query("scontrol", "show", "hostnames", slurm["NodeList"]).splitlines()
    original = read_json(ALLOCATION)
    if (slurm["State"] != "RUNNING" or slurm["User"] != getpass.getuser()
            or host.split(".")[0] not in {node.split(".")[0] for node in nodes}
            or cluster != original["cluster"] or slurm["QOS"] != original["slurm"]["QOS"]
            or any("gpu" in item.lower() for item in slurm["AllocTRES"].split(","))):
        raise ValueError("Run inside your separately authorized CPU-only PACE ICE allocation")

    protocol = read_json(PROTOCOL)
    protocol["native_budget"]["allocation_id"] = job_id
    protocol_text = json.dumps(protocol, indent=2) + "\n"
    hashes = dict(original["input_sha256"])
    for path, expected in hashes.items():
        if path != PROTOCOL_INPUT and hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen input differs: {path}")
    hashes[PROTOCOL_INPUT] = hashlib.sha256(protocol_text.encode()).hexdigest()
    queue_seconds = (datetime.fromisoformat(slurm["Start"]) - datetime.fromisoformat(slurm["Eligible"])).total_seconds()
    manifest = {
        "cluster": cluster, "host": host, "kernel": platform.release(), "slurm": slurm,
        "allocation_queue_seconds": queue_seconds, "pilot_additional_queue_seconds": 0,
        "driver_affinity_allowed_cpus": sorted(os.sched_getaffinity(0)),
        "module_environment": os.environ.get("LOADEDMODULES", "").split(":"),
        "gpu_tres_granted": 0, "input_sha256": hashes,
    }
    protocol_path = directory / "protocol.json"
    allocation_path = directory / "allocation.json"
    with protocol_path.open("x") as stream:
        stream.write(protocol_text)
    with allocation_path.open("x") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    load_run_inputs(protocol_path, allocation_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    try:
        capture(args.output_directory)
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Allocation capture failed: {error}\n")


if __name__ == "__main__":
    main()
