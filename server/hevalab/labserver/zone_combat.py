"""Zone combat domain: ZoneCombat driver and open_zone_combat factory
(moved verbatim from combat.py)."""

from __future__ import annotations

import json
import math
import os
import random
import threading
import time
from pathlib import Path

from .constants import (
    LAB_PLAYER_WORLD_ID, SKILL_CAST_OPCODE, SKILL_TARGET_CAST_OPCODE,
    TUTORIAL_COUNTER_FLOOR, TUTORIAL_LAB_PLAYER_HP, TUTORIAL_MAP_ID,
    TUTORIAL_NPC_STATS, TUTORIAL_SWING_LEGACY_OPCODE, TUTORIAL_SWING_OPCODE,
    TUTORIAL_TARGET_OFFSET, TUTORIAL_TARGET_OPCODE, ZONE_COMBAT_RANGE_UNITS,
    ZONE_COUNTER_DAMAGE, ZONE_ROAM_BODY_ALLOWANCE_UNITS, ZONE_ROAM_TICK_SECONDS,
    ZONE_SCENES,
)
from .damage import monster_bite_damage, zone_damage_roll
from .fixture_data import entry_spawn
from .mob import counter_pacing as _shared_counter_pacing
from .position import PositionSamples
from .proto import parse_position_frame, unpack_position
from .session import log
from .combat_progression import ProgressionMixin
from .combat_respawn import RespawnMixin
from .combat_roam import RoamMixin
from .skill_responder import SkillResponder
from .zone_mobs import _load_scene_mobs


RESPAWN_REQUEST_OPCODE = 0x3B


class ZoneCombat(RoamMixin, ProgressionMixin, RespawnMixin, PositionSamples):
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
