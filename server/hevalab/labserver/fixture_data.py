"""Fixture entry/quick-slot/skill-catalog helpers (moved verbatim)."""

from __future__ import annotations

import json
from pathlib import Path


def entry_spawn(fixture: list[dict]) -> tuple[int, int] | None:
    """(connection, mapId) of the fixture's world-entry 0x15 char-info frame.

    The mapId sits at body+38 of the 0x15 body (the same layout buildSpawn
    writes), so the fixture itself names the zone the client will load.
    """
    for step in fixture:
        for frame_hex in step.get("response_logical_frames", []):
            try:
                frame = bytes.fromhex(frame_hex)
            except ValueError:
                continue
            if len(frame) >= 6 + 40 and int.from_bytes(frame[2:4], "little") == 0x15:
                return step.get("connection", 1), int.from_bytes(frame[44:46], "little")
    return None


def load_quick_slots(path: Path) -> dict:
    """Read the action-bar catalog the fixture builder uses.

    Every item entry may name the bag item it mirrors (``bag``) and the effect
    it applies (``heal`` plus ``effect``: "hp" or "mp"). The bar keeps its own
    copy of the stack count, so the server has to know which bar entry to
    refresh after a use.

    ``learned`` is the character's own skill-record list (the 0x15 body block
    0x308 the client turns into skill-window command objects). ``owned`` is the
    owned-skill list in the order the client holds it (the 0x16 subtype-0xe0
    frame). The client's own cast frame (C2S 0x62) carries the index of the
    skill inside the owned list, so the server resolves a cast with
    ``owned[slot]`` and the skill's own row from ``skills`` (target type and
    range come from skill_list.xtb).
    """
    try:
        spec = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {"items": [], "byBag": {}, "skills": [], "learned": []}
    items = []
    by_bag = {}
    for item in spec.get("items", []):
        entry = {"kind": item.get("kind"), "index": item.get("index"),
                 "count": item.get("count", 0), "name": item.get("name"),
                 "heal": item.get("heal", 0), "effect": item.get("effect")}
        items.append(entry)
        bag = item.get("bag")
        if bag:
            by_bag[(int(bag["type"]), int(bag["content"]))] = entry
    skills = [{"id": int(skill.get("id", 0)), "name": skill.get("name"),
               "targetType": int(skill.get("targetType", 1) or 1),
               "range": int(skill.get("range", 0) or 0)}
              for skill in spec.get("skills", [])]
    learned = [int(value) for value in spec.get("learned", [])]
    owned = [int(value) for value in spec.get("owned", spec.get("learned", []))]
    # skillInfo holds the row facts of every owned skill (target type, range),
    # including the ones that are not on the bar.
    info = {int(key): value for key, value in (spec.get("skillInfo") or {}).items()}
    for skill in skills:
        info.setdefault(skill["id"], skill)
    return {"items": items, "byBag": by_bag, "skills": skills, "learned": learned,
            "owned": owned, "skillInfo": info}


def skill_for_slot(slots: dict, slot: int) -> dict | None:
    """The skill a cast frame used, from the index the client sent.

    C2S 0x62 body[0] is the index into the character's owned-skill list; the
    list order is the catalog's ``owned`` array, and the skill's own row
    (target type, range) comes from the catalog's ``skillInfo``.
    """
    owned = slots.get("owned") or slots.get("learned") or []
    if slot < 0 or slot >= len(owned):
        return None
    skill_id = owned[slot]
    row = (slots.get("skillInfo") or {}).get(skill_id) or {}
    return {"id": skill_id, "name": row.get("name"),
            "type": int(row.get("type", 0) or 0),
            "targetType": int(row.get("targetType", 1) or 1),
            "range": int(row.get("range", 0) or 0),
            "area": int(row.get("area", 0) or 0),
            "slot": slot}
