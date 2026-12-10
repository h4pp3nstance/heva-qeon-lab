"""SQLite profile backend (Fase 7a shadow): lossless round-trip + importer gates.

The JSON backend stays default; these tests pin that the SQLite store
assembles the same state dict the JSON loader returns (including
partial worlds), the 0x12 body stays byte-identical, auto-import from
an existing state.json works, and invalid states fail loudly.
"""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.database.profile_store import JsonProfileStore  # noqa: E402
from labserver.database.sqlite_store import SqliteProfileStore  # noqa: E402
from labserver.persistence import (  # noqa: E402
    DEFAULT_HEADER, DEFAULT_ITEMS, Persistence, build_char_list_body,
)


def _character(cid, name, level, world):
    header = bytearray(DEFAULT_HEADER)
    header[0:4] = cid.to_bytes(4, "little")
    header[5] = level & 0xFF
    return {"id": cid, "name": name, "level": level,
            "header": bytes(header).hex(), "items": DEFAULT_ITEMS.hex(),
            "world": world}


def _entry(t=4, c=8, n=3):
    return {"type": t, "content": c, "count": n,
            "value8": 0, "unique": 0, "payload": 0}


def _state():
    return {"version": 3, "characters": [
        _character(7, "Tata", 12, {
            "gold": 500, "cash": 0, "exp": 42, "sp": 9, "map_id": 97,
            "position": "0102030405060708",
            "headers": [_entry(4, 131, 0)],
            "slots": {"0": _entry(), "2": _entry(3, 99, 1)},
            "cash_slots": {},
            "clone_worn": {"0": _entry(5, 26, 1)},
            "clone_storage": {},
            "owned_skills": [2334, 49],
            "quests": {"active": [{"slot": 0, "row": 17, "ready": True}],
                       "completed": [3]},
            "worn": {"3:1": {**_entry(3, 55, 1), "kind": "costume"}},
            "appearance": 16,
        }),
        _character(8, "Dua", 1, None),
        _character(9, "Tiga", 2, {"exp": 7}),
    ]}


class SqliteRoundTripTest(unittest.TestCase):
    def test_save_load_round_trip_lossless(self):
        with tempfile.TemporaryDirectory() as td:
            store = SqliteProfileStore(Path(td) / "state.db", Path(td) / "state.json")
            state = _state()
            store.save(state)
            loaded = store.load()
            self.assertEqual(loaded, state)
            self.assertEqual(build_char_list_body(loaded["characters"]),
                             build_char_list_body(state["characters"]))
            store.close()

    def test_auto_import_from_existing_json(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            JsonProfileStore(root / "state.json").save(_state())
            store = SqliteProfileStore(root / "state.db", root / "state.json")
            self.assertEqual(store.load(), _state())
            store.close()

    def test_cutover_marker_set_on_first_save(self):
        with tempfile.TemporaryDirectory() as td:
            store = SqliteProfileStore(Path(td) / "state.db", Path(td) / "state.json")
            store.save(_state())
            marker = store._connect().execute(
                "SELECT cutover_marker FROM db_meta WHERE id = 1").fetchone()[0]
            self.assertEqual(marker, 1)
            store.close()

    def test_export_json_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SqliteProfileStore(root / "state.db", root / "state.json")
            store.save(_state())
            out = root / "export.json"
            store.export_json(out)
            self.assertEqual(JsonProfileStore(out).load(), _state())
            store.close()


class ImporterValidationTest(unittest.TestCase):
    def _store(self, td):
        return SqliteProfileStore(Path(td) / "state.db", Path(td) / "state.json")

    def test_duplicate_name_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            state = _state()
            state["characters"][1]["name"] = "Tata"
            with self.assertRaises(ValueError):
                self._store(td).save(state)

    def test_missing_count_key_rejected_with_path(self):
        with tempfile.TemporaryDirectory() as td:
            state = _state()
            del state["characters"][0]["world"]["slots"]["0"]["count"]
            with self.assertRaises(ValueError) as ctx:
                self._store(td).save(state)
            self.assertIn("slots[0]", str(ctx.exception))

    def test_unknown_world_key_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            state = _state()
            state["characters"][0]["world"]["mystery"] = 1
            with self.assertRaises(ValueError):
                self._store(td).save(state)

    def test_out_of_range_content_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            state = _state()
            state["characters"][0]["world"]["slots"]["0"]["content"] = 70000
            with self.assertRaises(ValueError):
                self._store(td).save(state)


class CommitFromShopTest(unittest.TestCase):
    def _shop_stub(self):
        from types import SimpleNamespace

        return SimpleNamespace(
            gold=777, cash=5, headers=[_entry(4, 131, 0)],
            slots={0: _entry()}, cash_slots={},
            clone_worn={}, clone_storage={},
            vitals={"hp": 4321, "mp": 222, "max_hp": 9869, "max_mp": 500},
            worn={(3, 1): {**_entry(3, 55, 1), "kind": "costume"}},
            appearance=16)

    def test_sqlite_commit_persists_shop_state_including_vitals_worn(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            JsonProfileStore(root / "state.json").save(
                {"version": 3, "characters": [_character(7, "Tata", 3, None)]})
            store = SqliteProfileStore(root / "state.db", root / "state.json")
            persistence = Persistence(root / "state.json",
                                      lambda options: {"wire": b""},
                                      lambda event: None,
                                      map_state={"map_id": 97}, store=store)
            persistence._in_world = True
            persistence._position = "0102030405060708"
            persistence.commit_from_shop(self._shop_stub())
            store.close()
            reopened = SqliteProfileStore(root / "state.db", root / "state.json")
            world = reopened.load()["characters"][0]["world"]
            self.assertEqual(world["gold"], 777)
            self.assertEqual(world["vitals"]["hp"], 4321)
            self.assertEqual(world["worn"]["3:1"]["kind"], "costume")
            self.assertEqual(world["appearance"], 16)
            self.assertEqual(world["position"], "0102030405060708")
            reopened.close()

    def test_commit_before_entry_does_not_overwrite_profile_with_seed(self):
        # Regression (live-caught 10 Des): the pre-send commit ran on the
        # login connection before any select/entry, overlaying the
        # startup-fixture shop seed onto the persisted world. The guard
        # must mirror snapshot(): no _in_world and no position, no-op.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            JsonProfileStore(root / "state.json").save(_state())
            store = SqliteProfileStore(root / "state.db", root / "state.json")
            persistence = Persistence(root / "state.json",
                                      lambda options: {"wire": b""},
                                      lambda event: None,
                                      map_state={"map_id": 97}, store=store)
            persistence.commit_from_shop(self._shop_stub())
            self.assertEqual(persistence.world["gold"], 500)
            store.close()

    def test_json_backend_commit_is_noop(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            JsonProfileStore(root / "state.json").save(
                {"version": 3, "characters": [_character(7, "Tata", 3, None)]})
            persistence = Persistence(root / "state.json",
                                      lambda options: {"wire": b""},
                                      lambda event: None,
                                      map_state={"map_id": 97})
            persistence._in_world = True
            persistence._position = "0102030405060708"
            persistence.commit_from_shop(self._shop_stub())
            self.assertIsNone(persistence.world)


class ApplyWorldRestoreTest(unittest.TestCase):
    def _bare_shop(self):
        from labserver.shop import QashShop

        shop = QashShop.__new__(QashShop)
        shop._default_world = {
            "gold": 1, "cash": 2, "headers": [], "slots": {}, "cash_slots": {},
            "money_ledger": 1,
            "vitals": {"hp": 10, "mp": 10, "max_hp": 100, "max_mp": 100},
            "clone_worn": {}, "clone_storage": {},
        }
        shop.vitals = {"hp": 10, "mp": 10, "max_hp": 100, "max_mp": 100}
        shop.worn = {(3, 9): {"type": 3, "content": 1, "count": 1, "kind": "costume"}}
        shop.appearance = 99
        shop.gold = shop.money_ledger = 1
        return shop

    def test_restore_vitals_worn_appearance_in_place(self):
        shop = self._bare_shop()
        vitals_obj = shop.vitals
        shop.apply_world({
            "gold": 500,
            "vitals": {"hp": 4321, "mp": 222, "max_hp": 9869, "max_mp": 500},
            "appearance": 16,
            "worn": {"3:1": {**_entry(3, 55, 1), "kind": "costume"}},
        })
        self.assertIs(shop.vitals, vitals_obj)
        self.assertEqual(shop.vitals["hp"], 4321)
        self.assertEqual(shop.appearance, 16)
        self.assertEqual(shop.worn[(3, 1)]["kind"], "costume")
        self.assertEqual(shop.money_ledger, 500)

    def test_none_resets_worn_and_appearance(self):
        shop = self._bare_shop()
        shop.apply_world(None)
        self.assertEqual(shop.worn, {})
        self.assertEqual(shop.appearance, 0)
        self.assertEqual(shop.vitals["hp"], 10)

    def test_patch_spawn_appearance_byte(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            JsonProfileStore(root / "state.json").save(_state())
            persistence = Persistence(root / "state.json",
                                      lambda options: {"wire": b""},
                                      lambda event: None)
            patched = persistence._patch_spawn(bytes(64), restore_position=False)
            self.assertEqual(patched[4], 16)


class PersistenceOnSqliteTest(unittest.TestCase):
    def test_record_exp_persists_through_sqlite_backend(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            JsonProfileStore(root / "state.json").save(
                {"version": 3, "characters": [_character(7, "Tata", 3, None)]})
            store = SqliteProfileStore(root / "state.db", root / "state.json")
            persistence = Persistence(root / "state.json",
                                      lambda options: {"wire": b""},
                                      lambda event: None, store=store)
            persistence.record_exp(50)
            store.close()
            reopened = SqliteProfileStore(root / "state.db", root / "state.json")
            self.assertEqual(reopened.load()["characters"][0]["world"], {"exp": 50})
            reopened.close()


if __name__ == "__main__":
    unittest.main()
