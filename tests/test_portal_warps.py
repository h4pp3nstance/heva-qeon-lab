"""Server-driven [Potal] warps: fixture mapId, gate regions, warp reply.

The Qeon client never sends a portal request (five portal probes and the user
session int-device-04 never produced one). The lab responder mirrors the
original server instead: a player position report inside a [Potal] type-0 gate
region is answered with a fresh zone entry (0x15 spawn plus container/ready
state) that makes the client load the destination map. These tests pin that
decision logic, the self-warp hook and the state the Node entry core receives,
without a socket or the game client.
"""

from pathlib import Path
import contextlib
import io
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402


def logical_frame(proto: int, body_hex: str) -> str:
    body = bytes.fromhex(body_hex)
    header = (6 + len(body)).to_bytes(2, "little") + proto.to_bytes(2, "little") + b"\x00\x00"
    return (header + body).hex()


def pack_position(x: int, z: int, y: int, heading: int = 0) -> str:
    value = ((heading & 0x1FF) | ((x & 0x7FFFF) << 9) | ((z & 0x7FFFF) << 28)
             | ((y & 0x1FFFF) << 47))
    return value.to_bytes(8, "little").hex()


def spawn_frame(map_id: int, packed_hex: str) -> str:
    body = bytearray(48)
    body[0:4] = (1).to_bytes(4, "little")
    body[38:40] = map_id.to_bytes(2, "little")
    body[40:48] = bytes.fromhex(packed_hex)
    return logical_frame(0x15, body.hex())


def position_frame(proto: int, packed_hex: str) -> str:
    # 0x48 carries a trailing u16 (10-byte body); the other carriers are 8-byte.
    body = packed_hex + ("0000" if proto == 0x48 else "")
    return logical_frame(proto, body)


# Captured/lab positions: east/west [Potal] gate centres of Pi_Pirk_Town and
# the PirkeTown_S spawn marker (digest frame "00a27f903a02c90a"). The Marimo
# tornado gates are intra-zone [Potal] W_ rows; NORTH_LAKE is their landing
# marker, and the pair of returns mirrors the [Potal] rows of the MIFs.
EAST_GATE = pack_position(22512, 9576, 6094)
WEST_GATE = pack_position(6843, 12353, 5285)
TOWN = pack_position(16337, 9129, 5522)
ARRIVAL_EAST = pack_position(1460, 4498, 3642)
SARRON_RETURN = pack_position(902, 4651, 3672)
PIRKE_D02 = pack_position(21873, 8230, 5372)
GAUL_CANNON_1 = pack_position(7372, 6508, 1072)
GAUL_CANNON_1_LINK = pack_position(3918, 10894, 1674)
# Chico_Beach03 cannons (row 790) and their MIF-linked TG_hand markers:
# cannon seq3 -> seq1, cannon seq4 -> seq2 (link blocks in the MIF).
CHICO_CANNON_1 = pack_position(4559, 13398, 1217)
CHICO_CANNON_1_LINK = pack_position(6687, 20015, 1425)
CHICO_CANNON_2 = pack_position(6512, 18582, 1670)
TORNADO_NORTH = pack_position(4145, 8100, 3372)
TORNADO_PLAZA = pack_position(4699, 24876, 2267)
NORTH_LAKE = pack_position(5102, 23941, 2178)


class StubWorker:
    """Records entry requests and answers with a deterministic marker wire.

    Mirrors PurchaseReplyWorker.build's contract: a worker-side failure raises
    instead of returning an unusable dict.
    """

    def __init__(self, ok=True):
        self.requests = []
        self.ok = ok

    def build(self, request):
        self.requests.append(request)
        if not self.ok:
            raise RuntimeError("stub rejected")
        return {"ok": True, "kind": "entry", "scene": request.get("scene"),
                "mapId": 99, "frames": 6, "devices": 16, "npcs": 38, "wire": b"warp-wire"}


class EntrySpawnTest(unittest.TestCase):
    def test_entry_spawn_reads_connection_and_map_id(self):
        fixture = [
            {"connection": 1, "response_logical_frames": [logical_frame(0x0F, "00" * 8)]},
            {"connection": 2, "response_logical_frames": [spawn_frame(97, TOWN)]},
        ]
        self.assertEqual(lab.entry_spawn(fixture), (2, 97))

    def test_fixtures_without_entry_or_frames_are_idle(self):
        self.assertIsNone(lab.entry_spawn([]))
        self.assertIsNone(lab.entry_spawn([{"connection": 2}]))
        self.assertIsNone(lab.entry_spawn([
            {"connection": 2, "response_logical_frames": ["zz", "0f0001"]}]))


class PositionReportTest(unittest.TestCase):
    def test_walk_pairs_are_position_reports(self):
        for proto in (0x46, 0x49, 0x4B, 0x4E, 0x48):
            with self.subTest(proto=proto):
                self.assertEqual(lab.parse_position_frame(position_frame(proto, EAST_GATE)),
                                 EAST_GATE)

    def test_stale_lengths_and_other_opcodes_are_ignored(self):
        # 0x49/0x4b always carried exactly 8 bytes in int-device-04; a 10-byte
        # body is not one of the known carriers and must not move the watcher.
        self.assertIsNone(lab.parse_position_frame(logical_frame(0x49, EAST_GATE + "0000")))
        self.assertIsNone(lab.parse_position_frame(logical_frame(0x87, "80ff00")))


class PortalWarpsTest(unittest.TestCase):
    def make_warps(self, map_id=97, self_warp=None, state=None, worker=None,
                   clock=None, map_state=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.events = []
        self.worker = worker or StubWorker()
        options = {}
        if state is not None:
            options["state"] = state
        if clock is not None:
            options["clock"] = clock
        if map_state is not None:
            options["map_state"] = map_state
        warps = lab.PortalWarps(self.worker, map_id, 2, Path(directory.name) / "warps.jsonl",
                                self.events.append, self_warp=self_warp, **options)
        self.addCleanup(warps.warp_log.close)
        return warps

    def test_gate_position_answers_with_the_zone_entry_reply(self):
        state = {"gold": 7, "cash": 9, "items": [{"type": 4, "content": 1, "count": 2, "slot": 0}],
                 "headers": []}
        warps = self.make_warps(state=lambda: dict(state))
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, EAST_GATE)})
        self.assertEqual(reply, ("warp:east-marimo", b"warp-wire"))
        # The bundle itself is catalog-driven: the worker adds the destination
        # zone's devices and NPC/mob spawns, so the relay passes no device
        # list. The scene picks the zone; the packed spawn position is the
        # gate's arrival marker (Sarron_east_D_01).
        self.assertEqual(self.worker.requests,
                         [{"kind": "entry", "scene": "sarron-east", **state,
                           "position": {"x": 1460, "y": 3642, "z": 4498,
                                        "heading": 0}}])
        self.assertEqual(warps.map_id, 75)
        warped = [event for event in self.events if event["kind"] == "portal_warp"]
        self.assertEqual(len(warped), 1)
        self.assertEqual((warped[0]["gate"], warped[0]["to_map_id"], warped[0]["marker"]),
                         ("PirkeTown_G_to_Sarronea", 75, "Sarron_east_D_01"))
        self.assertEqual(warped[0]["origin_position"], EAST_GATE)
        # Edge-triggered: standing in the same gate does not warp twice, and the
        # destination zone's own table (the return portal) is what answers next.
        self.assertIsNone(warps.answer(
            {"opcode": 0x48, "logicalHex": position_frame(0x48, EAST_GATE)}))
        self.assertIsNone(warps.answer(
            {"opcode": 0x48, "logicalHex": position_frame(0x48, ARRIVAL_EAST)}))
        self.assertEqual(len(self.worker.requests), 1)

    def test_leaving_a_gate_rearms_it(self):
        # A gate or launcher must be reusable: walking out of the region arms it
        # again, so crossing back in fires a second warp (no session restart).
        warps = self.make_warps(map_id=75)
        first = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, SARRON_RETURN)})
        self.assertEqual(first, ("warp:sarron-return", b"warp-wire"))
        # Back in Marimo, step out of the region first: that re-arms the portal.
        warps.map_id = 75
        self.assertIsNone(warps.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, ARRIVAL_EAST)}))
        again = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, SARRON_RETURN)})
        self.assertEqual(again, ("warp:sarron-return", b"warp-wire"))
        self.assertEqual(len([event for event in self.events
                              if event["kind"] == "portal_warp"]), 2)

    def test_marimo_tornado_gates_are_reusable_launchers(self):
        # Intra-zone [Potal] W_ rows: BG_tornado_gate_BLUE_S (device row 844)
        # launches the player to the north lake and back, both inside map 75.
        warps = self.make_warps(map_id=75)
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, TORNADO_NORTH)})
        self.assertEqual(reply, ("warp:sarron-tornado-north", b"warp-wire"))
        request = self.worker.requests[0]
        # Same-zone launch: the destination is an S2C 0x48 position update, not
        # a 0x15 zone entry (a second entry in a loaded zone trips the client's
        # AObjManager.cpp:415 object-list assert).
        self.assertEqual(request["kind"], "entity-move")
        self.assertEqual(request["position"], {"x": 5102, "y": 2178, "z": 23941, "heading": 0})
        self.assertEqual(warps.map_id, 75)  # same zone: mapId stays
        # Landing at Sarron_east_D_11 is outside every Marimo gate region.
        self.assertIsNone(warps.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, NORTH_LAKE)}))
        # Coming back through the second tornado.
        back = warps.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, TORNADO_PLAZA)})
        self.assertEqual(back, ("warp:sarron-tornado-plaza", b"warp-wire"))
        self.assertEqual(self.worker.requests[1]["kind"], "entity-move")
        self.assertEqual(self.worker.requests[1]["position"]["x"], 4746)

    def test_avalon_cannon_links_the_player_to_the_linked_device(self):
        # Client object row 799 (BG_cannon_F_silver) is impact type 3, jump
        # power 1500. The native handler 0x4dbbda (S2C 0x5e LINK_TO_DEVICE)
        # resolves the character + device, reads impact type / jump power and
        # runs the client-side jump arc between the two packed positions; 0x19
        # only snaps a position and cannot animate the cannon. The destination
        # is the device linked in [DEVICE Info]: cannon #1 (seq 2) -> seq 6,
        # the TG_hand target marker at (3917.88, 10893.92).
        warps = self.make_warps(map_id=65)
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, GAUL_CANNON_1)})
        self.assertEqual(reply, ("warp:cannon-1", b"warp-wire"))
        request = self.worker.requests[0]
        self.assertEqual(request["kind"], "device-link")
        self.assertEqual(request["characterId"], 1)
        self.assertEqual(request["deviceId"], 103)  # [DEVICE Info] cannon #1 world id
        self.assertEqual(request["start"], {"x": 7372, "y": 1072, "z": 6508, "heading": 0})
        self.assertEqual(request["end"], {"x": 3918, "y": 1674, "z": 10894, "heading": 0})
        self.assertEqual(warps.map_id, 65)  # same zone: mapId stays
        event = [event for event in self.events if event["kind"] == "portal_warp"][0]
        self.assertEqual((event["mode"], event["to_map_id"]),
                         ("link", 65))
        # The landing marker is not a portal, so the arrival is inert.
        self.assertIsNone(warps.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, GAUL_CANNON_1_LINK)}))

    def test_chico_cannons_link_to_the_mif_paired_markers(self):
        # Chico_Beach03 (map 4) had no portal table at all, so its row-790
        # cannons never fired. Pairings are the MIF [DEVICE Info] link
        # blocks: cannon seq3 -> TG_hand seq1, cannon seq4 -> TG_hand seq2.
        warps = self.make_warps(map_id=4)
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, CHICO_CANNON_1)})
        self.assertEqual(reply, ("warp:chico-cannon-1", b"warp-wire"))
        request = self.worker.requests[0]
        self.assertEqual(request["kind"], "device-link")
        self.assertEqual(request["deviceId"], 104)  # lab worldId of seq3
        self.assertEqual(request["start"], {"x": 4559, "y": 1217, "z": 13398, "heading": 0})
        self.assertEqual(request["end"], {"x": 6687, "y": 1425, "z": 20015, "heading": 0})
        self.assertEqual(warps.map_id, 4)
        self.assertIsNone(warps.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, CHICO_CANNON_1_LINK)}))
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, CHICO_CANNON_2)})
        self.assertEqual(reply, ("warp:chico-cannon-2", b"warp-wire"))
        request = self.worker.requests[1]
        self.assertEqual(request["deviceId"], 105)  # lab worldId of seq4
        self.assertEqual(request["end"], {"x": 3838, "y": 1059, "z": 13093, "heading": 0})

    def test_shared_map_state_moves_the_watcher_to_chico(self):
        # Scroll-item/GM/persistence warps update the shared map_state
        # without going through PortalWarps; the watcher must adopt the
        # new map or it keeps testing the fixture-start map's portals.
        map_state = {"map_id": 97}
        warps = self.make_warps(map_id=97, map_state=map_state)
        self.assertIsNone(warps.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, CHICO_CANNON_1)}))
        map_state["map_id"] = 4
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, CHICO_CANNON_1)})
        self.assertEqual(reply, ("warp:chico-cannon-1", b"warp-wire"))
        self.assertEqual(warps.map_id, 4)

    def test_return_portals_bring_the_player_back_to_pirke(self):
        # Sarron_east_P_01 (row 75 [Potal]) -> row 97 marker PirkeTown_D_02; the
        # catalog re-spawns Pirke's own NPCs and gates on arrival.
        warps = self.make_warps(map_id=75)
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, SARRON_RETURN)})
        self.assertEqual(reply, ("warp:sarron-return", b"warp-wire"))
        request = self.worker.requests[0]
        self.assertEqual(request["scene"], "pirke-d02")
        self.assertNotIn("devices", request)
        self.assertEqual(warps.map_id, 97)
        self.assertEqual(warps.answer(
            {"opcode": 0x4E, "logicalHex": position_frame(0x4E, PIRKE_D02)}), None)

    def test_destination_markers_never_land_inside_another_region(self):
        # Walking out of a warp must never re-trigger a portal of the arrival
        # zone: every destination marker sits outside every gate region there
        # (3D, matching the trigger: the @UP_POTAL@ lifts in rows 190/191
        # land ~27 m above a same-x/z gate on the floor below). Link
        # launchers are the exception: they intentionally land on the paired
        # device and pre-arm it (`dest_portal`), tested separately.
        for map_id, portals in lab.PORTALS_BY_MAP_ID.items():
            for portal in portals:
                if portal.get("dest_portal"):
                    continue
                dest = portal["dest"]
                arrival = lab.unpack_position(pack_position(dest["x"], dest["z"], dest["y"]))
                for other in lab.PORTALS_BY_MAP_ID.get(dest["map_id"], ()):
                    dx = arrival[0] - other["x"]
                    dy = arrival[2] - other["y"]
                    dz = arrival[1] - other["z"]
                    with self.subTest(portal=portal["name"], other=other["name"]):
                        self.assertGreater(dx * dx + dy * dy + dz * dz,
                                           lab.PORTAL_RADIUS_UNITS ** 2)

    def test_link_launchers_land_outside_every_portal_region(self):
        # 0x5e LINK_TO_DEVICE lands on the linked [DEVICE Info] row (a TG_hand
        # target marker), which is not a portal: the arrival must not chain.
        # If a link ever lands on a portal, `dest_portal` pre-arms it instead.
        links = [portal for portals in lab.PORTALS_BY_MAP_ID.values()
                 for portal in portals if portal.get("mode") == "link"]
        self.assertTrue(links, "expected at least one link launcher")
        for portal in links:
            dest = portal["dest"]
            with self.subTest(portal=portal["name"]):
                self.assertIn("deviceId", portal)
                for other in lab.PORTALS_BY_MAP_ID.get(dest["map_id"], ()):
                    dx = dest["x"] - other["x"]
                    dy = dest["y"] - other["y"]
                    dz = dest["z"] - other["z"]
                    if other["name"] == portal.get("dest_portal"):
                        self.assertLessEqual(dx * dx + dy * dy + dz * dz,
                                             lab.PORTAL_RADIUS_UNITS ** 2)
                    else:
                        self.assertGreater(dx * dx + dy * dy + dz * dz,
                                           lab.PORTAL_RADIUS_UNITS ** 2)

    def test_the_west_gate_targets_the_avalon_temple_zone(self):
        warps = self.make_warps()
        reply = warps.answer({"opcode": 0x46, "logicalHex": position_frame(0x46, WEST_GATE)})
        self.assertEqual(reply, ("warp:west-avalon", b"warp-wire"))
        self.assertEqual(self.worker.requests[0]["scene"], "gaul-north")
        self.assertEqual(warps.map_id, 65)

    def test_positions_outside_every_radius_do_not_warp(self):
        warps = self.make_warps()
        for packed in (TOWN, ARRIVAL_EAST):
            with self.subTest(packed=packed):
                self.assertIsNone(warps.answer(
                    {"opcode": 0x4E, "logicalHex": position_frame(0x4E, packed)}))
        self.assertEqual(self.worker.requests, [])

    def test_self_warp_waits_for_the_delay_and_the_next_frame(self):
        # The timer starts at the world-entry position report; the warp rides on
        # whatever frame arrives after the delay (no socket writes of its own).
        now = [100.0]
        warps = self.make_warps(self_warp="east-marimo@10", clock=lambda: now[0])
        self.assertIsNone(warps.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, TOWN)}))
        now[0] = 109.0
        self.assertIsNone(warps.answer({"opcode": 0x87, "logicalHex": logical_frame(0x87, "80ff00")}))
        now[0] = 110.5
        reply = warps.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, TOWN)})
        self.assertEqual(reply, ("warp:east-marimo", b"warp-wire"))
        # Fires once, then the watcher is idle for the destination zone.
        self.assertIsNone(warps.answer({"opcode": 0x4E, "logicalHex": position_frame(0x4E, TOWN)}))

    def test_self_warp_rejects_unknown_portals_and_bad_delays(self):
        with self.assertRaises(ValueError):
            self.make_warps(self_warp="east-marimo")
        with self.assertRaises(ValueError):
            self.make_warps(self_warp="north-nothing@5")
        with self.assertRaises(ValueError):
            self.make_warps(self_warp="east-marimo@soon")

    def test_worker_failure_is_logged_and_keeps_the_portal_armed(self):
        warps = self.make_warps(worker=StubWorker(ok=False))
        self.assertIsNone(warps.answer({"opcode": 0x48, "logicalHex": position_frame(0x48, EAST_GATE)}))
        self.assertEqual(warps.map_id, 97)
        kinds = [event["kind"] for event in self.events]
        self.assertEqual(kinds, ["portal_warp_failed"])
        self.assertEqual(self.worker.requests[0]["scene"], "sarron-east")


    def test_chico_gate_enters_beach02_at_its_arrival_marker(self):
        # Chico_Beach03_P_02 (row 4 [Potal]) -> row 3 Chico_Beach02 marker
        # Beach02_D1. The hand table never carried this gate; the generated
        # catalog does, with the destination zone's generated scene.
        warps = self.make_warps(map_id=4)
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(
            0x48, pack_position(22308, 6078, 1095))})
        self.assertEqual(reply, ("warp:Chico_Beach03_P_02", b"warp-wire"))
        request = self.worker.requests[0]
        self.assertEqual(request["scene"], "chico-beach02")
        self.assertEqual(request["position"],
                         {"x": 19328, "y": 2152, "z": 12323, "heading": 0})
        self.assertEqual(warps.map_id, 3)

    def test_warp_to_fires_a_named_portal_of_the_current_map(self):
        # GM !warp contract (gm.py): unknown name -> None, known -> the warp
        # reply. Pinned against the real PortalWarps, not only the GM stub.
        warps = self.make_warps(map_id=97)
        self.assertIsNone(warps.warp_to("nope"))
        reply = warps.warp_to("east-marimo")
        self.assertEqual(reply, ("warp:east-marimo", b"warp-wire"))
        self.assertEqual(warps.map_id, 75)

    def test_vertical_lift_does_not_chain_at_the_upper_floor(self):
        # @UP_POTAL@ (rows 190/191): gate and arrival marker share x/z but
        # sit ~27 m apart in height. Landing upstairs must not re-fire the
        # lift below; the trigger region is 3D.
        warps = self.make_warps(map_id=190)
        reply = warps.answer({"opcode": 0x48, "logicalHex": position_frame(
            0x48, pack_position(10921, 24385, 6269))})
        self.assertEqual(reply[0], "warp:@UP_POTAL@")
        self.assertEqual(self.worker.requests[0]["kind"], "entity-move")
        upper = pack_position(10843, 24365, 8960)
        for _ in range(3):
            self.assertIsNone(warps.answer(
                {"opcode": 0x48, "logicalHex": position_frame(0x48, upper)}))
        self.assertEqual(len(self.worker.requests), 1)


class OpenWarpsTest(unittest.TestCase):
    def test_open_warps_arms_only_for_lab_zones_with_a_worker(self):
        fixture = [{"connection": 2, "response_logical_frames": [spawn_frame(97, TOWN)]}]
        worker = StubWorker()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        events = []
        lock = threading.Lock()
        with contextlib.redirect_stdout(io.StringIO()):
            warps = lab.open_warps(fixture, worker, None, Path(directory.name), events, lock)
        self.assertIsNotNone(warps)
        self.addCleanup(warps.warp_log.close)
        self.assertEqual(warps.connection, 2)
        self.assertEqual([event["kind"] for event in events], ["warps_ready"])
        # No worker (shop warmup failed) or a tutorial fixture: idle, no crash.
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(lab.open_warps(fixture, None, None, Path(directory.name),
                                             events, lock))
            tutorial = [{"connection": 2, "response_logical_frames": [spawn_frame(36, TOWN)]}]
            self.assertIsNone(lab.open_warps(tutorial, worker, None, Path(directory.name),
                                             events, lock))
        self.assertIn("warps_idle", [event["kind"] for event in events])


if __name__ == "__main__":
    unittest.main()
