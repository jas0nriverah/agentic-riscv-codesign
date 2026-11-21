"""Audit the matched timing receipt against raw route reports and the pre-existing pilot."""

import hashlib
import json
import tarfile
from pathlib import Path
from statistics import median

import pytest

ROOT = Path(__file__).resolve().parents[1] / "results"
PAIR = ROOT / "selection-iterations/routing/paired"


def test_qrduino_pair_matches_binaries_clocks_and_score():
    pair = json.loads((PAIR / "measurement.json").read_text())
    staged = pair["staged"]
    original = json.loads((ROOT / "pace-cycle-selection/native/4fbc042947e4.json").read_text())
    assert pair["status"] == "verified"
    assert staged["gate"]["action"] == "stop_cycles"
    assert staged["fpga_tool_attempts"] == 0 and staged["max_native_workers"] == 1
    archive = PAIR / pair["evidence"]["file"]
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == pair["evidence"]["sha256"]
    with tarfile.open(archive) as tar:
        for mode in ("stock", "fused"):
            raw = json.load(tar.extractfile(f"runs/{mode}/qrduino.json"))
            assert raw == staged["runs"][mode]
        clocks = []
        for seed in range(1, 11):
            raw = json.load(tar.extractfile(f"route/seed{seed}/report.json"))
            clock = min(r["achieved"] for r in raw["fmax"].values())
            assert clock == original["fmax_mhz"][str(seed)] == pair["hardware"]["seed_mhz"][str(seed)]
            clocks.append(clock)
    ceiling = staged["runs"]["stock"]["window_cycles"] / staged["runs"]["fused"]["window_cycles"]
    score = round(ceiling * min(1, median(clocks) / float(staged["gate"]["stock_mhz"])), 4)
    assert pair["hardware"]["lut_delta"] == original["luts"]["delta"] <= staged["gate"]["cap"]
    assert pair["hardware"]["speedup"] == original["row"]["speedup"] == score
    assert pair["hardware"]["best_retained"] == staged["gate"]["incumbent"] > ceiling


def test_timing_accounts_for_every_seed_but_excludes_common_setup():
    pair = json.loads((PAIR / "measurement.json").read_text())
    phases, comparison = pair["exhaustive_phases"], pair["comparison"]
    measured = ["simulate_stock", "simulate_fused", "map"] + [f"seed{i}" for i in range(1, 11)]
    assert set(phases) == {*measured, "prepare_manifest"}
    assert all(phase["exit_code"] == 0 and phase["wall_s"] > 0 for phase in phases.values())
    wall = sum(phases[name]["wall_s"] for name in measured)
    cpu = sum(phases[name]["user_s"] + phases[name]["system_s"] for name in measured)
    gate = pair["staged"]["timing"]["gate"]
    assert comparison["exhaustive_wall_s"] == pytest.approx(wall)
    assert comparison["exhaustive_cpu_s"] == pytest.approx(cpu)
    assert comparison["staged_wall_s"] == gate["elapsed_seconds"]
    assert comparison["staged_cpu_s"] == pytest.approx(gate["user_cpu_seconds"] + gate["system_cpu_seconds"])
    assert comparison["wall_seconds_saved"] == pytest.approx(wall - gate["elapsed_seconds"])
    assert comparison["wall_ratio"] == pytest.approx(wall / gate["elapsed_seconds"])
