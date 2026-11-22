"""Check a completed matched PACE SHA-256 receipt without running native tools."""

import argparse
import hashlib
import json
from math import isclose, isfinite
from pathlib import Path
import re
from statistics import median
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "hw/engine/results/builds/94f7746af1cc.json"
SIGMA = ROOT / "results/selection-iterations/sha256/sigma.json"
PROTOCOL = ROOT / "results/cpu-node-pace/protocol.json"
PINNED = ROOT / "results/pace-cycle-selection/native/environment.json"
SOFTWARE = ROOT / "results/cpu-node-pace/setup/software.json"
ALLOCATION = ROOT / "results/cpu-node-pace/allocation.json"
MEASUREMENT = ROOT / "results/cpu-node-pace/measurement/measurement.json"
PROTOCOL_INPUT = "results/cpu-node-pace/protocol.json"
PROGRAM = "nettle-sha256"
CAP = 250
SEEDS = tuple(str(seed) for seed in range(1, 11))


def read_json(path):
    return json.loads(path.read_text())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def load_run_inputs(protocol_path, allocation_path):
    """Bind a run to the frozen experiment, allowing only a new allocation ID."""
    frozen = read_json(PROTOCOL)
    protocol = read_json(protocol_path)
    frozen["native_budget"]["allocation_id"] = protocol["native_budget"]["allocation_id"]
    check(protocol == frozen, "Only the allocation ID may change in a replication protocol")
    allocation = read_json(allocation_path)
    protocol_hash = hashlib.sha256(protocol_path.read_bytes()).hexdigest()
    inputs = allocation["input_sha256"]
    check(inputs[PROTOCOL_INPUT] == protocol_hash, "Allocation manifest names a different protocol")
    archived_allocation = read_json(ALLOCATION)
    expected_inputs = dict(archived_allocation["input_sha256"])
    expected_inputs[PROTOCOL_INPUT] = protocol_hash
    check(inputs == expected_inputs, "Allocation manifest changes frozen scientific inputs")
    check(
        protocol["native_budget"]["allocation_id"] == allocation["slurm"]["JobIDRaw"]
        and allocation["cluster"] == archived_allocation["cluster"]
        and allocation["slurm"]["QOS"] == archived_allocation["slurm"]["QOS"]
        and allocation["gpu_tres_granted"] == 0
        and not any("gpu" in item.lower() for item in allocation["slurm"]["AllocTRES"].split(",")),
        "Expected the recorded CPU-only PACE ICE entitlement and matching allocation ID",
    )
    return protocol, allocation, protocol_hash


def number(value, name, minimum=0):
    check(type(value) in (int, float) and isfinite(value) and value >= minimum, f"Invalid {name}: {value}")
    return value


def verify_run(run, name):
    check(run["error"] is None and run["exit_word"] == 1, f"{name} failed verification")
    for key in ("window_cycles", "instret"):
        check(type(run[key]) is int and run[key] > 0, f"{name} has invalid {key}")


def site_identity(site):
    pcs = tuple(sorted(int(pc, 16) for pc in site["pcs"]))
    check(pcs and len(set(pcs)) == len(pcs), "Duplicate or missing member PCs")
    return pcs, site["runs"]


def frozen_candidates(sigma, archive):
    archived_formula = archive["slots"][0]["formula"]
    sum1_formula = sigma["families"]["S1"]["formula"]
    sum1_trial, = (
        trial["families"]["S1"] for trial in sigma["rewrite_experiments"] if trial["priority"] == ["S1"]
    )
    incumbent = archive["programs"][PROGRAM]
    return {
        "incumbent": {
            "formula": archived_formula, "size": archive["slots"][0]["size"],
            "sites": {
                site_identity(site) for site in incumbent["sites"] if site["status"] == "fused" and site["runs"]
            },
            "expected_cycles": incumbent["cycles"],
            "instret_saved": incumbent["instret_saved"],
        },
        "sum1": {
            "formula": sum1_formula, "size": sigma["families"]["S1"]["size"],
            "sites": {site_identity(site) for site in sum1_trial["placed_pc_sets"]},
            "expected_cycles": sigma["stock_observation"]["window_cycles"] - sum1_trial["modeled_cycles_saved"],
            "instret_saved": sum1_trial["predicted_instret_saved"],
        },
    }


def validate_clocks(core, name):
    clocks = core["seed_mhz"]
    check(set(clocks) == set(SEEDS), f"{name} lacks exactly seeds 1 through 10")
    check(set(core["seed_report_sha256"]) == set(SEEDS), f"{name} is missing raw route fingerprints")
    middle = median(number(clocks[seed], f"{name} seed {seed} MHz", minimum=12) for seed in SEEDS)
    check(isclose(middle, core["median_mhz"], rel_tol=0, abs_tol=1e-9), f"{name} median clock differs")
    check(type(core["luts"]) is int and core["luts"] > 0, f"{name} has invalid mapped LUT4")
    return middle


def verify_microtests(microtest, expected_micro, formula, name):
    check(set(microtest["runs"]) == set(expected_micro["runs"]), f"{name} microtest set differs")
    check(type(microtest["checks"]) is int and microtest["checks"] > 0, f"{name} has no reference checks")
    for test, run in microtest["runs"].items():
        reference = expected_micro["runs"][test]
        check(run["expect"] == reference["expect"] and run["core"] == reference["core"], f"{name} {test} setup differs")
        if reference["expect"] == "pass":
            correct = run["error"] is None and run["exit_word"] == 1
        else:
            correct = run["error"] == "processor trap"
        check(run["ok"] is True and correct, f"{name} {test} failed")
    check(microtest["cycles_per_insn"] == {formula: 5}, f"{name} custom instruction timing differs")
    check(microtest["cycles_per_xor"] == 3, f"{name} microtest XOR timing differs")


def validate_candidate(name, core, stock, expected, expected_micro):
    formula = expected["formula"]
    report = core["report"]
    check(report["problems"] == [], f"{name} engine reported problems")
    build = hashlib.sha256(json.dumps([formula]).encode()).hexdigest()[:12]
    check(report["id"] == build and report["priority"] == [formula], f"{name} build or priority differs")
    slot, = report["slots"]
    check(
        (slot["formula"], slot["size"], slot["source"], slot["slot"], slot["funct3"], slot["funct7"])
        == (formula, expected["size"], PROGRAM, 0, 0, 2) and slot["has_mul"] is False,
        f"{name} custom instruction differs",
    )
    verify_microtests(report["microtest"], expected_micro, formula, name)
    check(set(core["runs"]) == {"stock", "fused"}, f"{name} lacks stock and fused simulations")
    check(core["runs"]["stock"] == stock["runs"]["stock"], f"{name} changed stock simulation")
    fused = core["runs"]["fused"]
    verify_run(fused, f"{name} fused simulation")
    baseline = stock["runs"]["stock"]
    check(set(report["programs"]) == {PROGRAM}, f"{name} engine did not report just {PROGRAM}")
    verified = report["programs"][PROGRAM]
    check(verified["verified"] is True and verified["stock_unchanged"] is True, f"{name} did not verify program")
    cycles, instret = fused["window_cycles"], fused["instret"]
    instret_saved = baseline["instret"] - instret
    check(instret_saved == expected["instret_saved"], f"{name} retired-instruction delta differs")
    expected_values = {
        "baseline_cycles": baseline["window_cycles"], "cycles": cycles,
        "cycles_saved": baseline["window_cycles"] - cycles,
        "baseline_instret": baseline["instret"], "instret": instret,
        "instret_saved": instret_saved, "instret_saved_predicted": instret_saved,
    }
    check(all(verified[key] == value for key, value in expected_values.items()), f"{name} engine counters differ")
    executed = [
        site for site in verified["sites"] if site["status"] == "fused" and site["runs"]
    ]
    observed = {site_identity(site) for site in executed}
    check(
        len(executed) == len(observed) and observed == expected["sites"]
        and all(site["formula"] == formula for site in executed),
        f"{name} executed placements differ from the frozen sites",
    )
    per = verified["per_formula"][formula]
    check(
        per["fused_sites_executed"] == len(executed) and per["predicted_saved"] == instret_saved
        and per["finder_saved"] == instret_saved and per["gap"] == 0 and per["gap_reasons"] == {},
        f"{name} has an unexplained finder/rewriter gap",
    )
    area = core["luts"] - stock["luts"]
    check(report["luts"] == {"baseline": stock["luts"], "engine": core["luts"], "delta": area},
          f"{name} integrated area accounting differs")
    mhz = validate_clocks(core, name)
    check(report["fmax_mhz"] == {
        "per_seed": {seed: round(core["seed_mhz"][seed], 2) for seed in SEEDS},
        "median": round(mhz, 2), "min": round(min(core["seed_mhz"].values()), 2),
        "max": round(max(core["seed_mhz"].values()), 2),
    }, f"{name} engine route report differs")
    critical = report["critical_path"]
    check(sorted(row["seed"] for row in critical["rows"]) == sorted(SEEDS), f"{name} critical paths omit seeds")
    cycles_only = baseline["window_cycles"] / cycles
    speedup = cycles_only * min(1, mhz / stock["median_mhz"])
    row, = report["rows"]
    expected_id = hashlib.sha256(json.dumps([PROGRAM, formula], separators=(",", ":")).encode()).hexdigest()
    check(
        row["candidate_id"] == expected_id and row["benchmark"] == PROGRAM and row["formula"] == formula
        and row["baseline_cycles"] == baseline["window_cycles"] and row["candidate_cycles"] == cycles
        and row["luts"] == core["luts"] and row["measurement_source"] == "hardware"
        and row["speedup_cycles_only"] == round(cycles_only, 4),
        f"{name} engine speedup row differs",
    )
    legacy_clock = round(stock["median_mhz"], 2)
    legacy_score = cycles_only * min(1, mhz / legacy_clock)
    check(row["speedup"] == round(speedup, 4), f"{name} engine rounded display score differs")
    check(core["speedup_legacy"] == round(legacy_score, 4), f"{name} rounded-stock speedup differs")
    check(isclose(core["speedup"], speedup, abs_tol=1e-12, rel_tol=0), f"{name} full precision score differs")
    check(isclose(core["speedup_cycles_only"], cycles_only, abs_tol=1e-12, rel_tol=0), f"{name} cycle-only score differs")
    return {
        "build": build, "cycles": cycles, "instret": instret, "median_mhz": mhz,
        "cycle_reference": expected["expected_cycles"], "cycle_residual": cycles - expected["expected_cycles"],
        "lut_delta": area, "cap_feasible": area <= CAP,
        "cycles_only_speedup": cycles_only, "timing_adjusted_speedup": speedup,
        "rounded_stock_speedup": core["speedup_legacy"],
        "executed_sites": len(executed), "dynamic_fusions": sum(site["runs"] for site in executed),
    }


def stage_totals(stages, name):
    check(stages, f"{name} has no timed stages")
    for stage, phase in stages.items():
        check(type(phase["exit_code"]) is int and phase["exit_code"] == 0, f"{name} {stage} failed")
        wall, user, system = (number(phase[key], f"{name} {stage} {key}") for key in ("wall_s", "user_s", "system_s"))
        check(wall > 0 and user + system <= wall + 0.05, f"{name} {stage} exceeds single-worker wall time")
    wall = sum(stage["wall_s"] for stage in stages.values())
    user = sum(stage["user_s"] for stage in stages.values())
    system = sum(stage["system_s"] for stage in stages.values())
    return {"wall_s": wall, "user_s": user, "system_s": system, "worker_cpu_s": user + system}


def validate_provenance(receipt, protocol, pins, software, allocation, protocol_hash):
    check(receipt["schema"] == "isaforge-pace-cpu-sha256-measurement-v1", "Wrong receipt schema")
    check(receipt["status"] == "completed", f"Measurement incomplete: {receipt['status']}")
    check(
        receipt["program"] == protocol["program"] == PROGRAM
        and receipt["cap"] == protocol["integrated_lut4_cap"] == CAP
        and receipt["constraint_mhz"] == protocol["constraint_MHz"] == 12
        and receipt["seeds"] == [str(seed) for seed in protocol["routing_seeds"]] == list(SEEDS),
        "Program, cap, constraint or routing seeds differ from the frozen protocol",
    )
    budget = protocol["native_budget"]
    check(
        receipt["protocol_sha256"] == allocation["input_sha256"][PROTOCOL_INPUT] == protocol_hash,
        "Protocol identity differs from the frozen inputs",
    )
    check(
        receipt["allocation"] == budget["allocation_id"] == allocation["slurm"]["JobIDRaw"]
        and receipt["host"] == allocation["host"] and allocation["gpu_tres_granted"] == 0,
        "Wrong PACE CPU allocation or host",
    )
    affinity = receipt["cpu_affinity"]
    check(
        len(affinity) == 1 and type(affinity[0]) is int and affinity[0] in allocation["driver_affinity_allowed_cpus"]
        and receipt["max_native_workers"] == budget["native_measurement_workers"] == 1
        and receipt["additional_queue_seconds"] == 0,
        "Measurement was not one worker in the existing allocation",
    )
    tool_keys = {
        "bin/yosys": "yosys",
        "bin/nextpnr-ice40": "nextpnr-ice40",
        **{f"libexec/{tool}": f"oss-cad-suite/libexec/{tool}" for tool in ("yosys", "yosys-abc", "nextpnr-ice40", "verilator_bin")},
        **{f"riscv-none-elf-{tool}": f"riscv-none-elf-{tool}" for tool in ("objcopy", "objdump", "nm")},
        **{rel: f"xpack-riscv-none-elf-gcc-15.2.0-1/{rel}" for rel in (
            "bin/riscv-none-elf-gcc", "libexec/gcc/riscv-none-elf/15.2.0/cc1",
        )},
    }
    for entry, key in tool_keys.items():
        check(receipt["tool_sha256"][entry] == pins[key]["sha256"], f"Tool hash mismatch: {entry}")
    for tool in ("gcc", "g++", "python3"):
        check(receipt["host_tools"][tool]["sha256"] == pins[tool]["sha256"], f"Host tool hash mismatch: {tool}")
    sources = receipt["source_sha256"]
    for path in ("Makefile", "hw/hw.mk", "hw/engine/engine.mk", "hw/engine/units.py",
                 "hw/engine/rewrite.py", "hw/engine/report.py", "hw/rtl/picorv32.v",
                 "hw/rtl/core_top.v", "hw/sim/core_sim.cpp", "hw/synth/core_top.pcf",
                 "hw/synth/ice40.ys", "hw/sw/startup.S", "hw/isaforge/rtl.py",
                 "src/spike-setup/memory-layout.ld"):
        frozen_blob = subprocess.check_output(
            ["git", "cat-file", "blob", f"{protocol['source_commit']}:{path}"], cwd=ROOT,
        )
        check(sources[path] == hashlib.sha256(frozen_blob).hexdigest(), f"Measured source differs from frozen commit: {path}")
    check(sources["hw/synth/core_top.pcf"] == protocol["pcf_sha256"], "Measured PCF differs from frozen protocol")
    inputs = receipt["input_sha256"]
    check(inputs["stock_bin"] == protocol["stock_flat_image_sha256"] == software["stock_binary_sha256"],
          "Stock flat image differs from frozen protocol")
    check(re.fullmatch(r"[a-f0-9]{64}", inputs["stock_elf"]), "Missing stock ELF identity")
    check(inputs["finder"] == software["finder_sha256"], "Finder evidence differs from setup")


def stage_targets(name, build=None, microtests=()):
    stock_dir = "generated/hw"
    directory = stock_dir if build is None else f"{stock_dir}/engine/{build}"
    stages = (
        {"simulate": [f"{directory}/runs/{PROGRAM}.json"]} if name == "stock" else {
            "manifest": [f"{directory}/manifest.json"],
            "rewrite": [f"{directory}/programs/{PROGRAM}-marked.bin"],
            "simulate": [f"{directory}/runs/{mode}/{PROGRAM}.json" for mode in ("stock", "fused")],
            "microtests": [f"{directory}/runs/micro/{test}.json" for test in microtests],
        }
    )
    stages["map"] = [f"{directory}/synth/core_top.json"]
    stages.update({f"route_seed{seed}": [f"{directory}/route/seed{seed}/report.json"] for seed in SEEDS})
    if name != "stock":
        stages["critical_paths"] = [f"{directory}/critical_paths.csv"]
        stages["verify"] = [f"{directory}/results.json"]
    return stages


def validate_stages(core, name, expected, budget):
    stages = core["stages"]
    check(set(stages) == set(expected), f"{name} stage names differ from frozen successful targets")
    for stage, targets in expected.items():
        phase = stages[stage]
        check(
            sorted(phase["targets"]) == sorted(targets)
            and re.fullmatch(r"[a-f0-9]{64}", phase["log_sha256"]),
            f"{name} {stage} does not identify the expected make targets and log",
        )
        check(phase["wall_s"] <= budget["stage_timeout_seconds"] + 3.1, f"{name} {stage} exceeded timeout")
    return stage_totals(stages, name)


def validate(receipt, protocol, pins, software, allocation, sigma, archive, protocol_hash=None):
    if protocol_hash is None:
        protocol_hash = hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()
    validate_provenance(receipt, protocol, pins, software, allocation, protocol_hash)
    cores = receipt["cores"]
    check(set(cores) == {"stock", "incumbent", "sum1"}, "Expected exactly one attempt per core")
    stock = cores["stock"]
    check(stock["status"] == "verified" and set(stock["runs"]) == {"stock"}, "Missing verified stock")
    run = stock["runs"]["stock"]
    verify_run(run, "stock simulation")
    check(run == sigma["stock_observation"], "Stock counters differ from verified discovery")
    check(
        run["window_cycles"] == protocol["expected_stock_cycles"]
        and run["instret"] == protocol["expected_stock_instret"],
        "Stock counters differ from frozen protocol",
    )
    validate_clocks(stock, "stock")
    budget = protocol["native_budget"]
    timing = {"stock": validate_stages(stock, "stock", stage_targets("stock"), budget)}
    candidates = frozen_candidates(sigma, archive)
    derived = {}
    for name, policy in zip(("incumbent", "sum1"), protocol["policies"]):
        core, expected = cores[name], candidates[name]
        check(
            (core["formula"], core["size"], core["build"]) == (policy["formula"], policy["size"], policy["build"])
            and (core["formula"], core["size"]) == (expected["formula"], expected["size"]),
            f"{name} request differs from the frozen singleton",
        )
        images = core["flat_image_sha256"]
        setup_hashes = software["variants"][name]["files_sha256"]
        check(
            images["marked"] == protocol["stock_flat_image_sha256"] == setup_hashes["marked.bin"]
            and images["fused"] == setup_hashes["fused.bin"] and images["fused"] != images["marked"],
            f"{name} marked or fused image does not have the expected identity",
        )
        check(core["lut_delta"] == core["luts"] - stock["luts"], f"{name} LUT delta differs")
        targets = stage_targets(name, core["build"], archive["microtest"]["runs"])
        if core["status"] == "over_cap":
            verify_run(core["runs"]["fused"], f"{name} over-cap fused simulation")
            check(
                core["runs"]["stock"] == run and core["lut_delta"] > CAP
                and run["instret"] - core["runs"]["fused"]["instret"] == expected["instret_saved"],
                f"{name} invalid budget rejection",
            )
            targets = {k: v for k, v in targets.items() if not k.startswith("route_") and k not in {"critical_paths", "verify"}}
            derived[name] = {"build": core["build"], "lut_delta": core["lut_delta"], "cap_feasible": False}
        else:
            check(core["status"] == "verified" and core["lut_delta"] <= CAP, f"{name} missing verified under-cap result")
            derived[name] = validate_candidate(name, core, stock, expected, archive["microtest"])
        timing[name] = validate_stages(core, name, targets, budget)
    total = {key: sum(row[key] for row in timing.values()) for key in timing["stock"]}
    elapsed = number(receipt["measurement_elapsed_s"], "native measurement elapsed time")
    check(
        total["wall_s"] <= elapsed <= budget["measurement_total_timeout_seconds"] + 3.1,
        "Native stage wall time and elapsed total do not reconcile within timeout",
    )
    expected_total = {key: value for key, value in total.items() if key != "worker_cpu_s"}
    expected_total["cpu_s"] = total["worker_cpu_s"]
    check(
        all(isclose(receipt["stage_totals"][key], value, rel_tol=0, abs_tol=1e-8) for key, value in expected_total.items()),
        "Recorded native time differs from summed stage time",
    )
    incumbent = derived["incumbent"].get("timing_adjusted_speedup", 1)
    sum1 = derived["sum1"].get("timing_adjusted_speedup", 1)
    winner = "sum1" if sum1 > max(1, incumbent) else "incumbent" if incumbent > 1 else "stock"
    return {
        "status": "verified", "winner": winner, "cores": derived, "native_stages": timing, "native_total": total,
        "measurement_elapsed_s": elapsed, "between_stage_wall_s": elapsed - total["wall_s"],
        "stock": {"cycles": run["window_cycles"], "instret": run["instret"], "luts": stock["luts"], "median_mhz": stock["median_mhz"]},
    }


def validate_evidence(path, receipt):
    inputs = receipt["input_sha256"]
    expected = {
        f"work/generated/hw/programs/{PROGRAM}.bin": (inputs["stock_bin"], "hash", None),
        f"work/generated/hw/programs/{PROGRAM}.elf": (inputs["stock_elf"], "hash", None),
        f"work/generated/hw/engine/finder/{PROGRAM}.json": (inputs["finder"], "hash", None),
    }
    for source in ("hw/synth/core_top.pcf", "hw/synth/ice40.ys"):
        expected[f"work/{source}"] = (receipt["source_sha256"][source], "hash", None)
    archive_microtests = read_json(ARCHIVE)["microtest"]["runs"]
    for name, core in receipt["cores"].items():
        for stage, phase in core["stages"].items():
            expected[f"logs/{name}-{stage}.log"] = (phase["log_sha256"], "log", (name, stage))
        directory = "work/generated/hw"
        if name != "stock":
            directory += f"/engine/{core['build']}"
        expected[f"{directory}/synth/core_top.json"] = (core["mapped_netlist_sha256"], "netlist", core["luts"])
        for seed, digest in core.get("seed_report_sha256", {}).items():
            key = f"{directory}/route/seed{seed}/report.json"
            expected[key] = (digest, "clock", core["seed_mhz"][seed])
        if name != "stock":
            expected[f"{directory}/manifest.json"] = (core["manifest_sha256"], "manifest", core["build"])
            expected[f"{directory}/engine.ys"] = (None, "engine_config", None)
            for mode, digest in core["flat_image_sha256"].items():
                expected[f"{directory}/programs/{PROGRAM}-{mode}.bin"] = (digest, "hash", None)
            for test, spec in archive_microtests.items():
                expected[f"{directory}/runs/micro/{test}.json"] = (None, "micro", spec["expect"])
            if "report" in core:
                expected[f"{directory}/results.json"] = (None, "json", core["report"])
        for mode, run in core["runs"].items():
            run_path = f"{directory}/runs/" + (f"{mode}/" if name != "stock" else "")
            expected[f"{run_path}{PROGRAM}.json"] = (None, "json", run)
    with tarfile.open(path, "r|*") as archive:
        for member in archive:
            name = member.name
            if name not in expected:
                continue
            check(member.isfile(), f"Evidence is not a regular file: {name}")
            digest, kind, wanted = expected.pop(name)
            with archive.extractfile(member) as stream:
                content = stream.read()
            if digest is not None:
                check(hashlib.sha256(content).hexdigest() == digest, f"Evidence hash differs: {name}")
            if kind == "json":
                check(json.loads(content) == wanted, f"Evidence content differs from receipt: {name}")
            if kind == "log":
                core, stage = wanted
                if stage.startswith("route_seed"):
                    seed = stage.removeprefix("route_seed")
                    check(
                        b"nextpnr-ice40 --hx8k --package ct256" in content
                        and b"--pcf hw/synth/core_top.pcf" in content
                        and f"--freq 12 --seed {seed} --threads 1".encode() in content,
                        f"Route command differs from frozen protocol: {name}",
                    )
                if stage == "simulate":
                    check(
                        b"verilator --cc --exe --build -j 1" in content
                        and (b"-GFUSED=2" in content) == (core != "stock"),
                        f"Simulation command differs from frozen protocol: {name}",
                    )
            if kind == "clock":
                clocks = json.loads(content)["fmax"].values()
                check(bool(clocks), f"Missing clocks in nextpnr report: {name}")
                check(all(c["constraint"] == receipt["constraint_mhz"] for c in clocks), f"Route constraint differs: {name}")
                check(min(c["achieved"] for c in clocks) == wanted, f"Measured clock differs: {name}")
            if kind == "netlist":
                modules = json.loads(content)["modules"]
                count = sum(cell["type"] == "SB_LUT4" for module in modules.values()
                            if not module.get("attributes", {}).get("blackbox")
                            for cell in module.get("cells", {}).values())
                check(count == wanted, f"Mapped LUT4 count differs: {name}")
            if kind == "manifest":
                check(json.loads(content)["id"] == wanted, f"Build ID differs: {name}")
            if kind == "engine_config":
                check(b"chparam -set FUSED 2 core_top\n" in content, f"Synthesis FUSED mode differs: {name}")
            if kind == "micro":
                run = json.loads(content)
                if wanted == "pass":
                    check(run["error"] is None and run["exit_word"] == 1, f"Raw micro-test failed: {name}")
                else:
                    check(run["error"] == "processor trap", f"Raw micro-test failed: {name}")
    check(not expected, f"Missing raw evidence: {', '.join(expected)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, nargs="?", default=MEASUREMENT)
    parser.add_argument("--evidence", type=Path, help="Override the raw-evidence.tar.xz beside the receipt")
    parser.add_argument("--protocol", type=Path, default=PROTOCOL)
    parser.add_argument("--allocation-manifest", type=Path, default=ALLOCATION)
    parser.add_argument("--software", type=Path, default=SOFTWARE)
    args = parser.parse_args()
    try:
        protocol, allocation, protocol_hash = load_run_inputs(args.protocol, args.allocation_manifest)
        receipt = read_json(args.receipt)
        manifest_hash = receipt.get("allocation_manifest_sha256")
        supplied_hash = hashlib.sha256(args.allocation_manifest.read_bytes()).hexdigest()
        if supplied_hash != hashlib.sha256(ALLOCATION.read_bytes()).hexdigest() or manifest_hash is not None:
            check(manifest_hash == supplied_hash,
                  "Measurement receipt names a different allocation manifest")
        software = read_json(args.software)
        check(software == read_json(SOFTWARE), "Replica software setup differs from the pinned setup")
        result = validate(
            receipt, protocol, read_json(PINNED)["tools"],
            software, allocation, read_json(SIGMA), read_json(ARCHIVE), protocol_hash,
        )
        evidence = args.evidence or args.receipt.with_name("raw-evidence.tar.xz")
        validate_evidence(evidence, receipt)
    except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.exit(1, f"SHA-256 receipt validation failed: {error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
