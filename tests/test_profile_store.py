"""Profile store seam + WorldSnapshot absent-key semantics (Fase 2 Gate A).

Pins the three behaviours the SQLite backend must inherit:
present-empty differs from absent (entry patching falls back to the
fixture for absent keys), partial worlds born by record_* stay partial,
and the JSON store round-trips save/load/save byte-identically.
"""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.database.profile_store import JsonProfileStore  # noqa: E402
from labserver.database.snapshot import WorldSnapshot  # noqa: E402
from labserver.persistence import DEFAULT_HEADER, DEFAULT_ITEMS, Persistence  # noqa: E402


def _character(world):
    return {"id": 7, "name": "Tata", "level": 3,
            "header": DEFAULT_HEADER.hex(), "items": DEFAULT_ITEMS.hex(),
            "world": world}


def _persistence(tmp: Path):
    path = tmp / "state.json"
    JsonProfileStore(path).save({"version": 3, "characters": [_character(None)]})
    return Persistence(path, lambda options: {"wire": b""}, lambda event: None), path


class WorldSnapshotTest(unittest.TestCase):
    def test_absent_differs_from_present_zero(self):
        snap = WorldSnapshot.from_dict({"gold": 0, "slots": {}})
        self.assertEqual(snap.present, frozenset({"gold", "slots"}))
        self.assertEqual(snap.to_dict(), {"gold": 0, "slots": {}})
        empty = WorldSnapshot.from_dict({})
        self.assertFalse(empty)
        self.assertEqual(empty.to_dict(), {})

    def test_none_world_stays_none(self):
        self.assertIsNone(WorldSnapshot.from_dict(None))

    def test_unknown_keys_survive_round_trip(self):
        snap = WorldSnapshot.from_dict({"exp": 5, "mystery": {"x": 1}})
        self.assertEqual(snap.to_dict(), {"exp": 5, "mystery": {"x": 1}})

    def test_set_marks_present_and_rejects_unknown(self):
        snap = WorldSnapshot()
        snap.set(exp=10)
        self.assertEqual(snap.to_dict(), {"exp": 10})
        with self.assertRaises(KeyError):
            snap.set(nope=1)


class JsonProfileStoreTest(unittest.TestCase):
    def test_subset_world_round_trips_byte_identical(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            store = JsonProfileStore(path)
            store.save({"version": 3, "characters": [
                _character({"exp": 42, "quests": {"active": [], "completed": [9]}}),
                _character(None),
            ]})
            first = path.read_bytes()
            store.save(store.load())
            self.assertEqual(path.read_bytes(), first)


class PersistenceSeamTest(unittest.TestCase):
    def test_record_exp_births_partial_world(self):
        with tempfile.TemporaryDirectory() as td:
            persistence, _ = _persistence(Path(td))
            persistence.record_exp(50)
            self.assertEqual(persistence.world, {"exp": 50})
            snap = persistence.world_snapshot()
            self.assertIsNotNone(snap)
            self.assertEqual(snap.present, frozenset({"exp"}))

    def test_record_level_up_writes_selected_character_not_first(self):
        # Fase 5a fix (decision 2026-12-10 #9): level lands on the
        # selected character, not always characters[0].
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            JsonProfileStore(path).save({"version": 3, "characters": [
                _character(None), {**_character(None), "id": 8, "name": "Dua"}]})
            persistence = Persistence(path, lambda options: {"wire": b""},
                                      lambda event: None)
            persistence._selected_id = 8
            persistence.record_level_up(9, 100)
            self.assertEqual(persistence.characters[0]["level"], 3)
            self.assertEqual(persistence.characters[1]["level"], 9)

    def test_record_quests_preserves_existing_partial_fields(self):
        with tempfile.TemporaryDirectory() as td:
            persistence, _ = _persistence(Path(td))
            persistence.record_exp(50)
            persistence.record_quests([{"slot": 0, "row": 17, "ready": True}], [3])
            self.assertEqual(persistence.world, {
                "exp": 50,
                "quests": {"active": [{"slot": 0, "row": 17, "ready": True}],
                           "completed": [3]},
            })


if __name__ == "__main__":
    unittest.main()
