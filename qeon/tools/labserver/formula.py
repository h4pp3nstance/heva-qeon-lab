"""The basic-attack damage formula, taken from the client's own AngelScript.

Source of truth: ``extracted/core/script/heva_formula.as`` (lines 139-154),
``Cal_Damage(iAtk, iDef, fBalance)``, the only basic-attack path that survives
the live-evidence fit:

    iTot     = GetPhysicalMinAtkPOW(i) + RANDOM(GetPhysicalMaxAtkPOW(i) - min)
               (RANDOM(n) spans [0, n-1], so iTot is in [min, max-1])
    floorMin = iTot / 10            # 10% of the rolled attack power
    damage   = (iTot - GetPhysicalDefPOW(defender) * 0.5) * fBalance
    if damage < floorMin: damage = floorMin

Why this variant and not ``new_formula.as`` (``ATK - DEF / 3``): the 25 Oct
live capture (``captures/sesi-referensi``, reference character
level 24 vs two beach-goblin rows, 144 flag-0 hits) lets the defender defence come
from ``data/heva_npc.xtb`` column 18 (방어력): row 100 = 197, row 101 = 258.
Adding DEF*0.5 back to every hit puts rows 100 and 101 on the *same* implied
attack-power span [188.5..205]; adding DEF/3 instead leaves an 8-point
displacement between the rows a single attacker cannot produce. So half
defence wins and ``fBalance`` (the LvB factor the script receives from its
host) reads ~1.0 over the observed 24-vs-30 level gap.

Monster defence is dumped into ``qeon/catalog/npc-stats.json`` by
``npc_stats.ts`` (column 18). The attacker profile below is fitted, not
modelled: the lab does not carry a weapon/equipment sheet yet, so it borrows
the level-24 character's span until M4 lands that modelling.
"""

from __future__ import annotations

import math


def attack_total(rng, atk_min: int, atk_max_exclusive: int) -> int:
    """iTot = GetPhysicalMinAtkPOW + RANDOM(max - min), the script's own roll."""
    return atk_min + rng.randrange(atk_max_exclusive - atk_min)


def basic_attack_damage(atk_total: int, defense: int,
                        balance: float = 1.0) -> int:
    """Cal_Damage with the fitted balance: (ATK - DEF*0.5)*LvB, 10% floor."""
    damage = (atk_total - defense * 0.5) * balance
    floor_min = int(math.floor(atk_total / 10.0))
    if damage < floor_min:
        damage = floor_min
    return max(1, int(math.floor(damage)))
