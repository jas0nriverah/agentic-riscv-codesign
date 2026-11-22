"""Check the eight-iteration Booth prototype against the serial instruction's PCPI bench."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from measure_edn_serial import ROOT, toolchain
from serial_mul16_lut_witness import BENCH, MODULE


TOP = "pcpi_signed_mul16_booth"
SOURCE = ROOT / f"hw/engine/prototypes/{TOP}.v"
WORKLOADS = ROOT / "results/cpu-node-pace/shared-serial-measurement/evaluation.json"
WITNESS = ROOT / "results/cpu-node-pace/shared-serial-measurement/development/hard-carry.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(cad, work):
    work.mkdir()
    affinity = sorted(os.sched_getaffinity(0))
    if len(affinity) != 1:
        raise ValueError("Pin the isolated experiment to a single CPU")
    _, tool_hashes = toolchain(cad)
    record = {"status": "incomplete", "cpu_affinity": affinity, "job": os.environ.get("SLURM_JOB_ID"),
              "original_bench_sha256": sha(BENCH), "rtl_sha256": sha(SOURCE),
              "tool_sha256": tool_hashes, "stages": {}}
    start = time.monotonic()

    def run(stage, executable, *args):
        command = [str(cad / "bin" / executable), *map(str, args)]
        log = work / f"{stage}.log"
        before = time.monotonic()
        with log.open("w") as stream:
            result = subprocess.run(command, cwd=work, stdout=stream, stderr=subprocess.STDOUT,
                                    timeout=min(30, max(0.01, 115 - (before - start))))
        record["stages"][stage] = {"exit": result.returncode, "wall_s": time.monotonic() - before,
                                   "log_sha256": sha(log)}
        result.check_returncode()
        return log.read_text()

    try:
        original = BENCH.read_text()
        witness = json.loads(WITNESS.read_bytes())
        if sha(BENCH) != witness["verification"]["testbench_sha256"]:
            raise ValueError("Serial bench changed")
        if original.count("i < 16;") != 1 or original.count("iterations=16") != 1:
            raise ValueError("Unexpected iteration assertions in serial bench")
        bench = original.replace(MODULE, TOP).replace("i < 16;", "i < 8;").replace("iterations=16", "iterations=8")
        (work / "bench.sv").write_text(bench)
        shutil.copyfile(SOURCE, work / "booth.v")
        cells = cad / "share/yosys/ice40/cells_sim.v"
        for mode in ("source", "mapped"):
            rtl = "booth.v"
            if mode == "mapped":
                run("map", "yosys", "-p", f"read_verilog booth.v; synth_ice40 -top {TOP} -json mapped.json; "
                    "check -assert; write_verilog -noattr mapped.v")
                rtl = "mapped.v"
            run(f"{mode}_compile", "iverilog", "-g2012", "-s", "tb_" + TOP, "-o", "tb", cells, rtl, "bench.sv")
            log = run(f"{mode}_simulate", "vvp", "tb")
            if "PASS cases=4145 iterations=8" not in log.splitlines():
                raise ValueError(f"Missing {mode} functional verification")
        netlist = json.loads((work / "mapped.json").read_bytes())["modules"][TOP]
        counts = Counter(cell["type"] for cell in netlist["cells"].values())
        if counts["SB_MAC16"] or not counts["SB_CARRY"]:
            raise ValueError("Expected fabric carry implementation")
        area = counts["SB_LUT4"]
        record.update(status="complete", standalone_cells=dict(sorted(counts.items())),
                      mapped_sha256=sha(work / "mapped.json"), source_and_mapped_cases_each=4145,
                      modeled_service_cycles=13, candidate_builds=0,
                      heuristic_integrated_lut4=area + 45, within_heuristic_cap=area + 45 <= 250)
        baseline = json.loads(WORKLOADS.read_bytes())
        stock_mhz = baseline["physical"]["cores"]["stock"]["median_mhz"]
        record["workloads"] = {}
        for name, hits in (("edn-fir-unrolled", 546273), ("matmult-four-column-typed", 368000)):
            stock = baseline["workloads"][name]["stock"]["window_cycles"]
            projected = stock - (40 - 13) * hits
            record["workloads"][name] = {"stock_cycles": stock, "proved_executions": hits,
                                        "projected_cycles": projected,
                                        "stock_clock_projection": stock / projected,
                                        "minimum_mhz_for_1_8": 1.8 * stock_mhz * projected / stock}
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        record.update(status="inconclusive", error=str(error))
    finally:
        record["elapsed_s"] = time.monotonic() - start
        (work / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    result = check(args.cad.resolve(), args.work.resolve())
    print(json.dumps(result, indent=2))
    raise SystemExit(result["status"] != "complete")
