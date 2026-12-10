"""Shared mob movement math and counter pacing (Fase 5b).

The zone and tutorial drivers keep different transports (0x49 stream
vs 0x4d chase orders) and different aftermaths, so only the pure
pieces are shared here: stepping a logical position toward a target
for one tick interval, and counter-hit pacing arithmetic. Record
keys, rounding, and tick bookkeeping stay in each driver adapter.
"""

from __future__ import annotations

import math


def advance_toward(x: float, z: float, tx: float, tz: float,
                   speed: float, dt: float) -> tuple[float, float, bool]:
    """Step (x, z) toward (tx, tz) at `speed` for `dt` seconds.

    Returns (new_x, new_z, arrived). Arrival clamps exactly onto the
    target; a non-positive step leaves the position unchanged.
    """
    dx, dz = tx - x, tz - z
    dist = math.hypot(dx, dz)
    if dist <= 0:
        return x, z, True
    step = speed * dt
    if step >= dist:
        return float(tx), float(tz), True
    if step > 0:
        return x + dx / dist * step, z + dz / dist * step, False
    return x, z, False


def counter_pacing(max_hp: int, fallback_damage: int, *,
                   lab_threshold_hp: int, floor_value: int,
                   damage_divisor: int | None = None,
                   damage_per_9869: int | None = None,
                   scripted_damage: int | None = None) -> tuple[int, int]:
    """Counter-hit damage and the survival floor for one driver.

    One formula shape, two historical parameterisations:
    zone combat takes ``max_hp // damage_divisor`` (10) with an
    optional scripted whole-pool probe value; the tutorial takes
    ``max_hp * damage_per_9869 // 9869`` (59 per 9869 pool, sized
    from the live tutorial capture). At or below the lab pool size
    both drivers return (fallback_damage, floor_value); above it the
    floor is a third of the pool.
    """
    if scripted_damage:
        return int(scripted_damage), 0
    if max_hp <= lab_threshold_hp:
        return fallback_damage, floor_value
    if damage_per_9869 is not None:
        damage = max(1, max_hp * damage_per_9869 // 9869)
    elif damage_divisor is not None:
        damage = max(1, max_hp // damage_divisor)
    else:
        raise ValueError("counter_pacing needs damage_divisor or damage_per_9869")
    return damage, max(1, max_hp // 3)
