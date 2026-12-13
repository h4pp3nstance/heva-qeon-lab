"""Skill responder domain: buff-probe helpers, skill status slots, and
SkillResponder (moved verbatim from combat.py)."""

from __future__ import annotations

import math
import os
import time

from .constants import (
    LAB_PLAYER_WORLD_ID, POSITION_RETRY_DELAY, POSITION_RETRY_LIMIT,
    QUICK_SLOTS_PATH, SKILL_CAST_END_DELAY, SKILL_TARGET_CAST_OPCODE,
    SKILL_TICK_DELAY, TABLES, TUTORIAL_ATTACK_RANGE_UNITS,
)
from .common.xtb import get_xtb_store
from .fixture_data import load_quick_slots, skill_for_slot
from .proto import parse_skill_cast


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
