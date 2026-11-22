import copy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/pace-research"))
from capture_headroom import assess


def inputs():
    transfer = ROOT / "results/cpu-node-pace/early-capture/transfer/nettle-aes.json"
    opened = ROOT / "hw/engine/results/builds/83d544799261.json"
    return json.loads(transfer.read_bytes()), json.loads(opened.read_bytes())


def test_only_opened_outcome_can_change_the_ceiling_decision():
    transfer, opened = inputs()
    expected = assess(transfer, opened, 100)
    altered = copy.deepcopy(transfer)
    for row in altered["candidates"]:
        row.update(measured_cycles=1, measured_integrated_lut_delta=-100, fmax=10_000, verified=True)
    assert assess(altered, opened, 100) == expected
    assert expected["verified_speedup"] == 1.1063
    assert len(expected["unopened"]) == 9
    assert not any(row["keep"] for row in expected["unopened"])
    candidate = next(row for row in expected["unopened"] if row["build"] == "235506ca168e")
    assert candidate["estimated_best_cycles"] == 17_297_528


def test_rejects_counts_from_overlapping_or_mismatched_work():
    transfer, opened = inputs()
    transfer["candidates"][1]["after"]["executions"] += 1
    with pytest.raises(ValueError, match="reconcile"):
        assess(transfer, opened, 100)
