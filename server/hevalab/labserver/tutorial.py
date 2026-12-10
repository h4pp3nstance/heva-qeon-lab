"""Tutorial domain: collision boxes, TutorialTriggers, open_tutorial (moved verbatim)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .combat import SkillResponder
from .position import PositionSamples
from .tutorial_combat import CombatMixin
from .tutorial_devices import DeviceMixin
from .tutorial_events import EventMixin
from .tutorial_hazards import HazardMixin
from .tutorial_spec import inside_tutorial_box, load_tutorial_boxes, load_tutorial_objects  # noqa: F401  (re-exported)
from .constants import (
    EVENT_PARENT, SKILL_CAST_OPCODE,
    SKILL_TARGET_CAST_OPCODE,
    TUTORIAL_CATALOG,
    TUTORIAL_DRIVER,
    TUTORIAL_ENTRY_SCENE_DELAY,
    TUTORIAL_ENTRY_SCENE_HANDLER, TUTORIAL_ENTRY_SCENE_NAME,
    TUTORIAL_ENTRY_SCENE_OBJECT, TUTORIAL_EVENTS, TUTORIAL_EVENT_END_OPCODE, TUTORIAL_LAB_PLAYER_HP,
    TUTORIAL_LAZY_ENTITY_SEQ, TUTORIAL_MAP_ID, TUTORIAL_NPC_STATS,
    TUTORIAL_SWING_LEGACY_OPCODE, TUTORIAL_SWING_OPCODE,
    TUTORIAL_TALK_OPCODE,
    TUTORIAL_DEVICE_USE_OPCODE, TUTORIAL_TARGET_OPCODE,
    TUTORIAL_GATE_DEVICES,
    TUTORIAL_DEVICE_ENTRY_STATES,
)
from .fixture_data import entry_spawn
from .proto import parse_position_frame
from .session import log
from .shop import portal_state


class TutorialTriggers(HazardMixin, CombatMixin, EventMixin, DeviceMixin, PositionSamples):
    """Server-driven tutorial collision boxes for map 36.

    The original server watched the client's position reports and answered a
    collision box with its bound EF_* handler (SetEventFunction in
    script/zone/tutorial_map.gm). The lab mirrors that: every decoded position
    report tests the player against the armed boxes, a rising edge queues the
    handler once, and the handler's RunClientScript is delivered as S2C 0x6c
    riding on the client frame being answered (no socket writes of its own).

    What the lab can already deliver runs here: the handler's own
    SetObjectActivate state machine (which boxes/arrows are live, including the
    handler disabling its own box), RunClientScript and SetPause (S2C 0x22;
    the client's own end-of-scene 0x01 notification releases it). Tip and
    message triggers (DoUserEventTrigger) and LinkToDevice still wait for their
    opcodes, so every fire records what the recorded script asked for
    ("pending") next to what the lab delivered.

    One scene is not in the recorded zone script: the recorded server started scene
    1 from its quest layer (captures/sesi-referensi, §11.8), so the
    driver carries it as a synthetic one-shot handler and plays it shortly after
    arming.
    """

    def __init__(self, worker, connection: int, boxes: dict[str, dict],
                 objects: dict[str, dict], spec: dict, log_path: Path, log_event,
                 map_id: int = TUTORIAL_MAP_ID, clock=time.monotonic,
                 events: dict | None = None, state=None, stats: dict | None = None,
                 practice_dummy: bool = False, shop=None, map_state: dict | None = None):
        self.worker = worker
        self.connection = connection
        self.map_id = map_id
        # Shared session map, updated when the tutorial warp loads the next
        # zone so a snapshot records where the character actually ended up.
        self.map_state = map_state
        # The loot store a ground drop must reach: the C2S 0x54 pickup only
        # answers entries in QashShop.ground_items (answer_loot).
        self.shop = shop
        self.boxes = boxes
        self.objects = objects
        # Zone event table rows for the triggers the recorded script raises
        # (WarpTown -> Chico_Beach03, TIP_* -> the tutorial tips) and the live
        # wallet/bag copy a zone entry re-asserts.
        self.events = events or {}
        # The zone event table rows: a trigger name and the actions the
        # recorded server runs for it (qeon/tools/evt_table.py).
        self.records = self.events.get("records", {})
        # heva_npc row by its NAME_ID (MON_Tu_Crystal_N_1 -> row 467): the event
        # table names event-driven creatures by row NAME, the MIF catalog only
        # carries the keyed ones (Kasias x3, BOSS...), so lazy spawns resolve
        # their template through the creature table.
        self.row_by_name = {}
        # The event table spells the zone script handlers its own way
        # (On_Scene04) while tutorial_map.gm defines them as ON_SCENE04.
        self.handlers = {name.upper(): name for name in spec["handlers"]}
        # A trigger without actions of its own delegates to its numbered
        # siblings (Mon_M1_Kasias_Dead -> Mon_M1_Kasias_Dead_1).
        self.child_events: dict[str, list[str]] = {}
        for name in self.records:
            parent = EVENT_PARENT.match(name)
            if parent:
                self.child_events.setdefault(parent.group(1), []).append(name)
        # Spawn rows the event table names (NPC_Tu_Crystal_N_1) map to the
        # MIF key of the same creature in the zone's spawn catalog.
        self.spawn_keys: dict[str, str] = {}
        for key, placement in objects.items():
            self.spawn_keys.setdefault(str(placement.get("name", "")).upper(), key)
        # The monsters of the zone with their hit points and death event
        # (data/heva_npc.xtb columns 10 and 35).
        stats_rows = (stats or {}).get("rows", {})
        # heva_npc row by its NAME_ID (MON_Tu_Crystal_N_1 -> row 467): the
        # event table names event-driven creatures by row NAME, the MIF catalog
        # only carries the keyed ones (Kasias x3, BOSS...), so lazy spawns
        # resolve their template through the creature table.
        row_by_name = {str(entry.get("name", "")).upper(): int(row)
                       for row, entry in stats_rows.items() if entry.get("name")}
        self.monsters: dict[str, dict] = {}
        self.objects_by_id: dict[int, dict] = {}
        # Running total experience the character carries; S2C 0x5a always
        # sends the new total, never the delta.
        self.exp = 0
        for key, placement in objects.items():
            row = placement.get("row")
            entry = stats_rows.get(str(row)) if row is not None else None
            record = {"key": key, "row": row, "id": placement.get("id"),
                      "x": placement["x"], "z": placement["z"],
                      "click_event": (entry or {}).get("clickEvent", "")}
            if placement.get("id") is not None:
                self.objects_by_id[placement["id"]] = record
            if not entry or not entry.get("monster"):
                continue
            self.monsters[key] = {**record, "hp": entry["hp"], "max_hp": entry["hp"],
                                  "exp": entry.get("exp", 0),
                                  "death_event": entry.get("deathEvent", "")}
        # Kill groups behind the ground truth pacing (captures/
        # sesi-referensi): creature rows that share a heva_npc name
        # base form one fight group. The Kasias trio shares one row template
        # (MON_Tu_Kasias_N_N / Mon_M1_Kasias_Dead) and delivered nothing per
        # kill (kills at 61.6/62.6/65.3); its row came once, at the trio's
        # fall. Three Creature rows with a bare trailing digit (the Statues of
        # Despair, MON_Tu_Pot_N_Desperate1..3) keep their own rows per kill and
        # complete with the dying row's "-0" companion, which is what placed
        # PotPalor beside TIP_Tutorial006 at t=25.643. A digit after an
        # underscore suffix (Crystal_N_1..4) keeps rows separate so the
        # crystal kill chains stay per crystal.
        groups: dict[str, dict] = {}
        group_of: dict[str, str] = {}
        for key, monster in self.monsters.items():
            entry = stats_rows.get(str(monster["row"]))
            name = str((entry or {}).get("name") or "")
            if not name:
                continue
            if len(name) > 1 and name[-1].isdigit() and name[-2:-1] != "_":
                name = name[:-1]
            group = groups.setdefault(name, {"events": set(), "pending": set()})
            group["events"].add(monster["death_event"])
            group["pending"].add(key)
            group_of[key] = name
        self.death_groups = {base: group for base, group in groups.items()
                             if len(group["pending"]) > 1}
        # key -> group base, only for creatures in a multi-member group.
        self.death_groups_of = {key: base
                                for key, base in group_of.items()
                                if base in self.death_groups}
        # The conversation pages used so far (see TUTORIAL_TALK_PAGES) so a
        # later talk and a kill-chain advance never replay the same page.
        self.conversation_used: set[str] = set()
        # The conversation page a scene cutscene's pause release hands over
        # (TUTORIAL_SCENE_RELEASE_PAGES): set when the handler pauses the zone,
        # fired when the client's end-of-scene notification releases it.
        self.release_page: str | None = None
        # Tips that arrived while a cutscene held the zone; they go out when
        # the client releases the pause.
        self.deferred_tips: list[tuple[str | None, str, str]] = []
        self.state = state or (lambda: {})
        # The recorded server's quest layer starts the intro cutscene, not the
        # recorded zone script, so the driver carries it as a synthetic handler
        # next to the .gm handlers instead of touching the generated spec.
        handlers = dict(spec["handlers"])
        handlers[TUTORIAL_ENTRY_SCENE_HANDLER] = [
            {"type": "script", "object": TUTORIAL_ENTRY_SCENE_OBJECT,
             "name": TUTORIAL_ENTRY_SCENE_NAME},
            # The live capture pauses the zone with the same 0x22 right after
            # the intro scene's 0x6c (t=2.938 -> t=2.939).
            {"type": "pause", "level": 1}]
        self.spec = {**spec, "handlers": handlers}
        # LinkToDevice pairs from the .gm InitZone (spec "links"): using
        # the target device also activates the linked device (the M3
        # lever raises the bridge and its collision box).
        self.device_links: dict[str, list[str]] = {}
        for link in spec.get("links", []):
            self.device_links.setdefault(str(link["target"]), []).append(
                str(link["device"]))
        self.clock = clock
        self.armed = set(boxes) - set(spec["initOff"])
        # The scene-managed creatures InitZone switches off: the recorded server
        # mirrors SetObjectActivate(key, 0) by never carrying them in the entry
        # spawn burst (captures/sesi-referensi t=1.289: 38 of 48
        # [NPC/MOB] rows) and spawns one on demand when a handler/event row
        # switches it on (Kasias x3 at Z36_Event003 t=44.826, BOSS at
        # EF_Scene07 t=241.074). The entry set is therefore the catalog minus
        # initOff, and activations below re-deliver the missing pairs.
        init_off = {str(key).lower() for key in spec.get("initOff", [])}

        def placement_id(key: str):
            placement = objects.get(key)
            return placement.get("id") if placement else None

        self.init_off_keys = init_off
        # Only creatures become lazy entity spawns; InitZone-off devices get
        # a device spawn on first activation instead (see _activate).
        self.lazy_keys = {key for key in self.monsters
                          if key.lower() in init_off and placement_id(key) is not None}
        self.spawned = {placement["id"] for key, placement in objects.items()
                        if key.lower() not in init_off and placement.get("id") is not None}
        # Entry-burst devices must not count as spawned just because the
        # InitZone-off list omits them (the M3 lever and DemonGate are
        # not listed there, yet no fixture frame spawns them): they are
        # (re)spawned with their live fieldC/tail at first entry.
        for entry_key in TUTORIAL_DEVICE_ENTRY_STATES:
            entry_placement = objects.get(entry_key)
            if entry_placement is not None:
                self.spawned.discard(entry_placement.get("id"))
        self.lazy_seq = TUTORIAL_LAZY_ENTITY_SEQ
        self.inside: set[str] = set()
        self.queue: list[tuple[str | None, str]] = []
        self.outbox: list[tuple[str, bytes]] = []
        # Skill kills queue here until the 0x66 tick is on the wire:
        # live answers damage first, script second (capture t=275.827/8).
        self._pending_kill_chains: list[dict] = []
        self.paused = False
        self.sampled: tuple[float, float, float] | None = None
        self.sampled_at: float | None = None
        self.timers: list[tuple[float, str]] = [
            (self.clock() + TUTORIAL_ENTRY_SCENE_DELAY, TUTORIAL_ENTRY_SCENE_HANDLER)]
        # Deferred-send slot for the TU_Step platform status sync (0x3d);
        # armed by set_scheduler, which also hands it to the skill responder.
        self._schedule = None
        self._platform_sync_generation = 0
        # Last TU_water_up fountain firing (module clock) and the
        # scheduler-tick generation that re-checks it while the player
        # stands in the pit (see _water_tick).
        self._water_last_fired: float | None = None
        self._water_tick_generation = 0
        # Cannon object ids the player is currently inside (edge trigger).
        self._cannon_inside: set[int] = set()
        # The Stone Barriers gate warp already fired (one-way): the zone
        # re-entry it sends must never repeat on later reports.
        self._gate_warped = False
        # Entry-burst visual devices spawn at first entry (see
        # constants.py): live carries them in the entry burst, not at
        # their first activation.
        self._entry_devices_spawned = False
        # Floor-fire columns (TR_FIRE_UP_2) and their periodic status
        # tick generation (see _fire_status).
        self._fire_generation = 0
        # Creature chase tick generation (Kasias/BOSS walk to the player
        # with S2C 0x47 legs; see _roam_tick and NATIVE-ROAMING.md).
        self._roam_tick_generation = 0
        self._fire_devices = [device for device in TUTORIAL_GATE_DEVICES
                              if device["row"] == 527]
        self.position: str | None = None
        # Position reports with their monotonic timestamps: the skill tick is
        # judged at the moment it was due, which can fall between two reports
        # (the client only reports at move start/stop).
        self.position_samples: list[tuple[float, float, float]] = []
        # The player's hit points live in the shop's vitals (the spawn frame's
        # real pool: 9869 HP for the live character), so a monster's counter
        # hit and a potion use move the same number. Without a shop the driver
        # keeps the old lab estimate of 80 HP.
        vitals = (self.state() or {}).get("vitals")
        self.vitals = vitals if vitals is not None else {"hp": TUTORIAL_LAB_PLAYER_HP,
                                                         "mp": 0, "max_hp": TUTORIAL_LAB_PLAYER_HP,
                                                         "max_mp": 0}
        self.player_hp = int(self.vitals.get("hp", TUTORIAL_LAB_PLAYER_HP))
        self.trigger_log = log_path.open("x")
        self.log_event = log_event
        # Baked sibling NPCs a scene replaced (Closed Space Marble -> killable
        # crystal), keyed by the replacement creature's key; a kill restores.
        self.hidden_npc: dict[str, tuple[int, str]] = {}
        # The practice creature the lab places next to the character.
        self.dummy_spawned = False
        self.practice_dummy = practice_dummy
        self.stats_rows = stats_rows
        self.row_by_name = row_by_name
        # The client's own skill casts (C2S 0x62) are answered with the impact
        # and the hit, the same two frames the recorded server sends. The
        # responder re-tests the second tick against this connection's latest
        # position report, because the sweep follows the player.
        self.skills = SkillResponder(worker, self.record, self._skill_monsters,
                                      self._skill_damage,
                                      position=self._skill_position,
                                      clock=self.clock)

    def answer(self, frame: dict) -> list[tuple[str, bytes]]:
        # Outside the tutorial map this driver is inert (user run
        # 20261210-070304: after the skip-scroll warp to Chico at map
        # 4, tutorial_talk events kept firing for Kasias at t=40-107).
        # The per-helper guards below skipped sending but still recorded
        # and processed frames; gate the whole entry point instead. The
        # shared outbox is drained by whoever sent last, so returning
        # empty here leaks nothing.
        if (self.map_state is not None
                and self.map_state.get("map_id") not in (None, TUTORIAL_MAP_ID)):
            return []
        packed = parse_position_frame(frame.get("logicalHex", ""))
        if packed is not None:
            self.position = packed
            self._sample_position(packed)
            self._enter(packed)
        elif frame.get("opcode") == TUTORIAL_TARGET_OPCODE:
            self._select(frame)
        elif frame.get("opcode") in (TUTORIAL_SWING_OPCODE, TUTORIAL_SWING_LEGACY_OPCODE):
            self._swing(frame)
        elif frame.get("opcode") == SKILL_CAST_OPCODE:
            self.outbox.extend(self.skills.answer(frame))
            self._flush_pending_kill_chains()
        elif frame.get("opcode") == SKILL_TARGET_CAST_OPCODE:
            self.outbox.extend(self.skills.answer_target(frame))
            self._flush_pending_kill_chains()
        elif frame.get("opcode") == TUTORIAL_TALK_OPCODE:
            self._talk(frame)
        elif frame.get("opcode") == TUTORIAL_DEVICE_USE_OPCODE:
            self._device_use(frame)
        elif frame.get("opcode") == TUTORIAL_EVENT_END_OPCODE and self.paused:
            # The recorded zone script's On_EventEnd is SetPause(hZone, 0):
            # the client's own end-of-scene notification releases the pause
            # (live capture: C2S 0x01 and S2C 0x22 00000000ff share t=6.708).
            if self._pause(0):
                self.record({"kind": "tutorial_pause", "origin": None,
                             "trigger": "On_EventEnd", "delivered": ["pause:off"]})
                # The scene whose cutscene just ended may hand the next
                # conversation phase over here (live t=12.789 pause off ->
                # t=15.117 statue page: pots + arrows + TIP_ATTACK). A page
                # another release already ran must not replay (a second
                # Event002-style pause release in one tutorial would
                # re-spawn the statues).
                page = self.release_page
                if page and self.conversation_used.isdisjoint({page}):
                    self.release_page = None
                    self.conversation_used.add(page)
                    self.record({"kind": "tutorial_release_page",
                                 "origin": "release", "event": page})
                    self.fire_event("release", page)
        self._flush_timers()
        self._drain()
        replies = self.outbox
        self.outbox = []
        return replies

    def _select(self, frame: dict) -> None:
        """Record the entity the client selected, without touching hit points.

        C2S 0x52 is the client announcing a selection change, not a swing: the
        two frames in the 20 Oct capture sit in town 15 s apart (entity 2100
        type 7, then 2101 type 4 right after a talk) while the fight itself
        carried 50 C2S 0x4d swings and no 0x52 at all. Treating it as an attack
        would take a hit off whatever the player merely targeted with Z.
        """
        target = self._target(frame)
        if target is None:
            self.record({"kind": "tutorial_target", "target": None,
                         "reason": "no object with that world id"})
            return
        # A skill cast carries no target, so the creature the client selected
        # is the one a following cast hits.
        self.skills.select(target.get("id"))
        self.record({"kind": "tutorial_target", "target": target["key"],
                     "world_id": target.get("id"),
                     "monster": target["key"] in self.monsters})

def open_tutorial(fixture: list[dict], worker, out: Path, events: list, lock: threading.Lock,
                  driver_path: Path = TUTORIAL_DRIVER,
                  catalog_path: Path = TUTORIAL_CATALOG,
                  event_path: Path = TUTORIAL_EVENTS,
                  stats_path: Path = TUTORIAL_NPC_STATS,
                  shop=None, practice_dummy: bool = False, clock=None,
                  map_state: dict | None = None):
    """Arm the tutorial box watcher when the fixture enters map 36."""
    if worker is None:
        return None
    spawn = entry_spawn(fixture)
    if spawn is None or spawn[1] != TUTORIAL_MAP_ID:
        log(events, lock, {"kind": "tutorial_idle",
                           "map_id": spawn[1] if spawn else None,
                           "reason": "fixture has no map-36 entry frame"})
        return None
    connection, map_id = spawn
    try:
        spec = json.loads(driver_path.read_text())
        objects = load_tutorial_objects(catalog_path)
        boxes = load_tutorial_boxes(spec, objects)
        triggers = TutorialTriggers(worker, connection, boxes, objects, spec,
                                    out / "tutorial.jsonl",
                                    lambda event: log(events, lock, event), map_id=map_id,
                                    events=json.loads(event_path.read_text()),
                                    state=lambda: portal_state(shop),
                                    practice_dummy=practice_dummy,
                                    stats=json.loads(stats_path.read_text())
                                    if stats_path.exists() else {},
                                    clock=clock or time.monotonic,
                                    shop=shop, map_state=map_state)
    except (OSError, ValueError, KeyError) as error:
        log(events, lock, {"kind": "tutorial_unavailable", "error": str(error)})
        print(f"Tutorial driver disabled ({error})", flush=True)
        return None
    scripts = sorted(action["name"] for actions in spec["handlers"].values()
                     for action in actions if action["type"] == "script")
    log(events, lock, {"kind": "tutorial_ready", "map_id": map_id, "connection": connection,
                       "boxes": len(boxes), "armed": sorted(triggers.armed),
                       "missing": sorted(set(spec["bindings"]) - set(boxes)),
                       "scripts": scripts})
    print(f"Tutorial driver armed for mapId {map_id} (conn {connection}): "
          f"{len(boxes)} boxes, {len(triggers.armed)} armed, "
          f"{len(scripts)} client scripts", flush=True)
    return triggers
