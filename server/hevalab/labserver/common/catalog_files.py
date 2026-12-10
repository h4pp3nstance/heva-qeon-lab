"""FileCatalog: cached JSON reads for scenes/npc-stats (Fase 4).

Scene lookup and mob loading used to re-read and re-parse
``scenes.json`` plus the 1 MB ``npc-stats.json`` on every warp
re-arm. This thin cache (keyed by path/size/mtime, failures not
cached) is the single reader for those files; callers keep their
historical fallbacks around it.
"""

from __future__ import annotations

import json
from pathlib import Path


class FileCatalog:
    def __init__(self, catalog_dir: Path | None = None):
        if catalog_dir is None:
            from ..paths import resolve_paths

            catalog_dir = resolve_paths().catalog
        self.catalog_dir = Path(catalog_dir)
        self._cache: dict = {}

    def load_json(self, path: Path):
        path = Path(path)
        stat = path.stat()
        key = (str(path), stat.st_size, stat.st_mtime_ns)
        cached = self._cache.get(key)
        if cached is None:
            cached = json.loads(path.read_text())
            self._cache[key] = cached
        return cached

    def scenes(self, scenes_path: Path | None = None) -> dict:
        path = Path(scenes_path) if scenes_path is not None else self.catalog_dir / "scenes.json"
        try:
            return self.load_json(path)
        except (OSError, ValueError):
            return {}

    def scene_for_map(self, map_id: int, scenes_path: Path | None = None) -> str | None:
        for name, record in self.scenes(scenes_path).items():
            if record.get("mapId") == map_id:
                return name
        return None

    def map_for_scene(self, scene: str, scenes_path: Path | None = None) -> int | None:
        record = self.scenes(scenes_path).get(scene)
        return record.get("mapId") if record else None

    def npc_stats(self, stats_path: Path | None = None):
        path = Path(stats_path) if stats_path is not None else self.catalog_dir / "npc-stats.json"
        return self.load_json(path)


_CATALOGS: dict = {}


def get_file_catalog(catalog_dir: Path | None = None) -> FileCatalog:
    if catalog_dir is None:
        from ..paths import resolve_paths

        catalog_dir = resolve_paths().catalog
    key = str(Path(catalog_dir).resolve())
    catalog = _CATALOGS.get(key)
    if catalog is None:
        catalog = _CATALOGS[key] = FileCatalog(Path(catalog_dir))
    return catalog
