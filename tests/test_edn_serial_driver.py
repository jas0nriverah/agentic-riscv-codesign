import json
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
import measure_edn_serial as driver


def test_preflight_materializes_only_frozen_measurement_inputs(tmp_path):
    receipt = {}
    manifest, files, tools = driver.preflight(None, tmp_path, receipt)
    assert files["manifest.json"] == (ROOT / driver.PREPARED).read_bytes()
    assert {name: driver.digest(tmp_path / name) for name in manifest["files_sha256"]} == manifest["files_sha256"]
    assert driver.digest(tmp_path / driver.SIM) == receipt["source_sha256"][driver.SIM]
    stock = files["map-stock.ys"].decode()
    candidate = files["map-candidate.ys"].decode()
    assert "chparam" not in stock
    assert "pcpi_engine.v signed_mul16.v\nchparam -set FUSED 2 core_top\nsynth_ice40 -top core_top" in candidate
    assert tools == {} and "tool_sha256" not in receipt


@pytest.mark.parametrize("partition", ["pace-cpu", "ice-bw-cpu"])
def test_allocation_requires_worker_on_allocated_cpu_host(monkeypatch, partition):
    monkeypatch.setenv("SLURM_JOB_ID", "123")
    monkeypatch.setattr(driver.os, "sched_getaffinity", lambda _: {7}, raising=False)
    job = (f"JobId=123 JobState=RUNNING Account=ece Partition={partition} QOS=coe-ice AllocTRES=cpu=12 "
           "NodeList=compute[01-02] SubmitTime=2026-11-22T09:00:00 StartTime=2026-11-22T09:00:01")
    hosts = "compute01\n" + driver.os.uname().nodename + "\n"
    monkeypatch.setattr(driver.subprocess, "check_output", lambda args, **kw: job if "job" in args else hosts)
    assert driver.allocation()["cpu_affinity"] == [7]
    assert driver.allocation()["allocation_queue_seconds"] == 1.0
    hosts = "no-such-host\n"
    with pytest.raises(ValueError, match="outside the PACE allocation"):
        driver.allocation()


@pytest.mark.parametrize("name", driver.SUPPLEMENTAL_TOOL_PINS)
def test_toolchain_rejects_changed_supplemental_file(monkeypatch, tmp_path, name):
    archived = json.loads(driver.frozen(driver.TOOLS))["executables"]
    pinned = {**{key: entry["sha256"] for key, entry in archived.items()}, **driver.SUPPLEMENTAL_TOOL_PINS}
    paths = {
        **{tmp_path / "bin" / key: sha for key, sha in pinned.items() if "/" not in key},
        **{tmp_path / key.removeprefix("oss-cad-suite/"): sha for key, sha in pinned.items()
           if key.startswith("oss-cad-suite/")},
    }
    monkeypatch.setattr(driver.shutil, "which", lambda exe: str(tmp_path / "bin" / exe))
    monkeypatch.setattr(driver, "digest", paths.__getitem__)
    _, observed = driver.toolchain(tmp_path)
    assert observed[name] == pinned[name]
    path = tmp_path / (name.removeprefix("oss-cad-suite/") if "/" in name else f"bin/{name}")
    paths[path] = "0" * 64
    with pytest.raises(ValueError, match=f"Tool differs from pinned installation: {path}"):
        driver.toolchain(tmp_path)


@pytest.mark.parametrize("delta,expected,dual,failure", [
    (130, "complete", False, None),
    (260, "over_cap", False, None),
    (130, "complete", True, None),
    (260, "over_cap", True, None),
    (130, "complete", True, driver.MATMULT_CUSTOM),
    (130, "complete", True, "edn-signed16.bin"),
    (130, "inconclusive", True, "both_stock"),
    (130, "inconclusive", True, "both_custom"),
])
def test_execute_pairs_all_ten_routes_and_selects_under_cap(monkeypatch, tmp_path, delta, expected, dual, failure):
    work = tmp_path / "work"
    work.mkdir()
    evidence = tmp_path / "evidence"
    (evidence / "logs").mkdir(parents=True)
    receipt = {"cores": {}, "candidate_builds_spent": 0, "winner": "stock", "best_feasible": 1.0}
    manifest, _, _ = driver.preflight(None, work, receipt)
    cad = tmp_path / "cad"
    tools = {name: Path(name) for name in (
        "gcc", "g++", "make", "yosys", "nextpnr-ice40", "oss-cad-suite/bin/verilator",
        "oss-cad-suite/share/yosys/ice40/cells_sim.v")}
    routes, sims, maps, runs = [], [], [], []
    if dual:
        spec = driver.read(driver.MATMULT_SPEC)
        blocked = driver.read(driver.MATMULT_SPEC.parent.parent / "software/matmult-two-column.json")
        receipt["workloads"] = {
            "edn": {"status": "inconclusive", "winner": "stock", "best_feasible": 1.0},
            "matmult-int": {"status": "inconclusive", "winner": "stock", "best_feasible": 1.0, "runs": {},
                            "symbols": spec["symbols"], "stock_cpu": blocked["rows"]["blocked"]["stock_cpu"]},
        }

    def fake_stage(args, cwd, env, limit, log):
        assert 0 < limit <= driver.STAGE_LIMIT and env["OMP_NUM_THREADS"] == "1"
        if "--build" in args:
            assert args[args.index("-j") + 1] == args[args.index("--threads") + 1] == "1"
            path = cwd / args[args.index("--Mdir") + 1] / "Vcore_top"
            sims.append(path.parent.name)
            path.parent.mkdir()
            path.write_bytes(b"fake simulator")
        elif args[0].endswith("/Vcore_top"):
            image = args[1]
            runs.append((args[0], image))
            if image in (driver.MATMULT_STOCK, driver.MATMULT_CUSTOM):
                workload = receipt["workloads"]["matmult-int"]
                assert args[2:-1] == [workload["symbols"][key] for key in driver.MARKERS]
                result = dict(workload["stock_cpu"])
                if image == driver.MATMULT_CUSTOM:
                    result.update(window_cycles=15_000_000, total_cycles=15_001_000)
            else:
                assert args[2:-1] == [manifest["symbols"][key] for key in driver.MARKERS]
                cycles = manifest["stock_program_cycles"] if image == "stock.bin" else 25_000_000
                result = dict(error=None, exit_word=1, window_cycles=cycles, total_cycles=cycles + 10,
                              instret=manifest["stock_instret"])
            if (image == failure or failure == "both_stock" and image in ("stock.bin", driver.MATMULT_STOCK)
                    or failure == "both_custom" and image in ("edn-signed16.bin", driver.MATMULT_CUSTOM)):
                result.update(error="firmware trap", exit_word=0)
            log.write(json.dumps(result).encode())
        elif args[0] == "yosys":
            role = args[-1].removeprefix("map-").removesuffix(".ys")
            maps.append(role)
            cells = {str(i): {"type": "SB_LUT4"} for i in range(1000 + (delta if role == "candidate" else 0))}
            (cwd / f"{role}-netlist.json").write_text(json.dumps({"modules": {"core_top": {"cells": cells}}}))
        else:
            seed = int(args[args.index("--seed") + 1])
            role = Path(args[args.index("--json") + 1]).name.split("-")[0]
            routes.append((seed, role))
            assert args[args.index("--freq") + 1] == "12"
            assert args[args.index("--threads") + 1] == "1"
            report = {"fmax": {"clk": {"achieved": 38 + seed, "constraint": 12}}, "utilization": {}}
            Path(args[args.index("--report") + 1]).write_text(json.dumps(report))
        return 0

    monkeypatch.setattr(driver, "run_stage", fake_stage)
    driver.execute(cad, evidence, work, manifest, tools, receipt, time.monotonic())
    if failure in ("both_stock", "both_custom"):
        assert receipt["status"] == "inconclusive" and receipt["candidate_builds_spent"] == (failure == "both_custom")
        assert not routes and maps == (["stock"] if failure == "both_custom" else [])
        assert all(w["winner"] == "stock" and "error" in w for w in receipt["workloads"].values())
        return
    assert routes == [(seed, role) for seed in range(1, 11) for role in driver.ROLES]
    assert maps == list(driver.ROLES)
    assert sims == [f"build-{role}" for role in driver.ROLES]
    assert receipt["candidate_builds_spent"] == 1
    assert receipt["status"] == expected
    assert receipt["winner"] == ("candidate" if expected == "complete" and failure != "edn-signed16.bin" else "stock")
    assert receipt["cores"]["candidate"]["lut_delta"] == delta
    assert receipt["cores"]["candidate"]["stock_control"] == receipt["cores"]["stock"]["run"]
    if failure != "edn-signed16.bin":
        assert receipt["cores"]["candidate"]["scores"]["timing_adjusted"] == manifest["stock_program_cycles"] / 25_000_000
    if dual:
        assert len(runs) == 6
        for role in driver.ROLES:
            assert (f"build-{role}/Vcore_top", driver.MATMULT_STOCK) in runs
        assert ("build-candidate/Vcore_top", driver.MATMULT_CUSTOM) in runs
        matmult = receipt["workloads"]["matmult-int"]
        edn = receipt["workloads"]["edn"]
        assert edn["status"] == ("inconclusive" if failure == "edn-signed16.bin" else expected)
        assert matmult["status"] == ("inconclusive" if failure == driver.MATMULT_CUSTOM else expected)
        assert matmult["runs"]["candidate_blocked"] == matmult["runs"]["stock_blocked"] == matmult["stock_cpu"]
        if failure == driver.MATMULT_CUSTOM or delta > 250:
            assert (matmult["winner"], matmult["best_feasible"]) == ("stock", 1.0)
        else:
            assert matmult["winner"] == "candidate"
            assert matmult["best_feasible"] == matmult["stock_cpu"]["window_cycles"] / 15_000_000
    else:
        assert len(runs) == 3 and "workloads" not in receipt


@pytest.mark.parametrize("changed", ["image", "marker"])
def test_changed_matmult_input_stops_before_build(monkeypatch, tmp_path, changed):
    blocked = tmp_path / "blocked.bin"
    blocked.write_bytes(b"changed image")
    if changed == "marker":
        spec = driver.read(driver.MATMULT_SPEC)
        spec["symbols"]["instret_stop"] = "0x80000e10"
        changed_spec = tmp_path / "transfer.json"
        changed_spec.write_text(json.dumps(spec))
        monkeypatch.setattr(driver, "MATMULT_SPEC", changed_spec)

    def no_tool_work(*args):
        pytest.fail("Rejected input reached tool or build setup")

    monkeypatch.setattr(driver, "allocation", no_tool_work)
    monkeypatch.setattr(driver, "execute", no_tool_work)
    evidence = tmp_path / "evidence"
    monkeypatch.setattr(sys, "argv", ["measure_edn_serial.py", "measure", "--cad", str(tmp_path),
                        "--output", str(evidence), "--matmult-blocked", str(blocked)])
    assert driver.main() == 1
    receipt = driver.read(evidence / "receipt.json")
    assert receipt["status"] == "inconclusive"
    assert receipt["candidate_builds_spent"] == 0 and receipt["cores"] == {}
    assert "Wrong blocked Matmult" in receipt["error"] if changed == "image" else "specification changed" in receipt["error"]


def test_changed_fir_firmware_stops_before_tool_or_build(monkeypatch, tmp_path):
    stock, custom = tmp_path / "stock", tmp_path / "custom"
    stock.mkdir()
    custom.mkdir()
    for parent, names in ((stock, ("double.elf", "pico.bin")), (custom, ("fir-serial.elf", "fir-serial-pico.bin"))):
        for name in names:
            (parent / name).write_bytes(b"untrusted")

    def no_tool_work(*args):
        pytest.fail("Rejected FIR firmware reached native tool or build setup")

    monkeypatch.setattr(driver, "allocation", no_tool_work)
    monkeypatch.setattr(driver, "execute", no_tool_work)
    evidence = tmp_path / "evidence"
    monkeypatch.setattr(sys, "argv", ["measure_edn_serial.py", "measure", "--cad", str(tmp_path),
                        "--output", str(evidence), "--edn-fir-stock", str(stock),
                        "--edn-fir-serial", str(custom), "--fir-readelf", str(tmp_path / "missing")])
    assert driver.main() == 1
    receipt = driver.read(evidence / "receipt.json")
    assert receipt["status"] == "inconclusive"
    assert receipt["candidate_builds_spent"] == 0 and receipt["cores"] == {}
    assert "FIR stock or custom ELF/flat image changed" in receipt["error"]


def test_native_deadline_kills_waiting_process(tmp_path):
    with (tmp_path / "stage.log").open("wb") as log:
        with pytest.raises(subprocess.TimeoutExpired):
            driver.run_stage([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, None, 0.05, log)
