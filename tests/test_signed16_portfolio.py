import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
from signed16_portfolio import analyze, prioritize


class Signed16PortfolioTests(unittest.TestCase):
    def test_strict_improvement_on_both_programs(self):
        impl = {"serial": dict(lut4=136, service_cycles=21)}
        row = dict(matched_stock_cycles=100, certified_runs=1, best_software_cycles=100)
        other = dict(row, best_software_cycles=81)
        self.assertIsNone(prioritize(181, impl, 45, {"first": row, "other": other}))
        other["best_software_cycles"] += 1
        self.assertEqual(prioritize(181, impl, 45, {"first": row, "other": other}), "serial")
        self.assertIsNone(prioritize(180, impl, 45, {"first": row, "other": other}))

    def test_joint_calibration_and_shared_requests(self):
        result = analyze()
        reference = result["joint_offset_reference"]
        self.assertEqual(len(set(reference["training_builds"])), len(reference["sorted_offsets"]))
        self.assertEqual(reference["median"], 45)
        self.assertEqual([r["requested_candidate_builds"] for r in result["scenarios"]], [0, 1, 1, 1])
        self.assertEqual([r["historical_offsets_admitting_serial"] for r in result["scenarios"]], [0, 48, 49, 49])
        self.assertTrue(all(r["combinational_only_shared_request"] is None for r in result["scenarios"]))
        self.assertEqual(result["workloads"]["matmult-int"]["projected_serial_cycles"], 15553062)
        self.assertEqual(result["workloads"]["edn"]["projected_serial_cycles"], 22533769)
        mat = result["workloads"]["matmult-int"]
        self.assertNotEqual(mat["best_software_flat_sha256"], mat["matched_stock_flat_sha256"])
        self.assertEqual(result["minimum_shared_clock_ratio_to_exceed_strictly"], 15553062 / 21012342)
        paired = result["fir_and_four_column_option"]
        self.assertEqual(paired["matmult_projected_serial_cycles"], 14020342)
        self.assertEqual(paired["minimum_shared_clock_ratio_to_exceed_strictly"], 22533769 / 32912956)
