"""Time an exhaustive evaluation in a clean tree after the pinned staged qrduino reproduction."""

import argparse
import csv
import hashlib
import json
import os
import platform
import resource
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hw.scripts.baseline import countLuts, readFmax

NATIVE = ROOT / "results/pace-cycle-selection/native"
CORE = "4fbc042947e4"
ENGINE = Path("generated/hw/engine") / CORE
BASE = Path("generated/hw/pace-stock.csv")
REQUEST = Path(f"generated/{CORE}.request.json")


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def persist(path, data):
    temporary = path.with_suffix(".partial.tmp")
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def measure(args, result):
    staged = read(args.staged_receipt)
    pins = read(NATIVE / "environment.json")["tools"]
    cad = args.tools / "oss-cad-suite"
    cross = args.tools / "xpack-riscv-none-elf-gcc-15.2.0-1/bin"
    tree = args.scratch / "work"
    if (
        staged["host"] != platform.node()
        or staged["allocation"] != os.environ.get("SLURM_JOB_ID")
        or staged["cpu_affinity"] != sorted(os.sched_getaffinity(0))
        or len(staged["cpu_affinity"]) != 1
        or staged["gate"]["action"] != "stop_cycles"
        or staged["gate"]["build"] != CORE
        or staged["fpga_tool_attempts"] != 0
        or staged["gate"]["cap"] != 250
    ):
        raise ValueError("Staged receipt and exhaustive CPU allocation, core or decision differ")

    result.update(staged=staged, cad_sha256={}, additional_queue_seconds=0)
    for rel, key in (
        ("bin/yosys", "yosys"),
        ("bin/nextpnr-ice40", "nextpnr-ice40"),
        ("libexec/yosys", "oss-cad-suite/libexec/yosys"),
        ("libexec/yosys-abc", "oss-cad-suite/libexec/yosys-abc"),
        ("libexec/nextpnr-ice40", "oss-cad-suite/libexec/nextpnr-ice40"),
    ):
        actual = sha(cad / rel)
        if actual != pins[key]["sha256"]:
            raise ValueError(f"CAD executable differs: {rel}")
        result["cad_sha256"][rel] = actual

    # Copy sources from the verified staged arm. Keep both arms' generated artifacts independent.
    staged_tree = args.staged_scratch / "work"
    shutil.copytree(
        staged_tree,
        tree,
        ignore=lambda folder, names: {"generated"} if Path(folder) == staged_tree else set(),
    )
    for rel, digest in staged["source_sha256"].items():
        if sha(tree / rel) != digest:
            raise ValueError(f"Source mismatch: {rel}")
    for rel in (BASE, REQUEST):
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staged_tree / rel, tree / rel)

    tools_dir = args.scratch / "bin"
    tools_dir.mkdir()
    for name in ("verilator", "riscv-none-elf-gcc"):
        shutil.copy2(args.staged_scratch / "bin" / name, tools_dir / name)
    env = dict(
        os.environ,
        ROUTING_VALIDATION_CROSS=str(cross),
        ROUTING_VALIDATION_CAD=str(cad),
        PATH=os.pathsep.join((str(tools_dir), str(cross), os.environ["PATH"])),
        VERILATOR_ROOT=str(cad / "share/verilator"),
        OMP_NUM_THREADS="1",
    )
    for key in ("MAKEFLAGS", "MFLAGS"):
        env.pop(key, None)
    for name in ("gcc", "g++", "python3"):
        if sha(Path(shutil.which(name, path=env["PATH"]))) != staged["pinned_executable_sha256"][name]:
            raise ValueError(f"Host executable differs: {name}")
    for key, digest in staged["pinned_executable_sha256"].items():
        if key.startswith(("oss-cad-suite/", "xpack-riscv-")):
            path = args.tools / key
        elif key.startswith("riscv-none-elf-"):
            path = cross / key
        else:
            continue
        if sha(path) != digest:
            raise ValueError(f"Reused tool differs: {key}")

    make = [
        "/usr/bin/make",
        "-j1",
        "-o",
        "benchmarks/embench/.git",
        "-o",
        str(BASE),
        "RISCV_PREFIX=riscv-none-elf-",
        "HW_SIM_JOBS=1",
        "CANDIDATE_MAX_SIZE=4",
        "SHELL=/bin/bash",
        ".SHELLFLAGS=-o pipefail -c",
        f"HW_BASELINE={BASE}",
        "PROGRAMS=qrduino",
        f"CANDIDATES={REQUEST}",
        f"EN_B={ENGINE}",
        f"YOSYS={cad}/bin/yosys",
        f"NEXTPNR={cad}/bin/nextpnr-ice40",
    ]
    phases = result["exhaustive_phases"] = {}
    deadline = time.monotonic() + 900

    def phase(name, target):
        if (tree / target).exists():
            raise ValueError(f"Target was already built: {target}")
        limit = min(180, deadline - time.monotonic())
        if limit <= 0:
            raise TimeoutError("Overall exhaustive limit exceeded")
        log = args.scratch / (name + ".log")
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.monotonic()
        with log.open("x") as stream:
            proc = subprocess.run(
                ["timeout", "-k", "3", str(limit), *make, str(target)],
                cwd=tree,
                env=env,
                stdout=stream,
                stderr=subprocess.STDOUT,
                check=False,
            )
        elapsed = time.monotonic() - start
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        phases[name] = {
            "wall_s": elapsed,
            "user_s": after.ru_utime - before.ru_utime,
            "system_s": after.ru_stime - before.ru_stime,
            "exit_code": proc.returncode,
        }
        persist(args.output, result)
        if proc.returncode or not (tree / target).is_file():
            raise RuntimeError(f"{name} failed: {log.read_text()[-1500:]}")

    phase("prepare_manifest", ENGINE / "manifest.json")
    if sha(tree / ENGINE / "manifest.json") != staged["manifest_sha256"]:
        raise ValueError("Manifest mismatch")
    for mode in ("stock", "fused"):
        target = ENGINE / "runs" / mode / "qrduino.json"
        phase("simulate_" + mode, target)
        if read(tree / target) != staged["runs"][mode]:
            raise ValueError(f"Simulation mismatch: {mode}")
    for mode, path in (
        ("stock", Path("generated/hw/programs/qrduino.bin")),
        ("fused", ENGINE / "programs/qrduino-fused.bin"),
    ):
        if sha(tree / path) != staged["flat_image_sha256"][mode]:
            raise ValueError(f"Candidate image mismatch: {mode}")

    phase("map", ENGINE / "synth/core_top.json")
    clocks = {}
    for seed in range(1, 11):
        name = f"seed{seed}"
        target = ENGINE / "route" / name / "report.json"
        phase(name, target)
        clocks[str(seed)], _ = readFmax(tree / target)
    with (tree / BASE).open() as stream:
        (stock,) = (r for r in csv.DictReader(stream) if r["benchmark"] == "qrduino")
    area = countLuts(tree / ENGINE / "synth/core_top.json") - int(stock["luts"])
    speed = round(
        staged["cycle_only_speedup"] * min(1, median(clocks.values()) / float(stock["fmax_mhz"])), 4
    )
    reference = read(NATIVE / (CORE + ".json"))
    result["hardware"] = {
        "lut_delta": area,
        "seed_mhz": clocks,
        "median_mhz": median(clocks.values()),
        "mapped_netlist_sha256": sha(tree / ENGINE / "synth/core_top.json"),
        "speedup": speed,
        "best_retained": max(staged["gate"]["incumbent"], speed if area <= 250 else 1),
    }
    result["archive_parity"] = {
        "lut_delta": area == reference["luts"]["delta"],
        "seed_clocks": clocks == reference["fmax_mhz"],
        "speedup": speed == reference["row"]["speedup"],
    }
    timed = [p for name, p in phases.items() if name != "prepare_manifest"]
    exhaustive = sum(p["wall_s"] for p in timed)
    gate = staged["timing"]["gate"]
    result["comparison"] = {
        "exhaustive_wall_s": exhaustive,
        "staged_wall_s": gate["elapsed_seconds"],
        "exhaustive_cpu_s": sum(p["user_s"] + p["system_s"] for p in timed),
        "staged_cpu_s": gate["user_cpu_seconds"] + gate["system_cpu_seconds"],
        "wall_seconds_saved": exhaustive - gate["elapsed_seconds"],
        "wall_ratio": exhaustive / gate["elapsed_seconds"],
    }
    evidence = args.output.with_suffix(".tar.gz")
    with tarfile.open(evidence, "x:gz") as archive:
        for name in phases:
            archive.add(args.scratch / (name + ".log"), arcname=f"phases/{name}.log")
        for name in (
            "manifest.json",
            "runs/stock/qrduino.json",
            "runs/fused/qrduino.json",
            *(f"route/seed{s}/report.json" for s in range(1, 11)),
        ):
            archive.add(tree / ENGINE / name, arcname=name)
    result["evidence"] = {"file": evidence.name, "sha256": sha(evidence)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tools", "staged-scratch", "staged-receipt", "scratch", "output"):
        parser.add_argument("--" + name, type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()
    args.scratch.mkdir()
    with args.output.open("x") as f:
        f.write("{}\n")
    result = {"status": "running"}
    try:
        measure(args, result)
    except Exception as exc:
        result.update(status="failed", error=str(exc))
        persist(args.output, result)
        raise
    result["status"] = "verified" if all(result["archive_parity"].values()) else "parity_discrepancy"
    persist(args.output, result)
    if result["status"] != "verified":
        sys.exit("Exhaustive measurements differed from the original pilot; see the parity checks in the receipt.")
