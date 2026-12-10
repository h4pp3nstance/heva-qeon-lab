"""Tutorial catalog loaders and box geometry (Fase 5b extraction).

Pure functions over the recorded spawn catalog and driver spec.
tutorial.py re-exports them for facade/test compatibility; the
event mixin imports inside_tutorial_box from here to avoid a
circular import with the core module.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from .constants import (
    TUTORIAL_BOX_DIMENSIONS, TUTORIAL_ENTITY_ID_BASE, TUTORIAL_HUGE_RADIUS_UNITS, TUTORIAL_VERTICAL_SLACK_UNITS
)


def load_tutorial_objects(catalog_path: Path) -> dict[str, dict]:
    """MIF key -> placement for the rows of a zone's spawn catalog.

    The recorded zone script addresses objects by their MIF key
    (RunClientScript(hZone, "Key_Eff_M1_DemonGate", "Z36_Event002"),
    SetObjectActivate(hZone, "Key_Dev_M1_SCEBox1", 0)), so the driver needs the
    same key -> placement map the original server had. Keys are the MIF's first
    column and reached the catalog with mif_spawns.py.

    ``id`` is the world id the client knows the object by: NPC/MOB rows are
    spawned as entities (2000 + seq) and [DEVICE Info] rows as devices
    (101 + seq), which is what SetObjectActivate (S2C 0x6a) names.

    NPC rows without a MIF key (``None_Key``) never appear in the zone
    script, but they still spawn in the entry burst, so a keyless creature
    needs a synthetic ``name#seq`` registry key or combat cannot resolve
    its world id (the two corridor Wiverns, seq 4/5: live 061441 fought and
    killed both, 9634 damage each). Devices keep the old skip: no script
    addresses a keyless device by key, and the one named platform
    (TU_Step) rides the fixture's own device spawn instead.
    """
    catalog = json.loads(catalog_path.read_text())
    objects: dict[str, dict] = {}
    for kind, entries in (("device", catalog.get("devices", [])),
                          ("npc", catalog.get("npcs", []))):
        for entry in entries:
            key = entry.get("key")
            if kind == "npc" and (not key or key == "None_Key" or key in objects):
                base = f"{entry.get('name') or 'npc'}#{entry.get('seq', 0)}"
                key = base
                suffix = 1
                while key in objects:
                    suffix += 1
                    key = f"{base}#{suffix}"
            elif not key or key == "None_Key" or key in objects:
                continue
            if kind == "device":
                world_id = entry.get("worldId")
            else:
                world_id = TUTORIAL_ENTITY_ID_BASE + entry.get("seq", 0)
            objects[key] = {"name": entry.get("name", ""), "x": entry["x"], "z": entry["z"],
                            "y": entry.get("y", entry.get("height")),
                            "heading": entry.get("headingDegrees", 0), "id": world_id,
                            "row": entry.get("templateIndex"),
                            # [DEVICE Info] rows carry their table row in
                            # "row", not "templateIndex"; kept apart from
                            # "row" because device rows share numbers with
                            # heva_npc rows and must never read as creatures.
                            "deviceRow": entry.get("row") if kind == "device" else None}
    return objects


def load_tutorial_boxes(spec: dict, objects: dict[str, dict]) -> dict[str, dict]:
    """Bound collision boxes with the geometry of their own MIF row."""
    boxes: dict[str, dict] = {}
    for key in spec["bindings"]:
        placement = objects.get(key)
        if placement is None:
            continue
        box = {"x": placement["x"], "z": placement["z"], "y": placement["y"],
               "heading": placement["heading"], "dx": 0, "dy": 0, "dz": 0,
               "radius": None}
        match = TUTORIAL_BOX_DIMENSIONS.search(placement["name"])
        if match:
            box["dx"], box["dy"], box["dz"] = (int(value) for value in match.groups())
        else:
            # BBox_HUGE rows carry a shared weather PBM instead of a size.
            box["radius"] = TUTORIAL_HUGE_RADIUS_UNITS
        boxes[key] = box
    return boxes


def inside_tutorial_box(box: dict, x: int, z: int, y: int) -> bool:
    """Point-in-box test in the box's own frame (MIF heading = yaw degrees).

    The world delta is rotated into the box axes; heading-0 rows (the whole
    first corridor) are unaffected by the sign of that rotation, and
    qeon/tests/test_tutorial_triggers.py pins the choice so a runtime check
    against an elongated slanted box only has to flip one expression.
    """
    if box["radius"] is not None:
        return (x - box["x"]) ** 2 + (z - box["z"]) ** 2 <= box["radius"] ** 2
    if box["dy"] and abs(y - box["y"]) > box["dy"] / 2 + TUTORIAL_VERTICAL_SLACK_UNITS:
        return False
    radians = math.radians(box["heading"])
    cos, sin = math.cos(radians), math.sin(radians)
    dx = x - box["x"]
    dz = z - box["z"]
    local_x = dx * cos - dz * sin
    local_z = dx * sin + dz * cos
    return abs(local_x) <= box["dx"] / 2 and abs(local_z) <= box["dz"] / 2


