"""Skill tree HTML builder tests.

The page is generated from ``qeon/catalog/skill-catalog.json`` plus the icon
DDS files extracted to ``qeon/work``. Both are local-only (work is gitignored),
so the build test skips when the extracted assets are absent. The committed
output is checked for structure only when it exists.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))

from labserver.constants import TABLES as _TABLES_DIR

ROOT = Path(__file__).resolve().parents[1] / "data"
CATALOG = ROOT / "catalog" / "skill-catalog.json"
SKILL_ICONS = Path(__file__).resolve().parents[1] / "qeon" / "work" / "icons-raw"
CHAR_ICONS = Path(__file__).resolve().parents[1] / "qeon" / "work" / "char-icons-raw"
TABLES = _TABLES_DIR
OUTPUT = ROOT.parent / "docs" / "live-pembanding" / "wiki" / "skills-html" / "index.html"
BUILD_READY = (CATALOG.is_file() and SKILL_ICONS.is_dir()
               and CHAR_ICONS.is_dir() and TABLES.is_dir())


class GeneratedPageTest(unittest.TestCase):
    @unittest.skipUnless(OUTPUT.is_file(), "skill tree HTML not generated")
    def test_page_is_self_contained(self) -> None:
        html = OUTPUT.read_text(encoding="utf-8")
        self.assertNotIn("__DATA__", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertIn("data:image/png;base64,", html)
        self.assertIn("const DATA = ", html)

    @unittest.skipUnless(OUTPUT.is_file(), "skill tree HTML not generated")
    def test_embedded_payload(self) -> None:
        html = OUTPUT.read_text(encoding="utf-8")
        payload = json.loads(html.split("const DATA = ", 1)[1].split(
            ";\nconst NODE_W", 1)[0])
        self.assertEqual(set(payload["classes"]), {"R", "W", "H", "M", "S"})
        warrior = payload["classes"]["W"]
        self.assertGreater(len(warrior["skills"]), 40)
        self.assertGreater(len(warrior["edges"]), 40)
        self.assertGreaterEqual(warrior["layout"]["depth"], 5)
        self.assertIn("JOB_W_2", payload["jobNames"])
        self.assertTrue(payload["common"])
        self.assertTrue(all(skill["icon"] for skill in warrior["skills"]))
        self.assertGreater(len(payload["names"]), 200)


class BuilderTest(unittest.TestCase):
    @unittest.skipUnless(BUILD_READY, "catalog or extracted icons missing")
    def test_builder_writes_page(self) -> None:
        from skill_tree_html import build

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "index.html"
            build(out)
            html = out.read_text(encoding="utf-8")
            self.assertGreater(len(html), 500_000)
            self.assertIn('"Warrior"', html)
            self.assertIn("Self- Recovery", html)


if __name__ == "__main__":
    unittest.main()
