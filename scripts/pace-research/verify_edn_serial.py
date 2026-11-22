"""Audit an EDN integrated comparison's archived evidence without running native tools."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from measure_crc32_joint import MARKERS, RESULTS, check, clock_score, countLuts, readFmax
from measure_edn_serial import SUPPLEMENTAL_TOOL_PINS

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


def verify_core(evidence, manifest, role, core):
    seeds = manifest["route_seeds"]
    stages = core["stages"]
    expected_stages = {"simulator", "firmware", "map", *(f"route_{n}" for n in seeds)}
    if role == "candidate":
        expected_stages.add("stock_control")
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

    stock_cycles = manifest["stock_program_cycles"]
    run = simulation("firmware", IMAGES[role], stock_cycles if role == "stock" else None)
    control = simulation("stock_control", IMAGES["stock"], stock_cycles) if role == "candidate" else None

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
    return {"run": run, "stock_control": control, "luts": luts, "seed_mhz": seed_mhz, "median_mhz": median_mhz}


def verify_complete(evidence):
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
            "stock": stock, "candidate": candidate, "candidate_scores": scores}


def verify(evidence):
    try:
        return verify_complete(evidence)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as exc:
        return {"status": "inconclusive", "winner": "stock", "best_feasible": 1.0, "reason": str(exc)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    result = verify(args.evidence)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(1 if result["status"] == "inconclusive" else 0)
