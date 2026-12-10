"""Tutorial collision boxes: geometry, edge-triggering and the EF_* handlers.

The recorded server zone script binds 26 MIF collision boxes to EF_* handlers
(qeon/catalog/tutorial-driver.json). The lab responder tests the client's own
position reports against those boxes and answers a rising edge with the
handler's RunClientScript as S2C 0x6c -- the packet verified end to end in
var/artifacts/tutorial-scene-01. These tests pin that logic without a socket or
the game client.
"""

from pathlib import Path
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402

CATALOG = lab.TUTORIAL_CATALOG
SPEC = lab.TUTORIAL_DRIVER
EVENTS = lab.TUTORIAL_EVENTS


def logical_frame(proto: int, body_hex: str) -> str:
    body = bytes.fromhex(body_hex)
    header = (6 + len(body)).to_bytes(2, "little") + proto.to_bytes(2, "little") + b"\x00\x00"
    return (header + body).hex()


def pack_position(x: int, z: int, y: int, heading: int = 0) -> str:
    value = ((heading & 0x1FF) | ((x & 0x7FFFF) << 9) | ((z & 0x7FFFF) << 28)
             | ((y & 0x1FFFF) << 47))
    return value.to_bytes(8, "little").hex()


def position_frame(proto: int, packed_hex: str) -> str:
    # 0x48 carries a trailing u16 (10-byte body); the other carriers are 8-byte.
    body = packed_hex + ("0000" if proto == 0x48 else "")
    return logical_frame(proto, body)


def spawn_frame(map_id: int, packed_hex: str) -> str:
    body = bytearray(48)
    body[0:4] = (1).to_bytes(4, "little")
    body[38:40] = map_id.to_bytes(2, "little")
    body[40:48] = bytes.fromhex(packed_hex)
    return logical_frame(0x15, body.hex())


# Catalog placements (MIF x, height y, z) used below.
SPAWN = pack_position(8062, 1289, 4789)        # inside Key_Dev_M1_TipBox1
SCENE_BOX = pack_position(8017, 3383, 5491)    # inside Key_Dev_M1_SCEBox1
TIPBOX5 = pack_position(8539, 4191, 5498)      # Key_Dev_M1_TipBox5, off at init
COLBOX8 = pack_position(5956, 4550, 5486)      # Key_Dev_M1_ColBox8 -> EF_Scene07
PORTAL_SOUTH = pack_position(8010, 5371, 5470)  # south of the 500-unit Portal box
PORTAL_NORTH = pack_position(8010, 6644, 5470)  # north of it, one report later
# Lab world ids of the TU_STONEMAN_GATE pairs (M1/M2/M4 Gate+ColBox1),
# spawned once at first entry with fieldC 2. Tests that assert exact
# first-report replies filter these out; entry spawning itself is
# pinned by test_stoneman_gates_spawn_at_entry_not_at_crystal_death.
STONEMAN_GATE_IDS = (102, 115, 117, 118, 129, 130)
# Every entry-burst visual device (stone-man pairs plus the stage-2
# entry states), spawned once at first entry with a live fieldC/tail.
# Exact-reply tests filter these spawns out the same way.
_ENTRY_OBJECTS = lab.load_tutorial_objects(CATALOG)
ENTRY_DEVICE_IDS = frozenset(
    [_ENTRY_OBJECTS[key]["id"] for key in lab.TUTORIAL_DEVICE_ENTRY_STATES
     if key in _ENTRY_OBJECTS] + list(STONEMAN_GATE_IDS))


class StubWorker:
    """Records client-script requests and answers with a marker wire."""

    def __init__(self, ok=True):
        self.requests = []
        self.ok = ok

    def build(self, request):
        self.requests.append(request)
        if not self.ok:
            raise RuntimeError("stub rejected")
        kind = request["kind"]
        wire = {"zone-pause": b"pause-wire",
                "object-activate": b"activate-wire" if request.get("state", 1)
                else b"deactivate-wire",
                "entry": b"entry-wire", "message": b"message-wire",
                "damage": b"damage-wire", "entity-spawn": b"entity-spawn",
                "device-spawn": b"device-spawn"}.get(kind, b"script-wire")
        return {"ok": True, "kind": kind, "proto": 0x6C, "frames": 1, "wire": wire,
                "scene": request.get("scene") or request.get("zone"),
                "mapId": 4 if kind == "entry" else None}


class BoxGeometryTest(unittest.TestCase):
    def test_axis_aligned_extents_and_the_vertical_band(self):
        box = {"x": 0, "z": 0, "y": 1000, "heading": 0,
               "dx": 2500, "dy": 150, "dz": 900, "radius": None}
        self.assertTrue(lab.inside_tutorial_box(box, 1200, 400, 1010))
        self.assertFalse(lab.inside_tutorial_box(box, 1300, 0, 1000))  # past dx/2
        self.assertFalse(lab.inside_tutorial_box(box, 0, 500, 1000))   # past dz/2
        # The MIF y may be the box base or its centre; the band accepts the
        # adjacent unit of the same corridor floor but not the next storey.
        edge = 1000 + 75 + lab.TUTORIAL_VERTICAL_SLACK_UNITS
        self.assertTrue(lab.inside_tutorial_box(box, 0, 0, edge))
        self.assertFalse(lab.inside_tutorial_box(box, 0, 0, edge + 1))
        self.assertFalse(lab.inside_tutorial_box(box, 0, 0, 1300))

    def test_rotated_box_uses_its_own_axes(self):
        box = {"x": 0, "z": 0, "y": 1000, "heading": 90,
               "dx": 2500, "dy": 150, "dz": 900, "radius": None}
        # A 90-degree yaw puts the long axis on z; the short axis on x.
        self.assertTrue(lab.inside_tutorial_box(box, 0, 1200, 1000))
        self.assertFalse(lab.inside_tutorial_box(box, 1200, 0, 1000))

    def test_huge_rows_fall_back_to_a_radius(self):
        # The MIF placement bounds are +/-10000 on both horizontal axes
        # (20,000 cube); the radius fallback uses that half-extent.
        box = {"x": 0, "z": 0, "y": 1000, "heading": 0, "dx": 0, "dy": 0, "dz": 0,
               "radius": lab.TUTORIAL_HUGE_RADIUS_UNITS}
        self.assertEqual(lab.TUTORIAL_HUGE_RADIUS_UNITS, 10000)
        self.assertTrue(lab.inside_tutorial_box(box, 400, 0, 1000))
        self.assertFalse(lab.inside_tutorial_box(box, 20000, 0, 1000))

    def test_catalog_geometry_matches_the_mif_rows(self):
        spec = json.loads(SPEC.read_text())
        objects = lab.load_tutorial_objects(CATALOG)
        boxes = lab.load_tutorial_boxes(spec, objects)
        self.assertEqual(len(boxes), len(spec["bindings"]))
        sce = boxes["Key_Dev_M1_SCEBox1"]
        self.assertEqual((sce["x"], sce["y"], sce["z"], sce["dx"], sce["dy"], sce["dz"],
                          sce["radius"]),
                         (8017, 5494, 3383, 2500, 150, 900, None))
        huge = boxes["Key_Dev_M1_HUGEBox1"]
        self.assertEqual((huge["dx"], huge["radius"]), (0, lab.TUTORIAL_HUGE_RADIUS_UNITS))
        # The player spawns inside the first tip box -- that is what starts the
        # recorded tip chain in the original tutorial.
        self.assertTrue(lab.inside_tutorial_box(boxes["Key_Dev_M1_TipBox1"],
                                               8062, 1289, 4788))


class TutorialTriggersTest(unittest.TestCase):
    def make_triggers(self, worker=None, clock=None, events=None,
                      practice_dummy=False):
        # The roaming tick is QC_ROAM opt-in (client crash gate); these
        # tests exercise it, so enable it for the class's drivers and
        # restore the environment after each test.
        previous = os.environ.get("QC_ROAM")
        os.environ["QC_ROAM"] = "1"

        def restore_roam_env():
            if previous is None:
                os.environ.pop("QC_ROAM", None)
            else:
                os.environ["QC_ROAM"] = previous

        self.addCleanup(restore_roam_env)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.events = []
        self.worker = worker or StubWorker()
        spec = json.loads(SPEC.read_text())
        objects = lab.load_tutorial_objects(CATALOG)
        boxes = lab.load_tutorial_boxes(spec, objects)
        # A fixed clock keeps the entry-scene timer (TUTORIAL_ENTRY_SCENE_DELAY
        # after arming) in the future unless a test advances it on purpose.
        triggers = lab.TutorialTriggers(self.worker, 2, boxes, objects, spec,
                                        Path(directory.name) / "tutorial.jsonl",
                                        self.events.append,
                                        clock=clock or (lambda: 100.0),
                                        events=events if events is not None else
                                        json.loads(EVENTS.read_text()),
                                        stats=json.loads(lab.TUTORIAL_NPC_STATS.read_text()),
                                        practice_dummy=practice_dummy,
                                        state=lambda: {"gold": 7, "cash": 9, "items": [],
                                                       "headers": []})
        self.addCleanup(triggers.trigger_log.close)
        return triggers

    def test_practice_dummy_spawns_once_next_to_first_position(self):
        triggers = self.make_triggers(practice_dummy=True)
        frame = {"opcode": 0x48, "logicalHex": position_frame(0x48, SPAWN)}
        replies = triggers.answer(frame)
        dummy_steps = [step for step, _wire in replies
                       if step.startswith("tutorial:practice-dummy:")]
        self.assertEqual(dummy_steps, ["tutorial:practice-dummy:2048"])
        requests = [request for request in self.worker.requests
                    if request.get("kind") == "entity-spawn"
                    and request.get("entityId") == 2048]
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["templateIndex"], 448)
        # Lab-only hostility stat so the client's relation check accepts
        # the dummy as a target (live monsters carry -2; see tutorial.py).
        self.assertEqual(requests[0].get("stat"), -1)
        replies = triggers.answer(frame)
        self.assertEqual([step for step, _wire in replies
                          if "practice-dummy" in step], [])

    def fires(self):
        return [event for event in self.events if event["kind"] == "tutorial_trigger"]

    def replies_without_gate_spawns(self, replies):
        steps = {f"tutorial:device:{object_id}" for object_id in ENTRY_DEVICE_IDS}
        return [reply for reply in replies if reply[0] not in steps]

    def requests_without_gate_spawns(self):
        return [request for request in self.worker.requests
                if not (request["kind"] == "device-spawn"
                        and request.get("entityId") in ENTRY_DEVICE_IDS
                        and "fieldC" in request)]

    def test_platform_status_syncs_periodically_via_the_scheduler(self):
        # The TU_Step platform (id 3502) only moves while the server keeps
        # sending its S2C 0x3d status (3, 0): the live capture repeats it
        # every ~4.5 s. set_scheduler arms the chain on the deferred slot,
        # each tick re-arms the next one, and a newer scheduler or a warp
        # out of the tutorial map ends/skips the send without killing it.
        triggers = self.make_triggers()
        scheduled = []
        triggers.set_scheduler(
            lambda delay, step, reply: scheduled.append((delay, step, reply)))
        # The platform sync is armed first; the fountain tick, the
        # floor-fire cycle and the creature roam tick ride the same
        # scheduler after it (see set_scheduler).
        self.assertEqual(len(scheduled), 4)
        delay, step, reply = scheduled[0]
        self.assertEqual(delay, lab.TUTORIAL_PLATFORM_SYNC_FIRST_DELAY)
        self.assertEqual(step, "tutorial:object-status:3502")
        self.assertEqual(scheduled[1][1], "tutorial:water-tick:3503")
        self.assertEqual(scheduled[1][0], lab.TUTORIAL_WATER_TICK_SECONDS)
        self.assertEqual(scheduled[2][1], "tutorial:fire-columns")
        self.assertEqual(scheduled[2][0],
                         lab.TUTORIAL_FIRE_FIRST_DELAY_SECONDS)
        self.assertEqual(scheduled[3][1], "tutorial:roam-tick")
        self.assertEqual(scheduled[3][0], lab.TUTORIAL_ROAM_TICK_SECONDS)
        self.assertEqual(reply(), b"script-wire")
        self.assertEqual(self.worker.requests,
                         [{"kind": "object-status", "objectId": 3502,
                           "state": 3, "flags": 0}])
        self.assertEqual(len(scheduled), 5)
        self.assertEqual(scheduled[4][0], lab.TUTORIAL_PLATFORM_SYNC_INTERVAL)
        # Outside the tutorial map the tick sends nothing but stays armed.
        triggers.map_state = {"map_id": 97}
        skipped = []
        triggers.set_scheduler(
            lambda delay, step, reply: skipped.append((delay, step, reply)))
        self.assertIsNone(skipped[0][2]())
        self.assertEqual(len(skipped), 5)
        self.assertEqual(len(self.worker.requests), 1)
        # The superseded chain from the first scheduler is dead.
        self.assertIsNone(scheduled[4][2]())

    def test_spawned_kasias_chase_the_player_and_bite_in_reach(self):
        # Kasias1 carries walk/run speeds in its row; statues and crystals
        # carry 0/0 and must never receive a movement leg. Before its
        # scene activation spawn the tick leaves it alone entirely.
        self.now = 100.0
        triggers = self.make_triggers(clock=lambda: self.now)
        scheduled = []
        triggers.set_scheduler(
            lambda delay, step, reply: scheduled.append((delay, step, reply)))
        roam_reply = next(reply for _delay, step, reply in scheduled
                          if step == "tutorial:roam-tick")
        kasia = triggers.monsters["Key_Mon_M1_Kasias1"]
        triggers.position = pack_position(7500, 4956, 5498)
        self.assertIsNone(roam_reply())
        self.assertEqual([r for r in self.worker.requests
                          if r.get("kind") == "encode"], [])
        triggers.spawned.add(kasia["id"])
        self.assertIsNotNone(roam_reply())
        encodes = [r for r in self.worker.requests if r.get("kind") == "encode"]
        self.assertEqual(len(encodes), 1)
        frame = encodes[0]["frames"][0]
        self.assertEqual(frame["proto"], 0x4d)
        body = bytes.fromhex(frame["body_hex"])
        self.assertEqual(int.from_bytes(body[0:2], "little"), kasia["id"])
        from labserver.proto import unpack_position
        # One chase order: fallback packed pos = player position,
        # tail 0, target = lab player world id 1 (body bytes 12..14).
        self.assertEqual(unpack_position(body[2:10].hex()),
                         (7500, 4956, 5498, 0))
        self.assertEqual(int.from_bytes(body[12:14], "little"), 1)
        statue_ids = {m["id"] for m in triggers.monsters.values()
                      if m["row"] in (457, 458, 459)}
        encode_ids = [int.from_bytes(bytes.fromhex(f["body_hex"])[0:2], "little")
                      for req in encodes for f in req["frames"]]
        self.assertTrue(statue_ids.isdisjoint(encode_ids))
        # In reach the tick bites on the 2 s cooldown, not every tick.
        triggers.vitals = {"hp": 9000, "mp": 0, "max_hp": 9000, "max_mp": 0}
        triggers.player_hp = 9000
        triggers.position = pack_position(8100, 4956, 5498)
        self.now = 100.2
        self.assertIsNotNone(roam_reply())
        bites = [r for r in self.worker.requests if r.get("kind") == "damage"
                 and r.get("attackerId") == kasia["id"]]
        self.assertEqual(len(bites), 1)
        self.assertIsNone(roam_reply())
        self.assertEqual(len([r for r in self.worker.requests
                              if r.get("kind") == "damage"
                              and r.get("attackerId") == kasia["id"]]), 1)
        # A cutscene pause freezes the chase completely.
        triggers.paused = True
        enc_before = len([r for r in self.worker.requests
                          if r.get("kind") == "encode"])
        self.assertIsNone(roam_reply())
        self.assertEqual(len([r for r in self.worker.requests
                              if r.get("kind") == "encode"]), enc_before)

    def test_lever_use_raises_the_linked_bridge(self):
        # LinkToDevice in the .gm InitZone: using the M3 lever also
        # activates the linked bridge (and its collision box).
        triggers = self.make_triggers(clock=lambda: 100.0)
        triggers.answer({"opcode": 0x3D,
                         "bodyHex": (146).to_bytes(2, "little").hex()})
        spawns = [r for r in self.worker.requests
                  if r["kind"] == "device-spawn" and r.get("entityId") == 135]
        self.assertEqual(len(spawns), 1)
        activates = [r for r in self.worker.requests
                     if r["kind"] == "object-activate" and r.get("objectId") == 135]
        self.assertEqual(len(activates), 1)
        self.assertEqual(activates[0]["state"], 1)
        links = [e for e in self.events if e["kind"] == "tutorial_device_link"]
        self.assertEqual({e["linked"] for e in links},
                         {"Key_Dev_M3_Bridge", "Key_Dev_M3_ColBox4"})

    def test_chase_leashes_home_and_resets_hp(self):
        self.now = 100.0
        triggers = self.make_triggers(clock=lambda: self.now)
        scheduled = []
        triggers.set_scheduler(
            lambda delay, step, reply: scheduled.append((delay, step, reply)))
        roam_reply = next(reply for _delay, step, reply in scheduled
                          if step == "tutorial:roam-tick")
        kasia = triggers.monsters["Key_Mon_M1_Kasias1"]
        triggers.spawned.add(kasia["id"])
        kasia["hp"] = 100
        triggers.position = pack_position(7500, 4956, 5498)
        roam_reply()
        self.assertIsNotNone(kasia.get("roam_chase_pos"))
        # Fleeing far from the anchor breaks the chase: respawn full HP.
        triggers.position = pack_position(8030, 1500, 5498)
        self.now = 101.0
        roam_reply()
        leashes = [e for e in self.events if e["kind"] == "tutorial_roam_leash"]
        self.assertEqual(len(leashes), 1)
        self.assertEqual(kasia["hp"], kasia["max_hp"])
        self.assertIsNone(kasia.get("roam_chase_pos"))
        self.assertTrue(any(r["kind"] == "entity-spawn"
                            and r.get("templateIndex") == 448
                            for r in self.worker.requests))
        # Staying far away must not respawn-loop: further ticks while
        # player is beyond the leash send nothing more for this mob.
        spawns_before = len([r for r in self.worker.requests
                             if r["kind"] == "entity-spawn"])
        self.now = 102.0
        roam_reply()
        roam_reply()
        self.assertEqual(len([r for r in self.worker.requests
                              if r["kind"] == "entity-spawn"]), spawns_before)
        self.assertEqual(len([e for e in self.events
                              if e["kind"] == "tutorial_roam_leash"]), 1)

    def test_practice_dummy_never_chases_or_bites_from_the_tick(self):
        # The dummy borrows the Kasias row (positive speeds): without the
        # exclusion the tick made it chase and bite the player every 2 s.
        self.now = 100.0
        triggers = self.make_triggers(clock=lambda: self.now)
        scheduled = []
        triggers.set_scheduler(
            lambda delay, step, reply: scheduled.append((delay, step, reply)))
        roam_reply = next(reply for _delay, step, reply in scheduled
                          if step == "tutorial:roam-tick")
        dummy = triggers.monsters.get("LAB_PracticeDummy")
        if dummy is None:
            triggers.monsters["LAB_PracticeDummy"] = {
                "key": "LAB_PracticeDummy", "row": 448, "id": 2048,
                "x": 7500, "z": 4956, "hp": 8834, "max_hp": 8834, "exp": 0,
                "death_event": "", "click_event": ""}
            dummy = triggers.monsters["LAB_PracticeDummy"]
        triggers.spawned.add(dummy["id"])
        triggers.position = pack_position(7600, 4956, 5498)
        self.assertIsNone(roam_reply())
        self.assertEqual([r for r in self.worker.requests
                          if r.get("kind") in ("encode", "damage")], [])

    def test_water_up_fountain_bounces_from_the_pit_on_a_cooldown(self):
        # TU_water_up (device 3503): the recorded server answers a grounded
        # report in the pit with 0x5e LINK_TO_DEVICE (start == end == the
        # reported position) then 0x3d status (0, 0x4000) -- live t=139.751
        # for the report at (14179, 14848, 5161) heading 276, repeated at
        # t=141.809 and t=144.442. The lab fires the same pair, throttled by
        # the 2 s cooldown, and stays silent on the floor above the pit.
        now = [100.0]
        triggers = self.make_triggers(clock=lambda: now[0])
        pit = pack_position(14179, 14848, 5161, 276)
        upper = pack_position(14115, 14838, 5788)

        def water_steps(out):
            return [step for step, _wire in out
                    if step.startswith(("tutorial:water-link:",
                                         "tutorial:object-status:3503"))]

        out = triggers.answer({"opcode": 0x48,
                               "logicalHex": position_frame(0x48, pit)})
        self.assertEqual(water_steps(out),
                         ["tutorial:water-link:3503",
                          "tutorial:object-status:3503"])
        position = {"x": 14179, "y": 5161, "z": 14848, "heading": 276}
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] in ("device-link", "object-status")],
                         [{"kind": "device-link", "characterId": 1,
                           "deviceId": 3503, "start": position, "end": position,
                           "followMove": False},
                          {"kind": "object-status", "objectId": 3503,
                           "state": 0, "flags": 0x4000}])
        self.assertIn({"kind": "tutorial_water_up", "object_id": 3503,
                       "position": [14179, 14848, 5161]}, self.events)
        # A second report inside the cooldown does not bounce again.
        out = triggers.answer({"opcode": 0x48,
                               "logicalHex": position_frame(0x48, pit)})
        self.assertEqual(water_steps(out), [])
        # Past the cooldown the fountain fires again.
        now[0] += lab.TUTORIAL_WATER_COOLDOWN_SECONDS + 0.1
        out = triggers.answer({"opcode": 0x48,
                               "logicalHex": position_frame(0x48, pit)})
        self.assertEqual(len(water_steps(out)), 2)
        # The floor above the pit (same x/z, y=5788) never fires it.
        now[0] += lab.TUTORIAL_WATER_COOLDOWN_SECONDS + 0.1
        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, upper)})
        self.assertEqual(water_steps(out), [])
        # Falling through the band between pit floor and rim steps
        # (y=5200) does not fire either: firing mid-fall cancels the
        # downward momentum and the bounce comes up short.
        now[0] += lab.TUTORIAL_WATER_COOLDOWN_SECONDS + 0.1
        falling = pack_position(14119, 14854, 5200, 276)
        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, falling)})
        self.assertEqual(water_steps(out), [])

    def test_water_tick_rebounces_a_player_standing_in_the_pit(self):
        # The client only reports position at move start/stop, so a player
        # who lands in the pit and stands still never generates the report
        # the report-driven path fires on (user report 9 Des: landed in
        # the pit, no second bounce). The scheduler tick re-tests the last
        # reported position: inside the grounded pit volume and past the
        # cooldown it returns the same link+status pair concatenated.
        now = [100.0]
        triggers = self.make_triggers(clock=lambda: now[0])
        pit = pack_position(14179, 14848, 5161, 276)
        triggers.answer({"opcode": 0x48,
                         "logicalHex": position_frame(0x48, pit)})
        self.assertEqual(len(self.requests_without_gate_spawns()), 2)
        scheduled = []
        triggers.set_scheduler(
            lambda delay, step, reply: scheduled.append((delay, step, reply)))
        tick = next(reply for _delay, step, reply in scheduled
                    if step == "tutorial:water-tick:3503")
        # Still inside the cooldown: the tick re-arms but sends nothing.
        self.assertIsNone(tick())
        now[0] += lab.TUTORIAL_WATER_COOLDOWN_SECONDS + 0.1
        self.assertEqual(tick(), b"script-wirescript-wire")
        self.assertEqual([request["kind"] for request in self.requests_without_gate_spawns()],
                         ["device-link", "object-status",
                          "device-link", "object-status"])
        # The tick re-armed itself with the water tick interval.
        rearmed = [entry for entry in scheduled
                   if entry[1] == "tutorial:water-tick:3503"]
        self.assertEqual(rearmed[-1][0], lab.TUTORIAL_WATER_TICK_SECONDS)
        # A superseded scheduler's tick chain is dead.
        triggers.set_scheduler(lambda delay, step, reply: None)
        self.assertIsNone(tick())

    def test_cannon_r_launches_on_entry_and_rearms_on_exit(self):
        # BG_cannon_R_silver (id 2201): live t=150.942 answers the report
        # at (12401, 16835, 5930) heading 335 with 0x3d status (1, 0) then
        # 0x5e LINK_TO_DEVICE to the TG_hand marker (8943, 6434, 18115).
        # The lab mirrors that pair (its device-link reply carries the
        # unlocking 0x46), edge-triggered: staying inside does not
        # relaunch, walking out re-arms.
        triggers = self.make_triggers(clock=lambda: 100.0)
        at_cannon = pack_position(12401, 16835, 5930, 335)
        away = pack_position(13030, 16547, 5787, 305)

        def cannon_steps(out):
            return [step for step, _wire in out
                    if step.startswith(("tutorial:cannon-link:",
                                         "tutorial:object-status:2201"))]

        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, at_cannon)})
        self.assertEqual(cannon_steps(out),
                         ["tutorial:object-status:2201",
                          "tutorial:cannon-link:2201"])
        start = {"x": 12401, "y": 5930, "z": 16835, "heading": 335}
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] in ("device-link", "object-status")],
                         [{"kind": "object-status", "objectId": 2201,
                           "state": 1, "flags": 0},
                          {"kind": "device-link", "characterId": 1,
                           "deviceId": 2201, "start": start,
                           "end": {"x": 8943, "y": 6434, "z": 18115,
                                   "heading": 335}}])
        self.assertIn({"kind": "tutorial_cannon", "object_id": 2201,
                       "position": [12401, 16835, 5930],
                       "dest": [8943, 18115, 6434]}, self.events)
        # Still inside: no relaunch.
        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, at_cannon)})
        self.assertEqual(cannon_steps(out), [])
        # Out on the platforms, then back in: fires again.
        triggers.answer({"opcode": 0x46,
                         "logicalHex": position_frame(0x46, away)})
        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, at_cannon)})
        self.assertEqual(len(cannon_steps(out)), 2)

    def test_gate_warp_reenters_map36_at_the_m4_spawn(self):
        # BG_gate_ff_01 (7207,6440,18058): live t=159.645 report
        # (7238,18117,6452) draws the map-36 re-entry 8 ms later (0x15
        # spawn (3221,16291,6271) + spawn burst); the report ~204 units
        # out at t=159.375 drew none. The lab cannot mirror that bundle:
        # a second 0x15 inside loaded map 36 trips the client's
        # AObjManager.cpp:415 assert, so the destination is delivered
        # as an S2C 0x19 entity move (proven intra-zone lab pattern).
        triggers = self.make_triggers(clock=lambda: 100.0)
        near = pack_position(7377, 18171, 6424, 248)
        at_gate = pack_position(7238, 18117, 6452, 294)
        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, near)})
        self.assertEqual([step for step, _wire in out
                          if step == "tutorial:gate-warp"], [])
        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, at_gate)})
        self.assertEqual([step for step, _wire in out
                          if step == "tutorial:gate-warp"],
                         ["tutorial:gate-warp"])
        # Live follows the burst with the info scene at the same ms
        # (t=159.692): TIP_Tutorial010, Z36_Inform005, pause on.
        steps = [step for step, _wire in out]
        warp_i = steps.index("tutorial:gate-warp")
        self.assertEqual(steps[warp_i + 1:warp_i + 4],
                         ["tutorial:tip:TIP_Tutorial010",
                          "tutorial:Z36_Inform005", "tutorial:pause:on"])
        requests = [request for request in self.worker.requests
                    if request["kind"] == "entity-move"]
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual(request["entityId"], lab.LAB_PLAYER_WORLD_ID)
        self.assertEqual(request["position"],
                         {"x": 3221, "y": 6271, "z": 16291, "heading": 0})
        # No entry bundle: a second 0x15 in the loaded map would trip
        # AObjManager.cpp:415 (user-verified crash, 10 Des).
        self.assertEqual([r for r in self.worker.requests
                          if r["kind"] == "entry"], [])
        warp = [event for event in self.events
                if event["kind"] == "tutorial_gate_warp"]
        self.assertEqual(len(warp), 1)
        self.assertEqual(warp[0]["position"], [7238, 18117, 6452])
        self.assertEqual(warp[0]["spawn"], [3221, 16291, 6271])
        # One-way: standing on the pad again does not re-enter.
        out = triggers.answer({"opcode": 0x46,
                               "logicalHex": position_frame(0x46, at_gate)})
        self.assertEqual([step for step, _wire in out
                          if step == "tutorial:gate-warp"], [])

    def test_fire_columns_cycle_periodically_from_the_scheduler(self):
        # TR_FIRE_UP_2 columns (ids 5602-5613) spawn in both entries, but
        # the lab client then shows only their smoke base (run 111139).
        # The trap cycle is ambient -- erupt, short pause, erupt again --
        # not a one-shot on approach (user correction 9 Des: stepped on
        # once, never again). So no position report fires a column; the
        # scheduler tick re-sends status (3, 0) for all twelve columns
        # every cycle, like the TU_Step platform sync.
        triggers = self.make_triggers(clock=lambda: 100.0)
        near_fire = pack_position(12779, 6500, 6200, 315)
        triggers.answer({"opcode": 0x46,
                         "logicalHex": position_frame(0x46, near_fire)})
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "object-status"], [])
        scheduled = []
        triggers.set_scheduler(
            lambda delay, step, reply: scheduled.append((delay, step, reply)))
        fire = next(reply for delay, step, reply in scheduled
                    if step == "tutorial:fire-columns")
        first_delay = next(delay for delay, step, _reply in scheduled
                           if step == "tutorial:fire-columns")
        self.assertEqual(first_delay, lab.TUTORIAL_FIRE_FIRST_DELAY_SECONDS)
        expected = [{"kind": "object-status", "objectId": object_id,
                     "state": lab.TUTORIAL_FIRE_STATUS_STATE, "flags": 0}
                    for object_id in range(5602, 5614)]
        self.assertEqual(fire(), b"script-wire" * 12)
        self.assertEqual(self.requests_without_gate_spawns(), expected)
        self.assertIn({"kind": "tutorial_fire_status",
                       "object_ids": list(range(5602, 5614))}, self.events)
        # Each tick re-arms itself with the cycle interval, and the next
        # tick erupts again (appear > pause > appear).
        rearmed = [entry for entry in scheduled
                   if entry[1] == "tutorial:fire-columns"]
        self.assertEqual(rearmed[-1][0], lab.TUTORIAL_FIRE_CYCLE_SECONDS)
        self.assertEqual(fire(), b"script-wire" * 12)
        self.assertEqual(self.requests_without_gate_spawns(), expected * 2)
        # Outside map 36 the tick sends nothing but stays armed, and a
        # superseded scheduler's chain is dead.
        triggers.map_state = {"map_id": 97}
        self.assertIsNone(fire())
        triggers.set_scheduler(lambda delay, step, reply: None)
        self.assertIsNone(fire())

    def test_spawn_fires_the_first_tip_box_and_its_timer(self):
        now = [100.0]
        triggers = self.make_triggers(clock=lambda: now[0])
        self.assertEqual(self.replies_without_gate_spawns(triggers.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)})),
            [("tutorial:object-status:155", b"script-wire")])
        fire = self.fires()[0]
        self.assertEqual((fire["origin"], fire["handler"]),
                         ("Key_Dev_M1_TipBox1", "EF_TIP_CONTROL"))
        self.assertEqual(fire["delivered"], ["object off:Key_Dev_M1_TipBox1",
                                              "object on:Key_Eff_M1_Arrow2",
                                              "timer:TF_DELAY_TIP_CONTROL+1s"])
        self.assertEqual(fire["pending"], [])
        self.assertNotIn("Key_Dev_M1_TipBox1", triggers.armed)
        # Standing inside does not re-fire the box (edge triggered, and the
        # handler disabled its own box anyway).
        self.assertEqual(triggers.answer(
            {"opcode": 0x46, "logicalHex": position_frame(0x46, SPAWN)}), [])
        self.assertEqual(len(self.fires()), 1)
        # One second later the handler's own timer asks for TIP_CONRTOL2, which
        # the zone event table resolves to the tip TIP_Tutorial001.
        now[0] = 101.5
        self.assertEqual(triggers.answer(
            {"opcode": 0x46, "logicalHex": position_frame(0x46, SPAWN)}),
            [("tutorial:tip:TIP_Tutorial001", b"message-wire")])
        timer = [fire for fire in self.fires()
                 if fire["origin"] == "timer:TF_DELAY_TIP_CONTROL"][0]
        # The zone event table resolves TIP_CONRTOL2 to the tip TIP_Tutorial001,
        # which the client shows from S2C 0x33 subtype 0x08.
        self.assertEqual(timer["pending"], [])
        self.assertEqual(timer["delivered"], ["event:TIP_CONRTOL2"])

    def test_entry_scene_plays_after_the_recorded_delay(self):
        # The recorded zone script never starts scene 1; the recorded server's
        # quest layer did (captures/sesi-referensi: 0x15 at t=1.105,
        # 0x6c "Z36_Event001" at t=2.938), so the driver carries it as its own
        # synthetic handler and plays it once.
        now = [100.0]
        triggers = self.make_triggers(clock=lambda: now[0])
        frame = {"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)}
        self.assertEqual(self.replies_without_gate_spawns(triggers.answer(frame)),
                         [("tutorial:object-status:155", b"script-wire")])
        now[0] = 100.0 + lab.TUTORIAL_ENTRY_SCENE_DELAY
        self.assertEqual(triggers.answer(frame),
                         [("tutorial:tip:TIP_Tutorial001", b"message-wire"),
                          ("tutorial:Z36_Event001", b"script-wire"),
                          ("tutorial:pause:on", b"pause-wire")])
        self.assertTrue(triggers.paused)
        self.assertEqual([request for request in self.worker.requests
                          if request["kind"] == "client-script"],
                         [{"kind": "client-script", "name": "Z36_Event001",
                           "objectId": 101,
                           "position": {"x": 8032, "y": 5453, "z": 5384, "heading": 0}}])
        fire = [fire for fire in self.fires()
                if fire["origin"] == f"timer:{lab.TUTORIAL_ENTRY_SCENE_HANDLER}"][0]
        self.assertEqual(fire["delivered"], ["script:Z36_Event001", "pause:on"])
        # One shot: no timer left behind, nothing queued on later frames.
        now[0] += 10.0
        self.assertEqual(triggers.answer(frame), [])
        self.assertEqual(len([fire for fire in self.fires()
                              if fire["origin"] == f"timer:{lab.TUTORIAL_ENTRY_SCENE_HANDLER}"]), 1)

    def test_walking_into_the_cutscene_box_calls_the_recorded_scene(self):
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)})
        reply = triggers.answer(
            {"opcode": 0x48, "logicalHex": position_frame(0x48, SCENE_BOX)})
        # Walking from the spawn to the scene box crosses the conversation tip
        # box. Its tip waits, because the scene that starts here holds the zone
        # and the client's tip window would be hidden behind the cutscene.
        self.assertEqual(reply, [("tutorial:object-status:156", b"script-wire"),
                                 ("tutorial:object-status:153", b"script-wire"),
                                 ("tutorial:Z36_Event002", b"script-wire"),
                                 ("tutorial:pause:on", b"pause-wire")])
        self.assertTrue(triggers.paused)
        # The scene runs at the object the script named, exactly like the
        # hand-crafted frame that played the cutscene in tutorial-scene-01.
        self.assertEqual(self.requests_without_gate_spawns(),
                         [{"kind": "object-status", "objectId": 155,
                           "state": 3, "flags": 0},
                          {"kind": "object-status", "objectId": 156,
                           "state": 1, "flags": 0},
                          {"kind": "object-status", "objectId": 153,
                           "state": 3, "flags": 0},
                          {"kind": "client-script", "name": "Z36_Event002",
                           "objectId": 101,
                           "position": {"x": 8032, "y": 5453, "z": 5384, "heading": 0}},
                          {"kind": "zone-pause", "mode": lab.TUTORIAL_PAUSE_MODE,
                           "flag": lab.TUTORIAL_PAUSE_FLAG}])
        fire = [fire for fire in self.fires()
                if fire["origin"] == "Key_Dev_M1_SCEBox1"][-1]
        self.assertEqual((fire["origin"], fire["handler"]),
                         ("Key_Dev_M1_SCEBox1", "EF_Scene02"))
        self.assertEqual(fire["delivered"], ["object off:Key_Dev_M1_SCEBox1",
                                              "object off:Key_Eff_M1_Arrow3",
                                              "object on:Key_Eff_M1_Arrow1",
                                              "script:Z36_Event002", "pause:on"])
        self.assertEqual(fire["pending"], [])
        self.assertNotIn("Key_Dev_M1_SCEBox1", triggers.armed)

    def test_a_walk_between_reports_sweeps_the_boxes_it_crossed(self):
        # The client reports a position only when a move starts or stops, so a
        # straight walk can cross a whole box between two reports: run
        # tutorial-warp-01 walked through the 500-unit Key_Dev_M1_Portal box
        # unseen (reports at z=5371 then z=6644). The driver sweeps the segment.
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, PORTAL_SOUTH)})
        triggers.answer({"opcode": 0x46, "logicalHex": position_frame(0x46, PORTAL_NORTH)})
        fire = [f for f in self.fires() if f["origin"] == "Key_Dev_M1_Portal"]
        self.assertEqual(len(fire), 1)
        self.assertEqual(fire[0]["handler"], "EF_WARP")
        self.assertEqual(fire[0]["pending"], [])
        self.assertEqual(fire[0]["delivered"], ["event:WarpTown"])

    def test_a_teleport_does_not_sweep_the_map(self):
        # Same z span, but starting far south: no walk covers 8000 units, so the
        # segment is used as a point and the Portal box stays silent.
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, pack_position(8010, 1000, 4790))})
        triggers.answer({"opcode": 0x46, "logicalHex": position_frame(0x46, pack_position(8010, 9000, 4790))})
        self.assertEqual([f for f in self.fires() if f["origin"] == "Key_Dev_M1_Portal"], [])

    def test_event_end_notification_releases_the_scene_pause(self):
        # The client's own C2S 0x01 end-of-scene frame is what the recorded
        # zone script's On_EventEnd reacts to: SetPause(hZone, 0) travels back
        # as S2C 0x22 mode 0 (live capture: both share t=6.708).
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, SCENE_BOX)})
        self.assertTrue(triggers.paused)
        end = {"opcode": 0x01, "logicalHex": "07000100000074"}
        # Releasing the pause also releases the tip that waited behind the
        # cutscene (the conversation tip from the walk to the scene box), and
        # hands the next phase over: the statue combat page (live t=12.789
        # pause off -> t=15.117 PotDesperate x3 spawn + TIP_Tutorial004).
        self.assertEqual(triggers.answer(end),
                         [("tutorial:pause:off", b"pause-wire"),
                          ("tutorial:tip:TIP_Tutorial003", b"message-wire"),
                          ("tutorial:object-status:153", b"script-wire"),
                          ("tutorial:entity:2096", b"entity-spawn"),
                          ("tutorial:entity:2097", b"entity-spawn"),
                          ("tutorial:entity:2098", b"entity-spawn"),
                          ("tutorial:object-status:157", b"script-wire"),
                          ("tutorial:object-status:158", b"script-wire"),
                          ("tutorial:object-status:159", b"script-wire"),
                          ("tutorial:tip:TIP_Tutorial004", b"message-wire")])
        self.assertIn("CL_Tu_M1_Irise-2", triggers.conversation_used)
        released = [event for event in self.events
                    if event["kind"] == "tutorial_pause"]
        self.assertEqual(released[0]["trigger"], "On_EventEnd")
        self.assertEqual(released[0]["delivered"], ["pause:off"])
        # A second notification has nothing left to release.
        self.assertEqual(triggers.answer(end), [])

    def test_boxes_disabled_by_init_zone_stay_silent_until_rearmed(self):
        triggers = self.make_triggers()
        self.assertEqual(len(triggers.armed), 20)
        self.assertNotIn("Key_Dev_M1_TipBox5", triggers.armed)
        self.assertEqual(self.replies_without_gate_spawns(triggers.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, TIPBOX5)})), [])
        self.assertEqual(self.fires(), [])
        self.assertEqual(self.requests_without_gate_spawns(), [])

    def test_crystal_death_record_arms_its_huge_box(self):
        # Mon_Crystal1_Dead is a zone event record, not a zone-script
        # handler: its object-on for Key_Dev_M1_HUGEBox1 must still arm the
        # box, or EF_M1_HUGEBOX1 (and its TIP_CONRTOL -> TIP_Tutorial021,
        # live right after Z36_Event005) can never fire. Run 144454: the
        # player stood inside the 500-unit radius after the crystal died
        # and no tip ever came.
        triggers = self.make_triggers()
        self.assertNotIn("Key_Dev_M1_HUGEBox1", triggers.armed)
        self.assertTrue(triggers.fire_event("attack:MON_TU_CRYSTAL_N_1",
                                            "Mon_Crystal1_Dead"))
        self.assertIn("Key_Dev_M1_HUGEBox1", triggers.armed)
        # The centre of the HUGE radius is inside no other armed box.
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(
            0x4E, pack_position(8037, 4296, 5513))})
        fires = [fire for fire in self.fires()
                 if fire["handler"] == "EF_M1_HUGEBOX1"]
        self.assertEqual(len(fires), 1)
        self.assertIn("object off:Key_Dev_M1_HUGEBox1", fires[0]["delivered"])
        self.assertIn("event:TIP_CONRTOL", fires[0]["delivered"])
        self.assertNotIn("Key_Dev_M1_HUGEBox1", triggers.armed)
        # The crystal death left the zone paused for Z36_Event005, so the
        # tip waits in the deferred queue until the client's own
        # end-of-scene release (C2S 0x01), exactly as in the live run.
        self.assertEqual(triggers.deferred_tips,
                         [("Key_Dev_M1_HUGEBox1", "TIP_CONRTOL",
                           "TIP_Tutorial021")])
        triggers.answer({"opcode": 0x01, "logicalHex": logical_frame(0x01, "74")})
        tips = [event for event in self.events
                if event["kind"] == "tutorial_tip"
                and event.get("tip") == "TIP_Tutorial021"]
        self.assertEqual(len(tips), 1)

    def test_stoneman_gates_spawn_at_entry_not_at_crystal_death(self):
        # Live carries the TU_STONEMAN_GATE pairs in its entry burst
        # (fieldC 2, t=1.282: statue + collision box stand from the
        # start), so the lab spawns them on the first position report,
        # once -- not when the crystal dies (that inverted the east
        # path: open before the marble, blocked after, user report).
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)})
        spawns = [request for request in self.worker.requests
                  if request["kind"] == "device-spawn"
                  and request["entityId"] in (102, 115)]
        self.assertEqual(sorted(request["entityId"] for request in spawns),
                         [102, 115])
        self.assertTrue(all(request["fieldC"] == 2 for request in spawns))
        # Stage-2 entry devices spawn the same way, once, with their
        # live fieldC/tail (Arrow2: fieldC 2, tail 0 at t=1.289).
        arrow_spawns = [request for request in self.worker.requests
                        if request["kind"] == "device-spawn"
                        and request["entityId"] == 155]
        self.assertEqual(len(arrow_spawns), 1)
        self.assertEqual(arrow_spawns[0]["fieldC"], 2)
        self.assertEqual(arrow_spawns[0]["tail"], 0)
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)})
        again = [request for request in self.worker.requests
                 if request["kind"] == "device-spawn"
                 and request["entityId"] in (102, 115)]
        self.assertEqual(len(again), 2)

    def test_lever_spawns_at_entry_and_use_answers_status_state_1(self):
        # The M3 lever (Switch_lever_01, lab id 146) rides the live
        # entry burst with fieldC 0/tail 0; pressing X sends C2S 0x3d
        # with its world id and live answers S2C 0x3d state 1 for it
        # (t=162.998/162.999). Without the entry spawn the lever is
        # invisible and unusable in the lab client (user report).
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)})
        lever_spawns = [request for request in self.worker.requests
                        if request["kind"] == "device-spawn"
                        and request["entityId"] == 146]
        self.assertEqual(len(lever_spawns), 1)
        self.assertEqual(lever_spawns[0]["fieldC"], 0)
        self.assertEqual(lever_spawns[0]["tail"], 0)
        body = (146).to_bytes(2, "little").hex() + "00"
        replies = triggers.answer({"opcode": 0x3D, "bodyHex": body,
                                   "logicalHex": logical_frame(0x3D, body)})
        # The lever status comes first, then its LinkToDevice partners:
        # the bridge spawns + activates, the linked ColBox4 answers its
        # entry-state status (see test_lever_use_raises_the_linked_bridge).
        self.assertEqual(replies, [("tutorial:object-status:146", b"script-wire"),
                                   ("tutorial:device:135", b"device-spawn"),
                                   ("tutorial:object:Key_Dev_M3_Bridge",
                                    b"activate-wire"),
                                   ("tutorial:object-status:147", b"script-wire")])
        statuses = [request for request in self.worker.requests
                    if request["kind"] == "object-status"
                    and request["objectId"] == 146]
        self.assertEqual(statuses, [{"kind": "object-status", "objectId": 146,
                                     "state": 1, "flags": 0}])

    def test_scene_seven_re_arms_the_boxes_it_owns(self):
        triggers = self.make_triggers()
        reply = triggers.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, COLBOX8)})
        self.assertEqual(self.replies_without_gate_spawns(reply),
                         [("tutorial:object-status:140", b"script-wire"),
                                 ("tutorial:Z36_Event007", b"script-wire"),
                                 ("tutorial:pause:on", b"pause-wire"),
                                 # BOSS is an InitZone-off creature: the live run
                                 # answers the scene with a full 0x42 entity spawn
                                 # (id 4048 at t=241.074), not a plain activation.
                                 ("tutorial:entity:2096", b"entity-spawn")])
        spawn = [request for request in self.worker.requests
                 if request["kind"] == "entity-spawn"]
        self.assertEqual([request["entityId"] for request in spawn], [2096])
        self.assertEqual([request["templateIndex"] for request in spawn], [456])
        self.assertEqual([request.get("stat") for request in spawn], [-1])
        fire = self.fires()[-1]
        self.assertEqual(fire["origin"], "Key_Dev_M1_ColBox8")
        self.assertIn("object on:Key_Dev_M1_TipBox3", fire["delivered"])
        self.assertIn("object on:Key_Dev_M1_ColBox7", fire["delivered"])
        self.assertIn("object on:BOSS", fire["delivered"])
        # The handler disables its own box server-side only: trigger
        # volumes are never spawned to the client and live sends no
        # activation frame for them, so only the armed state changes.
        self.assertIn("object off:Key_Dev_M1_ColBox8", fire["delivered"])
        self.assertEqual(fire["pending"], [])
        self.assertIn("Key_Dev_M1_TipBox3", triggers.armed)
        self.assertNotIn("Key_Dev_M1_ColBox8", triggers.armed)

    def test_object_activation_names_the_objects_world_id(self):
        # SetObjectActivate on the trigger box the handler disables is
        # server-side state only (no wire frame: live never spawns the
        # BBox volumes), while the arrow it switches on is an
        # entry-burst visual device answered with S2C 0x3d status
        # state 3 (handler 0x4da965 -> 0x486015), not 0x6a.
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)})
        activate = [request for request in self.worker.requests
                    if request["kind"] == "object-activate"]
        self.assertEqual(activate, [])
        statuses = [request for request in self.worker.requests
                    if request["kind"] == "object-status"]
        self.assertEqual(statuses, [{"kind": "object-status", "objectId": 155,
                                     "state": 3, "flags": 0}])
        objects = lab.load_tutorial_objects(CATALOG)
        self.assertEqual(objects["Key_Eff_M1_Arrow2"]["id"], 155)
        self.assertEqual(objects["Key_Dev_M1_TipBox1"]["id"], 150)
        # A monster row of the MIF is an entity, so its id is 2000 + seq.
        self.assertEqual(objects["Key_Mon_M1_Kasias1"]["id"], 2000)
        self.assertEqual(objects["Key_Mon_M1_Kasias1"]["name"], "MON_TU_KASIAS_N_N")

    def test_warp_town_delivers_the_destination_zone_entry(self):
        # DoUserEventTrigger(hZone, "WarpTown") resolves in the zone event
        # table to event_GameStartPoint_Change with the zone Chico_Beach03, so
        # the lab answers with that zone's entry.
        triggers = self.make_triggers()
        triggers.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, SPAWN)})
        triggers._fire("Key_Dev_M1_Portal", "EF_WARP")
        entries = [request for request in self.worker.requests
                   if request["kind"] == "entry"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["zone"], "Chico_Beach03")
        self.assertEqual(entries[0]["gold"], 7)
        self.assertEqual(entries[0]["cash"], 9)
        warps = [event for event in self.events if event["kind"] == "tutorial_warp"]
        self.assertEqual(len(warps), 1)
        self.assertEqual((warps[0]["trigger"], warps[0]["zone"], warps[0]["map_id"]),
                         ("WarpTown", "Chico_Beach03", 4))
        self.assertIn(("tutorial:warp:Chico_Beach03", b"entry-wire"), triggers.outbox)

    def test_a_walk_through_every_box_reaches_the_end_warp(self):
        # End-to-end guard for the whole zone script: visit every bound
        # collision box in catalog order and require that the chain resolves
        # without a single unhandled action and ends in the warp. The client
        # proof of the same path is var/artifacts/tutorial-warp-01.
        spec = json.loads(SPEC.read_text())
        objects = lab.load_tutorial_objects(CATALOG)
        boxes = lab.load_tutorial_boxes(spec, objects)
        triggers = self.make_triggers()
        for key in [key for key in boxes if key in spec["bindings"]]:
            box = boxes[key]
            triggers.answer({"opcode": 0x46, "logicalHex": position_frame(
                0x46, pack_position(int(box["x"]), int(box["z"]), int(box["y"])))})
        fires = self.fires()
        self.assertGreaterEqual(len(fires), 15)
        self.assertEqual([fire["origin"] for fire in fires
                          if fire["origin"] not in spec["bindings"]
                          and not fire["origin"].startswith("timer:")], [])
        self.assertEqual([fire["pending"] for fire in fires if fire["pending"]], [])
        delivered = [action for fire in fires for action in fire["delivered"]]
        self.assertTrue(any(action.startswith("script:Z36_") for action in delivered))
        self.assertTrue(any(action.startswith("object on:") for action in delivered))
        # DoUserEventTrigger actions stay in the log as "event:<name>" and are
        # resolved by the event table when their own conditions allow (the
        # synthetic walk visits every box instantly, so kill-fed events like
        # ON_BLOOD simply wait). Two tips already resolve on the spot.
        self.assertTrue([request for request in self.worker.requests
                         if request["kind"] == "message" and request["subtype"] == 0x08])
        warps = [event for event in self.events if event["kind"] == "tutorial_warp"]
        self.assertEqual([(warp["origin"], warp["trigger"], warp["zone"], warp["map_id"])
                          for warp in warps],
                         [("Key_Dev_M1_Portal", "WarpTown", "Chico_Beach03", 4)])
        self.assertEqual([request["zone"] for request in self.worker.requests
                          if request["kind"] == "entry"], ["Chico_Beach03"])

    def test_tip_trigger_sends_the_message_frame(self):
        # DoUserEventTrigger(hZone, "TIP_CONRTOL2") resolves in the zone event
        # table to the tip TIP_Tutorial001, which the client shows from S2C
        # 0x33 subtype 0x08 (the handler looks the tip id up in the tip table's
        # name map).
        triggers = self.make_triggers()
        triggers._fire("timer:TF_DELAY_TIP_CONTROL", "TF_DELAY_TIP_CONTROL")
        tips = [request for request in self.worker.requests
                if request["kind"] == "message"]
        self.assertEqual(tips, [{"kind": "message", "subtype": 0x08,
                                 "name": "TIP_Tutorial001"}])
        self.assertIn(("tutorial:tip:TIP_Tutorial001", b"message-wire"),
                      triggers.outbox)

    def test_worker_failure_is_recorded_and_keeps_the_watcher_alive(self):
        triggers = self.make_triggers(worker=StubWorker(ok=False))
        self.assertEqual(triggers.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, SCENE_BOX)}), [])
        # Entry spawns fail first and are recorded per device; the scene
        # handler's own box needs no wire frame, and the watcher stays
        # alive for later frames instead of dying on the first failure.
        failed_spawns = [event for event in self.events
                         if event["kind"] == "tutorial_device_spawn_failed"]
        self.assertTrue(any(event["key"] == "Key_Eff_M1_Arrow3"
                            for event in failed_spawns))
        self.assertIn("stub rejected", failed_spawns[0]["error"])
        self.assertEqual(triggers.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, SCENE_BOX)}), [])

    def swing_frame(self, target_id, x=8030, z=4956, y=5498):
        # C2S 0x4d: [u8 combo][8-byte packed position][u16 attack id][u16 target]
        body = "00" + pack_position(x, z, y) + "8300" + target_id.to_bytes(2, "little").hex()
        return {"opcode": 0x4D, "bodyHex": body,
                "logicalHex": logical_frame(0x4D, body)}

    def damages(self):
        return [request for request in self.worker.requests
                if request["kind"] == "damage"]

    def make_live(self, triggers, key="Key_Mon_M1_Kasias1"):
        """Deliver the creature's 0x42 for a combat test (its scene's lazy
        spawn in the real flow); the swing mechanics are what these pin."""
        triggers.spawned.add(triggers.monsters[key]["id"])

    def test_swing_delivers_the_hit_as_s2c_0x4e(self):
        # 50 C2S 0x4d in a live capture produced exactly 50 player-on-monster
        # 0x4e hits, each answered ~6 ms later. The frame is what moves the
        # target's bar; the client keeps its own copy of the hit points.
        triggers = self.make_triggers()
        # The scene put the creature on screen (the 0x42) before any swing.
        self.make_live(triggers)
        self.assertEqual(triggers.answer(self.swing_frame(2000)),
                         [("tutorial:damage:1->2000", b"damage-wire"),
                          ("tutorial:damage:2000->1", b"damage-wire")])
        self.assertEqual(self.damages(), [{"kind": "damage", "attackerId": 1,
                                           "targetId": 2000, "flags": 0,
                                           "damage": lab.attack_damage(8834)},
                                          {"kind": "damage", "attackerId": 2000,
                                           "targetId": lab.LAB_PLAYER_WORLD_ID,
                                           "flags": 0,
                                           "damage": lab.TUTORIAL_COUNTER_DAMAGE}])
        self.assertEqual(triggers.outbox, [])
        kasias = triggers.monsters["Key_Mon_M1_Kasias1"]
        self.assertEqual((kasias["max_hp"], kasias["hp"]),
                         (8834, 8834 - lab.attack_damage(8834)))
        attack = [event for event in self.events if event["kind"] == "tutorial_attack"]
        self.assertEqual((attack[0]["target"], attack[0]["killing"]), ("Key_Mon_M1_Kasias1", False))

    def test_the_creature_answers_only_its_first_hit(self):
        # The live statues hit back for 32..59; the lab sends one 8-point
        # counter per creature so the player's own 80 HP bar moves visibly
        # without ever reaching a death state.
        triggers = self.make_triggers()
        # The scene put the creature on screen (the 0x42) before any swing.
        self.make_live(triggers)
        triggers.answer(self.swing_frame(2000))
        triggers.answer(self.swing_frame(2000))
        counters = [damage for damage in self.damages()
                    if damage["targetId"] == lab.LAB_PLAYER_WORLD_ID]
        self.assertEqual(counters, [{"kind": "damage", "attackerId": 2000,
                                     "targetId": lab.LAB_PLAYER_WORLD_ID,
                                     "flags": 0,
                                     "damage": lab.TUTORIAL_COUNTER_DAMAGE}])

    def test_the_counter_stops_before_the_player_can_die(self):
        # Every tutorial creature answers once, so a full run would send ~8
        # counters; the driver keeps a conservative estimate of the player's HP
        # (the 80 the spawn frame carries) and stops well above zero.
        triggers = self.make_triggers()
        # The scene put the creature on screen (the 0x42) before any swing.
        self.make_live(triggers)
        self.assertEqual(triggers.player_hp, lab.TUTORIAL_LAB_PLAYER_HP)
        triggers.player_hp = lab.TUTORIAL_COUNTER_FLOOR + lab.TUTORIAL_COUNTER_DAMAGE - 1
        triggers.answer(self.swing_frame(2000))
        self.assertEqual([damage for damage in self.damages()
                          if damage["targetId"] == lab.LAB_PLAYER_WORLD_ID], [])
        skipped = [event for event in self.events
                   if event["kind"] == "tutorial_counter_skipped"]
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]["player_hp"],
                         lab.TUTORIAL_COUNTER_FLOOR + lab.TUTORIAL_COUNTER_DAMAGE - 1)

    def test_the_killing_hit_is_clamped_and_flagged(self):
        # The last hit of a live kill carried exactly the remaining HP and flag
        # bit 0: 879+870+79 = 1828 for a Statue of Despair. The lab clamps the
        # same way so the bar lands on empty instead of overshooting.
        triggers = self.make_triggers()
        # The scene put the creature on screen (the 0x42) before any swing.
        self.make_live(triggers)
        kasias = triggers.monsters["Key_Mon_M1_Kasias1"]
        kasias["hp"] = 40
        triggers.answer(self.swing_frame(2000))
        hit = self.damages()[-1]
        self.assertEqual((hit["damage"], hit["flags"]), (40, 1))
        self.assertEqual(kasias["hp"], 0)
        self.assertTrue(kasias["dead"])
        # A dead creature is not hit again.
        before = len(self.damages())
        triggers.answer(self.swing_frame(2000))
        self.assertEqual(len(self.damages()), before)

    def test_a_targeted_swing_out_of_reach_does_not_land(self):
        # Regression (live-caught 10 Des): the targeted 0x4d branch had
        # no server-side range check, so a named monster took the hit
        # from any distance (the Dullahan screenshot).
        triggers = self.make_triggers()
        self.make_live(triggers)
        triggers.answer(self.swing_frame(2000, x=0, z=0))
        self.assertEqual(self.damages(), [])
        attack = [event for event in self.events if event["kind"] == "tutorial_attack"]
        self.assertEqual(attack[-1]["target"], 2000)
        self.assertEqual(attack[-1]["reason"], "target out of reach")

    def test_a_swing_at_a_non_monster_reports_it(self):
        triggers = self.make_triggers()
        triggers.answer(self.swing_frame(150))
        self.assertEqual(self.damages(), [])
        attack = [event for event in self.events if event["kind"] == "tutorial_attack"]
        self.assertEqual(attack[0]["target"], 150)
        self.assertEqual(attack[0]["reason"], "not a monster of this zone")

    def test_non_position_frames_do_not_move_the_watcher(self):
        triggers = self.make_triggers()
        self.assertEqual(triggers.answer({"opcode": 0x87, "logicalHex": "87000100" * 4}), [])
        self.assertIsNone(triggers.position)
        self.assertEqual(self.fires(), [])

    def test_driver_is_inert_outside_the_tutorial_map(self):
        # Run 20261210-070304: after the skip-scroll warp to Chico
        # (map 4) the tutorial driver kept recording tutorial_talk for
        # a Kasias at t=40-107. Outside map 36 answer() is a no-op for
        # every frame kind, position reports included.
        triggers = self.make_triggers()
        frame = {"opcode": 0x48, "logicalHex": position_frame(0x48, SPAWN)}
        self.assertIsNotNone(triggers.answer(frame))
        self.assertEqual(triggers.position, SPAWN)
        triggers.map_state = {"map_id": 4}
        outside = triggers.answer(
            {"opcode": 0x48, "logicalHex": position_frame(0x48, SPAWN)})
        self.assertEqual(outside, [])
        self.assertEqual(triggers.position, SPAWN)
        talks = [event for event in self.events
                 if event["kind"] == "tutorial_talk"]
        self.assertEqual(talks, [])


class OpenTutorialTest(unittest.TestCase):
    def test_open_tutorial_arms_only_for_map_36_with_a_worker(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        out = Path(directory.name)
        events = []
        lock = threading.Lock()
        fixture = [{"connection": 2, "response_logical_frames": [spawn_frame(36, SPAWN)]}]
        worker = StubWorker()
        with contextlib.redirect_stdout(io.StringIO()):
            triggers = lab.open_tutorial(fixture, worker, out, events, lock)
        self.assertIsNotNone(triggers)
        self.addCleanup(triggers.trigger_log.close)
        self.assertEqual(triggers.connection, 2)
        ready = [event for event in events if event["kind"] == "tutorial_ready"][0]
        self.assertEqual((ready["map_id"], ready["connection"], ready["boxes"]),
                         (36, 2, 26))
        self.assertEqual(ready["missing"], [])
        self.assertEqual(ready["armed"], sorted(triggers.armed))
        self.assertIn("Z36_Event002", ready["scripts"])
        self.assertIn("Z36_Event008", ready["scripts"])
        # Other zones and a missing worker (shop warmup failed) stay idle.
        other = [{"connection": 2, "response_logical_frames": [spawn_frame(97, SPAWN)]}]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(lab.open_tutorial(other, worker, out, events, lock))
            self.assertIsNone(lab.open_tutorial(fixture, None, out, events, lock))
        self.assertIn("tutorial_idle", [event["kind"] for event in events])


if __name__ == "__main__":
    unittest.main()
