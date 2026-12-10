"""Fase 4 guard: the active lab must not re-grow legacy src/ dependencies.

After Fase 2/2c the qeon/ runtime stopped importing the legacy emulator
(src/main/hevaServer.ts, packetUtils, hevaProtocolWriter) for its codec; the
tables live in qeon/catalog and the codecs are pure modules. This guard keeps
it that way — a future change that sneaks a legacy boot back into the live
lab fails pytest before it can hide.

By design and therefore allowlisted:
- qeon/tools/codec_tables_dump.cjs: the one-shot legacy extractor behind
  qeon/catalog/codec-*.bin (docs/research/heva-qeon/NOTES.md, Fase 2).
- legacy tools/ files outside qeon/ (decode-pcap.ts, pcapDecode.ts,
  s2cDecode.ts, burst-extract.ts, world-entry.test.ts, exp-sim.ts) stay as
  evidence-path tooling: frozen in place per the Fase 4 policy, never
  deleted from src/.
- frozen S2C-decode bridges (9 Des 2026 guard extension): the session
  decoder CLI and the two fixture tests still decode through
  tools/s2cDecode.ts, and four offline TS generators still read XTB via
  src/libs. They are allowlisted by exact path so any NEW qeon/ import
  of src/** or tools/*.ts fails. Remove each bridge from this list when
  its port to pure CJS/Python lands; do not add new bridges without a
  written retirement reason in HANDOFF.
"""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Scan roots after the Fase 1 atomic move: every bucket that did not
# exist under qeon/ before. var/ scratch stays out (see skip below).
LAB = ROOT / "qeon"  # legacy husk, kept only for the scratch skip tuples
SCAN_ROOTS = [
    ROOT / "server" / "hevalab",
    ROOT / "apps",
    ROOT / "tools" / "research",
    ROOT / "tools" / "catalog-gen",
    ROOT / "tests",
]

FORBIDDEN = re.compile(r"""
    (?:from|import)\s+['"][^'"]*(?:legacy/ts-server/|legacy/ts-tools/[^'"]*\.ts)
  | require\(\s*['"][^'"]*(?:legacy/ts-server/|legacy/ts-tools/[^'"]*\.ts)
  | ['"]legacy['"]\s*,\s*['"]ts-tools['"]
""", re.VERBOSE)

ALLOWLISTED = {
    Path("tools", "catalog-gen", "codec_tables_dump.cjs"),
    Path("tools", "research", "s2c_decode_cli.cjs"),
    Path("tests", "world_packets.test.cjs"),
    Path("tests", "server_replies.test.cjs"),
    Path("tests", "test_legacy_isolation.py"),
    Path("tools", "research", "xtb-inspect.ts"),
    Path("tools", "catalog-gen", "object_rows.ts"),
    Path("tools", "catalog-gen", "npc_stats.ts"),
    Path("tools", "catalog-gen", "item-catalog-offline.ts"),
    Path("tools", "research", "live-table-count.ts"),
}

SCAN_SUFFIXES = {".py", ".cjs", ".js", ".mjs", ".ts"}

# Foreign-server identifiers must never enter the tracked tree. Patterns
# are written with bracket character classes so this file does not match
# itself. The scan covers tracked files only (git ls-files); local
# ignored lab material outside the tracked tree is out of scope.
STRICT_PATTERNS = re.compile(
    r"aur[o]ra|alpha[t]ester|167\.99\.67\.233|ogpl[a]net|hev[a]us|cl[o]nia|hev[a]-live",
    re.IGNORECASE,
)
STRICT_SCAN_SUFFIXES = {
    ".py", ".cjs", ".js", ".mjs", ".ts", ".md", ".json", ".txt",
    ".sh", ".bat", ".as", ".html", "",
}


class LegacyIsolationTest(unittest.TestCase):
    def test_qeon_runtime_never_imports_legacy_src(self):
        offenders = {}
        scanned = sorted(
            path for scan_root in SCAN_ROOTS if scan_root.is_dir()
            for path in scan_root.rglob("*"))
        for path in scanned:
            if not path.is_file() or path.suffix not in SCAN_SUFFIXES:
                continue
            relative = path.relative_to(ROOT)
            if relative in ALLOWLISTED:
                continue
            if relative.parts[:2] in (("qeon", "work"), ("qeon", "artifacts"),
                                       ("var", "work"), ("var", "artifacts")):
                # gitignored scratch (run output, wine prefix, tmp-salvage
                # logs): never lab runtime, and present only on machines that
                # ran the lab — a clean checkout must behave the same.
                continue
            text = path.read_text(encoding="utf8", errors="ignore")
            if FORBIDDEN.search(text):
                offenders[str(relative)] = FORBIDDEN.pattern[:40]
        self.assertEqual(offenders, {}, "legacy src/ imports crept back into the lab")

    def test_tracked_tree_has_no_foreign_server_references(self):
        try:
            tracked = subprocess.check_output(
                ["git", "ls-files"], cwd=ROOT, text=True,
                stderr=subprocess.DEVNULL).splitlines()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("not a git checkout")
        offenders = {}
        for name in tracked:
            relative = Path(name)
            if relative == Path("tests", "test_legacy_isolation.py"):
                continue
            if relative.suffix.lower() not in STRICT_SCAN_SUFFIXES:
                continue
            path = ROOT / name
            try:
                text = path.read_text(encoding="utf8")
            except (OSError, UnicodeDecodeError):
                continue
            match = STRICT_PATTERNS.search(text)
            if match:
                offenders[name] = match.group(0)
        self.assertEqual(offenders, {}, "foreign-server references in tracked tree")


if __name__ == "__main__":
    unittest.main()
