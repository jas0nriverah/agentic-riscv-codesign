"""Exercise the offline verifier with synthetic native evidence."""

import json
import lzma
from pathlib import Path
import shutil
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


@pytest.mark.parametrize("scenario", ["legacy", "retained", "altered_before_copy", "incomplete"])
def test_optional_simulator_retention(tmp_path, monkeypatch, scenario):
    import measure_edn_serial as driver

    source = tmp_path / "fixture"
    source.mkdir()
    measured = evidence(source)

    def preflight(*args, **kwargs):
        return {}, {}, {}

    def execute(cad, output, work, manifest, tools, receipt, started):
        receipt.update(measured)
        shutil.copytree(source, output, dirs_exist_ok=True)
        for role in driver.ROLES:
            simulator = work / f"build-{role}" / "Vcore_top"
            simulator.parent.mkdir()
            simulator.write_bytes(f"{role} simulator".encode())
            receipt["cores"][role]["simulator_sha256"] = driver.digest(simulator)
        if scenario == "altered_before_copy":
            simulator.write_bytes(b"changed after measurement")
        if scenario == "incomplete":
            raise TimeoutError("measurement stopped")

    monkeypatch.setattr(driver, "preflight", preflight)
    monkeypatch.setattr(driver, "execute", execute)
    monkeypatch.setattr(driver.signal, "signal", lambda *_: None)
    output = tmp_path / "durable"
    flags = [] if scenario == "legacy" else ["--retain-simulators"]
    monkeypatch.setattr(sys, "argv", ["measure_edn_serial.py", "measure", "--cad", str(tmp_path),
                                     "--output", str(output), *flags])
    failed = scenario in ("altered_before_copy", "incomplete")
    assert driver.main() == int(failed)
    receipt = audit.read(output / "receipt.json")
    result = audit.verify(output)
    if failed:
        assert receipt["status"] == result["status"] == "inconclusive"
        assert receipt["retained_simulators"] == {}
        assert receipt["candidate_builds_spent"] == 1
        assert not (output / driver.SIMULATOR_DIR).exists()
    elif scenario == "legacy":
        assert result["status"] == "complete"
        assert "retained_simulators" not in result and "retained_simulators" not in receipt
        assert not (output / driver.SIMULATOR_DIR).exists()
    else:
        assert result["status"] == "complete"
        assert set(result["retained_simulators"]) == set(driver.ROLES)
        for role, artifact in result["retained_simulators"].items():
            binary = output / artifact["path"]
            assert binary.read_bytes() == f"{role} simulator".encode()
            assert artifact["bytes"] == binary.stat().st_size
            assert artifact["sha256"] == receipt["cores"][role]["simulator_sha256"]
        candidate = output / result["retained_simulators"]["candidate"]["path"]
        candidate.write_bytes(b"x" * candidate.stat().st_size)
        result = audit.verify(output)
        assert result["status"] == "inconclusive"
        assert "Hash mismatch for candidate-Vcore_top" in result["reason"]


@pytest.mark.parametrize("scenario", [
    "edn_only", "dual", "fir_faster", "matmult_trap", "matmult_native_error", "edn_trap",
    "wrong_marker", "forged_matmult_score", "missing_route", "fir_only", "three", "fir_trap",
    "four_together", "tampered_four", "typed_together",
])
def test_driver_receipt_verifies_without_native_execution(tmp_path, monkeypatch, scenario):
    import time

    import measure_edn_serial as driver

    fresh = tmp_path / "driver-evidence"
    fresh.mkdir()
    (fresh / "logs").mkdir()
    work = tmp_path / "work"
    work.mkdir()
    receipt = {"schema": audit.SCHEMA, "source_commit": audit.SOURCE, "cores": {},
               "candidate_builds_spent": 0, "winner": "stock", "best_feasible": 1.0}
    has_typed = scenario == "typed_together"
    has_four = scenario in ("four_together", "tampered_four") or has_typed
    four_image = None
    if has_four:
        four_image = tmp_path / "four.bin"
        archive = audit.RESULTS / "software/matmult-four-column.pico.bin.xz"
        four_image.write_bytes(lzma.decompress(archive.read_bytes()))
    typed_image = None
    if has_typed:
        typed_image = tmp_path / "typed.bin"
        archive = audit.RESULTS / "software/matmult-four-column-typed.pico.bin.xz"
        typed_image.write_bytes(lzma.decompress(archive.read_bytes()))
    manifest, files, _ = driver.preflight(None, work, receipt, matmult_four_column=four_image,
                                          matmult_four_column_typed=typed_image)
    has_matmult = scenario not in ("edn_only", "fir_only")
    has_fir = scenario in ("fir_only", "three", "fir_trap") or has_four
    software = audit.RESULTS / "software"
    if scenario != "edn_only":
        receipt.setdefault("workloads", {"edn": {"status": "inconclusive", "winner": "stock", "best_feasible": 1.0}})
        fir_software = audit.read(software / "edn-fir-unroll.json")
        edn_stock_cpu = fir_software["variants"]["stock"]["stock_cpu"]
    if has_matmult:
        # Supply reproducible test blobs with the same two instructions and layout.
        spec = audit.read(driver.MATMULT_SPEC)
        blocked = audit.read(software / "matmult-two-column.json")["rows"]["blocked"]
        spike = audit.read(software / "matmult-serial-spike.json")
        stock = bytearray(spec["firmware_bytes"])
        candidate = stock.copy()
        for site in spike["sites"]:
            offset = int(site["pc"], 16) - 0x80000000
            stock[offset:offset + 4] = int(site["old_word"], 16).to_bytes(4, "little")
            candidate[offset:offset + 4] = int(site["new_word"], 16).to_bytes(4, "little")
        hashes = {}
        for name, blob, field in ((audit.MATMULT_STOCK, stock, "stock_image_sha256"),
                                  (audit.MATMULT_CUSTOM, candidate, "candidate_image_sha256")):
            (work / name).write_bytes(blob)
            files[name] = blob
            hashes[name] = spec[field] = audit.digest(work / name)
        spec_path = work / audit.MATMULT_SPEC
        spec_sha = write(spec_path, spec)
        files[audit.MATMULT_SPEC] = spec_path.read_bytes()
        monkeypatch.setattr(audit, "MATMULT_SPEC_SHA256", spec_sha)
        receipt["workloads"]["matmult-int"] = {
            "status": "inconclusive", "winner": "stock", "best_feasible": 1.0, "runs": {},
            "spec_sha256": spec_sha, "symbols": spec["symbols"], "stock_cpu": blocked["stock_cpu"],
            "files_sha256": hashes, "sites": spike["sites"],
            "functional_output_sha256": spike["common_output_matrices_sha256"],
        }
    if has_fir:
        fir = fir_software["variants"]["unrolled"]
        spike = audit.read(software / "edn-fir-serial-spike.json")
        hashes = {audit.FIR_STOCK: fir["pico_flat_sha256"], audit.FIR_STOCK_ELF: fir["elf_sha256"],
                  audit.FIR_CUSTOM: spike["provenance"]["patched_pico_flat_sha256"],
                  audit.FIR_CUSTOM_ELF: spike["provenance"]["patched_elf_sha256"]}
        stock, candidate = (bytearray(fir["pico_flat_bytes"]) for _ in range(2))
        for site in spike["sites"]:
            offset = int(site["pc"], 16) - 0x80000000
            stock[offset:offset + 4] = int(site["mul_word"], 16).to_bytes(4, "little")
            candidate[offset:offset + 4] = int(site["custom_word"], 16).to_bytes(4, "little")
        fir_files = {audit.FIR_STOCK: stock, audit.FIR_CUSTOM: candidate,
                     audit.FIR_STOCK_ELF: b"test stock ELF", audit.FIR_CUSTOM_ELF: b"test custom ELF"}
        files.update(fir_files)
        require_hash = audit.require_hash

        def check_test_assets(path, expected):
            if path.name in fir_files:
                assert hashes[path.name] == expected
                assert path.read_bytes() == fir_files[path.name]
            else:
                require_hash(path, expected)

        monkeypatch.setattr(audit, "require_hash", check_test_assets)
        receipt["workloads"]["edn-fir-unrolled"] = {
            "status": "inconclusive", "winner": "stock", "best_feasible": 1.0, "runs": {},
            "symbols": fir["symbols"], "stock_cpu": fir["stock_cpu"], "files_sha256": hashes,
            "software_receipt_sha256": audit.FIR_RECEIPT_SHA256, "spike_receipt_sha256": audit.FIR_SPIKE_SHA256,
            "readelf_sha256": fir_software["tool_sha256"]["readelf"], "sites": spike["sites"],
        }
    pins = audit.read(audit.RESULTS / "setup/tools.json")["executables"]
    receipt["tool_sha256"] = {**{key: pins[key]["sha256"] for key in audit.PINNED_TOOLS},
                              **audit.SUPPLEMENTAL_TOOL_PINS}
    for name, data in files.items():
        (fresh / name).write_bytes(data)
    tools = {name: tmp_path / name for name in (
        "gcc", "g++", "make", "yosys", "nextpnr-ice40", "oss-cad-suite/bin/verilator",
        "oss-cad-suite/share/yosys/ice40/cells_sim.v",
    )}

    commands = []

    def fake_native(command, work, env, limit, log):
        tool = Path(command[0]).name
        commands.append(tool)
        if tool == "verilator":
            output = work / command[command.index("--Mdir") + 1] / "Vcore_top"
            output.parent.mkdir()
            output.write_bytes(b"simulator")
        elif tool == "Vcore_top":
            image = command[1]
            if image in (audit.MATMULT_STOCK, audit.MATMULT_CUSTOM):
                run = receipt["workloads"]["matmult-int"]["stock_cpu"].copy()
                if image == audit.MATMULT_CUSTOM:
                    run.update(window_cycles=15_500_000, total_cycles=16_000_000)
                    if scenario == "matmult_trap":
                        run.update(error="processor trap", exit_word=0)
                    if scenario == "matmult_native_error":
                        log.write(b"simulator failed")
                        return 7
            elif image in driver.ADDITIONAL_RUNS[driver.TYPED_PROGRAM][1:4:2]:
                run = receipt["workloads"][driver.TYPED_PROGRAM]["stock_cpu"].copy()
                if image == driver.ADDITIONAL_RUNS[driver.TYPED_PROGRAM][3]:
                    run.update(window_cycles=14_010_000, total_cycles=14_610_000)
            elif image in (driver.FOUR_STOCK, driver.FOUR_CUSTOM):
                run = receipt["workloads"][driver.FOUR_PROGRAM]["stock_cpu"].copy()
                if image == driver.FOUR_CUSTOM:
                    run.update(window_cycles=14_000_000, total_cycles=14_600_000)
            elif image in (audit.FIR_STOCK, audit.FIR_CUSTOM):
                run = receipt["workloads"]["edn-fir-unrolled"]["stock_cpu"].copy()
                if image == audit.FIR_CUSTOM:
                    run.update(window_cycles=22_500_000, total_cycles=23_000_000)
                    if scenario == "fir_trap":
                        run.update(error="processor trap", exit_word=0)
            elif image == "stock.bin" and scenario != "edn_only":
                run = edn_stock_cpu
            else:
                cycles = (manifest["stock_program_cycles"] if image == "stock.bin" else
                          33_500_000 if scenario == "fir_faster" else 29_000_000)
                run = dict(error=None, exit_word=1, instret=manifest["stock_instret"],
                           window_cycles=cycles, total_cycles=cycles + 100_000)
                if scenario == "edn_trap":
                    run.update(error="processor trap", exit_word=0)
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
    assert commands.count("verilator") == commands.count("yosys") == 2
    assert commands.count("nextpnr-ice40") == 20
    assert commands.count("Vcore_top") == 3 * (1 + has_matmult + has_fir + has_four + has_typed)
    if scenario == "wrong_marker":
        receipt["cores"]["stock"]["stages"]["matmult_blocked"]["command"][2] = "0x80000de0"
    elif scenario == "forged_matmult_score":
        receipt["workloads"]["matmult-int"]["scores"]["timing_adjusted"] += 0.01
    elif scenario == "tampered_four":
        path = fresh / driver.FOUR_CUSTOM
        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)
    elif scenario == "missing_route":
        (fresh / "stock-seed8.json").unlink()
    write(fresh / "receipt.json", receipt)
    result = audit.verify(fresh)
    if scenario in ("wrong_marker", "forged_matmult_score", "missing_route", "tampered_four"):
        assert result["status"] == "inconclusive"
        assert {run["winner"] for run in result["workloads"].values()} == {"stock"}
        return
    assert result["status"] == "complete", result
    assert result["winner"] == ("stock" if scenario == "edn_trap" else "candidate")
    if has_matmult:
        matmult = result["workloads"]["matmult-int"]
        if scenario in ("matmult_trap", "matmult_native_error"):
            assert (matmult["status"], matmult["winner"]) == ("inconclusive", "stock")
            assert "matmult_custom" in matmult["reason"]
        else:
            assert (matmult["status"], matmult["winner"]) == ("complete", "candidate")
            assert matmult["stock"]["window_cycles"] == 22_545_062
    if has_four:
        measured_four = result["workloads"][driver.FOUR_PROGRAM]
        assert measured_four["winner"] == "candidate"
        assert measured_four["stock"]["window_cycles"] == 21_012_342
        assert measured_four["candidate"]["instret"] == 2_029_428
        import shared_serial
        portfolio = shared_serial.evaluate(fresh)
        assert portfolio["candidate_wins_both"] is True
        assert portfolio["workloads"][driver.FOUR_PROGRAM]["run_source"] == "measurement"
        if has_typed:
            observed = portfolio["workloads"][driver.TYPED_PROGRAM]
            assert portfolio["joint_comparison_workloads"] == ["edn-fir-unrolled", driver.TYPED_PROGRAM]
            assert observed["run_source"] == "measurement" and observed["winner"] == "candidate"
            assert observed["candidate"]["window_cycles"] == 14_010_000
            _, stock_name, _, custom_name, _ = driver.ADDITIONAL_RUNS[driver.TYPED_PROGRAM]
            assert observed["files_sha256"][custom_name] == "3dd71787fff500f0497aa1b9d7f01af2d55629628f5ba6dc8be8e1f3e6029176"
            assert observed["files_sha256"][stock_name] != portfolio["workloads"][driver.FOUR_PROGRAM]["files_sha256"][driver.FOUR_STOCK]
            with pytest.raises(ValueError, match="Wrong four-column Matmult stock image"):
                driver.prepare_four_column(four_image, manifest["encoding"], driver.TYPED_PROGRAM)

            import shared_serial_rank_attempt as consumer
            typed_software = audit.read(software / "matmult-four-column-typed.json")
            proof = tmp_path / "typed-proof.json"
            proof.write_text(json.dumps(typed_software["generic_signed16_proof"], indent=2) + "\n")
            selection = tmp_path / "typed-rank.json"
            policy = ["rank-next", "--placement", str(audit.RESULTS / "narrow-multiply/typed-matmult-placement.csv"),
                      "--program", "matmult-int", "--signed16-sites", str(proof), "--stock-cycles", "21012342",
                      "--base217-budget-screen", str(audit.RESULTS / "build-acquisition/base-predictions.json"),
                      "--cap", "250", "--builds", "1"]
            consumer.ranking.main([*policy, "--output", str(selection)])
            receipt_sha = audit.digest(fresh / "receipt.json")
            attempts = consumer.append_attempt(selection, proof, fresh, receipt_sha, driver.TYPED_PROGRAM)
            assert len(attempts) == 1 and attempts[0]["verified"]
            requested = audit.read(selection)["next_request"]
            assert attempts[0]["candidate_id"] == requested["candidate_id"]
            assert attempts[0]["candidate_firmware_sha256"] == observed["files_sha256"][custom_name]
            assert attempts[0]["cycles"] == observed["candidate"]["window_cycles"]
            with pytest.raises(ValueError, match="Measured firmware or timed trace differs"):
                consumer.append_attempt(selection, proof, fresh, receipt_sha, driver.FOUR_PROGRAM)
            history = tmp_path / "typed-history.json"
            write(history, attempts)
            final = tmp_path / "typed-final.json"
            consumer.ranking.main([*policy, "--attempts", str(history), "--output", str(final)])
            conclusion = audit.read(final)
            assert conclusion["status"] == "complete" and conclusion["requests_already_made"] == 1
            assert conclusion["selected"] == requested["candidate_id"]
    if has_fir:
        measured_fir = result["workloads"]["edn-fir-unrolled"]
        assert (measured_fir["status"], measured_fir["winner"]) == (
            ("inconclusive", "stock") if scenario == "fir_trap" else ("complete", "candidate"))
        if scenario != "fir_trap":
            assert measured_fir["stock"]["window_cycles"] == 32_912_956
            assert measured_fir["candidate"]["instret"] == 2_945_009
    if scenario != "edn_only":
        fir = result["edn_fir_software_comparison"]
        assert fir["software_window_cycles"] == 32_912_956
        if scenario in ("fir_faster", "edn_trap"):
            assert fir["winner"] == "fir_unrolled_stock"
        else:
            assert fir["winner"] == "frozen_edn_candidate"
    if scenario in ("three", "fir_trap"):
        import shared_serial

        shared = shared_serial.evaluate(fresh, receipt_sha256=audit.digest(fresh / "receipt.json"))
        assert shared["physical"]["trusted_receipt_pin_checked"]
        assert shared["physical"]["candidate_builds_spent"] == 1
        assert shared["physical"]["route_seeds"] == list(range(1, 11))
        assert shared["workloads"]["matmult-int"]["run_source"] == "measurement"
        assert shared["workloads"]["matmult-int"]["winner"] == "candidate"
        if scenario == "three":
            assert shared["status"] == "complete" and shared["candidate_wins_both"] is True
            assert shared["workloads"]["edn-fir-unrolled"]["run_source"] == "measurement"
            assert shared["workloads"]["edn-fir-unrolled"]["files_sha256"] == hashes
        else:
            assert shared["status"] == "inconclusive" and shared["candidate_wins_both"] is None
            assert shared["workloads"]["edn-fir-unrolled"]["winner"] == "stock"
