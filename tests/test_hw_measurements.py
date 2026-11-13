"""Hardware-track builds load as isaforge measurements and run through selection."""
from pathlib import Path
import importlib.util
import json
import math

from isaforge.dataset import build_dataset
from isaforge.selection import evaluate_policies

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hw_measurements", ROOT / "hw" / "engine" / "measurements.py")
measurements = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measurements)

BUILD = ROOT / "hw" / "engine" / "results" / "builds" / "970b4dd4f3b6.json"
FORMULA = "slli(andi(xor(in0,in1),255),2)"


def candidate(formula):
    return {"formula": formula, "size": 3, "runs": 174080, "places": 1, "saved": 348160, "savedPercent": 9.088}


def test_committed_build_joins_and_selects(tmp_path):
    (tmp_path / "crc32.json").write_text(json.dumps([candidate(FORMULA), candidate("add(in0,in1)")]))
    measured, pools = measurements.collect([str(BUILD)], str(tmp_path), ["crc32"])
    build = json.loads(BUILD.read_text())
    row = next(r for r in build["rows"] if r["benchmark"] == "crc32")

    assert [m["formula"] for m in measured["crc32"]] == [FORMULA]
    assert measured["crc32"][0]["area"] == build["luts"]["delta"] == 40
    assert [c["formula"] for c in pools["crc32"]] == [FORMULA]

    rows = build_dataset("crc32", pools["crc32"], measured["crc32"])
    assert rows[0]["candidate_id"] == row["candidate_id"]
    assert math.isclose(rows[0]["speedup"], row["speedup"], abs_tol=5e-5)

    result = evaluate_policies(rows, budget=1, area_cap=150)
    assert result["oracle"]["selected"]["formula"] == FORMULA
