"""Shared mob primitives (Fase 5b): advance math and counter pacing."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.mob import advance_toward, counter_pacing  # noqa: E402


class AdvanceTowardTest(unittest.TestCase):
    def test_partial_step(self):
        self.assertEqual(advance_toward(0, 0, 100, 0, 10, 2.0), (20.0, 0.0, False))

    def test_arrival_clamps(self):
        self.assertEqual(advance_toward(0, 0, 100, 100, 1000, 1.0), (100.0, 100.0, True))

    def test_zero_distance_and_zero_step(self):
        self.assertEqual(advance_toward(5, 5, 5, 5, 10, 1.0), (5, 5, True))
        self.assertEqual(advance_toward(5, 5, 50, 5, 0, 1.0), (5, 5, False))
        self.assertEqual(advance_toward(5, 5, 50, 5, 10, 0.0), (5, 5, False))


class CounterPacingTest(unittest.TestCase):
    def test_zone_tenth_of_pool(self):
        self.assertEqual(
            counter_pacing(9869, 8, lab_threshold_hp=80, floor_value=24,
                           damage_divisor=10),
            (986, 3289))

    def test_tutorial_59_per_pool(self):
        self.assertEqual(
            counter_pacing(9869, 8, lab_threshold_hp=80, floor_value=24,
                           damage_per_9869=59),
            (59, 3289))

    def test_below_lab_pool_returns_fallback(self):
        self.assertEqual(
            counter_pacing(80, 8, lab_threshold_hp=80, floor_value=24,
                           damage_divisor=10),
            (8, 24))

    def test_scripted_probe_wins(self):
        self.assertEqual(
            counter_pacing(9869, 8, lab_threshold_hp=80, floor_value=24,
                           damage_divisor=10, scripted_damage=9869),
            (9869, 0))


if __name__ == "__main__":
    unittest.main()
