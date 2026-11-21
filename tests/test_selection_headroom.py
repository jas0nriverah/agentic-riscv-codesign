import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import replay_selection_headroom as study


def candidate(identity, saved, formula="andi(addi(in0,1),255)"):
    return study.archive.Candidate("p", formula, identity, 1, saved, saved, None, 2)


class SelectionHeadroom(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
