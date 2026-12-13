"""Shared damage rolls (Fase 5b extraction from combat.py).

Both rolls mutate the creature record and decide killing against the
remaining pool before write-back, so a hit exactly equal to the
remaining HP kills. ``damage_roll`` is the tutorial pacing shape
(a third of the creature pool per accepted hit); ``zone_damage_roll``
is the fitted Cal_Damage shape with the optional third-of-pool lab cap.
Signatures and arithmetic are verbatim from combat.py.
"""

from __future__ import annotations

from .constants import ZONE_ATTACK_MAX_EXCLUSIVE, ZONE_ATTACK_MIN
from .formula import attack_total, basic_attack_damage
from .proto import attack_damage


def damage_roll(monster: dict) -> tuple[int, bool]:
    """The one hit a driver takes off a creature, shared by tutorial and zone.

    Killing is decided against the remaining pool BEFORE it is written back,
    so a hit exactly equal to the remaining HP kills. The 0x4e swing frame and
    the 0x66 skill frame are built from this same roll.

    Tutorial pacing only: a third of the creature's own maximum, so exactly
    three accepted swings kill it — the live tutorial's GM-controlled swings
    on the Statue of Despair ran 879+870+79 = 1828. The open world does NOT
    use this shape; ``ZoneCombat`` rolls the client's own Cal_Damage fit
    (see ``formula.py``). Note the fitted formula on a level-58 goblin
    (defence 792) floors at 10% of the roll — around 19 damage — so the
    open-world shape would need hundreds of tutorial swings.
    """
    damage = min(attack_damage(monster["max_hp"]), monster["hp"])
    killing = damage >= monster["hp"]
    monster["hp"] -= damage
    return damage, killing


def zone_damage_roll(monster: dict, rng, max_damage: int | None = None) -> tuple[int, bool]:
    """The one zone hit, from the client's own Cal_Damage (see formula.py).

    Rolls the fitted attacker power (ZONE_ATTACK_MIN..MAX), subtracts half the
    creature's physical defence (heva_npc.xtb column 18), applies the 10%
    floor, and clamps to the remaining pool so a hit exactly equal to it
    still kills — the same bookkeeping ``damage_roll`` does. ``rng`` is the
    driver's injected Random, so replays stay deterministic like shop.rng.

    ``max_damage`` is the lab pacing cap ZoneCombat passes (a third of the
    pool): the fitted roll against the beach's weakest rows (echinoid
    81 HP vs a 189+ attack span) otherwise one-shots every first hit, so no
    creature ever survives to chase or counter in a manual session. Strong
    rows whose fitted roll sits under the cap are unchanged.
    """
    atk = attack_total(rng, ZONE_ATTACK_MIN, ZONE_ATTACK_MAX_EXCLUSIVE)
    damage = basic_attack_damage(atk, monster.get("def") or 0)
    if max_damage is not None:
        damage = min(damage, max_damage)
    damage = min(damage, monster["hp"])
    killing = damage >= monster["hp"]
    monster["hp"] -= damage
    return damage, killing


def monster_bite_damage(monster: dict, defense: int = 0) -> int | None:
    """One creature bite on the player, from the client's Cal_Damage.

    The attack total is the creature row's physical attack (heva_npc
    column 12, carried as ``atk`` by npc-stats.json); there is no roll
    span in the client data for creature objects, so the column value
    itself is the total. ``defense`` is the player's physical defence:
    the lab has no proven derivation for it (no DEF column in
    list_level.xtb, statHead words are unmapped, vitals carry no def),
    so callers pass 0 and the result reads as the Cal_Damage ceiling
    for that row — echinoid/crab (atk 12) bite for at most 12 before
    defence. Returns None when the row carries no attack value, so
    drivers fall back to their pacing arithmetic.
    """
    atk = int(monster.get("atk") or 0)
    if atk <= 0:
        return None
    return basic_attack_damage(atk, defense)
