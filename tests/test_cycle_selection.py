import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import replay_cycle_selection as study

from hw.engine.cycle_cost import cycles_per_fusion, estimated_cycles_saved, shift_steps

archive = study.archive


class CycleSelection(unittest.TestCase):
    def test_core_schedule(self):
        self.assertEqual([shift_steps(n) for n in (0, 3, 4, 31, 32)], [0, 3, 1, 10, 0])
        self.assertEqual(cycles_per_fusion("add(in0,slli(in1,2))", 2), 4)
        self.assertEqual(cycles_per_fusion("add(in0,sll(in1,in0))", 2), 7)
        self.assertEqual(cycles_per_fusion("add(in0,mulhu(in1,in1))", 2), 70)
        f = "add(xor(in0,in1),xor(in0,in1))"
        self.assertEqual(estimated_cycles_saved(f, 2, 8), 8)
        self.assertEqual(estimated_cycles_saved(f, 3, 8), 16)
        with self.assertRaises(ValueError):
            estimated_cycles_saved(f, 3, 7)

    def test_public_order_and_unseen_failures(self):
        C = archive.Candidate
        small = C("p", "add(in0,slli(in1,2))", "small", 1, 1, 12, 20, 2, 60)
        large = C("p", "mul(in0,addi(in1,3))", "large", 2, 1, 12, 20, 2, 900)
        for reverse in (False, True):
            pool = [small, large] if not reverse else [large, small]
            self.assertEqual(archive.ranking(pool, "cycle_tiebreak", 250), [large, small])
            for hidden_speedup in (0.5, 4.0):
                labels = {"small": 1.1, "large": hidden_speedup}
                calls = []

                def measure(c, calls=calls, labels=labels):
                    calls.append(c.identity)
                    return {
                        "candidate_id": c.identity,
                        "formula": c.formula,
                        "verified": True,
                        "lut_delta": 80,
                        "speedup": labels[c.identity],
                    }

                result = archive.trial(pool, "integrated_cycle", 250, 1, measure)
                self.assertEqual(calls, ["small"])
                self.assertEqual(result["speedup"], 1.1)

    def test_fold_drops_shared_and_target_before_open(self):
        def row(p, f, area):
            return {
                "program": p,
                "formula": f,
                "build": study.singleton_id(f),
                "status": "ok",
                "lut_delta": area,
                "verified": "True",
                "stock_unchanged": "True",
                "micro_ok": "True",
            }

        shared, other = "add(in0,in1)", "xor(in0,in1)"
        seen = [
            row("target", shared, "hidden"),
            row("other", shared, "hidden"),
            row("other", other, 70),
            row("third", other, 70),
        ]
        result, support = study.overhead_fold("target", {shared}, seen, {shared: 2000, other: 22})
        self.assertEqual((result, len(support)), (48, 1))
        self.assertEqual(study.overhead_fold("target", {shared, other}, seen, {}), (None, []))

    def test_replay_and_original_comparators(self):
        historical = json.loads((archive.ROOT / "results/pace-hardware-selection/decisions.json").read_text())
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            study.replay(path)
            for p in path.iterdir():
                self.assertEqual(p.read_bytes(), (study.OUT / p.name).read_bytes())
            rows = json.loads((path / "decisions.json").read_text())["decisions"]
            self.assertEqual(len(rows), 256)
            base = [x for x in rows if x["policy"] in ("frequency", "area_merit")]
            for old, new in zip(historical, base):
                for key in new:
                    self.assertEqual(new[key], old[key], key)
            inv = archive.public_inventory()
            for p, fold in json.loads((path / "folds.json").read_text()).items():
                family = {c.formula for c in inv if c.program == p}
                training = fold["training_cores"]
                self.assertTrue(all(r["formula"] not in family for r in training))
                self.assertEqual(len({r["build"] for r in training}), len(training))


if __name__ == "__main__":
    unittest.main()
