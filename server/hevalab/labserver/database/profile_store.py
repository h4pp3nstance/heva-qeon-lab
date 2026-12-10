"""Profile persistence seam (Fase 2 Gate A of the modular refactor).

Owns the versioned JSON profile format (state v3): validation,
v1/v2 migration-on-load, and atomic whole-file saves. The Persistence
facade keeps every existing behaviour (locking, session state, wire
building) and delegates only storage to a store object implementing
the ProfileStore protocol, so the Fase 7 SQLite backend can slot in
behind the same load/save dict contract without touching handlers.

The JSON backend preserves the historical file bytes exactly:
``json.dumps(state, indent=2) + "\\n"`` written to a fixed ``.tmp``
sibling and ``os.replace``d over the target.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol

STATE_VERSION = 3
HEADER_BYTES = 0x10
RECORD_ITEM_BYTES = 0x6C
SPAWN_POSITION_BYTES = 8


class ProfileStore(Protocol):
    """Whole-state load/save contract shared by the JSON and (Fase 7) SQLite backends."""

    def load(self) -> dict:
        """Return the validated v3 state dict (empty profile when absent)."""
        ...

    def save(self, state: dict) -> None:
        """Persist the whole state dict atomically."""
        ...


def default_state() -> dict:
    return {"version": STATE_VERSION, "characters": []}


def _validate_character(character: object) -> dict:
    if not isinstance(character, dict):
        raise ValueError("profile character must be an object")
    for key in ("id", "name", "level", "header", "items"):
        if key not in character:
            raise ValueError(f"profile character misses {key!r}")
    if not isinstance(character["name"], str) or not character["name"]:
        raise ValueError("profile character name must be non-empty")
    if len(bytes.fromhex(character["header"])) != HEADER_BYTES:
        raise ValueError("profile header must be 16 bytes")
    if len(bytes.fromhex(character["items"])) != RECORD_ITEM_BYTES:
        raise ValueError("profile items must be 108 bytes")
    character["world"] = _validate_world(character.get("world"))
    return character


def _validate_world(world: object) -> dict | None:
    if world is None:
        return None
    if not isinstance(world, dict):
        raise ValueError("profile world must be an object or null")
    if world.get("position") is not None:
        if len(bytes.fromhex(world["position"])) != SPAWN_POSITION_BYTES:
            raise ValueError("profile position must be 8 bytes")
    for key in ("slots", "cash_slots"):
        if not isinstance(world.get(key, {}), dict):
            raise ValueError(f"profile world {key} must be an object")
    if not isinstance(world.get("headers", []), list):
        raise ValueError("profile world headers must be a list")
    if not isinstance(world.get("owned_skills", []), list):
        raise ValueError("profile world owned_skills must be a list")
    quests = world.get("quests")
    if quests is not None:
        if not isinstance(quests, dict):
            raise ValueError("profile world quests must be an object")
        active = quests.get("active", [])
        completed = quests.get("completed", [])
        if not isinstance(active, list) or not isinstance(completed, list):
            raise ValueError("profile world quests active/completed must be lists")
        for item in active:
            if not isinstance(item, dict) or "slot" not in item or "row" not in item:
                raise ValueError("profile world quests active entries need slot/row")
    return world


def load_state(path: Path) -> dict:
    if not path.is_file():
        return default_state()
    raw = json.loads(path.read_text())
    version = raw.get("version")
    characters = raw.get("characters")
    if not isinstance(characters, list):
        raise ValueError("profile characters must be a list")
    characters = [dict(character) if isinstance(character, dict) else character
                  for character in characters]
    if version == 1:
        # v1 stored only the character list; world restore arrived in v2.
        version = STATE_VERSION
    elif version == 2:
        # v2 kept one shared world for the whole profile. It belonged to the
        # character that was played, which the file cannot tell; the first
        # character gets it and the others start fresh (tutorial).
        world = raw.get("world")
        if characters and world is not None:
            characters[0].setdefault("world", world)
        version = STATE_VERSION
    if version != STATE_VERSION:
        raise ValueError(f"unsupported profile version: {version!r}")
    return {"version": STATE_VERSION,
            "characters": [_validate_character(c) for c in characters]}


class JsonProfileStore:
    """The historical JSON backend: validated load, atomic whole-file save."""

    def __init__(self, state_path: Path):
        self.state_path = state_path

    def load(self) -> dict:
        return load_state(self.state_path)

    def save(self, state: dict) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, indent=2) + "\n")
        os.replace(temporary, self.state_path)
