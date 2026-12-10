"""CurrentMap: the shared current-map state as a typed dict (Fase 2 Gate B).

Replaces the plain ``{"map_id": None}`` dict threaded through every
driver. It stays a dict subclass on purpose: nine writers assign
``map_state["map_id"]`` directly, tests assign plain dicts and assert
dict equality, and warps pull-syncs lazily from it. ``None`` keeps its
historical meaning of "unknown yet, tutorial-eligible", distinct
from the tutorial map id itself.
"""

from __future__ import annotations


class CurrentMap(dict):
    """Dict ``{"map_id": <int|None>}`` with attribute access to the id."""

    def __init__(self, map_id: int | None = None):
        super().__init__(map_id=map_id)

    @property
    def map_id(self) -> int | None:
        return self.get("map_id")

    @map_id.setter
    def map_id(self, value: int | None) -> None:
        self["map_id"] = value

    def is_tutorial_or_unknown(self) -> bool:
        from .constants import TUTORIAL_MAP_ID

        return self.get("map_id") in (None, TUTORIAL_MAP_ID)
