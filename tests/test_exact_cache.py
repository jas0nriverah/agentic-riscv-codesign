"""Exact-cache row identity, order and fail-closed behavior."""
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/pace-research/exact_cache.py"
SPEC = importlib.util.spec_from_file_location("exact_cache", SCRIPT)
cache = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cache)


class ExactCacheTests(unittest.TestCase):
    def test_resolution_preserves_order_and_distinct_program_ids(self):
        a = cache.candidate("one", "add(in0,in1)")
        b = cache.candidate("two", "add(in0,in1)")
        c = cache.candidate("one", "sub(in0,in1)")
        rows = [c, a, b]
        index = {a["formula"]: [1, 2], c["formula"]: [3, 4]}
        result = cache.resolve(rows, ["one", "two"], index)
        self.assertEqual([x["candidate_id"] for x in result["records"]], [r["candidate_id"] for r in rows])
        self.assertEqual([x["values"] for x in result["records"]], [[3, 4], [1, 2], [1, 2]])

    def test_misses_duplicates_and_wrong_identity_fail_closed(self):
        valid = cache.candidate("one", "add(in0,in1)")
        miss = cache.candidate("one", "sub(in0,in1)")
        index = {valid["formula"]: [1]}
        for rows, reason in (
            ([valid, miss], "No exact release descriptor"),
            ([valid, valid], "Duplicate candidate identity"),
            ([{**valid, "candidate_id": miss["candidate_id"]}], "Invalid candidate identity"),
            ([{**valid, "formula": "add(in0, in1)"}], "Invalid candidate identity"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                cache.resolve(rows, ["a"], index)

    def test_all_columns_and_cache_keys_are_verified(self):
        first = {"formula": "add(in0,in1)", "key": "expected", "values": [1.0, 2.0]}

        def index(second, schema=("a", "b")):
            docs = [("first", {"columns": ["a", "b"], "records": [first]}),
                    ("second", {"columns": list(schema), "records": [second]})]
            return cache.index_features(docs, ["a", "b"], lambda formula, row: {"key": "expected"})

        self.assertEqual(index(first), {first["formula"]: first["values"]})
        for row, columns, reason in (
            ({**first, "values": [1.0, 3.0]}, ("a", "b"), "Conflicting full feature vector"),
            ({**first, "key": "stale"}, ("a", "b"), "Feature cache key"),
            (first, ("b", "a"), "Full ordered feature schema"),
            ({**first, "values": [1.0, float("nan")]}, ("a", "b"), "Invalid feature row"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                index(row, columns)


if __name__ == "__main__":
    unittest.main()
