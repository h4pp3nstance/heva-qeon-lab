"""Pure progression math (Fase 5a): thresholds, stepping, multi-level gains."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.progression import apply_exp, load_level_thresholds, step_level  # noqa: E402

THRESHOLDS = [0, 100, 300, 0, 500]  # index = current level, as in list_level rows


class ApplyExpTest(unittest.TestCase):
    def test_multi_level_gain(self):
        # Combat semantics (positive_only=False): the zero-cost row at
        # index 3 is walked through, so 450 EXP climbs 1 -> 4.
        level, exp, gained = apply_exp(1, 0, 450, THRESHOLDS)
        self.assertEqual((level, exp), (4, 50))
        self.assertEqual(gained, [2, 3, 4])

    def test_no_gain_no_level(self):
        self.assertEqual(apply_exp(1, 10, 50, THRESHOLDS), (1, 60, []))

    def test_positive_only_stops_at_zero_threshold(self):
        # Quest driver semantics: a zero-cost row stops the loop.
        self.assertEqual(
            apply_exp(3, 600, 0, THRESHOLDS, positive_only=True), (3, 600, []))

    def test_combat_semantics_walk_through_zero_threshold(self):
        # ZoneCombat semantics (no guard): zero cost still levels,
        # bounded by the table end.
        self.assertEqual(apply_exp(3, 600, 0, THRESHOLDS), (4, 600, [4]))

    def test_table_bound_stops(self):
        level, exp, gained = apply_exp(4, 0, 10_000, THRESHOLDS)
        self.assertEqual(level, 4)
        self.assertEqual(gained, [])

    def test_step_level_none_below_threshold(self):
        self.assertIsNone(step_level(1, 99, THRESHOLDS))
        self.assertEqual(step_level(1, 100, THRESHOLDS), (2, 0))


class ThresholdsTableTest(unittest.TestCase):
    def test_real_table_shape(self):
        thresholds = load_level_thresholds()
        self.assertEqual(thresholds[0], 0)
        self.assertEqual(sum(thresholds[1:30]), 8_868_730)


if __name__ == "__main__":
    unittest.main()
