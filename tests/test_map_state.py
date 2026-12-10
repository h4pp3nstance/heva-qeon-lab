"""CurrentMap dict semantics + Persistence handoff record (Fase 2 Gate B)."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.database.profile_store import JsonProfileStore  # noqa: E402
from labserver.map_state import CurrentMap  # noqa: E402
from labserver.persistence import DEFAULT_HEADER, DEFAULT_ITEMS, Persistence  # noqa: E402


class CurrentMapTest(unittest.TestCase):
    def test_dict_equality_and_property_sync(self):
        current = CurrentMap()
        self.assertEqual(current, {"map_id": None})
        self.assertIsNone(current.map_id)
        current.map_id = 36
        self.assertEqual(current["map_id"], 36)
        current["map_id"] = 97
        self.assertEqual(current.map_id, 97)

    def test_tutorial_or_unknown(self):
        self.assertTrue(CurrentMap().is_tutorial_or_unknown())
        self.assertTrue(CurrentMap(36).is_tutorial_or_unknown())
        self.assertFalse(CurrentMap(97).is_tutorial_or_unknown())


class HandoffTest(unittest.TestCase):
    def test_select_mints_and_entry_clears(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "state.json"
            JsonProfileStore(path).save({"version": 3, "characters": [{
                "id": 7, "name": "Tata", "level": 1,
                "header": DEFAULT_HEADER.hex(), "items": DEFAULT_ITEMS.hex(),
                "world": None}]})
            persistence = Persistence(path, lambda options: {"wire": b""},
                                      lambda event: None)
            self.assertFalse(persistence.awaiting_world)
            self.assertIsNone(persistence.peek_handoff())
            persistence._selected_id = 7
            persistence.awaiting_world = True
            self.assertTrue(persistence.awaiting_world)
            self.assertEqual(persistence.peek_handoff(), {"character_id": 7})
            # Peek must not consume: the accept loop roles by peeking.
            self.assertEqual(persistence.peek_handoff(), {"character_id": 7})
            self.assertEqual(persistence.take_handoff(), {"character_id": 7})
            self.assertFalse(persistence.awaiting_world)


if __name__ == "__main__":
    unittest.main()
