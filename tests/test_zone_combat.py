"""Combat outside the tutorial: swings resolved from a zone's own spawn table.

After the final warp the character stands in Chico_Beach03, where the tutorial
driver is silent because it only arms for map 36. These tests pin the
replacement responder: the world id the client was given maps back to the
catalog row, a swing rolls the client's own Cal_Damage fit (formula.py:
attack total minus half the row's defence), the killing hit is flagged and
the kill pays the row's experience as S2C 0x5a. Lab pacing (10 Des 2026)
caps each landed hit at a third of the pool, so even the beach's weakest
row (echinoid, 81 HP) takes three swings and gets to counter before it
dies; rolls under the cap (stronger rows) keep the fitted numbers.
"""

from pathlib import Path
import json
import math
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402
from labserver.constants import TABLES, ZONE_ROAM_TICK_SECONDS  # noqa: E402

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

    def test_a_weak_pool_member_takes_three_capped_swings(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        self.assertEqual(monster["max_hp"], 81)
        self.assertEqual(monster["def"], 13)
        # Random(0).randrange(17) rolls 12 first -> attack 201 ->
        # floor(201 - 6.5) = 194 fitted, but the lab cap (a third of 81)
        # holds each hit at 27 so the creature survives to counter.
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        self.assertEqual(monster["hp"], 81 - 27)
        hits = [request for request in self.worker.requests if request["kind"] == "damage"]
        self.assertEqual([hit["damage"] for hit in hits if hit["attackerId"] == 1],
                         [27])
        self.assertEqual([hit["flags"] for hit in hits if hit["attackerId"] == 1], [0])
        self.assertEqual({hit["targetId"] for hit in hits if hit["attackerId"] == 1},
                         {monster["id"]})
        # The surviving creature bites back once. The bite is the
        # row's Cal_Damage ceiling (heva_npc col12 atk 12, player DEF
        # unproven so 0), not the old pool//10 lab fallback (24 at the
        # 80 HP test pool, 16 at the novice 160 pool in runs
        # 141812/145906/152040).
        self.assertEqual(monster["atk"], 12)
        self.assertEqual([hit["damage"] for hit in hits
                          if hit["attackerId"] == monster["id"]],
                         [12])
        combat.answer(frame)
        combat.answer(frame)
        self.assertEqual(monster["hp"], 0)
        hits = [request for request in self.worker.requests if request["kind"] == "damage"]
        self.assertEqual([hit["damage"] for hit in hits if hit["attackerId"] == 1],
                         [27, 27, 27])
        self.assertEqual([hit["flags"] for hit in hits if hit["attackerId"] == 1],
                         [0, 0, 1])
        rewards = [request for request in self.worker.requests if request["kind"] == "exp"]
        self.assertEqual(rewards, [{"kind": "exp", "total": monster["exp"]}])
        self.assertEqual([event["kind"] for event in self.events],
                         ["zone_attack", "zone_counter", "zone_attack",
                          "zone_attack", "zone_reward"])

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
        # Lab pacing cap: the echinoid takes three capped swings to die.
        for _ in range(3):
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
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        for _ in range(3):  # capped pacing: three swings to kill
            combat.answer(frame)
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

    def test_same_map_respawn_moves_in_place_without_entry(self):
        # Run 131628: dying at Chico Beach and respawning to the same
        # map sent a fresh 0x15 entry inside the loaded zone and the
        # client asserted AObjManager.cpp:415. Same-map respawn now
        # moves the player entity in place (0x19) and syncs full HP
        # (0x56); cross-map respawn keeps the entry (death test above).
        # Run 141812 proved the 0x56 words are ratios x65000 (handler
        # 0x4e2fc3: word * max / 65000), so the absolute pool the lab
        # used to send scaled to 0, re-applied death, and left the EXP
        # bar at the pre-death total. The move-mode answer therefore
        # asserts the ratio contract (65000 = full) plus a 0x5a carrying
        # the post-loss EXP total.
        combat, mobs = self.make_combat(rng=random.Random(0))
        losses = []
        combat.attach_progression(1, 100, thresholds=[0, 1000, 2000],
                                  on_xp_loss=losses.append)
        combat.respawn_scene = "chico-beach03"
        combat.map_state = {"map_id": 4}
        combat.entry_state = lambda: {"gold": 7, "cash": 9, "headers": [], "items": []}
        combat.player_hp = 1
        monster = next(mob for mob in mobs.values() if mob["row"] == 27)
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        self.assertTrue(combat.dead)

        replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        names = [name for name, _ in replies]
        self.assertIn("zone:xp-loss:100", names)
        self.assertIn("zone:respawn-move", names)
        self.assertIn("zone:respawn-stats", names)
        self.assertIn("zone:respawn-exp", names)
        self.assertNotIn("zone:respawn-entry", names)
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "entry"], [])
        moves = [request for request in self.worker.requests
                 if request["kind"] == "entity-move"]
        self.assertEqual(moves[-1]["entityId"], lab.LAB_PLAYER_WORLD_ID)
        self.assertEqual(moves[-1]["position"], SCENE["position"])
        stats = [request for request in self.worker.requests
                 if request["kind"] == "player-stats"]
        # Ratio contract: 65000 is full regardless of the pool size;
        # the absolute max_hp sent before (run 141812) scaled to ~0 in
        # the client handler and kept the character dead.
        self.assertEqual(stats[-1]["hp"], 65000)
        self.assertEqual(stats[-1]["actorId"], lab.LAB_PLAYER_WORLD_ID)
        exp_frames = [request for request in self.worker.requests
                      if request["kind"] == "exp"]
        self.assertEqual(exp_frames[-1]["total"], 0)
        self.assertEqual(losses, [100])
        self.assertFalse(combat.dead)
        self.assertEqual(combat.player_hp, combat.vitals["max_hp"])
        self.assertEqual(combat.map_state, {"map_id": 4})
        respawned = [event for event in self.events
                     if event["kind"] == "zone_respawn"]
        self.assertEqual(respawned[-1]["mode"], "move")

    def _die_same_map(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        combat.attach_progression(1, 100, thresholds=[0, 1000, 2000],
                                  on_xp_loss=lambda amount: None)
        combat.respawn_scene = "chico-beach03"
        combat.map_state = {"map_id": 4}
        combat.entry_state = lambda: {"gold": 7, "cash": 9, "headers": [], "items": []}
        combat.player_hp = 1
        monster = next(mob for mob in mobs.values() if mob["row"] == 27)
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        self.assertTrue(combat.dead)
        return combat

    def test_respawn_variant_ready_inserts_0x23_after_stats(self):
        # Manual run 161115: the lab order (0x33 -> 0x19 -> 0x56 -> 0x5a)
        # left the Qeon character prone latched-dead (HP bar full, no
        # C2S 0x48 after). The 0x23 handler (0x4e8349) clears
        # char+0x6110 bit31 in its alive path; QC_RESPAWN_VARIANT=ready
        # inserts that frame after the stats sync for acceptance runs.
        import os
        import struct
        from unittest import mock

        combat = self._die_same_map()
        with mock.patch.dict(os.environ, {"QC_RESPAWN_VARIANT": "ready"}):
            replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        names = [name for name, _ in replies]
        self.assertEqual(names, ["zone:xp-loss:100", "zone:respawn-move",
                                 "zone:respawn-stats", "zone:respawn-ready",
                                 "zone:respawn-exp"])
        ready = [r for r in self.worker.requests
                 if r["kind"] == "encode" and r["frames"][0]["proto"] == 0x23]
        self.assertEqual(len(ready), 1)
        body = bytes.fromhex(ready[0]["frames"][0]["body_hex"])
        self.assertEqual(len(body), 259)
        self.assertEqual(struct.unpack_from("<HII", body, 0),
                         (lab.LAB_PLAYER_WORLD_ID,
                          combat.vitals["max_hp"], combat.vitals["mp"]))
        self.assertEqual(body[10:], bytes(249))

    def test_respawn_variant_ready0_sends_handle_zero(self):
        # The 0x23 receiver asserts GetServerObject(handle) == NULL
        # mid-zone (unattended-c-ready assert 2643); handle 0 keeps
        # the lookup NULL so the handler alive path can proceed.
        import os
        import struct
        from unittest import mock

        combat = self._die_same_map()
        with mock.patch.dict(os.environ, {"QC_RESPAWN_VARIANT": "ready0"}):
            replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        self.assertIn("zone:respawn-ready",
                      [name for name, _ in replies])
        ready = [r for r in self.worker.requests
                 if r["kind"] == "encode" and r["frames"][0]["proto"] == 0x23]
        body = bytes.fromhex(ready[0]["frames"][0]["body_hex"])
        self.assertEqual(struct.unpack_from("<H", body, 0)[0], 0)

    def test_respawn_variant_ready0x2_sends_ready_twice_handle_zero(self):
        import os
        import struct
        from unittest import mock

        combat = self._die_same_map()
        with mock.patch.dict(os.environ, {"QC_RESPAWN_VARIANT": "ready0x2"}):
            replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        names = [name for name, _ in replies]
        self.assertEqual(names.count("zone:respawn-ready"), 1)
        self.assertEqual(names.count("zone:respawn-ready2"), 1)
        ready = [r for r in self.worker.requests
                 if r["kind"] == "encode" and r["frames"][0]["proto"] == 0x23]
        self.assertEqual(len(ready), 2)
        for req in ready:
            body = bytes.fromhex(req["frames"][0]["body_hex"])
            self.assertEqual(struct.unpack_from("<H", body, 0)[0], 0)

    def test_respawn_variant_statsfirst_orders_stats_before_move(self):
        import os
        from unittest import mock

        combat = self._die_same_map()
        with mock.patch.dict(os.environ,
                             {"QC_RESPAWN_VARIANT": "statsfirst"}):
            replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        names = [name for name, _ in replies]
        self.assertEqual(names, ["zone:xp-loss:100", "zone:respawn-stats",
                                 "zone:respawn-move", "zone:respawn-exp"])

    def test_respawn_variant_live23_replays_live_order(self):
        # Live 130722 after C2S 0x3b: 0x23 -> 0x33 -> 0x23, no 0x19/0x56.
        import os
        from unittest import mock

        combat = self._die_same_map()
        with mock.patch.dict(os.environ, {"QC_RESPAWN_VARIANT": "live23"}):
            replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        names = [name for name, _ in replies]
        self.assertEqual(names, ["zone:respawn-ready", "zone:xp-loss:100",
                                 "zone:respawn-ready2"])
        self.assertEqual([r for r in self.worker.requests
                          if r["kind"] == "entity-move"], [])
        respawned = [e for e in self.events if e["kind"] == "zone_respawn"]
        self.assertEqual(respawned[-1]["mode"], "live23")

    def test_respawn_variant_entry_forces_entry_bundle_same_map(self):
        # Live 130722 same-connection respawn is a full re-entry bundle
        # (0x15 first), not the lab's 0x19 move. The entry variant
        # forces that branch even same-map; run 131628 asserted on the
        # then-current bundle, so this only pins the wire choice.
        import os
        from unittest import mock

        combat = self._die_same_map()
        with mock.patch.dict(os.environ, {"QC_RESPAWN_VARIANT": "entry"}):
            replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        names = [name for name, _ in replies]
        self.assertIn("zone:respawn-entry", names)
        self.assertNotIn("zone:respawn-move", names)
        respawned = [e for e in self.events if e["kind"] == "zone_respawn"]
        self.assertEqual(respawned[-1]["mode"], "entry")

    def test_kill_listener_credits_only_the_killing_blow(self):
        combat, mobs = self.make_combat(rng=random.Random(0))
        credited = []
        combat.attach_kill_listener(lambda row: credited.append(row) or [])
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        for _ in range(3):
            combat.answer(frame)
        self.assertEqual(credited, [21])

        def boom(_row):
            raise RuntimeError("quest listener down")

        combat2, mobs2 = self.make_combat(rng=random.Random(0))
        combat2.attach_kill_listener(boom)
        monster2 = mobs2[lab.ZONE_MOB_ID_BASE]
        frame2 = swing_frame(pack_position(monster2["x"], monster2["z"] - 100, 1000),
                             target=monster2["id"])
        for _ in range(3):
            combat2.answer(frame2)
        self.assertEqual(monster2["hp"], 0)
        failed = [event for event in self.events
                  if event["kind"] == "zone_kill_credit_failed"]
        self.assertEqual(len(failed), 1)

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
        # Row 27's physical attack column is 19; with no proven player
        # DEF the bite is the Cal_Damage ceiling 19, replacing the old
        # ZONE_COUNTER_DAMAGE fallback (24) this test used to lock.
        self.assertEqual(monster["atk"], 19)
        self.assertEqual(counters, [{"kind": "damage", "attackerId": monster["id"],
                                     "targetId": 1, "flags": 0,
                                     "damage": 19}])
        self.assertEqual(combat.player_hp, lab.TUTORIAL_LAB_PLAYER_HP - 19)
        combat.answer(frame)
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "damage"
                          and request["attackerId"] == monster["id"]], counters)
        self.assertEqual(combat.player_hp, lab.TUTORIAL_LAB_PLAYER_HP - 19)

    def test_the_counter_stops_above_the_survival_floor(self):
        # Floor semantics unchanged (lab pacing for profile-less
        # sessions); the setup now sits one point under the floor for
        # the row's actual Cal_Damage bite (atk 19 at DEF 0) instead of
        # the retired ZONE_COUNTER_DAMAGE fallback.
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = next(mob for mob in mobs.values() if mob["row"] == 27)
        combat.player_hp = lab.TUTORIAL_COUNTER_FLOOR + monster["atk"] - 1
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
        # Lab pacing cap: the first swing lands for a third of the pool and
        # the surviving echinoid counters, so the reply pair is the capped
        # hit plus the counter bite, with no experience yet.
        self.assertEqual(replies, [("zone:damage:1->%d" % monster["id"], b"wire"),
                                   ("zone:damage:%d->1" % monster["id"], b"wire")])
        self.assertEqual(monster["hp"], 81 - 27)

    def test_a_swing_nothing_can_reach_sends_no_frame(self):
        combat, mobs = self.make_combat()
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        replies = combat.answer(swing_frame(
            pack_position(monster["x"] + 5000, monster["z"] + 5000, 1000)))
        self.assertEqual(replies, [])
        self.assertEqual(self.worker.requests, [])
        self.assertEqual(self.events[-1]["reason"], "no creature in reach")

    def test_a_targeted_swing_outside_melee_envelope_does_not_connect(self):
        # Run 100323 geometry audit: hits landed from 632-952 units because
        # range was measured to the static spiral spawn point. The server
        # now bounds a named target by its logical position.
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        monster["rx"] = monster["x"] + 900.0  # wandered off its spawn point
        frame = swing_frame(pack_position(monster["x"], monster["z"] - 100, 1000),
                            target=monster["id"])
        combat.answer(frame)
        self.assertEqual(monster["hp"], monster["max_hp"])
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "damage"], [])
        self.assertEqual(self.events[-1]["reason"], "target out of reach")

    def test_the_counter_bite_waits_for_bite_reach(self):
        # Inside the 400-unit hit envelope but outside bite reach
        # (echinoid range 70 + 150 allowance = 220): the hit lands and
        # aggros, but the counter bite itself does not connect from 300.
        combat, mobs = self.make_combat(rng=random.Random(0))
        monster = mobs[lab.ZONE_MOB_ID_BASE]
        monster["rx"] = monster["x"] + 300.0
        combat.answer(swing_frame(pack_position(monster["x"], monster["z"], 1000),
                                  target=monster["id"]))
        self.assertEqual(monster["hp"], monster["max_hp"] - 27)
        self.assertTrue(monster["aggro"])
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "damage"
                          and request["attackerId"] == monster["id"]], [])
        self.assertIn("zone_counter_skipped", [event["kind"] for event in self.events])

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

    def test_a_town_fixture_arms_a_placeholder_that_rearms_on_warp(self):
        # A monster-less startup map (Pirke, 97) arms an inert placeholder;
        # when map_state moves to a monster zone the same driver swaps in
        # that zone's table instead of staying absent for the session.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        events = []
        import threading
        worker = StubWorker()
        map_state = {"map_id": 97}
        combat = lab.open_zone_combat(self.make_fixture(97), worker,
                                      Path(directory.name), events,
                                      threading.Lock(), map_state=map_state)
        self.addCleanup(combat.close)
        self.assertEqual(combat.mobs, {})
        frame = swing_frame(pack_position(5000, 4900, 1000), target=2100)
        self.assertEqual(combat.answer(frame), [])
        self.assertEqual(worker.requests, [])
        map_state["map_id"] = 4  # warp/resume into Chico Beach 03
        combat.answer({})
        self.assertEqual(combat.scene, "chico-beach03")
        self.assertGreater(len(combat.mobs), 100)
        self.assertIn("zone_combat_rearm", [event["kind"] for event in events])
        # Back into the tutorial map the table clears (tutorial owns 36).
        map_state["map_id"] = 36
        combat.answer({})
        self.assertEqual(combat.mobs, {})

    def test_the_respawn_point_follows_the_rearmed_scene(self):
        # Run 100323: startup fixture Pirke armed respawn_scene=pirke; the
        # character resumed at the beach and died there, so the townstone
        # answer re-entered Pirke and the disconnect snapshot overwrote
        # the saved beach point. After the re-arm to the beach, respawn
        # must enter the beach scene and stamp map 4 back into map_state.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        events = []
        import threading
        worker = StubWorker()
        map_state = {"map_id": 97}
        combat = lab.open_zone_combat(self.make_fixture(97), worker,
                                      Path(directory.name), events,
                                      threading.Lock(), map_state=map_state,
                                      respawn_scene="pirke",
                                      entry_state=lambda: {})
        self.addCleanup(combat.close)
        map_state["map_id"] = 4
        combat.answer({})
        self.assertEqual(combat.respawn_scene, "chico-beach03")
        combat.dead = True
        replies = combat.answer({"opcode": 0x3b, "bodyHex": "03"})
        names = [name for name, _ in replies]
        # Same-map respawn (run 131628): an S2C 0x19 entity move to
        # the beach arrival point plus the stat sync, never a second
        # 0x15 entry inside the loaded zone (AObjManager.cpp:415).
        self.assertIn("zone:respawn-move", names)
        self.assertIn("zone:respawn-stats", names)
        self.assertNotIn("zone:respawn-entry", names)
        self.assertEqual([request for request in worker.requests
                          if request["kind"] == "entry"], [])
        moves = [request for request in worker.requests
                 if request["kind"] == "entity-move"]
        self.assertEqual(moves[-1]["position"], SCENE["position"])
        self.assertEqual(map_state["map_id"], 4)
        self.assertEqual(events[-1]["kind"], "zone_respawn")
        self.assertEqual(events[-1]["scene"], "chico-beach03")
        self.assertEqual(events[-1]["mode"], "move")


class ZoneRoamTest(unittest.TestCase):
    """Roaming tick (NATIVE-ROAMING.md): one S2C 0x47 per destination leg,
    walk heading 0 / run heading 1, hostile AI chases, defense AI only
    after taking a hit."""

    def make_mob(self, ai="AI_MON_Defense1", **overrides):
        mob = {"key": "TEST#0", "id": 2100, "row": 40, "x": 5000, "z": 5000,
               "hp": 500, "max_hp": 500, "def": 0, "exp": 1,
               "home_x": 5000, "home_z": 5000, "y": 1000,
               "radius": 1200.0, "range": 130.0, "walk": 200.0, "run": 400.0,
               "ai": ai, "job": 0}
        mob.update(overrides)
        return mob

    def make_combat(self, mob, seed=0):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.events = []
        self.worker = StubWorker()
        self.now = 100.0
        combat = lab.ZoneCombat(self.worker, 2, "test-zone", {mob["id"]: mob},
                                Path(directory.name) / "combat.jsonl",
                                self.events.append, rng=random.Random(seed),
                                clock=lambda: self.now)
        self.addCleanup(combat.close)
        return combat

    def roam_frames(self):
        frames = []
        for request in self.worker.requests:
            if request["kind"] == "encode":
                frames.extend(request["frames"])
        return frames

    def test_pack_position_roundtrips_unpack(self):
        from labserver.proto import pack_position, unpack_position
        packed = pack_position(12345, -6789, 321, 511)
        self.assertEqual(unpack_position(packed.hex()), (12345, -6789, 321, 511))

    def test_wander_streams_steps_toward_the_pool_centre(self):
        # Spawn at (5000,5000), pool centre 600 east: the ping-pong
        # destination is the centre, streamed as 0x49 steps at the
        # current logical position with heading toward the dest.
        mob = self.make_mob(home_x=5600, home_z=5000)
        combat = self.make_combat(mob)
        combat._roam_armed = True  # skip entry-grace re-stagger
        # 600 north: inside the stream range but outside the lab defense
        # sight (400), so the Defense mob wanders instead of aggroing.
        combat._player_xz = (5000.0, 5600.0)
        mob["next_wander"] = 99.0
        pairs = combat._roam_tick()
        self.assertEqual(len(pairs), 1)
        frames = self.roam_frames()
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["proto"], 0x49)
        body = bytes.fromhex(frames[0]["body_hex"])
        self.assertEqual(int.from_bytes(body[0:2], "little"), 2100)
        self.assertEqual(body[10:12], b"\x00\x00")
        from labserver.proto import unpack_position
        self.assertEqual(unpack_position(body[2:10].hex()), (5000, 5000, 1000, 90))
        # Streaming: another tick at the same instant re-sends the step.
        self.assertEqual(len(combat._roam_tick()), 1)
        self.assertEqual(len(self.roam_frames()), 2)
        # A long jump arrives at the centre and stops with one 0x46.
        self.now = 110.0
        pairs = combat._roam_tick()
        self.assertEqual(len(pairs), 1)
        frames = self.roam_frames()
        self.assertEqual(len(frames), 3)
        self.assertEqual(frames[-1]["proto"], 0x46)
        self.assertEqual(unpack_position(
            bytes.fromhex(frames[-1]["body_hex"])[2:10].hex()),
            (5600, 5000, 1000, 90))

    def test_hostile_ai_chases_in_run_and_bites_in_range(self):
        mob = self.make_mob(ai="AI_MON_Attack2")
        mob["next_wander"] = 10 ** 9
        combat = self.make_combat(mob)
        combat.vitals = {"hp": 10000, "mp": 0, "max_hp": 10000, "max_mp": 0}
        combat.player_hp = 10000
        combat._player_xz = (5600.0, 5000.0)
        combat._roam_tick()
        self.assertTrue(mob["aggro"])
        self.assertIn("zone_roam_aggro", [e["kind"] for e in self.events])
        frames = self.roam_frames()
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["proto"], 0x49)
        from labserver.proto import unpack_position
        body = bytes.fromhex(frames[0]["body_hex"])
        # First stream step: still at spawn (dt=0), heading east.
        self.assertEqual(unpack_position(body[2:10].hex()), (5000, 5000, 1000, 90))
        # Streaming continues every tick while chasing (step = run*dt).
        self.now = 100.2
        combat._roam_tick()
        self.assertEqual(len(self.roam_frames()), 2)
        # Player steps into reach: the tick bites, then respects cooldown.
        combat._player_xz = (5150.0, 5000.0)
        combat._roam_tick()
        bites = [r for r in self.worker.requests
                 if r["kind"] == "damage" and r["attackerId"] == 2100]
        self.assertEqual(len(bites), 1)
        combat._roam_tick()
        self.assertEqual(len([r for r in self.worker.requests
                              if r["kind"] == "damage" and r["attackerId"] == 2100]), 1)
        self.now = 103.0
        combat._player_xz = (5600.0, 5000.0)
        combat._roam_tick()
        self.assertEqual(len([r for r in self.worker.requests
                              if r["kind"] == "damage" and r["attackerId"] == 2100]), 2)

    def test_defense_ai_holds_until_it_takes_a_hit(self):
        # Outside the lab defense sight (400), a Defense mob still holds.
        mob = self.make_mob(ai="AI_MON_Defense1")
        mob["next_wander"] = 10 ** 9
        combat = self.make_combat(mob)
        combat._player_xz = (5600.0, 5000.0)
        combat._roam_tick()
        self.assertFalse(mob["aggro"])
        self.assertEqual(self.roam_frames(), [])
        # A landed swing aggros it; the tick now chases from 900 away.
        combat.answer(swing_frame(pack_position(mob["x"], mob["z"] - 100, 1000),
                                  target=mob["id"]))
        self.assertTrue(mob["aggro"])
        combat._player_xz = (5900.0, 5000.0)
        combat._first_player_at = 90.0  # past the entry grace
        self.now = 101.0
        combat._roam_tick()
        self.assertEqual(len(self.roam_frames()), 1)

    def test_defense_ai_aggros_inside_the_short_lab_sight(self):
        # Lab deviation (10 Des): beach pools are all Defense AI, so a
        # Defense mob aggros inside 400 units instead of never.
        mob = self.make_mob(ai="AI_MON_Defense1")
        mob["next_wander"] = 10 ** 9
        combat = self.make_combat(mob)
        combat._player_xz = (5300.0, 5000.0)
        combat._roam_tick()
        self.assertTrue(mob["aggro"])
        self.assertIn("zone_roam_aggro", [e["kind"] for e in self.events])
        self.assertEqual(len(self.roam_frames()), 1)

    def test_wander_leg_from_home_reaches_a_ring_point_in_the_pool(self):
        # At home the next leg goes to a ring point at radius*0.75 (900
        # cap), not back to the <=240-unit spiral spawn point.
        mob = self.make_mob()
        combat = self.make_combat(mob)
        combat._roam_armed = True
        combat._player_xz = (5000.0, 5900.0)  # in stream range, no aggro
        mob["next_wander"] = 99.0
        combat._roam_tick()
        self.assertEqual(mob["wander_steps"], 1)
        self.now = 110.0
        combat._roam_tick()
        frames = self.roam_frames()
        self.assertEqual(frames[-1]["proto"], 0x46)
        from labserver.proto import unpack_position
        x, z, _y, _h = unpack_position(
            bytes.fromhex(frames[-1]["body_hex"])[2:10].hex())
        self.assertAlmostEqual(math.hypot(x - 5000, z - 5000), 900.0, delta=2)

    def test_far_mobs_are_not_streamed(self):
        # AOI cap: a mob far from the player gets no position steps and
        # its logical clock freezes instead of jumping on re-entry.
        mob = self.make_mob(home_x=5600, home_z=5000)
        combat = self.make_combat(mob)
        mob["next_wander"] = 99.0
        combat._player_xz = (20000.0, 20000.0)
        self.assertEqual(combat._roam_tick(), [])
        self.assertEqual(self.roam_frames(), [])
        self.assertEqual(mob.get("roam_last_tick"), 100.0)

    def test_the_scheduler_starts_the_roam_loop(self):
        mob = self.make_mob()
        combat = self.make_combat(mob)
        scheduled = []
        combat.set_scheduler(lambda delay, step, reply: scheduled.append((delay, step)))
        self.assertIn((ZONE_ROAM_TICK_SECONDS, "zone:roam"), scheduled)
