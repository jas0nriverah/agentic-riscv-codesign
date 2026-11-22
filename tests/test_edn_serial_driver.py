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


def test_allocation_requires_worker_on_allocated_cpu_host(monkeypatch):
    monkeypatch.setenv("SLURM_JOB_ID", "123")
    monkeypatch.setattr(driver.os, "sched_getaffinity", lambda _: {7})
    job = ("JobId=123 JobState=RUNNING Account=ece Partition=pace-cpu QOS=coe-ice AllocTRES=cpu=12 "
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


@pytest.mark.parametrize("delta,expected", [(130, "complete"), (260, "over_cap")])
def test_execute_pairs_all_ten_routes_and_selects_under_cap(monkeypatch, tmp_path, delta, expected):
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
    routes = []

    def fake_stage(args, cwd, env, limit, log):
        assert 0 < limit <= driver.STAGE_LIMIT and env["OMP_NUM_THREADS"] == "1"
        if "--build" in args:
            assert args[args.index("-j") + 1] == args[args.index("--threads") + 1] == "1"
            path = cwd / args[args.index("--Mdir") + 1] / "Vcore_top"
            path.parent.mkdir()
            path.write_bytes(b"fake simulator")
        elif args[0].endswith("/Vcore_top"):
            assert args[2:-1] == [manifest["symbols"][key] for key in driver.MARKERS]
            cycles = manifest["stock_program_cycles"] if args[1] == "stock.bin" else 25_000_000
            log.write(json.dumps(dict(error=None, exit_word=1, window_cycles=cycles, total_cycles=cycles + 10,
                                      instret=manifest["stock_instret"])).encode())
        elif args[0] == "yosys":
            role = args[-1].removeprefix("map-").removesuffix(".ys")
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
    assert routes == [(seed, role) for seed in range(1, 11) for role in driver.ROLES]
    assert receipt["candidate_builds_spent"] == 1
    assert receipt["status"] == expected
    assert receipt["winner"] == ("candidate" if expected == "complete" else "stock")
    assert receipt["cores"]["candidate"]["lut_delta"] == delta
    assert receipt["cores"]["candidate"]["stock_control"] == receipt["cores"]["stock"]["run"]
    assert receipt["cores"]["candidate"]["scores"]["timing_adjusted"] == manifest["stock_program_cycles"] / 25_000_000


def test_native_deadline_kills_waiting_process(tmp_path):
    with (tmp_path / "stage.log").open("wb") as log:
        with pytest.raises(subprocess.TimeoutExpired):
            driver.run_stage([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, None, 0.05, log)
