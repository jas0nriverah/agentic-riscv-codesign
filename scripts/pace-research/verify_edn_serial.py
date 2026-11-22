"""Audit EDN and optional Matmult integrated comparisons without running native tools."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import stat
from statistics import median

from measure_crc32_joint import MARKERS, RESULTS, check, clock_score, countLuts, readFmax
from measure_edn_serial import (ADDITIONAL_RUNS, FOUR_PROGRAMS, SIMULATOR_DIR, SUPPLEMENTAL_TOOL_PINS,
                                prepare_four_column)

SOURCE = "39c4e3dc018413abe86b4e2ee4ff236cf8987c37"
SCHEMA = "isaforge-edn-serial-measurement-v1"
MANIFEST_SHA256 = "8d62acdb6d7dda02f227944fdf620df0c19a60cda347daa3249cb4fd3d14d176"
TOOLS_SHA256 = "d490d05f335746123a7e7854d642bfb2d8b656e1b92dd8fc5202df0e22206e60"
SIM_SOURCE_SHA256 = "2694db139349d4132315c960e49b26188a5875dadb6c5a1f33bc8c2f2dac84fc"
PINNED_TOOLS = {
    "gcc", "g++", "yosys", "nextpnr-ice40", "oss-cad-suite/libexec/yosys",
    "oss-cad-suite/libexec/yosys-abc", "oss-cad-suite/libexec/nextpnr-ice40",
    "oss-cad-suite/libexec/verilator_bin",
}
IMAGES = {"stock": "stock.bin", "candidate": "edn-signed16.bin"}
MATMULT_SPEC = "matmult-transfer-spec.json"
MATMULT_SPEC_SHA256 = "0637146a784a030475788713aac8afad21f24ed66106baf59217b8921fde12f0"
MATMULT_STOCK = "matmult-blocked.bin"
MATMULT_CUSTOM = "matmult-signed16.bin"
FIR_RECEIPT_SHA256 = "f882bd0ae4e600f213f3ee6d10456a6909db6874c708413c39303b8136ce4a50"
FIR_SPIKE_SHA256 = "546b0e8a72a7661a748dc575b02e51bb48a0d627f1bafa5c6be6f1126a6f8c2a"
FIR_STOCK = "edn-fir-stock.bin"
FIR_CUSTOM = "edn-fir-signed16.bin"
FIR_STOCK_ELF = "edn-fir-stock.elf"
FIR_CUSTOM_ELF = "edn-fir-signed16.elf"
ADDITIONAL_PROGRAMS = set(ADDITIONAL_RUNS)
EVIDENCE_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)


def unique_keys(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "Duplicate keys in JSON evidence")
    return obj


def invalid_constant(token):
    raise ValueError(f"Non-finite JSON constant {token}")


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_keys, parse_constant=invalid_constant)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_hash(path, expected):
    check(digest(path) == expected, f"Hash mismatch for {path.name}")


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def verify_retained_simulators(evidence, receipt):
    if "retained_simulators" not in receipt:
        return {}
    retained = receipt["retained_simulators"]
    check(isinstance(retained, dict) and set(retained) == set(IMAGES),
          "Expected a retained simulator for each measured core")
    check(stat.S_ISDIR((evidence / SIMULATOR_DIR).lstat().st_mode), "Invalid retained simulator directory")
    for role in IMAGES:
        entry = retained[role]
        expected_path = f"{SIMULATOR_DIR}/{role}-Vcore_top"
        check(isinstance(entry, dict) and set(entry) == {"path", "bytes", "sha256"}
              and entry["path"] == expected_path, f"Invalid retained simulator record for {role}")
        binary = evidence / expected_path
        info = binary.lstat()
        check(stat.S_ISREG(info.st_mode) and info.st_mode & stat.S_IXUSR
              and type(entry["bytes"]) is int and entry["bytes"] == info.st_size > 0,
              f"Invalid retained simulator file or size for {role}")
        check(entry["sha256"] == receipt["cores"][role]["simulator_sha256"],
              f"Retained simulator digest disagrees with the measured {role} executable")
        require_hash(binary, entry["sha256"])
    return {"retained_simulators": retained}


def verify_run(path, manifest, expected_cycles=None):
    run = read(path)
    check(run["error"] is None and type(run["exit_word"]) is int and run["exit_word"] == 1
          and type(run["instret"]) is int and run["instret"] == manifest["stock_instret"],
          f"Benchmark verification failed in {path.name}")
    window, total = run["window_cycles"], run["total_cycles"]
    check(type(window) is int and type(total) is int and run["instret"] <= window < total <= 100_000_000
          and (expected_cycles is None or window == expected_cycles),
          f"Invalid simulator cycle counts in {path.name}")
    return run


def stage_log(evidence, role, name, stage):
    path = evidence / "logs" / f"{role}-{name}.log"
    check(stage["status"] == "complete" and type(stage["exit"]) is int and stage["exit"] == 0,
          f"Failed {role}/{name} stage")
    require_hash(path, stage["log_sha256"])
    command = stage["command"]
    check(isinstance(command, list) and command and all(isinstance(arg, str) for arg in command),
          f"Missing command for {role}/{name}")
    return path, command


def verify_route(evidence, manifest, role, seed, command, expected_hash):
    report_name = f"{role}-seed{seed}.json"
    report = evidence / report_name
    require_hash(report, expected_hash)
    netlist_arg = Path(command[command.index("--json") + 1])
    report_arg = Path(command[command.index("--report") + 1])
    expected = ["--hx8k", "--package", "ct256", "--json", str(netlist_arg), "--pcf",
                "hw/synth/core_top.pcf", "--freq", str(manifest["constraint_mhz"]), "--seed",
                str(seed), "--threads", "1", "--report", str(report_arg)]
    check(Path(command[0]).name == "nextpnr-ice40" and command[1:] == expected
          and netlist_arg.name == f"{role}-netlist.json" and report_arg.name == report_name
          and netlist_arg.parent == report_arg.parent, f"Wrong nextpnr inputs for {role} seed {seed}")
    clocks = read(report)["fmax"]
    mhz = manifest["constraint_mhz"]
    check(len(clocks) == 1 and all(positive(clock["achieved"]) and clock["achieved"] >= mhz
                         and clock["constraint"] == mhz for clock in clocks.values()),
          f"Invalid raw clock data for {role} seed {seed}")
    return readFmax(report)[0]


def verify_core(evidence, manifest, role, core, *, workload_stages=None):
    seeds = manifest["route_seeds"]
    stages = core["stages"]
    expected_stages = {"simulator", "map", *(f"route_{n}" for n in seeds)}
    if workload_stages is None:
        expected_stages.add("firmware")
        if role == "candidate":
            expected_stages.add("stock_control")
    else:
        expected_stages.update(workload_stages)
    check(set(stages) == expected_stages, f"Stage or seed coverage differs for {role}")
    inputs = ["hw/rtl/picorv32.v", "hw/rtl/core_top.v"]
    if role == "candidate":
        inputs += ["pcpi_engine.v", "signed_mul16.v"]

    _, command = stage_log(evidence, role, "simulator", stages["simulator"])
    fused = manifest[f"{role}_fused"]
    expected = ["--cc", "--exe", "--build", "-j", "1", "--threads", "1", "-O3", "-Wno-fatal",
                "--top-module", "core_top", f"-GFUSED={fused}", "-CFLAGS", "-std=c++17", "--Mdir", f"build-{role}"]
    inputs_start = 1 + len(expected)
    sim_inputs = inputs.copy()
    if role == "candidate":
        cells = command[-4]
        check(cells.endswith("/share/yosys/ice40/cells_sim.v"), "Missing candidate simulation cell models")
        sim_inputs.append(cells)
    check(Path(command[0]).name == "verilator" and command[1:inputs_start] == expected
          and command[-3].endswith("/hw/sim/core_sim.cpp") and command[-2:] == ["-o", "Vcore_top"]
          and command[inputs_start:-3] == sim_inputs, f"Wrong simulator build inputs for {role}")

    def simulation(name, image, expected_cycles):
        path, cmd = stage_log(evidence, role, name, stages[name])
        expected_cmd = [f"build-{role}/Vcore_top", image,
                        *(manifest["symbols"][marker] for marker in MARKERS), "100000000"]
        check(cmd == expected_cmd, f"Wrong firmware, simulator or observation window for {role}/{name}")
        run = verify_run(path, manifest, expected_cycles)
        check(run == core[name if name == "stock_control" else "run"], f"Raw counters disagree for {role}/{name}")
        return run

    software = {}
    if workload_stages is None:
        stock_cycles = manifest["stock_program_cycles"]
        run = simulation("firmware", IMAGES[role], stock_cycles if role == "stock" else None)
        control = simulation("stock_control", IMAGES["stock"], stock_cycles) if role == "candidate" else None
        software = {"run": run, "stock_control": control}

    _, command = stage_log(evidence, role, "map", stages["map"])
    script_name = f"map-{role}.ys"
    check(Path(command[0]).name == "yosys" and command[1:] == ["-s", script_name],
          f"Wrong synthesis command for {role}")
    script = ["# Same synthesis as the ML branch's whole-core runs: synth_ice40 defaults, no DSP.",
              "read_verilog " + " ".join(inputs)]
    if role == "candidate":
        script.append(f"chparam -set FUSED {fused} core_top")
    script += ["synth_ice40 -top core_top", "check -assert", f"write_json {role}-netlist.json", "stat"]
    check((evidence / script_name).read_text().splitlines() == script, f"Unexpected synthesis script for {role}")
    netlist = evidence / f"{role}-netlist.json"
    require_hash(netlist, core["mapped_netlist_sha256"])
    check("core_top" in read(netlist)["modules"], f"Missing integrated top for {role}")
    luts = countLuts(netlist)
    check(luts > 0 and luts == core["luts"] and type(core["luts"]) is int,
          f"Raw integrated LUT count disagrees for {role}")

    keys = set(map(str, seeds))
    hashes = core["report_sha256"]
    check(set(hashes) == set(core["seed_mhz"]) == keys, f"Route report seed coverage differs for {role}")
    seed_mhz = {}
    for seed in seeds:
        _, command = stage_log(evidence, role, f"route_{seed}", stages[f"route_{seed}"])
        key = str(seed)
        seed_mhz[key] = verify_route(evidence, manifest, role, seed, command, hashes[key])
    expected_reports = {f"{role}-seed{seed}.json" for seed in seeds}
    check({path.name for path in evidence.glob(f"{role}-seed*.json")} == expected_reports,
          f"Unexpected raw route report inventory for {role}")
    median_mhz = median(seed_mhz.values())
    check(seed_mhz == core["seed_mhz"] and median_mhz == core["median_mhz"], f"Raw clocks disagree for {role}")
    return {**software, "luts": luts, "seed_mhz": seed_mhz, "median_mhz": median_mhz}


def trusted_matmult(evidence, matmult):
    spec_path = evidence / MATMULT_SPEC
    require_hash(spec_path, MATMULT_SPEC_SHA256)
    spec = read(spec_path)
    blocked_path = RESULTS / "software/matmult-two-column.json"
    spike_path = RESULTS / "software/matmult-serial-spike.json"
    require_hash(blocked_path, spec["blocked_receipt_sha256"])
    require_hash(spike_path, spec["serial_spike_receipt_sha256"])
    blocked = read(blocked_path)["rows"]["blocked"]
    spike = read(spike_path)
    files_sha256 = {MATMULT_STOCK: spec["stock_image_sha256"], MATMULT_CUSTOM: spec["candidate_image_sha256"]}
    for name, sha in files_sha256.items():
        require_hash(evidence / name, sha)
    stock = (evidence / MATMULT_STOCK).read_bytes()
    custom = (evidence / MATMULT_CUSTOM).read_bytes()
    check(len(stock) == len(custom) == spec["firmware_bytes"], "Matmult image size differs")
    expected = bytearray(stock)
    base = 0x80000000
    for site in spike["sites"]:
        offset = int(site["pc"], 16) - base
        old = int(site["old_word"], 16).to_bytes(4, "little")
        new = int(site["new_word"], 16).to_bytes(4, "little")
        check(0 <= offset <= spec["text_bytes"] - 4 and offset % 4 == 0 and stock[offset:offset + 4] == old,
              "Matmult patch site differs from the prior Spike verification")
        expected[offset:offset + 4] = new
    check(len(spike["sites"]) == 2 and expected == custom, "Matmult candidate changes bytes outside the two proved words")
    matmult_cpu = blocked["stock_cpu"]
    expected_matmult = {"symbols": spec["symbols"], "stock_cpu": matmult_cpu, "files_sha256": files_sha256,
                       "spec_sha256": MATMULT_SPEC_SHA256, "sites": spike["sites"],
                       "functional_output_sha256": spike["common_output_matrices_sha256"]}
    check(all(matmult[key] == value for key, value in expected_matmult.items()), "Matmult baseline provenance disagrees")
    return {"symbols": spec["symbols"], "stock_cpu": matmult_cpu,
            "steps": [("stock", "matmult_blocked", MATMULT_STOCK, "stock_blocked"),
                      ("candidate", "matmult_blocked", MATMULT_STOCK, "candidate_blocked"),
                      ("candidate", "matmult_custom", MATMULT_CUSTOM, "candidate_custom")],
            "recorded_runs": matmult["runs"]}


def trusted_fir(evidence, software, reported):
    spike_path = RESULTS / "software/edn-fir-serial-spike.json"
    require_hash(spike_path, FIR_SPIKE_SHA256)
    spike = read(spike_path)
    baseline = software["variants"]["unrolled"]
    provenance = spike["provenance"]
    hashes = {FIR_STOCK: baseline["pico_flat_sha256"], FIR_CUSTOM: provenance["patched_pico_flat_sha256"],
              FIR_STOCK_ELF: baseline["elf_sha256"], FIR_CUSTOM_ELF: provenance["patched_elf_sha256"]}
    for name, sha in hashes.items():
        require_hash(evidence / name, sha)
    stock = (evidence / FIR_STOCK).read_bytes()
    custom = (evidence / FIR_CUSTOM).read_bytes()
    check(len(stock) == len(custom) == baseline["pico_flat_bytes"], "FIR flat image size differs")
    expected = bytearray(stock)
    sites = spike["sites"]
    check(len(sites) == 19 and {row["pc"] for row in sites} == set(baseline["certified_sites"]),
          "FIR certified patch count differs")
    for site in sites:
        offset = int(site["pc"], 16) - 0x80000000
        old = int(site["mul_word"], 16).to_bytes(4, "little")
        new = int(site["custom_word"], 16).to_bytes(4, "little")
        check(0 <= offset <= baseline["pico_text_bytes"] - 4 and offset % 4 == 0
              and stock[offset:offset + 4] == old, "FIR patch site differs from the prior Spike verification")
        expected[offset:offset + 4] = new
    check(expected == custom, "FIR candidate changes bytes outside the 19 certified words")
    expected_fir = {"symbols": baseline["symbols"], "stock_cpu": baseline["stock_cpu"], "files_sha256": hashes,
                    "software_receipt_sha256": FIR_RECEIPT_SHA256, "spike_receipt_sha256": FIR_SPIKE_SHA256,
                    "readelf_sha256": software["tool_sha256"]["readelf"], "sites": sites}
    check(all(reported[key] == value for key, value in expected_fir.items()), "FIR baseline provenance disagrees")
    return {"symbols": baseline["symbols"], "stock_cpu": baseline["stock_cpu"],
            "steps": [("stock", "edn_fir_stock", FIR_STOCK, "stock_stock"),
                      ("candidate", "edn_fir_stock", FIR_STOCK, "candidate_stock"),
                      ("candidate", "edn_fir_custom", FIR_CUSTOM, "candidate_custom")],
            "recorded_runs": reported["runs"]}


def trusted_workloads(evidence, manifest, receipt):
    fir_path = RESULTS / "software/edn-fir-unroll.json"
    require_hash(fir_path, FIR_RECEIPT_SHA256)
    software = read(fir_path)
    fir = software["variants"]
    previous_edn = fir["stock"]
    edn_cpu = previous_edn["stock_cpu"]
    check(previous_edn["pico_flat_sha256"] == manifest["files_sha256"][IMAGES["stock"]]
          and edn_cpu["instret"] == manifest["stock_instret"]
          and edn_cpu["window_cycles"] == manifest["stock_program_cycles"]
          and previous_edn["symbols"] == manifest["symbols"], "Frozen EDN stock baseline disagrees")
    cores = receipt["cores"]
    edn_runs = {key: core[field] for key, core, field in (
        ("stock", cores["stock"], "run"),
        ("control", cores["candidate"], "stock_control"),
        ("custom", cores["candidate"], "run"),
    ) if field in core}
    workloads = {
        "edn": {
            "symbols": manifest["symbols"],
            "stock_cpu": edn_cpu,
            "steps": [("stock", "firmware", IMAGES["stock"], "stock"),
                      ("candidate", "stock_control", IMAGES["stock"], "control"),
                      ("candidate", "firmware", IMAGES["candidate"], "custom")],
            "recorded_runs": edn_runs,
        },
    }
    if "matmult-int" in receipt["workloads"]:
        workloads["matmult-int"] = trusted_matmult(evidence, receipt["workloads"]["matmult-int"])
    if "edn-fir-unrolled" in receipt["workloads"]:
        workloads["edn-fir-unrolled"] = trusted_fir(evidence, software, receipt["workloads"]["edn-fir-unrolled"])
    for program in FOUR_PROGRAMS:
        if program not in receipt["workloads"]:
            continue
        reported = receipt["workloads"][program]
        stock_stage, stock_image, custom_stage, custom_image, run_key = ADDITIONAL_RUNS[program]
        expected, images = prepare_four_column(evidence / stock_image, manifest["encoding"], program)
        check((evidence / custom_image).read_bytes() == images[custom_image],
              "Four-column candidate differs from the certified four-word patch")
        changing = {"runs", "status", "best_feasible", "winner"}
        check(all(reported[k] == v for k, v in expected.items() if k not in changing),
              "Four-column software or patch provenance differs")
        workloads[program] = {
            "symbols": expected["symbols"], "stock_cpu": expected["stock_cpu"],
            "steps": [("stock", stock_stage, stock_image, f"stock_{run_key}"),
                      ("candidate", stock_stage, stock_image, f"candidate_{run_key}"),
                      ("candidate", custom_stage, custom_image, "candidate_custom")],
            "recorded_runs": reported["runs"],
        }
    return workloads, fir["unrolled"]["stock_cpu"]["window_cycles"]


def verify_workload(evidence, workload, cores, physical, cap, seeds, reported, reported_scores):
    runs = {}
    failure = None
    failed_role = None
    for role, name, image, key in workload["steps"]:
        stage = cores[role]["stages"].get(name)
        if failure is not None:
            check(stage is None, f"Unexpected {role}/{name} stage after a workload failure")
            continue
        check(stage is not None, f"Missing {role}/{name} stage")
        cmd = [f"build-{role}/Vcore_top", image, *(workload["symbols"][marker] for marker in MARKERS), "100000000"]
        check(stage["command"] == cmd, f"Wrong firmware, simulator or observation window for {role}/{name}")
        log = evidence / "logs" / f"{role}-{name}.log"
        require_hash(log, stage["log_sha256"])
        if stage["status"] == "failed":
            exit_code = stage.get("exit")
            check((exit_code is None or type(exit_code) is int and exit_code != 0)
                  and isinstance(stage["error"], str) and stage["error"], f"Invalid failure record for {role}/{name}")
            failure = f"{role}/{name}: {stage['error']}"
            failed_role = role
            continue
        check(stage["status"] == "complete" and type(stage["exit"]) is int and stage["exit"] == 0,
              f"Unfinished simulator stage for {role}/{name}")
        try:
            run = verify_run(log, {"stock_instret": workload["stock_cpu"]["instret"]})
        except EVIDENCE_ERRORS as exc:
            failure = f"{role}/{name}: {exc}"
            failed_role = role
            continue
        runs[key] = run
        if image == workload["steps"][0][2] and run != workload["stock_cpu"]:
            failure = f"{role}/{name}: stock counters differ from the verified software baseline"
            failed_role = role

    check(runs == workload["recorded_runs"], "Reported workload counters disagree with raw simulator logs")
    stock, candidate = physical
    delta = candidate["luts"] - stock["luts"]
    if failure is None:
        check("error" not in reported, "Unexpected workload verification error")
        stock_key, control_key, custom_key = (step[-1] for step in workload["steps"])
        scores = clock_score({**stock, "run": runs[stock_key]}, {**candidate, "run": runs[custom_key]},
                             max(cap, delta), seeds)
        check(scores == reported_scores, "Reported workload score disagrees with raw evidence")
        best = 1.0 if delta > cap else max(1.0, scores["timing_adjusted"])
        decision = {"status": "over_cap" if delta > cap else "complete",
                    "winner": "candidate" if best > 1 else "stock", "best_feasible": best}
        result = {**decision, "scores": scores, "stock": runs[stock_key], "stock_control": runs[control_key],
                  "candidate": runs[custom_key]}
    else:
        check(isinstance(reported.get("error"), str) and reported["error"].startswith(f"{failed_role}: ")
              and reported_scores is None, "Reported workload failure disagrees with raw evidence")
        decision = {"status": "inconclusive", "winner": "stock", "best_feasible": 1.0}
        result = {**decision, "reason": failure}
    check(all(reported[key] == value for key, value in decision.items()), "Reported workload fallback disagrees")
    return result


def verify_dual(evidence, receipt, manifest):
    cores = receipt["cores"]
    expected = receipt["workloads"]
    optional = set(expected) - {"edn"}
    check("edn" in expected and optional and optional <= ADDITIONAL_PROGRAMS, "Unexpected shared workload inventory")
    workloads, fir_cycles = trusted_workloads(evidence, manifest, receipt)
    expected_stages = {role: {name for workload in workloads.values() for row_role, name, _, _ in workload["steps"]
                             if row_role == role and name in cores[role]["stages"]} for role in cores}
    stock, candidate = (verify_core(evidence, manifest, role, cores[role], workload_stages=expected_stages[role])
                        for role in IMAGES)
    delta = candidate["luts"] - stock["luts"]
    check(type(cores["candidate"]["lut_delta"]) is int and cores["candidate"]["lut_delta"] == delta
          and type(cores["stock"]["lut_delta"]) is int and cores["stock"]["lut_delta"] == 0, "Integrated LUT delta disagrees")
    cap, seeds = manifest["cap_integrated_lut4"], manifest["route_seeds"]
    status = "over_cap" if delta > cap else "complete"
    check(receipt["status"] == status and cores["stock"]["status"] == "verified"
          and cores["candidate"]["status"] == ("over_cap" if delta > cap else "verified"),
          "Run status disagrees with the shared integrated area decision")
    scores = {"edn": cores["candidate"].get("scores"), **{name: expected[name].get("scores") for name in optional}}
    results = {}
    for name, workload in workloads.items():
        results[name] = verify_workload(evidence, workload, cores, (stock, candidate),
                                        cap, seeds, expected[name], scores[name])
    check(any(row["status"] != "inconclusive" for row in results.values()), "Both workload checks failed")
    edn = results["edn"]
    check(all(receipt[key] == edn[key] for key in ("winner", "best_feasible")),
          "Primary EDN score disagrees with its workload evidence")
    fir = {"software_window_cycles": fir_cycles, "winner": "fir_unrolled_stock", "best_feasible": 1.0}
    if "candidate" in edn:
        cycles = edn["candidate"]["window_cycles"]
        ratio = min(1, candidate["median_mhz"] / stock["median_mhz"])
        speedup = fir_cycles / cycles * ratio
        fir.update(required_retained_clock_ratio=cycles / fir_cycles, timing_adjusted=speedup)
        if delta <= cap and speedup > 1:
            fir.update(winner="frozen_edn_candidate", best_feasible=speedup)
    return {"status": status, "winner": edn["winner"], "best_feasible": edn["best_feasible"], "lut_delta": delta,
            "stock": stock, "candidate": candidate, "workloads": results, "edn_fir_software_comparison": fir}


def verify_complete(evidence, receipt=None):
    if receipt is None:
        receipt = read(evidence / "receipt.json")
    check(receipt["schema"] == SCHEMA and receipt["source_commit"] == SOURCE, "Unexpected receipt schema or source")
    check(receipt["status"] in ("complete", "over_cap"), "Measurement did not complete")
    check(type(receipt["candidate_builds_spent"]) is int and receipt["candidate_builds_spent"] == 1,
          "Expected exactly one charged integrated candidate")
    manifest_path = evidence / "manifest.json"
    check(receipt["manifest_sha256"] == MANIFEST_SHA256, "Evidence does not use the frozen EDN manifest")
    require_hash(manifest_path, MANIFEST_SHA256)
    manifest = read(manifest_path)
    for name, sha in manifest["files_sha256"].items():
        require_hash(evidence / name, sha)
    for name, sha in {**manifest["cpu_and_constraints_sha256"], "hw/sim/core_sim.cpp": SIM_SOURCE_SHA256}.items():
        check(receipt["source_sha256"][name] == sha, f"Frozen input provenance differs for {name}")
    pins_path = RESULTS / "setup/tools.json"
    require_hash(pins_path, TOOLS_SHA256)
    pins = read(pins_path)["executables"]
    for name in PINNED_TOOLS:
        check(receipt["tool_sha256"][name] == pins[name]["sha256"], f"Pinned tool provenance differs for {name}")
    for name, sha in SUPPLEMENTAL_TOOL_PINS.items():
        check(receipt["tool_sha256"][name] == sha, f"Pinned tool provenance differs for {name}")

    cores = receipt["cores"]
    check(set(cores) == set(IMAGES), "Expected a stock core and one candidate")
    retained = verify_retained_simulators(evidence, receipt)
    if "workloads" in receipt:
        return {**verify_dual(evidence, receipt, manifest), **retained}
    stock, candidate = (verify_core(evidence, manifest, role, cores[role]) for role in IMAGES)
    check(candidate["stock_control"] == stock["run"], "Stock firmware replay on the candidate differs from stock")
    delta = candidate["luts"] - stock["luts"]
    check(type(cores["candidate"]["lut_delta"]) is int and cores["candidate"]["lut_delta"] == delta
          and type(cores["stock"]["lut_delta"]) is int and cores["stock"]["lut_delta"] == 0,
          "Integrated LUT delta disagrees")

    cap = manifest["cap_integrated_lut4"]
    over_cap = delta > cap
    scores = clock_score(stock, candidate, max(cap, delta), manifest["route_seeds"])
    verified_status = "over_cap" if over_cap else "complete"
    check(receipt["status"] == verified_status and cores["stock"]["status"] == "verified"
          and cores["candidate"]["status"] == ("over_cap" if over_cap else "verified"),
          "Run status disagrees with the integrated area decision")
    best_feasible = 1.0 if over_cap else max(1.0, scores["timing_adjusted"])
    winner = "candidate" if best_feasible > 1.0 else "stock"
    check(cores["candidate"]["scores"] == scores and receipt["best_feasible"] == best_feasible
          and receipt["winner"] == winner, "Reported score or winner disagrees with the raw evidence")
    return {"status": verified_status, "winner": winner, "best_feasible": best_feasible, "lut_delta": delta,
            "stock": stock, "candidate": candidate, "candidate_scores": scores, **retained}


def verify(evidence):
    receipt = {}
    try:
        receipt = read(evidence / "receipt.json")
        return verify_complete(evidence, receipt)
    except EVIDENCE_ERRORS as exc:
        fallback = {"status": "inconclusive", "winner": "stock", "best_feasible": 1.0}
        result = {**fallback, "reason": str(exc)}
        if isinstance(receipt, dict) and "workloads" in receipt:
            if isinstance(receipt["workloads"], dict):
                names = {"edn"} | (set(receipt["workloads"]) & ADDITIONAL_PROGRAMS)
                result["workloads"] = {name: dict(fallback) for name in sorted(names)}
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    result = verify(args.evidence)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(1 if result["status"] == "inconclusive" else 0)
