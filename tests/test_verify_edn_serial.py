"""Exercise the offline verifier with synthetic native evidence."""

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
import prepare_edn_serial
import verify_edn_serial as audit


def write(path, data):
    path.write_text(json.dumps(data) + "\n")
    return audit.digest(path)


def evidence(directory, delta=250, candidate_clock=38.135, candidate_cycles=33_000_000):
    manifest, files = prepare_edn_serial.prepare()
    for name, data in files.items():
        (directory / name).write_bytes(data)
    pins = audit.read(audit.RESULTS / "setup/tools.json")["executables"]
    manifest_path = directory / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    receipt = {
        "schema": audit.SCHEMA,
        "source_commit": audit.SOURCE,
        "manifest_sha256": audit.digest(manifest_path),
        "source_sha256": {**manifest["cpu_and_constraints_sha256"], "hw/sim/core_sim.cpp": audit.SIM_SOURCE_SHA256},
        "tool_sha256": {**{name: pins[name]["sha256"] for name in audit.PINNED_TOOLS},
                        **audit.SUPPLEMENTAL_TOOL_PINS},
        "status": "over_cap" if delta > 250 else "complete",
        "candidate_builds_spent": 1,
        "cores": {},
    }
    (directory / "logs").mkdir()

    def stage(core, role, name, command, run=None):
        path = directory / "logs" / f"{role}-{name}.log"
        if run is None:
            path.write_text(f"{role} {name} fixture\n")
        else:
            write(path, run)
        core["stages"][name] = {"status": "complete", "exit": 0, "log_sha256": audit.digest(path), "command": command}

    for role in ("stock", "candidate"):
        stock = role == "stock"
        luts = 1000 if stock else 1000 + delta
        run = {
            "error": None, "exit_word": 1, "instret": manifest["stock_instret"],
            "window_cycles": manifest["stock_program_cycles"] if stock else candidate_cycles,
            "total_cycles": 42_000_000,
        }
        core = receipt["cores"][role] = {
            "status": "over_cap" if not stock and delta > 250 else "verified",
            "stages": {}, "run": run, "luts": luts, "lut_delta": 0 if stock else delta,
            "report_sha256": {}, "seed_mhz": {},
        }
        inputs = ["hw/rtl/picorv32.v", "hw/rtl/core_top.v"]
        if not stock:
            inputs += ["pcpi_engine.v", "signed_mul16.v"]
        fused = manifest[f"{role}_fused"]
        sim_rtl = inputs if stock else [*inputs, "/tools/share/yosys/ice40/cells_sim.v"]
        stage(core, role, "simulator", [
            "/tools/verilator", "--cc", "--exe", "--build", "-j", "1", "--threads", "1", "-O3", "-Wno-fatal",
            "--top-module", "core_top", f"-GFUSED={fused}", "-CFLAGS", "-std=c++17", "--Mdir", f"build-{role}",
            *sim_rtl, "/work/hw/sim/core_sim.cpp", "-o", "Vcore_top",
        ])
        sim_args = [*(manifest["symbols"][name] for name in audit.MARKERS), "100000000"]
        stage(core, role, "firmware", [f"build-{role}/Vcore_top", audit.IMAGES[role], *sim_args], run)
        if not stock:
            control = core["stock_control"] = receipt["cores"]["stock"]["run"].copy()
            stage(core, role, "stock_control", ["build-candidate/Vcore_top", "stock.bin", *sim_args], control)
        map_path = directory / f"map-{role}.ys"
        script = ["# Same synthesis as the ML branch's whole-core runs: synth_ice40 defaults, no DSP.",
                  "read_verilog " + " ".join(inputs)]
        if not stock:
            script.append("chparam -set FUSED 2 core_top")
        script += ["synth_ice40 -top core_top", "check -assert", f"write_json {role}-netlist.json", "stat"]
        map_path.write_text("\n".join(script) + "\n")
        stage(core, role, "map", ["/tools/yosys", "-s", map_path.name])
        netlist = directory / f"{role}-netlist.json"
        core["mapped_netlist_sha256"] = write(netlist, {
            "modules": {"core_top": {"cells": {str(n): {"type": "SB_LUT4"} for n in range(luts)}}},
        })
        base = 39.698 if stock else candidate_clock
        for seed in range(1, 11):
            report = directory / f"{role}-seed{seed}.json"
            clock = base + seed / 100
            core["report_sha256"][str(seed)] = write(report, {
                "fmax": {"main": {"achieved": clock, "constraint": 12}},
                "utilization": {},
            })
            core["seed_mhz"][str(seed)] = clock
            stage(core, role, f"route_{seed}", [
                "/tools/nextpnr-ice40", "--hx8k", "--package", "ct256", "--json", str(netlist),
                "--pcf", "hw/synth/core_top.pcf", "--freq", "12", "--seed", str(seed), "--threads", "1",
                "--report", str(report),
            ])
        # The central values are seeds 5 and 6.
        core["median_mhz"] = (core["seed_mhz"]["5"] + core["seed_mhz"]["6"]) / 2

    stock, candidate = (receipt["cores"][role] for role in ("stock", "candidate"))
    a = stock["run"]["window_cycles"] / candidate_cycles
    b = a * min(1, candidate["median_mhz"] / stock["median_mhz"])
    c = round(a * min(1, candidate["median_mhz"] / round(stock["median_mhz"], 2)), 4)
    candidate["scores"] = {"cycle_only": a, "timing_adjusted": b, "rounded_stock_convention": c}
    receipt["best_feasible"] = 1.0 if delta > 250 else max(1.0, b)
    receipt["winner"] = "candidate" if receipt["best_feasible"] > 1 else "stock"
    write(directory / "receipt.json", receipt)
    return receipt


@pytest.mark.parametrize("delta, mhz, status, winner", [
    (250, 38.135, "complete", "candidate"),
    (250, 36.000, "complete", "stock"),
    (251, 60.000, "over_cap", "stock"),
    (250, 60.000, "complete", "candidate"),
])
def test_raw_decision(tmp_path, delta, mhz, status, winner):
    receipt = evidence(tmp_path, delta, mhz)
    result = audit.verify(tmp_path)
    assert result["status"] == status, result
    assert result["winner"] == winner
    assert result["best_feasible"] == receipt["best_feasible"]
    assert result["lut_delta"] == delta
    score = result["candidate_scores"]["timing_adjusted"]
    assert score != result["candidate_scores"]["rounded_stock_convention"]
    if mhz > 50:
        assert score == result["candidate_scores"]["cycle_only"]


@pytest.mark.parametrize("fault", [
    "missing_seed", "failed_stage", "bad_instret", "bad_exit", "changed_stock_control", "tampered_firmware",
    "mismatched_seed", "mismatched_constraint", "extra_clock", "wrong_fused", "wrong_score", "wrong_delta", "incomplete",
])
def test_evidence_fails_closed(tmp_path, fault):
    receipt = evidence(tmp_path)
    core = receipt["cores"]["candidate"]
    if fault == "missing_seed":
        (tmp_path / "candidate-seed10.json").unlink()
    elif fault == "failed_stage":
        core["stages"]["route_10"]["exit"] = 124
    elif fault in ("bad_instret", "bad_exit", "changed_stock_control"):
        name = "stock_control" if fault == "changed_stock_control" else "firmware"
        measured = core["stock_control" if name == "stock_control" else "run"]
        if fault == "bad_instret":
            measured["instret"] -= 1
        elif fault == "bad_exit":
            measured["exit_word"] = 3
        else:
            measured["total_cycles"] += 1
        core["stages"][name]["log_sha256"] = write(tmp_path / "logs" / f"candidate-{name}.log", measured)
    elif fault == "tampered_firmware":
        (tmp_path / "edn-signed16.bin").write_bytes(b"wrong firmware")
    elif fault == "mismatched_seed":
        command = core["stages"]["route_10"]["command"]
        command[command.index("--seed") + 1] = "9"
    elif fault in ("mismatched_constraint", "extra_clock"):
        path = tmp_path / "candidate-seed10.json"
        report = audit.read(path)
        if fault == "mismatched_constraint":
            report["fmax"]["main"]["constraint"] = 18
        else:
            report["fmax"]["other"] = {"achieved": 90, "constraint": 12}
        core["report_sha256"]["10"] = write(path, report)
    elif fault == "wrong_fused":
        command = core["stages"]["simulator"]["command"]
        command[command.index("-GFUSED=2")] = "-GFUSED=0"
    elif fault == "wrong_score":
        core["scores"]["timing_adjusted"] = round(core["scores"]["timing_adjusted"], 4)
    elif fault == "wrong_delta":
        core["lut_delta"] -= 1
    else:
        receipt["status"] = "inconclusive"
    write(tmp_path / "receipt.json", receipt)
    result = audit.verify(tmp_path)
    assert result["status"] == "inconclusive", result
    assert result["winner"] == "stock"
    assert result["best_feasible"] == 1


@pytest.mark.parametrize("name", audit.SUPPLEMENTAL_TOOL_PINS)
def test_tampered_supplemental_tool_receipt_fails_closed(tmp_path, name):
    receipt = evidence(tmp_path)
    receipt["tool_sha256"][name] = "0" * 64
    write(tmp_path / "receipt.json", receipt)
    result = audit.verify(tmp_path)
    assert result["status"] == "inconclusive"
    assert name in result["reason"]


def test_driver_receipt_verifies_without_native_execution(tmp_path, monkeypatch):
    import time

    import measure_edn_serial as driver

    fresh = tmp_path / "driver-evidence"
    fresh.mkdir()
    (fresh / "logs").mkdir()
    work = tmp_path / "work"
    work.mkdir()
    receipt = {"schema": audit.SCHEMA, "source_commit": audit.SOURCE, "cores": {},
               "candidate_builds_spent": 0, "winner": "stock", "best_feasible": 1.0}
    manifest, files, _ = driver.preflight(None, work, receipt)
    pins = audit.read(audit.RESULTS / "setup/tools.json")["executables"]
    receipt["tool_sha256"] = {**{key: pins[key]["sha256"] for key in audit.PINNED_TOOLS},
                              **audit.SUPPLEMENTAL_TOOL_PINS}
    for name, data in files.items():
        (fresh / name).write_bytes(data)
    tools = {name: tmp_path / name for name in (
        "gcc", "g++", "make", "yosys", "nextpnr-ice40", "oss-cad-suite/bin/verilator",
        "oss-cad-suite/share/yosys/ice40/cells_sim.v",
    )}

    def fake_native(command, work, env, limit, log):
        tool = Path(command[0]).name
        if tool == "verilator":
            output = work / command[command.index("--Mdir") + 1] / "Vcore_top"
            output.parent.mkdir()
            output.write_bytes(b"simulator")
        elif tool == "Vcore_top":
            cycles = manifest["stock_program_cycles"] if command[1] == "stock.bin" else 29_000_000
            run = dict(error=None, exit_word=1, instret=manifest["stock_instret"],
                       window_cycles=cycles, total_cycles=cycles + 100_000)
            log.write(json.dumps(run).encode())
        elif tool == "yosys":
            role = Path(command[-1]).stem.removeprefix("map-")
            cells = {"lut": {"type": "SB_LUT4"}}
            write(work / f"{role}-netlist.json", {"modules": {"core_top": {"cells": cells}}})
        else:
            assert tool == "nextpnr-ice40"
            seed = int(command[command.index("--seed") + 1])
            write(Path(command[-1]), {"fmax": {"clk": {"constraint": 12, "achieved": 40 + seed}}, "utilization": {}})
        return 0

    monkeypatch.setattr(driver, "run_stage", fake_native)
    driver.execute(tmp_path, fresh, work, manifest, tools, receipt, time.monotonic())
    write(fresh / "receipt.json", receipt)
    result = audit.verify(fresh)
    assert result["status"] == "complete", result
    assert result["winner"] == "candidate"
