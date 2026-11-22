"""Test fixed-budget accounting and the median-clock convention without native builds."""

import json
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
import measure_crc32_joint as runner


@pytest.mark.parametrize("failure", ["over_cap", "route_timeout", "bad_stock", "none"])
def test_all_charged_scenarios_keep_raw_evidence_and_fallback(tmp_path, monkeypatch, failure):
    spec = runner.read(runner.SPEC)
    cards = runner.read(runner.SYMBOLS)
    stock_cycles = spec["expected_stock_program_cycles"]
    stock_instret = spec["expected_stock_instret"]
    run = dict(window_cycles=stock_cycles, instret=stock_instret, error=None, exit_word=1)
    cores = {v.get("core"): role for role, v in spec["firmware"].items()}
    work = tmp_path / "scratch"
    work.mkdir()
    args = SimpleNamespace(cross=tmp_path, cad=tmp_path, output=tmp_path / "evidence")
    args.output.mkdir()
    commands = []

    def fake(cmd, *, cwd, env, stdout, stderr):
        assert cwd == work and cmd[0] == "timeout"
        c = list(map(str, cmd[4:]))
        commands.append(c)
        if c[0] == "/usr/bin/make":
            role = next((r for core, r in cores.items() if core and f"EN_B=generated/hw/engine/{core}" in c), "stock")
            target = work / c[-1]
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.name == "manifest.json":
                meta = spec["firmware"][role]
                runner.write(target, {"id": meta["core"], "priority": [meta["singleton"]],
                                      "microtests": {"micro-check": {"expect": "pass"}}})
            elif target.name == "Vcore_top":
                target.touch()
            elif target.name == "micro-check.json":
                runner.write(target, run)
            elif target.name == "core_top.json":
                cells = 752 if role == "frequency" and failure == "over_cap" else 1
                runner.write(target, {"modules": {"top": {"cells": {str(k): {"type": "SB_LUT4"}
                                                                     for k in range(cells)}}}})
            elif target.name == "report.json":
                if role == "frequency" and target.parent.name == "seed3" and failure == "route_timeout":
                    return SimpleNamespace(returncode=124)
                seed = int(target.parent.name[4:])
                freqs = {"stock": 60, "frequency": 57, "cycle_first": 64}
                runner.write(target, {"fmax": {"clk": {"achieved": freqs[role] + seed / 10}}, "utilization": {}})
            else:
                pytest.fail(str(target))
        else:
            assert c[0].endswith("Vcore_top")
            image = Path(c[1]).stem
            d = run.copy()
            if image == "stock" and failure == "bad_stock":
                d["window_cycles"] += 1
            if image != "stock":
                d["window_cycles"] -= 500 if image == "frequency" else 1000
                d["instret"] -= 348160 if image == "frequency" else 0
            stdout.write(json.dumps(d).encode())
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", fake)
    result = {}
    runner.execute(args, work, spec, cards, result)
    assert result == runner.read(args.output / "receipt.json")
    assert result["cores"]["stock"]["candidate_builds_spent"] == 0
    if failure == "bad_stock":
        assert result["status"] == "inconclusive" and set(result["cores"]) == {"stock"}
        assert result["winner"] is None
        return
    for role in ("frequency", "cycle_first"):
        assert result["cores"][role]["candidate_builds_spent"] == 1
    winner = result["cores"]["cycle_first"]
    assert winner["scores"]["timing_adjusted"] == winner["scores"]["cycle_only"]
    assert len(winner["seed_mhz"]) == 10
    assert winner["median_mhz"] == pytest.approx(64.55)
    frequency = result["cores"]["frequency"]
    if failure == "over_cap":
        assert frequency["status"] == "over_cap" and "seed_mhz" not in frequency
    if failure == "route_timeout":
        assert frequency["status"] == "failed" and frequency["seed_mhz"].keys() == {"1", "2"}
        assert frequency["stages"]["route_3"]["exit"] == 124
        assert result["winner"] is None and result["status"] == "inconclusive"
    else:
        assert result["winner"] == "cycle_first" and result["status"] == "complete"
    assert result["best_feasible"]["frequency"] == 1
