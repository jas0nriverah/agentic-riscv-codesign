"""Preflight or measure the frozen EDN serial singleton with optional firmware workloads."""

import argparse
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import shutil
import signal
import statistics
import subprocess
import tempfile
import time

from measure_crc32_joint import MARKERS, ROOT, check, clock_score, countLuts, read, readFmax, verified_run, write
from prepare_edn_serial import prepare

SOURCE = "39c4e3dc018413abe86b4e2ee4ff236cf8987c37"
PREPARED = "results/cpu-node-pace/narrow-multiply/prepared.json"
MATMULT_SPEC = ROOT / "results/cpu-node-pace/narrow-multiply/matmult-transfer-spec.json"
MATMULT_SPEC_SHA256 = "0637146a784a030475788713aac8afad21f24ed66106baf59217b8921fde12f0"
MATMULT_STOCK = "matmult-blocked.bin"
MATMULT_CUSTOM = "matmult-signed16.bin"
FOUR_PROGRAM = "matmult-four-column"
TYPED_PROGRAM = "matmult-four-column-typed"
FOUR_PROGRAMS = (FOUR_PROGRAM, TYPED_PROGRAM)
TYPED_SPIKE_SHA256 = "d76923a893ae2e24a9c2b9303aaa5aae45806492058304712fb50aae7510e539"
FOUR_STOCK = "matmult-four-column-stock.bin"
FOUR_CUSTOM = "matmult-four-column-signed16.bin"
FOUR_SPIKE_SHA256 = "5bb97a67b66ec3c62f75859b8fc72336e712a1af96fa758e8d2a4d866f3b3a24"
FIR_RECEIPT_SHA256 = "f882bd0ae4e600f213f3ee6d10456a6909db6874c708413c39303b8136ce4a50"
FIR_SPIKE_SHA256 = "546b0e8a72a7661a748dc575b02e51bb48a0d627f1bafa5c6be6f1126a6f8c2a"
FIR_STOCK = "edn-fir-stock.bin"
FIR_CUSTOM = "edn-fir-signed16.bin"
FIR_STOCK_ELF = "edn-fir-stock.elf"
FIR_CUSTOM_ELF = "edn-fir-signed16.elf"
ADDITIONAL_RUNS = {
    "matmult-int": ("matmult_blocked", MATMULT_STOCK, "matmult_custom", MATMULT_CUSTOM, "blocked"),
    TYPED_PROGRAM: ("matmult_typed_stock", "matmult-typed-stock.bin", "matmult_typed_custom",
                    "matmult-typed-signed16.bin", "stock"),
    FOUR_PROGRAM: ("matmult_four_stock", FOUR_STOCK, "matmult_four_custom", FOUR_CUSTOM, "stock"),
    "edn-fir-unrolled": ("edn_fir_stock", FIR_STOCK, "edn_fir_custom", FIR_CUSTOM, "stock"),
}
TOOLS = "results/cpu-node-pace/setup/tools.json"
# These files were hashed on the PACE node from the same installation as the existing tool pins.
SUPPLEMENTAL_TOOL_PINS = {
    "make": "d63f759752b1c19363744c8224cc108c73458e2cb7efa4ca0acd489752e64ec0",
    "oss-cad-suite/bin/verilator": "fde49698e280bc92ff4d4686fbbb47ded12ef0a4f0210c34df4846b1021bc636",
    "oss-cad-suite/share/yosys/ice40/cells_sim.v": "b5b2bcd86c0d6eea269015aaebff1d5fb66e7ec3f7eded0bde07406e5ac99527",
}
SIM = "hw/sim/core_sim.cpp"
PCF = "hw/synth/core_top.pcf"
SYNTH = "hw/synth/ice40.ys"
RTL = ("hw/rtl/picorv32.v", "hw/rtl/core_top.v")
UNIT = ("pcpi_engine.v", "signed_mul16.v")
ROLES = ("stock", "candidate")
SIMULATOR_DIR = "simulators"
WALL_LIMIT = 1740
STAGE_LIMIT = 240
CYCLE_LIMIT = 100_000_000


def frozen(name):
    return subprocess.check_output(["git", "show", f"{SOURCE}:{name}"], cwd=ROOT, timeout=15)


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def retain_simulators(evidence, work, cores):
    retained = {}
    with tempfile.TemporaryDirectory(prefix=".retain-simulators-", dir=evidence) as staging:
        folder = Path(staging) / SIMULATOR_DIR
        folder.mkdir()
        for role in ROLES:
            binary = folder / f"{role}-Vcore_top"
            shutil.copyfile(work / f"build-{role}/Vcore_top", binary)
            binary.chmod(0o700)
            size, sha = binary.stat().st_size, digest(binary)
            check(size > 0 and sha == cores[role]["simulator_sha256"],
                  f"Simulator bytes changed after measurement for {role}")
            retained[role] = {"path": f"{SIMULATOR_DIR}/{binary.name}", "bytes": size, "sha256": sha}
        folder.rename(evidence / SIMULATOR_DIR)
    return retained


def allocation():
    job = os.environ.get("SLURM_JOB_ID")
    check(job and job.isdecimal(), "Expected an existing Slurm job")
    fields = dict(field.split("=", 1) for field in subprocess.check_output(
        ["scontrol", "show", "job", "-o", job], text=True, timeout=15).split() if "=" in field)
    affinity = sorted(os.sched_getaffinity(0))
    check(len(affinity) == 1 and fields.get("JobState") == "RUNNING" and fields.get("Account") == "ece"
          and fields.get("Partition") in {"pace-cpu", "ice-bw-cpu"} and fields.get("QOS") == "coe-ice"
          and fields.get("JobId") == job and fields.get("AllocTRES") and "gpu" not in fields["AllocTRES"].lower()
          and fields.get("NodeList"),
          "Expected one pinned worker in the running PACE ICE CPU allocation")
    hostname = os.uname().nodename
    nodes = subprocess.check_output(["scontrol", "show", "hostnames", fields["NodeList"]], text=True, timeout=15)
    check(hostname.split(".")[0] in {node.split(".")[0] for node in nodes.split()},
          "Current host is outside the PACE allocation")
    queued = datetime.fromisoformat(fields["StartTime"]) - datetime.fromisoformat(fields["SubmitTime"])
    return {"allocation": job, "cpu_affinity": affinity, "hostname": hostname,
            "partition": fields["Partition"], "account": fields["Account"], "qos": fields["QOS"],
            "allocated_tres": fields["AllocTRES"],
            "allocation_submit": fields["SubmitTime"], "allocation_start": fields["StartTime"],
            "allocation_queue_seconds": queued.total_seconds(), "additional_queue_seconds": 0}


def toolchain(cad):
    executables = {name: cad / "bin" / name for name in ("yosys", "nextpnr-ice40")}
    executables.update({name: Path(shutil.which(name) or name) for name in ("gcc", "g++", "make")})
    executables.update({f"oss-cad-suite/libexec/{name}": cad / "libexec" / name
                        for name in ("yosys", "yosys-abc", "nextpnr-ice40", "verilator_bin")})
    executables["oss-cad-suite/bin/verilator"] = cad / "bin/verilator"
    executables["oss-cad-suite/share/yosys/ice40/cells_sim.v"] = cad / "share/yosys/ice40/cells_sim.v"
    archived = json.loads(frozen(TOOLS))["executables"]
    pins = {**{name: entry["sha256"] for name, entry in archived.items()}, **SUPPLEMENTAL_TOOL_PINS}
    hashes = {}
    for name, path in executables.items():
        hashes[name] = digest(path)
        check(hashes[name] == pins[name], f"Tool differs from pinned installation: {path}")
    return executables, hashes


def mapping_script(original, role, fused):
    prefix = "read_verilog " + " ".join(RTL)
    check(original.splitlines()[1] == prefix, "Frozen synthesis input list changed")
    script = original.replace("generated/hw/synth/core_top.json", f"{role}-netlist.json")
    script = script.replace("tee -o generated/hw/synth/stat.txt stat", "stat")
    if role == "candidate":
        script = script.replace(prefix, prefix + " " + " ".join(UNIT) + f"\nchparam -set FUSED {fused} core_top")
    return script


def prepare_matmult(blocked_image, encoding):
    from matmult_serial_spike import BASE, CUSTOM, DECODE_MASK, SITES, patch

    spec_bytes = MATMULT_SPEC.read_bytes()
    check(hashlib.sha256(spec_bytes).hexdigest() == MATMULT_SPEC_SHA256, "Matmult transfer specification changed")
    spec = json.loads(spec_bytes)
    software = MATMULT_SPEC.parent.parent / "software"
    blocked_path = software / "matmult-two-column.json"
    spike_path = software / "matmult-serial-spike.json"
    blocked_receipt, spike_receipt = blocked_path.read_bytes(), spike_path.read_bytes()
    check(hashlib.sha256(blocked_receipt).hexdigest() == spec["blocked_receipt_sha256"]
          and hashlib.sha256(spike_receipt).hexdigest() == spec["serial_spike_receipt_sha256"],
          "Matmult transfer receipts changed")
    blocked = json.loads(blocked_receipt)["rows"]["blocked"]
    spike = json.loads(spike_receipt)
    stock = blocked_image.read_bytes()
    stock_sha = hashlib.sha256(stock).hexdigest()
    provenance = spike["provenance"]
    check(stock_sha == spec["stock_image_sha256"] == blocked["stock_flat_sha256"]
          == provenance["blocked_pico_flat_sha256"] and len(stock) == spec["firmware_bytes"] == blocked["flat_bytes"],
          "Wrong blocked Matmult flat image")
    symbols = spec["symbols"]
    markers = {int(addr, 16) - BASE for addr in symbols.values()}
    check(set(symbols) == set(MARKERS) and len(markers) == len(MARKERS)
          and all(spec["text_bytes"] <= offset <= len(stock) + 4 and offset % 4 == 0 for offset in markers)
          and spec["linked_spike_elf_sha256"] == blocked["spike_elf_sha256"] == provenance["blocked_elf_sha256"],
          "Matmult marker layout differs from the authenticated ELF")
    check({key: int(value, 16) for key, value in spike["encoding"].items()}
          == {key: int(value, 16) for key, value in encoding.items()} == {"match": CUSTOM, "mask": DECODE_MASK},
          "Matmult replacements differ from the frozen EDN hardware encoding")
    patched = patch(stock, 0, spec["text_bytes"])
    candidate_sha = hashlib.sha256(patched).hexdigest()
    check(candidate_sha == spec["candidate_image_sha256"] == provenance["patched_pico_flat_sha256"]
          and spike["all_other_firmware_bytes_equal"], "Patched Matmult image differs from the functional receipt")
    sites = {}
    for row in spike["sites"]:
        pc = int(row["pc"], 16)
        sites[pc] = int(row["old_word"], 16)
        offset = pc - BASE
        check(int(row["new_word"], 16) == int.from_bytes(patched[offset:offset + 4], "little"),
              "Patched Matmult instruction word differs from the functional receipt")
    check(sites == SITES, "Matmult instruction sites differ from the functional receipt")
    stock_cpu = blocked["stock_cpu"]
    verified_run(stock_cpu, spike["timed_retirements_from_markers"])
    check(stock_cpu["window_cycles"] == spike["measured_blocked_pico_cycles"]
          and stock_cpu["exit_word"] == spike["tohost_exit_word"]
          and blocked["stock_roi_pcs_sha256"] == spike["common_timed_pcs_sha256"]
          and blocked["spike"]["matrices_sha256"] == spike["common_output_matrices_sha256"],
          "Matmult verification receipts disagree")
    workload = {"spec_sha256": MATMULT_SPEC_SHA256, "symbols": symbols, "stock_cpu": stock_cpu,
                "files_sha256": {MATMULT_STOCK: stock_sha, MATMULT_CUSTOM: candidate_sha},
                "sites": spike["sites"], "functional_output_sha256": spike["common_output_matrices_sha256"],
                "runs": {}, "status": "inconclusive",
                "best_feasible": 1.0, "winner": "stock"}
    return workload, {MATMULT_SPEC.name: spec_bytes, MATMULT_STOCK: stock, MATMULT_CUSTOM: patched}


def four_column_receipts(program=FOUR_PROGRAM):
    """Authenticate the source and functional evidence for one exact four-column firmware."""
    if program == TYPED_PROGRAM:
        from hw.engine.find_signed16_multiply import FORMULA
        from matmult_typed_serial import TYPED, TYPED_SHA256

        functional = TYPED.with_name("matmult-four-column-typed-serial.json")
        check(digest(TYPED) == TYPED_SHA256 and digest(functional) == TYPED_SPIKE_SHA256,
              "Typed four-column software or functional receipt changed")
        stock, spike = read(TYPED), read(functional)
        proof = stock["generic_signed16_proof"]
        check(stock["chosen_firmware"] == "typed-four-column" and stock["full_generic_site_coverage"]
              and spike["typed_measurement_sha256"] == TYPED_SHA256
              and stock["pico_elf_sha256"] == proof["stock_elf_sha256"]
              and stock["spike_elf_sha256"] == spike["stock_elf_sha256"]
              and stock["pico_flat_sha256"] == spike["stock_flat_sha256"] == proof["stock_flat_sha256"]
              and stock["spike"]["roi_pcs_sha256"] == spike["timed_pc_sha256"] == proof["timed_pcs_sha256"]
              and proof["patched_flat_sha256_by_formula"] == {FORMULA: spike["patched_pico_flat_sha256"]},
              "Typed functional image or stock trace differs from the generic certificate")
        words = {site["pc"]: site["stock_word"] for site in proof["sites"]}
        baseline = {"stock_cpu": stock["stock_after"], "stock_flat_sha256": stock["pico_flat_sha256"],
                    "flat_bytes": stock["flat_bytes"], "stock_roi_pcs_sha256": proof["timed_pcs_sha256"],
                    "spike": stock["spike"]}
        return words, spike, baseline

    check(program == FOUR_PROGRAM, "Unknown four-column transfer")

    from matmult_four_column_serial import PROTOCOL, PROTOCOL_SHA256

    software = PROTOCOL.with_name("matmult-four-column.json")
    functional = PROTOCOL.with_name("matmult-four-column-serial.json")
    check(digest(PROTOCOL) == PROTOCOL_SHA256 and digest(functional) == FOUR_SPIKE_SHA256,
          "Four-column proof or functional receipt changed")
    proof, spike = read(PROTOCOL), read(functional)
    check(spike["protocol_sha256"] == PROTOCOL_SHA256 and
          digest(software) == proof["reference_measurement_sha256"] == spike["reference_measurement_sha256"],
          "Four-column software receipt changed")
    baseline = read(software)["rows"]["4"]
    check(baseline["source_sha256"] == proof["reference_source_sha256"]
          and baseline["spike_elf_sha256"] == spike["stock_elf_sha256"] == proof["reference_spike_elf_sha256"]
          and baseline["stock_flat_sha256"] == spike["stock_flat_sha256"] == proof["reference_pico_flat_sha256"],
          "Four-column private source or linked image differs")
    check(spike["all_other_bytes_preserved"], "Unverified private Matmult patch")
    return {int(pc, 16): int(word, 16) for pc, word in proof["linked_mul_sites"].items()}, spike, baseline


def prepare_four_column(stock_image, encoding, program=FOUR_PROGRAM):
    from edn_narrow_execution import CUSTOM, DECODE_MASK
    from matmult_four_column_serial import authenticated_patch

    words, spike, baseline = four_column_receipts(program)
    _, stock_name, _, custom_name, _ = ADDITIONAL_RUNS[program]
    stock = stock_image.read_bytes()
    stock_sha = hashlib.sha256(stock).hexdigest()
    check(stock_sha == baseline["stock_flat_sha256"] and len(stock) == baseline["flat_bytes"],
          "Wrong four-column Matmult stock image")
    check({k: int(v, 16) for k, v in encoding.items()} == {"match": CUSTOM, "mask": DECODE_MASK},
          "Four-column instruction differs from the hardware encoding")
    patched = authenticated_patch(stock, 0, spike["layout"]["size"], words)
    custom_sha = hashlib.sha256(patched).hexdigest()
    check(custom_sha == spike["patched_pico_flat_sha256"]
          and spike["identical_ordered_commits_except_certified_words"],
          "Four-column replacement differs from the authenticated Spike result")
    observed = {int(row["pc"], 16): int(row["word"], 16) for row in spike["sites"]}
    check(len(observed) == len(spike["sites"]) == 4
          and observed == {pc: (word & ~DECODE_MASK) | CUSTOM for pc, word in words.items()}
          and {r["pc"]: r["phases"]["roi"]["executions"] for r in spike["sites"]} == baseline["spike"]["timed_mul_sites"],
          "Four-column site inventory differs from the firmware proof")
    stock_cpu = baseline["stock_cpu"]
    verified_run(stock_cpu, spike["timed_retirements_from_markers"])
    check(stock_cpu["window_cycles"] == spike["stock_pico_window_cycles"] and stock_cpu["exit_word"] == spike["exit_word"]
          and baseline["stock_roi_pcs_sha256"] == spike["timed_pc_sha256"]
          and baseline["spike"]["matrices_sha256"] == spike["timed_matrix_sha256"]
          and set(spike["markers"]) == set(MARKERS), "Four-column verification receipts disagree")
    return {"symbols": spike["markers"], "stock_cpu": stock_cpu, "files_sha256": {
                stock_name: stock_sha, custom_name: custom_sha},
            "software_receipt_sha256": (spike["typed_measurement_sha256"] if program == TYPED_PROGRAM
                                         else spike["reference_measurement_sha256"]),
            "spike_receipt_sha256": TYPED_SPIKE_SHA256 if program == TYPED_PROGRAM else FOUR_SPIKE_SHA256,
            "sites": spike["sites"], "functional_output_sha256": spike["timed_matrix_sha256"],
            "runs": {}, "status": "inconclusive", "best_feasible": 1.0, "winner": "stock"}, {
                stock_name: stock, custom_name: patched}


def prepare_fir(stock_dir, serial_dir, readelf, encoding):
    from edn_fir_serial_spike import patch, pico_startup
    from stock_double import linked_layout

    software_path = ROOT / "results/cpu-node-pace/software/edn-fir-unroll.json"
    spike_path = software_path.with_name("edn-fir-serial-spike.json")
    software_raw, spike_raw = software_path.read_bytes(), spike_path.read_bytes()
    check(hashlib.sha256(software_raw).hexdigest() == FIR_RECEIPT_SHA256
          and hashlib.sha256(spike_raw).hexdigest() == FIR_SPIKE_SHA256, "FIR transfer receipts changed")
    software, spike = json.loads(software_raw), json.loads(spike_raw)
    baseline = software["variants"]["unrolled"]
    provenance = spike["provenance"]
    check(provenance["unrolled_software_receipt_sha256"] == FIR_RECEIPT_SHA256
          and provenance["unrolled_elf_sha256"] == baseline["elf_sha256"]
          and provenance["unrolled_pico_flat_sha256"] == baseline["pico_flat_sha256"]
          and {k: int(v, 16) for k, v in spike["encoding"].items()} == {k: int(v, 16) for k, v in encoding.items()},
          "FIR provenance or serial hardware encoding differs")
    stock_elf, custom_elf = stock_dir / "double.elf", serial_dir / "fir-serial.elf"
    files = {
        FIR_STOCK: (stock_dir / "pico.bin").read_bytes(),
        FIR_CUSTOM: (serial_dir / "fir-serial-pico.bin").read_bytes(),
        FIR_STOCK_ELF: stock_elf.read_bytes(),
        FIR_CUSTOM_ELF: custom_elf.read_bytes(),
    }
    hashes = dict(zip(files, [baseline["pico_flat_sha256"], provenance["patched_pico_flat_sha256"],
                             baseline["elf_sha256"], provenance["patched_elf_sha256"]], strict=True))
    check(all(hashlib.sha256(data).hexdigest() == hashes[name] for name, data in files.items()),
          "FIR stock or custom ELF/flat image changed")
    check(digest(readelf) == software["tool_sha256"]["readelf"], "Wrong pinned FIR readelf")
    layout, markers = linked_layout(stock_elf, readelf)
    check(linked_layout(custom_elf, readelf) == (layout, markers)
          and {key: hex(addr) for key, addr in markers.items()} == baseline["symbols"],
          "FIR marker addresses or executable layout changed")
    size, offset = layout["size"], layout["elf_file_offset"]
    words = {int(site["pc"], 16): int(site["mul_word"], 16) for site in spike["sites"]}
    check(size == baseline["pico_text_bytes"] and len(files[FIR_STOCK]) == baseline["pico_flat_bytes"]
          and len(words) == len(spike["sites"]) == 19 and set(map(hex, words)) == set(baseline["certified_sites"])
          and spike["unchanged_outside_certified_words"], "FIR text or certified patch inventory differs")
    check(patch(files[FIR_STOCK_ELF], offset, size, words) == files[FIR_CUSTOM_ELF]
          and patch(files[FIR_STOCK], 0, size, words) == files[FIR_CUSTOM]
          and all(pico_startup(files[elf][offset:offset + size]) == files[flat][:size]
                  for elf, flat in ((FIR_STOCK_ELF, FIR_STOCK), (FIR_CUSTOM_ELF, FIR_CUSTOM))),
          "FIR firmware differs outside the certified words or linked startup")
    stock_cpu = baseline["stock_cpu"]
    verified_run(stock_cpu, spike["timed_retirements"])
    check(stock_cpu["window_cycles"] == spike["measured_unrolled_stock_cycles"]
          and stock_cpu["exit_word"] == spike["tohost_exit_word"]
          and baseline["pico_roi_pcs_sha256"] == spike["common_timed_pcs_sha256"], "FIR verification receipts disagree")
    return {"symbols": baseline["symbols"], "stock_cpu": stock_cpu, "files_sha256": hashes, "sites": spike["sites"],
            "software_receipt_sha256": FIR_RECEIPT_SHA256, "spike_receipt_sha256": FIR_SPIKE_SHA256,
            "readelf_sha256": software["tool_sha256"]["readelf"],
            "runs": {}, "status": "inconclusive", "best_feasible": 1.0, "winner": "stock"}, files


def preflight(cad, work, receipt, *, matmult_blocked=None, matmult_four_column=None, matmult_four_column_typed=None,
              edn_fir_stock=None, edn_fir_serial=None, fir_readelf=None):
    manifest, files = prepare()
    prepared = frozen(PREPARED)
    check((json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode() == prepared,
          "Reconstructed manifest differs from the frozen EDN package")
    if any((matmult_blocked, matmult_four_column, matmult_four_column_typed, edn_fir_stock)):
        receipt["workloads"] = {"edn": {"status": "inconclusive", "best_feasible": 1.0, "winner": "stock"}}
    if matmult_blocked is not None:
        matmult, matmult_files = prepare_matmult(matmult_blocked, manifest["encoding"])
        receipt["workloads"]["matmult-int"] = matmult
        files.update(matmult_files)
    for program, image in ((FOUR_PROGRAM, matmult_four_column), (TYPED_PROGRAM, matmult_four_column_typed)):
        if image is not None:
            four, four_files = prepare_four_column(image, manifest["encoding"], program)
            receipt["workloads"][program] = four
            files.update(four_files)
    if edn_fir_stock is not None:
        fir, fir_files = prepare_fir(edn_fir_stock, edn_fir_serial, fir_readelf, manifest["encoding"])
        receipt["workloads"]["edn-fir-unrolled"] = fir
        files.update(fir_files)
    source_hashes = {}
    for name in (*manifest["cpu_and_constraints_sha256"], SIM):
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(frozen(name))
        source_hashes[name] = digest(path)
    check(all(source_hashes[name] == sha for name, sha in manifest["cpu_and_constraints_sha256"].items()),
          "CPU or constraints differ from the frozen EDN package")
    files["manifest.json"] = prepared
    for role in ROLES:
        files[f"map-{role}.ys"] = mapping_script((work / SYNTH).read_text(), role, manifest[f"{role}_fused"]).encode()
    for name, data in files.items():
        (work / name).write_bytes(data)
    receipt.update(manifest_sha256=hashlib.sha256(prepared).hexdigest(), source_sha256=source_hashes,
                   constraint_mhz=manifest["constraint_mhz"], route_seeds=manifest["route_seeds"],
                   cap_integrated_lut4=manifest["cap_integrated_lut4"], fpga=manifest["fpga"])
    tools = {}
    if cad:
        receipt.update(allocation())
        tools, receipt["tool_sha256"] = toolchain(cad)
    return manifest, files, tools


def native_environment(cad, tools):
    env = dict(os.environ)
    for name in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "GNUMAKEFLAGS", "MAKEFILES", "CPPFLAGS", "CXXFLAGS",
                 "CFLAGS", "LDFLAGS", "VERILATOR_ROOT", "VERILATOR_BIN", "OBJCACHE"):
        env.pop(name, None)
    env.update(CC=str(tools["gcc"]), CXX=str(tools["g++"]), MAKE=str(tools["make"]),
               VERILATOR_ROOT=str(cad / "share/verilator"), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1", LC_ALL="C")
    return env


def run_stage(cmd, work, env, limit, stream):
    """Keep nested native build processes inside a killable process group."""
    with subprocess.Popen(cmd, cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT,
                          start_new_session=True) as proc:
        try:
            return proc.wait(timeout=limit)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise


def execute(cad, evidence, work, manifest, tools, receipt, started):
    record = evidence / "receipt.json"
    env = native_environment(cad, tools)
    cores = receipt["cores"]
    seeds = manifest["route_seeds"]
    cap = manifest["cap_integrated_lut4"]
    workloads = receipt.get("workloads")

    def stage(role, name, cmd, *, isolated=False):
        limit = min(STAGE_LIMIT, started + WALL_LIMIT - time.monotonic())
        if limit <= 0:
            raise TimeoutError("Measurement deadline elapsed")
        cmd = list(map(str, cmd))
        summary = {"status": "running", "command": cmd, "timeout_s": limit}
        cores[role]["stages"][name] = summary
        write(record, receipt)
        log = evidence / "logs" / f"{role}-{name}.log"
        begin = time.monotonic()
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        try:
            with log.open("xb") as stream:
                summary["exit"] = run_stage(cmd, work, env, limit, stream)
            check(summary["exit"] == 0, f"{role}/{name} failed (exit {summary['exit']})")
            summary["status"] = "complete"
        except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            summary.update(status="failed", error=str(exc))
            if not isolated:
                cores[role].update(status="failed", error=f"{name}: {exc}")
            raise
        finally:
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            summary.update(wall_s=time.monotonic() - begin,
                           worker_cpu_s=after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime)
            if log.exists():
                summary["log_sha256"] = digest(log)
            write(record, receipt)
        return log

    def simulate(role, stage_name, image, symbols, instret):
        command = [f"build-{role}/Vcore_top", image, *(symbols[key] for key in MARKERS), CYCLE_LIMIT]
        result = read(stage(role, stage_name, command, isolated=workloads is not None))
        verified_run(result, instret)
        check(type(result["total_cycles"]) is int and
              result["window_cycles"] < result["total_cycles"] <= CYCLE_LIMIT, "Invalid total simulator cycles")
        return result

    def run_edn(role, core):
        symbols, instret = manifest["symbols"], manifest["stock_instret"]
        if role == "stock":
            core["run"] = simulate(role, "firmware", "stock.bin", symbols, instret)
            check(core["run"]["window_cycles"] == manifest["stock_program_cycles"], "Stock program cycles changed")
        else:
            core["stock_control"] = simulate(role, "stock_control", "stock.bin", symbols, instret)
            check(core["stock_control"] == cores["stock"]["run"], "Stock control changed on the candidate core")
            core["run"] = simulate(role, "firmware", "edn-signed16.bin", symbols, instret)

    def run_additional(name, role):
        workload = workloads[name]
        stage_name, stock_image, custom_stage, custom_image, run_name = ADDITIONAL_RUNS[name]
        stock_cpu = workload["stock_cpu"]
        symbols, instret = workload["symbols"], stock_cpu["instret"]
        run = simulate(role, stage_name, stock_image, symbols, instret)
        workload["runs"][f"{role}_{run_name}"] = run
        check(run == stock_cpu, f"{name} stock control changed on the {role} core")
        if role == "candidate":
            workload["runs"]["candidate_custom"] = simulate(role, custom_stage, custom_image, symbols, instret)

    def workload_step(name, role, core):
        state = workloads[name]
        if "error" in state:
            return
        try:
            if name == "edn":
                run_edn(role, core)
            else:
                run_additional(name, role)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            state["error"] = f"{role}: {exc}"

    for role in ROLES:
        core = cores[role] = {"status": "running", "stages": {}, "seed_mhz": {}, "report_sha256": {}}
        if role == "candidate":
            receipt["candidate_builds_spent"] = 1
        rtl = list(RTL)
        if role == "candidate":
            rtl.extend([*UNIT, tools["oss-cad-suite/share/yosys/ice40/cells_sim.v"]])
        stage(role, "simulator", [tools["oss-cad-suite/bin/verilator"], "--cc", "--exe", "--build", "-j", 1,
                                  "--threads", 1, "-O3", "-Wno-fatal", "--top-module", "core_top",
                                  f"-GFUSED={manifest[f'{role}_fused']}", "-CFLAGS", "-std=c++17",
                                  "--Mdir", f"build-{role}", *rtl, work / SIM, "-o", "Vcore_top"])
        core["simulator_sha256"] = digest(work / f"build-{role}/Vcore_top")
        if workloads is None:
            run_edn(role, core)
        else:
            for name in workloads:
                workload_step(name, role, core)
            if all("error" in workload for workload in workloads.values()):
                core.update(status="incomplete", error="All workload checks failed before mapping")
                receipt["status"] = "inconclusive"
                write(record, receipt)
                return
        stage(role, "map", [tools["yosys"], "-s", f"map-{role}.ys"])
        netlist = evidence / f"{role}-netlist.json"
        shutil.copyfile(work / netlist.name, netlist)
        luts = countLuts(netlist)
        check(luts > 0, "No LUT4 cells in mapped CPU")
        core.update(luts=luts, lut_delta=luts - cores["stock"].get("luts", luts),
                    mapped_netlist_sha256=digest(netlist))
        write(record, receipt)

    for seed in seeds:
        for role in ROLES:
            core = cores[role]
            report = evidence / f"{role}-seed{seed}.json"
            stage(role, f"route_{seed}", [tools["nextpnr-ice40"], "--hx8k", "--package", "ct256", "--json",
                                         evidence / f"{role}-netlist.json", "--pcf", PCF, "--freq",
                                         manifest["constraint_mhz"], "--seed", seed, "--threads", 1, "--report", report])
            mhz, _ = readFmax(report)
            clocks = read(report)["fmax"].values()
            check(len(clocks) == 1 and math.isfinite(mhz) and mhz >= manifest["constraint_mhz"]
                  and all(clock["constraint"] == manifest["constraint_mhz"] for clock in clocks),
                  "Invalid routed clock")
            core["seed_mhz"][str(seed)] = mhz
            core["report_sha256"][str(seed)] = digest(report)
            write(record, receipt)

    for core in cores.values():
        core.update(status="verified", median_mhz=statistics.median(core["seed_mhz"].values()))
    stock, candidate = (cores[role] for role in ROLES)
    delta = candidate["lut_delta"]
    if workloads is None or "error" not in workloads["edn"]:
        candidate["scores"] = clock_score(stock, candidate, max(cap, delta), seeds)
    if delta > cap:
        candidate["status"] = "over_cap"
        receipt["status"] = "over_cap"
    else:
        receipt["status"] = "complete"
        if "scores" in candidate:
            receipt["best_feasible"] = max(1.0, candidate["scores"]["timing_adjusted"])
        if receipt["best_feasible"] > 1.0:
            receipt["winner"] = "candidate"
    if workloads is not None:
        edn = workloads["edn"]
        if "error" not in edn:
            edn.update(status=receipt["status"], best_feasible=receipt["best_feasible"], winner=receipt["winner"])
        for name, run_spec in ADDITIONAL_RUNS.items():
            if name in workloads and "error" not in workloads[name]:
                workload = workloads[name]
                runs = workload["runs"]
                workload["scores"] = clock_score({**stock, "run": runs[f"stock_{run_spec[-1]}"]},
                                                 {**candidate, "run": runs["candidate_custom"]}, max(cap, delta), seeds)
                workload["status"] = receipt["status"]
                if delta <= cap and workload["scores"]["timing_adjusted"] > 1.0:
                    workload.update(best_feasible=workload["scores"]["timing_adjusted"], winner="candidate")


def interrupt(signum, _frame):
    raise KeyboardInterrupt(signal.Signals(signum).name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preflight", "measure"))
    parser.add_argument("--cad", type=Path, help="Pinned OSS CAD Suite root. Validates tool hashes and allocation.")
    parser.add_argument("--output", type=Path, help="New durable evidence directory for measurement")
    parser.add_argument("--retain-simulators", action="store_true",
                        help="Retain both verified simulator executables in the evidence directory")
    parser.add_argument("--matmult-blocked", type=Path, help="Hash-pinned blocked Matmult Pico flat image")
    parser.add_argument("--matmult-four-column-typed", type=Path, help="Verified stock image with generic width proof")
    parser.add_argument("--matmult-four-column", type=Path, help="Hash-pinned four-column Matmult stock Pico flat image")
    parser.add_argument("--edn-fir-stock", type=Path, help="Retained unrolled EDN stock replay directory")
    parser.add_argument("--edn-fir-serial", type=Path, help="Retained FIR serial Spike replay directory")
    parser.add_argument("--fir-readelf", type=Path, help="Pinned xPack riscv-none-elf-readelf")
    args = parser.parse_args()
    if args.mode == "measure" and not (args.cad and args.output):
        parser.error("measurement requires --cad and --output")
    if args.mode == "preflight" and args.output:
        parser.error("--output applies to measurement")
    if args.mode == "preflight" and args.retain_simulators:
        parser.error("--retain-simulators applies to measurement")
    fir_inputs = (args.edn_fir_stock, args.edn_fir_serial, args.fir_readelf)
    if any(fir_inputs) and not all(fir_inputs):
        parser.error("FIR transfer requires --edn-fir-stock, --edn-fir-serial and --fir-readelf")

    started = time.monotonic()
    cad = args.cad.resolve() if args.cad else None
    receipt = {"schema": "isaforge-edn-serial-measurement-v1", "source_commit": SOURCE,
               "max_native_workers": 1, "wall_timeout_seconds": WALL_LIMIT, "stage_timeout_seconds": STAGE_LIMIT,
               "max_sim_cycles": CYCLE_LIMIT, "candidate_builds_spent": 0, "cores": {}, "status": "preflight",
               "best_feasible": 1.0, "winner": "stock"}
    if args.retain_simulators:
        receipt["retained_simulators"] = {}
    evidence = args.output.resolve() if args.output else None
    if evidence:
        evidence.mkdir()
        (evidence / "logs").mkdir()
        write(evidence / "receipt.json", receipt)
        signal.signal(signal.SIGTERM, interrupt)
    try:
        with tempfile.TemporaryDirectory(prefix="isaforge-edn-serial-") as scratch:
            work = Path(scratch)
            manifest, files, tools = preflight(cad, work, receipt, matmult_blocked=args.matmult_blocked,
                                              matmult_four_column=args.matmult_four_column,
                                              matmult_four_column_typed=args.matmult_four_column_typed,
                                              edn_fir_stock=args.edn_fir_stock,
                                              edn_fir_serial=args.edn_fir_serial,
                                              fir_readelf=args.fir_readelf)
            if evidence:
                for name, data in files.items():
                    (evidence / name).write_bytes(data)
                receipt["status"] = "running"
                execute(cad, evidence, work, manifest, tools, receipt, started)
                if args.retain_simulators and receipt["status"] in ("complete", "over_cap"):
                    receipt["retained_simulators"] = retain_simulators(evidence, work, receipt["cores"])
            else:
                receipt["status"] = "preflight_passed"
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        receipt.update(status="inconclusive", error=str(exc))
        for core in receipt["cores"].values():
            if core["status"] == "running":
                core["status"] = "incomplete"
    finally:
        receipt["elapsed_s"] = time.monotonic() - started
        receipt["stage_worker_cpu_s"] = sum(stage.get("worker_cpu_s", 0) for core in receipt["cores"].values()
                                            for stage in core["stages"].values())
        if evidence:
            write(evidence / "receipt.json", receipt)
        else:
            print(json.dumps(receipt, indent=2, allow_nan=False))
    return int(receipt["status"] not in ("complete", "over_cap", "preflight_passed"))


if __name__ == "__main__":
    raise SystemExit(main())
