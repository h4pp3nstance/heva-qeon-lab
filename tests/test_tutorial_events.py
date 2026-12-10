"""Zone event table rows and the monster death milestone.

The recorded server keeps the tutorial's event table in
Event/Dungeon/Tutoral.evt: every trigger the zone script raises by name
(DoUserEventTrigger(hZone, "TIP_CONRTOL2")) resolves there to the actions the
server runs -- a tip id, a zone script handler (On_Scene03 and friends, which
live in the recorded tutorial_map.gm), an object switch, a spawn row or
another trigger. qeon/tools/evt_table.py parses that table into
qeon/catalog/tutorial-events.json.

The monsters' hit points and the event a creature raises when it dies live in
data/heva_npc.xtb (columns 10 and 35, e.g. MON_Tu_Kasias_N_N: HP 8834,
Mon_M1_Kasias_Dead). The client's attack frame (C2S 0x4c) carries only its own
position, so the server resolves the creature it hits by proximity.

These tests pin the table and the lab's event execution without a socket or the
game client.
"""

from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402
import evt_table  # noqa: E402

CATALOG = lab.TUTORIAL_CATALOG
SPEC = lab.TUTORIAL_DRIVER
EVENTS = lab.TUTORIAL_EVENTS
STATS = lab.TUTORIAL_NPC_STATS
EVT = Path("var/work/evt-raw/event/dungeon/tutoral.evt")


def logical_frame(proto: int, body_hex: str) -> str:
    body = bytes.fromhex(body_hex)
    header = (6 + len(body)).to_bytes(2, "little") + proto.to_bytes(2, "little") + b"\x00\x00"
    return (header + body).hex()


def pack_position(x: int, z: int, y: int, heading: int = 0) -> str:
    value = ((heading & 0x1FF) | ((x & 0x7FFFF) << 9) | ((z & 0x7FFFF) << 28)
             | ((y & 0x1FFFF) << 47))
    return value.to_bytes(8, "little").hex()


def attack_frame(world_id: int, x: int = 8030, z: int = 4956) -> dict:
    # C2S 0x4d: the swing the live client sends, carrying its own packed
    # position, the attack id (0x0083) and the target's world id. C2S 0x52 is
    # only a selection announcement and must not move any hit points.
    # Default position is Kasias1's placement; distant targets must pass
    # their own coordinates (the server now range-gates targeted swings).
    body = "00" + pack_position(x, z, 5498) + "8300" + world_id.to_bytes(2, "little").hex()
    return {"opcode": 0x4D, "logicalHex": logical_frame(0x4D, body), "bodyHex": body}


def select_frame(world_id: int) -> dict:
    # C2S 0x52 in the 20 Oct capture: [0][id u16][entity type][0][0xffff].
    body = "00" + world_id.to_bytes(2, "little").hex() + "0700ffff"
    return {"opcode": 0x52, "logicalHex": logical_frame(0x52, body), "bodyHex": body}


def talk_frame(world_id: int) -> dict:
    # C2S 0x53: the NPC's world id at body+1.
    body = "ff" + world_id.to_bytes(2, "little").hex()
    return {"opcode": 0x53, "logicalHex": logical_frame(0x53, body), "bodyHex": body}


def end_frame() -> dict:
    # C2S 0x01: the client's end-of-cutscene notification (On_EventEnd).
    return {"opcode": 0x01, "logicalHex": logical_frame(0x01, "74")}


class StubWorker:
    """Records the requests the driver makes and answers with a marker wire."""

    def __init__(self):
        self.requests = []

    def build(self, request):
        self.requests.append(request)
        kind = request["kind"]
        wire = {"zone-pause": b"pause-wire", "object-activate": b"activate-wire",
                "entry": b"entry-wire", "message": b"message-wire",
                "device-spawn": b"device-spawn",
                "exp": b"exp-wire"}.get(kind, b"script-wire")
        return {"ok": True, "kind": kind, "proto": 0x6C, "frames": 1, "wire": wire,
                "scene": request.get("scene") or request.get("zone"),
                "mapId": 4 if kind == "entry" else None}


class FakeShop:
    """Stands in for QashShop to check the loot store wiring."""

    def __init__(self):
        self.registrations = []

    def register_ground_item(self, object_id, position, item, money=False):
        self.registrations.append((object_id, position, dict(item), money))
        return True


class EventTableTest(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads(EVENTS.read_text())

    def test_the_table_has_every_record_of_the_evt(self):
        if not EVT.exists():
            self.skipTest("the extracted event table is not on disk")
        parsed = evt_table.build_table(EVT)
        self.assertEqual(parsed["records"], self.catalog["records"])

    def test_tip_triggers_resolve_to_their_tip(self):
        tips = self.catalog["tips"]
        self.assertEqual(tips["TIP_CONRTOL2"]["tip"], "TIP_Tutorial001")
        self.assertEqual(tips["TIP_JUMP"]["tip"], "TIP_Tutorial002")
        self.assertEqual(tips["TIP_CONVERSATION"]["tip"], "TIP_Tutorial003")
        self.assertEqual(tips["TIP_SKIP"]["tip"], "TIP_Tutorial019")
        self.assertEqual(tips["MSG_M2_3"]["tip"], "TIP_Tutorial014")
        self.assertEqual(tips["ON_GOLEM"]["tip"], "TIP_Tutorial016")
        self.assertEqual(tips["ON_BLOOD"]["tip"], "TIP_Tutorial017")

    def test_the_scene_handlers_of_the_table(self):
        handlers = self.catalog["handlers"]
        self.assertEqual(handlers["CL_Tu_M1_Irise"], "On_Scene04")
        self.assertEqual(handlers["CL_Tu_M1_Irise-1"], "On_Scene03")
        self.assertEqual(handlers["Mon_Crystal1_Dead"], "On_Scene05")
        self.assertEqual(handlers["Mon_Crystal4_Dead"], "On_Scene05_4")
        self.assertEqual(handlers["Mon_M1_BloodKnight_Dead"], "ON_SCENE08")

    def test_the_tutorial_ends_in_chico_beach03(self):
        events = self.catalog["events"]
        self.assertEqual(events["WarpTown"]["value"], "Chico_Beach03")
        # The Korean sibling moves to T_Chico, which this client does not have.
        self.assertNotEqual(events["WarpTown_01"]["value"], "Chico_Beach03")

    def test_the_iris_click_record_spawns_the_crystal_and_runs_scene_four(self):
        actions = self.catalog["records"]["CL_Tu_M1_Irise"]["actions"]
        self.assertIn({"type": "spawn", "row": "NPC_Tu_Crystal_N_1"}, actions)
        self.assertIn({"type": "handler", "name": "On_Scene04"}, actions)
        self.assertIn({"type": "object", "key": "Key_Dev_M1_TipBox5", "on": True}, actions)


class EventExecutionTest(unittest.TestCase):
    def make_triggers(self, shop=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.events = []
        self.worker = StubWorker()
        spec = json.loads(SPEC.read_text())
        objects = lab.load_tutorial_objects(CATALOG)
        boxes = lab.load_tutorial_boxes(spec, objects)
        triggers = lab.TutorialTriggers(self.worker, 2, boxes, objects, spec,
                                        Path(directory.name) / "tutorial.jsonl",
                                        self.events.append,
                                        clock=lambda: 100.0,
                                        events=json.loads(EVENTS.read_text()),
                                        state=lambda: {"gold": 7, "cash": 9, "items": [],
                                                       "headers": []},
                                        stats=json.loads(STATS.read_text()),
                                        shop=shop)
        self.addCleanup(triggers.trigger_log.close)
        return triggers

    def delivered(self, kind):
        return [event for event in self.events if event["kind"] == kind]

    def run_to_kasias(self, triggers):
        """Drive the phases the ground truth staged before a Kasias fight.

        The lab cannot fight the Kasias before their scene put them on screen:
        release the cutscene pause (the statue page spawns the statues), drop
        the statue trio (the talk page also waits for their fall), then talk to
        Iris (the Z36_Event003 cutscene lazy-spawns the Kasias trio).
        """
        triggers.paused = True
        triggers.release_page = "CL_Tu_M1_Irise-2"
        triggers.answer(end_frame())
        for key in ("Key_Mon_M1_PotDesperate1", "Key_Mon_M1_PotDesperate2",
                    "Key_Mon_M1_PotDesperate3"):
            monster = triggers.monsters[key]
            monster["hp"] = 1
            triggers.answer(attack_frame(monster["id"], x=int(monster["x"]), z=int(monster["z"])))
        triggers.answer(talk_frame(2003))

    def test_warp_town_sends_novice_head_and_resets_shop(self):
        # Regression (live-caught 10 Des): the exit warp used the Lv70
        # template head via stats:true, so the character arrived in Kai
        # Bird's Nest still Lv70/Bloodier with every tutorial skill.
        from types import SimpleNamespace

        applied = []
        shop = SimpleNamespace(gold=12, cash=0, headers=[], slots={},
                               cash_slots={}, apply_world=applied.append)
        triggers = self.make_triggers(shop=shop)
        self.assertTrue(triggers._event("test-origin", {"trigger": "WarpTown"}))
        entry = [r for r in self.worker.requests if r["kind"] == "entry"][-1]
        self.assertEqual((entry["level"], entry["job"], entry["hp"], entry["mp"]),
                         (1, 1, 160, 50))
        self.assertEqual(entry["owned"], [])
        self.assertEqual(entry["statHead"], [2, 2, 2, 2, 2, 0, 0, 4])
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["owned_skills"], [])
        self.assertEqual(applied[0]["vitals"]["max_hp"], 160)


    def test_a_crystal_death_runs_its_scene_and_switches_the_objects(self):
        triggers = self.make_triggers()
        triggers.fire_event("test", "Mon_Crystal1_Dead")
        requests = [request["kind"] for request in self.worker.requests]
        # The table switches the crystal box and the gate on, then the recorded
        # handler plays scene Z36_Event005 and pauses the zone. Live spawns
        # the stone-man pair in its entry burst (fieldC 2, t=1.282) and
        # answers this death with S2C 0x3d status state 3 for both (t=80.686:
        # ids 5614/5601) -- spawning+0x6a-ing the gate here instead put the
        # statue up exactly when the live run breaks it open (user report:
        # path east open before the marble, closed after).
        self.assertEqual(requests[:4],
                         ["device-spawn", "object-status",
                          "device-spawn", "object-status"])
        statuses = [(request["objectId"], request["state"], request["flags"])
                    for request in self.worker.requests
                    if request["kind"] == "object-status"]
        self.assertEqual(statuses[:2], [(115, 3, 0), (102, 3, 0)])
        # The same record's arrows and break piece ride the same 0x3d
        # carrier (t=80.687 cluster): Arrow10/16 on state 3, Arrow9 off
        # state 1 (its plain Key_ action is an off in the live run), and
        # DemonGateLeft state 1 with flags 0x8000 (break effect).
        self.assertEqual(statuses[2:6], [(162, 3, 0), (216, 3, 0),
                                         (161, 1, 0), (165, 1, 32768)])
        activated = [request["objectId"] for request in self.worker.requests
                     if request["kind"] == "object-activate"]
        self.assertNotIn(102, activated)
        self.assertNotIn(115, activated)
        gate_spawn = [request for request in self.worker.requests
                      if request["kind"] == "device-spawn"
                      and request["entityId"] == 102]
        self.assertEqual(gate_spawn, [{"kind": "device-spawn", "entityId": 102,
                                       "templateIndex": 585,
                                       "position": {"x": 10017, "y": 5493,
                                                    "z": 5085, "heading": 345},
                                       "fieldC": 2}])
        self.assertIn("client-script", requests)
        self.assertIn("zone-pause", requests)
        scripts = [request["name"] for request in self.worker.requests
                   if request["kind"] == "client-script"]
        self.assertEqual(scripts, ["Z36_Event005"])
        event = self.delivered("tutorial_event")[0]
        self.assertEqual(event["event"], "Mon_Crystal1_Dead")
        self.assertIn("handler:On_Scene05", event["delivered"])

    def test_the_third_crystal_death_spawns_the_stone_barriers_portal(self):
        # Mon_Crystal3_Dead switches Key_Eff_M3_Warp on: the BG_gate_ff_01
        # portal at (7207,6440,18058). Live carries it in the entry burst
        # (fieldC 2, tail 0x80) and answers this death with 0x3d state 3
        # (t=156.012). The lab entry-spawns it at first entry; fired here
        # without an entry report, the status path spawns it once with
        # the live fieldC/tail before the status frame.
        triggers = self.make_triggers()
        triggers.fire_event("test", "Mon_Crystal3_Dead")
        portal = [request for request in self.worker.requests
                  if request["kind"] == "device-spawn"
                  and request["entityId"] == 209]
        self.assertEqual(portal, [{"kind": "device-spawn", "entityId": 209,
                                   "templateIndex": 818,
                                   "position": {"x": 7207, "y": 6440,
                                                "z": 18058, "heading": 0},
                                   "fieldC": 2, "tail": 128}])
        kinds = [(request["kind"], request.get("entityId", request.get("objectId")))
                 for request in self.worker.requests]
        self.assertLess(kinds.index(("device-spawn", 209)),
                        kinds.index(("object-status", 209)))
        statuses = [request for request in self.worker.requests
                    if request["kind"] == "object-status"
                    and request["objectId"] == 209]
        self.assertEqual(statuses, [{"kind": "object-status", "objectId": 209,
                                     "state": 3, "flags": 0}])
        event = self.delivered("tutorial_event")[-1]
        self.assertIn("object on:Key_Eff_M3_Warp", event["delivered"])
        triggers.fire_event("test", "Mon_Crystal3_Dead")
        self.assertEqual(len([request for request in self.worker.requests
                              if request["kind"] == "device-spawn"
                              and request["entityId"] == 209]), 1)

    def test_the_iris_conversation_switches_the_crystal_on(self):
        triggers = self.make_triggers()
        triggers.fire_event("test", "CL_Tu_M1_Irise")
        scripts = [request["name"] for request in self.worker.requests
                   if request["kind"] == "client-script"]
        self.assertEqual(scripts, ["Z36_Event004"])
        activated = [request["objectId"] for request in self.worker.requests
                     if request["kind"] == "object-activate"]
        # Key_Mon_M1_Crystal (the NPC crystal) is activated on the wire;
        # Key_Dev_M1_TipBox5 is a trigger volume, armed server-side only
        # (no frame, live never spawns BBox volumes).
        self.assertIn(2000 + 22, activated)
        self.assertIn("Key_Dev_M1_TipBox5", triggers.armed)

    def test_the_killable_crystal_replaces_the_baked_npc_vessel(self):
        # live 76.717/18: the fresh MON crystal 0x42 takes the NPC vessel's
        # coordinates, and S2C 0x45 deletes the green vessel a moment before.
        triggers = self.make_triggers()
        triggers.fire_event("test", "CL_Tu_M1_Irise")
        kinds = [request["kind"] for request in self.worker.requests]
        removal = [request for request in self.worker.requests
                   if request["kind"] == "object-remove"][0]
        self.assertEqual(removal["objectIds"], [2000 + 22])
        crystal = [request for request in self.worker.requests
                   if request["kind"] == "entity-spawn"
                   and request["templateIndex"] == 467]
        self.assertEqual(len(crystal), 1)
        self.assertLess(kinds.index("object-remove"),
                        kinds.index("entity-spawn"))
        spot = self.delivered("tutorial_sibling_hidden")[0]
        self.assertEqual(spot["sibling"], "Key_Mon_M1_Crystal")

    def test_the_fallen_crystal_hands_the_spot_back_to_the_npc_vessel(self):
        # live re-entry respawned the NPC vessel from its own baked body at
        # t=159.676; the laboratory does it at the killable crystal's fall.
        triggers = self.make_triggers()
        triggers.fire_event("test", "CL_Tu_M1_Irise")
        monster = triggers.monsters["MON_TU_CRYSTAL_N_1"]
        monster["hp"] = 1
        body = "00" + pack_position(8038, 4425, 5523) + "8300" \
            + monster["id"].to_bytes(2, "little").hex()
        frame = {"opcode": 0x4D, "logicalHex": logical_frame(0x4D, body),
                 "bodyHex": body}
        triggers.answer(frame)
        restore = [request for request in self.worker.requests
                   if request["kind"] == "entity-spawn"
                   and request["entityId"] == 2000 + 22]
        self.assertEqual(len(restore), 1)
        self.assertEqual((restore[0]["templateIndex"], restore[0]["position"]),
                         (2007, {"x": 8038, "y": 5523, "z": 4425, "heading": 0}))
        spot = self.delivered("tutorial_sibling_restored")[0]
        self.assertEqual(spot["sibling"], "Key_Mon_M1_Crystal")
        # The vessel never comes back twice: a second death chain is nothing.
        triggers.fire_event("test", "Mon_Crystal1_Dead")
        self.assertEqual(len([request for request in self.worker.requests
                              if request["kind"] == "entity-spawn"
                              and request["entityId"] == 2000 + 22]), 1)

    def test_a_statue_kill_drops_the_ground_loot(self):
        # live t=17.828: the first statue's fall sent 0x44 (ground id 2501,
        # the type-4 / content-0 / count 4 potion key) after the tip, before
        # the 0x5a experience. The captures keep the ground position.
        shop = FakeShop()
        triggers = self.make_triggers(shop=shop)
        key = "Key_Mon_M1_PotDesperate1"
        monster = triggers.monsters[key]
        # The scene's lazy spawn put the creature on screen (the 0x42) first.
        triggers.spawned.add(monster["id"])
        monster["hp"] = 1
        body = "00" + pack_position(int(monster["x"]), int(monster["z"]),
                                    int(triggers.objects[key]["y"] or 0)) \
            + "8300" + monster["id"].to_bytes(2, "little").hex()
        frame = {"opcode": 0x4D, "logicalHex": logical_frame(0x4D, body),
                 "bodyHex": body}
        triggers.answer(frame)
        loot = [request for request in self.worker.requests
                if request["kind"] == "ground-item"]
        self.assertEqual(loot, [{"kind": "ground-item", "objectId": 2501,
                                 "position": "b4f03f10fe00bd0a",
                                 "item": {"type": 4, "content": 0, "count": 4},
                                 "serial": lab.GROUND_ITEM_OWNER_ID,
                                 "flag": 0}])
        kinds = [request["kind"] for request in self.worker.requests]
        # tip -> loot -> experience (live 17.822..17.828).
        self.assertLess(kinds.index("message"), kinds.index("ground-item"))
        self.assertLess(kinds.index("ground-item"), kinds.index("exp"))
        # The pickup path answers C2S 0x54 only for ground_items entries, so
        # the drop must reach the store (run 20261026-102300 t=26.1 loot_rejected).
        self.assertEqual(shop.registrations,
                         [(2501, "b4f03f10fe00bd0a",
                           {"type": 4, "content": 0, "count": 4}, True)])
        tips = [request for request in self.worker.requests
                if request["kind"] == "message"]
        self.assertEqual(tips[0], {"kind": "message", "subtype": 0x08,
                                   "name": "TIP_Tutorial005"})


    def test_talking_to_iris_runs_the_recorded_conversation_event(self):
        triggers = self.make_triggers()
        iris = triggers.objects_by_id[2003]
        self.assertEqual((iris["key"], iris["click_event"]),
                         ("Key_Npc_M1_IRISE", "CL_Tu_M1_Irise"))
        # Ground truth order first: before the statue page ran, a talk cannot
        # talk the Kasias cutscene into existence (TUTORIAL_TALK_PREREQS).
        triggers.answer(talk_frame(2003))
        talk = self.delivered("tutorial_talk")[0]
        self.assertEqual((talk["target"], talk["event"], talk["gated"]),
                         ("Key_Npc_M1_IRISE", "", ("CL_Tu_M1_Irise-2",)))
        self.assertEqual([request["name"] for request in self.worker.requests
                          if request["kind"] == "client-script"], [])
        # After the statue page ran but while the statues still stood, the talk
        # waits for their fall (live: the first talk came at t=44.8, after the
        # statue combat; interactive-20261026-071655 row 24 talked at t=24.6
        # and Kasias appeared inside the statue phase).
        triggers.paused = True
        triggers.release_page = "CL_Tu_M1_Irise-2"
        triggers.answer(end_frame())
        triggers.answer(talk_frame(2003))
        talk = self.delivered("tutorial_talk")[-1]
        self.assertEqual((talk["event"], talk["gated"]),
                         ("", "standing:MON_Tu_Pot_N_Desperate"))
        # The statue trio's fall opens the page: the talk walks to On_Scene03
        # (live t=44.824, the run's first 0x53 in map 36).
        self.run_to_kasias(triggers)
        talk = self.delivered("tutorial_talk")[-1]
        self.assertEqual((talk["target"], talk["event"]),
                         ("Key_Npc_M1_IRISE", "CL_Tu_M1_Irise-1"))
        self.assertEqual(talk["advanced"], "CL_Tu_M1_Irise")
        scripts = [request["name"] for request in self.worker.requests
                   if request["kind"] == "client-script"]
        self.assertEqual(scripts, ["Z36_Event003"])
        events = [event["event"] for event in self.delivered("tutorial_event")]
        self.assertIn("CL_Tu_M1_Irise-1", events)
        # The statue page lazy-spawns the statue trio, killing the trio places
        # PotPalor (the "-0" companion), the talk's cutscene lazy-spawns the
        # Kasias trio, and the combat tip box arms.
        spawned = [request["templateIndex"] for request in self.worker.requests
                   if request["kind"] == "entity-spawn"]
        self.assertEqual(([tpl for tpl in spawned if tpl != 448],
                          spawned.count(448)), ([458, 457, 459, 461], 3))
        self.assertIn("Key_Dev_M1_TipBox5", triggers.armed)
        # Another talk cannot walk further: the crystal page belongs to the
        # Kasias kill chain only (no second Z36_Event004, no second crystal).
        triggers.answer(talk_frame(2003))
        self.assertEqual(self.delivered("tutorial_talk")[-1]["event"], "")

    def test_the_kasias_death_raises_the_recorded_event(self):
        triggers = self.make_triggers()
        kasias = triggers.monsters["Key_Mon_M1_Kasias1"]
        self.assertEqual((kasias["max_hp"], kasias["death_event"]),
                         (8834, "Mon_M1_Kasias_Dead"))
        # Before the scene spawns them, swings cannot land: the creature
        # does not exist on the client's screen yet.
        triggers.answer(attack_frame(kasias["id"]))
        recorded = self.delivered("tutorial_attack")[-1]
        self.assertEqual((recorded["target"], recorded["reason"]),
                         (kasias["id"], "creature not live yet"))
        self.assertEqual(kasias["hp"], 8834)
        # The phases (statue page + Iris talk) lazy-spawn the trio; the live
        # entity ids ride the same dicts.
        self.run_to_kasias(triggers)
        # The attack on the Kasias takes the hit off it.
        triggers.answer(attack_frame(kasias["id"]))
        self.assertEqual(kasias["hp"], 8834 - lab.attack_damage(8834))
        attacks = self.delivered("tutorial_attack")
        self.assertEqual((attacks[-1]["target"], attacks[-1]["hp"]),
                         ("Key_Mon_M1_Kasias1", 8834 - lab.attack_damage(8834)))
        # Enough hits and the creature dies -- but the ground truth keeps the
        # trio's shared row silent per kill (live kills at 61.6/62.6/65.3 s).
        for other in ("Key_Mon_M1_Kasias1", "Key_Mon_M1_Kasias2", "Key_Mon_M1_Kasias3"):
            creature = triggers.monsters[other]
            creature["hp"] = 1
        for other in ("Key_Mon_M1_Kasias1", "Key_Mon_M1_Kasias2", "Key_Mon_M1_Kasias3"):
            creature = triggers.monsters[other]
            triggers.answer(attack_frame(creature["id"],
                                         x=int(creature["x"]), z=int(creature["z"])))
        self.assertEqual(triggers.monsters["Key_Mon_M1_Kasias3"]["hp"], 0)
        # The trio's fall raises the shared row once (which hands over to its
        # numbered sibling: the arrow and the tip), advances the Iris
        # conversation (crystal + Z36_Event004, live t=76.718/9) and stops.
        fired = [event["event"] for event in self.delivered("tutorial_event")]
        self.assertEqual(fired.count("Mon_M1_Kasias_Dead"), 1)
        self.assertIn("CL_Tu_M1_Irise", fired)
        scripts = [request["name"] for request in self.worker.requests
                   if request["kind"] == "client-script"]
        # Z36_Event003 came with the talk phase; Z36_Event004 with the kill.
        self.assertEqual(scripts, ["Z36_Event003", "Z36_Event004"])
        # The tips that arrived while the talk's cutscene held the zone flush
        # at the next pause release: the statue-chain tips (005 x3 + 006 from
        # the helper's statue kills), then 023 from the Kasias fall and 012
        # behind the Event004 pause (live t=74.3 / 76.7).
        triggers.answer(end_frame())
        tips = [request["name"] for request in self.worker.requests
                if request["kind"] == "message"]
        self.assertEqual(tips, ["TIP_Tutorial004", "TIP_Tutorial005",
                                "TIP_Tutorial005", "TIP_Tutorial005",
                                "TIP_Tutorial006", "TIP_Tutorial023",
                                "TIP_Tutorial012"])
        # The conversation page the kill chain advanced is spent.
        self.assertIn("CL_Tu_M1_Irise", triggers.conversation_used)

    def test_a_kill_reports_the_new_total_experience(self):
        # The recorded server answers a kill with S2C 0x5a carrying the character's
        # new total (575, 1150, 1725 for three statues) and the client prints
        # the delta as "EXP n". The lab sends the killed creature's column-7
        # value on top of its own running total.
        triggers = self.make_triggers()
        self.run_to_kasias(triggers)
        kasias = triggers.monsters["Key_Mon_M1_Kasias1"]
        kasias["hp"] = 1
        triggers.answer(attack_frame(kasias["id"]))
        rewards = [request for request in self.worker.requests
                   if request["kind"] == "exp"]
        # The helper's three statue kills report first (3199 each, the live
        # statue column-7 value), then the Kasias kill adds its own.
        self.assertEqual(rewards, [{"kind": "exp", "total": 3199},
                                   {"kind": "exp", "total": 6398},
                                   {"kind": "exp", "total": 9597},
                                   {"kind": "exp", "total": 2966 + 9597}])
        recorded = self.delivered("tutorial_reward")
        self.assertEqual((recorded[-1]["exp"], recorded[-1]["total"]),
                         (2966, 2966 + 9597))
        self.assertEqual(triggers.outbox, [])

    def test_a_target_selection_does_not_take_hit_points(self):
        # Pressing Z targets the creature and the client announces it with C2S
        # 0x52; the fight's 50 swings were all 0x4d, so a selection on its own
        # must not move the bar.
        triggers = self.make_triggers()
        kasias = triggers.monsters["Key_Mon_M1_Kasias1"]
        triggers.answer(select_frame(kasias["id"]))
        self.assertEqual(kasias["hp"], kasias["max_hp"])
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "damage"], [])
        selected = self.delivered("tutorial_target")
        self.assertEqual(selected[0]["target"], "Key_Mon_M1_Kasias1")
        self.assertTrue(selected[0]["monster"])

    def test_the_keyless_corridor_wiverns_take_hits(self):
        # live 061441: the entry burst carries both row-449 Wiverns (4001/4002
        # on the recorded server) and the player kills each for exactly their
        # 9634 HP (t=94.5 and t=109.7). Their MIF rows carry key None_Key, so
        # the loader dropped them from the combat registry while the entry
        # burst still drew them: swings beside the first one recorded
        # "no creature in reach" (interactive-20261209-082551).
        triggers = self.make_triggers()
        wiverns = sorted((m for m in triggers.monsters.values() if m["row"] == 449),
                         key=lambda m: m["id"])
        self.assertEqual([m["id"] for m in wiverns], [2004, 2005])
        for monster in wiverns:
            self.assertEqual(monster["max_hp"], 9634)
            self.assertTrue(triggers._fightable(monster))
        # The targeted swing (0x4d names the world id) lands on the first.
        triggers.answer(attack_frame(2004, x=int(wiverns[0]["x"]), z=int(wiverns[0]["z"])))
        first = wiverns[0]
        self.assertEqual(first["hp"], 9634 - lab.attack_damage(9634))
        attack = self.delivered("tutorial_attack")[-1]
        self.assertEqual((attack["target"], attack["hp"]),
                         (first["key"], first["hp"]))
        # The proximity swing (0x4c, no target) beside the second -- the exact
        # shape the recorded run lost -- resolves to it by distance.
        body = "00" + pack_position(14478, 8524, 6244)
        frame = {"opcode": 0x4C, "logicalHex": logical_frame(0x4C, body),
                 "bodyHex": body}
        triggers.answer(frame)
        second = wiverns[1]
        self.assertEqual(second["hp"], 9634 - lab.attack_damage(9634))
        # And the first one dies through the generic kill path: EXP notice and
        # the 0x68 despawn, like every other tutorial creature.
        first["hp"] = 1
        triggers.answer(attack_frame(2004, x=int(wiverns[0]["x"]), z=int(wiverns[0]["z"])))
        self.assertEqual(first["hp"], 0)
        rewards = self.delivered("tutorial_reward")
        self.assertEqual((rewards[-1]["target"], rewards[-1]["exp"]),
                         (first["key"], 3178))
        despawned = [r for r in self.worker.requests
                     if r["kind"] == "object-activate" and r["objectId"] == 2004
                     and r["state"] == 0]
        self.assertEqual(len(despawned), 1)


if __name__ == "__main__":
    unittest.main()
