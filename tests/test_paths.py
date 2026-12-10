"""Path resolver dual-layout behaviour (labserver/paths.py, Fase 1 step 3).

Pins the pre-move layout (content under qeon/), the post-move layout
(content under data/), env overrides, and the fail-loud required check.
Marker files are created in tempdir repos; no tracked tree is touched.
"""

from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.paths import assert_required, find_repo_root, resolve_paths  # noqa: E402

CLEAN_ENV = {k: v for k, v in os.environ.items()
             if k not in ("HEVALAB_REPO", "HEVALAB_DATA", "HEVALAB_VAR",
                          "QEON_TABLES", "QOEN_TABLES")}


def _make_repo(root: Path, layout: str) -> Path:
    (root / "package.json").write_text("{}\n")
    if layout == "legacy":
        content = root / "qeon"
        tables = content / "catalog" / "tables" / "data"
    else:
        content = root / "data"
        tables = content / "tables" / "data"
    (tables).mkdir(parents=True, exist_ok=True)
    (tables / "skill_list.xtb").write_bytes(b"x")
    (content / "catalog").mkdir(parents=True, exist_ok=True)
    (content / "fixtures").mkdir(parents=True, exist_ok=True)
    (content / "scenarios").mkdir(parents=True, exist_ok=True)
    return content


class ResolvePathsTest(unittest.TestCase):
    def test_missing_content_resolves_to_data_and_fails_loud(self):
        # Dual-layout fallback removed in the Fase 1 var step: a repo
        # with only the legacy qeon/ layout resolves to data/ and the
        # required check names the missing paths instead of silently
        # pointing at the husk.
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, CLEAN_ENV, clear=True):
            repo = Path(td)
            _make_repo(repo, "legacy")
            paths = resolve_paths(repo=repo)
            self.assertEqual(paths.data, repo / "data")
            self.assertFalse(paths.is_post_move)
            with self.assertRaises(FileNotFoundError) as ctx:
                assert_required(paths)
            self.assertIn("portals.json", str(ctx.exception))

    def test_post_move_layout_resolves_under_data(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, CLEAN_ENV, clear=True):
            repo = Path(td)
            _make_repo(repo, "post")
            paths = resolve_paths(repo=repo)
            self.assertEqual(paths.data, repo / "data")
            self.assertEqual(paths.tables, repo / "data" / "tables" / "data")
            self.assertTrue(paths.is_post_move)

    def test_tables_env_override_wins(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, CLEAN_ENV, clear=True):
            repo = Path(td)
            _make_repo(repo, "legacy")
            custom = repo / "elsewhere"
            custom.mkdir()
            with mock.patch.dict(os.environ, {"QEON_TABLES": str(custom)}):
                self.assertEqual(resolve_paths(repo=repo).tables, custom)

    def test_find_repo_root_walks_up_by_marker(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, CLEAN_ENV, clear=True):
            repo = Path(td)
            _make_repo(repo, "post")
            deep = repo / "server" / "hevalab" / "labserver"
            deep.mkdir(parents=True)
            self.assertEqual(find_repo_root(deep / "paths.py"), repo)

    def test_assert_required_names_missing_paths(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, CLEAN_ENV, clear=True):
            repo = Path(td)
            _make_repo(repo, "legacy")
            paths = resolve_paths(repo=repo)
            paths.tables.mkdir(parents=True, exist_ok=True)
            (paths.tables / "cash_store_id.xtb").write_bytes(b"x")
            with self.assertRaises(FileNotFoundError) as ctx:
                assert_required(paths)
            self.assertIn("portals.json", str(ctx.exception))
            paths.catalog.mkdir(parents=True, exist_ok=True)
            (paths.catalog / "portals.json").write_text("{}\n")
            paths.fixtures.mkdir(parents=True, exist_ok=True)
            self.assertIs(assert_required(paths), paths)


if __name__ == "__main__":
    unittest.main()
