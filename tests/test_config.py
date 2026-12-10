"""LabConfig env inventory and critical-content policy (Fase 2 Gate B)."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.config import ENV_INVENTORY, LabConfig, load_config  # noqa: E402
from labserver.paths import resolve_paths  # noqa: E402


class LabConfigTest(unittest.TestCase):
    def test_inventory_covers_the_known_env_surface(self):
        for key in ("HEVALAB_REPO", "HEVALAB_DATA", "HEVALAB_VAR",
                    "QEON_TABLES", "QOEN_TABLES", "QEON_WINE",
                    "QEON_ISOLATED", "HEVA_NO_CONSOLE", "QC_ZONE_ROAM_OFF"):
            self.assertIn(key, ENV_INVENTORY)

    def test_load_config_resolves_real_paths(self):
        config = load_config()
        self.assertEqual(config.paths, resolve_paths())
        self.assertIs(config.assert_critical(), config)

    def test_missing_critical_content_is_fatal_with_path_named(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            (repo / "package.json").write_text("{}\n")
            (repo / "data" / "catalog").mkdir(parents=True)
            config = LabConfig(paths=resolve_paths(repo=repo))
            with self.assertRaises(FileNotFoundError) as ctx:
                config.assert_critical()
            self.assertIn("cash_store_id.xtb", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
