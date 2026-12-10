"""Generated qash-shop and item-use replies: parsing, resolution, state.

The interactive lab server answers Item-Shop purchases with a freshly built S2C
reply. These tests pin the request bytes captured from the live client, the
cash_store_id row -> item-table row mapping from the extracted tables, and the
balance/bag state machine without opening a socket or the game client. Table
tests skip when var/work/tables has not been extracted on this clone.
"""

from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures"
TABLES = lab.TABLES
STORE_PRESENT = (TABLES / lab.STORE_TABLE).is_file()


class PurchaseFrameTest(unittest.TestCase):
    def test_captured_buy_requests_parse_to_row_and_price(self):
        # Decoded frames from var/artifacts/interactive-20261017-130902.
        samples = {
            "0f0001000000f00600c600f41a0000": {"row": 198, "price": 6900},
            "0f0001000000f006007c01b5180000": {"row": 380, "price": 6325},
            "0f0001000000f00600b500a4060000": {"row": 181, "price": 1700},
            "0f0001000000f00600d601f41a0000": {"row": 470, "price": 6900},
        }
        for logical_hex, expected in samples.items():
            with self.subTest(logical_hex=logical_hex):
                self.assertEqual(lab.parse_purchase_frame(logical_hex), expected)

    def test_other_opcode_01_bodies_and_malformed_hex_are_ignored(self):
        for logical_hex in ("", "zz", "0f0001000000f00100",
                            "0f0001000000f006007c01b51800",
                            "0f0001000000f006007c01b518000000",
                            "0f0002000000f006007c01b5180000"):
            with self.subTest(logical_hex=logical_hex):
                self.assertIsNone(lab.parse_purchase_frame(logical_hex))


class UseFrameTest(unittest.TestCase):
    def test_captured_use_requests_parse_to_container_and_slot(self):
        # Decoded frames from interactive-20261017-203317 ("03 00") and
        # interactive-20261017-203456 ("03 01", "04 03").
        samples = {
            "0800500000000300": {"container": 3, "slot": 0},
            "0800500000000301": {"container": 3, "slot": 1},
            "0800500000000403": {"container": 4, "slot": 3},
        }
        for logical_hex, expected in samples.items():
            with self.subTest(logical_hex=logical_hex):
                self.assertEqual(lab.parse_use_frame(logical_hex), expected)

    def test_use_parser_ignores_other_frames_and_malformed_bodies(self):
        for logical_hex in (
                "", "zz",                                   # malformed hex
                "0f0001000000f006007c01b5180000",            # purchase, not 0x50
                "0800500000000200",                          # unknown container 2
                "0800500000000306",                          # still valid (slot 6)
                "0800500000",                                # short frame
        ):
            with self.subTest(logical_hex=logical_hex):
                if logical_hex == "0800500000000306":
                    self.assertEqual(lab.parse_use_frame(logical_hex),
                                     {"container": 3, "slot": 6})
                else:
                    self.assertIsNone(lab.parse_use_frame(logical_hex))

    def test_long_special_use_bodies_are_still_accepted(self):
        # Special use-types append arg4/arg5 from the same sender 0x4f06a0.
        self.assertEqual(lab.parse_use_frame("0c00500000000300000000"),
                         {"container": 3, "slot": 0})


class OperationFrameTest(unittest.TestCase):
    """C2S 0x51: the request a double-click on a Spesial slot produces."""

    def test_captured_operation_requests_parse_to_container_cmd_slot(self):
        samples = {
            # User session interactive-20261018-003211 t=70.69: double-click on
            # CASH_Avatar_helmet_Cowboy_indi_T2 at cash slot 2.
            "0e00510000000404020100000000":
                {"container": 4, "slot": 2, "opcode": 0x51, "cmd": 4, "arg4": 1, "arg5": 0},
            # Probe run cash-use-2 t=63.84: CASH_Bag1_etc at cash slot 1; the
            # client emitted one request per free bag page slot (arg4 = 1..4).
            "0e00510000000402010100000000":
                {"container": 4, "slot": 1, "opcode": 0x51, "cmd": 2, "arg4": 1, "arg5": 0},
            "0e00510000000402010400000000":
                {"container": 4, "slot": 1, "opcode": 0x51, "cmd": 2, "arg4": 4, "arg5": 0},
        }
        for logical_hex, expected in samples.items():
            with self.subTest(logical_hex=logical_hex):
                self.assertEqual(lab.parse_operation_frame(logical_hex), expected)

    def test_operation_parser_ignores_other_frames_containers_and_short_bodies(self):
        for logical_hex in (
                "", "zz",                                    # malformed hex
                "0800500000000300",                          # 0x50 use, not 0x51
                "0e005100000000020100000000",                # container 0 (page/drag)
                "0e005100000007020100000000",                # container 7
                "0a00510000000402",                          # shorter than 5 body bytes
        ):
            with self.subTest(logical_hex=logical_hex):
                self.assertIsNone(lab.parse_operation_frame(logical_hex))


class ConsumeBagItemTest(unittest.TestCase):
    @staticmethod
    def entry(count):
        return {"type": 4, "content": 1, "count": count, "value8": count << 16,
                "unique": 0, "payload": 0}

    def test_stack_decrements_one_and_refreshes_value8(self):
        slots = {0: self.entry(40)}
        outcome = lab.consume_bag_item(slots, 0)
        self.assertTrue(outcome["ok"])
        self.assertFalse(outcome["removed"])
        self.assertEqual((outcome["count_before"], outcome["count_after"]), (40, 39))
        self.assertEqual(outcome["slots"][0]["count"], 39)
        self.assertEqual(outcome["slots"][0]["value8"], 39 << 16)
        # The effect frame needs the slot's post-use entry.
        self.assertEqual(outcome["entry"], {**self.entry(39), "value8": 39 << 16})
        # Pure helper: the caller's map is untouched.
        self.assertEqual(slots[0]["count"], 40)

    def test_last_item_removes_the_slot(self):
        outcome = lab.consume_bag_item({2: self.entry(1)}, 2)
        self.assertTrue(outcome["ok"])
        self.assertTrue(outcome["removed"])
        self.assertEqual(outcome["slots"], {})
        self.assertEqual((outcome["count_before"], outcome["count_after"]), (1, 0))
        self.assertIsNone(outcome["entry"])

    def test_empty_and_unknown_slots_are_rejected_without_guessing(self):
        for slots, slot in (({}, 0), ({0: self.entry(40)}, 3)):
            with self.subTest(slots=slots, slot=slot):
                outcome = lab.consume_bag_item(slots, slot)
                self.assertFalse(outcome["ok"])
                self.assertEqual(outcome["reason"], "empty slot")
                self.assertEqual(outcome["slots"], slots)

    def test_amount_above_the_stack_is_rejected(self):
        outcome = lab.consume_bag_item({0: self.entry(1)}, 0, amount=2)
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["reason"], "count below amount")
        self.assertEqual(outcome["slots"][0]["count"], 1)
        with self.assertRaises(ValueError):
            lab.consume_bag_item({0: self.entry(1)}, 0, amount=0)


class MoveItemTest(unittest.TestCase):
    """Pure click-to-move helper: relocate, merge within the stack cap, swap."""

    @staticmethod
    def entry(item_type, content, count):
        return {"type": item_type, "content": content, "count": count, "value8": count << 16,
                "unique": 0, "payload": 0}

    def test_move_into_an_empty_slot_relocates(self):
        slots = {1: self.entry(4, 21, 40), 5: self.entry(4, 1, 40)}
        outcome = lab.move_item(slots, 1, 2)
        self.assertTrue(outcome["ok"])
        self.assertEqual(outcome["rule"], "moved")
        self.assertEqual(sorted(outcome["slots"]), [2, 5])
        self.assertEqual(outcome["slots"][2], slots[1])
        self.assertEqual(slots[1]["count"], 40)           # input map untouched
        # Cross-page move: the lab addresses the flat 0..124 index, exactly the
        # numbers the client sends (interactive-20261018-014149: 1 -> 52).
        page = lab.move_item({1: self.entry(4, 21, 40)}, 1, 52)
        self.assertEqual(sorted(page["slots"]), [52])

    def test_same_identity_merges_up_to_the_stack_limit(self):
        slots = {0: self.entry(4, 1, 30), 1: self.entry(4, 1, 25)}
        outcome = lab.move_item(slots, 0, 1, stack=40)
        self.assertTrue(outcome["ok"])
        self.assertEqual(outcome["rule"], "merged")
        self.assertEqual(outcome["moved"], 15)
        self.assertEqual(outcome["slots"][1]["count"], 40)
        self.assertEqual(outcome["slots"][1]["value8"], 40 << 16)
        self.assertEqual(outcome["slots"][0]["count"], 15)   # remainder stays
        # A single stack that fits completely empties the source.
        outcome = lab.move_item({0: self.entry(4, 1, 10)}, 0, 1, stack=40)
        self.assertNotIn(0, outcome["slots"])

    def test_full_destination_and_unknown_stack_reject_or_swap(self):
        full = lab.move_item({0: self.entry(4, 1, 40), 1: self.entry(4, 1, 40)},
                             0, 1, stack=40)
        self.assertFalse(full["ok"])
        self.assertEqual(full["reason"], "destination stack full")
        # Unknown stackability: the lab swaps instead of inventing a merge.
        unknown = lab.move_item({0: self.entry(4, 1, 40), 1: self.entry(4, 1, 40)},
                                0, 1, stack=None)
        self.assertEqual(unknown["rule"], "swapped")
        self.assertEqual(unknown["slots"][0], unknown["slots"][1])

    def test_different_identity_swaps(self):
        slots = {0: self.entry(4, 1, 40), 1: self.entry(4, 21, 1)}
        outcome = lab.move_item(slots, 0, 1, stack=1)
        self.assertEqual(outcome["rule"], "swapped")
        self.assertEqual(outcome["slots"][1], slots[0])
        self.assertEqual(outcome["slots"][0], slots[1])

    def test_empty_source_same_slot_and_out_of_range_are_rejected(self):
        for src, dst, reason in ((7, 2, "empty source"), (0, 0, "same slot"),
                                 (0, lab.BAG_ITEM_SLOTS, "slot outside the container")):
            with self.subTest(src=src, dst=dst):
                outcome = lab.move_item({0: self.entry(4, 1, 40)}, src, dst)
                self.assertFalse(outcome["ok"])
                self.assertEqual(outcome["reason"], reason)
                self.assertEqual(outcome["slots"], {0: self.entry(4, 1, 40)})


class ShoppingStateTest(unittest.TestCase):
    def test_default_fixture_seeds_cash_gold_headers_and_bag(self):
        steps = json.loads((FIXTURES / "world-pirke-npc.json").read_text())
        state = lab.initial_shopping_state(steps)
        self.assertTrue(state["cash_known"])
        self.assertEqual(state["cash"], 300000000)
        self.assertEqual(state["gold"], 300000000)
        self.assertEqual(state["headers"], [{"type": 4, "content": 131, "count": 0,
                                             "value8": 0x40000, "unique": 0, "payload": 0}])
        self.assertEqual(sorted(state["slots"]), [0, 1, 2])
        # The live bag (the entry bundle carries the same rows): two potions and
        # the return scroll.
        self.assertEqual([(entry["type"], entry["content"], entry["count"])
                          for entry in state["slots"].values()],
                         [(4, 8, 30), (4, 28, 30), (4, 92, 1)])
        # The default fixture also carries the 0xe2 mall-list push, which is what
        # makes a later bag sync (subtype 0) assert-free.
        self.assertTrue(state["mall_ready"])

    def test_missing_frames_leave_a_zero_balance(self):
        state = lab.initial_shopping_state([{"request_hex": "01", "response_hex": "02"}])
        self.assertFalse(state["cash_known"])
        self.assertEqual((state["cash"], state["gold"], state["slots"]), (0, 0, {}))
        self.assertEqual(state["cash_slots"], {})
        self.assertFalse(state["mall_ready"])

    def test_cash_block_seeds_the_cash_slots(self):
        # 0x16 subtype 4: prefix 9 bytes, then 125 entries; slot 2 = panda body.
        body = bytearray(lab.CASH_PREFIX_BYTES + lab.CASH_ITEM_SLOTS * lab.ITEM_ENTRY_BYTES)
        body[0] = lab.CASH_SUBTYPE
        key = 3 | (1131 << 6) | (1 << 20)
        body[lab.CASH_PREFIX_BYTES + 2 * lab.ITEM_ENTRY_BYTES:
             lab.CASH_PREFIX_BYTES + 3 * lab.ITEM_ENTRY_BYTES] = key.to_bytes(8, "little") + bytes(16)
        frame = (len(body) + 6).to_bytes(2, "little") + (0x16).to_bytes(2, "little") + b"\x00\x00" + bytes(body)
        state = lab.initial_shopping_state(
            [{"request_hex": "01", "response_logical_frames": [frame.hex()]}])
        self.assertEqual(sorted(state["cash_slots"]), [2])
        self.assertEqual((state["cash_slots"][2]["type"], state["cash_slots"][2]["content"],
                          state["cash_slots"][2]["count"]), (3, 1131, 1))
        self.assertEqual(state["slots"], {})

    def test_additem_frames_are_collected_for_the_lab_mirror(self):
        # 0x54 subtype 5 (AddItem): object id + subtype + slot + 24-byte entry.
        entry = ((3 | (1556 << 6) | (1 << 20)).to_bytes(8, "little")
                 + (1 << 16).to_bytes(4, "little") + bytes(12))
        body = b"\x00\x00" + bytes([lab.ITEM_PACKET_SUBTYPE_ACQUIRED]) + (2).to_bytes(2, "little") + entry
        frame = (len(body) + 6).to_bytes(2, "little") + lab.ITEM_PACKET_OPCODE.to_bytes(2, "little") \
            + b"\x00\x00" + body
        state = lab.initial_shopping_state(
            [{"request_hex": "01", "response_logical_frames": [frame.hex()]}])
        self.assertEqual([additem["slot"] for additem in state["additems"]], [2])
        self.assertEqual(state["additems"][0]["entry"],
                         {"type": 3, "content": 1556, "count": 1, "value8": 1 << 16,
                          "unique": 0, "payload": 0})
        self.assertEqual((state["slots"], state["cash_slots"]), ({}, {}))


@unittest.skipUnless(STORE_PRESENT, "extracted tables not present")
class ShopCatalogTest(unittest.TestCase):
    def test_captured_rows_map_to_item_table_rows(self):
        catalog = lab.ShopCatalog(TABLES)
        samples = (
            (380, {"type": 3, "content": 1451, "count": 1}, "Avatar_eye_SiverMask_T2",
             "heva_costume_id.xtb"),
            (470, {"type": 3, "content": 1268, "count": 1}, "Avatar_helmet_Diver_T2",
             "heva_costume_id.xtb"),
            (181, {"type": 4, "content": 621, "count": 1}, "CASH_Clone_ChaosStone",
             "heva_itemetc.xtb"),
            (25, {"type": 4, "content": 619, "count": 1}, "CASH_Bag2_etc", "heva_itemetc.xtb"),
        )
        for row, item, name, table in samples:
            with self.subTest(row=row):
                resolved = catalog.resolve(row)
                self.assertFalse(resolved["fallback"])
                self.assertEqual(resolved["item"], item)
                self.assertEqual(resolved["name"], name)
                self.assertEqual(resolved["table"], table)
                # Cash flag + container/rule come from the live catalog dump
                # (qeon/catalog/item-catalog.json, byte row+0x16).
                self.assertTrue(resolved["cash"])
                self.assertEqual((resolved["container"], resolved["container_rule"]),
                                 (lab.CASH, "catalog"))

    def test_unknown_rows_fall_back_to_the_hp_potion_and_report_it(self):
        catalog = lab.ShopCatalog(TABLES)
        resolved = catalog.resolve(500)  # Avatar_Helmet_RUGBYR_T2 is in no extracted table.
        self.assertTrue(resolved["fallback"])
        self.assertEqual(resolved["item"], lab.FALLBACK_ITEM)
        self.assertIn("500", resolved["reason"])
        self.assertIn("RUGBYR", resolved["reason"])
        # Mall-only rows still classify through the qash store rule.
        self.assertTrue(resolved["cash"])
        self.assertEqual((resolved["container"], resolved["container_rule"]),
                         (lab.CASH, "store"))
        out_of_range = catalog.resolve(100000)
        self.assertTrue(out_of_range["fallback"])
        self.assertEqual(out_of_range["item"], lab.FALLBACK_ITEM)
        self.assertFalse(out_of_range["cash"])
        self.assertEqual(out_of_range["container_rule"], "unresolved")

    def test_missing_tables_report_the_fallback_reason(self):
        resolved = lab.ShopCatalog(TABLES / "does-not-exist").resolve(380)
        self.assertTrue(resolved["fallback"])
        self.assertEqual(resolved["item"], lab.FALLBACK_ITEM)
        self.assertIn("cash_store_id.xtb", resolved["reason"])

    def test_xtb_reader_matches_the_captured_rows(self):
        # Reader layout is mirrored from src/libs/hevaReader/xtbReader.ts; the
        # dropped first name is why rows pair with names[1:].
        store = lab.read_xtb(TABLES / lab.STORE_TABLE)
        name_index = store["columns"].index(lab.STORE_NAME_COLUMN)
        price_index = store["columns"].index(lab.STORE_PRICE_COLUMN)
        self.assertEqual(store["rows"][380][name_index], "Avatar_eye_SiverMask_T2")
        self.assertEqual(store["rows"][380][price_index], "6325")
        self.assertEqual(store["rows"][470][price_index], "6900")
        items = lab.read_xtb(TABLES / "heva_itemetc.xtb")
        self.assertEqual(items["rows"][1][0], "cu_HPPotion_Small")
        self.assertEqual(items["rows"][21][0], "cu_MPPotion_Small")
        self.assertEqual(items["rows"][131][0], "bg_ShabbyBag")

    def test_bag_page_slots_come_from_the_itemetc_slots_column(self):
        # The 11 rows whose 아이템타입 is in the 521 family (bg_*/CASH_Bag*/
        # bg_EventTw01) are the only ones that fill 가방 슬롯 갯수; every other
        # identity is a plain use.
        catalog = lab.ShopCatalog(TABLES)
        samples = {131: 25, 132: 5, 133: 10, 134: 15, 618: 15, 619: 20, 620: 25,
                   1234: 10, 1235: 15, 1236: 20, 1237: 25}
        for content, slots in samples.items():
            with self.subTest(content=content):
                self.assertEqual(catalog.bag_page_slots(4, content), slots)
        for item_type, content in ((4, 1), (4, 21), (4, 560), (4, 714), (4, 3311),
                                   (3, 1268), (0, 1)):
            with self.subTest(item_type=item_type, content=content):
                self.assertIsNone(catalog.bag_page_slots(item_type, content))


class PurchaseReplyStub:
    """Stands in for the Node encoder; records every options object it got."""

    def __init__(self):
        self.calls = []

    def __call__(self, options):
        self.calls.append(json.loads(json.dumps(options)))
        if options.get("kind") in ("use", "equip"):
            return {"wire": b"use-s2c"}
        if options.get("kind") == "refuse":
            return {"wire": b"refuse-s2c"}
        if options.get("kind") == "move":
            return {"wire": b"move-s2c"}
        if options.get("kind") == "drop":
            return {"wire": b"drop-s2c"}
        if options.get("kind") == "delete":
            return {"wire": b"delete-s2c"}
        if options.get("kind") == "loot":
            return {"wire": b"loot-s2c"}
        granted = options["price"] <= options["cash"]
        return {"wire": b"s2c", "cash": max(options["cash"] - options["price"], 0),
                "granted": granted}


class QashShopTest(unittest.TestCase):
    def make_shop(self, cash=300000000, slots=None, cash_slots=None, resolve_item=None, builder=None,
                  delivery="additem", additems=None, headers=None, bag_page=None, clock=None,
                  equip_info=None, appearance_updates=True, spawn_body=None,
                  stack_limit=None, mall_ready=True, classify=None, hp=0, mp=0,
                  max_hp=None, max_mp=None, gold=300000000):
        state = {"cash": cash, "gold": gold, "cash_known": True,
                 "headers": [{"type": 4, "content": 131, "count": 0, "value8": 0x40000,
                              "unique": 0, "payload": 0}] if headers is None else headers,
                 "slots": {} if slots is None else slots,
                 "cash_slots": {} if cash_slots is None else cash_slots,
                 "additems": [] if additems is None else additems,
                 "mall_ready": mall_ready,
                 "hp": hp, "mp": mp,
                 "max_hp": hp if max_hp is None else max_hp,
                 "max_mp": mp if max_mp is None else max_mp}
        if spawn_body is not None:
            state["spawn_body"] = spawn_body
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.log_path = Path(directory.name) / "purchases.jsonl"
        self.use_log_path = Path(directory.name) / "uses.jsonl"
        self.move_log_path = Path(directory.name) / "moves.jsonl"
        self.drop_log_path = Path(directory.name) / "drops.jsonl"
        self.delete_log_path = Path(directory.name) / "deletes.jsonl"
        self.loot_log_path = Path(directory.name) / "loot.jsonl"
        self.events = []
        shop = lab.QashShop(state,
                            resolve_item or (lambda row: {"item": dict(lab.FALLBACK_ITEM),
                                                          "name": "stub", "table": None,
                                                          "fallback": True, "reason": "stub",
                                                          "cash": False, "container": lab.BAG,
                                                          "container_rule": "stub", "stack": 1}),
                            builder or PurchaseReplyStub(), self.events.append, self.log_path,
                            delivery=delivery, bag_page=bag_page, clock=clock,
                            equip_info=equip_info, appearance_updates=appearance_updates,
                            stack_limit=stack_limit, classify=classify)
        self.addCleanup(shop.purchase_log.close)
        self.addCleanup(shop.use_log.close)
        self.addCleanup(shop.move_log.close)
        self.addCleanup(shop.drop_log.close)
        self.addCleanup(shop.delete_log.close)
        self.addCleanup(shop.loot_log.close)
        return shop

    def test_apply_world_replaces_wallet_and_containers(self):
        # A relog seeds the live shop from the profile before any reply is
        # generated; otherwise the first purchase would re-assert fixture gold.
        shop = self.make_shop(cash=100, gold=200)
        entry = {"type": 4, "content": 8, "count": 30, "value8": 0,
                 "unique": 0, "payload": 0}
        shop.apply_world({"gold": 7, "cash": 9, "headers": [],
                          "slots": {"5": entry}, "cash_slots": {"1": entry}})
        self.assertEqual((shop.gold, shop.cash), (7, 9))
        self.assertEqual(list(shop.slots), [5])
        self.assertEqual(list(shop.cash_slots), [1])
        self.assertEqual(shop.headers, [])

    def test_apply_world_none_restores_the_fixture_state(self):
        # Selecting a character without a saved world (the tutorial) must not
        # keep the previous character's wallet or bag.
        shop = self.make_shop(cash=100, gold=200)
        defaults = (shop.gold, shop.cash, dict(shop.slots), dict(shop.cash_slots))
        entry = {"type": 4, "content": 8, "count": 30, "value8": 0,
                 "unique": 0, "payload": 0}
        shop.apply_world({"gold": 7, "cash": 9,
                          "slots": {"5": entry}, "cash_slots": {"1": entry}})
        shop.apply_world(None)
        self.assertEqual((shop.gold, shop.cash), defaults[:2])
        self.assertEqual(shop.slots, defaults[2])
        self.assertEqual(shop.cash_slots, defaults[3])

    def test_set_default_world_makes_apply_world_none_restore_it(self):
        # Dual-entry session: the startup fixture seeds the shop (Pirke),
        # but selecting a character without a world must restore the
        # tutorial seed instead (wallet 0, tutorial bag/vitals).
        shop = self.make_shop(cash=100, gold=200, hp=9869, mp=2677)
        entry = {"type": 4, "content": 5, "count": 30, "value8": 0,
                 "unique": 0, "payload": 0}
        shop.set_default_world({
            "gold": 0, "cash": 300000000, "headers": [], "slots": {0: entry},
            "cash_slots": {}, "hp": 9869, "mp": 2677, "max_hp": 9869,
            "max_mp": 2677, "spawn_body": None, "sync_body": None,
            "mall_ready": True})
        shop.apply_world({"gold": 7, "cash": 9, "slots": {"5": entry},
                          "cash_slots": {}})
        shop.apply_world(None)
        self.assertEqual((shop.gold, shop.cash, shop.money_ledger),
                         (0, 300000000, 0))
        self.assertEqual(list(shop.slots), [0])
        self.assertEqual(shop.vitals["hp"], 9869)
        self.assertEqual(shop.vitals["mp"], 2677)

    def test_granted_purchase_deducts_cash_and_uses_the_first_free_slot(self):
        slots = {0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0},
                 1: {"type": 4, "content": 21, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder)
        reply = shop.answer({"index": 5, "logicalHex": "0f0001000000f006007c01b5180000"})
        self.assertEqual(reply, ("purchase", b"s2c"))
        self.assertEqual(shop.cash, 300000000 - 6325)
        self.assertEqual(sorted(shop.slots), [0, 1, 2])
        self.assertEqual(shop.slots[2]["type"], 4)
        self.assertEqual(shop.slots[2]["content"], 1)
        self.assertEqual(shop.slots[2]["value8"], 1 << 16)
        self.assertEqual(len(builder.calls), 1)
        options = builder.calls[0]
        self.assertEqual((options["cash"], options["price"], options["row"]),
                         (300000000, 6325, 380))
        self.assertEqual(len(options["items"]), 2)
        self.assertEqual(options["items"][0]["content"], 1)
        self.assertEqual(options["headers"], shop.headers)
        entry = json.loads(self.log_path.read_text().splitlines()[0])
        self.assertEqual(entry["kind"], "purchase")
        self.assertEqual((entry["cash_before"], entry["cash_after"]), (300000000, 299993675))
        self.assertEqual((entry["row"], entry["price"], entry["slot"]), (380, 6325, 2))
        self.assertEqual(entry["granted"], True)
        self.assertEqual((entry["container"], entry["container_rule"]), ("bag", "stub"))
        self.assertEqual(entry["cash_item"], False)

    def test_sequential_purchases_keep_deducting_and_filling_slots(self):
        shop = self.make_shop()
        self.assertIsNotNone(shop.answer({"logicalHex": "0f0001000000f006007c01b5180000"}))
        self.assertIsNotNone(shop.answer({"logicalHex": "0f0001000000f00600d601f41a0000"}))
        self.assertEqual(shop.cash, 300000000 - 6325 - 6900)
        self.assertEqual(sorted(shop.slots), [0, 1])
        self.assertEqual([event["kind"] for event in self.events], ["purchase", "purchase"])
        self.assertEqual(len(self.log_path.read_text().splitlines()), 2)

    def test_purchase_beyond_the_balance_clamps_to_zero_and_grants_nothing(self):
        shop = self.make_shop(cash=100)
        reply = shop.answer({"logicalHex": "0f0001000000f00600d601f41a0000"})
        self.assertEqual(reply, ("purchase", b"s2c"))
        self.assertEqual(shop.cash, 0)
        self.assertEqual(shop.slots, {})
        entry = self.events[-1]
        self.assertEqual(entry["kind"], "purchase_rejected")
        self.assertEqual(entry["granted"], False)
        self.assertEqual((entry["cash_before"], entry["cash_after"]), (100, 0))
        self.assertIsNone(entry["slot"])

    def test_full_bag_rejects_without_a_reply(self):
        slots = {slot: {"type": 4, "content": 1, "count": 1, "value8": 1 << 16,
                        "unique": 0, "payload": 0} for slot in range(lab.BAG_ITEM_SLOTS)}
        shop = self.make_shop(slots=slots)
        self.assertIsNone(shop.answer({"logicalHex": "0f0001000000f006007c01b5180000"}))
        self.assertEqual(self.events[-1]["reason"], "bag full")
        self.assertEqual(shop.cash, 300000000)

    def test_use_request_consumes_one_and_answers_effect_plus_blob(self):
        slots = {0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0},
                 1: {"type": 4, "content": 21, "count": 1, "value8": 1 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}), ("use", b"use-s2c"))
        self.assertEqual(shop.slots[0]["count"], 39)
        self.assertEqual(shop.slots[0]["value8"], 39 << 16)
        self.assertEqual(len(builder.calls), 1)
        options = builder.calls[0]
        self.assertEqual((options["kind"], options["container"], options["slot"]),
                         ("use", 3, 0))
        self.assertEqual(options["item"], {"type": 4, "content": 1, "count": 40})
        self.assertEqual(options["actorId"], lab.LAB_PLAYER_WORLD_ID)
        # The 0x50 effect frame carries the slot's post-use entry (the client
        # copies it into its own container).
        self.assertEqual(options["entry"], {"type": 4, "content": 1, "count": 39,
                                            "value8": 39 << 16, "unique": 0, "payload": 0})
        # The blob handed to the encoder already carries the decremented slot.
        self.assertEqual([entry["count"] for entry in options["items"]], [39, 1])
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["kind"], "use")
        self.assertEqual((entry["count_before"], entry["count_after"]), (40, 39))
        self.assertFalse(entry["removed"])
        self.assertEqual(self.log_path.read_text(), "")

    def test_last_item_use_answers_and_removes_the_slot(self):
        slots = {1: {"type": 4, "content": 21, "count": 1, "value8": 1 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000301"}), ("use", b"use-s2c"))
        self.assertEqual(shop.slots, {})
        # An emptied slot is signalled with entry None -> zero entry in the frame.
        self.assertIsNone(builder.calls[0]["entry"])
        self.assertTrue(self.events[-1]["removed"])

    def test_potion_use_at_a_full_pool_is_still_consumed(self):
        # Qeon's original server applies the potion whether or not the pool is
        # full: the stack goes down and the client caps the heal at the max.
        # (The "HP is already full" refusal belongs to the recorded server build,
        # not to the behaviour this lab restores.)
        slots = {0: {"type": 4, "content": 8, "count": 30, "value8": 30 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder, hp=9869, mp=2677,
                              max_hp=9869, max_mp=2677)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}),
                         ("use", b"use-s2c"))
        self.assertEqual(shop.slots[0]["count"], 29)
        self.assertEqual(builder.calls[0]["kind"], "use")
        self.assertEqual(shop.vitals["hp"], 9869)
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["kind"], "use")
        self.assertEqual((entry["count_before"], entry["count_after"]), (30, 29))

    def test_potion_use_heals_and_pushes_the_bar_and_the_hit_points(self):
        # A potion below the cap heals, and the reply carries both server-side
        # copies of the state: the action bar number (0x16 subtype 0xe2) and the
        # character's hit points (0x23).
        slots = {0: {"type": 4, "content": 8, "count": 30, "value8": 30 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder, hp=6000, mp=2677,
                              max_hp=9869, max_mp=2677)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}), ("use", b"use-s2c"))
        self.assertEqual(shop.slots[0]["count"], 29)
        options = builder.calls[0]
        # CU_HPPOTION_DELUXE heals 2500 (item table row +0x28).
        self.assertEqual(shop.vitals["hp"], 8500)
        # The client applies the heal itself (the recorded server sends the effect
        # frame only), so the lab sends no hit point frame of its own.
        self.assertNotIn("ready", options)
        # The bar entry that mirrors the bag item gets the new stack count.
        self.assertEqual(options["barCounts"], {"4:8": 29})

    def test_use_on_an_empty_slot_is_rejected_without_a_reply(self):
        shop = self.make_shop(slots={0: {"type": 4, "content": 1, "count": 40,
                                         "value8": 40 << 16, "unique": 0, "payload": 0}})
        self.assertIsNone(shop.answer({"logicalHex": "0800500000000307"}))
        self.assertEqual(shop.slots[0]["count"], 40)
        self.assertEqual(self.events[-1]["kind"], "use_rejected")
        self.assertEqual(self.events[-1]["reason"], "empty slot")
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["slot"]), ("use_rejected", 7))

    def test_cash_move_frame_relocates_only_the_cash_container(self):
        # interactive-20261018-003211: the Spesial-tab click-to-move frame
        # "04 04 02 01 00000000" (container 4, cmd 4, from 2, to 1). The cash
        # window's move (0x4a905b on 0x76ff18) subtracts its 12 worn slots and
        # sends container 4 cmd 4; the old lab consumed the moved item.
        item = {"type": 3, "content": 1556, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(item)}, builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000404020100000000"}),
                         ("move", b"move-s2c"))
        self.assertEqual(shop.cash_slots, {1: item})
        self.assertEqual(shop.slots, {})                 # never a bag copy
        options = builder.calls[0]
        self.assertEqual((options["kind"], options["container"]), ("move", 4))
        self.assertEqual([entry["slot"] for entry in options["cashItems"]], [1])
        self.assertNotIn("items", options)
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["opcode"], entry["cmd"], entry["arg4"],
                          entry["arg5"], entry["rule"]),
                         ("move", 0x51, 4, 1, 0, "moved"))
        self.assertNotIn("mirror", entry)
        self.assertEqual(self.use_log_path.read_text(), "")

    def test_repeated_operation_requests_replay_the_first_answer(self):
        # interactive-20261018-014149 t=90.98: one double-click on CASH_Bag2_etc
        # emitted FOUR 0x51 frames (cmd 2, slot 2, arg4 1..4, one per empty bag
        # page). Only the first may consume; the rest answer the same bytes so
        # the client's containers stay in step (a stackable identity would
        # otherwise be consumed once per frame).
        item = {"type": 4, "content": 618, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        shop = self.make_shop(slots={1: dict(item)}, cash_slots={1: dict(item)})
        first = "0e00510000000402010100000000"
        second = "0e00510000000402010200000000"
        self.assertEqual(shop.answer({"logicalHex": first}), ("use", b"use-s2c"))
        self.assertEqual(shop.answer({"logicalHex": second}), ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots, {})
        entries = [json.loads(line) for line in self.use_log_path.read_text().splitlines()]
        self.assertEqual([entry["kind"] for entry in entries], ["use", "use_deduplicated"])
        self.assertEqual((entries[1]["cmd"], entries[1]["arg4"]), (2, 2))
        self.assertEqual(entries[1]["reply_bytes"], len(b"use-s2c"))

    def test_operation_after_the_burst_window_acts_again(self):
        # Same frames, but the second one arrives after the guard window: it is
        # a real second action (and rejects here because the slot is empty).
        item = {"type": 4, "content": 618, "count": 2, "value8": 2 << 16,
                "unique": 0, "payload": 0}
        now = [0.0]
        shop = self.make_shop(slots={1: dict(item)}, cash_slots={1: dict(item)},
                              clock=lambda: now[0])
        frame = "0e00510000000402010100000000"
        self.assertEqual(shop.answer({"logicalHex": frame}), ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots[1]["count"], 1)
        now[0] += lab.USE_BURST_WINDOW_SECONDS / 2
        self.assertEqual(shop.answer({"logicalHex": frame}), ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots[1]["count"], 1)   # replayed, not consumed
        now[0] += lab.USE_BURST_WINDOW_SECONDS
        self.assertEqual(shop.answer({"logicalHex": frame}), ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots, {})              # a real second use
        kinds = [entry["kind"] for entry in
                 (json.loads(line) for line in self.use_log_path.read_text().splitlines())]
        self.assertEqual(kinds, ["use", "use_deduplicated", "use"])

    def test_plain_050_use_frames_are_never_deduped(self):
        # Each 0x50 frame is its own double-click; only the 0x51 burst is
        # collapsed (that is the only path that fans out per page).
        slots = {0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0}}
        shop = self.make_shop(slots=slots)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}), ("use", b"use-s2c"))
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}), ("use", b"use-s2c"))
        self.assertEqual(shop.slots[0]["count"], 38)

    def test_bag_page_item_adds_the_requested_page_header(self):
        # CASH_Bag2_etc (heva_itemetc#619, 가방 슬롯 갯수 20): the reply must
        # carry page 1 = that item so the client can render the new page and
        # derive its capacity (0x4f8518 -> table vfunc).
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(item)},
                              bag_page=lambda item_type, content: 20 if content == 619 else None,
                              builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000402020100000000"}),
                         ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots, {})
        self.assertEqual([header["content"] for header in shop.headers], [131, 619])
        page = shop.headers[1]
        self.assertEqual((page["type"], page["content"], page["count"], page["value8"]),
                         (4, 619, 0, lab.BAG_PAGE_HEADER_VALUE8))
        options = builder.calls[0]
        self.assertEqual(options["headers"], shop.headers)
        self.assertEqual(options["items"], [])
        self.assertEqual(options["cashItems"], [])
        self.assertEqual(options["entry"], None)          # single stack -> zero entry
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["page"], entry["page_slots"]), ("bag_page", 1, 20))
        self.assertEqual((entry["cmd"], entry["arg4"], entry["headers"]), (2, 1, 2))
        self.assertEqual(entry["page_header"], {"type": 4, "content": 619})
        self.assertTrue(entry["removed"])

    def test_bag_page_burst_fills_one_page_only(self):
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        now = [0.0]
        shop = self.make_shop(cash_slots={2: dict(item)},
                              bag_page=lambda item_type, content: 20 if content == 619 else None,
                              clock=lambda: now[0])
        frames = ["0e00510000000402020%d00000000" % page for page in (1, 2, 3, 4)]
        for frame in frames:
            self.assertEqual(shop.answer({"logicalHex": frame}), ("use", b"use-s2c"))
        self.assertEqual(len(shop.headers), 2)
        self.assertEqual([header["content"] for header in shop.headers], [131, 619])
        kinds = [json.loads(line)["kind"] for line in self.use_log_path.read_text().splitlines()]
        self.assertEqual(kinds, ["bag_page", "use_deduplicated", "use_deduplicated",
                                 "use_deduplicated"])

    def test_bag_page_uses_the_first_empty_page_when_arg4_is_taken(self):
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        shop = self.make_shop(cash_slots={2: dict(item)},
                              headers=[{"type": 4, "content": 131, "count": 0, "value8": 0x40000},
                                       {"type": 4, "content": 618, "count": 0, "value8": 0x40000}],
                              bag_page=lambda item_type, content: 20 if content == 619 else None)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000402020100000000"}),
                         ("use", b"use-s2c"))
        self.assertEqual([header["content"] for header in shop.headers], [131, 618, 619])
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["page"]), ("bag_page", 2))

    def test_bag_page_full_rejects_without_consuming(self):
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        headers = [{"type": 4, "content": 131 + index, "count": 0, "value8": 0x40000}
                   for index in range(lab.BAG_PAGE_HEADERS)]
        shop = self.make_shop(cash_slots={2: dict(item)}, headers=headers,
                              bag_page=lambda item_type, content: 20 if content == 619 else None)
        self.assertIsNone(shop.answer({"logicalHex": "0e00510000000402020100000000"}))
        self.assertEqual(shop.cash_slots[2]["count"], 1)
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["reason"]), ("use_rejected", "bag full"))

    def test_bag_page_item_from_the_bag_container_still_adds_a_page(self):
        # bg_* page items (bg_SmallBag etc.) live in the bag container and are
        # used through the plain 0x50 path; there is no arg4, so the first empty
        # page wins.
        item = {"type": 4, "content": 132, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={0: dict(item)},
                              bag_page=lambda item_type, content: 5 if content == 132 else None,
                              builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}), ("use", b"use-s2c"))
        self.assertEqual(shop.slots, {})
        self.assertEqual([header["content"] for header in shop.headers], [131, 132])
        self.assertEqual(builder.calls[0]["headers"][1]["content"], 132)
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["page"], entry["page_slots"]), ("bag_page", 1, 5))

    def test_bag_page_item_cash_only_use_updates_headers_without_a_copy(self):
        # A cash bag-page item lives only in the cash map. Its use consumes the
        # cash entry, adds the bag page header, and carries the updated bag
        # headers without copying any bag slot into the cash tab.
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(item)},
                              bag_page=lambda item_type, content: 20 if content == 619 else None,
                              builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000402"}),
                         ("use", b"use-s2c"))
        options = builder.calls[0]
        self.assertNotIn("preCashItems", options)
        self.assertEqual(options["cashItems"], [])
        self.assertEqual(options["items"], [])
        self.assertEqual([header["content"] for header in options["headers"]], [131, 619])
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["page"]), ("bag_page", 1))
        self.assertNotIn("mirrored_before_use", entry)

    def test_bag_page_encoder_failure_keeps_the_item_and_pages(self):
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}

        def failing(options):
            raise OSError("worker died")

        shop = self.make_shop(cash_slots={2: dict(item)}, builder=failing,
                              bag_page=lambda item_type, content: 20 if content == 619 else None)
        self.assertIsNone(shop.answer({"logicalHex": "0e00510000000402020100000000"}))
        self.assertEqual(shop.cash_slots[2]["count"], 1)
        self.assertEqual([header["content"] for header in shop.headers], [131])
        self.assertEqual(self.events[-1]["kind"], "use_failed")

    def test_container_four_never_reads_the_bag_copy(self):
        # Run cash-use-4: after the cash slot emptied, the follow-up 0x51 frames
        # for the same slot must not consume the same-index bag item. The same
        # rule now holds for the 0x50 container-4 path (no self-heal): a cash
        # request only ever addresses the cash map.
        potions = {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                   "unique": 0, "payload": 0}
        shop = self.make_shop(slots={0: dict(potions)})     # bag only, no cash copy
        self.assertIsNone(shop.answer({"logicalHex": "0e00510000000402000100000000"}))
        self.assertEqual(shop.slots[0]["count"], 40)
        self.assertEqual(shop.slots[0]["value8"], 40 << 16)
        self.assertEqual(shop.cash_slots, {})
        self.assertEqual(self.events[-1]["kind"], "use_rejected")
        self.assertIsNone(shop.answer({"logicalHex": "0800500000000400"}))
        self.assertEqual(shop.slots[0]["count"], 40)
        self.assertEqual(shop.cash_slots, {})
        # The bag request consumes the bag entry and leaves the cash map empty.
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}), ("use", b"use-s2c"))
        self.assertEqual(shop.slots[0]["count"], 39)
        self.assertEqual(shop.cash_slots, {})

    def test_bag_move_frame_relocates_without_consuming(self):
        # interactive-20261018-014149: the user's attempt to move the MP potion
        # from bag slot 1 to slot 2 produced exactly this 0x51 (container 3,
        # cmd 3, slot 1, arg4 2). The client's bag window calls
        # move(from,to) -> 0x4b04c4 -> 0x4f0f76(3, 3, from, to, 0); the old lab
        # answered it as a use and consumed two potions (40 -> 39 -> 38).
        slots = {0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0},
                 1: {"type": 4, "content": 21, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000303010200000000"}),
                         ("move", b"move-s2c"))
        # The entry travelled; nothing was consumed anywhere.
        self.assertEqual(shop.slots[0]["count"], 40)
        self.assertNotIn(1, shop.slots)
        self.assertEqual(shop.slots[2], {"type": 4, "content": 21, "count": 40,
                                         "value8": 40 << 16, "unique": 0, "payload": 0})
        options = builder.calls[0]
        self.assertEqual((options["kind"], options["container"]), ("move", 3))
        self.assertEqual([entry["slot"] for entry in options["items"]], [0, 2])
        self.assertNotIn("entry", options)              # no 0x50 effect frame
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["container"], entry["from"], entry["to"],
                          entry["rule"], entry["cmd"], entry["arg4"], entry["arg5"]),
                         ("move", 3, 1, 2, "moved", 3, 2, 0))
        self.assertEqual(self.use_log_path.read_text(), "")
        self.assertEqual(self.log_path.read_text(), "")

    def test_bag_page_reply_requests_the_bag_sync(self):
        # The new page only renders after the subtype-0 sync (subtype 3 copies
        # the blob without rebuilding the grid); the lab asks for it whenever the
        # fixture initialized the mall list.
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(item)}, builder=builder,
                              bag_page=lambda item_type, content: 20 if content == 619 else None,
                              mall_ready=True)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000402020100000000"}),
                         ("use", b"use-s2c"))
        self.assertTrue(builder.calls[0]["sync"])
        # A fixture without the 0xe2 mall push must not ask for a sync (the
        # subtype-0 frame asserts on uninitialized pending lists).
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(item)}, builder=builder,
                              bag_page=lambda item_type, content: 20 if content == 619 else None,
                              mall_ready=False)
        shop.answer({"logicalHex": "0e00510000000402020100000000"})
        self.assertFalse(builder.calls[0]["sync"])

    def test_hotbar_assign_keeps_the_bag_and_logs_the_operation(self):
        # 0x51 container 3 cmd 7: the writer (0x4f118e) copies the bag entry into
        # the shortcut container and never removes it, so the bag must stay
        # untouched and nothing may be consumed.
        slots = {1: {"type": 4, "content": 21, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder)
        self.assertIsNone(shop.answer({"logicalHex": "0e00510000000307010800000000"}))
        self.assertEqual(shop.slots, slots)
        self.assertEqual(self.use_log_path.read_text(), "")
        self.assertEqual(builder.calls, [])
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["container"], entry["slot"], entry["cmd"],
                          entry["arg4"], entry["arg5"], entry["bag_unchanged"]),
                         ("hotbar", 3, 1, 7, 8, 0, True))

    def test_unmapped_operation_is_logged_and_never_consumes(self):
        # Any (container, cmd) pair the lab has not proven to be a use must leave
        # the containers alone: guessing "use" is what consumed moved items.
        item = {"type": 4, "content": 21, "count": 40, "value8": 40 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={1: dict(item)}, cash_slots={1: dict(item)},
                              builder=builder)
        self.assertIsNone(shop.answer({"logicalHex": "0e00510000000306010200000000"}))
        self.assertEqual(shop.slots[1]["count"], 40)
        self.assertEqual(shop.cash_slots[1]["count"], 40)
        self.assertEqual(builder.calls, [])
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["cmd"], entry["reason"], entry["bag_unchanged"]),
                         ("operation_ignored", 6, "unmapped operation", True))

    def test_move_into_a_different_item_swaps_and_keeps_both(self):
        slots = {0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0},
                 1: {"type": 4, "content": 21, "count": 3, "value8": 3 << 16,
                     "unique": 0, "payload": 0}}
        shop = self.make_shop(slots=slots)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000303000100000000"}),
                         ("move", b"move-s2c"))
        self.assertEqual(shop.slots[0]["content"], 21)
        self.assertEqual(shop.slots[1]["content"], 1)
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["from"], entry["to"], entry["rule"]),
                         ("move", 0, 1, "swapped"))

    def test_move_rejection_still_re_asserts_the_blob(self):
        # Empty source (or a full destination stack) answers the unchanged blob
        # so the client's grid snaps back to the lab state; nothing is consumed.
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={1: {"type": 4, "content": 21, "count": 40,
                                         "value8": 40 << 16, "unique": 0, "payload": 0}},
                              builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000303070400000000"}),
                         ("move", b"move-s2c"))
        self.assertEqual(shop.slots[1]["count"], 40)
        self.assertEqual([entry["slot"] for entry in builder.calls[0]["items"]], [1])
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["rule"], entry["from"], entry["to"]),
                         ("move_rejected", "empty source", 7, 4))
        self.assertEqual(self.use_log_path.read_text(), "")

    def test_move_merges_stacks_with_the_catalog_limit(self):
        slots = {0: {"type": 4, "content": 1, "count": 30, "value8": 30 << 16,
                     "unique": 0, "payload": 0},
                 1: {"type": 4, "content": 1, "count": 25, "value8": 25 << 16,
                     "unique": 0, "payload": 0}}
        shop = self.make_shop(slots=slots, stack_limit=lambda item_type, content: 40)
        shop.answer({"logicalHex": "0e00510000000303000100000000"})
        self.assertEqual(shop.slots[1]["count"], 40)
        self.assertEqual(shop.slots[0]["count"], 15)
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["rule"], entry["moved"]), ("merged", 15))

    def test_cross_page_bag_move_never_touches_the_cash_map(self):
        # Page II destination = index 25 + 2. A bag move only rewrites the bag
        # map; a container-4 click still addresses the cash map alone.
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        shop = self.make_shop(slots={1: dict(item)}, cash_slots={3: dict(item)})
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000303011b00000000"}),
                         ("move", b"move-s2c"))
        self.assertEqual(shop.slots, {27: item})
        self.assertEqual(shop.cash_slots, {3: item})
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["from"], entry["to"]), (1, 27))
        self.assertNotIn("mirror", entry)

    def test_cash_move_never_touches_the_bag_map(self):
        item = {"type": 3, "content": 1556, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        shop = self.make_shop(slots={3: dict(item)}, cash_slots={3: dict(item)})
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000404030000000000"}),
                         ("move", b"move-s2c"))
        self.assertEqual(shop.cash_slots, {0: item})
        self.assertEqual(shop.slots, {3: item})

    def test_drop_bag_frame_removes_the_stack_and_spawns_ground_item(self):
        # Live frame from interaction run interactive-20261018-065332 t=136.986
        # ("03 ff 34 ff 00000000", bag slot 52) reinterpreted by the
        # user-verified inversion: cmd 0xff is the trash-bin delete, and the
        # drag-out drop this test exercises goes through cmd 5 with arg5 =
        # the cursor count (0/absent = whole stack).
        item = {"type": 0, "content": 1, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        spawn = bytes(40).hex() + "00a27f903a02c90a"
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={52: dict(item)}, builder=builder, spawn_body=spawn)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000305340000000000"}),
                         ("drop", b"drop-s2c"))
        self.assertEqual(shop.slots, {})
        options = builder.calls[0]
        self.assertEqual((options["kind"], options["container"], options["slot"]),
                         ("drop", 3, 52))
        self.assertEqual(options["items"], [])
        self.assertEqual(options["ground"]["item"]["content"], 1)
        self.assertEqual(options["ground"]["position"], "00a27f903a02c90a")
        self.assertEqual(options["ground"]["objectId"], lab.GROUND_ITEM_FIRST_ID)
        self.assertEqual(options["ground"]["flag"], lab.GROUND_ITEM_FLAG)
        entry = json.loads(self.drop_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["container"], entry["slot"]),
                         ("drop", 3, 52))
        self.assertEqual(entry["removed_count"], 1)
        self.assertEqual(entry["ground_spawn"], "sent")
        self.assertEqual(self.use_log_path.read_text(), "")

    def test_drop_cash_frame_only_touches_the_cash_container(self):
        item = {"type": 4, "content": 619, "count": 3, "value8": 3 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={2: {"type": 4, "content": 1, "count": 1,
                                         "value8": 1 << 16, "unique": 0, "payload": 0}},
                              cash_slots={4: dict(item)}, builder=builder,
                              spawn_body=bytes(40).hex() + "00a27f903a02c90a")
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000405040000000000"}),
                         ("drop", b"drop-s2c"))
        self.assertEqual(shop.cash_slots, {})
        self.assertEqual(sorted(shop.slots), [2])
        options = builder.calls[0]
        self.assertEqual((options["container"]), 4)
        self.assertEqual(options["cashItems"], [])
        self.assertNotIn("items", options)
        self.assertEqual(options["ground"]["item"]["count"], 3)

    def test_drop_uses_the_latest_position_report(self):
        shop = self.make_shop(slots={0: {"type": 0, "content": 1, "count": 1,
                                         "value8": 1 << 16, "unique": 0, "payload": 0}},
                              spawn_body=bytes(40).hex() + "0000000000000000")
        self.assertIsNone(shop.answer({"logicalHex": "0e004e00000000a27f903a02c90a"}))
        self.assertEqual(shop.position, "00a27f903a02c90a")
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000305000000000000"}),
                         ("drop", b"drop-s2c"))
        entry = json.loads(self.drop_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["ground"]["position"], "00a27f903a02c90a")

    def test_drop_without_a_position_still_removes_and_logs(self):
        shop = self.make_shop(slots={1: {"type": 0, "content": 1, "count": 1,
                                         "value8": 1 << 16, "unique": 0, "payload": 0}})
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000305010000000000"}),
                         ("drop", b"drop-s2c"))
        self.assertEqual(shop.slots, {})
        entry = json.loads(self.drop_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["ground_spawn"], "no position")
        self.assertIsNone(entry["ground"])

    def test_drop_empty_slot_is_rejected_without_a_reply(self):
        shop = self.make_shop()
        self.assertIsNone(shop.answer({"logicalHex": "0e00510000000305070000000000"}))
        self.assertEqual(shop.slots, {})
        entry = json.loads(self.drop_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["reason"]), ("drop_rejected", "empty slot"))

    def test_trash_delete_removes_the_requested_count_and_replies_with_the_blob(self):
        # Live frame interactive-20261018-143848 t=19.747: bag slot 0, cmd 5,
        # arg4 0, arg5 1 -> the client deleted one item; the lab mirrors it and
        # re-asserts the container. Nothing lands on the ground.
        item = {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={0: dict(item)}, builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0e005100000003ff00ff01000000"}),
                         ("delete", b"delete-s2c"))
        self.assertEqual(shop.slots[0]["count"], 39)
        options = builder.calls[0]
        self.assertEqual((options["kind"], options["container"]), ("delete", 3))
        self.assertEqual([entry["count"] for entry in options["items"]], [39])
        self.assertNotIn("ground", options)
        self.assertNotIn("cashItems", options)
        event = json.loads(self.delete_log_path.read_text().splitlines()[0])
        self.assertEqual(event["kind"], "delete")
        self.assertEqual((event["removed_count"], event["count_before"], event["count_after"]),
                         (1, 40, 39))
        self.assertEqual((event["removed"], event["cmd"]), (False, 255))
        self.assertEqual(self.drop_log_path.read_text(), "")
        self.assertEqual(self.use_log_path.read_text(), "")

    def test_trash_delete_of_the_whole_stack_removes_the_slot(self):
        # Live frame interactive-20261018-131105 t=23.964: arg5 = 40 = the whole
        # stack, so the slot disappears from the lab map.
        item = {"type": 4, "content": 21, "count": 40, "value8": 40 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={0: dict(item)}, builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0e005100000003ff00ff28000000"}),
                         ("delete", b"delete-s2c"))
        self.assertEqual(shop.slots, {})
        self.assertEqual(builder.calls[0]["items"], [])
        event = json.loads(self.delete_log_path.read_text().splitlines()[0])
        self.assertEqual((event["removed_count"], event["removed"]), (40, True))
        self.assertEqual(event["item"], {"type": 4, "content": 21, "count": 40})

    def test_trash_delete_in_the_cash_container_only_touches_cash(self):
        cash_item = {"type": 4, "content": 619, "count": 3, "value8": 3 << 16,
                     "unique": 0, "payload": 0}
        bag_item = {"type": 4, "content": 1, "count": 1, "value8": 1 << 16,
                    "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={0: dict(bag_item)}, cash_slots={2: dict(cash_item)},
                              builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0e005100000004ff02ff01000000"}),
                         ("delete", b"delete-s2c"))
        self.assertEqual(shop.cash_slots[2]["count"], 2)
        self.assertEqual(shop.slots, {0: bag_item})
        options = builder.calls[0]
        self.assertEqual((options["container"], options["cashItems"][0]["count"]), (4, 2))
        self.assertNotIn("items", options)

    def test_trash_delete_with_a_nonzero_arg4_is_refused(self):
        # cmd 0xff is the trash button only while arg4 is 0xff; any other arg4
        # belongs to a different window operation and must not touch an item.
        item = {"type": 4, "content": 1, "count": 5, "value8": 5 << 16,
                "unique": 0, "payload": 0}
        shop = self.make_shop(slots={0: dict(item)})
        self.assertIsNone(shop.answer({"logicalHex": "0e005100000003ff000101000000"}))
        self.assertEqual(shop.slots, {0: item})
        event = json.loads(self.delete_log_path.read_text().splitlines()[0])
        self.assertEqual((event["kind"], event["reason"]), ("delete_rejected", "arg4 not 0xff"))

    def test_trash_delete_empty_slot_is_rejected(self):
        shop = self.make_shop()
        self.assertIsNone(shop.answer({"logicalHex": "0e005100000003ff07ff00000000"}))
        self.assertEqual(shop.slots, {})
        event = json.loads(self.delete_log_path.read_text().splitlines()[0])
        self.assertEqual((event["kind"], event["reason"]), ("delete_rejected", "empty slot"))

    def test_loot_request_returns_the_dropped_item_to_the_bag(self):
        # C2S 0x54 with body = u16 object id is the client's pickup request
        # (interactive-20261018-143848: "c509" x5, "c609" x1). The reply
        # despawns the picker (0x45) and hands the entry back through the native
        # AddItem path; the container blob re-asserts the lab state.
        item = {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={5: dict(item)}, builder=builder,
                              spawn_body=bytes(40).hex() + "00a27f903a02c90a")
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000305050000000000"}),
                         ("drop", b"drop-s2c"))
        self.assertEqual(shop.ground_items[0]["objectId"], lab.GROUND_ITEM_FIRST_ID)
        self.assertEqual(shop.answer({"logicalHex": "080054000000c509"}),
                         ("loot", b"loot-s2c"))
        self.assertEqual(shop.ground_items, [])
        self.assertEqual([(slot, entry["count"]) for slot, entry in shop.slots.items()], [(0, 40)])
        options = builder.calls[1]
        self.assertEqual((options["kind"], options["objectIds"]), ("loot", [2501]))
        self.assertEqual(options["additems"],
                         [{"groundId": 2501, "slot": 0, "type": 4, "content": 1, "count": 40}])
        self.assertEqual([entry["count"] for entry in options["items"]], [40])
        self.assertNotIn("cashItems", options)
        event = json.loads(self.loot_log_path.read_text().splitlines()[0])
        self.assertEqual(event["kind"], "loot")
        self.assertEqual((event["objectId"], event["container"], event["slot"]), (2501, "bag", 0))
        self.assertEqual(event["item"], {"type": 4, "content": 1, "count": 40})
        self.assertEqual(event["within_radius"], True)

    def test_loot_unknown_id_is_rejected_without_a_reply(self):
        shop = self.make_shop(slots={0: {"type": 4, "content": 1, "count": 1,
                                         "value8": 1 << 16, "unique": 0, "payload": 0}})
        self.assertIsNone(shop.answer({"logicalHex": "080054000000c609"}))
        event = json.loads(self.loot_log_path.read_text().splitlines()[0])
        self.assertEqual((event["kind"], event["objectId"], event["reason"]),
                         ("loot_rejected", 2502, "unknown ground item"))

    def test_a_money_pickup_pays_the_ledger_like_live(self):
        # interactive-20261026-105008: with the 300 M wallet under the sync, the
        # first pickup jumped 0 -> 300 M (clamp) and the next ones stood still.
        # Run 110306 then showed the other half: the re-asserting blob made the
        # tip read "-299,999,996*Gold berkurang" (client value revert). Live
        # keeps ONE wallet: the entry sub3 is baked 0 (sesi referensi t=1.249) and
        # the pickups raise it -- 4, 8, 12, 16. The ledger boots from that
        # seeded gold and every money pickup rebinds the wallet to it.
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={}, builder=builder, gold=0)
        shop.register_ground_item(2501, "b4f03f10fe00bd0a",
                                  {"type": 4, "content": 0, "count": 4}, money=True)
        shop.register_ground_item(2502, "b4fc3b401301be0a",
                                  {"type": 4, "content": 0, "count": 4}, money=True)
        self.assertEqual(shop.answer({"logicalHex": "080054000000c509"}),
                         ("loot", b"loot-s2c"))
        self.assertEqual(shop.answer({"logicalHex": "080054000000c609"}),
                         ("loot", b"loot-s2c"))
        # The wallet follows the ledger instead of staying on the seeded
        # number, so later 0x16 blobs re-assert the same value the 0x51 did.
        self.assertEqual((shop.gold, shop.money_ledger), (8, 8))
        self.assertEqual([(call["gold"], call["money"]) for call in builder.calls],
                         [(4, 4), (8, 4)])
        self.assertEqual(shop.slots, {})
        event = json.loads(self.loot_log_path.read_text().splitlines()[1])
        self.assertEqual((event["container"], event["money"], event["gold"]),
                         ("gold", 4, 8))
        self.assertEqual(event["item"], {"type": 4, "content": 0, "count": 4})

    def test_a_money_ledger_boots_from_the_seeded_wallet(self):
        # Economy fixtures bake a rich storage block; the ledger keeps the same
        # starting number so a money item there is a normal wallet credit too.
        shop = self.make_shop(slots={}, gold=300000000)
        self.assertEqual(shop.money_ledger, 300000000)

    def test_a_money_ledger_clamps_at_the_gold_cap(self):
        shop = self.make_shop(slots={})
        shop.register_ground_item(2501, "b4f03f10fe00bd0a",
                                  {"type": 4, "content": 0,
                                   "count": lab.LAB_MAX_GOLD + 4}, money=True)
        shop.answer({"logicalHex": "080054000000c509"})
        # system_option.xtb Server_OP_LimitGold clamps SetMoney in the client;
        # the ledger keeps the same ceiling.
        self.assertEqual(shop.money_ledger, lab.LAB_MAX_GOLD)

    def test_a_registered_bag_loot_still_uses_the_additem_path(self):
        shop = self.make_shop(slots={}, gold=0)
        self.assertTrue(shop.register_ground_item(2501, "b4f03f10fe00bd0a",
                                                  {"type": 4, "content": 7,
                                                   "count": 1}))
        self.assertEqual(shop.answer({"logicalHex": "080054000000c509"}),
                         ("loot", b"loot-s2c"))
        self.assertEqual(shop.gold, 0)
        self.assertEqual([(slot, entry["content"]) for slot, entry in shop.slots.items()],
                         [(0, 7)])
        # A duplicate id must not shadow the drop path's own entry.
        drop_entry = {"objectId": 2501, "position": "00a27f903a02c90a",
                      "entry": {"type": 4, "content": 1, "count": 40},
                      "cash": False}
        shop.ground_items.append(drop_entry)
        self.assertFalse(shop.register_ground_item(2501, "00", {"type": 4, "content": 0,
                                                                "count": 4}))
        self.assertEqual(shop.ground_items[0], drop_entry)

    def test_loot_with_a_full_bag_leaves_the_item_on_the_ground(self):
        item = {"type": 4, "content": 1, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        full = {slot: dict(item) for slot in range(lab.BAG_ITEM_SLOTS)}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=full, builder=builder,
                              spawn_body=bytes(40).hex() + "00a27f903a02c90a")
        shop.answer({"logicalHex": "0e00510000000305000000000000"})
        # The drop freed one cell; refill it so the pickup runs into a full bag.
        shop.slots = {slot: dict(item) for slot in range(lab.BAG_ITEM_SLOTS)}
        self.assertIsNone(shop.answer({"logicalHex": "080054000000c509"}))
        self.assertEqual(len(shop.ground_items), 1)
        event = json.loads(self.loot_log_path.read_text().splitlines()[0])
        self.assertEqual((event["kind"], event["reason"]), ("loot_rejected", "bag full"))
        self.assertEqual(len(builder.calls), 1)  # only the drop reply

    def test_loot_of_a_cash_item_returns_to_the_cash_container(self):
        item = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={1: dict(item)}, builder=builder,
                              spawn_body=bytes(40).hex() + "00a27f903a02c90a")
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000405010000000000"}),
                         ("drop", b"drop-s2c"))
        self.assertEqual(shop.answer({"logicalHex": "080054000000c509"}),
                         ("loot", b"loot-s2c"))
        # _place_item takes the next free slot, so the pickup returns the
        # identity at the first open cash cell rather than its old slot 1.
        self.assertEqual(shop.cash_slots[0]["count"], 1)
        options = builder.calls[1]
        self.assertEqual(options["cashItems"][0]["slot"], 0)
        self.assertNotIn("items", options)
        event = json.loads(self.loot_log_path.read_text().splitlines()[0])
        self.assertEqual(event["container"], "cash")

    def test_position_reports_046_and_048_are_tracked_like_04e(self):
        # Movement frames carry the same packed position: 0x46 body is the
        # 8-byte value and 0x48 appends a u16 (live capture: "0e0046000000b9
        # 4a3a7051066603" / "100048000000b9563a8055066603c201").
        shop = self.make_shop()
        self.assertIsNone(shop.answer({"logicalHex": "0e0046000000b94a3a7051066603"}))
        self.assertEqual(shop.position, "b94a3a7051066603")
        self.assertIsNone(shop.answer({"logicalHex": "100048000000b9563a8055066603c201"}))
        self.assertEqual(shop.position, "b9563a8055066603")
        self.assertIsNone(shop.answer({"logicalHex": "0e0046000000b94a3a70510666"}))
        self.assertEqual(shop.position, "b9563a8055066603")

    def test_unpack_position_matches_the_documented_layout(self):
        self.assertEqual(lab.unpack_position("00a27f903a02c90a"), (16337, 9129, 5522, 0))
        self.assertEqual(lab.unpack_position("00fc3e9050805a09"), (8062, 1289, 4789, 0))
        self.assertEqual(lab.unpack_position("5aa27f903a02c90a"), (16337, 9129, 5522, 90))
        self.assertIsNone(lab.unpack_position("00"))

    def test_drop_reply_serial_is_the_ground_item_owner_id(self):
        # +0x22 is compared with char+0x66a8 (the client's own character id);
        # the lab sends its player id so the client can mark the item as mine.
        item = {"type": 4, "content": 1, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={0: dict(item)}, builder=builder,
                              spawn_body=bytes(40).hex() + "00a27f903a02c90a")
        shop.answer({"logicalHex": "0e00510000000305000000000000"})
        ground = builder.calls[0]["ground"]
        self.assertEqual(ground["serial"], lab.GROUND_ITEM_OWNER_ID)
        self.assertEqual(lab.GROUND_ITEM_OWNER_ID, lab.LAB_PLAYER_WORLD_ID)

    def test_drop_reply_serial_matches_selected_character_id(self):
        # Owner u32 at body+0x22 must equal the spawn character id or
        # the client never draws the green mine-marker (live-caught
        # 10 Des with character id 2): serial follows character_id,
        # with the lab constant only as the no-select fallback.
        item = {"type": 4, "content": 1, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={0: dict(item)}, builder=builder,
                              spawn_body=bytes(40).hex() + "00a27f903a02c90a")
        shop.character_id = 2
        shop.answer({"logicalHex": "0e00510000000305000000000000"})
        self.assertEqual(builder.calls[0]["ground"]["serial"], 2)

    def test_wear_move_from_the_cash_storage_keeps_the_costume(self):
        # 0x51 container 4 cmd 1: storage -> worn slot. A costume is answered as
        # an equip (item stays, appearance frame); anything else is logged and
        # left alone instead of being consumed.
        costume = {"type": 3, "content": 1268, "count": 1, "value8": 1 << 16,
                   "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(costume)}, builder=builder,
                              equip_info=self.equip_info_stub)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000401020400000000"}),
                         ("equip", b"use-s2c"))
        self.assertEqual(shop.cash_slots[2]["count"], 1)
        potion = {"type": 4, "content": 21, "count": 40, "value8": 40 << 16,
                  "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(potion)}, builder=builder,
                              equip_info=self.equip_info_stub)
        self.assertIsNone(shop.answer({"logicalHex": "0e00510000000401020400000000"}))
        self.assertEqual(shop.cash_slots[2]["count"], 40)
        self.assertEqual(builder.calls, [])
        entry = json.loads(self.move_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["reason"]), ("equip_rejected",
                                                            "no equip identity at the slot"))

    @staticmethod
    def equip_info_stub(item_type, content):
        return {"kind": "costume" if item_type == 3 else None, "name": None, "part_bit": 4}

    def test_cash_container_use_consumes_the_cash_item_only(self):
        # The container-4 click consumes the cash map entry; the bag map is a
        # separate container and is not touched or copied.
        item = {"type": 3, "content": 1131, "count": 1, "value8": 1 << 16,
                "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: dict(item)}, builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0c0050000000040204020000"}), ("use", b"use-s2c"))
        self.assertEqual(shop.slots, {})
        self.assertEqual(shop.cash_slots, {})
        options = builder.calls[0]
        self.assertEqual((options["kind"], options["container"], options["slot"]), ("use", 4, 2))
        self.assertEqual(options["item"], {"type": 3, "content": 1131, "count": 1})
        self.assertIsNone(options["entry"])          # single stack -> zero entry
        self.assertEqual(options["cashItems"], [])
        self.assertNotIn("items", options)
        self.assertNotIn("preCashItems", options)
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["container"], entry["removed"]), ("use", 4, True))

    def test_cash_use_of_a_bag_only_item_is_rejected(self):
        # The client names container 4, but the item exists only in the bag map:
        # no same-index fallback and no pre-state frame. The bag entry stays.
        slots = {2: {"type": 4, "content": 619, "count": 3, "value8": 3 << 16,
                     "unique": 0, "payload": 0}}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots=slots, builder=builder)
        self.assertIsNone(shop.answer({"logicalHex": "0800500000000402"}))
        self.assertEqual(builder.calls, [])
        self.assertEqual(shop.slots[2]["count"], 3)
        self.assertEqual(shop.cash_slots, {})
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["reason"]), ("use_rejected", "empty slot"))

    def test_empty_cash_slot_is_rejected_without_a_reply(self):
        shop = self.make_shop(slots={0: {"type": 4, "content": 1, "count": 40,
                                         "value8": 40 << 16, "unique": 0, "payload": 0}})
        self.assertIsNone(shop.answer({"logicalHex": "0800500000000407"}))
        self.assertEqual(shop.slots[0]["count"], 40)
        self.assertEqual(shop.cash_slots, {})
        self.assertEqual(self.events[-1]["kind"], "use_rejected")
        self.assertEqual(self.events[-1]["reason"], "empty slot")
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["container"], entry["slot"]),
                         ("use_rejected", 4, 7))

    def test_bag_use_only_touches_the_bag_container(self):
        item = {"type": 4, "content": 619, "count": 2, "value8": 2 << 16,
                "unique": 0, "payload": 0}
        cash_item = {"type": 4, "content": 619, "count": 5, "value8": 5 << 16,
                     "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(slots={0: dict(item)}, cash_slots={0: dict(cash_item)},
                              builder=builder)
        self.assertEqual(shop.answer({"logicalHex": "0800500000000300"}), ("use", b"use-s2c"))
        options = builder.calls[0]
        self.assertEqual(options["container"], 3)
        self.assertEqual([entry["count"] for entry in options["items"]], [1])
        self.assertNotIn("cashItems", options)
        self.assertEqual(shop.slots[0]["count"], 1)
        self.assertEqual(shop.cash_slots[0]["count"], 5)

    def test_encoder_failure_after_a_use_keeps_the_stack(self):
        def failing(options):
            raise OSError("worker died")

        slots = {0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                     "unique": 0, "payload": 0}}
        shop = self.make_shop(slots=slots, builder=failing)
        self.assertIsNone(shop.answer({"logicalHex": "0800500000000300"}))
        self.assertEqual(shop.slots[0]["count"], 40)
        self.assertEqual(self.events[-1]["kind"], "use_failed")
        self.assertIn("worker died", self.events[-1]["error"])

    def test_fixture_additems_land_in_the_classified_container_only(self):
        # A fixture that carries a live-style 0x54 subtype-5 AddItem leaves the
        # lab able to answer the click on that slot in exactly one container.
        # Classification is the client's IsCashItem rule: costume row -> cash.
        cash_entry = {"type": 3, "content": 1556, "count": 1, "value8": 1 << 16,
                      "unique": 0, "payload": 0}
        bag_entry = {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                     "unique": 0, "payload": 0}
        occupied = {"type": 4, "content": 1, "count": 1, "value8": 1 << 16,
                    "unique": 0, "payload": 0}
        shop = self.make_shop(
            slots={5: dict(occupied)},
            additems=[{"slot": 2, "entry": dict(cash_entry)},
                      {"slot": 5, "entry": dict(bag_entry)}],
            classify=lambda item_type, content, name, store:
                (lab.CASH, "catalog") if item_type == 3 else (lab.BAG, "itemetc"))
        self.assertEqual(shop.slots, {5: occupied})
        self.assertEqual(shop.cash_slots, {2: cash_entry})
        self.assertEqual([additem["slot"] for additem in shop.additems], [2])
        self.assertEqual(shop.additems[0]["container"], lab.CASH)
        self.assertEqual(shop.additems[0]["container_rule"], "catalog")

    def test_cash_purchase_blob_delivery_goes_to_the_cash_container(self):
        # delivery=blob: the item lands in the cash wrapper's first free index
        # and the reply carries the subtype-4 block; the bag map is untouched.
        item = {"type": 4, "content": 619, "count": 1}
        builder = PurchaseReplyStub()
        shop = self.make_shop(
            slots={0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                       "unique": 0, "payload": 0}},
            resolve_item=lambda row: {"item": dict(item), "name": "CASH_Bag2_etc",
                                      "table": "heva_itemetc.xtb", "fallback": False,
                                      "cash": True, "container": lab.CASH,
                                      "container_rule": "stub", "stack": 1},
            builder=builder, delivery="blob")
        self.assertIsNotNone(shop.answer({"logicalHex": "0f0001000000f0060019000c170000"}))
        self.assertEqual(sorted(shop.cash_slots), [0])
        self.assertEqual(sorted(shop.slots), [0])
        options = builder.calls[0]
        self.assertEqual(options["container"], "cash")
        self.assertEqual(options["slot"], 0)
        self.assertEqual([entry["slot"] for entry in options["cashItems"]], [])
        self.assertNotIn("items", options)
        entry = json.loads(self.log_path.read_text().splitlines()[0])
        self.assertEqual((entry["container"], entry["slot"], entry["cash_item"]), ("cash", 0, True))
        self.assertEqual(entry["container_rule"], "stub")
        self.assertEqual(entry["delivery"], "blob")

    def test_cash_purchase_additem_delivery_uses_the_cash_container_slot(self):
        # delivery=additem: the reply is a single 0x54 subtype-5 frame (built by
        # the worker) and the lab places the item at that slot in the cash map
        # only, so a later container-4 click finds it.
        builder = PurchaseReplyStub()
        shop = self.make_shop(
            slots={0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                       "unique": 0, "payload": 0},
                   1: {"type": 4, "content": 21, "count": 40, "value8": 40 << 16,
                       "unique": 0, "payload": 0}},
            resolve_item=lambda row: {"item": {"type": 3, "content": 1131, "count": 1},
                                      "name": "CASH_Avatar_body_panda_T2",
                                      "table": "heva_costume_id.xtb", "fallback": False,
                                      "cash": True, "container": lab.CASH,
                                      "container_rule": "stub", "stack": 1},
            builder=builder, delivery="additem")
        self.assertIsNotNone(shop.answer({"logicalHex": "0f0001000000f006000c014f4c0000"}))
        options = builder.calls[0]
        self.assertEqual(options["kind"], "additem")
        self.assertEqual(options["slot"], 0)
        self.assertEqual(options["container"], "cash")
        self.assertEqual(sorted(shop.cash_slots), [0])
        self.assertEqual(shop.cash_slots[0]["content"], 1131)
        self.assertEqual(sorted(shop.slots), [0, 1])

    def test_stackable_repeat_purchase_merges_like_additem(self):
        builder = PurchaseReplyStub()
        shop = self.make_shop(
            slots={0: {"type": 4, "content": 1, "count": 40, "value8": 40 << 16,
                       "unique": 0, "payload": 0}},
            resolve_item=lambda row: {"item": {"type": 4, "content": 1, "count": 1},
                                      "name": "cu_HPPotion_Small", "table": "heva_itemetc.xtb",
                                      "fallback": False, "cash": False, "container": lab.BAG,
                                      "container_rule": "stub", "stack": 999},
            builder=builder)
        self.assertIsNotNone(shop.answer({"logicalHex": "0f0001000000f006007c01b5180000"}))
        self.assertEqual(sorted(shop.slots), [0])
        self.assertEqual(shop.slots[0]["count"], 41)
        options = builder.calls[0]
        self.assertEqual(options["slot"], 0)
        self.assertEqual(options["item"]["count"], 1)
        entry = json.loads(self.log_path.read_text().splitlines()[0])
        self.assertTrue(entry["merged"])
        self.assertEqual(entry["slot"], 0)

    def test_full_cash_container_rejects_without_a_reply(self):
        slots = {slot: {"type": 4, "content": 1, "count": 1, "value8": 1 << 16,
                        "unique": 0, "payload": 0} for slot in range(lab.BAG_ITEM_SLOTS)}
        cash_slots = {slot: {"type": 3, "content": 1131, "count": 1, "value8": 1 << 16,
                             "unique": 0, "payload": 0} for slot in range(lab.CASH_ITEM_SLOTS)}
        shop = self.make_shop(
            slots=slots, cash_slots=cash_slots,
            resolve_item=lambda row: {"item": {"type": 3, "content": 1131, "count": 1},
                                      "name": "CASH_Avatar_body_panda_T2",
                                      "table": "heva_costume_id.xtb", "fallback": False,
                                      "cash": True, "container": lab.CASH,
                                      "container_rule": "stub", "stack": 1},
            delivery="blob")
        self.assertIsNone(shop.answer({"logicalHex": "0f0001000000f006000c014f4c0000"}))
        self.assertEqual(self.events[-1]["reason"], "cash full")
        self.assertEqual(shop.cash, 300000000)

    def test_non_purchase_frames_are_left_to_the_transcript(self):
        shop = self.make_shop()
        self.assertIsNone(shop.answer({"logicalHex": "0c000c0000000001000000"}))
        self.assertEqual(self.events, [])
        self.assertEqual(self.log_path.read_text(), "")

    def test_encoder_failure_keeps_state_and_is_logged(self):
        def failing(options):
            raise OSError("worker died")

        shop = self.make_shop(builder=failing)
        self.assertIsNone(shop.answer({"logicalHex": "0f0001000000f006007c01b5180000"}))
        self.assertEqual(shop.cash, 300000000)
        self.assertEqual(shop.slots, {})
        self.assertEqual(self.events[-1]["kind"], "purchase_failed")
        self.assertIn("worker died", self.events[-1]["error"])


@unittest.skipUnless(STORE_PRESENT, "extracted tables not present")
class GambleTableTest(unittest.TestCase):
    """heva_gamble_id.xtb blocks: the inclusive 겜블ID시작..겜블ID끝 reward range."""

    def test_hair_box_block_is_inclusive_and_totals_100000(self):
        catalog = lab.ShopCatalog(TABLES)
        block = catalog.gamble_block(4, 560)   # CASH_RandomBox_Hair
        self.assertIsNotNone(block)
        self.assertEqual((block["start"], block["end"]),
                         ("RandomBox_Hair_01", "RandomBox_Hair_End"))
        self.assertEqual(len(block["rewards"]), 86)
        self.assertEqual(block["weight_total"], lab.GAMBLE_TOTAL_WEIGHT)
        self.assertEqual(block["rewards"][0],
                         {"name": "CASH_Avatar_hair_Type_A_01", "count": 1, "weight": 1200})
        self.assertEqual(block["rewards"][-1],
                         {"name": "CASH_Avatar_helmet_Empty", "count": 1, "weight": 800})

    def test_non_box_identities_have_no_block(self):
        catalog = lab.ShopCatalog(TABLES)
        for item_type, content in ((4, 1), (4, 21), (4, 619), (3, 1268), (0, 1)):
            with self.subTest(item_type=item_type, content=content):
                self.assertIsNone(catalog.gamble_block(item_type, content))

    def test_reward_names_resolve_through_the_item_tables(self):
        catalog = lab.ShopCatalog(TABLES)
        self.assertEqual(catalog.find_item_by_name("CASH_Avatar_hair_Type_A_01"), (3, 505))
        self.assertEqual(catalog.find_item_by_name("CASH_Bag2_etc"), (4, 619))
        self.assertIsNone(catalog.find_item_by_name("CASH_Avatar_hair_Type_A_07"))
        self.assertIsNone(catalog.find_item_by_name(""))

    def test_roll_gamble_walks_the_weight_ranges(self):
        block = {"rewards": [{"name": "a", "count": 1, "weight": 2},
                             {"name": "b", "count": 1, "weight": 3}], "weight_total": 5}

        class Fixed:
            def __init__(self, value):
                self.value = value

            def randrange(self, total):
                self.seen = total
                return self.value

        for roll, expected in ((0, "a"), (1, "a"), (2, "b"), (4, "b")):
            chosen = lab.roll_gamble(block, Fixed(roll))
            self.assertEqual((chosen[0], chosen[1]["name"]), (roll, expected))
        rng = Fixed(0)
        lab.roll_gamble(block, rng)
        self.assertEqual(rng.seen, 5)


@unittest.skipUnless(STORE_PRESENT, "extracted tables not present")
class RandomBoxTest(unittest.TestCase):
    """A used random box consumes one and grants the rolled reward natively."""

    class FixedRandom:
        def __init__(self, value):
            self.value = value

        def randrange(self, total):
            return self.value % max(total, 1)

    def make_shop(self, cash_slots, bag_page=None, gamble=None, resolve_name=None,
                  classify=None, random_source=None, builder=None):
        state = {"cash": 300000000, "gold": 300000000, "cash_known": True,
                 "headers": [{"type": 4, "content": 131, "count": 0, "value8": 0x40000,
                              "unique": 0, "payload": 0}],
                 "slots": {},
                 "cash_slots": {slot: dict(entry) for slot, entry in cash_slots.items()},
                 "additems": []}
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.use_log_path = Path(directory.name) / "uses.jsonl"
        self.move_log_path = Path(directory.name) / "moves.jsonl"
        self.events = []
        shop = lab.QashShop(state, lambda row: {"item": dict(lab.FALLBACK_ITEM), "name": "stub",
                                                "table": None, "fallback": True, "reason": "stub",
                                                "cash": True, "container": lab.CASH,
                                                "container_rule": "stub", "stack": 1},
                            builder or PurchaseReplyStub(), self.events.append,
                            Path(directory.name) / "purchases.jsonl", delivery="additem",
                            bag_page=bag_page, gamble=gamble, resolve_name=resolve_name,
                            classify=classify, random_source=random_source)
        self.addCleanup(shop.purchase_log.close)
        self.addCleanup(shop.use_log.close)
        self.addCleanup(shop.move_log.close)
        self.addCleanup(shop.drop_log.close)
        return shop

    @staticmethod
    def hair_block():
        return {"start": "RandomBox_Hair_01", "end": "RandomBox_Hair_End",
                "rewards": [{"name": "CASH_Avatar_hair_Type_A_01", "count": 1, "weight": 1200},
                            {"name": "CASH_Avatar_helmet_Empty", "count": 1, "weight": 800}],
                "weight_total": 2000}

    def test_box_use_consumes_one_and_grants_the_rolled_reward(self):
        box = {"type": 4, "content": 560, "count": 2, "value8": 2 << 16,
               "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: box}, builder=builder,
                              gamble=lambda item_type, content: self.hair_block()
                              if content == 560 else None,
                              resolve_name=lambda name: {"CASH_Avatar_hair_Type_A_01": (3, 505),
                                                         "CASH_Avatar_helmet_Empty": None}.get(name),
                              classify=lambda item_type, content, name, store: (lab.CASH, "catalog"),
                              random_source=self.FixedRandom(0))
        self.assertEqual(shop.answer({"logicalHex": "0800500000000402"}), ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots[2]["count"], 1)     # stack decremented, not gone
        self.assertEqual(shop.slots, {})                     # no bag copy
        options = builder.calls[0]
        self.assertEqual(options["rewards"],
                         [{"type": 3, "content": 505, "count": 1, "slot": 0, "merged": False,
                           "container": lab.CASH, "container_rule": "catalog"}])
        # the cash reward is mirrored into the cash map at the reward slot
        self.assertEqual(shop.cash_slots[0], {"type": 3, "content": 505, "count": 1,
                                              "value8": 1 << 16, "unique": 0, "payload": 0})
        self.assertEqual([entry["slot"] for entry in options["cashItems"]], [0, 2])
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["kind"], "random_box")
        self.assertEqual(entry["box"], "RandomBox_Hair_01")
        self.assertEqual((entry["roll"], entry["weight_total"]), (0, 2000))
        self.assertEqual(entry["reward"]["name"], "CASH_Avatar_hair_Type_A_01")
        self.assertEqual(entry["reward"]["type"], 3)
        self.assertTrue(entry["granted"])
        self.assertNotIn("reward_unresolved", entry)

    def test_box_reward_is_placed_in_the_bag_when_classified_normal(self):
        box = {"type": 4, "content": 560, "count": 1, "value8": 1 << 16,
               "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: box}, builder=builder,
                              gamble=lambda item_type, content: self.hair_block(),
                              resolve_name=lambda name: (4, 1),
                              classify=lambda item_type, content, name, store: (lab.BAG, "itemetc"),
                              random_source=self.FixedRandom(0))
        self.assertEqual(shop.answer({"logicalHex": "0e0051000000040e020000000000"}),
                         ("use", b"use-s2c"))
        options = builder.calls[0]
        self.assertEqual(options["rewards"][0]["container"], lab.BAG)
        self.assertEqual(options["rewards"][0]["slot"], 0)     # first free bag slot
        # the reward travels through its own AddItem frame, so the cash box use
        # only carries the cash blob; the bag map still receives the reward
        self.assertEqual(options["cashItems"], [])
        self.assertNotIn("items", options)
        self.assertEqual(shop.slots[0]["content"], 1)
        self.assertEqual(shop.cash_slots, {})

    def test_box_reward_that_does_not_resolve_is_logged_and_not_granted(self):
        box = {"type": 4, "content": 560, "count": 1, "value8": 1 << 16,
               "unique": 0, "payload": 0}
        builder = PurchaseReplyStub()
        shop = self.make_shop(cash_slots={2: box}, builder=builder,
                              gamble=lambda item_type, content: self.hair_block(),
                              resolve_name=lambda name: None,
                              random_source=self.FixedRandom(1200))
        self.assertEqual(shop.answer({"logicalHex": "0800500000000402"}), ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots, {})
        self.assertNotIn("rewards", builder.calls[0])
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["reward"]["name"], "CASH_Avatar_helmet_Empty")
        self.assertFalse(entry["granted"])
        self.assertTrue(entry["reward_unresolved"])

    def test_box_burst_rolls_once(self):
        box = {"type": 4, "content": 560, "count": 1, "value8": 1 << 16,
               "unique": 0, "payload": 0}
        shop = self.make_shop(cash_slots={2: box},
                              gamble=lambda item_type, content: self.hair_block(),
                              resolve_name=lambda name: (3, 505),
                              classify=lambda item_type, content, name, store: (lab.CASH, "catalog"),
                              random_source=self.FixedRandom(0))
        frames = ["0e0051000000040e02%02d00000000" % arg4 for arg4 in (0, 1, 2)]
        for frame in frames:
            self.assertEqual(shop.answer({"logicalHex": frame}), ("use", b"use-s2c"))
        kinds = [json.loads(line)["kind"] for line in self.use_log_path.read_text().splitlines()]
        self.assertEqual(kinds, ["random_box", "use_deduplicated", "use_deduplicated"])
        self.assertEqual(shop.cash_slots, {0: {"type": 3, "content": 505, "count": 1,
                                               "value8": 1 << 16, "unique": 0, "payload": 0}})
        self.assertEqual(shop.slots, {})


@unittest.skipUnless(STORE_PRESENT, "extracted tables not present")
class RealCatalogIntegrationTest(unittest.TestCase):
    def test_captured_purchase_places_the_resolved_item_in_the_next_slot(self):
        steps = json.loads((FIXTURES / "world-pirke-npc.json").read_text())
        state = lab.initial_shopping_state(steps)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        shop = lab.QashShop(state, lab.ShopCatalog(TABLES).resolve, PurchaseReplyStub(),
                            lambda event: None, Path(directory.name) / "purchases.jsonl")
        self.addCleanup(shop.purchase_log.close)
        self.addCleanup(shop.use_log.close)
        self.addCleanup(shop.move_log.close)
        self.addCleanup(shop.drop_log.close)
        self.assertEqual(sorted(shop.slots), [0, 1, 2])
        self.assertIsNotNone(shop.answer({"logicalHex": "0f0001000000f006007c01b5180000"}))
        self.assertEqual(shop.cash, 300000000 - 6325)
        # The live bag rows (two potions and the return scroll) keep their
        # slots; the purchase lands in the first free one.
        self.assertEqual({key: shop.slots[key]["content"] for key in (0, 1, 2)},
                         {0: 8, 1: 28, 2: 92})
        self.assertNotIn(4, shop.slots)
        # The purchase follows the authoritative container: the costume lands
        # in the cash map only and the log carries container/rule.
        self.assertEqual(sorted(shop.cash_slots), [0])
        self.assertEqual(shop.cash_slots[0]["type"], 3)
        entry = json.loads((Path(directory.name) / "purchases.jsonl").read_text().splitlines()[0])
        self.assertEqual((entry["cash_item"], entry["container"], entry["container_rule"]),
                         (True, "cash", "catalog"))

    def test_captured_bag_page_burst_adds_one_page_through_the_real_catalog(self):
        # The exact burst of interactive-20261018-014149 t=90.98 (CASH_Bag2_etc
        # at cash slot 2, cmd 2, arg4 1..4) against the real table: page 1 must
        # become (4, 619) with the itemetc capacity 20, and only one item may be
        # consumed even though the identity is a single stack.
        steps = json.loads((FIXTURES / "world-pirke-npc.json").read_text())
        state = lab.initial_shopping_state(steps)
        state["cash_slots"] = {2: {"type": 4, "content": 619, "count": 1, "value8": 1 << 16,
                                   "unique": 0, "payload": 0}}
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        catalog = lab.ShopCatalog(TABLES)
        shop = lab.QashShop(state, catalog.resolve, PurchaseReplyStub(),
                            lambda event: None, Path(directory.name) / "purchases.jsonl",
                            bag_page=catalog.bag_page_slots)
        self.addCleanup(shop.purchase_log.close)
        self.addCleanup(shop.use_log.close)
        self.addCleanup(shop.move_log.close)
        self.addCleanup(shop.drop_log.close)
        bursts = ["0e00510000000402020100000000", "0e00510000000402020200000000",
                  "0e00510000000402020300000000", "0e00510000000402020400000000"]
        for frame in bursts:
            self.assertEqual(shop.answer({"logicalHex": frame}), ("use", b"use-s2c"))
        self.assertEqual(shop.cash_slots, {})
        self.assertEqual([header["content"] for header in shop.headers], [131, 619])
        self.assertEqual(shop.headers[1]["value8"], lab.BAG_PAGE_HEADER_VALUE8)
        kinds = [json.loads(line)["kind"] for line in
                 (Path(directory.name) / "uses.jsonl").read_text().splitlines()]
        self.assertEqual(kinds, ["bag_page", "use_deduplicated", "use_deduplicated",
                                 "use_deduplicated"])


class CostumePetEquipTest(unittest.TestCase):
    """Costume/pet uses are equips: the item stays, the client is told.

    Bug fixed 18 Oct 2026: the lab consumed the type-3 costume (run
    interactive-20261018-014149) and the pet item, so a paid item vanished
    without being worn or summoned. The reply now echoes the slot's current
    entry (the client's container write keeps the item) and a costume also
    carries the 0x10 appearance frame (char-info handler 0x4df197 body[4] ->
    setter 0x47af28 -> char+0x63bc).
    """

    COSTUME = {"type": 3, "content": 1268, "count": 1, "value8": 1 << 16,
               "unique": 0, "payload": 0}
    PET = {"type": 4, "content": 714, "count": 1, "value8": 1 << 16,
           "unique": 0, "payload": 0}
    SPAWN_BODY = "01000000000000000000"

    @staticmethod
    def stub_equip_info(item_type, content):
        if (item_type, content) == (3, 1268):
            return {"kind": "costume", "name": "Avatar_helmet_Diver_T2", "part_bit": 4}
        if (item_type, content) == (4, 714):
            return {"kind": "pet", "name": "ETC_Event_ItemAutoPet_Kai02_r", "part_bit": None}
        return {"kind": None, "name": None, "part_bit": None}

    def make_shop(self, builder):
        # Direct constructor use: the QashShopTest helper belongs to the other
        # test case; this keeps the equip tests independent of it.
        state = {"cash": 300000000, "gold": 300000000, "cash_known": True,
                 "headers": [], "slots": {}, "cash_slots": {}, "additems": [],
                 "spawn_body": self.SPAWN_BODY}
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.use_log_path = Path(directory.name) / "uses.jsonl"
        self.move_log_path = Path(directory.name) / "moves.jsonl"
        self.events = []
        shop = lab.QashShop(state,
                            lambda row: {"item": dict(lab.FALLBACK_ITEM)},
                            builder, self.events.append,
                            Path(directory.name) / "purchases.jsonl",
                            equip_info=self.stub_equip_info, appearance_updates=True)
        self.addCleanup(shop.purchase_log.close)
        self.addCleanup(shop.use_log.close)
        self.addCleanup(shop.move_log.close)
        self.addCleanup(shop.drop_log.close)
        return shop

    def test_costume_operation_keeps_the_item_and_sends_the_appearance_byte(self):
        # The Spesial window's "wear this avatar" op is 0x51 container 4 cmd 1
        # (0x4a905b from >= 12, to < 12 -> the writer's 0x4f1105 branch only lets
        # costume rows through). The lab keeps the item and answers the equip.
        builder = PurchaseReplyStub()
        shop = self.make_shop(builder)
        shop.cash_slots[2] = dict(self.COSTUME)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000401020400000000"}),
                         ("equip", b"use-s2c"))
        self.assertEqual(shop.cash_slots[2]["count"], 1)   # not consumed
        self.assertEqual(shop.slots, {})                   # no bag copy
        options = builder.calls[0]
        self.assertEqual((options["kind"], options["container"], options["slot"]),
                         ("equip", 4, 2))
        # The effect frame echoes the slot's current entry, so the client's
        # container write keeps it instead of clearing the slot.
        self.assertEqual(options["entry"], self.COSTUME)
        self.assertEqual(options["item"], {"type": 3, "content": 1268, "count": 1})
        self.assertEqual(options["appearance"], 4)
        self.assertEqual(options["spawnBodyHex"], self.SPAWN_BODY)
        self.assertEqual(shop.worn[(4, 2)]["kind"], "costume")
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["kind"], "equip")
        self.assertEqual((entry["equip_kind"], entry["worn"]), ("costume", True))
        self.assertEqual((entry["opcode"], entry["cmd"], entry["arg4"]), (0x51, 1, 4))
        self.assertEqual(entry["appearance"], 4)

    def test_extended_050_costume_request_is_also_an_equip(self):
        # interactive-20261018-014149 t=128.916: the diver helmet arrived as the
        # 12-byte 0x50 form "0c0050000000040204020000" (sender 0x4edfe7), not as
        # 0x51. Before the fix the lab consumed it (count 1 -> 0, removed).
        builder = PurchaseReplyStub()
        shop = self.make_shop(builder)
        shop.cash_slots[2] = dict(self.COSTUME)
        self.assertEqual(shop.answer({"logicalHex": "0c0050000000040204020000"}),
                         ("equip", b"use-s2c"))
        self.assertEqual(shop.cash_slots[2]["count"], 1)
        self.assertEqual(builder.calls[0]["appearance"], 4)
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual(entry["kind"], "equip")
        self.assertNotIn("opcode", entry)

    def test_pet_operation_keeps_the_item_without_an_appearance_frame(self):
        # interactive-20261018-014149 t=66.49: ETC_Event_ItemAutoPet_Kai02_r at
        # cash slot 2 used via 0x51 cmd 14. The S2C 0x50 tail use-type 0x226
        # branch (0x4e27cb -> 0x47a3a5) creates the pet object client-side; the
        # lab only has to keep the item and echo the entry.
        builder = PurchaseReplyStub()
        shop = self.make_shop(builder)
        shop.cash_slots[2] = dict(self.PET)
        self.assertEqual(shop.answer({"logicalHex": "0e0051000000040e020000000000"}),
                         ("equip", b"use-s2c"))
        self.assertEqual(shop.cash_slots[2]["count"], 1)
        options = builder.calls[0]
        self.assertNotIn("appearance", options)
        self.assertEqual(options["entry"], self.PET)
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["equip_kind"], entry["cmd"]),
                         ("equip", "pet", 14))

    def test_appearance_can_be_disabled_but_the_item_still_stays(self):
        builder = PurchaseReplyStub()
        shop = self.make_shop(builder)
        shop.appearance_updates = False
        shop.cash_slots[2] = dict(self.COSTUME)
        self.assertEqual(shop.answer({"logicalHex": "0e00510000000401020400000000"}),
                         ("equip", b"use-s2c"))
        self.assertEqual(shop.cash_slots[2]["count"], 1)
        self.assertNotIn("appearance", builder.calls[0])
        entry = json.loads(self.use_log_path.read_text().splitlines()[0])
        self.assertEqual((entry["kind"], entry["appearance"]), ("equip", None))
        self.assertEqual(entry["appearance_skipped"], "disabled")

    def test_costume_part_bits_follow_the_name_keywords(self):
        samples = {"CASH_Avatar_helmet_Cowboy_indi_T2": 4,
                   "AVATAR_TOP_DIVERM_T2": 8,
                   "CASH_AVATAR_BODY_PANDA_T2": 8,
                   "AVATAR_PANT_DIVERM_T2": 16,
                   "CASH_AVATAR_HAND_PANDA_T2": 32,
                   "CASH_AVATAR_SHOES_PANDA_T2": 64,
                   "CASH_AVATAR_BACK_FAIRYWING": 128,
                   "Mystery_Costume": lab.DEFAULT_COSTUME_PART_BIT}
        for name, bit in samples.items():
            with self.subTest(name=name):
                self.assertEqual(lab.costume_part_bit(name), bit)

    @unittest.skipUnless(STORE_PRESENT, "var/work/tables not extracted on this clone")
    def test_real_catalog_classifies_costumes_and_pets_by_table(self):
        catalog = lab.ShopCatalog(TABLES)
        self.assertEqual(catalog.equip_info(3, 1268)["kind"], "costume")   # Diver T2
        self.assertEqual(catalog.equip_info(3, 1131)["kind"], "costume")   # panda body
        self.assertEqual(catalog.equip_info(3, 1268)["part_bit"], 4)
        self.assertEqual(catalog.equip_info(3, 1131)["part_bit"], 8)
        self.assertEqual(catalog.equip_info(4, 714)["kind"], "pet")
        self.assertEqual(catalog.equip_info(4, 619)["kind"], None)         # CASH_Bag2_etc
        self.assertEqual(catalog.equip_info(4, 1)["kind"], None)           # HP potion

    @unittest.skipUnless(STORE_PRESENT, "var/work/tables not extracted on this clone")
    def test_real_catalog_stack_limit_reads_the_item_table_column(self):
        # Only heva_itemetc (type 4) carries 중첩 갯수; potions report their real
        # cap (999) and costume/equipment rows stay None so a move falls back to
        # a swap instead of inventing a merge. Unknown identities return None too.
        catalog = lab.ShopCatalog(TABLES)
        self.assertEqual(catalog.stack_limit(4, 1), 999)
        self.assertEqual(catalog.stack_limit(4, 21), 999)
        self.assertIsNone(catalog.stack_limit(3, 1268))
        self.assertIsNone(catalog.stack_limit(0, 1))
        self.assertIsNone(catalog.stack_limit(9, 0))
        self.assertIsNone(catalog.stack_limit(4, 99999))


if __name__ == "__main__":
    unittest.main()
