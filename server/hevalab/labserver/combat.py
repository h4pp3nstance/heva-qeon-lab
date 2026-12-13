"""Combat domain: re-exports SkillResponder, ZoneCombat, and zone mob
loading from their split modules. Kept so existing imports from
``labserver.combat`` keep working unchanged."""

from __future__ import annotations

from .damage import damage_roll, monster_bite_damage, zone_damage_roll  # noqa: F401  (re-exported)
from .position import PositionSamples  # noqa: F401  (re-exported)
from .progression import LEVELUP_TAIL, load_level_thresholds, step_level  # noqa: F401  (re-exported for compatibility)
from .skill_responder import (  # noqa: F401
    SkillResponder, _status_numbers, buff_probe_mode, buff_sync_hp,
    buff_sync_mp, skill_status_slots, skill_status_values,
)
from .zone_combat import RESPAWN_REQUEST_OPCODE, ZoneCombat, open_zone_combat  # noqa: F401
from .zone_mobs import (  # noqa: F401
    _load_scene_mobs, load_zone_mobs, map_id_for_scene, scene_name_for_map,
    zone_mob_position,
)
