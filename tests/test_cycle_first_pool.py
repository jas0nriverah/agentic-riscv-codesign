"""Closed outcomes cannot influence the first, or later, request at any build budget."""

import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "results/cpu-node-pace/software/crc32-cycle-first.json"


def test_cycle_first_keeps_outcomes_hidden_and_ties_deterministic(tmp_path):
    reference = json.loads(RESULT.read_text())
    pool = [{**row, "lut_delta": 0, "cycles": 1, "speedup": 1000 - i, "failed": i % 2 == 0}
            for i, row in enumerate(reversed(reference["eligible_pool"]))]
    path = tmp_path / "unopened.json"
    path.write_text(json.dumps(pool))
    command = [sys.executable, str(ROOT / "scripts/pace-research/crc32_joint_cycle_first.py"), "--pool", str(path)]
    replay = json.loads(subprocess.check_output(command))
    assert replay["decisions"] == reference["decisions"]
    assert all(not row.keys() & {"lut_delta", "cycles", "speedup", "failed"} for row in replay["eligible_pool"])
