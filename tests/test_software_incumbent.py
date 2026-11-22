import unittest

from hw.engine.cycle_cost import software_cycle_headroom


class SoftwareIncumbentTests(unittest.TestCase):
    def test_prior_firmware_requires_strict_improvement_over_software(self):
        for saved, could_win in ((99, False), (100, False), (101, True)):
            with self.subTest(saved=saved):
                self.assertEqual(software_cycle_headroom(1000, 900, saved), {
                    "optimistic_candidate_cycles": 1000 - saved,
                    "required_clock_ratio": (1000 - saved) / 900,
                    "could_beat_software_at_stock_clock": could_win,
                })

    def test_new_firmware_uses_its_own_measured_cycles(self):
        old = software_cycle_headroom(1000, 900, 99)
        new = software_cycle_headroom(900, 900, 99)
        self.assertFalse(old["could_beat_software_at_stock_clock"])
        self.assertTrue(new["could_beat_software_at_stock_clock"])
        self.assertEqual(new["optimistic_candidate_cycles"], 801)
        self.assertFalse(software_cycle_headroom(900, 900, 0)["could_beat_software_at_stock_clock"])

    def test_cycle_comparison_stays_exact_when_display_ratio_rounds_to_one(self):
        stock_cycles = 10**18
        result = software_cycle_headroom(stock_cycles, stock_cycles, 1)
        self.assertEqual(result["required_clock_ratio"], 1)
        self.assertTrue(result["could_beat_software_at_stock_clock"])

    def test_reject_invalid_cycle_comparisons(self):
        for cycles in ((0, 0, 0), (1000, 0, 10), (900, 1000, 10),
                       (1000, 900, -1), (1000, 900, 1000), (1000, 900, True), (1000, 900.0, 10)):
            with self.subTest(cycles=cycles), self.assertRaisesRegex(ValueError, "Invalid comparable"):
                software_cycle_headroom(*cycles)


if __name__ == "__main__":
    unittest.main()
