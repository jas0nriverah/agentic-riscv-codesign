"""Measure the frozen SHA-256 stock, fragment and Sum1 on one PACE CPU."""

import argparse
import csv
import hashlib
import json
import os
import platform
import resource
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from hw.engine.units import plan
from hw.scripts.baseline import countLuts, readFmax
from scripts.validate_cpu_sha256 import ALLOCATION, PROTOCOL, SOFTWARE, load_run_inputs

PROGRAM = "nettle-sha256"
STOCK = Path("generated/hw")
ENGINE = STOCK / "engine"
BASELINE = STOCK / "matched-stock.csv"
SEEDS = tuple(str(seed) for seed in range(1, 11))
CAP = 250
INCUMBENT = "xor(add(srli(in0,2),slli(in0,30)),in1)"
SUM1 = "xor(xor(add(srli(in0,6),slli(in0,26)),add(srli(in0,11),slli(in0,21))),add(srli(in0,25),slli(in0,7)))"
PINNED = ROOT / "results/pace-cycle-selection/native/environment.json"
AUDIT = ROOT / "results/selection-iterations/sha256/sigma.json"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def persist(path, data):
    staging = path.with_suffix(".partial.tmp")
    staging.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    staging.replace(path)


def verify_preflight(args, protocol, allocation):
    affinity = sorted(os.sched_getaffinity(0))
    if len(affinity) != 1 or os.environ.get("SLURM_JOB_ID") != args.allocation:
        raise RuntimeError("Pin to one CPU in the authorized running allocation")
    if (args.allocation != protocol["native_budget"]["allocation_id"]
            or platform.node() != allocation["host"]
            or not set(affinity).issubset(allocation["driver_affinity_allowed_cpus"])):
        raise ValueError("Allocation, host or CPU affinity differs from the allocation manifest")
    pins = read(PINNED)["tools"]
    paths = {
        "bin/yosys": (args.cad / "bin/yosys", "yosys"),
        "bin/nextpnr-ice40": (args.cad / "bin/nextpnr-ice40", "nextpnr-ice40"),
    }
    for tool in ("yosys", "yosys-abc", "nextpnr-ice40", "verilator_bin"):
        key = f"libexec/{tool}"
        paths[key] = (args.cad / key, f"oss-cad-suite/{key}")
    for tool in ("objcopy", "objdump", "nm"):
        key = f"riscv-none-elf-{tool}"
        paths[key] = (args.cross / key, key)
    xpack = args.cross.parent.name
    for rel in ("bin/riscv-none-elf-gcc", "libexec/gcc/riscv-none-elf/15.2.0/cc1"):
        paths[rel] = (args.cross.parent / rel, f"{xpack}/{rel}")
    hashes = {}
    for name, (path, key) in paths.items():
        hashes[name] = sha(path)
        if hashes[name] != pins[key]["sha256"]:
            raise ValueError(f"Tool differs from pinned PACE executable: {path}")
    host_tools = {}
    for tool in ("gcc", "g++", "python3"):
        resolved = shutil.which(tool)
        if resolved is None:
            raise ValueError(f"Missing pinned host executable: {tool}")
        path = Path(resolved)
        digest = sha(path)
        if digest != pins[tool]["sha256"]:
            raise ValueError(f"Host executable differs from the original PACE run: {path}")
        host_tools[tool] = {"path": str(path), "sha256": digest}
    return affinity, hashes, host_tools


def good_run(run):
    return run["error"] is None and run["exit_word"] == 1 and run["window_cycles"] > 0


def measure(args, receipt, protocol):
    work = args.work
    logs = args.logs
    logs.mkdir()
    wrappers = logs / "bin"
    wrappers.mkdir()
    gcc = wrappers / "riscv-none-elf-gcc"
    gcc.write_text(
        "#!/bin/bash\nexec env -i "
        f"PATH={shlex.quote(str(args.cross) + ':/usr/bin:/bin')} "
        f"{shlex.quote(str(args.cross / gcc.name))} \"$@\"\n"
    )
    gcc.chmod(0o700)
    env = dict(os.environ, PATH=os.pathsep.join(
        (str(wrappers), str(args.cross), os.environ["PATH"])
    ), VERILATOR_ROOT=str(args.cad / "share/verilator"), OMP_NUM_THREADS="1")
    for key in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES"):
        env.pop(key, None)
    common = [
        "/usr/bin/make", "-j1", "-o", str(args.embench / ".git"),
        "-o", str(BASELINE), "-o", str(ENGINE / "finder" / f"{PROGRAM}.json"),
        "RISCV_PREFIX=riscv-none-elf-", "HW_SIM_JOBS=1", f"PROGRAMS={PROGRAM}",
        "HW_FREQ_MHZ=12", f"HW_SEEDS={' '.join(SEEDS)}", f"HW_BASELINE={BASELINE}",
        f"EMBENCH={args.embench}", f"VERILATOR={args.cad}/bin/verilator",
        f"YOSYS={args.cad}/bin/yosys", f"NEXTPNR={args.cad}/bin/nextpnr-ice40",
        "SHELL=/bin/bash", ".SHELLFLAGS=-o pipefail -c",
    ]
    source_paths = (
        "Makefile", "hw/hw.mk", "hw/engine/engine.mk", "hw/engine/units.py",
        "hw/engine/rewrite.py", "hw/engine/report.py", "hw/rtl/picorv32.v",
        "hw/rtl/core_top.v", "hw/sim/core_sim.cpp", "hw/synth/core_top.pcf",
        "hw/synth/ice40.ys", "hw/sw/startup.S", "hw/isaforge/rtl.py",
        "src/spike-setup/memory-layout.ld",
    )
    receipt["source_sha256"] = {path: sha(work / path) for path in source_paths}
    audit = read(AUDIT)
    software = read(SOFTWARE)
    for path in source_paths:
        blob = subprocess.check_output(
            ["git", "cat-file", "blob", f"{protocol['source_commit']}:{path}"], cwd=ROOT,
        )
        if receipt["source_sha256"][path] != hashlib.sha256(blob).hexdigest():
            raise ValueError(f"Work tree differs from frozen source: {path}")
    if receipt["source_sha256"]["hw/synth/core_top.pcf"] != protocol["pcf_sha256"]:
        raise ValueError("The pin constraints differ from the frozen protocol")
    for path in (
        work / "benchmarks/embench-hooks.c", args.embench / "support/main.c",
        args.embench / "support/beebsc.c", args.embench / f"src/{PROGRAM}/{PROGRAM}.c",
    ):
        if sha(path) != audit["source_sha256"][path.name]:
            raise ValueError(f"Benchmark source differs from discovery: {path}")
    stock_bin = STOCK / "programs" / f"{PROGRAM}.bin"
    stock_elf = stock_bin.with_suffix(".elf")
    trace_elf = Path("generated/programs") / stock_elf.name
    for target in (stock_bin, stock_elf, trace_elf):
        (work / target).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.stock_bin, work / stock_bin)
    shutil.copyfile(args.stock_elf, work / stock_elf)
    shutil.copyfile(args.stock_elf, work / trace_elf)
    finder = ENGINE / "finder" / f"{PROGRAM}.json"
    (work / finder).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.finder, work / finder)
    receipt["input_sha256"] = {"stock_bin": sha(work / stock_bin),
                              "stock_elf": sha(work / stock_elf),
                              "finder": sha(work / finder)}
    if receipt["input_sha256"]["stock_bin"] != audit["stock_binary_sha256"]:
        raise ValueError("Stock flat image differs from discovery")
    if receipt["input_sha256"]["finder"] != software["finder_sha256"]:
        raise ValueError("Finder site counts differ from the frozen software setup")
    common += ["-o", str(stock_elf), "-o", str(stock_bin)]
    start = time.monotonic()
    deadline = start + protocol["native_budget"]["measurement_total_timeout_seconds"]

    def phase(core, name, targets, extra=()):
        limit = min(protocol["native_budget"]["stage_timeout_seconds"], deadline - time.monotonic())
        if limit <= 0:
            raise TimeoutError("Overall native measurement time limit elapsed")
        for target in targets:
            if (work / target).exists():
                raise ValueError(f"Target was already built: {target}")
        log = logs / f"{core}-{name}.log"
        cmd = [*common, *extra, *map(str, targets)]
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.monotonic()
        with log.open("x") as stream:
            proc = subprocess.run(
                ["timeout", "-k", "3", str(limit), *cmd], cwd=work, env=env,
                stdout=stream, stderr=subprocess.STDOUT, check=False,
            )
        wall = time.monotonic() - start
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        entry = receipt["cores"][core]["stages"]
        entry[name] = {
            "wall_s": wall, "user_s": after.ru_utime - before.ru_utime,
            "system_s": after.ru_stime - before.ru_stime, "exit_code": proc.returncode,
            "targets": [str(target) for target in targets], "log_sha256": sha(log),
        }
        persist(args.output, receipt)
        if proc.returncode or any(not (work / target).is_file() for target in targets):
            raise RuntimeError(f"{core}/{name} failed: {log.read_text()[-2000:]}")

    def map_core(core, directory, extra=()):
        target = directory / "synth/core_top.json"
        phase(core, "map", [target], extra)
        values = receipt["cores"][core]
        values["luts"] = countLuts(work / target)
        values["mapped_netlist_sha256"] = sha(work / target)
        if core != "stock":
            values["lut_delta"] = values["luts"] - receipt["cores"]["stock"]["luts"]
        persist(args.output, receipt)

    def route_core(core, directory, extra=()):
        values = receipt["cores"][core]
        values["seed_mhz"] = {}
        values["seed_report_sha256"] = {}
        for seed in SEEDS:
            target = directory / "route" / f"seed{seed}" / "report.json"
            phase(core, f"route_seed{seed}", [target], extra)
            values["seed_mhz"][seed] = readFmax(work / target)[0]
            values["seed_report_sha256"][seed] = sha(work / target)
            persist(args.output, receipt)
        values["median_mhz"] = statistics.median(values["seed_mhz"].values())
        persist(args.output, receipt)

    stock = receipt["cores"]["stock"] = {"stages": {}}
    stock_run = STOCK / "runs" / f"{PROGRAM}.json"
    phase("stock", "simulate", [stock_run])
    run = read(work / stock_run)
    if not good_run(run) or run != audit["stock_observation"]:
        raise ValueError(f"Stock simulation disagrees with discovery: {run}")
    stock["runs"] = {"stock": run}
    map_core("stock", STOCK)
    route_core("stock", STOCK)
    row = {
        "benchmark": PROGRAM, "cycles": run["window_cycles"], "instret": run["instret"],
        "trace_instret": audit["roi_pcs"] + 1, "match": True, "luts": stock["luts"],
        "fmax_mhz": stock["median_mhz"],
        "fmax_min_mhz": round(min(stock["seed_mhz"].values()), 2),
        "fmax_max_mhz": round(max(stock["seed_mhz"].values()), 2),
    }
    with (work / BASELINE).open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    stock["status"] = "verified"
    stock["flat_image_sha256"] = {"stock": receipt["input_sha256"]["stock_bin"]}
    persist(args.output, receipt)

    def measure_candidate(core, formula, size):
        request = [{"formula": formula, "size": size, "benchmark": PROGRAM}]
        expected = plan(request, allowMul=False)
        directory = ENGINE / expected["id"]
        request_path = Path("generated") / f"{core}.request.json"
        persist(work / request_path, request)
        extra = (f"EN_B={directory}", f"CANDIDATES={request_path}")
        current = receipt["cores"][core] = {
            "build": expected["id"], "formula": formula, "size": size, "stages": {},
        }
        phase(core, "manifest", [directory / "manifest.json"], extra)
        manifest = read(work / directory / "manifest.json")
        if manifest["slots"] != expected["slots"]:
            raise ValueError(f"{core} manifest disagrees with frozen request")
        current["manifest_sha256"] = sha(work / directory / "manifest.json")
        marked = directory / "programs" / f"{PROGRAM}-marked.bin"
        phase(core, "rewrite", [marked], extra)
        if sha(work / marked) != receipt["input_sha256"]["stock_bin"]:
            raise ValueError(f"{core} marked program differs from stock")
        phase(core, "simulate", [directory / "runs" / mode / f"{PROGRAM}.json"
                                  for mode in ("stock", "fused")], extra)
        current["runs"] = {mode: read(work / directory / "runs" / mode / f"{PROGRAM}.json")
                           for mode in ("stock", "fused")}
        current["flat_image_sha256"] = {mode: sha(work / directory / "programs" / f"{PROGRAM}-{mode}.bin")
                                        for mode in ("marked", "fused")}
        pinned_images = software["variants"][core]["files_sha256"]
        if any(digest != pinned_images[f"{mode}.bin"]
               for mode, digest in current["flat_image_sha256"].items()):
            raise ValueError(f"{core} image SHA-256 differs from the frozen software setup")
        fused = current["runs"]["fused"]
        if current["runs"]["stock"] != run or not good_run(fused):
            raise ValueError(f"{core} simulator correctness check failed")
        if run["instret"] - fused["instret"] != (size - 1) * 60_800:
            raise ValueError(f"{core} retired saving disagrees with the frozen placement")
        micro_targets = [directory / "runs" / "micro" / f"{name}.json" for name in manifest["microtests"]]
        phase(core, "microtests", micro_targets, extra)
        for target, spec in zip(micro_targets, manifest["microtests"].values()):
            check = read(work / target)
            ok = (check["error"] is None and check["exit_word"] == 1) if spec["expect"] == "pass" else check["error"] == "processor trap"
            if not ok:
                raise ValueError(f"{core} failed {target.name}")
        map_core(core, directory, extra)
        if current["lut_delta"] > CAP:
            current["status"] = "over_cap"
            persist(args.output, receipt)
            return
        route_core(core, directory, extra)
        phase(core, "critical_paths", [directory / "critical_paths.csv"], extra)
        phase(core, "verify", [directory / "results.json"], extra)
        current["report"] = read(work / directory / "results.json")
        current["speedup_cycles_only"] = run["window_cycles"] / fused["window_cycles"]
        current["speedup"] = current["speedup_cycles_only"] * min(1, current["median_mhz"] / stock["median_mhz"])
        current["speedup_legacy"] = round(current["speedup_cycles_only"] * min(
            1, current["median_mhz"] / round(stock["median_mhz"], 2)
        ), 4)
        current["status"] = "verified"
        persist(args.output, receipt)


    for core, formula, size in (("incumbent", INCUMBENT, 4), ("sum1", SUM1, 11)):
        try:
            measure_candidate(core, formula, size)
        except (OSError, ValueError, RuntimeError) as error:
            receipt["cores"].setdefault(core, {"stages": {}}).update(status="failed", error=str(error))
            persist(args.output, receipt)
    receipt["measurement_elapsed_s"] = time.monotonic() - start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allocation", required=True)
    parser.add_argument("--protocol", type=Path, default=PROTOCOL)
    parser.add_argument("--allocation-manifest", type=Path, default=ALLOCATION)
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--cross", type=Path, required=True, help="xPack bin directory")
    parser.add_argument("--preflight", action="store_true")
    for name in ("work", "embench", "stock-elf", "stock-bin", "finder", "logs", "output"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    for name, value in vars(args).items():
        if isinstance(value, Path):
            setattr(args, name, value.resolve())
    protocol, allocation, protocol_hash = load_run_inputs(args.protocol, args.allocation_manifest)
    affinity, hashes, host_tools = verify_preflight(args, protocol, allocation)
    result = {
        "schema": "isaforge-pace-cpu-sha256-measurement-v1", "status": "running",
        "allocation": args.allocation, "host": platform.node(), "cpu_affinity": affinity,
        "max_native_workers": 1, "additional_queue_seconds": 0, "cap": CAP,
        "program": PROGRAM, "seeds": list(SEEDS), "constraint_mhz": 12,
        "tool_sha256": hashes, "host_tools": host_tools, "cores": {}, "protocol_sha256": protocol_hash,
        "allocation_manifest_sha256": sha(args.allocation_manifest),
    }
    if args.preflight:
        print(json.dumps(result, indent=2))
        return
    for name in ("work", "embench", "stock_elf", "stock_bin", "finder", "logs", "output"):
        if getattr(args, name) is None:
            parser.error("missing --" + name.replace("_", "-"))
    if args.output.exists() or args.logs.exists():
        parser.error("use fresh log and receipt paths")
    with args.output.open("x") as stream:
        json.dump(result, stream)
    try:
        measure(args, result, protocol)
        result["status"] = "completed" if all(
            core["status"] != "failed" for core in result["cores"].values()
        ) else "partial"
    except Exception as error:
        result.update(status="failed", error=str(error))
        raise
    finally:
        stages = [stage for core in result["cores"].values() for stage in core["stages"].values()]
        result["stage_totals"] = {key: sum(stage[key] for stage in stages)
                                  for key in ("wall_s", "user_s", "system_s")}
        result["stage_totals"]["cpu_s"] = result["stage_totals"]["user_s"] + result["stage_totals"]["system_s"]
        persist(args.output, result)


if __name__ == "__main__":
    main()
