import csv
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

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

    def test_stock_profile_rank_reuses_integrated_priority_and_checks_receipts(self):
        variable = "add(in0,sll(in1,in0))"
        fixed = "add(in0,slli(in1,2))"
        frequent = "add(in0,xor(in1,in0))"
        over_cap = "add(in0,mul(in1,in0))"
        identity = {f: archive.candidate_id("test", f) for f in (variable, fixed, frequent, over_cap)}

        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            args = Namespace(
                program="test", placement=work / "placement.csv",
                original_points=work / "original.json", resource_points=work / "resource.json",
                output=work / "rank.json", cap=100, builds=3, stock_cycles=500,
                stock_cycle_profile=None, stock_profile_receipt=None,
            )
            fields = (
                "program", "formula", "rank", "size", "finder_saved", "placeable_sites_executed",
                "placeable_saved", "finder_sites", "gap", "gap_reasons",
            )
            with args.placement.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(fields)
                for rank, (formula, saved) in enumerate(
                    ((variable, 8), (fixed, 8), (frequent, 9), (over_cap, 20)), 1
                ):
                    writer.writerow(("test", formula, rank, 2, saved, 1, saved, 1, 0, ""))
            points = [
                {
                    "benchmark": "test", "formula": formula, "candidate_id": candidate,
                    "target": "isolated iCE40 mapped SB_LUT4 count",
                    "predicted_lut4": 200 if formula == over_cap else 50,
                }
                for formula, candidate in identity.items()
            ]
            for path in (args.original_points, args.resource_points):
                study.write_json(path, points)
            binding = {
                "program": "test", "configuration": archive.CONFIG,
                "placement_sha256": archive.digest(args.placement.read_bytes()),
                "stock_image_sha256": "1" * 64, "stock_trace_sha256": "2" * 64,
                "candidates_sha256": "3" * 64,
            }
            source_path = work / "source.json"
            window = {"instret_start": 100, "instret_stop": 201, "trace_instructions": 100}
            study.write_json(source_path, {
                **binding, "schema": study.PROFILE_SOURCE_SCHEMA, "trace_window": window,
            })
            profile = {
                **binding, "schema": study.PROFILE_SCHEMA, "status": "verified",
                "stock_receipt_sha256": archive.digest(source_path.read_bytes()),
                "trace_window": window,
                "candidates": {
                    candidate: {
                        "formula": formula, "size": 2, "executed_sites": 1,
                        "saved": {frequent: 9, over_cap: 20}.get(formula, 8),
                        "status": "abstained", "reason": "no register shift",
                    }
                    for formula, candidate in identity.items()
                },
            }
            row = profile["candidates"][identity[variable]]
            del row["reason"]
            row.update(status="profiled", shift_amount_histogram=[8] + [0] * 31)
            profile_path = work / "profile.json"
            study.write_json(profile_path, profile)

            with (
                patch.object(study, "overhead_fold", return_value=(0, [])),
                patch.object(study, "isolated_training_labels", return_value={}),
            ):
                study.rank(args)
                original = json.loads(args.output.read_text())
                args.stock_cycle_profile, args.stock_profile_receipt = profile_path, source_path
                study.rank(args)
                result = json.loads(args.output.read_text())
                for policy, picks in original["policies"].items():
                    self.assertEqual(result["policies"][policy], picks)
                self.assertEqual(
                    [p["formula"] for p in original["policies"]["integrated_cycle"]],
                    [frequent, variable, fixed],
                )
                picks = result["policies"][study.PROFILE_POLICY]
                self.assertEqual([p["formula"] for p in picks], [frequent, fixed, variable])
                self.assertEqual(picks[-1]["estimated_cycles_saved"], 16)
                self.assertEqual(picks[-1]["break_even_clock_drop_fraction"], 16 / 500)
                args.builds = 1
                study.rank(args)
                self.assertEqual(
                    json.loads(args.output.read_text())["policies"][study.PROFILE_POLICY], picks[:1]
                )
                args.builds = 3
                args.stock_profile_receipt = None
                with self.assertRaisesRegex(ValueError, "requires a matched stock receipt"):
                    study.rank(args)
                args.stock_profile_receipt = source_path

                profile["stock_trace_sha256"] = "4" * 64
                study.write_json(profile_path, profile)
                with self.assertRaisesRegex(ValueError, "selected stock receipt"):
                    study.rank(args)
                profile["stock_trace_sha256"] = binding["stock_trace_sha256"]
                row["shift_amount_histogram"][0] = 7
                study.write_json(profile_path, profile)
                with self.assertRaisesRegex(ValueError, "Invalid stock shift histogram"):
                    study.rank(args)
                row["shift_amount_histogram"][0] = 8

                abstained = {
                    key: value for key, value in profile.items()
                    if key not in (*study.PROFILE_INPUTS, "stock_receipt_sha256", "trace_window")
                }
                abstained.update(status="abstained", reason="stock commits unavailable")
                abstained["candidates"] = {
                    **profile["candidates"],
                    identity[variable]: {
                        key: value for key, value in row.items() if key != "shift_amount_histogram"
                    } | {"status": "abstained", "reason": "stock commits unavailable"},
                }
                args.stock_profile_receipt = None
                study.write_json(profile_path, abstained)
                study.rank(args)
                result = json.loads(args.output.read_text())
                self.assertEqual(
                    result["policies"][study.PROFILE_POLICY], result["policies"]["integrated_cycle"]
                )
                self.assertEqual(result["stock_cycle_profile_input"]["status"], "abstained")

                args.stock_profile_receipt = source_path
                study.rank(args)
                self.assertEqual(json.loads(args.output.read_text()), result)
                study.write_json(profile_path, profile)
                args.placement.write_bytes(args.placement.read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, "selection snapshot"):
                    study.rank(args)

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
