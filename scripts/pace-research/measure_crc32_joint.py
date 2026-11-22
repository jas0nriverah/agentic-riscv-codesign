"""Preflight or measure the two frozen CRC32 decisions on one allocated PACE CPU."""

import argparse
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from hw.scripts.baseline import countLuts, readFmax

SOURCE = "2a7f649737908366295f60ed2daa30a675dc4a84"
RESULTS = ROOT / "results/cpu-node-pace"
SPEC = RESULTS / "software/crc32-joint-hardware-spec.json"
SYMBOLS = RESULTS / "software/crc32-sim-symbols.json"
FIRMWARE = ROOT / "generated/pace-tools/crc32-joint-firmware"
HW = Path("generated/hw")
SOURCE_FILES = ("Makefile", "hw/hw.mk", "hw/dryrun/dryrun.mk", "hw/engine/engine.mk",
                "hw/engine/units.py", "hw/isaforge/__init__.py", "hw/isaforge/rtl.py", "hw/isaforge/features.py",
                "hw/rtl/picorv32.v", "hw/rtl/core_top.v", "hw/sim/core_sim.cpp",
                "hw/synth/core_top.pcf", "hw/synth/ice40.ys", "src/spike-setup/memory-layout.ld")
MARKERS = ("tohost", "instret_start", "instret_stop")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def frozen(name):
    return subprocess.check_output(["git", "show", f"{SOURCE}:{name}"], cwd=ROOT, timeout=20)


def clock_score(stock, candidate, cap, seeds):
    check(candidate["luts"] - stock["luts"] <= cap, "Cannot score over-cap core")
    medians = []
    for core in (stock, candidate):
        values = core["seed_mhz"]
        check(set(values) == set(map(str, seeds)) and all(
            math.isfinite(v) and v > 0 for v in values.values()), "Missing or invalid routing seed")
        medians.append(statistics.median(values.values()))
    ratio = stock["run"]["window_cycles"] / candidate["run"]["window_cycles"]
    return {"cycle_only": ratio, "timing_adjusted": ratio * min(1, medians[1] / medians[0]),
            "rounded_stock_convention": round(ratio * min(1, medians[1] / round(medians[0], 2)), 4)}


def verified_run(data, instret):
    check(type(data["instret"]) is int and data["error"] is None and data["exit_word"] == 1 and type(data["window_cycles"]) is int
          and data["window_cycles"] > 0 and data["instret"] == instret, "Firmware verification failed")


def preflight(args, work):
    spec = read(SPEC)
    check(SPEC.read_bytes() == frozen(SPEC.relative_to(ROOT)), "Frozen specification changed")
    for name in SOURCE_FILES:
        out = work / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(frozen(name))
    check(digest(work / "hw/synth/core_top.pcf") == spec["pcf_sha256"], "Pin constraints changed")
    for name, expected in spec["complete_workload_and_placement_pins"].items():
        path = ROOT / "hw/engine/rewrite.py" if name == "rewrite.py" else SPEC.parent / name
        check(digest(path) == expected, f"Frozen placement evidence changed: {name}")
    check(digest(SPEC.parent / "crc32-cycle-first.json") == spec["decision_receipt_sha256"],
          "Frozen selection decisions changed")
    allocation_id = os.environ["SLURM_JOB_ID"]
    allocation = dict(f.split("=", 1) for f in subprocess.check_output(
        ["scontrol", "show", "job", "-o", allocation_id], text=True, timeout=15).split() if "=" in f)
    affinity = sorted(os.sched_getaffinity(0))
    check(len(affinity) == 1 and allocation["JobState"] == "RUNNING" and allocation["Account"] == "ece"
          and allocation["Partition"] == "pace-cpu" and allocation["QOS"] == "coe-ice"
          and "gpu" not in allocation["AllocTRES"] and allocation["JobId"] == allocation_id,
          "Expected one pinned worker in the authorized ICE CPU allocation")
    pins = read(RESULTS / "setup/tools.json")["executables"]
    executables = {}
    for name, pin in pins.items():
        if name.startswith("oss-cad-suite/"):
            path = args.cad / name.removeprefix("oss-cad-suite/")
        elif "/" in name:
            path = args.cross.parent / name.split("/", 1)[1]
        elif name.startswith("riscv-none-elf-"):
            path = args.cross / name
        elif name in ("yosys", "nextpnr-ice40"):
            path = args.cad / "bin" / name
        else:
            path = Path(shutil.which(name) or name)
        sha = digest(path)
        check(sha == pin["sha256"], f"Tool differs from pinned installation: {path}")
        executables[name] = sha

    cards = read(SYMBOLS)
    images = work / "images"
    images.mkdir()
    for role, entry in spec["firmware"].items():
        sha = entry["firmware_sha256"]
        flat = images / (role + ".bin")
        elf = args.firmware / (sha + ".elf")
        subprocess.run([args.cross / "riscv-none-elf-objcopy", "-O", "binary", elf, flat], check=True, timeout=20)
        check(digest(flat) == digest(args.firmware / (sha + ".bin")) == cards[role]["firmware_sha256"] == sha
              and digest(elf) == cards[role]["elf_sha256"], f"ELF and flat input disagree for {role}")
        names = {}
        for line in subprocess.check_output([args.cross / "riscv-none-elf-nm", elf], text=True, timeout=20).splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[2] in MARKERS:
                check(fields[2] not in names, "Ambiguous firmware marker")
                names[fields[2]] = int(fields[0], 16)
        check(names == cards[role]["symbols"] and set(names) == set(MARKERS) and len(set(names.values())) == 3,
              f"Simulator marker mismatch for {role}")
    return spec, cards, {"source_commit": SOURCE, "spec_sha256": digest(SPEC), "symbols_sha256": digest(SYMBOLS),
                         "allocation": allocation_id, "cpu_affinity": affinity, "hostname": os.uname().nodename,
                         "allocation_submit": allocation["SubmitTime"], "allocation_start": allocation["StartTime"],
                         "allocation_queue_seconds": (datetime.fromisoformat(allocation["StartTime"])
                                                      - datetime.fromisoformat(allocation["SubmitTime"])).total_seconds(),
                         "additional_queue_seconds": 0, "max_native_workers": 1, "tool_sha256": executables}


def execute(args, work, spec, cards, receipt):
    evidence = args.output
    (evidence / "logs").mkdir()
    start = time.monotonic()
    limits = spec["hardware_run_limits_if_authorized"]
    seeds = spec["routing_seeds"]
    cap = spec["integrated_lut4_cap"]
    receipt.update(status="running", cores={})
    record = evidence / "receipt.json"
    write(record, receipt)
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "CC", "CXX", "RETAINED_INPUT_ROOT", "ALLOW_MUL")}
    # Use the pinned cross GCC in its own environment, without host GCC's include or library paths.
    wrapper = work / "wrappers/riscv-none-elf-gcc"
    wrapper.parent.mkdir()
    wrapper.write_text("#!/bin/bash\nexec env -i PATH=" + shlex.quote(str(args.cross) + ":/usr/bin:/bin")
                       + " " + shlex.quote(str(args.cross / wrapper.name)) + ' "$@"\n')
    wrapper.chmod(0o700)
    env.update(PATH=os.pathsep.join((str(wrapper.parent), str(args.cross), os.environ["PATH"])),
               VERILATOR_ROOT=str(args.cad / "share/verilator"), OMP_NUM_THREADS="1")
    make = ["/usr/bin/make", "-j1", "HW_SIM_JOBS=1", "PROGRAMS=crc32", "RISCV_PREFIX=riscv-none-elf-",
            "HW_FREQ_MHZ=" + str(spec["constraint_MHz"]), "HW_SEEDS=" + " ".join(map(str, seeds)),
            "VERILATOR=" + str(args.cad / "bin/verilator"), "YOSYS=" + str(args.cad / "bin/yosys"),
            "NEXTPNR=" + str(args.cad / "bin/nextpnr-ice40"), "SHELL=/bin/bash", ".SHELLFLAGS=-o pipefail -c"]

    def stage(role, name, cmd):
        limit = min(limits["stage_timeout_seconds"], start + limits["wall_timeout_seconds"] - time.monotonic())
        if limit <= 0:
            raise TimeoutError("Measurement deadline elapsed")
        stages = receipt["cores"][role]["stages"]
        log = evidence / "logs" / f"{role}-{name}.log"
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        begin = time.monotonic()
        stages[name] = {"status": "running"}
        write(record, receipt)
        with log.open("xb") as stream:
            proc = subprocess.run(["timeout", "-k", "3", str(limit), *map(str, cmd)], cwd=work, env=env,
                                  stdout=stream, stderr=subprocess.STDOUT)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        stages[name] = {"exit": proc.returncode, "wall_s": time.monotonic() - begin,
                        "worker_cpu_s": after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime,
                        "log_sha256": digest(log)}
        write(record, receipt)
        check(proc.returncode == 0, f"{role}/{name} failed (exit {proc.returncode})")
        return log

    def core_run(role):
        entry = spec["firmware"][role]
        stock = role == "stock"
        core = receipt["cores"][role]
        folder = HW if stock else HW / "engine" / entry["core"]
        sim = folder / "sim/Vcore_top"
        options = []
        if not stock:
            request = Path(f"{role}.json")
            # Both frozen formulas have three expression nodes in the emitted circuit.
            write(work / request, [{"formula": entry["singleton"], "size": 3, "benchmark": "crc32"}])
            options = ["EN_B=" + str(folder), "CANDIDATES=" + str(request), "ALLOW_MUL=1"]
            stage(role, "manifest", [*make, *options, folder / "manifest.json"])
            manifest = read(work / folder / "manifest.json")
            check(manifest["id"] == entry["core"] and manifest["priority"] == [entry["singleton"]],
                  "Generated circuit differs from frozen singleton")
        (work / sim.parent).mkdir(parents=True, exist_ok=True)
        stage(role, "simulator", [*make, *options, sim])

        def simulate(image_role, stage_name):
            pins = cards[image_role]["symbols"]
            log = stage(role, stage_name, [sim, f"images/{image_role}.bin", *(hex(pins[k]) for k in MARKERS), "400000000"])
            return read(log)

        if not stock:
            check(simulate("stock", "stock_control") == receipt["cores"]["stock"]["run"], "Stock control changed")
        run = core["run"] = simulate(role, "firmware")
        retired = spec["expected_stock_instret"]
        if role == "frequency":
            placement = read(SPEC.parent / "crc32-joint-placement.json")
            winner, = [r for r in placement["candidates"] if r["formula"] == entry["singleton"]]
            retired -= winner["placed_saved"]
        verified_run(run, retired)
        if stock:
            check(run["window_cycles"] == spec["expected_stock_program_cycles"], "Stock cycles changed")
        else:
            tests = manifest["microtests"]
            paths = {name: folder / "runs/micro" / (name + ".json") for name in tests}
            stage(role, "microtests", [*make, *options, *paths.values()])
            checked = {name: read(work / path) for name, path in paths.items()}
            core["microtests"] = checked
            for name, micro in checked.items():
                ok = micro["error"] is None and micro["exit_word"] == 1
                check(ok if tests[name]["expect"] == "pass" else micro["error"] == "processor trap", f"Failed {name}")

        mapped = folder / "synth/core_top.json"
        stage(role, "map", [*make, *options, mapped])
        netlist = work / mapped
        core.update(luts=countLuts(netlist), mapped_netlist_sha256=digest(netlist))
        shutil.copyfile(netlist, evidence / f"{role}-netlist.json")
        core["lut_delta"] = core["luts"] - receipt["cores"]["stock"]["luts"]
        if core["lut_delta"] > cap:
            core["status"] = "over_cap"
            return
        core["seed_mhz"] = {}
        for seed in seeds:
            route = folder / "route" / f"seed{seed}" / "report.json"
            stage(role, f"route_{seed}", [*make, *options, route])
            core["seed_mhz"][str(seed)] = readFmax(work / route)[0]
            shutil.copyfile(work / route, evidence / f"{role}-seed{seed}.json")
            write(record, receipt)
        core["median_mhz"] = statistics.median(core["seed_mhz"].values())
        if not stock:
            core["scores"] = clock_score(receipt["cores"]["stock"], core, cap, seeds)
        core["status"] = "verified"

    try:
        for role in ("stock", "frequency", "cycle_first"):
            receipt["cores"][role] = {"candidate_builds_spent": int(role != "stock"), "stages": {}, "status": "running"}
            write(record, receipt)
            try:
                core_run(role)
            except (OSError, ValueError, subprocess.SubprocessError, TimeoutError) as exc:
                receipt["cores"][role].update(status="failed", error=str(exc))
                if role == "stock":
                    break
            finally:
                write(record, receipt)
        receipt["best_feasible"] = {role: max(1.0, core.get("scores", {}).get("timing_adjusted", 1.0))
                                    for role, core in receipt["cores"].items() if role != "stock"}
        complete = len(receipt["cores"]) == 3 and all(
            c["status"] in ("verified", "over_cap") for c in receipt["cores"].values())
        receipt["status"] = "complete" if complete else "inconclusive"
        if complete:
            a, b = (receipt["best_feasible"][r] for r in ("frequency", "cycle_first"))
            receipt["winner"] = "cycle_first" if b > a else "frequency" if a > b else "tie"
        else:
            receipt["winner"] = None
    finally:
        receipt["elapsed_s"] = time.monotonic() - start
        receipt["stage_worker_cpu_s"] = sum(v.get("worker_cpu_s", 0) for c in receipt["cores"].values()
                                            for v in c["stages"].values())
        write(record, receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "measure"))
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--cross", type=Path, required=True, help="xPack bin directory")
    parser.add_argument("--firmware", type=Path, default=FIRMWARE)
    parser.add_argument("--output", type=Path, help="New durable evidence directory for measurement")
    args = parser.parse_args()
    for key in ("cad", "cross", "firmware", "output"):
        if getattr(args, key):
            setattr(args, key, getattr(args, key).resolve())
    if args.mode == "measure" and not args.output:
        parser.error("measurement requires --output")
    with tempfile.TemporaryDirectory(prefix="isaforge-joint-run-") as scratch:
        spec, cards, receipt = preflight(args, Path(scratch))
        if args.mode == "preflight":
            print(json.dumps(receipt, indent=2))
        else:
            args.output.mkdir()
            execute(args, Path(scratch), spec, cards, receipt)
            sys.exit(0 if receipt["status"] == "complete" else 1)
