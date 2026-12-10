"""Shared XTB table store (Fase 4): one parse per table file, cached.

Before this module every consumer re-read the same pinned tables on
its own: parsers in combat and persistence read ``skill_list.xtb`` and
``list_level.xtb`` independently, level thresholds were re-parsed on
every call, and ``skill_status_slots`` poisoned its cache with an
empty dict when the table was momentarily missing (a failure then
stuck for the life of the process).

The store caches by ``(path, size, mtime_ns)`` and only caches
successful parses, so a missing or unreadable table raises at the
call site and the next call retries. Codec behaviour is unchanged:
``read_xtb`` is invoked verbatim on a cache miss.
"""

from __future__ import annotations

from pathlib import Path

from ..tables import read_xtb


class XtbStore:
    """Cache of parsed XTB tables for one pinned tables directory."""

    def __init__(self, tables_dir: Path):
        self.tables_dir = Path(tables_dir)
        self._cache: dict = {}

    def _path(self, name: str) -> Path:
        return self.tables_dir / name

    def get(self, name: str) -> dict:
        path = self._path(name)
        stat = path.stat()
        key = (str(path), stat.st_size, stat.st_mtime_ns)
        cached = self._cache.get(key)
        if cached is None:
            cached = read_xtb(path)
            self._cache[key] = cached
        return cached

    def rows(self, name: str) -> list:
        return self.get(name)["rows"]

    def column_index(self, name: str, column: str, fallback: int) -> int:
        columns = self.get(name)["columns"]
        return columns.index(column) if column in columns else fallback


_STORES: dict = {}


def get_xtb_store(tables_dir: Path | None = None) -> XtbStore:
    """Process-wide store per tables directory (defaults to pinned TABLES)."""
    if tables_dir is None:
        from ..paths import resolve_paths

        tables_dir = resolve_paths().tables
    key = str(Path(tables_dir).resolve())
    store = _STORES.get(key)
    if store is None:
        store = _STORES[key] = XtbStore(Path(tables_dir))
    return store
