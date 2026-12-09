"""Combat outside the tutorial: swings resolved from a zone's own spawn table.

After the final warp the character stands in Chico_Beach03, where the tutorial
driver is silent because it only arms for map 36. These tests pin the
replacement responder: the world id the client was given maps back to the
catalog row, a swing rolls the client's own Cal_Damage fit (formula.py:
attack total minus half the row's defence), the killing hit is flagged and
the kill pays the row's experience as S2C 0x5a. The beach's first pool row
(echinoid, 81 HP) dies to a single fitted swing, so the kill path here rides
the first hit instead of the three-swing tutorial pacing.
"""

from pathlib import Path
import json
import math
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import interactive_server as lab  # noqa: E402
from labserver.constants import TABLES  # noqa: E402

TABLES_PRESENT = (TABLES / "list_level.xtb").is_file()

SCENES = json.loads(lab.ZONE_SCENES.read_text())
STATS = json.loads(lab.TUTORIAL_NPC_STATS.read_text())
SCENE = SCENES["chico-beach03"]


def pack_position(x, z, y, heading=0):
    value = ((heading & 0x1FF) | ((x & 0x7FFFF) << 9) | ((z & 0x7FFFF) << 28)
             | ((y & 0x1FFFF) << 47))
    return value.to_bytes(8, "little")


def swing_frame(packed, target=None, combo=0):
    body = bytes([combo]) + packed + (0x0083).to_bytes(2, "little")
    if target is not None:
        body += int(target).to_bytes(2, "little")
    return {"opcode": 0x4D, "bodyHex": body.hex(), "connection": 2}


class StubWorker:
    def __init__(self):
        self.requests = []

    def build(self, request):
        self.requests.append(request)
        return {"ok": True, "kind": request["kind"], "wire": b"wire"}


class ZoneMobCatalogTest(unittest.TestCase):
    def setUp(self):
        self.mobs = lab.load_zone_mobs(SCENE, lab.ZONE_SCENES.parent, STATS)

    def test_the_beach_catalog_resolves_to_combatant_ids(self):
        self.assertGreater(len(self.mobs), 100)
        ids = sorted(self.mobs)
        self.assertEqual(ids[0], lab.ZONE_MOB_ID_BASE)
        first = self.mobs[lab.ZONE_MOB_ID_BASE]
        self.assertEqual(first["row"], 21)
        self.assertTrue(first["key"].startswith("ECHINOID"))
        self.assertGreater(first["max_hp"], 0)

    def test_positions_repeat_the_encoder_spiral(self):
        catalog = json.loads((lab.ZONE_SCENES.parent / SCENE["spawnCatalog"]).read_text())
        mob = catalog["mobs"][0]
        x, z, height = lab.zone_mob_position(mob)
        angle = (mob["poolIndex"] + 1) * lab.ZONE_SPIRAL_ANGLE
        reach = min(mob["radius"] * 0.35, lab.ZONE_SPIRAL_MAX_REACH)
        distance = reach * math.sqrt(((mob["poolIndex"] % 4) + 1) / 4)
        self.assertEqual(x, round(mob["x"] + distance * math.cos(angle)))
        self.assertEqual(z, round(mob["z"] + distance * math.sin(angle)))
        self.assertEqual(height, round(mob["height"]))
        # And the spread keeps every entry inside the pool radius the MIF gave.
        self.assertLessEqual(math.hypot(x - mob["x"], z - mob["z"]), mob["radius"])


class ZoneCombatTest(unittest.TestCase):
    def make_combat(self, rng=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.events = []
        self.worker = StubWorker()
        mobs = lab.load_zone_mobs(SCENE, lab.ZONE_SCENES.parent, STATS)
        combat = lab.ZoneCombat(self.worker, 2, "chico-beach03", mobs,
                                Path(directory.name) / "combat.jsonl",
                                self.events.append, rng=rng)
        self.addCleanup(combat.close)
        return combat, mobs

    def test_the_first_fitted_swing_kills_a_weak_pool_member(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        self.assertEqual(monster["max_hp"], 81)
        self.assertEqual(monster["def"], 13)
        # Random(0).randrange(17) rolls 12 first -> attack 201 ->
        # floor(201 - 6.5) = 194, clipped to the remaining pool of 81, and a
        # hit equal to the pool kills.
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        self.assertEqual(monster["hp"], 0)
        hits = [request for request in self.worker.requests if request["kind"] == "damage"]
        self.assertEqual([hit["damage"] for hit in hits if hit["attackerId"] == 1],
                         [81])
        self.assertEqual([hit["flags"] for hit in hits if hit["attackerId"] == 1], [1])
        self.assertEqual({hit["targetId"] for hit in hits if hit["attackerId"] == 1},
                         {monster["id"]})
        rewards = [request for request in self.worker.requests if request["kind"] == "exp"]
        self.assertEqual(rewards, [{"kind": "exp", "total": monster["exp"]}])
        self.assertEqual([event["kind"] for event in self.events],
                         ["zone_attack", "zone_reward"])

    def test_a_swing_bites_the_fitted_amount_off_a_stronger_row(self):
        # A row the fitted swing cannot one-shot: the beach Kador (hp 582,
        # defence 26) takes floor((189..205) - 13) = ~176..192 per hit, flag 0,
        # and the pool only empties after a few — the same bookkeeping
        # damage_roll documents.
        combat, mobs = self.make_combat(rng=random.Random(0))
        kador = next(mob for mob in mobs.values() if mob["row"] == 27)
        frame = swing_frame(pack_position(kador["x"], kador["z"] - 100, 1000),
                            target=kador["id"])
        for _ in range(73):
            combat.answer(frame)
            if kador["hp"] <= 0:
                break
        self.assertEqual(kador["hp"], 0)
        player_hits = [request for request in self.worker.requests
                       if request["kind"] == "damage" and request["attackerId"] == 1]
        self.assertEqual(sum(hit["damage"] for hit in player_hits), 582)
        self.assertEqual(player_hits[-1]["flags"], 1)

    def test_attached_progression_levels_up_on_the_exp_threshold(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        levels = []
        combat.attach_progression(
            1, 0, on_level_up=lambda level, exp: levels.append((level, exp)),
            thresholds=[0, 1, 10 ** 9])
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        levelups = [request for request in self.worker.requests
                    if request["kind"] == "levelup"]
        self.assertEqual(len(levelups), 1)
        self.assertEqual((levelups[0]["level"], levelups[0]["characterId"]), (2, 1))
        self.assertEqual(levelups[0]["exp"], monster["exp"] - 1)
        self.assertEqual(levelups[0]["tail"], [0] * 9)
        self.assertEqual(levels, [(2, monster["exp"] - 1)])

    def test_level_up_pushes_the_new_sp_when_the_callback_reports_it(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        combat.attach_progression(1, 0, on_level_up=lambda level, exp: 7,
                                  thresholds=[0, 1, 10 ** 9])
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        combat.answer(swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                                  target=monster["id"]))
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "sp"],
                         [{"kind": "sp", "sp": 7}])

    def test_player_death_and_townstone_respawn(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        losses = []
        combat.attach_progression(1, 100, thresholds=[0, 1000, 2000],
                                  on_xp_loss=losses.append)
        combat.respawn_scene = "chico-beach03"
        combat.map_state = {"map_id": 97}
        combat.entry_state = lambda: {"gold": 7, "cash": 9, "headers": [], "items": []}
        combat.player_hp = 1
        monster = next(mob for mob in mobs.values() if mob["row"] == 27)
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        self.assertTrue(combat.dead)
        self.assertEqual(combat.player_hp, 0)
        killing = [request for request in self.worker.requests
                   if request["kind"] == "damage"
                   and request["attackerId"] == monster["id"]]
        self.assertEqual((killing[-1]["flags"], killing[-1]["damage"]), (1, 1))

        # While dead, swings are ignored (no new generated request).
        before = len(self.worker.requests)
        combat.answer(frame)
        self.assertEqual(len(self.worker.requests), before)

        replies = combat.answer({"opcode": 0x3b, "bodyHex": "02"})
        names = [name for name, _ in replies]
        self.assertIn("zone:xp-loss:100", names)
        self.assertIn("zone:respawn-entry", names)
        self.assertEqual(losses, [100])
        self.assertFalse(combat.dead)
        self.assertEqual(combat.player_hp, combat.vitals["max_hp"])
        entry = next(request for request in self.worker.requests
                     if request["kind"] == "entry")
        self.assertEqual((entry["scene"], entry["gold"], entry["cash"]),
                         ("chico-beach03", 7, 9))
        # The profile must record the respawn map, not the zone that died in.
        self.assertEqual(combat.map_state, {"map_id": 4})

    def test_no_level_up_frames_without_attached_progression(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        combat.answer(swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                                  target=monster["id"]))
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "levelup"], [])

    @unittest.skipUnless(TABLES_PRESENT, "client tables not extracted; set QEON_TABLES")
    def test_level_thresholds_come_from_the_client_table(self):
        thresholds = lab.load_level_thresholds()
        self.assertGreater(len(thresholds), 30)
        # LEVELING-30.md: L1->30 is 8.868.730 from the same column.
        self.assertEqual(sum(thresholds[1:30]), 8868730)

    def test_scene_name_for_map_resolves_the_entry_zone(self):
        self.assertEqual(lab.scene_name_for_map(4), "chico-beach03")
        self.assertIsNone(lab.scene_name_for_map(99999))

    def test_the_creature_answers_its_first_hit_once(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        # A swim into the echinoid kills it outright, and a killed creature
        # never bites back — so the answer-once contract rides the Kador,
        # whose pool survives the first fitted swing.
        monster = next(mob for mob in mobs.values() if mob["row"] == 27)
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        counters = [request for request in self.worker.requests
                    if request["kind"] == "damage" and request["attackerId"] == monster["id"]]
        self.assertEqual(counters, [{"kind": "damage", "attackerId": monster["id"],
                                     "targetId": 1, "flags": 0,
                                     "damage": lab.ZONE_COUNTER_DAMAGE}])
        self.assertEqual(combat.player_hp, lab.TUTORIAL_LAB_PLAYER_HP - lab.ZONE_COUNTER_DAMAGE)
        combat.answer(frame)
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "damage"
                          and request["attackerId"] == monster["id"]], counters)
        self.assertEqual(combat.player_hp, lab.TUTORIAL_LAB_PLAYER_HP - lab.ZONE_COUNTER_DAMAGE)

    def test_the_counter_stops_above_the_survival_floor(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = next(mob for mob in mobs.values() if mob["row"] == 27)
        combat.player_hp = lab.TUTORIAL_COUNTER_FLOOR + lab.ZONE_COUNTER_DAMAGE - 1
        combat.answer(swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                                  target=monster["id"]))
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "damage" and request["attackerId"] == monster["id"]],
                         [])
        self.assertEqual(self.events[-1]["kind"], "zone_counter_skipped")

    def test_an_untargeted_swing_takes_the_nearest_creature_in_reach(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        replies = combat.answer(swing_frame(
            pack_position(monster["x"] + 60, monster["z"] + 80, 1000)))
        # The fitted swing one-shots the echinoid, so the reply pair is the
        # killing hit plus the experience reward, and no counter carries.
        self.assertEqual(replies, [("zone:damage:1->%d" % monster["id"], b"wire"),
                                   ("zone:exp:%d" % monster["exp"], b"wire")])
        self.assertEqual(monster["hp"], 0)

    def test_a_swing_nothing_can_reach_sends_no_frame(self):
        combat, mobs = self.make_combat()
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        replies = combat.answer(swing_frame(
            pack_position(monster["x"] + 5000, monster["z"] + 5000, 1000)))
        self.assertEqual(replies, [])
        self.assertEqual(self.worker.requests, [])
        self.assertEqual(self.events[-1]["reason"], "no creature in reach")

    def test_a_swing_at_a_non_monster_is_only_recorded(self):
        combat, mobs = self.make_combat()
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        replies = combat.answer(swing_frame(
            pack_position(monster["x"], monster["z"], 1000), target=1999))
        self.assertEqual(replies, [])
        self.assertEqual(self.events[-1]["reason"], "not a monster of this zone")


class OpenZoneCombatTest(unittest.TestCase):
    def make_fixture(self, map_id):
        body = bytes(38) + map_id.to_bytes(2, "little") + bytes(8)
        header = (6 + len(body)).to_bytes(2, "little") + (0x15).to_bytes(2, "little")
        frame = (header + b"\x00\x00" + body).hex()
        return [{"connection": 2, "request_logical_hex": "0b0015000000",
                 "response_logical_frames": [frame]}]

    def test_a_beach_fixture_arms_combat_on_the_entry_connection(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        events = []
        import threading
        combat = lab.open_zone_combat(self.make_fixture(4), StubWorker(),
                                      Path(directory.name), events, threading.Lock())
        self.addCleanup(combat.close)
        self.assertEqual(combat.connection, 2)
        self.assertEqual(combat.scene, "chico-beach03")
        self.assertIn({"kind": "zone_combat_ready", "scene": "chico-beach03",
                       "map_id": 4, "mobs": len(combat.mobs)}, [
                           {key: event[key] for key in ("kind", "scene", "map_id", "mobs")}
                           for event in events])

    def test_the_tutorial_keeps_its_own_driver(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        events = []
        import threading
        self.assertIsNone(lab.open_zone_combat(self.make_fixture(36), StubWorker(),
                                               Path(directory.name), events,
                                               threading.Lock()))
        self.assertEqual(events, [])
