"""Check the PACE receipts without running native tools or opening new builds."""

import json
import statistics
import sys
import tempfile
import unittest
from argparse import Namespace
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_qrduino_pilot as pilot
from profile_fusion_shifts import collect

NATIVE = pilot.study.OUT / "native"


class QrduinoReceipts(unittest.TestCase):
    def test_recreate_frozen_choices_before_opening_cores(self):
        spec = pilot.load(pilot.SPEC)
        req = pilot.load(NATIVE / "requests.json")
        self.assertEqual(req["placement_sha256"], pilot.sha(NATIVE / "placement.csv"))
        self.assertEqual(req["pilot_spec_sha256"], pilot.sha(pilot.SPEC))
        placement = pilot.rows(NATIVE / "placement.csv")
        frozen = json.loads(pilot.archived(spec, spec["candidate_path"]))
        self.assertEqual([r["formula"] for r in placement], [r["formula"] for r in frozen])
        self.assertEqual(len(frozen), 124)
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            for name in ("v1", "resource"):
                (tmp / name).write_bytes(
                    pilot.archived(spec, spec["prediction_path"].replace("v1.json", name + ".json"))
                )
            pilot.study.rank(
                Namespace(
                    placement=NATIVE / "placement.csv",
                    program="qrduino",
                    cap=spec["primary_integrated_cap_lut4"],
                    builds=spec["builds_per_policy"],
                    original_points=tmp / "v1",
                    resource_points=tmp / "resource",
                    output=tmp / "rank",
                )
            )
            regenerated = pilot.load(tmp / "rank")
            self.assertEqual(regenerated, {k: req[k] for k in regenerated})

    def test_shift_trace_reads_operand_before_writeback(self):
        # x2 holds 6 before the window. sra x2,x1,x2 overwrites the shift register.
        trace = StringIO(
            "core 0: 3 0x20 (0x00600113) x2 0x6\n"
            "core 0: 3 0x24 (0xc02021f3) x3 0x7\n"
            "core 0: 3 0x28 (0x4020d133) x2 0x0\n"
            "core 0: 3 0x2c (0xc02021f3) x3 0x9\n"
        )
        count, pcs = collect(trace, {0x28})
        self.assertEqual(count, 1)
        self.assertEqual(pcs[0x28], {6: 1})

    def test_physical_union_and_scores(self):
        requests = NATIVE / "requests.json"
        req = pilot.load(requests)
        stock = pilot.load(NATIVE / "stock.json")
        outcome = pilot.load(NATIVE / "pilot.json")
        distinct = {
            pilot.study.singleton_id(c["formula"])
            for name in ("area_merit", "frequency")
            for c in req["policies"][name]
        }
        self.assertEqual(len(distinct), outcome["physical_builds"])
        self.assertLessEqual(len(distinct), 6)
        seeds = set(map(str, range(1, 11)))
        self.assertEqual(set(stock["stock_clock_mhz"]), seeds)
        base = stock["stock"]["qrduino"]
        self.assertEqual(int(base["instret"]), int(base["spike_instret"]))
        for method, choices in req["policies"].items():
            best = 1.0
            attempts = outcome["policies"][method]["attempts"]
            self.assertEqual([r["formula"] for r in attempts], [r["formula"] for r in choices])
            for choice, attempt in zip(choices, attempts):
                core = pilot.study.singleton_id(choice["formula"])
                if core in distinct:
                    r = pilot.load(NATIVE / (core + ".json"))
                    self.assertEqual(r["candidate_id"], choice["candidate_id"])
                    self.assertEqual(r["request_sha256"], pilot.sha(requests))
                    self.assertEqual(r["status"], attempt["status"])
                    if r["status"] == "verified":
                        self.assertTrue(r["verified"] and r["stock_unchanged"])
                        self.assertTrue(all(run["ok"] for run in r["micro"]["runs"].values()))
                        self.assertEqual(set(r["fmax_mhz"]), seeds)
                        expected = (
                            int(base["cycles"])
                            / r["row"]["candidate_cycles"]
                            * min(1, statistics.median(r["fmax_mhz"].values()) / float(base["fmax_mhz"]))
                        )
                        self.assertEqual(attempt["speedup"], round(expected, 4))
                        if r["luts"]["engine"] - int(base["luts"]) <= req["cap"]:
                            best = max(best, round(expected, 4))
                else:
                    self.assertEqual(attempt["status"], "unmeasured")
                self.assertEqual(attempt["best_verified_so_far"], best)
            self.assertEqual(best, outcome["policies"][method]["best_verified"])


if __name__ == "__main__":
    unittest.main()
