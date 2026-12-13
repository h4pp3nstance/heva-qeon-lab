"""Zone roaming driver: per-mob roam state, hostile AI advance, map-change re-arm, roam tick wire. Mixin for ZoneCombat; state lives on the ZoneCombat instance (see __init__/_init_roam_fields)."""

from __future__ import annotations

import math

from .constants import (
    TUTORIAL_MAP_ID, ZONE_ROAM_ATTACK_COOLDOWN_SECONDS,
    ZONE_ROAM_BODY_ALLOWANCE_UNITS, ZONE_ROAM_DEFENSE_SIGHT_UNITS,
    ZONE_ROAM_ENTER_GRACE_SECONDS, ZONE_ROAM_IDLE_MAX_SECONDS,
    ZONE_ROAM_IDLE_MIN_SECONDS, ZONE_ROAM_LEASH_UNITS,
    ZONE_ROAM_RUN_FALLBACK, ZONE_ROAM_SIGHT_UNITS,
    ZONE_ROAM_STREAM_RANGE_UNITS, ZONE_ROAM_TICK_SECONDS,
    ZONE_ROAM_WALK_FALLBACK, ZONE_ROAM_WANDER_MAX_UNITS,
    ZONE_SPIRAL_ANGLE,
)
from .mob import advance_toward
from .proto import pack_position
from .zone_mobs import _load_scene_mobs


class RoamMixin:
    @staticmethod
    def _init_roam_fields(mob: dict) -> None:
        """Roaming state defaults for one mob dict (construction + re-arm)."""
        mob.setdefault("home_x", mob.get("x", 0))
        mob.setdefault("home_z", mob.get("z", 0))
        mob.setdefault("y", 0)
        mob.setdefault("radius", 0.0)
        mob.setdefault("range", 0.0)
        mob.setdefault("walk", 0.0)
        mob.setdefault("run", 0.0)
        mob.setdefault("ai", "")
        mob.setdefault("rx", float(mob.get("x", 0)))
        mob.setdefault("rz", float(mob.get("z", 0)))
        mob.setdefault("dest_x", None)
        mob.setdefault("dest_z", None)
        mob.setdefault("leg_from_x", mob["rx"])
        mob.setdefault("leg_from_z", mob["rz"])
        mob.setdefault("leg_started", 0.0)
        mob.setdefault("leg_duration", 0.0)
        mob.setdefault("next_wander", (mob.get("id", 0) % 7) * 0.9)
        mob.setdefault("aggro", False)
        mob.setdefault("last_attack", 0.0)
        mob.setdefault("last_corr", 0.0)

    # -- roaming tick (NATIVE-ROAMING.md) --
    @staticmethod
    def _hostile_ai(ai: str) -> bool:
        """First-strike AI ids from heva_npc c28 / list_newai.xtb.

        Defense ids (AI_MON_Defense*, AI_BOSS_Defense*) stay non-aggressive
        even when the row's job column says 선공; they aggro by taking a hit.
        """
        return "Attack" in ai or "ARENA" in ai or ai.startswith("AI_MON_FAST")

    @staticmethod
    def _mob_speed(mob: dict, run: bool) -> float:
        speed = float(mob.get("run" if run else "walk") or 0)
        if speed <= 0:
            speed = ZONE_ROAM_RUN_FALLBACK if run else ZONE_ROAM_WALK_FALLBACK
        return speed

    def _mob_advance(self, mob: dict, now: float, tx: float, tz: float,
                     speed: float) -> tuple[float, float, bool]:
        """Step the logical position toward (tx, tz) at `speed` for the
        elapsed tick interval. Returns (x, z, arrived)."""
        last = mob.setdefault("roam_last_tick", now)
        mob["roam_last_tick"] = now
        dt = max(0.0, now - last)
        if math.hypot(tx - mob["rx"], tz - mob["rz"]) <= 0:
            return mob["rx"], mob["rz"], True
        arrived_x, arrived_z, arrived = advance_toward(
            mob["rx"], mob["rz"], tx, tz, speed, dt)
        mob["rx"], mob["rz"] = arrived_x, arrived_z
        # Mirror the logical position into x/z (the tutorial driver does
        # the same): swing fallback and skill targeting measure distance
        # to x/z, so a mob that wandered/chased away from its spiral
        # spawn point must not stay hittable at the spawn point
        # (run 100323: hits landed from 952 units).
        mob["x"], mob["z"] = int(round(mob["rx"])), int(round(mob["rz"]))
        return mob["rx"], mob["rz"], arrived

    def _roam_send(self, mob: dict, heading: int, wires: list,
                   final: bool = False) -> bool:
        """One S2C 0x49 position step at the mob's current logical
        position (0x46 stop frame when final).

        Zone roam moved off MoveTo transports (0x47 legs rejected by
        nav validation, 0x4d orders crashing boot probes inside
        MoveTo's ground snap): 0x49 snaps + walk anim with no nav
        validation in between, the broadcast shape other players use.
        The server interpolates at row speed and streams every tick,
        so smoothness is cadence x speed (0.05 s ticks now).
        """
        body = (int(mob["id"]).to_bytes(2, "little")
                + pack_position(int(round(mob["rx"])), int(round(mob["rz"])),
                                int(mob.get("y") or 0), heading)
                + b"\x00\x00")
        try:
            reply = self.worker.build({"kind": "encode", "frames": [
                {"proto": 0x46 if final else 0x49, "body_hex": body.hex()}]})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_roam_failed", "target": mob["key"],
                         "error": str(error)})
            return False
        wire = reply.get("wire")
        if wire is None and reply.get("response_hex"):
            wire = bytes.fromhex(reply["response_hex"])
        if wire is None:
            return False
        wires.append(wire)
        mob["roam_heading"] = heading
        return True

    def _rearm_if_map_changed(self) -> None:
        """Swap the mob table when the shared map_state moved to a new map.

        Combat used to arm once at startup for the fixture/resume map, so a
        portal warp into a monster zone (or a resume under a character
        other than the startup heuristic's first pick) left the new zone
        with no ticking driver at all. map_state is updated by the entry,
        warp and persistence paths before the client plays in the new map;
        the next answer/tick adopts that map's table and restarts the
        entry grace. The tutorial map always clears the table (its own
        driver owns map 36).
        """
        if self.map_state is None:
            return
        map_id = self.map_state.get("map_id")
        if map_id is None:
            return
        map_id = int(map_id)
        if self._armed_map_id is None:
            self._armed_map_id = map_id  # hand-built drivers keep their mobs
            return
        if map_id == self._armed_map_id:
            return
        if map_id == TUTORIAL_MAP_ID:
            scene_name, mobs = None, {}
        else:
            scene_name, mobs = _load_scene_mobs(map_id, self._scenes_path,
                                                self._stats_path)
        self._armed_map_id = map_id
        self.scene = scene_name
        if scene_name is not None:
            # The respawn point follows the last entered scene: dying in
            # the resumed/warped zone re-enters that zone (and snapshot
            # keeps its map), instead of the startup fixture's town
            # (run 100323: beach death respawned Pirke and overwrote the
            # saved Kai Bird's Nest point at disconnect).
            self.respawn_scene = scene_name
        self.mobs = mobs
        for mob in mobs.values():
            self._init_roam_fields(mob)
        self.countered = set()
        self._roam_armed = False
        self._player_xz = None
        self._first_player_at = None
        self.record({"kind": "zone_combat_rearm", "map_id": map_id,
                     "scene": scene_name, "mobs": len(mobs)})

    def _roam_tick(self, now: float | None = None) -> list[tuple[str, bytes]]:
        """One roaming step over every living creature; (label, wire) pairs."""
        if now is None:
            now = self.clock()
        self._rearm_if_map_changed()
        move_wires: list[bytes] = []
        bite_wires: list[tuple[str, bytes]] = []
        player = self._player_xz
        if player is None or (self._first_player_at is not None
                              and now - self._first_player_at
                              < ZONE_ROAM_ENTER_GRACE_SECONDS):
            # Entry grace: stream nothing until the client reports a
            # position and settles (async model loads after the resume
            # bundle); freeze logical clocks meanwhile.
            for mob in self.mobs.values():
                if "roam_last_tick" in mob:
                    mob["roam_last_tick"] = now
            return []
        if not self._roam_armed:
            # First live tick: re-stagger first legs from NOW, not from
            # connection accept (which predates the entry bundle), so
            # they do not all fire in one burst after the grace.
            self._roam_armed = True
            for mob in self.mobs.values():
                if mob.get("dest_x") is None:
                    mob["next_wander"] = (now + ((mob.get("id", 0) * 37) % 50) / 10.0
                                          + 1.0)
        for mob in self.mobs.values():
            if mob.get("hp", 1) <= 0 or mob.get("dead"):
                continue
            if (player is not None
                    and math.hypot(mob["rx"] - player[0], mob["rz"] - player[1])
                    > ZONE_ROAM_STREAM_RANGE_UNITS):
                # Outside the streamed area: freeze the logical clock
                # so re-entry does not jump by the whole absence.
                mob["roam_last_tick"] = now
                continue
            x, z = float(mob["rx"]), float(mob["rz"])
            home_x, home_z = float(mob["home_x"]), float(mob["home_z"])
            if self.dead:
                mob["aggro"] = False
            if (mob.get("aggro")
                    and math.hypot(x - home_x, z - home_z) > ZONE_ROAM_LEASH_UNITS):
                # Leash break: walk home as a wander leg (below), HP
                # resets on arrival via the boot-death style respawn
                # paths elsewhere; aggro simply drops here.
                mob["aggro"] = False
                mob["dest_x"], mob["dest_z"] = home_x, home_z
            if not mob.get("aggro") and player is not None and not self.dead:
                # Hostile AI aggros at full sight; Defense AI only inside
                # the short lab sight (ZONE_ROAM_DEFENSE_SIGHT_UNITS) —
                # beach pools are all Defense, so without it no zone mob
                # ever starts a fight.
                ai_name = str(mob.get("ai") or "")
                sight = None
                if self._hostile_ai(ai_name):
                    sight = ZONE_ROAM_SIGHT_UNITS
                elif "Defense" in ai_name:
                    sight = ZONE_ROAM_DEFENSE_SIGHT_UNITS
                if (sight is not None
                        and math.hypot(x - player[0], z - player[1]) <= sight):
                    mob["aggro"] = True
                    self.record({"kind": "zone_roam_aggro", "scene": self.scene,
                                 "target": mob["key"], "world_id": mob["id"],
                                 "ai": mob.get("ai")})
            if mob.get("aggro") and player is not None and not self.dead:
                reach = (float(mob.get("range") or 0)
                         + ZONE_ROAM_BODY_ALLOWANCE_UNITS)
                speed = self._mob_speed(mob, True)
                x, z, _arrived = self._mob_advance(
                    mob, now, player[0], player[1], speed)
                mob["dest_x"], mob["dest_z"] = float(player[0]), float(player[1])
                if math.hypot(x - player[0], z - player[1]) > reach:
                    heading = int(round(math.degrees(
                        math.atan2(player[0] - x, player[1] - z)))) % 360
                    self._roam_send(mob, heading, move_wires)
                    continue
                if now - mob.get("last_attack", 0.0) >= ZONE_ROAM_ATTACK_COOLDOWN_SECONDS:
                    mob["last_attack"] = now
                    self._bite(mob, "zone_roam_attack", sink=bite_wires)
                mob["roam_last_tick"] = now
                continue
            # Wander: ping-pong between pool centre and a ring point inside
            # the pool (golden-angle rotation per leg). The old destination
            # was the mob's own spiral spawn point, <=240 units from home,
            # which read as standing still; ring points stay inside the
            # MIF pool radius the server itself declares walkable.
            if mob.get("dest_x") is None:
                if now < mob.get("next_wander", 0.0):
                    mob["roam_last_tick"] = now
                    continue
                if float(mob.get("radius") or 0) > 0:
                    if math.hypot(x - home_x, z - home_z) > 1.0:
                        dx, dz = home_x, home_z
                    else:
                        steps = int(mob.get("wander_steps", 0)) + 1
                        mob["wander_steps"] = steps
                        ring = min(float(mob.get("radius") or 0) * 0.75,
                                   ZONE_ROAM_WANDER_MAX_UNITS)
                        angle = (int(mob.get("id", 0)) + steps) * ZONE_SPIRAL_ANGLE
                        dx = home_x + ring * math.cos(angle)
                        dz = home_z + ring * math.sin(angle)
                else:
                    dx, dz = x, z
                if math.hypot(dx - x, dz - z) <= 1.0:
                    mob["next_wander"] = now + self.rng.uniform(
                        ZONE_ROAM_IDLE_MIN_SECONDS, ZONE_ROAM_IDLE_MAX_SECONDS)
                    mob["roam_last_tick"] = now
                    continue
                mob["dest_x"], mob["dest_z"] = dx, dz
                self.record({"kind": "zone_roam", "scene": self.scene,
                             "target": mob["key"], "world_id": mob["id"],
                             "dest": [round(dx), round(dz)], "run": False})
            speed = self._mob_speed(mob, False)
            x, z, arrived = self._mob_advance(
                mob, now, float(mob["dest_x"]), float(mob["dest_z"]), speed)
            if arrived:
                mob["dest_x"] = mob["dest_z"] = None
                mob["next_wander"] = now + self.rng.uniform(
                    ZONE_ROAM_IDLE_MIN_SECONDS, ZONE_ROAM_IDLE_MAX_SECONDS)
                self._roam_send(mob, int(mob.get("roam_heading", 0)),
                                move_wires, final=True)
            else:
                heading = int(round(math.degrees(math.atan2(
                    float(mob["dest_x"]) - x, float(mob["dest_z"]) - z)))) % 360
                self._roam_send(mob, heading, move_wires)
        moves = [(f"zone:roam:{index}", wire)
                 for index, wire in enumerate(move_wires)]
        return moves + bite_wires

    def _roam_tick_wire(self, generation: int | None = None) -> bytes | None:
        """DeferredReplies callable: reschedule, then emit this step's wires."""
        if generation is not None and generation != self._roam_generation:
            return None
        if self.schedule is not None:
            self.schedule(ZONE_ROAM_TICK_SECONDS, "zone:roam",
                          lambda: self._roam_tick_wire(generation))
        pairs = self._roam_tick()
        wires = [wire for _label, wire in pairs if wire]
        return b"".join(wires) if wires else None
