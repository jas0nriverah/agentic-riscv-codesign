"""Reconstruct one archived QR simulator, check old controls, and replay frozen firmware."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copy2, which
from statistics import median
from struct import iter_unpack
import subprocess
import sys
import tarfile
from time import monotonic

from aha_bound_firmware import ROOT, require, verify_assembly_tools
from edn_narrow_execution import file_digest, pico_startup
from prove_aha_engine import SOURCES as GENERATOR, archived_source
from qr_table_pilot_transfer import CORE, FORMULA, NATIVE, OUT, emit, input_data
from stock_double import linked_layout

FREEZE = "26d0b4eacad6588ee1dc92bc04285d1a2ca00a94"
PROTOCOL = OUT / "qr-simulator-protocol.json"
PILOT_BUILD = Path("generated/hw/engine") / CORE
RTL = ("hw/rtl/core_top.v", "hw/rtl/picorv32.v", "hw/sim/core_sim.cpp",
       "hw/synth/core_top.pcf", "hw/synth/ice40.ys")
VERILATOR_ARGS = ("--cc", "--exe", "--build", "-j", "1", "-O3", "-Wno-fatal",
                  "--top-module", "core_top", "-GFUSED=2", "-CFLAGS", "-std=c++17")


def read(path):
    return json.loads(path.read_bytes())


def archive_json(stream, name):
    with stream.extractfile("work/generated/hw/" + name) as archive:
        return json.load(archive)


def prepare_hardware(args, protocol):
    env = read(NATIVE / "environment.json")
    require(env["hardware_archive"] == protocol["revision"], "Historical hardware revision differs")
    pins = env["tools"]
    tool_paths = {name: Path(which(name)) for name in ("gcc", "g++")}
    tool_paths["python3"] = Path(sys.executable)
    tool_paths["oss-cad-suite/libexec/verilator_bin"] = args.cad / "libexec/verilator_bin"
    tool_hashes = {name: file_digest(path) for name, path in tool_paths.items()}
    require(all(sha == pins[name]["sha256"] for name, sha in tool_hashes.items()),
            "Different original compiler, generator runtime, or Verilator executable")
    verify_assembly_tools(args.cross)
    suite_driver = args.cad / "bin/verilator"
    require(file_digest(suite_driver) == "fde49698e280bc92ff4d4686fbbb47ded12ef0a4f0210c34df4846b1021bc636",
            "Wrong retained suite driver")
    require(file_digest(Path(which("make"))) == "d63f759752b1c19363744c8224cc108c73458e2cb7efa4ca0acd489752e64ec0",
            "Wrong single-worker make executable")
    archived_wrapper = env["wrappers"]["verilator"]
    require(sha256(archived_wrapper.encode()).hexdigest() == pins["verilator"]["sha256"], "Wrong original wrapper")
    old_driver = str(Path(env["work_directory"]).parent / "oss-cad-suite/bin/verilator")
    if old_driver not in archived_wrapper:
        old_driver = archived_wrapper.split("real='", 1)[1].split("'", 1)[0]
    relocated = archived_wrapper.replace(old_driver, str(suite_driver))
    require(old_driver in archived_wrapper and relocated != archived_wrapper, "Unexpected pilot wrapper path")
    wrapper = args.work / "verilator-wrapper"
    wrapper.write_text(relocated)
    wrapper.chmod(0o755)
    compiled_env = {**os.environ, "VERILATOR_ROOT": str(args.cad / "share/verilator"), "OMP_NUM_THREADS": "1"}
    version = subprocess.check_output([wrapper, "--version"], env=compiled_env, timeout=30).decode().strip()
    require(version == pins["verilator"]["version"], "Different Verilator version")
    revision = protocol["revision"]
    source_hashes = {}
    for name in (*GENERATOR, *RTL):
        data = archived_source(revision, name)
        path = args.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        source_hashes[name] = file_digest(path)
    require(all(source_hashes[name] == env["work_hashes"][name] for name in RTL),
            "Archived CPU source or synthesis context differs from pilot qualification")

    input_path = args.work / "request.json"
    input_path.write_text(json.dumps([{"benchmark": "qrduino", "formula": FORMULA, "size": 2}]))
    subprocess.run([sys.executable, "-I", "hw/engine/units.py", "--candidates", input_path, "--allow-mul"],
                   cwd=args.work, capture_output=True, check=True, timeout=30)
    build = args.work / PILOT_BUILD
    generated_manifest = (build / "manifest.json").read_bytes()
    with tarfile.open(NATIVE / "evidence.tar.gz", "r:gz") as stream:
        with stream.extractfile(f"work/{PILOT_BUILD}/manifest.json") as original:
            require(original.read() == generated_manifest, "Regenerated manifest differs byte for byte")
    rtl = (build / "rtl/files.txt").read_text().split()
    expected_rtl = ["hw/rtl/picorv32.v", "hw/rtl/core_top.v", str(PILOT_BUILD / "rtl/pcpi_engine.v"),
                    str(PILOT_BUILD / "rtl/cx_s0.v")]
    require(rtl == expected_rtl, "Different source list or generator ordering")
    generated_hashes = {str(p): file_digest(args.work / p) for p in [*rtl[2:], str(PILOT_BUILD / "rtl/files.txt"),
                                                                      str(PILOT_BUILD / "manifest.json")]}
    provenance = {"hardware_revision": revision, "archived_sources_sha256": source_hashes,
                  "generated_sources_sha256": generated_hashes, "archived_manifest_byte_identical": True,
                  "tool_sha256": {**tool_hashes, "suite_driver": file_digest(suite_driver),
                                  "archived_wrapper": pins["verilator"]["sha256"], "relocated_wrapper": file_digest(wrapper)},
                  "verilator_version": version,
                  "verilator_arguments": [*VERILATOR_ARGS, "--Mdir", str(PILOT_BUILD / "sim"), *rtl,
                                           "hw/sim/core_sim.cpp", "-o", "Vcore_top"]}
    return build, wrapper, compiled_env, provenance


def prepare_firmware(args, manifest, archive_report):
    transfer = read(OUT / "qr-table-pilot-transfer.json")
    experiment = read(OUT / "qr-triangular-table.json")
    stock, table = (experiment["firmware"][key] for key in ("stock", "table"))
    original = args.qr / "stock"
    original_spike = (original / "spike.bin").read_bytes()
    native = read(NATIVE / "stock.json")
    prefix = str(args.cross / "riscv-none-elf-")
    require(file_digest(original / "pico.bin") == stock["pico_flat_sha256"] == native["stock_flat_images"]["qrduino"]
            and sha256(original_spike).hexdigest() == stock["spike_flat_sha256"]
            and pico_startup(original_spike) == (original / "pico.bin").read_bytes(),
            "Original stock program differs")
    rewritten = args.work / "original"
    rewritten.mkdir()
    elf, original_markers, _, placed = emit(original, rewritten, args.cross, manifest, original_spike)
    original_flat = rewritten / "fused-pico.bin"
    old = archive_report["programs"]["qrduino"]
    stock_trace = (original / "pico.pcs").read_bytes()
    require(sha256(stock_trace).hexdigest() == stock["spike"]["ordered_timed_pc_sha256"], "Wrong original stock PCs")
    runs = Counter(pc for (pc,) in iter_unpack("<I", stock_trace))
    fingerprints = ("id", "file", "slot", "formula", "function", "lines", "root_line", "original",
                    "fused", "placed_at", "placed_line", "labels")
    require(len(placed) == len(old["sites"]) == 18, "Original fused placement count differs")
    for p, q in zip(placed, old["sites"], strict=True):
        require(q["status"] == "fused" and all(p[key] == q[key] for key in fingerprints)
                and [hex(pc) for pc in p["stock_pc"]] == q["pcs"]
                and all(runs[pc] == q["runs"] for pc in p["stock_pc"]), "Original fused placement differs")

    intact = args.qr / "table"
    patched = args.patched
    require(file_digest(intact / "pico.bin") == table["pico_flat_sha256"] == transfer["firmware"]["stock_pico_sha256"]
            and file_digest(patched / "fused-pico.bin") == transfer["firmware"]["custom_pico_sha256"]
            and file_digest(patched / "fused.elf") == transfer["firmware"]["custom_spike_elf_sha256"]
            and file_digest(patched / "fused.log") == transfer["firmware"]["custom_spike_commit_sha256"]
            and file_digest(intact / "spike.log") == table["spike"]["commits_sha256"]
            and pico_startup((patched / "marked.bin").read_bytes()) == (intact / "pico.bin").read_bytes()
            and pico_startup((patched / "fused.bin").read_bytes()) == (patched / "fused-pico.bin").read_bytes()
            and transfer["full_frame_buffers_equal"] and transfer["verified_spike_exit_word"] == 1,
            "Table stock, patched binary or full-frame proof differs")

    def symbols_for(path):
        return linked_layout(path, prefix + "readelf")[1]

    return [
        ("original_stock", original / "pico.bin", symbols_for(original / "spike.elf")),
        ("original_fused", original_flat, original_markers),
        ("table_stock", intact / "pico.bin", symbols_for(intact / "spike.elf")),
        ("table_fused", patched / "fused-pico.bin", symbols_for(patched / "fused.elf")),
    ], table, transfer


def clock_proof(stock, pilot, stream):
    clocks = {}
    for role, subpath, receipt in (("stock", "route", stock["stock_clock_mhz"]),
                                   ("candidate", f"engine/{CORE}/route", pilot["fmax_mhz"])):
        require(set(receipt) == set(map(str, range(1, 11))), "Missing archived seed receipt")
        values = {}
        for seed in range(1, 11):
            key = str(seed)
            report = archive_json(stream, f"{subpath}/seed{seed}/report.json")
            [path_clock] = report["fmax"].values()
            require(path_clock["constraint"] == 12 and path_clock["achieved"] == receipt[key], "Route result differs")
            values[key] = path_clock["achieved"]
        clocks[role] = {"per_seed_mhz": values, "median_mhz": median(values.values())}
    return clocks


def experiment(args, result):
    require(len(os.sched_getaffinity(0)) == 1 and not any(args.work.iterdir()) and not args.retain.exists(),
            "Use one CPU, empty scratch and new durable directory")
    frozen = archived_source(FREEZE, str(PROTOCOL.relative_to(ROOT)))
    require(PROTOCOL.read_bytes() == frozen, "Frozen protocol differs")
    protocol = json.loads(frozen)
    require(protocol["hardware"] == CORE and protocol["formula"] == FORMULA, "Different frozen candidate")
    for name, digest in protocol["inputs_sha256"].items():
        require(file_digest(ROOT / name) == digest, f"Wrong frozen input {name}")
    result["freeze_sha256"] = sha256(frozen).hexdigest()
    manifest, pilot, stock_clock, candidate_clock, _ = input_data()
    with tarfile.open(NATIVE / "evidence.tar.gz", "r:gz") as archive:
        old_report = archive_json(archive, f"engine/{CORE}/results.json")
        original_runs = {role: archive_json(archive, f"engine/{CORE}/runs/{role}/qrduino.json")
                         for role in ("stock", "fused")}
        route = clock_proof(read(NATIVE / "stock.json"), pilot, archive)
        require((stock_clock, candidate_clock) == (route["stock"]["median_mhz"], route["candidate"]["median_mhz"]),
                "Unmatched archived ten-seed clocks")
        require(archive_json(archive, "runs/qrduino.json") == original_runs["stock"],
                "Archived intact stock and candidate controls differ")
    result["reused_routes"] = route
    result["reused_integrated_lut4_delta"] = pilot["luts"]["delta"]
    build, wrapper, relocated_env, lineage = prepare_hardware(args, protocol)
    result["simulator_lineage"] = lineage
    firmware, table, transfer = prepare_firmware(args, manifest, old_report)
    result["firmware"] = {name: {"pico_flat_sha256": file_digest(image),
                                 "markers": {k: hex(addr) for k, addr in marks.items()}}
                          for name, image, marks in firmware}
    result["original_marked_matches_stock"] = result["table_marked_matches_stock"] = True
    result["spike_full_frame_qualification_sha256"] = file_digest(OUT / "qr-table-pilot-transfer.json")
    result["simulator_compile_attempts"] = 1
    start = monotonic()
    log_path = args.work / "simulator-build.log"
    with log_path.open("wb") as log:
        built = subprocess.run([wrapper, *lineage["verilator_arguments"]], cwd=args.work, env=relocated_env,
                               stdout=log, stderr=subprocess.STDOUT, timeout=600)
    result["simulator_compile_elapsed_seconds"] = round(monotonic() - start, 3)
    result["simulator_build_log_sha256"] = file_digest(log_path)
    require(built.returncode == 0, "Simulator software compilation failed")
    exe = build / "sim/Vcore_top"
    result["simulator_executable_sha256"] = file_digest(exe)
    result["simulations"] = {}
    for role, image, labels in firmware:
        start = monotonic()
        completed = subprocess.run([exe, image, *(hex(labels[k]) for k in ("tohost", "instret_start", "instret_stop")),
                                    "4000000000"], capture_output=True, timeout=90)
        parsed = json.loads(completed.stdout)
        result["simulations"][role] = {"returncode": completed.returncode, "observed": parsed,
                                      "elapsed_seconds": round(monotonic() - start, 3)}
        require(completed.returncode == 0 and parsed["exit_word"] == 1 and parsed["error"] is None,
                f"Failed QR verification for {role}")
        if role.startswith("original_"):
            require(parsed == original_runs[role.removeprefix("original_")], f"Original historical {role} counters differ")
        elif role == "table_stock":
            require(parsed == table["stock_cpu"], "Table intact control differs from verified stock simulator counters")
        else:
            require(parsed["instret"] == transfer["custom_timed_retirements"], "Patched table retirements differ from Spike")
    # Preserve exactly the software executable used for all four runs.
    args.retain.mkdir(parents=True)
    saved = args.retain / "Vcore_top"
    copy2(exe, saved)
    copy2(log_path, args.retain / log_path.name)
    require(file_digest(saved) == result["simulator_executable_sha256"], "Retained simulator identity differs")
    result["durable_simulator"] = str(saved)
    table_cycles = result["simulations"]["table_stock"]["observed"]["window_cycles"]
    changed_cycles = result["simulations"]["table_fused"]["observed"]["window_cycles"]
    ratio = min(1.0, candidate_clock / stock_clock)
    result["scores"] = {"cycles_saved_vs_table_stock": table_cycles - changed_cycles,
                        "measured_cycle_speedup_vs_table_stock": table_cycles / changed_cycles,
                        "archived_clock_ratio": ratio,
                        "archived_clock_adjusted_speedup_vs_table_stock": table_cycles / changed_cycles * ratio,
                        "archived_clock_adjusted_speedup_vs_original_stock": original_runs["stock"]["window_cycles"] / changed_cycles * ratio,
                        "table_stock_fallback": 1.0}
    result["status"] = "verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cad", "cross", "qr", "patched", "work", "retain"):
        parser.add_argument("--" + name, type=lambda value: Path(value).resolve(), required=True)
    args = parser.parse_args()
    start = monotonic()
    result = {"schema": "isaforge.qr_pilot_simulator_replay.v1", "freeze_commit": FREEZE, "hardware": CORE,
              "new_physical_fpga_builds": 0, "new_maps": 0, "new_routes": 0,
              "additional_slurm_jobs": 0, "simulator_compile_attempts": 0, "scores": None}
    try:
        experiment(args, result)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        result.update(status="unverified", reason=str(error))
    result["elapsed_seconds"] = round(monotonic() - start, 3)
    print(json.dumps(result, indent=1, allow_nan=False))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
