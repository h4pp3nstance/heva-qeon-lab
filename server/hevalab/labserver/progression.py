"""Progression pure math (Fase 5a): level thresholds and EXP stepping.

Extracted from combat.py, where ``load_level_thresholds`` and the
level-up loop used to live (quest imported both from combat, the one
cross-domain edge this module removes). The pure step/apply helpers
carry no frame building or persistence: drivers keep their own
frame/persist orchestration and failure semantics, calling
``step_level`` per level so a failed frame build stops exactly where
it always did, and ``apply_exp`` for callers that want the whole
computation at once (tests, future services).

Threshold indexing is historical and must not shift: row N of
list_level.xtb describes the N -> N+1 transition, row 0 stays 0, and
the loop bound is ``level + 1 < len(thresholds)`` with the threshold
read at ``thresholds[level]``.
"""

from __future__ import annotations

from pathlib import Path

from .common.xtb import get_xtb_store
from .constants import TABLES
from .tables import read_xtb

LEVELUP_TAIL = bytes(9)


def load_level_thresholds(path: Path = TABLES / "list_level.xtb") -> list[int]:
    """EXP needed from level N to N+1 (list_level.xtb column 요구경험치).

    Row N describes the N -> N+1 transition; rows 1..29 sum to 8.868.730,
    exactly the L1->30 total in LEVELING-30.md. Row 0 is empty and stays 0.
    """
    if Path(path).parent == TABLES:
        rows = get_xtb_store(TABLES).rows(Path(path).name)
    else:
        rows = read_xtb(path)["rows"]
    thresholds = []
    for row in rows:
        try:
            thresholds.append(int(row[0]))
        except (ValueError, IndexError):
            thresholds.append(0)
    return thresholds


def step_level(level: int, exp: int, thresholds: list[int],
               *, positive_only: bool = False) -> tuple[int, int] | None:
    """One level-up step, or None when no further level is earned.

    ``positive_only`` encodes the quest driver's historical guard
    (a zero threshold stops it); the combat driver never had that
    guard and walks through zero thresholds up to the table bound.
    """
    if level + 1 >= len(thresholds):
        return None
    cost = thresholds[level]
    if positive_only and cost <= 0:
        return None
    if exp < cost:
        return None
    return level + 1, exp - cost


def apply_exp(level: int, exp: int, gain: int, thresholds: list[int],
              *, positive_only: bool = False) -> tuple[int, int, list[int]]:
    """Apply an EXP gain purely: (new_level, remainder, levels_gained)."""
    exp += int(gain)
    gained: list[int] = []
    while True:
        stepped = step_level(level, exp, thresholds, positive_only=positive_only)
        if stepped is None:
            return level, exp, gained
        level, exp = stepped
        gained.append(level)
