"""Item container classification (Umum/bag vs Spesial/cash) tests.

Two sources are pinned here: the live catalog dump
(``qeon/catalog/item-catalog.json``, probe ``item-catalog-01``) and the ordered
offline rules used when the catalog has no row for an identity (injected
``heva_itemetc`` ``아이템타입`` map, reserved/quest block, equipment tables,
qash store, name prefix). No client and no extracted ``.xtb`` tables are needed;
the catalog cases skip when the dump is absent from this clone.
"""

from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.common.item_container import BAG, CASH, ItemContainers  # noqa: E402

ROOT = Path(__file__).resolve().parents[1] / "data"
CATALOG = ROOT / "catalog" / "item-catalog.json"
STORE_CATALOG = ROOT / "catalog" / "cash-shop-catalog.json"
CATALOG_PRESENT = CATALOG.is_file() and STORE_CATALOG.is_file()
MISSING_CATALOG = ROOT / "catalog" / "does-not-exist-item-catalog.json"


class EmptyCatalogRulesTest(unittest.TestCase):
    """Offline fallback rules, pinned with an empty live catalog."""

    @staticmethod
    def containers(itemetc=None) -> ItemContainers:
        instance = ItemContainers(catalog_path=MISSING_CATALOG,
                                  store_catalog_path=MISSING_CATALOG)
        instance.attach_itemetc_types(itemetc or {})
        return instance

    def test_costume_table_is_always_cash(self):
        self.assertEqual(self.containers().classify(3, 1131), (CASH, "costume"))

    def test_itemetc_type_column_decides_type_4(self):
        containers = self.containers({1: 511, 619: 1524})
        self.assertEqual(containers.classify(4, 1), (BAG, "itemetc"))
        self.assertEqual(containers.classify(4, 619), (CASH, "itemetc"))
        # The injected map is keyed by content; string input is coerced.
        self.assertEqual(containers.classify("4", "619"), (CASH, "itemetc"))

    def test_itemetc_threshold_boundary_is_1000(self):
        containers = self.containers({1: 999, 2: 1000})
        self.assertEqual(containers.classify(4, 1), (BAG, "itemetc"))
        self.assertEqual(containers.classify(4, 2), (CASH, "itemetc"))

    def test_reserved_and_quest_content_blocks_are_bag(self):
        containers = self.containers()
        self.assertEqual(containers.classify(4, 3311), (BAG, "quest-block"))
        self.assertEqual(containers.classify(4, 4001), (BAG, "quest-block"))
        # Below the quest block an unknown content index is only a guardrail.
        self.assertEqual(containers.classify(4, 3310), (BAG, "default"))

    def test_equipment_tables_are_bag(self):
        containers = self.containers()
        for item_type in (0, 1, 2, 5):
            with self.subTest(item_type=item_type):
                self.assertEqual(containers.classify(item_type, 5), (BAG, "equipment"))

    def test_store_names_without_a_table_row_are_cash(self):
        containers = self.containers()
        self.assertEqual(containers.classify(-1, -1, "Cash_Itemautopet_ANGEL", True),
                         (CASH, "store"))
        self.assertEqual(containers.classify(-1, -1, "Avatar_Helmet_RUGBYR_T2", True),
                         (CASH, "store"))
        # A store row without a name (row 88 has no numeric price either) has
        # nothing to classify with.
        self.assertEqual(containers.classify(-1, -1, None, True), (BAG, "default"))

    def test_name_prefix_and_default_follow_the_ordered_rules(self):
        containers = self.containers()
        self.assertEqual(containers.classify(-1, -1, "CASH_Anything"), (CASH, "name-prefix"))
        self.assertEqual(containers.classify(-1, -1, "Random_Item"), (BAG, "default"))
        self.assertEqual(containers.classify(-1, -1, None), (BAG, "default"))

    def test_the_store_rule_only_fires_after_the_table_rules(self):
        # A stored type-4 identity inside the quest block stays bag (the live
        # resolve path passes -1 for items missing from the extracted tables).
        containers = self.containers({619: 1524})
        self.assertEqual(containers.classify(4, 619, "CASH_Bag2_etc", True),
                         (CASH, "itemetc"))
        self.assertEqual(containers.classify(4, 4001, "Quest_Item", True),
                         (BAG, "quest-block"))

    def test_invalid_identities_never_guess(self):
        containers = self.containers()
        for item_type, content in (("x", 1), (4, None), (None, None)):
            with self.subTest(item_type=item_type, content=content):
                self.assertEqual(containers.classify(item_type, content), (BAG, "invalid"))

    def test_is_cash_helper_mirrors_classify(self):
        containers = self.containers()
        self.assertTrue(containers.is_cash(3, 1131))
        self.assertFalse(containers.is_cash(0, 5))


@unittest.skipUnless(CATALOG_PRESENT, "item-catalog.json not present")
class LiveCatalogTest(unittest.TestCase):
    """The live dump flag is the first rule (client byte row+0x16)."""

    def test_known_identities_use_the_catalog_flag(self):
        containers = ItemContainers()
        samples = {
            (4, 1): BAG,              # cu_HPPotion_Small
            (4, 131): BAG,            # bg_ShabbyBag, the old "header is cash" trap
            (4, 619): CASH,           # CASH_Bag2_etc
            (3, 1131): CASH,          # CASH_Avatar_body_panda_T2
        }
        for (item_type, content), expected in samples.items():
            with self.subTest(item_type=item_type, content=content):
                self.assertEqual(containers.classify(item_type, content), (expected, "catalog"))

    def test_cash_prefixed_items_that_are_not_cash_stay_bag(self):
        containers = ItemContainers()
        samples = ((4, 591, "CASH_SkillPiontBook_etc"),
                   (4, 595, "CASH_Pack_Item2_etc"),
                   (4, 596, "CASH_Pack_Item1_etc"))
        for item_type, content, name in samples:
            with self.subTest(name=name):
                self.assertEqual(containers.classify(item_type, content, name),
                                 (BAG, "catalog"))
                self.assertFalse(containers.is_cash(item_type, content, name))

    def test_every_cash_store_row_classifies_as_cash(self):
        containers = ItemContainers()
        rows = json.loads(STORE_CATALOG.read_text(encoding="utf-8"))["rows"]
        self.assertEqual(len(rows), 471)
        for row in rows:
            with self.subTest(row=row.get("row"), name=row.get("id")):
                self.assertEqual(containers.classify(row["type"], row["content"], row["id"]),
                                 (CASH, "catalog"))


if __name__ == "__main__":
    unittest.main()
