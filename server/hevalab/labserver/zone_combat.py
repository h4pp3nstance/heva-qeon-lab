"""Zone combat domain: ZoneCombat driver and open_zone_combat factory
(moved verbatim from combat.py)."""

from __future__ import annotations

import json
import math
import os
import random
import struct
import threading
import time
from pathlib import Path

from .constants import (
    LAB_PLAYER_WORLD_ID, SKILL_CAST_OPCODE, SKILL_TARGET_CAST_OPCODE,
    TUTORIAL_COUNTER_FLOOR, TUTORIAL_LAB_PLAYER_HP, TUTORIAL_MAP_ID,
    TUTORIAL_NPC_STATS, TUTORIAL_SWING_LEGACY_OPCODE, TUTORIAL_SWING_OPCODE,
    TUTORIAL_TARGET_OFFSET, TUTORIAL_TARGET_OPCODE, ZONE_COMBAT_RANGE_UNITS,
    ZONE_COUNTER_DAMAGE, ZONE_ROAM_ATTACK_COOLDOWN_SECONDS,
    ZONE_ROAM_BODY_ALLOWANCE_UNITS, ZONE_ROAM_DEFENSE_SIGHT_UNITS,
    ZONE_ROAM_ENTER_GRACE_SECONDS, ZONE_ROAM_IDLE_MAX_SECONDS,
    ZONE_ROAM_IDLE_MIN_SECONDS, ZONE_ROAM_LEASH_UNITS,
    ZONE_ROAM_RUN_FALLBACK, ZONE_ROAM_SIGHT_UNITS,
    ZONE_ROAM_STREAM_RANGE_UNITS, ZONE_ROAM_TICK_SECONDS,
    ZONE_ROAM_WALK_FALLBACK, ZONE_ROAM_WANDER_MAX_UNITS, ZONE_SCENES,
    ZONE_SPIRAL_ANGLE,
)
from .common.catalog_files import get_file_catalog
from .damage import monster_bite_damage, zone_damage_roll
from .fixture_data import entry_spawn
from .mob import advance_toward, counter_pacing as _shared_counter_pacing
from .position import PositionSamples
from .progression import LEVELUP_TAIL, load_level_thresholds, step_level
from .proto import pack_position, parse_position_frame, unpack_position
from .session import log
from .skill_responder import SkillResponder
from .zone_mobs import _load_scene_mobs, map_id_for_scene


RESPAWN_REQUEST_OPCODE = 0x3B


class ZoneCombat(PositionSamples):
    """Answer swings in a zone the tutorial driver does not own.

    Map 36 runs the tutorial's own box script; every other zone still has to
    move a bar when the player swings. Neither combatant's hit points travel on
    the wire, so the swing only becomes visible through S2C 0x4e and a kill
    only through S2C 0x5a -- exactly as the live capture showed. Damage is the
    same one-third pacing the tutorial uses, since the lab attacker has no real
    stat sheet to derive the retail formula from.

    The zone's quest layer is not restored, so no death event is raised here;
    quests that react to a kill belong to the zone script work of that map.
    """

    def __init__(self, worker, connection: int, scene: str, mobs: dict[int, dict],
                 log_path: Path, log_event, vitals: dict | None = None,
                 rng=None, clock=time.monotonic, respawn_scene: str | None = None,
                 entry_state=None, counter_damage: int | None = None,
                 map_state: dict | None = None, clone_provider=None,
                 armed_map_id: int | None = None,
                 scenes_path: Path = ZONE_SCENES,
                 stats_path: Path = TUTORIAL_NPC_STATS):
        self.worker = worker
        self.connection = connection
        self.scene = scene
        self.mobs = mobs
        # Test hook: a fixed counter hit (the live pacing is a tenth of the pool).
        self.counter_damage = counter_damage
        self.map_state = map_state
        # Warp re-arm (10 Des): the map this driver is armed for. None means
        # the caller built the mob table by hand (tests), and the first
        # map_state value is adopted without swapping mobs.
        self._armed_map_id = armed_map_id
        self._scenes_path = scenes_path
        self._stats_path = stats_path
        # Death/respawn wiring: the scene to re-enter and the live wallet/bag
        # copy the entry re-asserts (None keeps the flow to the XP notice).
        self.respawn_scene = respawn_scene
        self.entry_state = entry_state
        self.dead = False
        # Running total experience, because S2C 0x5a carries the new total and
        # never the delta; the client prints the difference itself.
        self.exp = 0
        # The player's hit points (the shop's shared pool when there is one) and
        # the creatures that already answered, so each one bites once.
        self.vitals = vitals if vitals is not None else {"hp": TUTORIAL_LAB_PLAYER_HP,
                                                         "mp": 0, "max_hp": TUTORIAL_LAB_PLAYER_HP,
                                                         "max_mp": 0}
        self.player_hp = int(self.vitals.get("hp", TUTORIAL_LAB_PLAYER_HP))
        self._synced_hp = self.player_hp
        self.countered: set[int] = set()
        # The open-world attacker's roll source; deterministic replays inject
        # a seeded Random the same way shop.rng is pinned for golden runs.
        self.rng = rng if rng is not None else random.Random()
        self.outbox: list[tuple[str, bytes]] = []
        # The client's latest position report, for the skill tick check.
        self.position: str | None = None
        self.position_samples: list[tuple[float, float, float]] = []
        self.clock = clock
        self.combat_log = log_path.open("x")
        self.log_event = log_event
        # The client's own skill casts (C2S 0x62) need the same two frames the
        # recorded server sends: the impact, the hit and — a beat later — the
        # settle that resets the swing.
        self.skills = SkillResponder(worker, self.record, self._skill_monsters,
                                      self._skill_damage,
                                      position=self._skill_position,
                                      clock=self.clock)
        # EXP-threshold level-ups stay off until a persisted character
        # attaches its progression: transcript replays (and the golden
        # baseline) must keep their exact frame stream.
        self.progression: dict | None = None
        # Clone companion (NATIVE-CLONE.md): callable -> {"clone_id",
        # "skill_id"} | None, supplied by the shop so combat stays free of
        # shop state. The provider owns the clone's cast cooldown.
        self.clone_provider = clone_provider
        # Quest kill credit: callable(mob_row) -> [(step, wire)] wired
        # by composition to the quest handler's on_kill (None in replays
        # and unit drivers that must keep their exact frame stream).
        self.kill_listener = None
        # Roaming state (NATIVE-ROAMING.md): logical position/leg per mob,
        # advanced by the scheduler tick. setdefault keeps hand-built mob
        # dicts (tests, clone fixtures) working without the catalog fields.
        self._player_xz: tuple[float, float] | None = None
        self._first_player_at: float | None = None
        self._roam_armed = False
        self._roam_generation = 0
        self.schedule = None
        for mob in self.mobs.values():
            self._init_roam_fields(mob)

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

    def set_scheduler(self, schedule) -> None:
        """Give the skill responder the connection's deferred send slot (the
        second hit tick and the settle go out about a second after the cast).
        """
        self.skills.schedule = schedule
        if schedule is not None:
            # (Re)start the roaming tick on this connection's deferred
            # slot (NATIVE-ROAMING.md). The login connection dies before
            # the world connection starts, so a started-once guard would
            # strand the chain on the dead connection's queue; the
            # generation check kills stale chains instead (the tutorial
            # driver's platform/water/fire pattern).
            self.schedule = schedule
            self._roam_generation += 1
            generation = self._roam_generation
            now = self.clock()
            for mob in self.mobs.values():
                # Spread first legs over ~6 s: one flush carrying a leg
                # for every fifth mob at once crashed the client in its
                # MoveTo ground snap (roam-probe-06/09/10, first batch).
                # The old ~30 s spread read as "mobs never move" in short
                # manual sessions, so it is tightened to 1-6 s here.
                mob["next_wander"] = now + ((mob.get("id", 0) * 37) % 50) / 10.0 + 1.0
            # The tick rides 0x4d orders now (projection inside the
            # client), the same transport the tutorial chase proved
            # smooth and crash-free in manual sessions; the earlier
            # QC_ROAM gate covered the 0x47 legs that crashed boot
            # probes inside MoveTo's ground snap.
            # QC_ZONE_ROAM_OFF=1 is a diagnostic kill switch (crash
            # bisection in manual beach sessions, 10 Des).
            if os.environ.get("QC_ZONE_ROAM_OFF", "0") != "1":
                schedule(ZONE_ROAM_TICK_SECONDS, "zone:roam",
                         lambda: self._roam_tick_wire(generation))

    def close(self) -> None:
        self.combat_log.close()

    def record(self, event: dict) -> None:
        self.combat_log.write(json.dumps(event) + "\n")
        self.combat_log.flush()
        self.log_event(event)

    def answer(self, frame: dict) -> list[tuple[str, bytes]]:
        self._sync_vitals_shadow()
        self._rearm_if_map_changed()
        packed = parse_position_frame(frame.get("logicalHex", ""))
        if packed is not None:
            self.position = packed
            self._sample_position(packed)
            decoded = unpack_position(packed)
            if decoded is not None:
                self._player_xz = (float(decoded[0]), float(decoded[1]))
                if self._first_player_at is None:
                    self._first_player_at = self.clock()
        if not self.mobs:
            # Placeholder or a monster-less map: position tracking above
            # still feeds the entry grace, but nothing is answered until
            # a warp re-arm loads a monster table.
            return []
        opcode = frame.get("opcode")
        if opcode == RESPAWN_REQUEST_OPCODE:
            if self.dead:
                self._respawn()
        elif self.dead:
            # A dead character cannot swing or cast until the respawn answer.
            pass
        elif opcode in (TUTORIAL_SWING_OPCODE, TUTORIAL_SWING_LEGACY_OPCODE):
            self._swing(frame)
        elif opcode == SKILL_CAST_OPCODE:
            self.outbox.extend(self.skills.answer(frame))
        elif opcode == SKILL_TARGET_CAST_OPCODE:
            self.outbox.extend(self.skills.answer_target(frame))
        elif opcode == TUTORIAL_TARGET_OPCODE:
            self.skills.select(self._selected_world_id(frame))
        replies = self.outbox
        self.outbox = []
        return replies

    def _selected_world_id(self, frame: dict) -> int | None:
        payload = bytes.fromhex(frame.get("bodyHex") or "")
        if len(payload) < TUTORIAL_TARGET_OFFSET + 2:
            return None
        return int.from_bytes(payload[TUTORIAL_TARGET_OFFSET:TUTORIAL_TARGET_OFFSET + 2],
                              "little")

    def _skill_monsters(self) -> list[dict]:
        return list(self.mobs.values())

    def _skill_damage(self, monster: dict, skill: dict) -> tuple[int, bool]:
        """The hit a skill takes off a creature (the frame itself is the 0x66)."""
        damage, killing = zone_damage_roll(monster, self.rng,
                                           max_damage=self._hit_cap(monster))
        if killing:
            monster["dead"] = True
            self._reward(monster)
        else:
            self._counter(monster)
        return damage, killing

    def _swing(self, frame: dict) -> None:
        payload = bytes.fromhex(frame.get("bodyHex") or "")
        if len(payload) < 9:
            return
        decoded = unpack_position(payload[1:9].hex())
        if decoded is None:
            return
        x, z, _y, _heading = decoded
        self._player_xz = (float(x), float(z))
        if self._first_player_at is None:
            self._first_player_at = self.clock()
        if len(payload) >= 13:
            world_id = int.from_bytes(payload[11:13], "little")
            monster = self.mobs.get(world_id)
            if monster is not None and monster["hp"] > 0:
                # The client gates its own swing animation, but the server
                # still bounds the hit to the melee envelope around the
                # creature's logical position (a frame naming a far
                # creature must not connect from across the pool).
                if math.hypot(float(monster.get("rx", monster["x"])) - x,
                              float(monster.get("rz", monster["z"])) - z) \
                        > ZONE_COMBAT_RANGE_UNITS:
                    self.record({"kind": "zone_attack", "scene": self.scene,
                                 "position": [x, z], "target": world_id,
                                 "reason": "target out of reach"})
                    return
                self._hit(monster)
                return
            if world_id:
                self.record({"kind": "zone_attack", "scene": self.scene,
                             "position": [x, z], "target": world_id,
                             "reason": "not a monster of this zone"})
                return
        # The 0x4c fallback carries no target, so pick the nearest creature the
        # client could plausibly have hit from where it reported standing.
        best = ZONE_COMBAT_RANGE_UNITS
        target = None
        for monster in self.mobs.values():
            if monster["hp"] <= 0:
                continue
            distance = math.hypot(monster["x"] - x, monster["z"] - z)
            if distance <= best:
                best = distance
                target = monster
        if target is None:
            self.record({"kind": "zone_attack", "scene": self.scene,
                         "position": [x, z], "target": None,
                         "reason": "no creature in reach"})
            return
        self._hit(target)

    def _hit(self, monster: dict) -> None:
        if monster["hp"] <= 0:
            return
        damage, killing = zone_damage_roll(monster, self.rng,
                                           max_damage=self._hit_cap(monster))
        sent = self._damage(LAB_PLAYER_WORLD_ID, monster["id"], damage,
                            flags=1 if killing else 0)
        self.record({"kind": "zone_attack", "scene": self.scene,
                     "target": monster["key"], "row": monster["row"],
                     "world_id": monster["id"], "damage": damage,
                     "killing": killing, "hp": monster["hp"],
                     "max_hp": monster["max_hp"], "sent": sent})
        if killing:
            self._reward(monster)
            return
        self._clone_cast(monster)
        if monster["hp"] <= 0:
            return
        self._counter(monster)

    def _clone_cast(self, monster: dict) -> None:
        """Let the spawned clone strike the same creature (live shape).

        The capture answers a clone cast with the targeted-cast cluster
        0x63 [skill][clone][target], the 0x68 act marker and one 0x66 hit
        (NATIVE-CLONE.md section 6); the clone never basic-attacks. Damage
        pacing reuses the zone roll, exactly like the player's swing.
        """
        if self.clone_provider is None or monster["hp"] <= 0:
            return
        info = self.clone_provider()
        if not info:
            return
        clone_id = int(info["clone_id"])
        skill_id = int(info["skill_id"])
        frames = [
            ({"kind": "skill-target-cast", "skillId": skill_id,
              "actorId": clone_id, "targetId": monster["id"], "hit": 0},
             f"clone:cast:{monster['id']}"),
            ({"kind": "object-activate", "objectId": clone_id, "state": 0},
             f"clone:flag:{clone_id}"),
        ]
        for options, label in frames:
            try:
                reply = self.worker.build(options)
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "clone_reply_failed", "error": str(error),
                             **options})
                return
            self.outbox.append((label, reply["wire"]))
        damage, killing = zone_damage_roll(monster, self.rng,
                                           max_damage=self._hit_cap(monster))
        try:
            tick = self.worker.build(
                {"kind": "skill-damage", "attackerId": clone_id,
                 "targetId": monster["id"], "skillId": skill_id,
                 "damage": damage, "flags": 1 if killing else 0})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "clone_reply_failed", "error": str(error),
                         "kind_request": "skill-damage"})
            return
        self.outbox.append((f"clone:damage:{monster['id']}", tick["wire"]))
        self.record({"kind": "clone_cast", "scene": self.scene,
                     "target": monster["key"], "world_id": monster["id"],
                     "skill_id": skill_id, "skill": info.get("skill"),
                     "damage": damage, "killing": killing,
                     "hp": monster["hp"]})
        if killing:
            monster["dead"] = True
            self._reward(monster)

    def _counter(self, monster: dict) -> None:
        """Let the creature answer its first landed hit on the player.

        The client owns the player's bar as well, so only S2C 0x4e moves it:
        attacker is the creature, target is the character's world id. One bite
        per creature keeps a long beach session well above the tutorial floor.
        With a profile attached the floor gives way: the killing bite is sent
        with the kill flag and enters the death state (C5).
        """
        if self.dead:
            return
        # A landed hit makes even a defense-AI creature aggroed: the roaming
        # tick chases the player from here on (NATIVE-ROAMING.md).
        monster["aggro"] = True
        if monster["id"] in self.countered:
            return
        if self._bite(monster, "zone_counter"):
            self.countered.add(monster["id"])

    def _bite(self, monster: dict, kind: str, sink: list | None = None) -> bool:
        """One creature hit on the player, with the counter pacing/floor.

        Shared by the hit-triggered counter (kind "zone_counter", once per
        creature) and the roaming tick's repeat attacks ("zone_roam_attack",
        cooldown-gated by the caller). Returns True when a frame went out.
        """
        if self._player_xz is not None:
            reach = (float(monster.get("range") or 0)
                     + ZONE_ROAM_BODY_ALLOWANCE_UNITS)
            if math.hypot(float(monster.get("rx", monster["x"])) - self._player_xz[0],
                          float(monster.get("rz", monster["z"])) - self._player_xz[1]) > reach:
                # A counter only lands inside bite reach of the creature's
                # logical position; a skill-aggroed creature first has to
                # chase into range (the tick bites from there).
                self.record({"kind": f"{kind}_skipped", "scene": self.scene,
                             "target": monster["key"], "reason": "out of bite reach"})
                return False
        damage, floor = self._counter_pacing(ZONE_COUNTER_DAMAGE)
        if not self.counter_damage:
            # Native magnitude when the row carries its attack column:
            # Cal_Damage over the creature's physical attack (heva_npc
            # column 12) against the player's defence. The lab has no
            # proven player-DEF derivation, so defence reads 0 and the
            # bite is the formula ceiling for the row (echinoid 12, not
            # the old pool//10 = 16 for a 160 pool). Rows without an
            # attack value keep the pacing fallback above.
            atk_damage = monster_bite_damage(
                monster, int(self.vitals.get("def", 0) or 0))
            if atk_damage is not None:
                damage = atk_damage
        can_die = self.progression is not None
        if not can_die and self.player_hp - damage < floor:
            self.record({"kind": f"{kind}_skipped", "scene": self.scene,
                         "target": monster["key"], "player_hp": self.player_hp})
            return False
        killing = can_die and damage >= self.player_hp
        if killing:
            damage = self.player_hp
        if not self._damage(monster["id"], LAB_PLAYER_WORLD_ID, damage,
                            flags=1 if killing else 0, sink=sink):
            return False
        self.player_hp = max(0, self.player_hp - damage)
        self.vitals["hp"] = self.player_hp
        self._synced_hp = self.player_hp
        self.record({"kind": kind, "scene": self.scene,
                     "target": monster["key"], "attacker": monster["id"],
                     "damage": damage, "player_hp": self.player_hp,
                     "killing": killing})
        if killing:
            self.dead = True
            self.record({"kind": "zone_player_death", "scene": self.scene,
                         "attacker": monster["id"]})
        return True

    @staticmethod
    def _hit_cap(monster: dict) -> int:
        """Lab pacing cap per landed hit: a third of the creature's pool.

        Mirrors the tutorial's damage_roll pacing so a zone creature always
        survives its first hit and gets to chase/counter, instead of the
        fitted roll (189+ attack) one-shotting weak beach rows outright.
        """
        pool = int(monster.get("max_hp") or monster.get("hp") or 1)
        return max(1, (pool + 2) // 3)

    def _counter_pacing(self, fallback_damage: int) -> tuple[int, int]:
        """Counter-hit fallback damage and the survival floor (zone driver).

        Historical shape: a tenth of the pool (floor a third), sized so
        bites stay visible on a 9869 HP bar where the old fixed 8/24
        points vanished. That divisor path now only fills in for rows
        without an attack column; rows carrying heva_npc column 12 bite
        through monster_bite_damage (Cal_Damage) in _bite instead.

        The floor is lab pacing for profile-less sessions (tutorial
        tuning: never kill the scripted character, leave room for a
        potion). It is NOT a native death rule — live players die
        (C5 capture) — so with a profile attached ``can_die`` bypasses
        it deliberately and a bite at/below the remaining pool is sent
        as the killing blow. Run 152040 died through that bypass only
        because the server shadow started at 32 HP while the wire
        entry had already healed the client to 160 (see
        Persistence._resume_entry); the bypass itself is correct.
        Arithmetic lives in mob.counter_pacing (Fase 5b); the scripted
        whole-pool probe (counter_damage) is preserved verbatim.
        """
        max_hp = int(self.vitals.get("max_hp", 0) or 0)
        return _shared_counter_pacing(
            max_hp, fallback_damage,
            lab_threshold_hp=TUTORIAL_LAB_PLAYER_HP,
            floor_value=TUTORIAL_COUNTER_FLOOR,
            damage_divisor=10,
            scripted_damage=self.counter_damage or None)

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

    def _damage(self, attacker_id: int, target_id: int, damage: int,
                flags: int = 0, sink: list | None = None) -> bool:
        if not target_id or damage <= 0:
            return False
        try:
            reply = self.worker.build({"kind": "damage", "attackerId": attacker_id,
                                       "targetId": target_id, "flags": flags,
                                       "damage": damage})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_damage_failed", "target": target_id,
                         "error": str(error)})
            return False
        wire = reply.get("wire")
        if wire is None and reply.get("response_hex"):
            wire = bytes.fromhex(reply["response_hex"])
        entry = (f"zone:damage:{attacker_id}->{target_id}", wire)
        (sink if sink is not None else self.outbox).append(entry)
        return True

    def attach_kill_listener(self, listener) -> None:
        """Receive every killing blow as (mob template row) so quest
        kill objectives can credit it (composition wires the quest
        handler here; unit drivers leave it unset)."""
        self.kill_listener = listener

    def _reward(self, monster: dict) -> None:
        if self.kill_listener is not None:
            try:
                self.outbox.extend(
                    self.kill_listener(int(monster.get("row") or 0)))
            except Exception as error:
                # Kill credit must never break the swing answer.
                self.record({"kind": "zone_kill_credit_failed",
                             "target": monster.get("key"),
                             "error": str(error)})
        gain = monster.get("exp") or 0
        if gain <= 0:
            return
        self.exp += gain
        try:
            reply = self.worker.build({"kind": "exp", "total": self.exp})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_reward_failed", "target": monster["key"],
                         "error": str(error)})
            return
        self.outbox.append((f"zone:exp:{self.exp}", reply["wire"]))
        self.record({"kind": "zone_reward", "target": monster["key"],
                     "exp": gain, "total": self.exp})
        if self.progression is not None:
            self.progression["exp"] += gain
            self._maybe_level_up()

    def attach_progression(self, level: int, exp: int, on_level_up=None,
                           thresholds: list[int] | None = None,
                           on_xp_loss=None) -> None:
        """Enable EXP-threshold level-ups for a persisted character.

        Off by default, so only the profile flow (not transcript replays)
        gains 0x5b frames. ``on_level_up(level, exp)`` lets persistence store
        the new level and per-level EXP; ``on_xp_loss(amount)`` stores a death
        penalty. Attaching progression also enables the C5 death state.
        """
        self.progression = {
            "level": max(int(level), 1),
            "exp": max(int(exp), 0),
            "thresholds": (thresholds if thresholds is not None
                           else load_level_thresholds()),
            "on_level_up": on_level_up,
            "on_xp_loss": on_xp_loss,
        }

    def _sync_vitals_shadow(self) -> None:
        """Adopt external vitals writes (heal/potion/restore) into player_hp.

        External writers update the shared vitals dict without touching
        this driver's scalar shadow; own bite/respawn writes update
        _synced_hp alongside, so a divergence here is always external.
        """
        current = int(self.vitals.get("hp", self.player_hp))
        if current != getattr(self, "_synced_hp", self.player_hp):
            self.player_hp = current
            self._synced_hp = current

    def set_vitals(self, hp=None, mp=None) -> None:
        """Sync the shared vitals dict and the player_hp shadow (GM fix, 5a).

        The GM console writes shop.vitals (the same dict object this
        driver holds in the app wiring) and then calls this so the
        combat driver's scalar ``player_hp`` shadow cannot keep a
        stale pre-heal value and overwrite the heal on the next bite.
        Max-stat raising stays with the GM caller, as it always was.
        """
        if hp is not None:
            self.vitals["hp"] = int(hp)
            self.player_hp = int(hp)
            self._synced_hp = self.player_hp
        if mp is not None:
            self.vitals["mp"] = int(mp)

    def gain_exp(self, amount: int) -> None:
        """Grant session EXP like a kill reward, without a monster (GM !exp).

        Mirrors _reward's failure semantics: the session total grows,
        the exp frame build failure records and returns without
        advancing progression, and success feeds _maybe_level_up.
        Frames land in the outbox for take_outbox() to drain.
        """
        amount = int(amount)
        if amount <= 0:
            return
        self.exp += amount
        try:
            reply = self.worker.build({"kind": "exp", "total": self.exp})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_gain_exp_failed", "error": str(error)})
            return
        self.outbox.append((f"zone:exp:{self.exp}", reply["wire"]))
        self.record({"kind": "zone_gain_exp", "exp": amount, "total": self.exp})
        if self.progression is not None:
            self.progression["exp"] += amount
            self._maybe_level_up()

    def take_outbox(self) -> list[tuple[str, bytes]]:
        """Drain pending outbox frames (GM !exp answers from these)."""
        drained, self.outbox = self.outbox, []
        return drained

    def _maybe_level_up(self) -> None:
        progression = self.progression
        thresholds = progression["thresholds"]
        while (stepped := step_level(progression["level"], progression["exp"],
                                     thresholds)) is not None:
            progression["level"], progression["exp"] = stepped
            try:
                reply = self.worker.build({
                    "kind": "levelup", "characterId": LAB_PLAYER_WORLD_ID,
                    "level": progression["level"], "exp": progression["exp"],
                    "tail": list(LEVELUP_TAIL)})
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "zone_levelup_failed",
                             "level": progression["level"], "error": str(error)})
                return
            self.outbox.append((f"zone:levelup:{progression['level']}", reply["wire"]))
            self.record({"kind": "zone_levelup", "level": progression["level"],
                         "exp": progression["exp"]})
            if progression["on_level_up"] is not None:
                new_sp = progression["on_level_up"](progression["level"],
                                                    progression["exp"])
                if isinstance(new_sp, int):
                    try:
                        sp_reply = self.worker.build({"kind": "sp", "sp": new_sp})
                    except (OSError, RuntimeError, ValueError) as error:
                        self.record({"kind": "zone_sp_failed", "sp": new_sp,
                                     "error": str(error)})
                    else:
                        self.outbox.append((f"zone:sp:{new_sp}", sp_reply["wire"]))

    def _scene_position(self, map_id: int) -> dict | None:
        """Arrival position of a scene from scenes.json (the same
        packed position the entry builder puts in the 0x15 body)."""
        try:
            scenes = get_file_catalog().load_json(Path(self._scenes_path))
        except (OSError, ValueError):
            return None
        for record in scenes.values():
            if record.get("mapId") != map_id:
                continue
            position = record.get("position")
            if not isinstance(position, dict):
                return None
            try:
                return {"x": int(position["x"]), "y": int(position["y"]),
                        "z": int(position["z"]),
                        "heading": int(position.get("heading", 0))}
            except (KeyError, TypeError, ValueError):
                return None
        return None

    @staticmethod
    def _respawn_variant() -> str:
        """Same-map respawn wire variant for unattended acceptance runs.

        Default "lab" is the current 0x33 -> 0x19 -> 0x56 -> 0x5a order,
        proven insufficient by manual run 161115 (character stays prone
        latched-dead in the Qeon client although HP shows full).
        "ready" inserts the 0x23 ready frame (handler 0x4e8349 clears
        char+0x6110 bit31 in its alive path) after the 0x56 stats.
        "statsfirst" swaps 0x56 before the 0x19 move. "live23" replays
        the live 130722 order 0x23 -> 0x33 -> 0x23 with no move/stats.
        One variant per run via QC_RESPAWN_VARIANT; none is default
        until one is proven to stand the character up in the client.
        """
        variant = os.environ.get("QC_RESPAWN_VARIANT", "").strip().lower()
        return variant if variant in ("ready", "ready0", "ready0x2",
                                      "statsfirst", "live23",
                                      "entry") else "lab"

    def _ready_wire(self) -> bytes | None:
        """0x23 ready frame body (259B): handle, absolute HP/MP, zero blocks.

        Handle is body+0 (JOIN_ZONE m_wObjectIndex): the receiver
        asserts GetServerObject(index) == NULL (AClientNetRecv.cpp:2643,
        unattended-c-ready), which holds at zone entry (actor not yet
        registered) but not mid-zone, where the player actor exists.
        Variant ready0 sends handle 0 so the lookup returns NULL and
        the handler's alive path (0x4e8349) can clear char+0x6114.
        """
        handle = 0 if self._respawn_variant() in ("ready0", "ready0x2") \
            else LAB_PLAYER_WORLD_ID
        body = struct.pack("<HII", handle,
                           int(self.vitals.get("max_hp", 0) or 0),
                           int(self.vitals.get("mp", 0) or 0)) + bytes(259 - 10)
        try:
            reply = self.worker.build({"kind": "encode", "frames": [
                {"proto": 0x23, "body_hex": body.hex()}]})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_respawn_ready_failed",
                         "error": str(error)})
            return None
        return reply["wire"]

    def _append_ready(self, step: str) -> None:
        wire = self._ready_wire()
        if wire is not None:
            self.outbox.append((step, wire))

    def _respawn(self) -> None:
        """Answer the townstone request the way the recorded server did (C5).

        Sends the 0x33 subtype-0x8a XP-loss notice and, when the caller gave a
        respawn scene and live entry state, a fresh zone entry. The live
        session arrived in map 2 (a town with no lab scene); the lab re-enters
        the last entered scene (respawn_scene follows every re-arm), by
        default the session's start zone.

        Same-map respawn (run 131628) must NOT send that entry: a
        second 0x15 inside the still-loaded zone trips the client
        assert AObjManager.cpp:415 (m_kListObject.IsEmpty(),
        NATIVE-WORLD.md section 9, user-verified). Deliver the
        destination as an S2C 0x19 entity move plus the 0x56 stat
        sync instead, the proven intra-zone pattern (warps mode
        "move", tutorial gate warp), and keep the loaded objects.
        The 0x56 words are ratios x65000 (handler 0x4e2fc3), and the
        new EXP total rides a 0x5a because no entry reseeds it here
        (run 141812: absolute HP in 0x56 scaled to 0 and the corpse
        never stood back up; the EXP bar kept the pre-death total).
        """
        loss = self._death_loss()
        if self.progression is not None:
            self.progression["exp"] = max(0, self.progression["exp"] - loss)
            callback = self.progression.get("on_xp_loss")
            if callback is not None:
                callback(loss)
        if self._respawn_variant() == "live23":
            # Live 130722 order after C2S 0x3b: 0x23 -> 0x33 -> 0x23,
            # no entity move and no 0x56 (position is unchanged there).
            self._append_ready("zone:respawn-ready")
            try:
                message = self.worker.build(
                    {"kind": "xp-loss", "amount": loss})
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "zone_xp_loss_failed",
                             "error": str(error)})
            else:
                self.outbox.append((f"zone:xp-loss:{loss}", message["wire"]))
            self._append_ready("zone:respawn-ready2")
            self.player_hp = int(
                self.vitals.get("max_hp", TUTORIAL_LAB_PLAYER_HP))
            self.vitals["hp"] = self.player_hp
            self._synced_hp = self.player_hp
            self.dead = False
            self.record({"kind": "zone_respawn", "xp_loss": loss,
                         "scene": self.respawn_scene, "mode": "live23"})
            return
        try:
            message = self.worker.build({"kind": "xp-loss", "amount": loss})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_xp_loss_failed", "error": str(error)})
        else:
            self.outbox.append((f"zone:xp-loss:{loss}", message["wire"]))
        mode = "none"
        respawn_map = (map_id_for_scene(self.respawn_scene)
                       if self.respawn_scene is not None else None)
        current_map = None
        if self.map_state is not None:
            current_map = self.map_state.get("map_id")
        if current_map is None and self.scene is not None:
            current_map = map_id_for_scene(self.scene)
        if self.respawn_scene is not None and self.entry_state is not None:
            position = (self._scene_position(respawn_map)
                        if respawn_map is not None
                        and current_map == respawn_map else None)
            if position is not None and self._respawn_variant() != "entry":
                try:
                    move = self.worker.build(
                        {"kind": "entity-move",
                         "entityId": LAB_PLAYER_WORLD_ID,
                         "position": position})
                except (OSError, RuntimeError, ValueError) as error:
                    self.record({"kind": "zone_respawn_move_failed",
                                 "error": str(error)})
                else:
                    mode = "move"
                    # S2C 0x56 carries HP/MP as a ratio x65000, not
                    # absolute values (handler 0x4e2fc3 multiplies by
                    # max/65000.0; see buildPlayerStats). Run 141812 sent
                    # the absolute pool (160) here, which scaled to 0 and
                    # re-applied the death state after the move, so the
                    # client never stood back up. Full HP is 65000 by
                    # definition; MP keeps its current fraction.
                    max_mp = int(self.vitals.get("max_mp", 0) or 0)
                    mp_ratio = (65000 * int(self.vitals.get("mp", 0))
                                // max_mp if max_mp > 0 else 65000)
                    try:
                        stats = self.worker.build(
                            {"kind": "player-stats",
                             "actorId": LAB_PLAYER_WORLD_ID,
                             "hp": 65000,
                             "mp": mp_ratio})
                    except (OSError, RuntimeError, ValueError) as error:
                        self.record({"kind": "zone_respawn_stats_failed",
                                     "error": str(error)})
                    else:
                        if self._respawn_variant() == "statsfirst":
                            self.outbox.append(
                                ("zone:respawn-stats", stats["wire"]))
                            self.outbox.append(
                                ("zone:respawn-move", move["wire"]))
                        else:
                            self.outbox.append(
                                ("zone:respawn-move", move["wire"]))
                            self.outbox.append(
                                ("zone:respawn-stats", stats["wire"]))
                        if self._respawn_variant() in ("ready", "ready0",
                                                       "ready0x2"):
                            self._append_ready("zone:respawn-ready")
                        if self._respawn_variant() == "ready0x2":
                            # Second JOIN_ZONE now takes the alive
                            # branch (bit31 cleared by the first).
                            self._append_ready("zone:respawn-ready2")
                    # The 0x33 xp-loss notice does not correct the EXP
                    # total stored client-side (char+0x5760); without an
                    # entry bundle to reseed it, the same-map path must
                    # resend the new total as 0x5a or the bar stays at
                    # the pre-death value until relog. Handler 0x4906da
                    # accepts a decreased total silently (delta <= 0
                    # skips the gain message). Live cross-map respawns
                    # get the total from the entry body instead.
                    if self.progression is not None:
                        try:
                            exp_frame = self.worker.build(
                                {"kind": "exp",
                                 "total": int(self.progression["exp"])})
                        except (OSError, RuntimeError, ValueError) as error:
                            self.record({"kind": "zone_respawn_exp_failed",
                                         "error": str(error)})
                        else:
                            self.outbox.append(
                                ("zone:respawn-exp", exp_frame["wire"]))
                    self._player_xz = (float(position["x"]),
                                       float(position["z"]))
                    self._first_player_at = self.clock()
            elif (respawn_map is not None and current_map == respawn_map
                  and self._respawn_variant() != "entry"):
                # Same map but no catalogued arrival point: sending the
                # entry would assert on the client, so stay in place
                # (heal below still applies) and record the gap.
                self.record({"kind": "zone_respawn_position_missing",
                             "map_id": respawn_map})
                mode = "stay"
            else:
                try:
                    entry = self.worker.build({"kind": "entry",
                                               "scene": self.respawn_scene,
                                               **self.entry_state()})
                except (OSError, RuntimeError, ValueError) as error:
                    self.record({"kind": "zone_respawn_entry_failed",
                                 "error": str(error)})
                else:
                    self.outbox.append(("zone:respawn-entry", entry["wire"]))
                    mode = "entry"
        self.player_hp = int(self.vitals.get("max_hp", TUTORIAL_LAB_PLAYER_HP))
        self.vitals["hp"] = self.player_hp
        self._synced_hp = self.player_hp
        self.dead = False
        if self.map_state is not None and respawn_map is not None:
            self.map_state["map_id"] = respawn_map
        self.record({"kind": "zone_respawn", "xp_loss": loss,
                     "scene": self.respawn_scene, "mode": mode})

    def _death_loss(self) -> int:
        """XP a death costs. Lab placeholder: the live formula is unknown.

        One live sample: Lv23 with a 59.087 bar lost 31.385 XP (C5). A tenth
        of the level's next requirement stays level-scaled and never exceeds
        the bar.
        """
        if self.progression is None:
            return 0
        exp = int(self.progression["exp"])
        if exp <= 0:
            return 0
        thresholds = self.progression["thresholds"]
        level = self.progression["level"]
        need = thresholds[level] if 0 <= level < len(thresholds) else 0
        return min(exp, max(1, need // 10))


def open_zone_combat(fixture: list[dict], worker, out: Path, events: list,
                     lock: threading.Lock, stats_path: Path = TUTORIAL_NPC_STATS,
                     scenes_path: Path = ZONE_SCENES,
                     vitals: dict | None = None, rng=None,
                     clock=None, respawn_scene: str | None = None,
                     entry_state=None, counter_damage: int | None = None,
                     map_state: dict | None = None, clone_provider=None,
                     map_id_override: int | None = None) -> ZoneCombat | None:
    """Arm combat for a fixture that enters any zone except the tutorial.

    map_id_override arms combat for a profile-resume map instead of the
    startup fixture's entry map (the startup fixture may be Pirke while
    the selected character resumes in a monster zone like Chico Beach;
    without it that zone has no combat driver for the whole session).

    A fixture map with no monster rows (a town) now returns a placeholder
    driver with an empty table instead of None: it answers nothing, but
    the warp re-arm in ZoneCombat loads the right table the moment
    map_state moves to a monster zone mid-session.
    """
    if worker is None:
        return None
    spawn = entry_spawn(fixture)
    if spawn is not None and map_id_override is not None:
        spawn = (spawn[0], map_id_override)
    if spawn is None:
        log(events, lock, {"kind": "zone_combat_idle", "reason": "no entry frame"})
        return None
    connection, map_id = spawn
    if map_id == TUTORIAL_MAP_ID:
        # The tutorial driver owns map 36: its boxes, scripts and death events
        # are richer than a plain spawn table, so two responders must not both
        # take the same swing.
        return None
    scene_name, mobs = _load_scene_mobs(map_id, scenes_path, stats_path)
    combat = ZoneCombat(worker, connection, scene_name, mobs,
                        out / "combat.jsonl", lambda event: log(events, lock, event),
                        vitals=vitals, rng=rng, clock=clock or time.monotonic,
                        respawn_scene=respawn_scene, entry_state=entry_state,
                        counter_damage=counter_damage, map_state=map_state,
                        clone_provider=clone_provider, armed_map_id=map_id,
                        scenes_path=scenes_path, stats_path=stats_path)
    log(events, lock, {"kind": "zone_combat_ready", "scene": scene_name,
                       "map_id": map_id, "mobs": len(mobs)})
    return combat
