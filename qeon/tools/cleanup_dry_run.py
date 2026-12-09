#!/usr/bin/env python3
"""Dry-run cleanup planner for lab artifacts and regenerable work data.

Prints what a future cleanup would remove, grouped by class, and writes
nothing except an optional JSON report requested with --report.

Classes:
  A  regenerable data (extracts, caches older than --min-age-days)
  B  old lab runs: slim mode removes only *.png screenshots and keeps
     digest, frames, connection bins, summary, and image.bin
  C  never touch: reported for visibility, never candidates

Safety: never follows symlinks. The two known work symlinks pointing
outside the repo are reported as SKIP-SYMLINK. Any other symlink found
inside a candidate tree aborts with exit 3. A candidate matching a
forbidden pattern aborts with exit 2.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

RUN_PATTERNS = ("boot-death-*", "boot-levelup-*", "overnight-tutorial-*")
CLASS_A_DIRS = (
    "qeon/work/itemicons-raw",
    "qeon/work/evt-raw",
    "qeon/work/voice-scn02",
    "qeon/work/icons-raw",
    "qeon/work/char-icons-raw",
    "qeon/work/localize-ind",
    "qeon/work/home/.cache",
)
KNOWN_OUTSIDE_SYMLINKS = ("qeon/work/client", "qeon/work/wineprefix")
FORBIDDEN_SUBSTRINGS = (
    "profile", "accounts.json", ".git", "qeon/catalog",
    "work/tables", "extracted", "re-v483",
)


def size_and_count(path: Path) -> tuple[int, int]:
    total = 0
    count = 0
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        for name in dirnames:
            if Path(dirpath, name).is_symlink():
                raise RuntimeError(f"symlink in candidate tree: {Path(dirpath, name)}")
        for name in filenames:
            entry = Path(dirpath, name)
            if entry.is_symlink():
                raise RuntimeError(f"symlink in candidate tree: {entry}")
            total += entry.lstat().st_size
            count += 1
    return total, count


def age_days(path: Path) -> float:
    return (time.time() - path.lstat().st_mtime) / 86400.0


def png_bytes(folder: Path) -> tuple[int, int]:
    total = 0
    count = 0
    for entry in sorted(folder.iterdir()):
        if entry.is_file() and not entry.is_symlink() and entry.suffix.lower() == ".png":
            total += entry.lstat().st_size
            count += 1
    return total, count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_root = Path(__file__).resolve().parents[2]
    parser.add_argument("--root", type=Path, default=default_root)
    parser.add_argument("--keep-full-per-pattern", type=int, default=1)
    parser.add_argument("--min-age-days", type=float, default=7.0)
    parser.add_argument("--include-node-modules", action="store_true",
                        help="also list node_modules as class A (regenerable via npm ci)")
    parser.add_argument("--include-captures-txt-paired", action="store_true",
                        help="also list captures/*.txt that have a sibling .pcap")
    parser.add_argument("--report", type=Path, default=None,
                        help="optional JSON report path; the only file this tool writes")
    args = parser.parse_args()

    root = args.root.resolve()
    if root == Path(root.anchor):
        print("error: --root must not be the filesystem root", file=sys.stderr)
        return 2

    candidates: list[dict] = []
    skipped: list[dict] = []

    def add_candidate(rel: str, cls: str, nbytes: int, nfiles: int, reason: str, action: str) -> None:
        if any(bad in rel for bad in FORBIDDEN_SUBSTRINGS):
            print(f"error: forbidden candidate leaked: {rel}", file=sys.stderr)
            raise SystemExit(2)
        candidates.append({
            "path": rel, "class": cls, "bytes": nbytes, "files": nfiles,
            "reason": reason, "action": action,
        })

    try:
        # Class B: old screenshot-heavy runs, slim mode (PNG only).
        artifacts = root / "qeon" / "artifacts"
        for pattern in RUN_PATTERNS:
            # Order by run name, not mtime: names carry a sequence number or
            # timestamp, and mtime changes whenever a folder is touched.
            runs = sorted(
                (p for p in artifacts.glob(pattern) if p.is_dir() and not p.is_symlink()),
                key=lambda p: p.name, reverse=True,
            )
            for folder in runs[args.keep_full_per_pattern:]:
                rel = folder.relative_to(root).as_posix()
                if not (folder / "digest.md").is_file():
                    skipped.append({"path": rel, "reason": "no digest.md at top level"})
                    continue
                slim_bytes, slim_count = png_bytes(folder)
                if slim_count == 0:
                    skipped.append({"path": rel, "reason": "no png screenshots"})
                    continue
                add_candidate(rel, "B", slim_bytes, slim_count,
                              f"old run ({pattern}), digest present, age {age_days(folder):.1f} d",
                              "delete png screenshots only; keep digest, jsonl, bins, image.bin")

        # Class A: regenerable extracts.
        for rel in CLASS_A_DIRS:
            folder = root / rel
            if not folder.exists() or folder.is_symlink():
                continue
            nbytes, nfiles = size_and_count(folder)
            add_candidate(rel, "A", nbytes, nfiles,
                          f"regenerable extract, age {age_days(folder):.1f} d",
                          "delete tree; regenerate from client extract tooling")

        # Class A: old disasm cache bins only.
        cache = root / "qeon" / "work" / "cache"
        if cache.is_dir():
            for entry in sorted(cache.glob("disasm-*.bin")):
                if entry.is_symlink() or age_days(entry) < args.min_age_days:
                    continue
                add_candidate(entry.relative_to(root).as_posix(), "A",
                              entry.lstat().st_size, 1,
                              f"disasm cache bin, age {age_days(entry):.1f} d",
                              "delete cache bin; rebuilt on next image_query sweep")

        if args.include_node_modules:
            folder = root / "node_modules"
            if folder.is_dir() and not folder.is_symlink():
                nbytes, nfiles = size_and_count(folder)
                add_candidate("node_modules", "A", nbytes, nfiles,
                              "regenerable via npm ci from tracked package-lock.json",
                              "delete tree (optional, only when disk space is needed)")

        if args.include_captures_txt_paired:
            captures = root / "captures"
            paired_bytes = 0
            paired_count = 0
            for entry in sorted(captures.glob("*.txt")):
                if entry.is_symlink():
                    continue
                if entry.with_suffix(".pcap").is_file():
                    paired_bytes += entry.lstat().st_size
                    paired_count += 1
            if paired_count:
                add_candidate("captures/*.txt (paired with .pcap)", "B",
                              paired_bytes, paired_count,
                              "txt survives only as decode of a kept pcap (tshark)",
                              "delete paired txt files only")
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    for rel in KNOWN_OUTSIDE_SYMLINKS:
        link = root / rel
        if link.is_symlink():
            skipped.append({"path": rel, "reason":
                            f"SKIP-SYMLINK -> {os.readlink(link)} (class C, outside repo)"})

    totals: dict[str, int] = {}
    for cls in ("A", "B"):
        rows = [c for c in candidates if c["class"] == cls]
        totals[cls] = sum(c["bytes"] for c in rows)
        print(f"\n== Class {cls}: {len(rows)} candidates, {totals[cls] / 1e6:.1f} MB ==")
        for row in rows:
            print(f"{row['bytes'] / 1e6:8.2f} MB  {row['files']:6d} files  {row['path']}")
            print(f"           reason: {row['reason']}")
            print(f"           action: {row['action']}")

    print(f"\n== Skipped (class C / manual check): {len(skipped)} ==")
    for row in skipped:
        print(f"  {row['path']}  ({row['reason']})")

    print(f"\nTotal reclaimable if executed: {(totals['A'] + totals['B']) / 1e6:.1f} MB "
          f"(A {totals['A'] / 1e6:.1f} MB + B {totals['B'] / 1e6:.1f} MB). "
          "This tool deleted nothing.")

    if args.report:
        payload = {"root": str(root), "totals_bytes": totals,
                   "candidates": candidates, "skipped": skipped}
        args.report.write_text(json.dumps(payload, indent=1), encoding="utf-8")
        print(f"Report written to {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
