"""Decision-boundary tests for the CPU hardware replay (standard library only)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import replay_hardware_shortlist as replay


class HardwareSelection(unittest.TestCase):
    def setUp(self):
        self.pool = [
            replay.Candidate("kernel", "add(in0,in1)", "a", 1, 1, 9, 10),
            replay.Candidate("kernel", "sub(in0,in1)", "b", 2, 1, 8, None),
            replay.Candidate("kernel", "xor(in0,in1)", "c", 3, 1, 7, 99),
        ]

    def test_unopened_outcome_cannot_change_picks(self):
        for method in ("frequency", "area_merit"):
            for unseen in (dict(verified=True, lut_delta=0, speedup=30.0), dict(verified=False)):
                hidden = {"a": dict(verified=True, lut_delta=51, speedup=2.0),
                          "b": unseen, "c": unseen}
                calls = []

                def open_one(c):
                    calls.append(c.identity)
                    return dict(candidate_id=c.identity, formula=c.formula, **hidden[c.identity])

                t = replay.trial(self.pool, method, 50, 1, open_one)
                self.assertEqual(calls, ["a"])
                self.assertEqual((t["infeasible"], t["spent"], t["speedup"]), (1, 1, 1.0))

    def test_failed_slower_and_inclusive_cap(self):
        outcomes = {"a": dict(verified=False), "b": dict(verified=True, lut_delta=10, speedup=0.9),
                    "c": dict(verified=True, lut_delta=50, speedup=1.2)}
        t = replay.trial(self.pool, "area_merit", 50, 3,
                         lambda c: dict(candidate_id=c.identity, formula=c.formula, **outcomes[c.identity]))
        self.assertEqual((t["failed"], t["feasible_slower"], t["spent"], t["selected"]), (1, 1, 3, "c"))

    def test_pilot_freeze_and_archived_smoke(self):
        spec = json.loads((replay.ROOT / "results/pace-hardware-selection/pilot-spec.json").read_text())
        def source(key):
            ref = spec["input_git_revision"] + ":" + spec[key]
            return subprocess.check_output(["git", "show", ref], cwd=replay.ROOT)

        raw = source("candidate_path")
        self.assertEqual(replay.digest(raw), spec["candidate_file_sha256"])
        points = source("prediction_path")
        self.assertEqual(replay.digest(points), spec["prediction_file_sha256"])
        ids = [replay.candidate_id(spec["program"], r["formula"]) for r in json.loads(raw)]
        self.assertEqual(len(set(ids)), spec["candidate_count"])
        self.assertEqual(set(ids), {r["candidate_id"] for r in json.loads(points) if r["benchmark"] == spec["program"]})
        self.assertEqual(replay.digest(json.dumps(ids, separators=(",", ":")).encode()), spec["candidate_id_list_sha256"])
        smoke = spec["smoke"]
        circuit = next(r for r in replay.historic("synthesis-metrics") if r["formula"] == smoke["formula"])
        self.assertEqual(circuit["ice40_lut4_count"], smoke["isolated_expected_SB_LUT4"])
        self.assertEqual(replay.digest(replay.generate_rtl(smoke["formula"]).encode()), circuit["rtl_sha256"])
        from hw.isaforge.rtl import evaluate_formula
        for a, b, expected in smoke["reference_vectors_u32"]:
            self.assertEqual(evaluate_formula(smoke["formula"], a, b), expected)

    def test_archive_and_recorded_decisions(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)
            replay.replay(dest)
            for path in dest.iterdir():
                self.assertEqual(path.read_bytes(), (replay.ROOT / "results/pace-hardware-selection" / path.name).read_bytes())
            decisions = json.loads((dest / "decisions.json").read_text())
            self.assertEqual(len(decisions), 8 * 4 * 2 * 2)
            for t in decisions:
                self.assertGreaterEqual(t["gap"], 0)
                self.assertLessEqual(t["spent"], t["allowance"])
                if t["program"] == "matmult-int":
                    self.assertEqual((t["spent"], t["speedup"], t["oracle_speedup"]), (0, 1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
