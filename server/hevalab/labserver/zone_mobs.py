"""Zone mob loading: spiral spawn positions, spawn catalogs, scene lookup
(moved verbatim from combat.py)."""

from __future__ import annotations

import json
import math
from pathlib import Path

from .constants import (
    TUTORIAL_NPC_STATS, ZONE_MOB_ID_BASE, ZONE_SCENES, ZONE_SPIRAL_ANGLE,
    ZONE_SPIRAL_MAX_REACH,
)
from .common.catalog_files import get_file_catalog


def zone_mob_position(mob: dict) -> tuple[int, int, int]:
    """Where the encoder draws this pool entry (x, z, height).

    world_packets.cjs only knows the [REGEN Point] centre and radius, so it
    spreads the pool's entries on a golden-angle spiral. The responder has to
    repeat that formula exactly, otherwise the world id it resolves would sit
    up to 240 units away from the creature the client actually shows.
    """
    index = mob.get("poolIndex") or 0
    angle = (index + 1) * ZONE_SPIRAL_ANGLE
    reach = min((mob.get("radius") or 400.0) * 0.35, ZONE_SPIRAL_MAX_REACH)
    distance = reach * math.sqrt(((index % 4) + 1) / 4)
    return (int(math.floor(mob["x"] + distance * math.cos(angle) + 0.5)),
            int(math.floor(mob["z"] + distance * math.sin(angle) + 0.5)),
            int(math.floor((mob.get("height") or 0) + 0.5)))


def load_zone_mobs(scene: dict, catalog_dir: Path, stats: dict) -> dict[int, dict]:
    """The zone's roaming creatures keyed by the world id the client received.

    The spawn catalog's [REGEN Point] rows point at data/heva_npc.xtb rows, and
    only rows the table marks as monsters are combatants; gather nodes and NPC
    placements share the catalog but must never take a hit.
    """
    rows = (stats or {}).get("rows", {})
    catalog_name = scene.get("spawnCatalog")
    if not catalog_name:
        return {}
    path = catalog_dir / catalog_name
    if not path.exists():
        return {}
    catalog = json.loads(path.read_text())
    mobs: dict[int, dict] = {}
    for mob in catalog.get("mobs", []):
        entry = rows.get(str(mob.get("row")))
        if not entry or not entry.get("monster"):
            continue
        x, z, height = zone_mob_position(mob)
        world_id = ZONE_MOB_ID_BASE + int(mob.get("seq", 0))
        mobs[world_id] = {
            "key": f"{mob.get('name', 'mob')}#{mob.get('seq', 0)}",
            "id": world_id, "row": mob.get("row"), "x": x, "z": z,
            "hp": entry["hp"], "max_hp": entry["hp"],
            "atk": entry.get("atk", 0),
            "def": entry.get("def", 0),
            "exp": entry.get("exp", 0),
            # Roaming home/range and the row behaviour columns (heva_npc
            # c25/c26/c27/c28/c46 via npc-stats.json). The pool centre is
            # the leash anchor; x/z stay the encoder's spiral spawn point.
            "home_x": int(round(mob.get("x") or x)),
            "home_z": int(round(mob.get("z") or z)),
            "y": height,
            "radius": float(mob.get("radius") or 0),
            "range": float(entry.get("range") or 0),
            "walk": float(entry.get("walk") or 0),
            "run": float(entry.get("run") or 0),
            "ai": str(entry.get("ai") or ""),
            "job": entry.get("job", 0)}
    return mobs


# The captured 0x5b for Lv23->24 carried the 9-byte tail
# "0a0000000000000a00". Its meaning (SP/stat points) is not proven, and the
# Qeon image dump is not present in this checkout to disassemble handler
# 0x4e1722, so the lab sends zeros and records only level/exp it knows.
def scene_name_for_map(map_id: int, scenes_path: Path = ZONE_SCENES) -> str | None:
    """Lab scene name for a map id, or None when the map has no scene."""
    return get_file_catalog().scene_for_map(map_id, scenes_path)


def map_id_for_scene(scene: str, scenes_path: Path = ZONE_SCENES) -> int | None:
    """Map id of a lab scene (the reverse of scene_name_for_map)."""
    return get_file_catalog().map_for_scene(scene, scenes_path)


def _load_scene_mobs(map_id: int, scenes_path: Path = ZONE_SCENES,
                     stats_path: Path = TUTORIAL_NPC_STATS) -> tuple[str | None, dict]:
    """(scene name, mobs) for a map id; (None, {}) when the map has no
    monster catalog. Shared by open_zone_combat and the warp re-arm."""
    catalog = get_file_catalog()
    try:
        scenes = catalog.load_json(Path(scenes_path))
        stats = catalog.load_json(Path(stats_path))
    except (OSError, ValueError):
        return None, {}
    for name, record in scenes.items():
        if record.get("mapId") == map_id:
            if not record.get("spawnCatalog"):
                return name, {}
            return name, load_zone_mobs(record, scenes_path.parent, stats)
    return None, {}
