import json
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import constant_multiply_probe as probe
import replay_cycle_selection as study

archive = study.archive
OUT = archive.ROOT / "results/pace-targeted-area"


class TargetedScreen(unittest.TestCase):
    def test_operand_dependency_and_prefix(self):
        f = "mul(in0,addi(lui(1103515648),-403))"
        self.assertTrue(probe.constant_multiply(f))
        self.assertTrue(probe.constant_multiply("addi(mulhu(lui(1024),in1),1)"))
        for unrelated in ("mul(in0,addi(in1,84))", "mul(lui(8),lui(4))", "slli(in0,4)"):
            self.assertFalse(probe.constant_multiply(unrelated))

        def candidate(formula, saved, size):
            return archive.Candidate("p", formula, archive.candidate_id("p", formula), 1, 1, saved, 50, size, 50)

        pool = [candidate(f, 60, 3), candidate("mul(in0,addi(0,84))", 40, 2)]
        for outcome in (
            {"status": "failed"},
            {"status": "unavailable"},
            {"status": "ok", "isolated_lut4": 500},
        ):
            queried = []

            def acquire(formula, outcome=outcome, queried=queried):
                queried.append(formula)
                return outcome

            revised, _ = probe.screen(pool, 250, 1, 46, acquire)
            self.assertEqual(queried, [f])
            self.assertEqual(revised[1], pool[1])
            self.assertEqual(revised[0].integrated_prediction, 546 if outcome["status"] == "ok" else 50)
            self.assertEqual(pool[0].integrated_prediction, 50)

    def test_offline_replay_matches_all_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.json"
            study.replay_screen(path, probe.ProbeCache(OUT / "probes"))
            self.assertEqual(path.read_bytes(), (OUT / "decisions.json").read_bytes())
            original = json.loads((study.OUT / "decisions.json").read_text())["decisions"]
            before = {
                (r["program"], r["cap"], r["allowance"]): r
                for r in original
                if r["policy"] == "integrated_cycle"
            }
            runs = json.loads(path.read_text())["decisions"]
            self.assertEqual(len(runs), 64)
            for r in runs:
                old = before[r["program"], r["cap"], r["build_allowance"]]
                self.assertTrue(all(old[k] == v for k, v in r["before"].items()))

    def test_live_ud_request_and_stock_tolerance(self):
        stock = json.loads((OUT / "ud-stock.json").read_text())
        self.assertEqual(stock["pace_core"]["instret"], stock["spike"]["instret_delta"])
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for model in ("v1", "resource"):
                blob = subprocess.check_output(
                    [
                        "git",
                        "show",
                        f"{study.MODEL_REV}:results/2026-10-13-prospective/transfer/inference/{model}.json",
                    ],
                    cwd=archive.ROOT,
                )
                self.assertEqual(archive.digest(blob), stock["historical_prediction_sha256"][model])
                (work / model).write_bytes(blob)
            args = Namespace(
                program="ud",
                placement=OUT / "ud-placement.csv",
                cap=250,
                builds=3,
                yosys=None,
                original_points=work / "v1",
                resource_points=work / "resource",
                output=work / "out",
            )
            for receipts, cycles, artifact in (
                (work / "empty", None, "ud-before-map.json"),
                (OUT / "probes", stock["pace_core"]["window_cycles"], "ud-requests.json"),
            ):
                args.probe_cache, args.stock_cycles = receipts, cycles
                study.rank(args)
                self.assertEqual(args.output.read_bytes(), (OUT / artifact).read_bytes())
            result = json.loads(args.output.read_text())["policies"]["targeted_mapping"][1]
            self.assertAlmostEqual(result["break_even_clock_drop_fraction"], 56164 / 19017620)
