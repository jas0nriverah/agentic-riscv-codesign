"""Replay the archived AHA-Mont64 singleton and its verified firmware on CPU5."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import time

from aha_bound_firmware import PROGRAM, verify_assembly_tools
from crc32_retained_placement import FLAGS, require, symbols
from hw.engine.route_gate import read_stock_baseline
from prove_aha_engine import BUILDS, ROOT, archived_source, generate

STUDY = ROOT / "results/cpu-node-pace"
PROTOCOL = STUDY / "optimized-transfer/protocol.json"
FREEZE = "7a7c475c289b13371a698403d9446af3efc1224e"
BUILD, REVISION = BUILDS["singleton"]
BASELINE = "hw/results/baseline.csv"
CORE_SOURCES = ("hw/rtl/picorv32.v", "hw/rtl/core_top.v", "hw/sim/core_sim.cpp")
FIRMWARE_SOURCES = ("src/spike-setup/memory-layout.ld", "hw/sw/startup.S",
                    "src/spike-setup/startup.S", "hw/engine/rewrite.py",
                    "hw/engine/asmscan.py", "src/tracing.py")
MARKERS = ("tohost", "instret_start", "instret_stop")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def retain_replay(cache, work, firmware_paths, receipt):
    """Keep the exact measured binaries and simulator build logs outside Git."""
    def copy(src, relative, expected):
        dest = cache / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        require(digest(src) == expected, f"Source artifact changed: {src.name}")
        if not dest.exists():
            shutil.copy2(src, dest)
        require(digest(dest) == expected, f"Retained artifact differs: {dest.name}")
        return {"path": str(dest.relative_to(cache)), "sha256": expected, "bytes": dest.stat().st_size}

    simulators = {}
    for config, role in (("sim-0", "stock"), ("sim-2", BUILD)):
        recorded = receipt["simulators"][config]
        simulators[config] = {
            "executable": copy(work / "archive" / config / "Vcore_top", f"{role}/Vcore_top",
                               recorded["binary_sha256"]),
            "build_log": copy(work / f"{config}.log", f"{role}/build.log", recorded["build_log_sha256"]),
        }
    firmware = {role: copy(flat, f"firmware/{role}.bin", receipt["firmware"][role]["flat_sha256"])
                for role, flat in firmware_paths.items()}
    return {"directory": str(cache.relative_to(ROOT)) if cache.is_relative_to(ROOT) else str(cache),
            "simulators": simulators, "firmware": firmware}


def exercise(args, receipt, save):
    require(os.sched_getaffinity(0) == {5}, "Expected exclusive affinity to CPU5")
    require(PROTOCOL.read_bytes() == archived_source(FREEZE, str(PROTOCOL.relative_to(ROOT))),
            "Frozen protocol changed")
    protocol = read(PROTOCOL)
    for name, value in protocol["inputs_sha256"].items():
        require(digest(ROOT / name) == value, f"Frozen input changed: {name}")

    tools = read(STUDY / "setup/tools.json")["executables"]
    gcc = Path(shutil.which("gcc"))
    gxx = Path(shutil.which("g++"))
    verilator = args.cad / "bin/verilator"
    verify_assembly_tools(args.cross)
    pinned = {
        "gcc": gcc,
        "g++": gxx,
        "python3": Path(sys.executable),
        "oss-cad-suite/libexec/verilator_bin": args.cad / "libexec/verilator_bin",
    }
    for name, path in pinned.items():
        require(digest(path) == tools[name]["sha256"], f"Wrong tool: {name}")
    firmware = read(STUDY / "semantic-reuse/aha-firmware.json")
    software = read(STUDY / "semantic-reuse/aha-software.json")
    early = read(STUDY / "early-capture/aha-optimized.json")
    require(digest(args.spike) == firmware["tool_sha256"]["spike"] == early["inputs_sha256"]["spike"],
            "Spike executable differs from the previous firmware verification")
    require(digest(args.extension) == early["inputs_sha256"]["extension"], "Wrong Spike extension")
    receipt["tool_sha256"] = {**{name: digest(path) for name, path in pinned.items()},
                             "verilator_launcher": digest(verilator),
                             "spike": digest(args.spike), "spike_extension": digest(args.extension)}

    archive = args.work / "archive"
    core = generate(archive, BUILD, REVISION)
    proof = read(STUDY / "semantic-reuse/aha-engine-proof.json")["builds"]["singleton"]
    require(core == proof, "Archived engine no longer matches the regeneration proof")
    for name in (*CORE_SOURCES, *FIRMWARE_SOURCES, BASELINE):
        target = archive / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archived_source(REVISION, name))
    require(digest(archive / BASELINE) == protocol["inputs_sha256"][BASELINE], "Stock baseline changed")
    receipt["archive"] = {**core, "source_sha256": {name: digest(archive / name)
                                                   for name in (*CORE_SOURCES, *FIRMWARE_SOURCES, BASELINE)}}
    build = read(archive / "receipt.json")
    historical = build["programs"][PROGRAM]
    require(historical["verified"] and historical["stock_unchanged"] and not build["problems"],
            "Invalid historical core receipt")
    stock = read_stock_baseline(archive / BASELINE, PROGRAM)
    luts = build["luts"]
    clock = build["fmax_mhz"]
    require(luts["baseline"] == int(stock["luts"]) and luts["engine"] - luts["baseline"] == luts["delta"]
            and luts["delta"] <= protocol["caps"][PROGRAM], "Historical LUT4 comparison disagrees")
    require(set(clock["per_seed"]) == set(map(str, range(1, 11)))
            and math.isclose(median(clock["per_seed"].values()), clock["median"], abs_tol=0.005001), "Invalid historical clock")
    stock_mhz, engine_mhz = float(stock["fmax_mhz"]), clock["median"]
    require((stock_mhz, engine_mhz) == (software["projection"]["stock_median_mhz"],
                                        software["projection"]["singleton_median_mhz"]),
            "Clock provenance differs from the earlier AHA study")
    receipt["archive"]["luts"] = luts
    receipt["archive"]["stock_median_mhz"] = stock_mhz
    receipt["archive"]["engine_fmax_mhz"] = clock
    sha = receipt["firmware"]
    env = {"PATH": os.pathsep.join(map(str, (args.cross, args.dtc, "/usr/bin", "/bin"))),
           "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", "")}
    prefix = str(args.cross / "riscv-none-elf-")
    flags = [*FLAGS, "-I", str(args.embench / "support")]

    def run(*command, **kwargs):
        return subprocess.run(command, check=True, timeout=120, **kwargs)

    def markers(elf):
        table = symbols(elf, prefix)[0]
        matched = {name: table[name] for name in MARKERS}
        require(len(set(matched.values())) == 3, f"Ambiguous markers in {elf.name}")
        return matched

    def link(name, startup, sources):
        elf = args.work / f"{name}.elf"
        run(prefix + "gcc", *flags, "-nostartfiles", "-T", archive / FIRMWARE_SOURCES[0],
            startup, *sources, "-lm", "-o", elf, env=env)
        run(prefix + "objcopy", "-O", "binary", elf, elf.with_suffix(".bin"), env=env)
        return elf

    def verify_flat(elf, expected_flat, expected_elf=None):
        flat = elf.with_suffix(".bin")
        reconstructed = args.work / "check.bin"
        run(prefix + "objcopy", "-O", "binary", elf, reconstructed, env=env)
        require(digest(reconstructed) == digest(flat) == expected_flat, f"Wrong flat firmware: {elf.name}")
        if expected_elf is not None:
            require(digest(elf) == expected_elf, f"Wrong ELF: {elf.name}")
        return {"elf_sha256": digest(elf), "flat_sha256": digest(flat), "markers": markers(elf)}

    def verify_pair(pico, spike, spike_meta):
        pi, si = pico.with_suffix(".bin").read_bytes(), spike.with_suffix(".bin").read_bytes()
        require(pi[8:12].hex() == "13000000" and si[8:12].hex() == "73905230"
                and pi[:8] + pi[12:] == si[:8] + si[12:] and markers(pico) == spike_meta["markers"],
                f"Pico and Spike firmware differ after accounting for startup: {pico.name}")

    # Restore the singleton's original placement from the archived rewriter and hash-pinned assembly.
    sources = []
    for name, hashes in software["source_assembly_sha256"].items():
        source = args.work / name
        data = (args.reference / name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == hashes["original"], f"Wrong source assembly: {name}")
        source.write_bytes(data)
        sources.append(source)
    run(sys.executable, archive / "hw/engine/rewrite.py", "--manifest", archive / "receipt.json",
        "--out", args.work, "--prefix", prefix, "--flags", " ".join(flags), *sources, env=env)
    sites = read(args.work / "sites.json")["sites"]
    archived_sites = historical["sites"]
    keys = ("id", "slot", "formula", "function", "lines", "root_line", "original", "status",
            "reasons", "fused", "placed_at", "placed_line", "labels")
    require([{k: site.get(k) for k in keys} for site in sites]
            == [{k: site.get(k) for k in keys} for site in archived_sites],
            "Original placement differs from archived site receipt")

    def suffix(value):
        return [source.with_suffix(value) for source in sources]

    original_stock = args.reference / "stock-pico.elf"
    sha["original_stock"] = verify_flat(original_stock, firmware["stock_flat_sha256"])
    original_marked = link("original-marked", archive / FIRMWARE_SOURCES[1], suffix(".marked.s"))
    require(digest(original_marked.with_suffix(".bin")) == firmware["stock_flat_sha256"],
            "Marking original firmware changed the stock image")
    table = symbols(original_marked, prefix)[0]
    for site in archived_sites:
        require([hex(table[name]) for name in site["labels"]] == site["pcs"], "Original archived PCs differ")
    original_fused = link("original-fused", archive / FIRMWARE_SOURCES[1], suffix(".fused.s"))
    sha["original_fused"] = verify_flat(original_fused, digest(original_fused.with_suffix(".bin")))
    sha["original_fused"]["archived_sites_matched"] = len(archived_sites)
    original_spike = link("original-fused-spike", archive / FIRMWARE_SOURCES[2], suffix(".fused.s"))
    original_spike_meta = verify_flat(original_spike, digest(original_spike.with_suffix(".bin")))
    verify_pair(original_fused, original_spike, original_spike_meta)
    original_log = args.work / "original-fused-spike.log"
    run(args.spike, "--isa=rv32im_zicntr", "-m16", "--extlib=" + str(args.extension),
        "--extension=aha_single", "--log-commits", "--log=" + str(original_log), original_spike, env=env)
    from aha_early_firmware import trace
    from stock_double import linked_layout
    original_trace = trace(original_log, original_spike.with_suffix(".bin").read_bytes(),
                           linked_layout(original_spike, prefix + "readelf")[0]["size"],
                           symbols(original_spike, prefix)[0])
    require(original_trace["roi_instret"] == historical["instret"]
            and original_trace["roi_custom_executions"] == sum(s["runs"] for s in archived_sites if s["status"] == "fused"),
            "Original singleton Spike counters differ from archived counters")
    sha["original_fused"]["spike"] = {**original_spike_meta, **original_trace, "trace_replayed": True}

    optimized_stock = args.control / "control-relinked.elf"
    expected_stock = software["software_control"]["provenance"]["control_pico_flat_sha256"]
    sha["optimized_stock"] = verify_flat(optimized_stock, expected_stock)
    require(digest(args.control / "control.pcs") == software["software_control"]["control_roi_pc_sha256"],
            "Optimized stock trace hash differs")

    old_pin = firmware["firmware"]["singleton"]
    variants = [
        ("rebound_unoptimized", args.reference, "singleton", "singleton.log",
         {"pico": {"flat_sha256": old_pin["fpga_flat_sha256"]},
          "spike": {"flat_sha256": old_pin["spike_flat_sha256"], "elf_sha256": old_pin["spike_elf_sha256"]}},
         firmware["functional"]["log_sha256"]["singleton"], firmware["functional"]["roi_instret"]),
        ("optimized_ordinary", args.control, "optimized", "optimized-singleton.log", software["firmware"],
         software["functional"]["optimized_log_sha256"], software["functional"]["roi_instret"]),
        ("optimized_early_capture", args.early, "early", "early-spike.log", early["firmware"],
         early["early"]["log_sha256"], early["early"]["roi_instret"]),
    ]
    for role, directory, name, log, pins, trace_sha, instret in variants:
        pico, spike = (directory / f"{name}-{platform}.elf" for platform in ("pico", "spike"))
        sha[role] = verify_flat(pico, pins["pico"]["flat_sha256"], pins["pico"].get("elf_sha256"))
        spike_meta = verify_flat(spike, pins["spike"]["flat_sha256"], pins["spike"]["elf_sha256"])
        verify_pair(pico, spike, spike_meta)
        require(digest(directory / log) == trace_sha, f"Wrong retained Spike trace: {role}")
        sha[role]["spike"] = {**spike_meta, "log_sha256": trace_sha, "roi_instret": instret,
                              "verified_tohost": 1, "trace_replayed": False}
    save()

    sim_env = dict(os.environ, VERILATOR_ROOT=str(args.cad / "share/verilator"), OMP_NUM_THREADS="1")
    for variable in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES"):
        sim_env.pop(variable, None)
    for fused in (0, 2):
        folder = f"sim-{fused}"
        cmd = [str(verilator), "--cc", "--exe", "--build", "-j", "1", "-O3", "-Wno-fatal", "--top-module",
               "core_top", f"-GFUSED={fused}", "-CFLAGS", "-std=c++17", "--Mdir", folder,
               *CORE_SOURCES[:2], *(["engine.v"] if fused == 2 else []),
               str(archive / CORE_SOURCES[2]), "-o", "Vcore_top"]
        logfile = args.work / f"{folder}.log"
        start = time.monotonic()
        with logfile.open("wb") as log:
            run(*cmd, cwd=archive, env=sim_env, stdout=log, stderr=subprocess.STDOUT)
        receipt["simulators"][folder] = {"command": cmd, "binary_sha256": digest(archive / folder / "Vcore_top"),
                                         "build_log_sha256": digest(logfile), "build_wall_s": time.monotonic() - start}
        save()

    def measure(role, fused, elf, instret, expected=None):
        start = time.monotonic()
        proc = run(archive / f"sim-{fused}/Vcore_top", elf.with_suffix(".bin"),
                   *(hex(sha[role]["markers"][key]) for key in MARKERS), "100000000", capture_output=True)
        values = json.loads(proc.stdout)
        receipt["runs"][role] = {"simulator": f"sim-{fused}", **values, "wall_s": time.monotonic() - start}
        save()
        require(values["error"] is None and values["exit_word"] == 1
                and values["instret"] == instret and values["window_cycles"] > 0
                and (expected is None or values["window_cycles"] == expected), f"Invalid simulator control: {role}")

    measure("original_stock", 0, original_stock, int(stock["instret"]), int(stock["cycles"]))
    measure("original_fused", 2, original_fused, historical["instret"], historical["cycles"])
    optimized_control = software["software_control"]["control"]
    measure("optimized_stock", 0, optimized_stock, optimized_control["instret"], optimized_control["window_cycles"])
    for role, directory, name, _, _, _, instret in variants:
        measure(role, 2, directory / f"{name}-pico.elf", instret)

    cycles = {role: run["window_cycles"] for role, run in receipt["runs"].items()}
    model = {"rebound_unoptimized": firmware["projected_singleton_cycles"],
             "optimized_ordinary": software["projection"]["combined_cycles"],
             "optimized_early_capture": early["projection"]["cycles"]}
    ratio = min(1, engine_mhz / stock_mhz)
    receipt["archival_clock_transfer"] = {
        "clock_ratio_clamped_at_one": ratio,
        "stock_fallback": {"cycles": cycles["optimized_stock"], "delta_lut4": 0, "score_vs_optimized_stock": 1.0,
                           "score_vs_original_stock": cycles["original_stock"] / cycles["optimized_stock"]},
        "same_core": {
            role: {"cycles": cycles[role], "cycle_model": model[role], "measured_minus_model_cycles": cycles[role] - model[role],
                   "cycle_only_speedup_vs_optimized_stock": cycles["optimized_stock"] / cycles[role],
                   "archived_clock_score_vs_optimized_stock": cycles["optimized_stock"] / cycles[role] * ratio,
                   "archived_clock_score_vs_original_stock": cycles["original_stock"] / cycles[role] * ratio}
            for role in model
        },
        "early_capture_vs_optimized_ordinary": {
            "measured_cycles_saved": cycles["optimized_ordinary"] - cycles["optimized_early_capture"],
            "speedup_at_same_clock": cycles["optimized_ordinary"] / cycles["optimized_early_capture"],
        },
    }
    if args.retain:
        firmware_paths = {"original_stock": original_stock.with_suffix(".bin"),
                          "original_fused": original_fused.with_suffix(".bin"),
                          "optimized_stock": optimized_stock.with_suffix(".bin")}
        firmware_paths.update({role: directory / f"{name}-pico.bin"
                               for role, directory, name, _, _, _, _ in variants})
        receipt["retained_artifacts"] = retain_replay(args.retain, args.work, firmware_paths, receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("work", "cad", "cross", "embench", "reference", "control", "early", "spike", "extension", "dtc", "output"):
        parser.add_argument("--" + name, required=True, type=lambda value: Path(value).resolve())
    parser.add_argument("--retain", type=lambda value: Path(value).resolve(), help="Cache exact simulated artifacts here")
    args = parser.parse_args()
    require(not any(args.work.iterdir()), "Use an empty scratch directory")
    start = time.monotonic()
    receipt = {"program": PROGRAM, "protocol_freeze": FREEZE, "protocol_sha256": digest(PROTOCOL),
               "start_utc": datetime.now(timezone.utc).isoformat(), "hostname": os.uname().nodename,
               "allocation_id": os.environ.get("SLURM_JOB_ID"), "cpu_affinity": sorted(os.sched_getaffinity(0)),
               "max_native_workers": 1, "new_jobs": 0, "new_fpga_builds": 0, "fpga_mappings": 0, "fpga_routes": 0,
               "status": "running", "firmware": {}, "simulators": {}, "runs": {}}

    def save():
        tmp = args.output.with_suffix(".tmp")
        tmp.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n")
        tmp.replace(args.output)

    try:
        save()
        exercise(args, receipt, save)
        receipt["status"] = "passed"
    except Exception as err:
        receipt.update(status="failed", error=str(err))
        raise
    finally:
        receipt["wall_s"] = time.monotonic() - start
        save()


if __name__ == "__main__":
    main()
