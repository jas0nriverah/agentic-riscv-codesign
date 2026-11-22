import csv
import json
import random
import subprocess
import sys
import tarfile
from pathlib import Path
from statistics import median

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from replay_staged_routing import NATIVE, run

from hw.engine import route_gate as gate


def test_optimistic_median_over_all_remaining_seeds():
    rng = random.Random(1821)
    stops = 0
    for _ in range(500):
        cycles = rng.randint(700, 1060)
        initial_best = round(rng.uniform(1.0, 1.15), 4)
        raw = [rng.uniform(35, 82) for _ in gate.SEEDS]
        reported = [round(v, 2) for v in raw]
        for k in range(11):
            action = gate.competitive_stage(1000, 60, initial_best, 250, cycles, 50, reported[:k], True)
            if action in ("stop_clock", "stop_cycles"):
                # Replace every unopened seed with an arbitrarily fast clock.
                # The resulting exact performance still cannot beat the incumbent.
                clocks = raw[:k] + [1e7] * (10 - k)
                best_possible = 1000 / cycles * min(1, median(clocks) / 60)
                assert best_possible <= max(1, initial_best - 0.00005)
                stops += 1
                break
    assert stops > 0


def test_stages_and_rounding():
    assert gate.competitive_stage(1000, 60, 1, 250, None, None, []) == "simulate"
    assert gate.competitive_stage(1000, 60, 1, 250, 995, None, []) == "map"
    assert gate.competitive_stage(1000, 60, 1, 250, 995, 251, []) == "stop_area"
    assert gate.competitive_stage(1000, 60, 1, 250, 995, 250, [40] * 5) == "route"
    assert gate.competitive_stage(1000, 60, 1, 250, 995, 250, [40] * 6) == "stop_clock"
    # A score rounded up to 1.0001 guarantees only 1.00005.
    assert gate.competitive_stage(100008, 60, 1.0001, 250, 100000, 10, []) == "route"
    with pytest.raises(ValueError):
        gate.competitive_stage(10, 60, 1, 250, 0, None, [])


@pytest.mark.parametrize("retained_input_root", [False, True])
def test_live_gate_uses_raw_pilot_inputs_without_opening_losing_core_clock(tmp_path, retained_input_root):
    program = "qrduino"
    stock = gate.read(NATIVE / "stock.json")["stock"][program]
    with tarfile.open(NATIVE / "evidence.tar.gz") as tar:

        def read_native(core, path):
            return json.load(tar.extractfile(f"work/generated/hw/engine/{core}/{path}"))

        winner = read_native("85c5c0cc1dbc", "results.json")
        score = gate.feasible_score(winner, stock, program, 250)
        inconsistent = {**winner, "fmax_mhz": {"per_seed": {str(i): 20.0 for i in gate.SEEDS}}}
        with pytest.raises(ValueError, match="ten seed clocks"):
            gate.feasible_score(inconsistent, stock, program, 250)
        with pytest.raises(ValueError):
            gate.feasible_score(winner, stock, program, 50)
        core = "4fbc042947e4"
        for name in ("manifest.json", "runs/stock/qrduino.json", "runs/fused/qrduino.json"):
            path = tmp_path / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(json.dumps(read_native(core, name)))
    requested = []
    decision = gate.next_measurement(tmp_path, stock, program, 250, score, requested.append)
    assert decision == {
        "action": "stop_cycles",
        "cycles": 13659620,
        "lut_delta": None,
        "seed_reports_read": 0,
        "seed_mhz": [],
    }
    assert requested == [tmp_path / "runs" / mode / "qrduino.json" for mode in ("stock", "fused")]
    with pytest.raises(ValueError, match="Stock control"):
        gate.next_measurement(tmp_path, {**stock, "cycles": "99"}, program, 250, score)

    # Exercise the normal native command with already-produced simulation targets in a
    # prepared make workspace. Any request for synthesis or routing has no rule here.
    root = Path("generated/hw/engine")
    if retained_input_root:
        root /= "retained-input-root"
    build = root / core
    (tmp_path / build.parent).mkdir(parents=True)
    (tmp_path / build).mkdir()
    manifest = gate.read(tmp_path / "manifest.json")
    if retained_input_root:
        manifest["retained_input_root"] = True
    (tmp_path / build / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "runs").rename(tmp_path / build / "runs")
    winner_path = tmp_path / "winner.json"
    mode = {"retained_input_root": True} if retained_input_root else {}
    winner_path.write_text(json.dumps({**winner, **mode}))
    (tmp_path / "Makefile").write_text(
        f"ifneq ($(RETAINED_INPUT_ROOT),{int(retained_input_root)})\n"
        "$(error placement mode mismatch)\nendif\nall:\n\t@false\n"
    )
    formula = gate.read(tmp_path / build / "manifest.json")["priority"][0]
    (tmp_path / "request.json").write_text(json.dumps([{"formula": formula}]))
    with (tmp_path / "baseline.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=stock)
        writer.writeheader()
        writer.writerow(stock)
    command = [
        sys.executable,
        str(ROOT / "hw/engine/route_gate.py"),
        "--baseline",
        "baseline.csv",
        "--program",
        program,
        "--cap",
        "250",
        "--build-dir",
        str(build),
        "--incumbent",
        "winner.json",
        "--run-request",
        "request.json",
        "--timeout-seconds",
        "15",
    ]
    out = subprocess.check_output(command, cwd=tmp_path)
    assert json.loads(out) == {
        **decision,
        "program": program,
        "cap": 250,
        "build": core,
        "incumbent": score,
        "stock_cycles": int(stock["cycles"]),
        "stock_mhz": stock["fmax_mhz"],
        "formula": formula,
        "candidate_id": gate.candidate_id(program, formula),
        **mode,
    }
    winner_path.write_text(json.dumps({**winner, "retained_input_root": not retained_input_root}))
    mismatch = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert mismatch.returncode and "different firmware placement modes" in mismatch.stderr


def test_all_published_replay_endpoints():
    report = run()
    for row in report["archive_decisions"] + [report["qrduino"]]:
        assert row["best"] == row["full_routing_best"]
    assert report["totals"]["3"]["seeds_opened"] == 476
    assert report["totals"]["qrduino"]["seeds_opened"] == 10
