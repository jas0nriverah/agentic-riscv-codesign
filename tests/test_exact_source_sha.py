"""Checks for source-tagged Linux/release mixed diagnostic requests."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/pace-research"))
import exact_source_sha as mixed


class MixedDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.columns = list(mixed.runtime.columns())
        self.hit = mixed.exact_cache.candidate("a", "add(in0,in1)")
        self.miss = mixed.exact_cache.candidate("a", "xor(in0,in1)")
        self.second_miss_id = mixed.exact_cache.candidate("b", self.miss["formula"])
        self.index = {self.hit["formula"]: [10] * len(self.columns)}

    def test_order_and_cold_formula_deduplication(self):
        rows = [self.miss, self.hit, self.second_miss_id]

        def score(inputs, matrix, name, loaded):
            self.assertEqual(inputs, rows)
            self.assertEqual(name, "base")
            return [{"predicted_lut4": float(v[0])} for v in matrix], []

        with patch.object(mixed, "linux_matrix", return_value=[[20] * len(self.columns)]) as extract, \
                patch.object(mixed.predict, "predict", side_effect=score):
            scores = mixed.mixed_points(rows, None, self.columns, self.index, {}, Path("/unused"))
        self.assertEqual([r["formula"] for r in extract.call_args.args[0]], [self.miss["formula"]])
        self.assertEqual([r["candidate_id"] for r in scores], [r["candidate_id"] for r in rows])
        self.assertEqual([r["descriptor_source"] for r in scores],
                         ["exact_source_linux_diagnostic", "release_exact_cache", "exact_source_linux_diagnostic"])
        self.assertEqual([r["release_reference_isolated_lut4"] for r in scores], [None, 10.0, None])

    def test_invalid_or_duplicate_ids_fail_before_any_cold_extraction(self):
        with patch.object(mixed, "linux_matrix") as extract:
            for rows, message in (
                ([self.miss, self.miss], "Duplicate candidate identity"),
                ([{**self.miss, "candidate_id": self.hit["candidate_id"]}], "Invalid candidate identity"),
            ):
                with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                    mixed.mixed_points(rows, None, self.columns, self.index, {}, Path("/unused"))
            extract.assert_not_called()

    def test_cold_request_rejects_wrong_executable_pin(self):
        with TemporaryDirectory() as temp:
            cad = Path(temp)
            (cad / "bin").mkdir()
            (cad / "bin" / "yosys").write_bytes(b"wrong tool")
            pin = {"files_sha256": {"bin/yosys": "0" * 64}}
            with patch("os.sched_getaffinity", return_value={0}, create=True):
                with self.assertRaisesRegex(ValueError, "Linux descriptor tool file differs"):
                    mixed.linux_matrix([self.miss], pin, cad)


if __name__ == "__main__":
    unittest.main()
