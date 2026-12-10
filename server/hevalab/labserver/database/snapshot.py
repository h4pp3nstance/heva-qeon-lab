"""WorldSnapshot: typed view of one character's world dict (Fase 2 Gate A).

The JSON world is deliberately partial: absent keys mean "keep the
fixture/entry value" while present-but-empty/zero means "clear it"
(entry patching and apply_world both depend on the distinction), and
``sp`` absent means "seed from the recorded entry" while present 0
means broke. A plain dataclass with defaults would destroy that, so
the snapshot carries an explicit ``present`` frozenset: only present
keys are written back by ``to_dict``. Unknown keys ride in ``extra``
and survive round-trips untouched.

``bool(snapshot)`` mirrors the historical ``bool(world_dict)``:
an empty snapshot (no present keys, no extras) is falsy, matching
``has_world()`` on an empty dict.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

FIELD_ORDER = (
    "position", "map_id", "gold", "cash", "headers", "slots",
    "cash_slots", "clone_worn", "clone_storage", "owned_skills",
    "exp", "sp", "quests", "vitals", "worn", "appearance",
)
_KNOWN = frozenset(FIELD_ORDER)
_MUTABLE = frozenset({"headers", "slots", "cash_slots", "clone_worn",
                      "clone_storage", "owned_skills", "quests", "vitals", "worn"})


@dataclass
class WorldSnapshot:
    present: frozenset = frozenset()
    extra: dict = field(default_factory=dict)
    gold: int | None = None
    cash: int | None = None
    exp: int | None = None
    sp: int | None = None
    map_id: int | None = None
    position: str | None = None
    headers: list | None = None
    slots: dict | None = None
    cash_slots: dict | None = None
    clone_worn: dict | None = None
    clone_storage: dict | None = None
    owned_skills: list | None = None
    quests: dict | None = None
    vitals: dict | None = None
    worn: dict | None = None
    appearance: int | None = None

    def __bool__(self) -> bool:
        return bool(self.present or self.extra)

    @classmethod
    def from_dict(cls, world: dict | None) -> "WorldSnapshot | None":
        if world is None:
            return None
        values = {}
        for key in FIELD_ORDER:
            if key in world:
                value = world[key]
                values[key] = copy.deepcopy(value) if key in _MUTABLE else value
        return cls(
            present=frozenset(k for k in world if k in _KNOWN),
            extra={k: copy.deepcopy(v) for k, v in world.items() if k not in _KNOWN},
            **values,
        )

    def to_dict(self) -> dict:
        out = copy.deepcopy(self.extra)
        for key in FIELD_ORDER:
            if key in self.present:
                value = getattr(self, key)
                out[key] = copy.deepcopy(value) if key in _MUTABLE else value
        return out

    def set(self, **values) -> None:
        """Set fields and mark them present (the only way keys are added)."""
        for key, value in values.items():
            if key not in _KNOWN:
                raise KeyError(f"unknown world field {key!r}")
            setattr(self, key, value)
            self.present = self.present | {key}
