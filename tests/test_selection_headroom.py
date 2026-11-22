import csv
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import replay_selection_headroom as study


def candidate(identity, saved, formula="andi(addi(in0,1),255)"):
    return study.archive.Candidate("p", formula, identity, 1, saved, saved, None, 2)


class SelectionHeadroom(unittest.TestCase):
    def test_live_history_requires_the_firmware_placement_used_for_selection(self):
        shift = candidate("shift", 10, "andi(sra(in0,in1),1)")
        pending = {"candidate_id": shift.identity}
        for retained in (False, True):
            matched = {**pending, "retained_input_root": retained}
            decision = study.live_decision([shift], 1000, 100, 1, [matched], upper_bound=True,
                                           retained_input_root=retained)
            self.assertEqual(decision["status"], "awaiting_outcome")
            self.assertAlmostEqual(decision["pending_request"]["gate_estimated_cycle_only_speedup"], 1000 / 880)
            with self.assertRaisesRegex(ValueError, "placement modes"):
                study.live_decision([shift], 1000, 100, 1, [matched], retained_input_root=not retained)
        self.assertFalse(study.cycle.retained_input_placement([{}]))
        self.assertTrue(study.cycle.retained_input_placement([{"retained_input_root": "True"}]))
        with self.assertRaisesRegex(ValueError, "placement mode"):
            study.cycle.retained_input_placement([{}, {"retained_input_root": "True"}])

    def test_shift_headroom_maximizes_operand_and_duplicate_cost(self):
        from hw.engine.cycle_cost import cycles_per_fusion, shift_steps

        # One additional real instruction could be either the addition or the shift.
        expr = "add(add(addi(in0,1),addi(in0,1)),add(srl(in0,in1),srl(in0,in1)))"
        self.assertEqual(cycles_per_fusion(expr, 6, upper_bound=True), 4 * 3 + 2 * 14 - 5)
        self.assertEqual(max(map(shift_steps, range(32))), 10)
        shift = candidate("shift", 10, "andi(sra(in0,in1),1)")
        picked, _ = study.next_build([shift], 1000, 1.1, upper_bound=True)
        self.assertEqual(picked, shift)
        picked, skips = study.next_build([shift], 1000, 1.2, upper_bound=True)
        self.assertIsNone(picked)
        self.assertAlmostEqual(skips[0]["estimated_cycle_only_speedup"], 1000 / 880)

    def test_skip_prefix_and_keep_equal_estimate(self):
        small, equal = candidate("small", 10), candidate("equal", 100)
        pick, skipped = study.next_build([small, equal], 1000, 1000 / 900)
        self.assertEqual(pick, equal)
        self.assertEqual([row["candidate_id"] for row in skipped], ["small"])
        self.assertEqual(skipped[0]["estimated_cycle_only_speedup"], 1000 / 990)

    def test_preserve_order_without_comparable_estimate(self):
        small = candidate("small", 10)
        unknown = candidate("shift", 1, "andi(sra(in0,in1),1)")
        invalid = candidate("invalid", 1000)
        for choices, stock, incumbent in (
            ([small, unknown], 1000, 1.0), ([small, unknown], None, 1.1),
            ([unknown, small], 1000, 1.1), ([invalid, small], 1000, 1.1),
        ):
            with self.subTest(choices=choices, stock=stock, incumbent=incumbent):
                self.assertEqual(study.next_build(choices, stock, incumbent), (choices[0], []))

    def test_unverified_and_infeasible_builds_cannot_prune(self):
        choices = [candidate("failed", 10), candidate("large", 10), candidate("feasible", 10)]
        calls = []

        def measure(pick):
            calls.append(pick.identity)
            return {"formula": pick.formula, "candidate_id": pick.identity, "build": pick.identity,
                    "verified": pick.identity != "failed",
                    "lut_delta": 150 if pick.identity == "large" else 50, "speedup": 1.1}

        replay = study.run_policy(choices, 1000, 100, 3, measure, adaptive=True)
        self.assertEqual(calls, ["failed", "large", "feasible"])
        self.assertEqual((replay["failed"], replay["infeasible"], replay["selected"]), (1, 1, "feasible"))

    def test_stop_on_unmeasured_backfill(self):
        choices = [candidate("winner", 200), candidate("skip", 10),
                   candidate("unknown", 150), candidate("unreached", 200)]
        calls = []

        def measure(pick):
            calls.append(pick.identity)
            if pick.identity == "unknown":
                return None
            return {"formula": pick.formula, "candidate_id": pick.identity, "build": pick.identity,
                    "verified": True, "lut_delta": 50, "speedup": 1.1}

        replay = study.run_policy(choices, 1000, 100, 3, measure, adaptive=True)
        self.assertEqual(calls, ["winner", "unknown"])
        self.assertEqual(replay["covered"], 1)
        self.assertEqual(replay["observed_best_speedup"], 1.1)
        self.assertIsNone(replay["speedup"])
        self.assertFalse(replay["complete"])

    def test_live_actions_and_allowance(self):
        winner, low, backfill = candidate("winner", 200), candidate("low", 10), candidate("backfill", 200)
        choices = [winner, low, backfill]
        one = study.live_decision(choices, 1000, 100, 2, [])
        self.assertEqual(one["status"], "request_build")
        self.assertEqual(one["next_request"]["candidate_id"], "winner")
        self.assertEqual(one["unrequested_build_slots"], 2)

        history = [{"candidate_id": "winner", "verified": True, "lut_delta": 80, "speedup": 1.1}]
        two = study.live_decision(choices, 1000, 100, 2, history)
        self.assertEqual(two["next_request"]["candidate_id"], "backfill")
        self.assertEqual(two["unrequested_build_slots"], 1)
        self.assertEqual([r["candidate_id"] for r in two["skipped"]], ["low"])

        history.append({"candidate_id": "backfill"})
        pending = study.live_decision(choices, 1000, 100, 2, history)
        self.assertEqual(pending["status"], "awaiting_outcome")
        self.assertEqual(pending["pending_request"]["candidate_id"], "backfill")
        self.assertEqual(pending["requests_already_made"], 2)
        self.assertEqual(pending["outcomes_available"], 1)
        self.assertEqual(pending["unrequested_build_slots"], 0)
        self.assertEqual(pending["observed_best_speedup"], 1.1)

        history[-1]["verified"] = False
        done = study.live_decision(choices, 1000, 100, 2, history)
        self.assertEqual((done["status"], done["stopping_reason"], done["selected"]),
                         ("complete", "allowance_exhausted", "winner"))

    def test_live_refuses_inconsistent_history(self):
        choices = [candidate("first", 200), candidate("second", 20)]
        with self.assertRaisesRegex(ValueError, "must match requested candidate first"):
            study.live_decision(choices, 1000, 100, 3, [{"candidate_id": "second"}])
        with self.assertRaisesRegex(ValueError, "pending outcome must be the last"):
            study.live_decision(choices, 1000, 100, 3,
                                [{"candidate_id": "first"}, {"candidate_id": "second"}])

    def test_live_ingests_staged_stop_with_no_routed_label(self):
        first, second = candidate("first", 200), candidate("second", 20)
        receipt = {"candidate_id": first.identity, "program": "p", "cap": 100, "incumbent": 1.0,
                   "build": study.cycle.singleton_id(first.formula), "formula": first.formula, "stock_cycles": 1000,
                   "stock_mhz": "60.00", "cycles": 1001, "lut_delta": None, "seed_mhz": [],
                   "action": "stop_cycles"}
        result = study.live_decision([first, second], 1000, 100, 2, [receipt])
        self.assertEqual(result["next_request"]["candidate_id"], "second")
        self.assertEqual(result["completed_stages"][0]["outcome"], "stop_cycles")
        self.assertEqual(result["observed_best_speedup"], 1.0)
        with self.assertRaisesRegex(ValueError, "differs from measured"):
            study.live_decision([first, second], 1000, 100, 2, [{**receipt, "cycles": 900}])
        with self.assertRaisesRegex(ValueError, "another decision"):
            study.live_decision([first, second], 1000, 100, 2, [{**receipt, "incumbent": 1.1}])


    def test_same_sha_cycles_cannot_bind_to_a_different_stock_clock(self):
        program, cap = "nettle-sha256", 250
        root = study.archive.ROOT
        measurement = json.loads((root / "results/cpu-node-pace/measurement/measurement.json").read_text())
        stock = measurement["cores"]["stock"]
        measured = measurement["cores"]["incumbent"]
        historical = study.read_stock_baseline(root / "hw/results/baseline.csv", program)
        stock_cycles = measured["report"]["programs"][program]["baseline_cycles"]
        self.assertEqual(stock_cycles, int(historical["cycles"]))
        formula = measured["formula"]
        identity = study.archive.candidate_id(program, formula)
        pick = study.archive.Candidate(program, formula, identity, 1, 24, 182400, None, measured["size"])
        receipt = {
            "action": "completed", "program": program, "cap": cap, "build": measured["build"],
            "formula": formula, "candidate_id": identity, "incumbent": 1.0, "verified": True,
            "stock_cycles": stock_cycles, "stock_mhz": stock["median_mhz"],
            "cycles": measured["report"]["programs"][program]["cycles"],
            "lut_delta": measured["lut_delta"],
            "seed_mhz": [measured["seed_mhz"][str(seed)] for seed in range(1, 11)],
            "speedup": measured["report"]["rows"][0]["speedup"],
        }

        # Matching the older cycle count alone would elevate the local fragment
        # against a baseline that used a lower clock.
        wrong_clock = float(historical["fmax_mhz"])
        stale = {**receipt, "stock_mhz": historical["fmax_mhz"],
                 "speedup": round(stock_cycles / receipt["cycles"] * measured["median_mhz"] / wrong_clock, 4)}
        self.assertEqual(stale["speedup"], 1.0216)
        self.assertEqual(study.live_decision([pick], stock_cycles, cap, 1, [stale])["selected"], identity)
        with TemporaryDirectory() as work:
            csv_path = Path(work) / "stock.csv"
            with csv_path.open("w", newline="") as stream:
                fields = ["benchmark", "cycles", "fmax_mhz", "match"]
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerow({"benchmark": program, "cycles": stock_cycles,
                                 "fmax_mhz": stock["median_mhz"], "match": "True"})
            matched = study.read_stock_baseline(csv_path, program)
        with self.assertRaisesRegex(ValueError, "stock clock differs"):
            study.live_decision([pick], stock_cycles, cap, 1, [stale], stock_mhz=matched["fmax_mhz"])
        correct = study.live_decision([pick], stock_cycles, cap, 1, [receipt], stock_mhz=matched["fmax_mhz"])
        self.assertEqual(receipt["speedup"], 0.9983)
        self.assertEqual((correct["selected"], correct["observed_best_speedup"]), (None, 1.0))
        with self.assertRaisesRegex(ValueError, "speedup differs"):
            study.live_decision([pick], stock_cycles, cap, 1, [{**receipt, "speedup": 1.5}],
                                stock_mhz=matched["fmax_mhz"])
        with self.assertRaisesRegex(ValueError, "ten-seed"):
            study.live_decision([pick], stock_cycles, cap, 1, [{**receipt, "seed_mhz": receipt["seed_mhz"][:9]}],
                                stock_mhz=matched["fmax_mhz"])


if __name__ == "__main__":
    unittest.main()
