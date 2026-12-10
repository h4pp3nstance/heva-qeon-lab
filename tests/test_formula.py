"""The fitted basic-attack formula (formula.py) and its zone driver wiring.

Evidence anchors: heva_formula.as Cal_Damage (client archive) and the 25 Oct
live capture fit (144 flag-0 hits, player level 24, defender defence from
heva_npc.xtb column 18): implied attack totals sit on the same [189..205]
span for both beach rows when half defence is added back, and the balance
factor reads ~1.0 across the 24-vs-30 level gap.
"""

from pathlib import Path
import json
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402

SCENES = json.loads(lab.ZONE_SCENES.read_text())
STATS = json.loads(lab.TUTORIAL_NPC_STATS.read_text())
SCENE = SCENES["chico-beach03"]


class CalDamageFormulaTest(unittest.TestCase):
    """The pure arithmetic, pinned to the live capture's own boundaries."""

    def test_the_fitted_span_reproduces_both_live_rows(self):
        # Row 101 (defence 258): the live flag-0 hits spanned 60..76.
        damages = {atk: lab.basic_attack_damage(atk, 258)
                   for atk in range(lab.ZONE_ATTACK_MIN,
                                    lab.ZONE_ATTACK_MAX_EXCLUSIVE)}
        self.assertEqual(min(damages.values()), 60)
        self.assertEqual(max(damages.values()), 76)
        # Row 100 (defence 197): the live flag-0 hits spanned 90..106.
        damages = {atk: lab.basic_attack_damage(atk, 197)
                   for atk in range(lab.ZONE_ATTACK_MIN,
                                    lab.ZONE_ATTACK_MAX_EXCLUSIVE)}
        self.assertEqual(min(damages.values()), 90)
        self.assertEqual(max(damages.values()), 106)

    def test_ten_percent_floor_keeps_low_power_hits_alive(self):
        # Cal_Damage floors at 10% of the rolled attack power; a heavy defence
        # (level-58 goblin, 792) must not drive the hit to zero.
        self.assertEqual(lab.basic_attack_damage(205, 792), 20)
        self.assertEqual(lab.basic_attack_damage(189, 792), 18)

    def test_damage_never_goes_below_one(self):
        self.assertEqual(lab.basic_attack_damage(1, 792), 1)

    def test_the_roll_spans_min_to_max_minus_one(self):
        # iTot = atk_min + RANDOM(iMax - iMin), RANDOM(n) in [0, n-1].
        rng = random.Random(0)
        rolled = {lab.attack_total(rng, 189, 206) for _ in range(200)}
        self.assertEqual(min(rolled), 189)
        self.assertEqual(max(rolled), 205)
        self.assertEqual(len(rolled), 17)


class ZoneDamageRollTest(unittest.TestCase):
    def test_the_roll_subtracts_half_defence_and_books_the_pool(self):
        rng = random.Random(1)
        monster = {"def": 258, "hp": 1000, "max_hp": 1000}
        expected = []
        for _ in range(5):
            atk = lab.attack_total(rng, lab.ZONE_ATTACK_MIN,
                                   lab.ZONE_ATTACK_MAX_EXCLUSIVE)
            expected.append(lab.basic_attack_damage(atk, 258))
        check = random.Random(1)
        for damage in expected:
            self.assertEqual(lab.zone_damage_roll(monster, check),
                             (damage, False))
        self.assertEqual(monster["hp"], 1000 - sum(expected))

    def test_a_hit_equal_to_the_remaining_pool_kills(self):
        # Random(0).randrange(17) rolls 12 first, so the first zone hit is a
        # 189+12=201 attack -> floor(201 - 129) = 72 damage against row 101.
        monster = {"def": 258, "hp": 72, "max_hp": 81}
        damage, killing = lab.zone_damage_roll(monster, random.Random(0))
        self.assertEqual(damage, 72)
        self.assertTrue(killing)
        self.assertEqual(monster["hp"], 0)
