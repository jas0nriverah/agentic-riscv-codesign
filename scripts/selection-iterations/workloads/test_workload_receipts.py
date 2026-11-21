"""Check the receipt identities, exact PC counts and decision inputs."""

import csv
import gzip
import hashlib
import json
import struct
import unittest
from collections import Counter

from collect_embench_placement import PROGRAMS, ROOT

from hw.engine.cycle_cost import estimated_cycles_saved

RESULT = ROOT / "results/selection-iterations/workloads"


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


class WorkloadReceipts(unittest.TestCase):
    def test_complete_stock_trace_and_retained_site_counts(self):
        for program in PROGRAMS:
            with self.subTest(program=program):
                receipt = json.loads(
                    (RESULT / f"{program}-stock-and-sites.json").read_text()
                )
                observer = receipt["stock_observer"]
                compressed = (RESULT / observer["retained_trace_file"]).read_bytes()
                payload = gzip.decompress(compressed)
                self.assertEqual(sha(compressed), observer["retained_trace_sha256"])
                self.assertEqual(sha(payload), observer["roi_pcs_sha256"])
                self.assertEqual(receipt["stock"], observer["stock"])
                self.assertTrue(observer["reproduced_all_archived_finder_records"])
                self.assertEqual(len(payload) // 4, receipt["stock"]["instret"] - 1)
                runs = Counter(pc for (pc,) in struct.iter_unpack("<I", payload))
                self.assertEqual(len(runs), observer["distinct_executed_pcs"])
                csv_path = RESULT / f"{program}-placement.csv"
                self.assertEqual(
                    sha(csv_path.read_bytes()), receipt["placement_sha256"]
                )
                with csv_path.open(newline="") as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual(len(rows), receipt["linked_marked_images_byte_equal"])
                for row in rows:
                    sites = receipt["verified_placement_detail"].get(row["formula"], [])
                    self.assertEqual(
                        int(row["unmatched_static_legal_sites_with_unknown_runs"]), 0
                    )
                    for site in sites:
                        self.assertEqual(site["runs"], runs[int(site["pcs"][-1], 16)])
                    placed = [s for s in sites if s["status"] == "fused"]
                    self.assertEqual(len(placed), int(row["placeable_sites_executed"]))
                    self.assertEqual(
                        sum(s["runs"] * (int(row["size"]) - 1) for s in placed),
                        int(row["placeable_saved"]),
                    )

    def test_fixed_requests_reconcile_and_distinguish_attempt_two_only_for_sglib(self):
        for program in PROGRAMS:
            with self.subTest(program=program):
                requests = json.loads((RESULT / f"{program}-requests.json").read_text())
                self.assertEqual((requests["cap"], requests["allowance"]), (250, 2))
                base = (RESULT / f"{program}-base-predictions.json").read_bytes()
                self.assertEqual(
                    sha(base), requests["base_shadow_input"]["receipt_sha256"]
                )
                self.assertEqual(json.loads(base)["missing_formulas"], [])
                self.assertTrue(requests["placement_counts_complete_for_archived_pool"])
                policies = requests["policies"]
                self.assertEqual(
                    policies["integrated_cycle"][0]["formula"],
                    policies["frequency"][0]["formula"],
                )
                self.assertEqual(
                    policies["integrated_cycle"][1]["formula"]
                    == policies["frequency"][1]["formula"],
                    program == "picojpeg",
                )
                for policy in policies.values():
                    for entry in policy:
                        estimated = estimated_cycles_saved(
                            entry["formula"], entry["size"], entry["saved"]
                        )
                        self.assertEqual(estimated, entry["estimated_cycles_saved"])
                        self.assertAlmostEqual(
                            estimated / requests["stock_cycles"],
                            entry["break_even_clock_drop_fraction"],
                        )


if __name__ == "__main__":
    unittest.main()
