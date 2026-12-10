"""Combat domain: buff probes, zone mobs, SkillResponder, ZoneCombat (moved verbatim)."""

from __future__ import annotations

import json
import math
import os
import random
import threading
import time
from pathlib import Path

from .constants import (
    LAB_PLAYER_WORLD_ID, POSITION_RETRY_DELAY,
    POSITION_RETRY_LIMIT, QUICK_SLOTS_PATH,
    SKILL_CAST_END_DELAY, SKILL_CAST_OPCODE, SKILL_TARGET_CAST_OPCODE,
    SKILL_TICK_DELAY, TABLES,
    TUTORIAL_ATTACK_RANGE_UNITS, TUTORIAL_COUNTER_FLOOR, TUTORIAL_LAB_PLAYER_HP,
    TUTORIAL_MAP_ID, TUTORIAL_NPC_STATS, TUTORIAL_SWING_LEGACY_OPCODE,
    TUTORIAL_SWING_OPCODE, TUTORIAL_TARGET_OPCODE, TUTORIAL_TARGET_OFFSET,
    ZONE_COMBAT_RANGE_UNITS,
    ZONE_COUNTER_DAMAGE, ZONE_MOB_ID_BASE,
    ZONE_ROAM_ATTACK_COOLDOWN_SECONDS, ZONE_ROAM_BODY_ALLOWANCE_UNITS,
    ZONE_ROAM_IDLE_MAX_SECONDS,
    ZONE_ROAM_DEFENSE_SIGHT_UNITS, ZONE_ROAM_IDLE_MIN_SECONDS,
    ZONE_ROAM_LEASH_UNITS, ZONE_ROAM_ENTER_GRACE_SECONDS,
    ZONE_ROAM_RUN_FALLBACK, ZONE_ROAM_STREAM_RANGE_UNITS,
    ZONE_ROAM_SIGHT_UNITS, ZONE_ROAM_TICK_SECONDS,
    ZONE_ROAM_WANDER_MAX_UNITS, ZONE_ROAM_WALK_FALLBACK,
    ZONE_SCENES, ZONE_SPIRAL_ANGLE, ZONE_SPIRAL_MAX_REACH,
)
from .common.catalog_files import get_file_catalog
from .common.xtb import get_xtb_store
from .damage import damage_roll, zone_damage_roll  # noqa: F401  (re-exported)
from .fixture_data import entry_spawn, load_quick_slots, skill_for_slot
from .mob import advance_toward, counter_pacing as _shared_counter_pacing
from .position import PositionSamples  # noqa: F401  (re-exported)
from .progression import LEVELUP_TAIL, load_level_thresholds, step_level  # noqa: F401  (re-exported for compatibility)
from .proto import (pack_position, parse_position_frame,
                    parse_skill_cast, unpack_position)
from .session import log


RESPAWN_REQUEST_OPCODE = 0x3B


def buff_probe_mode() -> str:
    # extended-status is the proven shape (23 Oct): the client applies a skill
    # row's status slots only from the 0x66 handler's EXTENDED branch
    # (body[10] & 0x40) and only for the slots its low six bits select. The
    # frame must also declare size 25 (sizeof(fsv_DAMAGE_OF_SKILL_1), body +
    # 5) or AClientNetRecv.cpp:8901 asserts and blocks the handler. A
    # self-targeted cast is answered with the impact, one zero-damage
    # extended tick on the
    # caster with the mask set, and the cast end.
    return os.environ.get("QC_BUFF_PROBE", "extended-status").strip().lower()


_SKILL_STATUSES: dict[int, tuple[str, ...]] | None = None


def skill_status_slots(skill_id) -> tuple[str, ...]:
    """Status slot names of a skill row: skill_list.xtb columns 28-31
    (상태변경ID1-4), loaded once and indexed by skill id (the same row
    indexing persistence.py uses). This is the single source for which
    status slots a skill has — the quick-slots catalog carries only the
    bar/owned facts, so a status added to a row in the table needs no
    catalog edit. A missing table or row yields no statuses (plain
    damage ticks).
    """
    global _SKILL_STATUSES
    if _SKILL_STATUSES is None:
        try:
            rows = get_xtb_store(TABLES).rows("skill_list.xtb")
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            # Poison-cache fix (Fase 4): a missing/unreadable table must
            # not stick as an empty cache for the life of the process.
            # Return no statuses now and retry on the next call.
            return ()
        built: dict[int, tuple[str, ...]] = {}
        for row_id, row in enumerate(rows):
            if row and len(row) > 31:
                names = tuple(str(name) for name in row[28:32])
                if any(names):
                    built[row_id] = names
        _SKILL_STATUSES = built
    try:
        return _SKILL_STATUSES.get(int(skill_id), ())
    except (TypeError, ValueError):
        return ()


_SKILL_STATUS_NUMBERS: dict[str, int] | None = None


def _status_numbers() -> dict[str, int]:
    """skill_status.xtb name -> status number (group-A detection).

    Built only on a successful read; a missing table returns {} and
    the next call retries (same no-poison discipline as the slots).
    """
    global _SKILL_STATUS_NUMBERS
    if _SKILL_STATUS_NUMBERS is None:
        try:
            rows = get_xtb_store(TABLES).rows("skill_status.xtb")
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            return {}
        built = {}
        for row in rows:
            if row and len(row) > 1 and str(row[1]).strip().lstrip("-").isdigit():
                built[str(row[0])] = int(row[1])
        _SKILL_STATUS_NUMBERS = built
    return _SKILL_STATUS_NUMBERS


def skill_status_values(skill_id) -> tuple[int, int, int, int]:
    """Signed per-slot status payload words for the extended 0x66 tick.

    Live-caught fix (10 Des): the tick tail used to hardcode -20 (the
    Shadow Strike attackspeed value copied from a live frame), which
    slowed the player on Quick Move instead of speeding them up.
    Per slot: flat 적용수치 (cols 35+3i) wins over ratio 적용비율
    (cols 36+3i). Group-A statuses (numbers 5-10: maxhealth/maxmana/
    speed/attackspeed inc/dec) carry a signed delta, negated for
    ``_dec`` names; group-B statuses carry a positive magnitude and
    the client applies its own sign. Ratio magnitudes for group-A
    enemy debuffs stay approximate (live computes percent-of-stat;
    the lab has no target stat sheet) but direction is correct.
    """
    try:
        row = get_xtb_store(TABLES).rows("skill_list.xtb")[int(skill_id)]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return (0, 0, 0, 0)
    names = skill_status_slots(skill_id)
    numbers = _status_numbers()
    values: list[int] = []
    for i in range(4):
        name = names[i] if i < len(names) else ""
        if not name:
            values.append(0)
            continue

        def cell(idx):
            if idx >= len(row) or str(row[idx]).strip() == "":
                return None
            try:
                return int(str(row[idx]).strip())
            except ValueError:
                return None

        magnitude = cell(35 + 3 * i)
        if magnitude is None:
            magnitude = cell(36 + 3 * i) or 0
        number = numbers.get(name)
        if number is not None and 5 <= number <= 10 and name.endswith("_dec"):
            magnitude = -magnitude
        values.append(magnitude)
    return tuple(values)


def buff_sync_hp() -> int:
    """The hp value the heal-sync probe rides the 0x56 with (default full)."""
    return int(os.environ.get("QC_BUFF_SYNC_HP", "65535") or 0)


def buff_sync_mp() -> int:
    return int(os.environ.get("QC_BUFF_SYNC_MP", "65535") or 0)


def zone_mob_position(mob: dict) -> tuple[int, int, int]:
    """Where the encoder draws this pool entry (x, z, height).

    world_packets.cjs only knows the [REGEN Point] centre and radius, so it
    spreads the pool's entries on a golden-angle spiral. The responder has to
    repeat that formula exactly, otherwise the world id it resolves would sit
    up to 240 units away from the creature the client actually shows.
    """
    index = mob.get("poolIndex") or 0
    angle = (index + 1) * ZONE_SPIRAL_ANGLE
    reach = min((mob.get("radius") or 400.0) * 0.35, ZONE_SPIRAL_MAX_REACH)
    distance = reach * math.sqrt(((index % 4) + 1) / 4)
    return (int(math.floor(mob["x"] + distance * math.cos(angle) + 0.5)),
            int(math.floor(mob["z"] + distance * math.sin(angle) + 0.5)),
            int(math.floor((mob.get("height") or 0) + 0.5)))


def load_zone_mobs(scene: dict, catalog_dir: Path, stats: dict) -> dict[int, dict]:
    """The zone's roaming creatures keyed by the world id the client received.

    The spawn catalog's [REGEN Point] rows point at data/heva_npc.xtb rows, and
    only rows the table marks as monsters are combatants; gather nodes and NPC
    placements share the catalog but must never take a hit.
    """
    rows = (stats or {}).get("rows", {})
    catalog_name = scene.get("spawnCatalog")
    if not catalog_name:
        return {}
    path = catalog_dir / catalog_name
    if not path.exists():
        return {}
    catalog = json.loads(path.read_text())
    mobs: dict[int, dict] = {}
    for mob in catalog.get("mobs", []):
        entry = rows.get(str(mob.get("row")))
        if not entry or not entry.get("monster"):
            continue
        x, z, height = zone_mob_position(mob)
        world_id = ZONE_MOB_ID_BASE + int(mob.get("seq", 0))
        mobs[world_id] = {
            "key": f"{mob.get('name', 'mob')}#{mob.get('seq', 0)}",
            "id": world_id, "row": mob.get("row"), "x": x, "z": z,
            "hp": entry["hp"], "max_hp": entry["hp"],
            "def": entry.get("def", 0),
            "exp": entry.get("exp", 0),
            # Roaming home/range and the row behaviour columns (heva_npc
            # c25/c26/c27/c28/c46 via npc-stats.json). The pool centre is
            # the leash anchor; x/z stay the encoder's spiral spawn point.
            "home_x": int(round(mob.get("x") or x)),
            "home_z": int(round(mob.get("z") or z)),
            "y": height,
            "radius": float(mob.get("radius") or 0),
            "range": float(entry.get("range") or 0),
            "walk": float(entry.get("walk") or 0),
            "run": float(entry.get("run") or 0),
            "ai": str(entry.get("ai") or ""),
            "job": entry.get("job", 0)}
    return mobs


class SkillResponder:
    """Answer the client's own skill casts (C2S 0x62).

    The client sends the cast itself: body[0] is the index of the skill in the
    character's owned-skill list (char+0x5046, the 0x16 subtype-0xe0 frame) and
    body[1..8] the packed position it cast from. The recorded server answers with
   the impact (S2C 0x62, the cast swing replayed on the caster:
   [u16 id skill][u16 actor][u8 flag]) and the hit (S2C 0x66, the victim, the
   attacker and the damage). Without those frames the client keeps its cast
   lock, so the character cannot move any more; the impact alone is also not
   enough, so the lab closes every cast cycle with a hit frame.

    The cast frame carries no target, so the creature is resolved from the
    monsters the caller knows: the one the client selected (C2S 0x52),
    otherwise the nearest living one inside the skill's own range
    (skill_list.xtb column 20, the same number the client checks itself); a
    freshly killed selection animates as an undamaged corpse cast.
    """

    def __init__(self, worker, record, monsters, damage, slots=None,
                 player_id=LAB_PLAYER_WORLD_ID, schedule=None, position=None,
                 clock=time.monotonic):
        self.worker = worker
        self.record = record
        self.monsters = monsters
        self.damage = damage
        self.slots = slots if slots is not None else load_quick_slots(QUICK_SLOTS_PATH)
        self.player_id = player_id
        # schedule(delay, step, reply): puts a reply out later (for the second
        # hit tick and the settle frames). `reply` may be a callable that
        # builds the frame when it is due — the second hit tick needs the
        # player's position at that moment, not the cast's. When the caller has
        # no scheduler the frames go out with the immediate batch.
        self.schedule = schedule
        # position(): the player's position samples as (monotonic, x, z),
        # oldest first. The second tick re-tests every victim against the
        # sweep area around where the player stood when the tick was due —
        # interpolated between the reports bracketing that instant, not the
        # last report (a move that starts right after the cast has no report
        # yet at the tick, and the stop report arrives up to a second later).
        self.position = position
        self.clock = clock
        self.selected: int | None = None

    def select(self, world_id: int | None) -> None:
        """Remember the creature the client selected (C2S 0x52)."""
        self.selected = world_id

    def _defer(self, replies: list, delay: float, step: str, options: dict) -> None:
        """Emit a reply `delay` seconds from now — the second 0x66 tick and
        the 0x67 settle ride this when a scheduler is wired. Without one the
        frame joins the immediate batch.
        """
        reply = self._build(options)
        if reply is None:
            return
        if self.schedule is not None:
            self.schedule(delay, step, reply)
            return
        replies.append((step, reply))

    def _defer_tick(self, replies: list, delay: float, step: str,
                    build) -> None:
        """Emit a frame built at *send* time rather than now.

        The second hit tick is the only such frame: it must be resolved
        against the player's position a second after the cast (see
        ``_tick_two``). Without a scheduler there is no "later", so the frame
        is built immediately and joins the batch like ``_defer``.
        """
        if self.schedule is not None:
            self.schedule(delay, step, build)
            return
        reply = build()
        if reply is not None:
            replies.append((step, reply))

    def _reach(self, skill: dict) -> float:
        """The sweep radius a skill resolves victims with (same rule as
        ``_victims``)."""
        return (float(skill.get("area") or 0)
                or float(skill.get("range") or 0)
                or TUTORIAL_ATTACK_RANGE_UNITS)

    def _status_mask(self, skill: dict) -> int:
        """Bit i set per filled status slot i of the skill's xtb row
        (columns 28-31 via ``skill_status_slots``). The 0x66 handler keeps
        the low six bits of body[10] and applies slot i when bit i is set."""
        mask = 0
        for index, name in enumerate(skill_status_slots(skill.get("id"))):
            if index >= 4:
                break
            if name:
                mask |= 1 << index
        return mask

    def _status_options(self, skill: dict) -> dict:
        """Extra 0x66 options that apply the row's statuses to the victim:
        the extended frame (body[10] & 0x40) with the slot mask. Live sends
        exactly this shape for a status-carrying hit (20261020 t=28.762:
        skill 2331, `... 41 ec ff ...`, mask 1 for its slot-0 status) next
        to the plain short frames of status-less skills (2332 at t=30.326).
        Empty for skills whose row has no status slots."""
        mask = self._status_mask(skill)
        if not mask:
            return {}
        return {"statusMask": mask, "extended": True,
                "statusValues": list(skill_status_values(skill.get("id")))}

    def _position_at(self, due: float) -> tuple[float, float] | None:
        """The player's position at `due`, interpolated from the reports.

        Samples are (monotonic, x, z), oldest first. A tick due between two
        reports is placed on the straight segment between them; a tick due
        after the newest report returns None so the caller can retry for the
        report that closes the move (the client only reports at move
        start/stop, so that report can land up to a second later).
        """
        if self.position is None:
            return None
        try:
            samples = self.position()
        except (TypeError, ValueError):
            return None
        if not samples:
            return None
        if due <= samples[0][0]:
            return samples[0][1], samples[0][2]
        for (t0, x0, z0), (t1, x1, z1) in zip(samples, samples[1:]):
            if t0 <= due <= t1:
                span = t1 - t0
                fraction = 0.0 if span <= 0 else (due - t0) / span
                return (x0 + (x1 - x0) * fraction,
                        z0 + (z1 - z0) * fraction)
        return None

    def _last_position(self) -> tuple[float, float] | None:
        """The newest reported position, for when the retry window expires."""
        if self.position is None:
            return None
        try:
            samples = self.position()
        except (TypeError, ValueError):
            return None
        if not samples:
            return None
        return samples[-1][1], samples[-1][2]

    def _tick_two(self, victim: dict, skill: dict, skill_id: int,
                  damage: int, due: float, step: str, attempt: int = 0):
        """Build (or drop) the survivor's second tick when it is due.

        The plan is made at cast time, but the sweep is centred on the player
        and the player can move during the 1 s between ticks. At send time the
        victim must still be alive and inside the skill's own ``area`` of
        where the player stood when the tick was due (see ``_position_at``);
        otherwise the tick is skipped and the half already booked at cast time
        is refunded to the victim's server-side HP. The second tick can never
        be the killing hit (it is strictly smaller than the HP left after
        tick 1), so no death event or reward depends on it.
        """
        def build() -> bytes | None:
            if victim.get("hp", 0) <= 0 or victim.get("dead"):
                self.record({"kind": "skill_tick_skipped",
                             "target": victim.get("key"),
                             "target_id": victim.get("id"),
                             "skill_id": skill_id, "damage": damage,
                             "reason": "dead"})
                return None
            point = self._position_at(due)
            if point is None and self.schedule is not None \
                    and attempt < POSITION_RETRY_LIMIT:
                # The move has no closing report yet; wait briefly for it so
                # the tick is judged at the position the player actually had
                # when it was due, not where the last report left them.
                self.schedule(POSITION_RETRY_DELAY, step,
                              self._tick_two(victim, skill, skill_id, damage,
                                             due, step, attempt + 1))
                return None
            if point is None:
                point = self._last_position()
            if point is not None:
                distance = math.hypot(victim["x"] - point[0],
                                      victim["z"] - point[1])
                # Tick 2 tolerance +100 (n=1 live sample: Wind Spin tick 2
                # landed at 447 centre-to-centre on a statue, area 350;
                # surface distance fits a ~97-unit statue radius).
                if distance > self._reach(skill) + 100:
                    victim["hp"] += damage
                    self.record({"kind": "skill_tick_skipped",
                                 "target": victim.get("key"),
                                 "target_id": victim.get("id"),
                                 "skill_id": skill_id, "damage": damage,
                                 "reason": "out_of_area",
                                 "distance": round(distance),
                                 "position": [point[0], point[1]]})
                    return None
            return self._build({"kind": "skill-damage",
                                "attackerId": self.player_id,
                                "targetId": victim["id"],
                                "skillId": skill_id,
                                "damage": damage, "flags": 0,
                                **self._status_options(skill)})
        return build

    def answer(self, frame: dict) -> list[tuple[str, bytes]]:
        parsed = parse_skill_cast(frame.get("bodyHex") or "")
        if parsed is None:
            return []
        skill = skill_for_slot(self.slots, parsed["slot"])
        if skill is None:
            # Slot outside the owned-skill list (probe runs cast synthetic
            # slots): without this guard the AttributeError took the whole
            # session down (4 recorded lab runs died here — see catatan riset).
            self.record({"kind": "skill_cast_unknown", "slot": parsed["slot"]})
            return []
        skill_id = skill.get("id")
        x, z, _y = parsed["position"]
        # The self/enemy split is the row's target type (column 19), not the
        # skill type (column 9): type 7 (Enhancing) covers both self buffs
        # (49 Quick Move, target 1) and enemy attacks whose payload is a
        # status (547 Sword Crash / 534 Earthquake, target 2, st_c_stun).
        # Branching on type 7 sent those casts down the buff probe and
        # stunned the caster instead of the creature (user report 9 Des).
        if skill.get("targetType") == 1:
            return self._answer_buff(skill, skill_id, parsed, x, z)
        focus = self._target(skill, x, z)
        replies: list[tuple[str, bytes]] = []
        victims = self._victims(skill, x, z)
        if not victims:
            # No living creature in reach (or the selected one only just
            # died): the recorded server closes such a cast with the impact, the
            # settle `0x67 [caster]` one millisecond later and the cast end
            # `0x6a [caster]` ~2.5 s after that
            # (captures/sesi-referensi.txt 96.085/96.086/98.624).
            # The settle alone is NOT what stops the swing — the lab run with
            # impact+settle still replayed the whirl forever
            # (interactive-20261022-150446); it is the cast end's full
            # cast-lock clear (0xffcfffff) that ends it.
            victim = self.player_id if focus is None else focus["id"]
            impact = self._build({"kind": "skill-impact", "skillId": skill_id})
            if impact is not None:
                replies.append((f"skill:impact:{victim}", impact))
            settle = self._build({"kind": "skill-settle",
                                  "actorId": self.player_id})
            if settle is not None:
                replies.append((f"skill:settle:{self.player_id}", settle))
            # …and the cast still concludes ~2.5 s later even on the abort
            # path — live sent `0x6a 2000` at t=98.624 for the empty cast at
            # t=96.039, settling AND closing it.
            self._defer(replies, SKILL_CAST_END_DELAY,
                        f"skill:cast-end:{self.player_id}",
                        {"kind": "skill-cast-end", "actorId": self.player_id})
            self.record({"kind": "skill_cast", "slot": parsed["slot"],
                         "skill": skill.get("name"), "skill_id": skill_id,
                         "position": [x, z],
                         "target": None if focus is None else focus.get("key"),
                         "target_id": victim, "damage": 0, "killing": False,
                         "target_type": "self" if focus is None else "corpse"})
            return replies
        impact = self._build({"kind": "skill-impact", "skillId": skill_id})
        if impact is not None:
            replies.append((f"skill:impact:{self.player_id}", impact))
        # Tick 1 lands on every living victim in the sweep area at once,
        # one 0x66 frame each (never a shared frame). The tick still ends a
        # bar on its own: a victim whose hp runs out takes a single killing
        # hit (flag 1, the crash run and cast-fix-09 wire).
        tick2_plan: list[tuple[dict, int]] = []
        record_victims = []
        # A row with status slots (547/534 stun, 521 attack-speed down, ...)
        # rides the extended 0x66 shape on its ticks so the status lands on
        # the victim; the killing blow keeps the plain flag-1 shape.
        status_options = self._status_options(skill)
        for victim in victims:
            damage, killing = self.damage(victim, skill)
            victim_id = victim["id"]
            if killing:
                tick = self._build({"kind": "skill-damage",
                                    "attackerId": self.player_id,
                                    "targetId": victim_id,
                                    "skillId": skill_id,
                                    "damage": damage, "flags": 1})
                if tick is not None:
                    replies.append((f"skill:damage:{victim_id}", tick))
            else:
                first = (damage + 1) // 2
                tick = self._build({"kind": "skill-damage",
                                    "attackerId": self.player_id,
                                    "targetId": victim_id,
                                    "skillId": skill_id,
                                    "damage": first, "flags": 0,
                                    **status_options})
                if tick is not None:
                    replies.append((f"skill:damage:{victim_id}", tick))
                tick2_plan.append((victim, damage - first))
            record_victims.append({"id": victim_id, "key": victim.get("key"),
                                   "hp": victim.get("hp"), "damage": damage,
                                   "killing": killing,
                                   "status_mask": 0 if killing else
                                   status_options.get("statusMask", 0)})
        primary = victims[0]
        # Tick 2 finishes the survivors' bars one second later — the live cast
        # pattern for Wind Spin's own «x 2(Detik)» sub-hits, damages 2889+2883
        # one second apart, re-hit victims switching between ticks when the
        # sweep passes them (20261021 casts at t=39.75 and t=108.65). It is
        # built when it is due, not now: the sweep follows the player, so a
        # victim the player has walked away from is skipped and its booked
        # half goes back to its HP (see ``_tick_two``).
        for victim, second in tick2_plan:
            step = f"skill:damage:{victim['id']}"
            due = self.clock() + SKILL_TICK_DELAY
            self._defer_tick(replies, SKILL_TICK_DELAY, step,
                             self._tick_two(victim, skill, skill_id, second,
                                            due, step))
        # No 0x67 on a living-target round — the live with-tick casts never
        # carried one. The cast ends with the deferred 0x6a cast end ~2.5 s
        # after the impact (every live cast, ticks or not).
        self._defer(replies, SKILL_CAST_END_DELAY,
                    f"skill:cast-end:{self.player_id}",
                    {"kind": "skill-cast-end", "actorId": self.player_id})
        self.record({"kind": "skill_cast", "slot": parsed["slot"],
                     "skill": skill.get("name"), "skill_id": skill_id,
                     "position": [x, z], "target": primary.get("key"),
                     "target_id": primary["id"],
                     "damage": record_victims[0]["damage"],
                     "killing": any(v["killing"] for v in record_victims),
                     "victims": record_victims, "target_type": "area"})
        return replies

    def answer_target(self, frame: dict) -> list[tuple[str, bytes]]:
        """Answer a targeted cast (C2S 0x63): the client names the creature.

        Body [u8 owned index][u16 target][u8 hit] (live 20261020: index 0
        -> 2331 at t=28.758, index 2 -> 2332 at t=30.323). The recorded
        server answers in one batch: S2C 0x63 [skill][actor][target]
        [zeros...hit], S2C 0x68 [actor], then one 0x66 hit (extended with
        the row's status mask when the row has status slots, exactly like
        live's 2331 answer). No settle and no deferred cast end ride this
        shape in live. Unlike the 0x62 sweep the damage is a single tick
        on the named creature — the client already split its multi-hit
        skills into separate 0x63 presses (hit byte 0, then 1).
        """
        try:
            raw = bytes.fromhex(frame.get("bodyHex") or "")
        except ValueError:
            return []
        if len(raw) < 4:
            return []
        slot = raw[0]
        skill = skill_for_slot(self.slots, slot)
        if skill is None:
            self.record({"kind": "skill_cast_unknown", "slot": slot,
                         "opcode": SKILL_TARGET_CAST_OPCODE})
            return []
        skill_id = skill.get("id")
        target_id = int.from_bytes(raw[1:3], "little")
        hit = raw[3]
        replies: list[tuple[str, bytes]] = []
        confirm = self._build({"kind": "skill-target-cast",
                               "skillId": skill_id,
                               "actorId": self.player_id,
                               "targetId": target_id, "hit": hit})
        if confirm is not None:
            replies.append((f"skill:target-cast:{target_id}", confirm))
        flag = self._build({"kind": "object-activate",
                            "objectId": self.player_id, "state": 0})
        if flag is not None:
            replies.append((f"skill:target-flag:{self.player_id}", flag))
        victim = next((monster for monster in self.monsters()
                       if monster.get("id") == target_id), None)
        if victim is not None and victim.get("hp", 0) > 0:
            # Targeted-cast reach gate (live-caught 10 Des): 0x63 used
            # to damage at any distance. Gate by the row range (else
            # area) from the last reported player position; no samples
            # (offline drivers) means no gate, as before.
            reach = (float(skill.get("range") or 0)
                     or float(skill.get("area") or 0)
                     or TUTORIAL_ATTACK_RANGE_UNITS)
            samples = self.position() if callable(self.position) else None
            if samples:
                _t, px, pz = samples[-1]
                if math.hypot(float(victim.get("x", 0)) - px,
                              float(victim.get("z", 0)) - pz) > reach:
                    self.record({"kind": "skill_cast", "slot": slot,
                                 "skill": skill.get("name"), "skill_id": skill_id,
                                 "target": victim.get("key"),
                                 "target_id": target_id, "damage": 0,
                                 "killing": False, "hit": hit,
                                 "target_type": "target-out-of-reach", "via": "0x63"})
                    return replies
        if victim is None or victim.get("hp", 0) <= 0:
            self.record({"kind": "skill_cast", "slot": slot,
                         "skill": skill.get("name"), "skill_id": skill_id,
                         "target": None if victim is None else victim.get("key"),
                         "target_id": target_id, "damage": 0,
                         "killing": False, "hit": hit,
                         "target_type": "target-missing", "via": "0x63"})
            return replies
        damage, killing = self.damage(victim, skill)
        status_options = {} if killing else self._status_options(skill)
        tick = self._build({"kind": "skill-damage",
                            "attackerId": self.player_id,
                            "targetId": target_id, "skillId": skill_id,
                            "damage": damage,
                            "flags": 1 if killing else hit,
                            **status_options})
        if tick is not None:
            replies.append((f"skill:damage:{target_id}", tick))
        self.record({"kind": "skill_cast", "slot": slot,
                     "skill": skill.get("name"), "skill_id": skill_id,
                     "target": victim.get("key"), "target_id": target_id,
                     "damage": damage, "killing": killing, "hit": hit,
                     "victims": [{"id": target_id, "key": victim.get("key"),
                                  "hp": victim.get("hp"), "damage": damage,
                                  "killing": killing,
                                  "status_mask": status_options.get(
                                      "statusMask", 0)}],
                     "target_type": "target", "via": "0x63"})
        return replies

    def _answer_buff(self, skill: dict, skill_id: int, parsed: dict,
                     x: float, z: float) -> list[tuple[str, bytes]]:
        """Answer a self-targeted cast (targetType 1; Quick Move, owned
        slot 1). Enemy-targeted type-7 rows (547/534) never reach here.

        The buff data lives entirely in the client's own tables — skill row 49
        carries 상태변경ID1 st_c_speed_inc, chance 100, duration 180 s, value 70
        — so the wire has only to trigger the state application. No live
        capture contains a player buff cast, so nothing on the wire is proven;
        the shape is a controlled probe (QC_BUFF_PROBE).

        Candidates:
          impact          — impact `0x62 [skill][caster][flag]` replay, the
                            settle `0x67 [caster]` one beat later and the cast
                            end `0x6a [caster]` ~2.6 s later; no 0x66 frame
                            (the live empty-cast pattern, live capture
                            20261020 t=96.039..98.624).
          selftick        — impact, then one `0x66 [caster][caster][skill]
                            [hit 0][damage 0][0]` landing on the caster itself
                            (the main 0x66 path 0x483b2a reads the skill row's
                            effect mask, so a zero-damage tick is where a
                            status application could ride), then the cast end;
                            live with-tick casts never carried a 0x67.
          selftick-settle — selftick plus the 0x67 settle right after the tick
                            (the settle's type-7 branch detaches the cast
                            visuals, 0x4e2d42 path).
          selftick-status — selftick with the 0x66 status mask set (body[9]
                            = 1). The 0x66 handler (0x4dcc7f) stores
                            body[9] & 0x3f and 0x483b2a applies status slot
                            i when bit i is set: row 49's slot 0 is status
                            number 7 (st_c_speed_inc), chance 100, duration
                            180 s, value 70 — the whole buff. With the mask
                            zero (every live frame) the loop reads the ids
                            and applies none.
          extended-status — the extended hit frame (live's `41 ec ff`
                            tail, body 19 bytes so the declared size is 25 =
                            sizeof(fsv_DAMAGE_OF_SKILL_1); the client asserts
                            AClientNetRecv.cpp:8901 and blocks the handler at
                            any other size): the handler's extended branch
                            (body[10] & 0x40) is the only one that reaches
                            the status application (0x483fd7). The short
                            frame never does, no matter the mask. This is the
                            production default: the client applies the row's
                            status slots and the buff icon appears.
          heal-sync       — the live jar-heal shape verbatim: impact, the
                            plain stat sync `0x56 [caster][hp][mp]`, the
                            settle, then the cast end. Live capture
                            20261021 answered the type-7 self-cast of
                            skill 3141 (tutorial jar heal +600) with
                            exactly this — NO status frame anywhere. Kept as
                            the control shape: it never applies a status.
                            Synced values default full (QC_BUFF_SYNC_HP /
                            QC_BUFF_SYNC_MP) because the lab does not track
                            the player's own bars.
        """
        mode = buff_probe_mode()
        replies: list[tuple[str, bytes]] = []
        impact = self._build({"kind": "skill-impact", "skillId": skill_id,
                              "flags": 1 if mode == "impact-flag1" else 0})
        if impact is not None:
            replies.append((f"skill:impact:{self.player_id}", impact))
        if mode == "heal-sync":
            stats = self._build({"kind": "player-stats",
                                 "actorId": self.player_id,
                                 "hp": buff_sync_hp(),
                                 "mp": buff_sync_mp()})
            if stats is not None:
                replies.append((f"skill:stats:{self.player_id}", stats))
        if mode in ("selftick", "selftick-status", "extended-status",
                    "extended-dummy", "extended-badskill", "selftick-settle",
                    "selftick-dmg"):
            extended = mode in ("extended-status", "extended-dummy",
                                "extended-badskill")
            tick_skill = 60000 if mode == "extended-badskill" else skill_id
            tick_options = {"kind": "skill-damage",
                            "attackerId": self.player_id,
                            "targetId": (2048 if mode == "extended-dummy"
                                         else self.player_id),
                            "skillId": tick_skill,
                            "damage": 1 if mode == "selftick-dmg" else 0,
                            "flags": 0,
                            "statusMask": self._status_mask(skill)
                            if mode in ("selftick-status",
                                       "extended-status",
                                       "extended-dummy")
                            else 0,
                            "statusValues": list(skill_status_values(skill_id)),
                            "extended": extended}
            if extended:
                # The status path needs the caster's action record
                # (entity+0x3f8), which the impact only sets up — it exists
                # from the next game tick. Live's hit tick also lands ~1 s
                # after the impact, so the tick is deferred instead of riding
                # the same batch.
                self._defer(replies, SKILL_TICK_DELAY,
                            f"skill:selftick:{self.player_id}", tick_options)
                if mode == "extended-dummy":
                    # Second shot with the flag+mask mirrored at body[9], to
                    # rule out an off-by-one in the body offset.
                    mirrored = dict(tick_options, mirrorMask=True)
                    self._defer(replies, SKILL_TICK_DELAY + 3.0,
                                f"skill:selftick2:{self.player_id}", mirrored)
            else:
                tick = self._build(tick_options)
                if tick is not None:
                    replies.append((f"skill:selftick:{self.player_id}", tick))
        if mode in ("impact", "impact-flag1", "selftick-settle", "heal-sync"):
            settle = self._build({"kind": "skill-settle",
                                  "actorId": self.player_id})
            if settle is not None:
                replies.append((f"skill:settle:{self.player_id}", settle))
        self._defer(replies, SKILL_CAST_END_DELAY,
                    f"skill:cast-end:{self.player_id}",
                    {"kind": "skill-cast-end", "actorId": self.player_id})
        self.record({"kind": "skill_cast", "slot": parsed["slot"],
                     "skill": skill.get("name"), "skill_id": skill_id,
                     "position": [x, z], "target": None,
                     "target_id": self.player_id, "damage": 0,
                     "killing": False, "target_type": "self-buff",
                     "buff_probe": mode})
        return replies

    def _victims(self, skill: dict, x: int, z: int) -> list[dict]:
        """Every living creature the cast lands on.

        A spin AoE (skill_list.xtb column 21 적용범위 = the sweep area) hits
        all of them — one S2C 0x66 per victim per tick, the shape both live
        captures show (20261020: tick 1 damaged 4042 while 4043 nearby only
        took the knockback 0x47; 20261021 cast at t=108.65 damaged 4044 and,
        one tick later, 4043 — the server never bundles two victims in one
        0x66 frame). Non-area skills keep the single-target resolution.
        """
        reach = (float(skill.get("area") or 0)
                 or float(skill.get("range") or 0)
                 or TUTORIAL_ATTACK_RANGE_UNITS)
        area_cast = bool(skill.get("area"))
        in_range = []
        selected = None
        for monster in self.monsters():
            if monster.get("hp", 0) <= 0:
                continue
            distance = math.hypot(monster["x"] - x, monster["z"] - z)
            if distance > reach:
                continue
            if monster.get("id") == self.selected:
                selected = monster
            in_range.append((distance, monster))
        if not area_cast:
            # No area column: the cast stays one-target (nearest/selected).
            selected = selected or (
                min(in_range, key=lambda pair: pair[0])[1] if in_range else None)
            return [selected] if selected else []
        in_range.sort(key=lambda pair: pair[0])
        if selected is not None:
            in_range = [(d, m) for d, m in in_range if m is not selected]
            in_range.insert(0, (0.0, selected))
        return [m for _d, m in in_range]

    def _target(self, skill: dict, x: int, z: int) -> dict | None:
        """The creature a cast hit: the selected one, else the nearest alive.

        The selected creature counts even when it is dead (answer() animates a
        corpse cast without damage), so clicking a target that died this
        instant does not stick the client on a self-cast.
        """
        if skill.get("targetType", 1) == 1:
            # A self skill never hits a creature.
            return None
        reach = (float(skill.get("range") or 0) or float(skill.get("area") or 0)
                 or TUTORIAL_ATTACK_RANGE_UNITS)
        if self.selected is not None:
            for monster in self.monsters():
                if (monster.get("id") == self.selected
                        and math.hypot(monster["x"] - x, monster["z"] - z) <= reach):
                    return monster
        best = None
        best_distance = reach
        for monster in self.monsters():
            if monster.get("hp", 0) <= 0:
                continue
            distance = math.hypot(monster["x"] - x, monster["z"] - z)
            if distance <= best_distance:
                best_distance = distance
                best = monster
        return best

    def _build(self, options: dict) -> bytes | None:
        try:
            reply = self.worker.build(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "skill_reply_failed", "error": str(error),
                         **options})
            return None
        return reply["wire"]


# The captured 0x5b for Lv23->24 carried the 9-byte tail
# "0a0000000000000a00". Its meaning (SP/stat points) is not proven, and the
# Qeon image dump is not present in this checkout to disassemble handler
# 0x4e1722, so the lab sends zeros and records only level/exp it knows.
def scene_name_for_map(map_id: int, scenes_path: Path = ZONE_SCENES) -> str | None:
    """Lab scene name for a map id, or None when the map has no scene."""
    return get_file_catalog().scene_for_map(map_id, scenes_path)


def map_id_for_scene(scene: str, scenes_path: Path = ZONE_SCENES) -> int | None:
    """Map id of a lab scene (the reverse of scene_name_for_map)."""
    return get_file_catalog().map_for_scene(scene, scenes_path)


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
        """Counter-hit damage and the floor that keeps the character alive.

        The lab character carries the live character's pool (9869 HP), so the
        old fixed 8/24 point bites are invisible on the client's bar. The
        counter now takes a tenth of the pool (and the floor a third), which
        keeps the bar moving and leaves room for a potion to matter.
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

    def _reward(self, monster: dict) -> None:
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

    def _respawn(self) -> None:
        """Answer the townstone request the way the recorded server did (C5).

        Sends the 0x33 subtype-0x8a XP-loss notice and, when the caller gave a
        respawn scene and live entry state, a fresh zone entry. The live
        session arrived in map 2 (a town with no lab scene); the lab re-enters
        the last entered scene (respawn_scene follows every re-arm), by
        default the session's start zone.
        """
        loss = self._death_loss()
        if self.progression is not None:
            self.progression["exp"] = max(0, self.progression["exp"] - loss)
            callback = self.progression.get("on_xp_loss")
            if callback is not None:
                callback(loss)
        try:
            message = self.worker.build({"kind": "xp-loss", "amount": loss})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "zone_xp_loss_failed", "error": str(error)})
        else:
            self.outbox.append((f"zone:xp-loss:{loss}", message["wire"]))
        if self.respawn_scene is not None and self.entry_state is not None:
            try:
                entry = self.worker.build({"kind": "entry",
                                           "scene": self.respawn_scene,
                                           **self.entry_state()})
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "zone_respawn_entry_failed", "error": str(error)})
            else:
                self.outbox.append(("zone:respawn-entry", entry["wire"]))
        self.player_hp = int(self.vitals.get("max_hp", TUTORIAL_LAB_PLAYER_HP))
        self.vitals["hp"] = self.player_hp
        self._synced_hp = self.player_hp
        self.dead = False
        if self.map_state is not None and self.respawn_scene is not None:
            respawn_map = map_id_for_scene(self.respawn_scene)
            if respawn_map is not None:
                self.map_state["map_id"] = respawn_map
        self.record({"kind": "zone_respawn", "xp_loss": loss,
                     "scene": self.respawn_scene})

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


def _load_scene_mobs(map_id: int, scenes_path: Path = ZONE_SCENES,
                     stats_path: Path = TUTORIAL_NPC_STATS) -> tuple[str | None, dict]:
    """(scene name, mobs) for a map id; (None, {}) when the map has no
    monster catalog. Shared by open_zone_combat and the warp re-arm."""
    catalog = get_file_catalog()
    try:
        scenes = catalog.load_json(Path(scenes_path))
        stats = catalog.load_json(Path(stats_path))
    except (OSError, ValueError):
        return None, {}
    for name, record in scenes.items():
        if record.get("mapId") == map_id:
            if not record.get("spawnCatalog"):
                return name, {}
            return name, load_zone_mobs(record, scenes_path.parent, stats)
    return None, {}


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
