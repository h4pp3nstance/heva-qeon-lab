"""Warp items (heva_itemetc 아이템타입 514): catalog rows and the use path.

The Qeon tutorial skip scroll is heva_itemetc row 92 ``tp_Chico_Beach03`` ->
zone ``Chico_Beach03``. The recorded live session
``captures/sesi-referensi`` shows the SKIP click as C2S 0x50
(container 3 slot 2) answered by the S2C 0x50 effect and then a fresh S2C 0x15
zone entry for mapId 4 whose packed position lands on the destination zone's
``Chico_Beach03_S`` marker (7467, 1740, 25944). These tests pin the table
lookup, the scene catalog entry and the reply ordering without a socket or the
game client.
"""

from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
import interactive_server as lab  # noqa: E402

TABLES = lab.TABLES
CATALOG = Path(__file__).resolve().parents[1] / "data" / "catalog"
TABLES_PRESENT = (TABLES / "heva_itemetc.xtb").is_file()

SKIP_ITEM = {"type": 4, "content": 92}          # tp_Chico_Beach03
POTION_ITEM = {"type": 4, "content": 5}         # HP potion, not a warp item


@unittest.skipUnless(TABLES_PRESENT, "extracted tables not present")
class WarpItemCatalogTest(unittest.TestCase):
    def setUp(self):
        self.catalog = lab.ShopCatalog(TABLES)

    def test_tutorial_skip_row_names_the_chico_beach03_zone(self):
        # Row 92: 귀환스크롤_괴조의 둥지(튜토리얼스킵), type 514, 워프할 존 ID.
        target = self.catalog.warp_item(SKIP_ITEM["type"], SKIP_ITEM["content"])
        self.assertEqual(target, {"zone": "Chico_Beach03", "itemId": "tp_Chico_Beach03",
                                  "effect": "CHA_TELEPORT"})

    def test_kr_skip_row_is_reported_but_targets_another_zone(self):
        # Row 90 tp_T_Chico -> T_Chico is the KR tutorial skip; it is not part of
        # this client's init set, so the catalog reporting it is not a licence to
        # use it. The lab always grants row 92 (the recorded Qeon behaviour).
        self.assertEqual(self.catalog.warp_item(4, 90),
                         {"zone": "T_Chico", "itemId": "tp_T_Chico",
                          "effect": "CHA_TELEPORT"})

    def test_dynamic_and_plain_items_are_not_warp_items(self):
        self.assertIsNone(self.catalog.warp_item(4, 91))   # tp_Return: no fixed zone
        self.assertIsNone(self.catalog.warp_item(*POTION_ITEM.values()))
        self.assertIsNone(self.catalog.warp_item(3, 1))    # not heva_itemetc
        self.assertIsNone(self.catalog.warp_item(4, 99999))  # out of range


class SceneCatalogTest(unittest.TestCase):
    def test_chico_beach03_scene_uses_the_captured_start_marker(self):
        scenes = json.loads((CATALOG / "scenes.json").read_text())
        scene = scenes["chico-beach03"]
        self.assertEqual(scene["mapId"], 4)
        self.assertEqual(scene["zone"], "Chico_Beach03")
        self.assertEqual(scene["position"], {"x": 7467, "y": 1740, "z": 25944,
                                             "heading": 0})
        self.assertEqual(scene["source"]["marker"], "Chico_Beach03_S")
        self.assertEqual(scene["source"]["markerPosition"], [7467.40, 1740.31, 25944.38])
        spawns = json.loads((CATALOG / scene["spawnCatalog"]).read_text())
        self.assertEqual(spawns["source"]["zone"], "Chico_Beach03")
        self.assertEqual(spawns["source"]["zoneRow"], 4)
        self.assertTrue(spawns["npcs"] or spawns["mobs"] or spawns["devices"])


class WarpItemStub:
    """Records build requests and answers each reply kind with a marker."""

    def __init__(self, fail_entry=False):
        self.calls = []
        self.fail_entry = fail_entry

    def __call__(self, options):
        self.calls.append(options)
        if options.get("kind") == "entry":
            if self.fail_entry:
                raise RuntimeError("entry worker rejected the request")
            return {"wire": b"entry-s2c", "scene": "chico-beach03", "mapId": 4,
                    "frames": 322, "devices": 7, "npcs": 92, "mobs": 217}
        return {"wire": b"use-s2c"}


class WarpItemUseTest(unittest.TestCase):
    def make_shop(self, slots, warp_item, builder, cash_slots=None):
        state = {"cash": 300000000, "gold": 300000000, "cash_known": True,
                 "headers": [{"type": 4, "content": 131, "count": 0, "value8": 0x40000,
                              "unique": 0, "payload": 0}],
                 "slots": slots,
                 "cash_slots": cash_slots or {},
                 "additems": [],
                 "mall_ready": True}
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.events = []
        shop = lab.QashShop(state,
                            lambda row: {"item": dict(lab.FALLBACK_ITEM), "name": "stub",
                                         "table": None, "fallback": True, "reason": "stub",
                                         "cash": False, "container": lab.BAG,
                                         "container_rule": "stub", "stack": 1},
                            builder, self.events.append,
                            Path(directory.name) / "purchases.jsonl",
                            warp_item=warp_item)
        for name in ("purchase_log", "use_log", "move_log", "drop_log", "delete_log",
                     "loot_log"):
            log = getattr(shop, name, None)
            if log is not None:
                self.addCleanup(log.close)
        return shop

    @staticmethod
    def skip_catalog(item_type, content):
        if (item_type, content) == (4, 92):
            return {"zone": "Chico_Beach03", "itemId": "tp_Chico_Beach03",
                    "effect": "CHA_TELEPORT"}
        return None

    def test_using_the_skip_scroll_appends_the_zone_entry(self):
        slots = {2: {"type": 4, "content": 92, "count": 1, "value8": 1 << 16,
                     "unique": 0, "payload": 0}}
        builder = WarpItemStub()
        shop = self.make_shop(slots, self.skip_catalog, builder)
        reply = shop.answer_use({"container": lab.USE_CONTAINER_BAG, "slot": 2})
        # The use effect and the zone entry travel in one answered frame blob,
        # the same order the recorded server used (0x50 at t=10.038, 0x15 at 10.052).
        self.assertEqual(reply, ("use", b"use-s2c" + b"entry-s2c"))
        self.assertEqual(shop.slots, {})  # the scroll is consumed
        self.assertEqual([call["kind"] for call in builder.calls], ["use", "entry"])
        entry_request = builder.calls[1]
        self.assertEqual(entry_request["zone"], "Chico_Beach03")
        self.assertEqual(entry_request["gold"], 300000000)
        self.assertEqual(entry_request["cash"], 300000000)
        self.assertEqual(entry_request["items"], [])  # post-use bag, scroll gone
        self.assertEqual(len(entry_request["headers"]), 1)
        warp_events = [event for event in self.events if event["kind"] == "warp_item"]
        self.assertEqual(len(warp_events), 1)
        event = warp_events[0]
        self.assertEqual((event["zone"], event["scene"], event["map_id"]),
                         ("Chico_Beach03", "chico-beach03", 4))
        self.assertEqual(event["item"]["id"], "tp_Chico_Beach03")
        self.assertEqual((event["frames"], event["devices"], event["npcs"], event["mobs"]),
                         (322, 7, 92, 217))
        use_events = [event for event in self.events if event["kind"] == "use"]
        self.assertEqual(use_events[0]["reply_bytes"], len(b"use-s2c" + b"entry-s2c"))

    def test_plain_items_do_not_build_a_zone_entry(self):
        slots = {0: {"type": 4, "content": 5, "count": 30, "value8": 30 << 16,
                     "unique": 0, "payload": 0}}
        builder = WarpItemStub()
        shop = self.make_shop(slots, self.skip_catalog, builder)
        reply = shop.answer_use({"container": lab.USE_CONTAINER_BAG, "slot": 0})
        self.assertEqual(reply, ("use", b"use-s2c"))
        self.assertEqual([call["kind"] for call in builder.calls], ["use"])
        self.assertEqual(shop.slots[0]["count"], 29)
        self.assertEqual([event["kind"] for event in self.events], ["use"])

    def test_failed_entry_keeps_the_use_reply_and_logs_it(self):
        slots = {2: {"type": 4, "content": 92, "count": 1, "value8": 1 << 16,
                     "unique": 0, "payload": 0}}
        builder = WarpItemStub(fail_entry=True)
        shop = self.make_shop(slots, self.skip_catalog, builder)
        reply = shop.answer_use({"container": lab.USE_CONTAINER_BAG, "slot": 2})
        self.assertEqual(reply, ("use", b"use-s2c"))
        self.assertEqual(shop.slots, {})  # the use itself still consumed the scroll
        failures = [event for event in self.events if event["kind"] == "warp_item_failed"]
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["zone"], "Chico_Beach03")
        self.assertIn("entry worker rejected", failures[0]["error"])


if __name__ == "__main__":
    unittest.main()
