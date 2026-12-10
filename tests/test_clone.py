"""Clone combat: equip/unequip wire routing, spawn, follow, cast (NATIVE-CLONE.md).

The wire shapes pinned here come from the dump (sender 0x4f0f76, clone
window 0x570f6e/0x570299, static) and capture sesi 2026-10-25
(entry sync containers 11/0x0d, spawn 0x7a id 2400, unequip at t=350.89).
Builder outputs are stubbed; the byte-exact frame shapes are pinned in
world_packets.test.cjs. Catalog tests skip when the extracted tables are
absent on this clone.
"""

from pathlib import Path
import json
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps"))
import interactive_server as lab  # noqa: E402
from labserver.constants import TABLES  # noqa: E402
from labserver.proto import parse_clone_order_frame, parse_operation_frame  # noqa: E402

CLONE_TABLES_PRESENT = (TABLES / "clone_list.xtb").is_file()
CREATURE = lab.make_clone_entry(26, seq=9, level=7)   # P_CI_bird_02_01 shape
PENDANT = lab.make_clone_entry(565, seq=10)
CREATURE_CONTENT = 26
PENDANT_CONTENT = 565


def pack_position(x, z, y, heading=0):
    value = ((heading & 0x1FF) | ((x & 0x7FFFF) << 9) | ((z & 0x7FFFF) << 28)
             | ((y & 0x1FFFF) << 47))
    return value.to_bytes(8, "little")


def operation_frame(container, cmd, slot, arg4):
    body = bytes([container, cmd, slot, arg4]) + b"\x00" * 4
    logical = (14).to_bytes(2, "little") + (0x51).to_bytes(2, "little") \
        + b"\x00\x00" + body
    return {"logicalHex": logical.hex()}


def order_frame(mode, word=0):
    body = bytes([mode]) + int(word).to_bytes(2, "little")
    logical = (9).to_bytes(2, "little") + (0x87).to_bytes(2, "little") \
        + b"\x00\x00" + body
    return {"logicalHex": logical.hex()}


def position_frame(packed):
    logical = (14).to_bytes(2, "little") + (0x46).to_bytes(2, "little") \
        + b"\x00\x00" + packed
    return {"logicalHex": logical.hex()}


class CloneBuilderStub:
    """Records every worker request; returns a kind-tagged wire."""

    def __init__(self):
        self.calls = []

    def __call__(self, options):
        self.calls.append(json.loads(json.dumps(options)))
        return {"wire": options["kind"].encode() + b"-wire"}


def stub_equip_info(item_type, content):
    slots = {CREATURE_CONTENT: 0, PENDANT_CONTENT: 1}
    if item_type == 5 and content in slots:
        return {"kind": "clone", "name": "stub-clone", "part_bit": None,
                "slot": slots[content]}
    return {"kind": None, "name": None, "part_bit": None}


class CloneEntryTest(unittest.TestCase):
    def test_fresh_clone_keys_match_the_capture_storage_entries(self):
        # capture sesi 2026-10-25 container 0x0d slot1/slot3.
        self.assertEqual(lab.make_clone_entry(1, seq=1)["keyHex"],
                         "45001000c0fffd01")
        self.assertEqual(lab.make_clone_entry(3, seq=2)["keyHex"],
                         "c5002000c0fffd01")


class CloneOperationFrameTest(unittest.TestCase):
    def test_clone_containers_parse_and_others_stay_ignored(self):
        for container in (11, 13):
            frame = operation_frame(container, 3, 0, 50)["logicalHex"]
            parsed = parse_operation_frame(frame)
            self.assertEqual((parsed["container"], parsed["cmd"],
                              parsed["slot"], parsed["arg4"]),
                             (container, 3, 0, 50))
        frame = operation_frame(7, 3, 0, 50)["logicalHex"]
        self.assertIsNone(parse_operation_frame(frame))


class CloneOrderFrameTest(unittest.TestCase):
    def test_order_frame_parses_mode_and_word(self):
        self.assertEqual(parse_clone_order_frame(order_frame(4, 0x1234)["logicalHex"]),
                         {"mode": 4, "word": 0x1234})
        self.assertIsNone(parse_clone_order_frame(
            operation_frame(3, 0x0B, 8, 4)["logicalHex"]))


class CloneShopTest(unittest.TestCase):
    SPAWN_PACKED = pack_position(1000, 1000, 1000)

    def make_shop(self, builder=None, clock=None, clone_info=None, resolve_name=None):
        state = {"cash": 0, "gold": 0, "cash_known": True, "headers": [],
                 "slots": {8: dict(CREATURE), 9: dict(PENDANT)},
                 "cash_slots": {}, "additems": [],
                 "spawn_body": (bytes(40) + self.SPAWN_PACKED + bytes(48)).hex()}
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.events = []
        shop = lab.QashShop(state, lambda row: {"item": dict(lab.FALLBACK_ITEM)},
                            builder or CloneBuilderStub(), self.events.append,
                            Path(directory.name) / "purchases.jsonl",
                            equip_info=stub_equip_info, clock=clock,
                            clone_info=clone_info, resolve_name=resolve_name)
        for log in (shop.purchase_log, shop.use_log, shop.move_log,
                    shop.drop_log, shop.delete_log, shop.loot_log):
            self.addCleanup(log.close)
        self.move_log_path = shop.move_log.name
        return shop

    def moves(self):
        return [json.loads(line) for line in Path(self.move_log_path).read_text().splitlines()]

    def test_equip_creature_moves_the_entry_and_spawns(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(builder)
        # [3][0x0b][slot 8][arg4 = dest 0 + 4][0] -- the explicit UI path.
        reply = shop.answer(operation_frame(3, 0x0B, 8, 4))
        self.assertIsNotNone(reply)
        kind, wire = reply
        self.assertEqual(kind, "clone-equip")
        self.assertEqual(wire, b"container-sync-wireclone-spawn-wire")
        self.assertNotIn(8, shop.slots)
        self.assertEqual(shop.clone_worn[0], CREATURE)
        self.assertTrue(shop.clone_spawned)
        sync = builder.calls[0]
        self.assertEqual(sync["kind"], "container-sync")
        self.assertEqual(sync["records"][0]["container"], 11)
        self.assertEqual(sync["records"][0]["slot"], 0)
        self.assertEqual(sync["records"][0]["entry"], CREATURE)
        self.assertEqual(sync["records"][1],
                         {"container": 3, "slot": 8, "entry": None})
        spawn = builder.calls[1]
        self.assertEqual(spawn["kind"], "clone-spawn")
        self.assertEqual(spawn["cloneId"], lab.CLONE_WORLD_ID)
        self.assertEqual(spawn["position"], self.SPAWN_PACKED.hex())
        event = self.moves()[-1]
        self.assertEqual((event["kind"], event["dest"]), ("clone_equip", 0))

    def test_equip_gear_uses_its_slot_without_spawning(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(builder)
        reply = shop.answer(operation_frame(3, 0x0B, 9, 5))  # dest 1 + 4
        self.assertEqual(reply[0], "clone-equip")
        self.assertEqual(shop.clone_worn[1], PENDANT)
        self.assertFalse(shop.clone_spawned)
        self.assertEqual([call["kind"] for call in builder.calls],
                         ["container-sync"])

    def test_equip_into_the_wrong_slot_is_rejected_without_touching_state(self):
        shop = self.make_shop()
        # Creature (type 600) aimed at the pendant slot (dest 1).
        self.assertIsNone(shop.answer(operation_frame(3, 0x0B, 8, 5)))
        self.assertEqual(shop.slots[8], CREATURE)
        self.assertEqual(shop.clone_worn, {})
        self.assertEqual(self.moves()[-1]["kind"], "clone_rejected")

    def test_unequip_returns_the_creature_to_the_bag_and_despawns(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(builder)
        shop.answer(operation_frame(3, 0x0B, 8, 4))
        builder.calls.clear()
        # [11][3][slot 0][arg4 = bag slot 50][0] -- the captured unequip.
        reply = shop.answer(operation_frame(11, 3, 0, 50))
        self.assertEqual(reply[0], "clone-unequip")
        self.assertEqual(shop.clone_worn, {})
        self.assertEqual(shop.slots[50], CREATURE)
        self.assertFalse(shop.clone_spawned)
        self.assertEqual([call["kind"] for call in builder.calls],
                         ["container-sync", "object-remove"])
        removed = builder.calls[1]
        self.assertEqual(removed["objectIds"], [lab.CLONE_WORLD_ID])

    def test_storage_start_equips_from_the_clone_window_storage(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(builder)
        shop.clone_storage[2] = dict(CREATURE)
        # [11][0x0b][storage 2 + 4][dest 0 + 4][0] (0x570299 shape).
        reply = shop.answer(operation_frame(11, 0x0B, 6, 4))
        self.assertEqual(reply[0], "clone-start")
        self.assertEqual(shop.clone_worn[0], CREATURE)
        self.assertEqual(shop.clone_storage, {})
        self.assertTrue(shop.clone_spawned)

    def test_follow_sends_one_correction_after_a_long_move(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(builder)
        shop.answer(operation_frame(3, 0x0B, 8, 4))
        near = shop.answer(position_frame(pack_position(1100, 1000, 1000)))
        self.assertIsNone(near)
        far = shop.answer(position_frame(pack_position(1000 + 5000, 1000, 1000)))
        self.assertIsNotNone(far)
        self.assertEqual(far[0], "clone-follow")
        # The 0x47 body is [id u16][packed pos 8][u16] at body+2 (handler
        # 0x4d9f1f unpacks there); a separator byte was the live follow bug.
        encode = builder.calls[-1]
        self.assertEqual(encode["kind"], "encode")
        body = bytes.fromhex(encode["frames"][0]["body_hex"])
        self.assertEqual(encode["frames"][0]["proto"], 0x47)
        self.assertEqual(len(body), 12)
        self.assertEqual(int.from_bytes(body[0:2], "little"), lab.CLONE_WORLD_ID)
        self.assertEqual(body[2:10], pack_position(6000, 1000, 1000))

    def test_clone_cast_info_respects_the_cooldown(self):
        clock = [100.0]
        shop = self.make_shop(clock=lambda: clock[0],
                              clone_info=lambda content, rng: {
                                  "skill_id": 2784,
                                  "skill": "SK_Clone_Act_HateAura_03"})
        shop.clone_worn[0] = dict(CREATURE)
        shop.clone_spawned = True
        first = shop.clone_cast_info()
        self.assertEqual(first["skill_id"], 2784)
        self.assertEqual(first["clone_id"], lab.CLONE_WORLD_ID)
        self.assertIsNone(shop.clone_cast_info())
        clock[0] += 2.0
        self.assertIsNotNone(shop.clone_cast_info())

    def test_console_equip_by_name_spawns_without_touching_the_bag(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(
            builder,
            resolve_name=lambda name: (5, CREATURE_CONTENT)
            if name == "P_CI_bird_02_01" else None)
        reply = shop.equip_clone_by_name("P_CI_bird_02_01")
        self.assertEqual(reply[0], "console-clone-equip")
        self.assertEqual(reply[1], b"container-sync-wireclone-spawn-wire")
        self.assertEqual(shop.clone_worn[0]["content"], CREATURE_CONTENT)
        self.assertIn("keyHex", shop.clone_worn[0])
        self.assertEqual(shop.slots[8], CREATURE)  # bag copy untouched
        self.assertTrue(shop.clone_spawned)
        self.assertIsNone(shop.equip_clone_by_name("bukan-nama"))
        self.assertEqual(self.moves()[-1]["kind"], "clone_equip_console")

    def test_console_unequip_returns_the_creature_to_the_bag(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(
            builder,
            resolve_name=lambda name: (5, CREATURE_CONTENT))
        shop.equip_clone_by_name("P_CI_bird_02_01")
        builder.calls.clear()
        reply = shop.unequip_clone_console()
        self.assertEqual(reply[0], "console-clone-unequip")
        self.assertEqual(shop.clone_worn, {})
        self.assertEqual(shop.slots[0]["content"], CREATURE_CONTENT)
        self.assertFalse(shop.clone_spawned)
        self.assertEqual([call["kind"] for call in builder.calls],
                         ["container-sync", "object-remove"])
        self.assertIsNone(shop.unequip_clone_console())

    def test_stances_toggle_follow_and_cast_gates(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(builder,
                              clone_info=lambda content, rng: {"skill_id": 2784})
        shop.answer(operation_frame(3, 0x0B, 8, 4))
        self.assertEqual(shop.clone_mode, lab.CLONE_MODE_DEFAULT)
        # F3 auto on (mode 4): stance sync S2C 0x87 kind 0x81, stance byte 4.
        reply = shop.answer(order_frame(4))
        self.assertEqual(reply[0], "clone-order")
        self.assertEqual(shop.clone_mode, 4)
        encode = builder.calls[-1]
        self.assertEqual(encode["frames"][0]["proto"], 0x87)
        self.assertEqual(encode["frames"][0]["body_hex"],
                         bytes([0x81, 4]) .hex() + "00" * 6)
        # F4 standby on (mode 8): cast and follow both shut off.
        shop.answer(order_frame(8))
        self.assertEqual(shop.clone_mode, 8)
        self.assertIsNone(shop.clone_cast_info())
        far = shop.answer(position_frame(pack_position(9000, 1000, 1000)))
        self.assertIsNone(far)
        # Mode 0 clears the stance: no cast, follow back on.
        shop.answer(order_frame(0))
        self.assertEqual(shop.clone_mode, 0)
        far = shop.answer(position_frame(pack_position(9500, 1000, 1000)))
        self.assertEqual(far[0], "clone-follow")

    def test_return_order_recalls_without_changing_stance(self):
        builder = CloneBuilderStub()
        shop = self.make_shop(builder)
        shop.answer(operation_frame(3, 0x0B, 8, 4))
        shop.answer(order_frame(4))
        builder.calls.clear()
        reply = shop.answer(order_frame(2, 0x1234))
        self.assertEqual(reply[0], "clone-order")
        self.assertEqual(shop.clone_mode, 4)
        protos = [call["frames"][0]["proto"] for call in builder.calls]
        self.assertEqual(protos, [0x87, 0x47])
        event = self.moves()[-1]
        self.assertEqual((event["kind"], event["action"]), ("clone_order", "return"))

    def test_entry_replies_include_the_stance_frame_before_spawn(self):
        shop = self.make_shop(CloneBuilderStub())
        shop.clone_worn[0] = dict(CREATURE)
        replies = shop.clone_entry_replies()
        self.assertEqual([kind for kind, _wire in replies],
                         ["clone-sync", "clone-stance", "clone-spawn"])

    def test_apply_world_restores_clone_state_unspawned(self):
        shop = self.make_shop()
        shop.apply_world({"clone_worn": {"0": CREATURE},
                          "clone_storage": {"2": PENDANT}})
        self.assertEqual(shop.clone_worn, {0: CREATURE})
        self.assertEqual(shop.clone_storage, {2: PENDANT})
        self.assertFalse(shop.clone_spawned)


class PlayTablesDirTest(unittest.TestCase):
    def test_launcher_prefers_the_extracted_catalog_tables(self):
        # play.py used to point QEON_TABLES at the raw client data folder,
        # which holds packed archives and no loose .xtb: every catalog
        # lookup (clone names included) then misses in the live server.
        import play  # noqa: E402  (apps/play.py, on sys.path above)

        chosen = play.default_tables_dir()
        if (TABLES / "cash_store_id.xtb").is_file():
            self.assertEqual(chosen, TABLES)
        self.assertTrue((chosen / "clone_list.xtb").is_file()
                        or chosen == play.CLIENT / "data")


@unittest.skipUnless(CLONE_TABLES_PRESENT, "clone tables not extracted on this clone")
class CloneCatalogTest(unittest.TestCase):
    def test_equip_info_maps_clone_rows_to_worn_slots(self):
        catalog = lab.ShopCatalog()
        self.assertEqual(catalog.equip_info(5, CREATURE_CONTENT)["slot"], 0)
        self.assertEqual(catalog.equip_info(5, PENDANT_CONTENT)["slot"], 1)

    def test_name_index_rebuilds_after_a_failed_table(self):
        # A catalog pointed at a missing tables dir caches a partial index;
        # fixing the dir must let the next miss rebuild instead of staying
        # poisoned for the session (the live cloneequip failure shape).
        catalog = lab.ShopCatalog()
        catalog.tables_dir = TABLES.parent / "tidak-ada"
        self.assertIsNone(catalog.find_item_by_name("P_CI_bird_02_01"))
        catalog.tables_dir = TABLES
        self.assertEqual(catalog.find_item_by_name("P_CI_bird_02_01"), (5, 26))

    def test_clone_cast_info_picks_a_real_skill_row(self):
        catalog = lab.ShopCatalog()
        info = catalog.clone_cast_info(CREATURE_CONTENT, random.Random(0))
        self.assertIsNotNone(info)
        self.assertIsInstance(info["skill_id"], int)
        self.assertTrue(info["skill"].startswith(("SK_Clone", "Sk_Clone")))


class ZoneCloneCastTest(unittest.TestCase):
    """The clone answers a zone swing with the 0x63+0x68+0x66 cluster."""

    def test_clone_casts_alongside_the_player_swing(self):
        scenes = json.loads(lab.ZONE_SCENES.read_text())
        stats = json.loads(lab.TUTORIAL_NPC_STATS.read_text())
        mobs = lab.load_zone_mobs(scenes["chico-beach03"],
                                  lab.ZONE_SCENES.parent, stats)
        kador = next(mob for mob in mobs.values() if mob["row"] == 27)
        self.assertGreater(kador["hp"], 400)

        class StubWorker:
            def __init__(self):
                self.requests = []

            def build(self, request):
                self.requests.append(request)
                return {"ok": True, "kind": request["kind"], "wire": b"wire"}

        worker = StubWorker()
        calls = []

        def provider():
            calls.append(1)
            if len(calls) == 1:
                return {"clone_id": lab.CLONE_WORLD_ID, "skill_id": 2784,
                        "skill": "SK_Clone_Act_HateAura_03"}
            return None

        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        events = []
        combat = lab.ZoneCombat(worker, 2, "chico-beach03", mobs,
                                Path(directory.name) / "combat.jsonl",
                                events.append, rng=random.Random(0),
                                clone_provider=provider)
        self.addCleanup(combat.close)
        packed = pack_position(kador["x"], kador["z"] - 100, 1000)
        body = bytes([0]) + packed + (0x0083).to_bytes(2, "little") \
            + int(kador["id"]).to_bytes(2, "little")
        combat.answer({"opcode": 0x4D, "bodyHex": body.hex(), "connection": 2})
        casts = [r for r in worker.requests if r["kind"] == "skill-target-cast"]
        self.assertEqual(len(casts), 1)
        self.assertEqual((casts[0]["actorId"], casts[0]["skillId"],
                          casts[0]["targetId"]),
                         (lab.CLONE_WORLD_ID, 2784, kador["id"]))
        ticks = [r for r in worker.requests if r["kind"] == "skill-damage"]
        self.assertEqual(len(ticks), 1)
        self.assertEqual(ticks[0]["attackerId"], lab.CLONE_WORLD_ID)
        self.assertIn("clone_cast", [event["kind"] for event in events])
        # Second swing: the provider reports the clone on cooldown.
        combat.answer({"opcode": 0x4D, "bodyHex": body.hex(), "connection": 2})
        casts = [r for r in worker.requests if r["kind"] == "skill-target-cast"]
        self.assertEqual(len(casts), 1)


if __name__ == "__main__":
    unittest.main()
