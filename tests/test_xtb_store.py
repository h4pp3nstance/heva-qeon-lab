"""XtbStore/FileCatalog caching + poison-cache regression (Fase 4)."""

from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver import combat, skill_responder  # noqa: E402
from labserver.common.catalog_files import FileCatalog, get_file_catalog  # noqa: E402
from labserver.common.xtb import XtbStore, get_xtb_store  # noqa: E402
from labserver.constants import TABLES  # noqa: E402


class XtbStoreTest(unittest.TestCase):
    def test_get_caches_by_stat(self):
        store = XtbStore(TABLES)
        first = store.get("list_level.xtb")
        self.assertIs(store.get("list_level.xtb"), first)
        self.assertIs(store.rows("list_level.xtb"), first["rows"])

    def test_missing_table_raises_and_retry_succeeds(self):
        with tempfile.TemporaryDirectory() as td:
            store = XtbStore(Path(td))
            with self.assertRaises(OSError):
                store.get("list_level.xtb")
            shutil.copy2(TABLES / "list_level.xtb", Path(td) / "list_level.xtb")
            self.assertTrue(store.rows("list_level.xtb"))

    def test_singleton_per_directory(self):
        self.assertIs(get_xtb_store(TABLES), get_xtb_store(TABLES))


class SkillStatusPoisonTest(unittest.TestCase):
    def test_missing_table_does_not_poison_cache(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(skill_responder, "TABLES", Path(td)):
                skill_responder._SKILL_STATUSES = None
                try:
                    self.assertEqual(combat.skill_status_slots(547), ())
                finally:
                    skill_responder._SKILL_STATUSES = None
            # Real table now loads for real; the earlier failure must
            # not have stuck as an empty cache.
            self.assertTrue(combat.skill_status_slots(547))


class FileCatalogTest(unittest.TestCase):
    def test_scenes_cached_and_round_trip(self):
        catalog = get_file_catalog()
        self.assertIs(catalog.scenes(), catalog.scenes())
        name = catalog.scene_for_map(36)
        self.assertIsNotNone(name)
        self.assertEqual(catalog.map_for_scene(name), 36)

    def test_load_json_missing_raises(self):
        with self.assertRaises(OSError):
            FileCatalog(Path(tempfile.gettempdir())).load_json(Path("/nonexistent/scenes.json"))


if __name__ == "__main__":
    unittest.main()
