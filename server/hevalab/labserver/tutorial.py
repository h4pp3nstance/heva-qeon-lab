"""Tutorial domain: collision boxes, TutorialTriggers, open_tutorial (moved verbatim)."""

from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

from .combat import SkillResponder
from .damage import damage_roll
from .mob import advance_toward, counter_pacing as _shared_counter_pacing
from .position import PositionSamples
from .constants import (
    EVENT_PARENT, GROUND_ITEM_OWNER_ID, LAB_PLAYER_WORLD_ID, SKILL_CAST_OPCODE,
    SKILL_TARGET_CAST_OPCODE,
    TUTORIAL_ATTACK_RANGE_UNITS, TUTORIAL_BOX_DIMENSIONS, TUTORIAL_CATALOG,
    TUTORIAL_COUNTER_DAMAGE, TUTORIAL_COUNTER_FLOOR, TUTORIAL_DRIVER,
    TUTORIAL_ENTITY_ID_BASE, TUTORIAL_ENTRY_SCENE_DELAY,
    TUTORIAL_ENTRY_SCENE_HANDLER, TUTORIAL_ENTRY_SCENE_NAME,
    TUTORIAL_ENTRY_SCENE_OBJECT, TUTORIAL_EVENTS, TUTORIAL_EVENT_DEPTH,
    TUTORIAL_EVENT_END_OPCODE, TUTORIAL_GROUND_LOOT,
    TUTORIAL_GROUND_LOOT_ITEM, TUTORIAL_HUGE_RADIUS_UNITS,
    TUTORIAL_KILL_COMPLETION_LINKS, TUTORIAL_LAB_PLAYER_HP,
    TUTORIAL_LAZY_ENTITY_SEQ, TUTORIAL_MAP_ID, TUTORIAL_NPC_STATS,
    TUTORIAL_PAUSE_FLAG, TUTORIAL_PAUSE_MODE, TUTORIAL_PAUSE_RUN_MODE,
    TUTORIAL_PRACTICE_DUMMY_KEY, TUTORIAL_PRACTICE_DUMMY_OFFSET,
    TUTORIAL_PLATFORM_OBJECT_ID, TUTORIAL_PLATFORM_STATUS_STATE,
    TUTORIAL_PLATFORM_SYNC_FIRST_DELAY, TUTORIAL_PLATFORM_SYNC_INTERVAL,
    TUTORIAL_PRACTICE_DUMMY_ROW, TUTORIAL_PRACTICE_DUMMY_SEQ,
    TUTORIAL_ROAM_LEASH_UNITS, TUTORIAL_ROAM_SIGHT_UNITS,
    TUTORIAL_ROAM_TICK_SECONDS,
    TUTORIAL_SAMPLE_STEP,
    TUTORIAL_SWING_LEGACY_OPCODE, TUTORIAL_SWING_OPCODE,
    TUTORIAL_SCENE_RELEASE_PAGES, TUTORIAL_TALK_KILLS, TUTORIAL_TALK_OPCODE,
    TUTORIAL_TALK_PAGES, TUTORIAL_TALK_PREREQS, TUTORIAL_TARGET_OFFSET,
    TUTORIAL_DEVICE_USE_OPCODE, TUTORIAL_TARGET_OPCODE,
    TUTORIAL_VERTICAL_SLACK_UNITS,
    TUTORIAL_CANNONS, TUTORIAL_CANNON_RADIUS_UNITS,
    TUTORIAL_FIRE_CYCLE_SECONDS,
    TUTORIAL_FIRE_FIRST_DELAY_SECONDS, TUTORIAL_FIRE_STATUS_STATE,
    TUTORIAL_GATE_DEVICES,
    TUTORIAL_GATE_SPAWN, TUTORIAL_GATE_WARP,
    TUTORIAL_GATE_WARP_RADIUS_UNITS,
    TUTORIAL_STONEMAN_GATE_ROWS, TUTORIAL_STONEMAN_GATE_SPAWN_FIELDC,
    TUTORIAL_STONEMAN_GATE_STATE_LIVE, TUTORIAL_STONEMAN_GATE_STATE_OPEN,
    TUTORIAL_DEVICE_BREAK_FLAGS, TUTORIAL_DEVICE_BREAK_ROWS,
    TUTORIAL_DEVICE_ENTRY_STATES, TUTORIAL_DEVICE_STATUS_OVERRIDES,
    TUTORIAL_WATER_COOLDOWN_SECONDS, TUTORIAL_WATER_GROUND_BANDS,
    TUTORIAL_WATER_OBJECT_ID, TUTORIAL_WATER_RADIUS_UNITS,
    TUTORIAL_WATER_STATUS_FLAGS, TUTORIAL_WATER_STATUS_STATE,
    TUTORIAL_WATER_TICK_SECONDS, TUTORIAL_WATER_X, TUTORIAL_WATER_Z,
    TUTORIAL_WALK_RISE,
    TUTORIAL_WALK_SPAN, TUTORIAL_WALK_SPEED,
    TUTORIAL_ROAM_ATTACK_COOLDOWN_SECONDS, ZONE_ROAM_BODY_ALLOWANCE_UNITS,
)
from .fixture_data import entry_spawn
from .proto import pack_position, parse_position_frame, unpack_position
from .session import log
from .shop import portal_state


def load_tutorial_objects(catalog_path: Path) -> dict[str, dict]:
    """MIF key -> placement for the rows of a zone's spawn catalog.

    The recorded zone script addresses objects by their MIF key
    (RunClientScript(hZone, "Key_Eff_M1_DemonGate", "Z36_Event002"),
    SetObjectActivate(hZone, "Key_Dev_M1_SCEBox1", 0)), so the driver needs the
    same key -> placement map the original server had. Keys are the MIF's first
    column and reached the catalog with mif_spawns.py.

    ``id`` is the world id the client knows the object by: NPC/MOB rows are
    spawned as entities (2000 + seq) and [DEVICE Info] rows as devices
    (101 + seq), which is what SetObjectActivate (S2C 0x6a) names.

    NPC rows without a MIF key (``None_Key``) never appear in the zone
    script, but they still spawn in the entry burst, so a keyless creature
    needs a synthetic ``name#seq`` registry key or combat cannot resolve
    its world id (the two corridor Wiverns, seq 4/5: live 061441 fought and
    killed both, 9634 damage each). Devices keep the old skip: no script
    addresses a keyless device by key, and the one named platform
    (TU_Step) rides the fixture's own device spawn instead.
    """
    catalog = json.loads(catalog_path.read_text())
    objects: dict[str, dict] = {}
    for kind, entries in (("device", catalog.get("devices", [])),
                          ("npc", catalog.get("npcs", []))):
        for entry in entries:
            key = entry.get("key")
            if kind == "npc" and (not key or key == "None_Key" or key in objects):
                base = f"{entry.get('name') or 'npc'}#{entry.get('seq', 0)}"
                key = base
                suffix = 1
                while key in objects:
                    suffix += 1
                    key = f"{base}#{suffix}"
            elif not key or key == "None_Key" or key in objects:
                continue
            if kind == "device":
                world_id = entry.get("worldId")
            else:
                world_id = TUTORIAL_ENTITY_ID_BASE + entry.get("seq", 0)
            objects[key] = {"name": entry.get("name", ""), "x": entry["x"], "z": entry["z"],
                            "y": entry.get("y", entry.get("height")),
                            "heading": entry.get("headingDegrees", 0), "id": world_id,
                            "row": entry.get("templateIndex"),
                            # [DEVICE Info] rows carry their table row in
                            # "row", not "templateIndex"; kept apart from
                            # "row" because device rows share numbers with
                            # heva_npc rows and must never read as creatures.
                            "deviceRow": entry.get("row") if kind == "device" else None}
    return objects


def load_tutorial_boxes(spec: dict, objects: dict[str, dict]) -> dict[str, dict]:
    """Bound collision boxes with the geometry of their own MIF row."""
    boxes: dict[str, dict] = {}
    for key in spec["bindings"]:
        placement = objects.get(key)
        if placement is None:
            continue
        box = {"x": placement["x"], "z": placement["z"], "y": placement["y"],
               "heading": placement["heading"], "dx": 0, "dy": 0, "dz": 0,
               "radius": None}
        match = TUTORIAL_BOX_DIMENSIONS.search(placement["name"])
        if match:
            box["dx"], box["dy"], box["dz"] = (int(value) for value in match.groups())
        else:
            # BBox_HUGE rows carry a shared weather PBM instead of a size.
            box["radius"] = TUTORIAL_HUGE_RADIUS_UNITS
        boxes[key] = box
    return boxes


def inside_tutorial_box(box: dict, x: int, z: int, y: int) -> bool:
    """Point-in-box test in the box's own frame (MIF heading = yaw degrees).

    The world delta is rotated into the box axes; heading-0 rows (the whole
    first corridor) are unaffected by the sign of that rotation, and
    qeon/tests/test_tutorial_triggers.py pins the choice so a runtime check
    against an elongated slanted box only has to flip one expression.
    """
    if box["radius"] is not None:
        return (x - box["x"]) ** 2 + (z - box["z"]) ** 2 <= box["radius"] ** 2
    if box["dy"] and abs(y - box["y"]) > box["dy"] / 2 + TUTORIAL_VERTICAL_SLACK_UNITS:
        return False
    radians = math.radians(box["heading"])
    cos, sin = math.cos(radians), math.sin(radians)
    dx = x - box["x"]
    dz = z - box["z"]
    local_x = dx * cos - dz * sin
    local_z = dx * sin + dz * cos
    return abs(local_x) <= box["dx"] / 2 and abs(local_z) <= box["dz"] / 2


class TutorialTriggers(PositionSamples):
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

    def set_scheduler(self, schedule) -> None:
        """Give the skill responder the connection's deferred send slot (the
        second hit tick and the settle go out about a second after the cast).

        Also arms the TU_Step platform status sync, the TU_water_up
        fountain re-check, and the TR_FIRE_UP_2 floor-fire cycle on the
        same slot: the connection loop flushes due deferred replies
        every CONNECTION_TICK even while the client is idle, which the
        answer()-driven timers cannot promise (the client only reports
        position at move start/stop).
        """
        self.skills.schedule = schedule
        self._schedule = schedule
        self._platform_sync_generation += 1
        generation = self._platform_sync_generation
        schedule(TUTORIAL_PLATFORM_SYNC_FIRST_DELAY,
                 f"tutorial:object-status:{TUTORIAL_PLATFORM_OBJECT_ID}",
                 lambda: self._platform_status(generation))
        self._water_tick_generation += 1
        water_generation = self._water_tick_generation
        schedule(TUTORIAL_WATER_TICK_SECONDS,
                 f"tutorial:water-tick:{TUTORIAL_WATER_OBJECT_ID}",
                 lambda: self._water_tick(water_generation))
        self._fire_generation += 1
        fire_generation = self._fire_generation
        schedule(TUTORIAL_FIRE_FIRST_DELAY_SECONDS,
                 "tutorial:fire-columns",
                 lambda: self._fire_status(fire_generation))
        self._roam_tick_generation += 1
        roam_generation = self._roam_tick_generation
        # Tutorial chase runs by default: it is one 0x4d order per
        # activation, user-verified smooth and crash-free across manual
        # sessions. (ZoneCombat's 0x47 wander stays QC_ROAM-gated until
        # its boot-probe crashes are explained; see NATIVE-ROAMING.md.)
        schedule(TUTORIAL_ROAM_TICK_SECONDS,
                 "tutorial:roam-tick",
                 lambda: self._roam_tick(roam_generation))

    def _platform_status(self, generation: int) -> bytes | None:
        """Send one S2C 0x3d status frame for the TU_Step platform and
        re-arm the next one. A stale generation (a newer scheduler took
        over) ends the chain silently; outside the tutorial map the tick
        is skipped but the chain stays alive for a warp back.
        """
        if generation != self._platform_sync_generation or self._schedule is None:
            return None
        self._schedule(TUTORIAL_PLATFORM_SYNC_INTERVAL,
                       f"tutorial:object-status:{TUTORIAL_PLATFORM_OBJECT_ID}",
                       lambda: self._platform_status(generation))
        if (self.map_state is not None
                and self.map_state.get("map_id") not in (None, TUTORIAL_MAP_ID)):
            return None
        try:
            reply = self.worker.build({"kind": "object-status",
                                        "objectId": TUTORIAL_PLATFORM_OBJECT_ID,
                                        "state": TUTORIAL_PLATFORM_STATUS_STATE,
                                        "flags": 0})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_object_status_failed",
                         "object_id": TUTORIAL_PLATFORM_OBJECT_ID, "error": str(error)})
            return None
        self.record({"kind": "tutorial_object_status",
                     "object_id": TUTORIAL_PLATFORM_OBJECT_ID,
                     "state": TUTORIAL_PLATFORM_STATUS_STATE, "flags": 0})
        return reply["wire"]

    def _water_inside(self, x: float, z: float, y: float) -> bool:
        """Grounded-in-the-pit test for the TU_water_up fountain.

        XZ is a 250-unit circle around the device; Y must sit in a
        grounded band (pit floor or rim steps, see
        TUTORIAL_WATER_GROUND_BANDS). Firing mid-fall cancels the
        downward momentum and the bounce comes up short, so the falling
        band between floor and steps deliberately does not fire.
        """
        if (x - TUTORIAL_WATER_X) ** 2 + (z - TUTORIAL_WATER_Z) ** 2 \
                > TUTORIAL_WATER_RADIUS_UNITS ** 2:
            return False
        return any(low <= y <= high for low, high in TUTORIAL_WATER_GROUND_BANDS)

    def _fire_water(self, x: float, z: float, y: float, heading: int) \
            -> list[tuple[str, bytes]] | None:
        """Build the fountain pair for one firing, or None on cooldown.

        The recorded server answers a grounded report in the fountain box
        with S2C 0x5e LINK_TO_DEVICE (start == end == the reported packed
        position) and S2C 0x3d object-status (0, 0x4000) for device 3503,
        in that order (live t=139.751/141.809/144.442 after three reports
        at (14179,14848,5161), (14074,14864,5164) and
        (14026,14953,5231)); the client then runs the vertical jump from
        row 808's impact type 2 / jumpPower 300. No follow-up 0x46 move
        frame rides along -- live sends only the 0x5e + 0x3d pair
        (followMove False).
        """
        if (self.map_state is not None
                and self.map_state.get("map_id") not in (None, TUTORIAL_MAP_ID)):
            return None
        now = self.clock()
        if (self._water_last_fired is not None
                and now - self._water_last_fired < TUTORIAL_WATER_COOLDOWN_SECONDS):
            return None
        position = {"x": int(x), "y": int(y), "z": int(z), "heading": int(heading)}
        try:
            link = self.worker.build({"kind": "device-link",
                                      "characterId": LAB_PLAYER_WORLD_ID,
                                      "deviceId": TUTORIAL_WATER_OBJECT_ID,
                                      "start": position, "end": position,
                                      "followMove": False})
            status = self.worker.build({"kind": "object-status",
                                        "objectId": TUTORIAL_WATER_OBJECT_ID,
                                        "state": TUTORIAL_WATER_STATUS_STATE,
                                        "flags": TUTORIAL_WATER_STATUS_FLAGS})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_water_up_failed",
                         "object_id": TUTORIAL_WATER_OBJECT_ID, "error": str(error)})
            return None
        self._water_last_fired = now
        self.record({"kind": "tutorial_water_up",
                     "object_id": TUTORIAL_WATER_OBJECT_ID,
                     "position": [position["x"], position["z"], position["y"]]})
        return [(f"tutorial:water-link:{TUTORIAL_WATER_OBJECT_ID}", link["wire"]),
                (f"tutorial:object-status:{TUTORIAL_WATER_OBJECT_ID}",
                 status["wire"])]

    def _water_up(self, x: float, z: float, y: float, heading: int) -> None:
        """Report-driven fountain firing (see _fire_water/_water_tick)."""
        if not self._water_inside(x, z, y):
            return
        pair = self._fire_water(x, z, y, heading)
        if pair:
            self.outbox.extend(pair)

    def _water_tick(self, generation: int) -> bytes | None:
        """Re-fire the fountain for a player standing idle in the pit.

        The client only reports position at move start/stop, so a player
        who lands in the pit and stands still generates no report to fire
        on. This scheduler tick (armed by set_scheduler, re-armed here)
        re-tests the last reported position against the grounded pit
        volume and fires the same pair once the cooldown has elapsed;
        the two wire frames ride back concatenated as one deferred
        reply. A stale generation (a newer scheduler took over) ends the
        chain silently, like _platform_status.
        """
        if generation != self._water_tick_generation or self._schedule is None:
            return None
        self._schedule(TUTORIAL_WATER_TICK_SECONDS,
                       f"tutorial:water-tick:{TUTORIAL_WATER_OBJECT_ID}",
                       lambda: self._water_tick(generation))
        if self.position is None:
            return None
        decoded = unpack_position(self.position)
        if decoded is None:
            return None
        x, z, y, heading = decoded
        if not self._water_inside(x, z, y):
            return None
        pair = self._fire_water(x, z, y, heading)
        if not pair:
            return None
        return b"".join(wire for _step, wire in pair)

    def _cannon(self, x: float, z: float, y: float, heading: int) -> None:
        """Fire a tutorial human cannon when a report enters its box.

        Live order at both launches (t=150.942 cannon_R, t=235.993
        cannon_F): S2C 0x3d status (1, 0) for the cannon, then S2C 0x5e
        LINK_TO_DEVICE from the reported position to the linked TG_hand
        marker; the lab's device-link reply appends the unlocking 0x46
        immediately (the proven open-zone launcher pattern) instead of
        live's landing-timed one. Edge-triggered like PortalWarps:
        standing in the box does not relaunch, leaving re-arms. After
        firing, the sampled-path anchor is dropped so the first report
        after landing cannot sweep the flight segment through boxes.
        """
        if (self.map_state is not None
                and self.map_state.get("map_id") not in (None, TUTORIAL_MAP_ID)):
            return
        for cannon in TUTORIAL_CANNONS:
            inside = ((x - cannon["x"]) ** 2 + (z - cannon["z"]) ** 2
                      <= TUTORIAL_CANNON_RADIUS_UNITS ** 2
                      and abs(y - cannon["y"]) <= TUTORIAL_CANNON_RADIUS_UNITS)
            if not inside:
                self._cannon_inside.discard(cannon["object_id"])
                continue
            if cannon["object_id"] in self._cannon_inside:
                return
            self._cannon_inside.add(cannon["object_id"])
            start = {"x": int(x), "y": int(y), "z": int(z), "heading": int(heading)}
            dest = cannon["dest"]
            end = {"x": dest["x"], "y": dest["y"], "z": dest["z"],
                   "heading": int(heading)}
            try:
                status = self.worker.build({"kind": "object-status",
                                            "objectId": cannon["object_id"],
                                            "state": 1, "flags": 0})
                link = self.worker.build({"kind": "device-link",
                                          "characterId": LAB_PLAYER_WORLD_ID,
                                          "deviceId": cannon["object_id"],
                                          "start": start, "end": end})
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "tutorial_cannon_failed",
                             "object_id": cannon["object_id"], "error": str(error)})
                return
            self.outbox.append(
                (f"tutorial:object-status:{cannon['object_id']}", status["wire"]))
            self.outbox.append(
                (f"tutorial:cannon-link:{cannon['object_id']}", link["wire"]))
            self.sampled = None
            self.sampled_at = None
            self.record({"kind": "tutorial_cannon",
                         "object_id": cannon["object_id"],
                         "position": [start["x"], start["z"], start["y"]],
                         "dest": [end["x"], end["z"], end["y"]]})
            return

    def _fire_status(self, generation: int) -> bytes | None:
        """Re-trigger every TR_FIRE_UP_2 floor-fire column on a cycle.

        The columns spawn byte-exact in both entries, but the lab client
        only ever shows their smoke base -- the TR_FIRE_UP motion never
        starts (run 111139). Live sends no status for them (the pembanding
        client plays the motion from spawn alone), so the lab mirrors
        the TU_Step activation. The trap cycle is ambient, not stepped
        on: erupt, short pause, erupt again (user correction 9 Des --
        a one-shot status per column erupted once on approach and never
        again). This tick therefore re-sends S2C 0x3d (state, 0) for all
        twelve columns every TUTORIAL_FIRE_CYCLE_SECONDS, armed by
        set_scheduler like _platform_status; a stale generation ends
        the chain, and outside map 36 the tick skips the send but stays
        armed. The twelve wire frames ride back concatenated as one
        deferred reply. If the flame still does not show in client, the
        state value is the next thing to vary (1 is the cannon launch
        state; 3 is the TU_Step motion-loop state used here).
        """
        if generation != self._fire_generation or self._schedule is None:
            return None
        self._schedule(TUTORIAL_FIRE_CYCLE_SECONDS,
                       "tutorial:fire-columns",
                       lambda: self._fire_status(generation))
        if (self.map_state is not None
                and self.map_state.get("map_id") not in (None, TUTORIAL_MAP_ID)):
            return None
        wires: list[bytes] = []
        for device in self._fire_devices:
            object_id = device["id"]
            try:
                reply = self.worker.build(
                    {"kind": "object-status", "objectId": object_id,
                     "state": TUTORIAL_FIRE_STATUS_STATE, "flags": 0})
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "tutorial_fire_failed",
                             "object_id": object_id, "error": str(error)})
                continue
            wires.append(reply["wire"])
        if not wires:
            return None
        self.record({"kind": "tutorial_fire_status",
                     "object_ids": [device["id"] for device in self._fire_devices]})
        return b"".join(wires)

    def _gate_warp(self, x: float, z: float, y: float) -> None:
        """Warp through the BG_gate_ff_01 gate at the Stone Barriers.

        Live proof (sesi-referensi): the report at
        (7238,18117,6452), ~67 units from the gate centre, is answered
        8 ms later (t=159.653) with a full map-36 re-entry -- 0x15 at
        spawn (3221,16291,6271) plus the entry spawn burst -- which
        drops the player in the disconnected M4 area holding cannon_F.

        The lab cannot mirror that bundle: a second 0x15 entry inside
        the still-loaded map 36 trips the client assert
        AObjManager.cpp:415 (m_kListObject.IsEmpty()) because the map
        id did not change, so no zone cleanup runs first (user-verified
        crash, 10 Des; the earlier characterId-32 attempt only fixed
        the duplicate-player assert, not this one). The destination is
        inside the same loaded map, so deliver it as an S2C 0x19
        entity move — the proven lab pattern for intra-zone launchers
        (warps.py mode "move") — which also preserves the character's
        level/equipment instead of re-entering from a fresh template.
        One-way: once fired, later reports never re-fire.
        """
        if self._gate_warped:
            return
        if (self.map_state is not None
                and self.map_state.get("map_id") not in (None, TUTORIAL_MAP_ID)):
            return
        gate = TUTORIAL_GATE_WARP
        if ((x - gate["x"]) ** 2 + (z - gate["z"]) ** 2
                > TUTORIAL_GATE_WARP_RADIUS_UNITS ** 2
                or abs(y - gate["y"]) > TUTORIAL_GATE_WARP_RADIUS_UNITS):
            return
        try:
            reply = self.worker.build(
                {"kind": "entity-move", "entityId": LAB_PLAYER_WORLD_ID,
                 "position": dict(TUTORIAL_GATE_SPAWN)})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_gate_warp_failed",
                         "position": [int(x), int(z), int(y)],
                         "error": str(error)})
            return
        self._gate_warped = True
        self.outbox.append(("tutorial:gate-warp", reply["wire"]))
        # Live follows the burst with the M3 info scene (t=159.692:
        # TIP_Tutorial010 + Z36_Inform005 + pause on, handler
        # EF_SceneInfo05: ColBox3 off, TIP_LEVER, script, pause).
        self._fire(None, "EF_SceneInfo05")
        # No zone reload happens on an entity move: client objects stay
        # alive, so entry-set hit points are NOT reset server-side
        # either (the M4 creatures ahead were never fought yet).
        self._cannon_inside.clear()
        self.sampled = None
        self.sampled_at = None
        self.record({"kind": "tutorial_gate_warp",
                     "position": [int(x), int(z), int(y)],
                     "spawn": [TUTORIAL_GATE_SPAWN["x"], TUTORIAL_GATE_SPAWN["z"],
                               TUTORIAL_GATE_SPAWN["y"]],
                     "frames": reply.get("frames"), "map_id": TUTORIAL_MAP_ID,
                     "mode": "move"})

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
        elif frame.get("opcode") == SKILL_TARGET_CAST_OPCODE:
            self.outbox.extend(self.skills.answer_target(frame))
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

    def _swing(self, frame: dict) -> None:
        """Resolve the client's swing against the creature it names.

        C2S 0x4d carries the combo byte, the character's own packed position,
        the attack id and the target's world id, so the client already picked
        the creature (it only swings when one is in reach). The 0x4c fallback
        has no target and the server picks the nearest creature by proximity
        (a recorded run swung at (7881, 5097) with the first Kasias at
        (8030, 4956), 205 units away).
        """
        payload = bytes.fromhex(frame.get("bodyHex") or "")
        if len(payload) < 9:
            return
        decoded = unpack_position(payload[1:9].hex())
        if decoded is None:
            return
        x, z, _y, _heading = decoded
        # A swing frame carries the freshest player position; keep the
        # roam tick's chase/bite geometry aligned with it instead of
        # waiting for the next move-start/stop report.
        self.position = payload[1:9].hex()
        if len(payload) >= 13:
            world_id = int.from_bytes(payload[11:13], "little")
            placement = self.objects_by_id.get(world_id)
            monster = self.monsters.get(placement["key"]) if placement else None
            if monster is not None and monster["hp"] > 0:
                if not self._fightable(monster):
                    self.record({"kind": "tutorial_attack", "position": [x, z],
                                 "target": world_id,
                                 "reason": "creature not live yet"})
                    return
                self._hit(monster)
                return
            if world_id:
                self.record({"kind": "tutorial_attack", "position": [x, z],
                             "target": world_id, "reason": "not a monster of this zone"})
                return
        best = TUTORIAL_ATTACK_RANGE_UNITS
        target = None
        for monster in self.monsters.values():
            if monster["hp"] <= 0 or not self._fightable(monster):
                continue
            distance = math.hypot(monster["x"] - x, monster["z"] - z)
            if distance <= best:
                best = distance
                target = monster
        if target is None:
            self.record({"kind": "tutorial_attack", "position": [x, z],
                         "target": None, "reason": "no creature in reach"})
            return
        self._hit(target)

    def _fightable(self, monster: dict) -> bool:
        """A creature a client can hurt only exists once its 0x42 went out.

        The live entry burst carried only the InitZone-on creatures; the rest
        (Kasias, statues, PotPalor, the arena's BOSS) arrived as full entity
        spawns when their scene switched them on. The BOSS's activation is
        EF_Scene07's own -- a swing it was not live yet must not land on a
        body that does not exist on screen, much less run its arena warp.
        """
        entity = monster.get("id")
        if entity is None or monster.get("key") not in self.objects:
            return True
        return entity in self.spawned

    def _skill_monsters(self) -> list[dict]:
        return [monster for monster in self.monsters.values()
                if self._fightable(monster) and monster["hp"] > 0]

    def _skill_damage(self, monster: dict, skill: dict) -> tuple[int, bool]:
        """The hit a skill takes off a creature (the frame itself is the 0x66).

        The bookkeeping is the swing's: the creature's own hit points, the
        death event of the row and the experience reward. Only the damage
        frame differs -- a skill hit travels as S2C 0x66, a swing as 0x4e.
        """
        damage, killing = damage_roll(monster)
        if not killing:
            self._counter(monster)
            return damage, killing
        monster["dead"] = True
        self._kill_chain(monster, "skill:")
        self._loot_ground(monster)
        self._restore_npc_sibling(monster)
        self._reward(monster)
        self._despawn(monster)
        return damage, killing

    def _hit(self, monster: dict) -> None:
        """Take the hit off a creature, show it, and raise its death event.

        The client owns both combatants' hit points. A live tutorial capture
        never re-sent them after zone entry: it answered every swing with S2C
        0x4e (attacker, target, flag, damage) and the client moved the bar and
        floated the number itself. Those hits summed exactly to the target's
        own data/heva_npc.xtb HP (1828 for the three Statue of Despair rows,
        8834 for Kasias, 57 for the crystals) with the last one flagged kill,
        so the damage frame is what makes a swing visible -- the server state
        alone moves nothing on screen.
        """
        if monster["hp"] <= 0 or monster.get("dead"):
            return
        damage, killing = damage_roll(monster)
        self._damage(LAB_PLAYER_WORLD_ID, monster.get("id"), damage,
                     flags=1 if killing else 0)
        self.record({"kind": "tutorial_attack", "target": monster["key"],
                     "row": monster["row"], "damage": damage, "killing": killing,
                     "hp": monster["hp"], "max_hp": monster["max_hp"]})
        if not killing:
            self._counter(monster)
            return
        monster["dead"] = True
        self._kill_chain(monster, "attack:")
        self._loot_ground(monster)
        self._restore_npc_sibling(monster)
        self._reward(monster)
        self._despawn(monster)

    def _spawn_event_row(self, origin: str | None, action: dict) -> bool:
        """Run one event-table `spawn` row (live crystal chain, t=77/129/226).

        The table names creatures by heva_npc NAME_ID. Keyed rows (the MIF
        catalog carries them) activate through _activate -- which lazily spawns
        them when InitZone had them off. The crystal MON rows
        (MON_Tu_Crystal_N_1/2/4) have no keyed placement, so they resolve to
        their sibling NPC crystal placement (Key_Mon_M1/M2/M4_Crystal) and the
        creature row by name; live spawned them as fresh 0x42 entities at the
        sibling's own position (4045 at 8038,4425 = Key_Mon_M1_Crystal, 4046 =
        Key_Mon_M2_Crystal, 4047 = Key_Mon_M4_Crystal) right after the
        triggering event (76.718 spawn + Z36_Event004, 129.425 after
        WivernKing, 225.672 after the Golem).
        """
        row_name = action["row"].upper()
        key = self.spawn_keys.get(row_name)
        placement = self.objects.get(key) if key else None
        if placement is not None:
            return self._activate(key)
        mirrored = "NPC_" + row_name[len("MON_"):] if row_name.startswith("MON_") else None
        key = self.spawn_keys.get(mirrored or "")
        placement = self.objects.get(key) if key else None
        row = self.row_by_name.get(row_name)
        if placement is None or row is None:
            return False
        entry = (self.stats_rows or {}).get(str(row)) or {}
        # The baked sibling vessel stands on the very coordinates this event
        # spawn is about to fill, so it goes away before the fresh 0x42 (live
        # crystal: S2C 0x45 removed 4016 at 76.717, spawn 4045 at 76.718).
        if row_name.startswith("MON_TU_CRYSTAL"):
            self._hide_sibling_npc(mirrored, key, placement)
        return self._lazy_spawn(row_name, placement, template_index=row,
                                hp=int(entry.get("hp") or 57),
                                exp=entry.get("exp", 0),
                                death_event=entry.get("deathEvent", ""))

    def _hide_sibling_npc(self, mirrored: str | None, key: str | None,
                          placement: dict | None) -> None:
        """Delete the baked sibling NPC a scene is about to replace (0x45).

        The zone entrance bakes the NPC row (the green Closed Space Marble,
        live 4016 = lab 2022) at its coordinates, and the event-table spawn
        then puts the killable MON crystal on the very same spot: the live
        server removed the NPC id with S2C 0x45 first (4016 at t=76.717,
        4018 at 129.425, 4017 at 225.672), so only one vessel stands there at
        a time. The kill of the replacement (Mon_Crystal_Dead) hands the spot
        back to the NPC row (_restore_npc_sibling).
        """
        sibling = self.objects_by_id.get(placement.get("id")) if placement else None
        if mirrored is None or key is None or placement is None or sibling is None:
            return
        monster_key = "MON_" + mirrored[len("NPC_"):]
        object_id = placement.get("id")
        try:
            reply = self.worker.build({"kind": "object-remove", "objectIds": [object_id]})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_sibling_hide_failed", "sibling": key,
                         "id": object_id, "error": str(error)})
            return
        self.outbox.append((f"tutorial:npc-hide:{object_id}", reply["wire"]))
        self.objects_by_id.pop(object_id, None)
        self.hidden_npc[monster_key] = (object_id, key)
        self.record({"kind": "tutorial_sibling_hidden", "sibling": key,
                     "id": object_id, "row": placement.get("row"),
                     "replacement": monster_key})

    def _restore_npc_sibling(self, monster: dict) -> None:
        """Hand a replaced spot back to the baked sibling NPC (live 159.676).

        The zone re-entry respawns every baked entity, and a fresh 0x42 with
        the previously removed id re-registers it the same way (live sent 4016
        as a baked body again at t=159.676). The killable MON crystal has
        nothing that should stand there anymore, so the lab spawns the green
        NPC vessel back the moment the killable one falls.
        """
        hidden = self.hidden_npc.pop(monster["key"], None)
        if hidden is None:
            return
        object_id, key = hidden
        placement = self.objects.get(key)
        if placement is None:
            return
        position = {"x": round(placement["x"]), "y": round(placement["y"] or 0),
                    "z": round(placement["z"]), "heading": 0}
        try:
            reply = self.worker.build({"kind": "entity-spawn", "entityId": object_id,
                                       "templateIndex": placement.get("row"),
                                       "position": position})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_sibling_restore_failed", "sibling": key,
                         "id": object_id, "error": str(error)})
            return
        self.spawned.add(object_id)
        self.objects_by_id[object_id] = {"key": key, "row": placement.get("row"),
                                         "id": object_id, "x": position["x"],
                                         "z": position["z"], "click_event": ""}
        self.outbox.append((f"tutorial:entity:{object_id}", reply["wire"]))
        self.record({"kind": "tutorial_sibling_restored", "sibling": key,
                     "id": object_id, "row": placement.get("row"),
                     "position": [position["x"], position["z"]]})

    def _loot_ground(self, monster: dict) -> None:
        """Drop a kill's ground loot as S2C 0x44 (live t=17.828..30.328).

        The three Statues of Despair and PotPalor each leave one gold bundle
        on the ground immediately after their death bundle (0x33 tip -> 0x44
        -> 0x5a exp): ground id 2501..2504 per creature, the
        TUTORIAL_GROUND_LOOT_ITEM entry (4 gold), the captured packed
        position, and the lab player id as the owner serial, so the client
        draws its green pickup marker and the Spasi tip's "take the item"
        stays true. The pickup answers as money (0x51 gold sync, see
        QashShop._loot_money) -- live sent no AddItem for these.
        """
        loot = TUTORIAL_GROUND_LOOT.get(monster["key"])
        if loot is None:
            return
        try:
            reply = self.worker.build({"kind": "ground-item",
                                       "objectId": loot["objectId"],
                                       "position": loot["position"],
                                       "item": TUTORIAL_GROUND_LOOT_ITEM,
                                       "serial": GROUND_ITEM_OWNER_ID,
                                       "flag": 0})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_loot_failed", "target": monster["key"],
                         "objectId": loot["objectId"], "error": str(error)})
            return
        self.outbox.append((f"tutorial:loot:{loot['objectId']}", reply["wire"]))
        if self.shop is None:
            self.record({"kind": "tutorial_loot_unregistered",
                         "target": monster["key"], "objectId": loot["objectId"]})
            return
        registered = self.shop.register_ground_item(loot["objectId"],
                                                   loot["position"],
                                                   TUTORIAL_GROUND_LOOT_ITEM,
                                                   money=True)
        self.record({"kind": "tutorial_loot", "target": monster["key"],
                     "objectId": loot["objectId"], "registered": registered})

    def _despawn(self, monster: dict) -> None:
        """Remove a dead creature's body with S2C 0x68 (live proof: Kasias1
        4042 switched off at t=62.574 and 4044 at t=65.279, BloodKnight repeated
        during the fight, captures/sesi-referensi 0x68 list).

        The activation names the creature's CURRENT world id, not the
        catalog placement id: lazy-spawned creatures live under fresh
        lazy ids (Kasias 2100+, placement 2000), and _activate by key
        resolved the placement id, so the 0x68 named a missing object
        and the body stayed visible (leash respawns stacked copies).
        """
        if monster.get("key") not in self.objects:
            return
        object_id = monster.get("id")
        if object_id is None:
            return
        try:
            reply = self.worker.build({"kind": "object-activate",
                                       "objectId": object_id, "state": 0})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_despawn_failed",
                         "target": monster["key"], "error": str(error)})
            return
        self.outbox.append((f"tutorial:object:{monster['key']}", reply["wire"]))

    def _counter_pacing(self, fallback_damage: int) -> tuple[int, int]:
        """Counter-hit damage and the floor that keeps the character alive.

        Sized from the live tutorial capture (20261021-131634):
        a Kasias basic hit lands 59 damage on the 9869 HP live character
        (statues: 32), i.e. ~0.6% of the pool — the previous tenth-of-pool
        pacing (986) both looked wrong and hit the survival floor after
        a few bites, so creatures appeared to stop attacking entirely.
        Arithmetic lives in mob.counter_pacing (Fase 5b).
        """
        max_hp = int(self.vitals.get("max_hp", 0) or 0)
        return _shared_counter_pacing(
            max_hp, fallback_damage,
            lab_threshold_hp=TUTORIAL_LAB_PLAYER_HP,
            floor_value=TUTORIAL_COUNTER_FLOOR,
            damage_per_9869=59)

    def _damage(self, attacker_id: int, target_id: int | None, damage: int,
                flags: int = 0) -> bool:
        """Deliver one S2C 0x4e hit so the client moves the target's HP bar."""
        if not target_id or damage <= 0:
            return False
        try:
            reply = self.worker.build({"kind": "damage", "attackerId": attacker_id,
                                       "targetId": target_id, "flags": flags,
                                       "damage": damage})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_damage_failed", "target": target_id,
                         "error": str(error)})
            return False
        self.outbox.append((f"tutorial:damage:{attacker_id}->{target_id}", reply["wire"]))
        return True

    def _reward(self, monster: dict) -> None:
        """Send the kill's experience as S2C 0x5a (new total, not a delta)."""
        gain = monster.get("exp") or 0
        if gain <= 0:
            return
        self.exp += gain
        try:
            reply = self.worker.build({"kind": "exp", "total": self.exp})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_reward_failed", "target": monster["key"],
                         "error": str(error)})
            return
        self.outbox.append((f"tutorial:exp:{self.exp}", reply["wire"]))
        self.record({"kind": "tutorial_reward", "target": monster["key"],
                     "exp": gain, "total": self.exp})

    def _counter(self, monster: dict) -> None:
        """Let a creature answer its first hit so the player's bar moves too.

        The live statues hit back for 32..59 against a 9869 HP character. The
        lab character enters with 80 HP (world_packets buildSpawn default), so
        one small counter per creature is enough to make the player's own bar
        and hit flash visible, and the estimated-HP floor stops the whole
        tutorial's worth of counters well above a death state.
        """
        if monster.get("countered"):
            return
        monster["countered"] = True
        damage, floor = self._counter_pacing(TUTORIAL_COUNTER_DAMAGE)
        if self.player_hp - damage < floor:
            self.record({"kind": "tutorial_counter_skipped", "target": monster["key"],
                         "player_hp": self.player_hp})
            return
        if self._damage(monster.get("id"), LAB_PLAYER_WORLD_ID, damage):
            self.player_hp -= damage
            self.vitals["hp"] = self.player_hp
            self.record({"kind": "tutorial_counter", "target": monster["key"],
                         "attacker": monster.get("id"), "damage": damage,
                         "player_hp": self.player_hp})

    def _roam_speeds(self, monster: dict) -> tuple[float, float, float]:
        """Row walk/run speeds and bite reach for one creature.

        Only creatures whose heva_npc row carries a positive speed move at
        all (Kasias 206/397 and the BloodKnight 232/442 do; the statues and
        crystals are built with 0/0 and stay where the script put them).
        """
        entry = self.stats_rows.get(str(monster.get("row"))) or {}
        walk = float(entry.get("walk") or 0)
        run = float(entry.get("run") or 0)
        reach = float(entry.get("range") or 0) + ZONE_ROAM_BODY_ALLOWANCE_UNITS
        return walk, run, reach

    def _roam_advance(self, monster: dict, now: float, tx: float, tz: float,
                      speed: float) -> tuple[float, float]:
        """Step the logical position toward (tx, tz) at row speed for the
        elapsed tick interval; keeps x/z current so the swing fallback
        measures from where the creature actually is."""
        last = monster.setdefault("roam_last_tick", now)
        monster["roam_last_tick"] = now
        dt = max(0.0, now - last)
        nx, nz, _arrived = advance_toward(
            monster["roam_x"], monster["roam_z"], tx, tz, speed, dt)
        monster["roam_x"], monster["roam_z"] = nx, nz
        monster["x"], monster["z"] = nx, nz
        return nx, nz

    def _roam_send(self, monster: dict, x: float, z: float, heading: int,
                   wires: list) -> bool:
        """One S2C 0x4d chase order: target the player entity.

        The 0x4d handler (0x4e1549) projects the packed fallback point
        onto the navmesh itself (FUN_4964bf) and, with a live target
        entity, derives the destination from the target's current
        position every client tick — the server never has to guess the
        mesh height-level index that 0x47 legs failed on (REA:
        pathengine.dll validation indexes height bands by vec[2];
        recorded servers send 29 for these Kasias, we sent 5498/27).
        Body: [id][packed pos][tail u16 0][target id u16] (20 B frame,
        handler drops len==18).
        """
        body = (int(monster["id"]).to_bytes(2, "little")
                + pack_position(int(round(x)), int(round(z)),
                                int(round(float(monster.get("y") or 0))), heading)
                + b"\x00\x00"
                + int(LAB_PLAYER_WORLD_ID).to_bytes(2, "little"))
        try:
            reply = self.worker.build({"kind": "encode", "frames": [
                {"proto": 0x4d, "body_hex": body.hex()}]})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_roam_failed", "target": monster["key"],
                         "error": str(error)})
            return False
        wire = reply.get("wire")
        if wire is None and reply.get("response_hex"):
            wire = bytes.fromhex(reply["response_hex"])
        if wire is None:
            return False
        wires.append(wire)
        self.record({"kind": "tutorial_roam", "target": monster["key"],
                     "world_id": monster["id"], "pos": [round(x), round(z)],
                     "heading": heading})
        return True

    def _roam_bite(self, monster: dict) -> bytes | None:
        """One repeat hit on the player, counter pacing rules, wire out."""
        damage, floor = self._counter_pacing(TUTORIAL_COUNTER_DAMAGE)
        if self.player_hp - damage < floor:
            self.record({"kind": "tutorial_roam_attack_skipped",
                         "target": monster["key"], "player_hp": self.player_hp})
            return None
        try:
            reply = self.worker.build(
                {"kind": "damage", "attackerId": monster.get("id"),
                 "targetId": LAB_PLAYER_WORLD_ID, "flags": 0, "damage": damage})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_roam_attack_failed",
                         "target": monster["key"], "error": str(error)})
            return None
        wire = reply.get("wire")
        if wire is None and reply.get("response_hex"):
            wire = bytes.fromhex(reply["response_hex"])
        if wire is None:
            return None
        self.player_hp -= damage
        self.vitals["hp"] = self.player_hp
        self.record({"kind": "tutorial_roam_attack", "target": monster["key"],
                     "attacker": monster.get("id"), "damage": damage,
                     "player_hp": self.player_hp})
        return wire

    def _roam_tick(self, generation: int) -> bytes | None:
        """Chase tick: spawned movers get one 0x4d chase order (target =
        the player) and then follow it client-side; the server keeps a
        logical position only for bite timing. Kasias/BloodKnight
        (positive row speeds) chase; statues, crystals and the
        practice dummy carry speed 0 and never move. A zone pause
        (cutscene) freezes the tick, mirroring SetPause in the .gm
        script.
        """
        if generation != self._roam_tick_generation or self._schedule is None:
            return None
        self._schedule(TUTORIAL_ROAM_TICK_SECONDS, "tutorial:roam-tick",
                       lambda: self._roam_tick(generation))
        if self.paused:
            return None
        if (self.map_state is not None
                and self.map_state.get("map_id") not in (None, TUTORIAL_MAP_ID)):
            return None
        if self.position is None:
            return None
        decoded = unpack_position(self.position)
        if decoded is None:
            return None
        px, pz = float(decoded[0]), float(decoded[1])
        now = self.clock()
        wires: list[bytes] = []
        outbox_start = len(self.outbox)
        for monster in list(self.monsters.values()):
            if monster["hp"] <= 0 or monster.get("dead") or monster.get("id") is None:
                continue
            if monster["key"] == TUTORIAL_PRACTICE_DUMMY_KEY:
                # The lab dummy borrows the Kasias row (speeds and all) but
                # is a stationary target by definition; its only answer is
                # the swing counter in _hit.
                continue
            if not self._fightable(monster):
                continue
            walk, run, reach = self._roam_speeds(monster)
            if walk <= 0 and run <= 0:
                continue
            monster.setdefault("roam_x", float(monster["x"]))
            monster.setdefault("roam_z", float(monster["z"]))
            monster.setdefault("roam_dest_x", None)
            monster.setdefault("roam_dest_z", None)
            monster.setdefault("roam_leg_from_x", monster["roam_x"])
            monster.setdefault("roam_leg_from_z", monster["roam_z"])
            monster.setdefault("roam_leg_started", 0.0)
            monster.setdefault("roam_leg_duration", 0.0)
            monster.setdefault("roam_last_corr", 0.0)
            monster.setdefault("roam_last_attack", 0.0)
            # The streamed position carries the placement height, never 0.
            placement = self.objects.get(monster["key"]) or {}
            monster.setdefault("y", placement.get("y", 0))
            monster.setdefault("roam_anchor_x",
                               float(placement.get("x", monster["roam_x"])))
            monster.setdefault("roam_anchor_z",
                               float(placement.get("z", monster["roam_z"])))
            if monster.get("roam_leashed"):
                # Respawning at the anchor is not enough: stay idle there
                # while the player is still beyond the leash, or the
                # next tick immediately re-chases and re-leashes in a
                # respawn loop (812 respawns in one user session).
                if math.hypot(px - monster["roam_anchor_x"],
                              pz - monster["roam_anchor_z"]) > TUTORIAL_ROAM_LEASH_UNITS:
                    monster["roam_last_tick"] = now
                    continue
                monster["roam_leashed"] = False
            dist0 = math.hypot(monster["roam_x"] - px, monster["roam_z"] - pz)
            if dist0 > TUTORIAL_ROAM_SIGHT_UNITS \
                    and monster["key"] not in self.lazy_keys:
                # Later-room movers stay put until the player is in sight.
                # Scene-spawned creatures (Kasias, BOSS) were switched on
                # by the script to fight now, at any distance in the room.
                monster["roam_last_tick"] = now
                continue
            if monster.get("roam_chase_pos") is not None and (
                    math.hypot(px - monster["roam_anchor_x"],
                               pz - monster["roam_anchor_z"]) > TUTORIAL_ROAM_LEASH_UNITS
                    or math.hypot(monster["roam_x"] - monster["roam_anchor_x"],
                                  monster["roam_z"] - monster["roam_anchor_z"])
                    > TUTORIAL_ROAM_LEASH_UNITS):
                # Leash break: the player escaped the anchor area. Drop
                # the chase and respawn the creature at its anchor at
                # full HP (despawn + fresh spawn, so the client HP bar
                # resets too) instead of following forever.
                if monster["key"] in self.objects:
                    self._despawn(monster)
                    if self._lazy_spawn(monster["key"],
                                        self.objects[monster["key"]]):
                        monster["hp"] = monster["max_hp"]
                        monster["roam_x"] = monster["roam_anchor_x"]
                        monster["roam_z"] = monster["roam_anchor_z"]
                        monster["roam_chase_pos"] = None
                        monster["roam_leashed"] = True
                        monster["roam_last_tick"] = now
                        self.record({"kind": "tutorial_roam_leash",
                                     "target": monster["key"],
                                     "anchor": [round(monster["roam_anchor_x"]),
                                                round(monster["roam_anchor_z"])]})
                continue
            x, z = self._roam_advance(monster, now, px, pz, run or walk)
            dist = math.hypot(x - px, z - pz)
            if dist > reach:
                chase_pos = monster.get("roam_chase_pos")
                if (chase_pos is None
                        or math.hypot(px - chase_pos[0], pz - chase_pos[1]) > 500.0):
                    if self._roam_send(monster, px, pz, 0, wires):
                        monster["roam_chase_pos"] = (px, pz)
                continue
            if now - monster["roam_last_attack"] >= TUTORIAL_ROAM_ATTACK_COOLDOWN_SECONDS:
                monster["roam_last_attack"] = now
                wire = self._roam_bite(monster)
                if wire:
                    wires.append(wire)
        # Frames queued by helpers during this tick (leash respawn
        # despawn/spawn) ride the same flush instead of waiting for the
        # next client frame to drain the outbox.
        wires.extend(wire for _step, wire in self.outbox[outbox_start:])
        del self.outbox[outbox_start:]
        return b"".join(wires) if wires else None

    def _talk(self, frame: dict) -> None:
        """Answer the client's talk request for an NPC.

        C2S 0x53 carries the NPC's world id at body+1. The creature table
        names the event the NPC raises when the player talks to it (column
        45, e.g. CL_Tu_M1_Irise for Iris), and the zone event table resolves
        that event to the scene and the objects the server switches. The
        conversation itself is the client's own: the same table carries the
        conversation file (column 42).
        """
        target = self._target(frame)
        if target is None:
            self.record({"kind": "tutorial_talk", "target": None,
                         "reason": "no object with that world id"})
            return
        # The talk walks the conversation pages the ground truth staged (see
        # TUTORIAL_TALK_PAGES): Iris's frozen clickEvent is the crystal page,
        # but the recorded server's first talk ran the On_Scene03 page and only
        # reached the crystal page on the kill chain. A page a kill-chain
        # advance already used (conversation_used) is not replayed.
        click = target.get("click_event") or ""
        pages = TUTORIAL_TALK_PAGES.get(click)
        event = click
        if pages:
            remaining = [page for page in pages if page not in self.conversation_used]
            event = remaining[0] if remaining else ""
        prereq = TUTORIAL_TALK_PREREQS.get(event)
        if prereq and any(page not in self.conversation_used for page in prereq):
            # A talk cannot talk the next phase into existence before the
            # prerequisite page ran (live order t=15.1 statues -> t=44.8
            # Kasias cutscene: the player talked only after the fell).
            self.record({"kind": "tutorial_talk", "target": target["key"],
                         "row": target.get("row"), "event": "", "gated": prereq})
            return
        group = TUTORIAL_TALK_KILLS.get(event)
        if group and group not in self.death_groups:
            self.record({"kind": "tutorial_talk", "target": target["key"],
                         "row": target.get("row"), "event": "",
                         "gated": f"kills:{group}"})
            return
        if group and self.death_groups[group]["pending"]:
            # The page also waits for the kill group it belongs to: the Kasias
            # cutscene cannot be talked into existence while the statues stand
            # (interactive-20261026-071655: the talk at t=24.6 spawned Kasias
            # two seconds into the statue phase).
            self.record({"kind": "tutorial_talk", "target": target["key"],
                         "row": target.get("row"), "event": "",
                         "gated": f"standing:{group}"})
            return
        record = {"kind": "tutorial_talk", "target": target["key"],
                  "row": target.get("row"), "event": event}
        if pages and event != click:
            record["advanced"] = click
        self.record(record)
        if not event:
            return
        self.conversation_used.add(event)
        self.fire_event(f"talk:{target['key']}", event)

    def _target(self, frame: dict) -> dict | None:
        payload = bytes.fromhex(frame.get("bodyHex") or "")
        if len(payload) < TUTORIAL_TARGET_OFFSET + 2:
            return None
        world_id = int.from_bytes(payload[TUTORIAL_TARGET_OFFSET:TUTORIAL_TARGET_OFFSET + 2],
                                  "little")
        return self.objects_by_id.get(world_id)

    def fire_event(self, origin: str | None, name: str, depth: int = 0) -> bool:
        """Run one row of the zone event table.

        The recorded table (Event/Dungeon/Tutoral.evt, parsed by
        qeon/tools/evt_table.py into qeon/catalog/tutorial-events.json) turns a
        trigger name into the actions the server runs: a tip id, a zone script
        handler (On_Scene03 and friends, which live in the recorded
        tutorial_map.gm), an object switch, a spawn row or another trigger.
        """
        record = self.records.get(name)
        if record is None:
            self.record({"kind": "tutorial_event_unknown", "origin": origin, "event": name})
            return False
        if depth > TUTORIAL_EVENT_DEPTH:
            self.record({"kind": "tutorial_event_deep", "origin": origin, "event": name})
            return False
        delivered: list[str] = []
        pending: list[str] = []
        for action in record["actions"]:
            kind = action["type"]
            if kind == "tip":
                if self._tip(origin, name, action["id"]):
                    delivered.append(f"tip:{action['id']}")
                else:
                    pending.append(f"tip:{action['id']}")
            elif kind == "handler":
                if self._run_handler(origin, action["name"]):
                    delivered.append(f"handler:{action['name']}")
                else:
                    pending.append(f"handler:{action['name']}")
            elif kind == "object":
                self._set_box_armed(action["key"], action["on"])
                if self._is_stoneman_gate(action["key"]):
                    # Live answers a crystal death for the stone-man gates
                    # with S2C 0x3d status, not spawn+0x6a (see constants).
                    if self._stoneman_gate_status(action["key"], name):
                        delivered.append(f"object {'on' if action['on'] else 'off'}:{action['key']}")
                    else:
                        pending.append(f"object {'on' if action['on'] else 'off'}:{action['key']}")
                elif self._activate(action["key"], state=1 if action["on"] else 0,
                                    trigger=name):
                    delivered.append(f"object {'on' if action['on'] else 'off'}:{action['key']}")
                else:
                    pending.append(f"object {'on' if action['on'] else 'off'}:{action['key']}")
            elif kind == "spawn":
                if self._spawn_event_row(origin, action):
                    delivered.append(f"spawn:{action['row']}")
                else:
                    pending.append(f"spawn:{action['row']}")
            elif kind == "trigger":
                if self.fire_event(origin, action["name"], depth + 1):
                    delivered.append(f"trigger:{action['name']}")
                else:
                    pending.append(f"trigger:{action['name']}")
            elif kind == "startpoint":
                if self._event(origin, {"trigger": name}):
                    delivered.append(f"startpoint:{action['value']}")
                else:
                    pending.append(f"startpoint:{action['value']}")
            else:
                pending.append(f"{kind}:{action.get('value', '')}")
        if not record["actions"]:
            # A trigger without actions of its own delegates to its numbered
            # siblings (Mon_M1_Kasias_Dead -> Mon_M1_Kasias_Dead_1).
            for child in self.child_events.get(name, []):
                if self.fire_event(origin, child, depth + 1):
                    delivered.append(f"child:{child}")
                else:
                    pending.append(f"child:{child}")
        self.record({"kind": "tutorial_event", "origin": origin, "event": name,
                     "delivered": delivered, "pending": pending})
        return not pending

    def _kill_chain(self, monster: dict, kind: str) -> None:
        """Fire the death pass of a kill in the ground truth's order.

        A group of rows that share one creature row (Kasias x3,
        Mon_M1_Kasias_Dead) raises the row once, at the group's fall, followed
        by the completion links (TUTORIAL_KILL_COMPLETION_LINKS, live
        t=74.3->76.7). Rows named per kill (the three Statues of Despair, each
        Mon_M1_StateDesperateN_Dead: its arrow off + TIP_GETTING, live tip005
        at t=17.8) raise their own record at every kill, and the trio's fall
        adds the dying row's "-0" companion -- what placed PotPalor (4041)
        beside TIP_Tutorial006 at t=25.643.
        """
        event = monster["death_event"]
        if not event:
            return
        origin = f"{kind}{monster['key']}"
        base = self.death_groups_of.get(monster["key"])
        if base is None:
            self.fire_event(origin, event)
            return
        group = self.death_groups[base]
        group["pending"].discard(monster["key"])
        if len(group["events"]) == 1:
            # The group shares one creature row: its event waits for the fall.
            if not group["pending"]:
                self.fire_event(origin, event)
                self._kill_completion(event, origin)
            return
        # Every named-per-kill row runs at its own kill.
        self.fire_event(origin, event)
        if not group["pending"]:
            # The trio's fall advances the dying row's "-0" record as well.
            for child in self.child_events.get(event, []):
                self.fire_event(origin, child)

    def _kill_completion(self, event: str, origin: str) -> None:
        """Chain the ground truth pass after a kill group fully fell.

        The last Kasias death advanced the Iris conversation on its own (crystal
        4045 + Z36_Event004 at t=76.718/9, TIP_Tutorial012 at 76.72 behind
        TIP_Tutorial023 at 74.345), so the lab walks that row here and marks it
        used so a later talk never replays the page.
        """
        for row in TUTORIAL_KILL_COMPLETION_LINKS.get(event, ()):
            self.fire_event(origin, row)
            self.conversation_used.add(row)

    def _run_handler(self, origin: str | None, name: str) -> bool:
        """Run a zone script handler named by the event table.

        The table writes the handler in its own spelling (On_Scene04) while the
        recorded script defines it in another (global ON_SCENE04), so the
        lookup ignores case.
        """
        handler = self.handlers.get(name.upper())
        if handler is None:
            return False
        self._fire(origin, handler)
        return True

    def _enter(self, packed: str) -> None:
        decoded = unpack_position(packed)
        if decoded is None:
            return
        x, z, y, heading = decoded
        if self.practice_dummy and not self.dummy_spawned:
            self.dummy_spawned = True
            self._spawn_practice_dummy(x, z, y)
        self._water_up(x, z, y, heading)
        self._spawn_entry_devices_once()
        for sample_x, sample_z, sample_y in self._path(x, z, y):
            inside = {key for key in self.armed
                      if inside_tutorial_box(self.boxes[key], sample_x, sample_z, sample_y)}
            for key in sorted(inside - self.inside):
                self.queue.append((key, self.spec["bindings"][key]))
            self.inside = inside
        # After the box sweep: a fired cannon drops the sampled anchor (see
        # _cannon), which the sweep above would otherwise immediately reset
        # to the pre-flight position.
        self._cannon(x, z, y, heading)
        self._gate_warp(x, z, y)

    def _spawn_practice_dummy(self, x: float, z: float, y: float) -> None:
        """Place a practice creature next to the character.

        The recorded tutorial map keeps every monster more than two thousand
        units away, so a cast skill there never has a target in range and the
        client answers every hotkey with "you need a target". The lab adds one
        creature of the tutorial's own kind (the Statue of Despair row) close
        enough to be attacked, so the skill path can be exercised where the
        character stands.
        """
        position = {"x": round(x) + TUTORIAL_PRACTICE_DUMMY_OFFSET, "y": round(y),
                    "z": round(z), "heading": 0}
        world_id = TUTORIAL_ENTITY_ID_BASE + TUTORIAL_PRACTICE_DUMMY_SEQ
        try:
            # stat -1 (not the live monster constant -2): the client copies
            # this field into the entity relation slot the target search
            # and UseSkill read (FUN_0048084f); -2 with the lab character's
            # zero group fields reads back as friendly, so Z/search and
            # targeted skills reject the dummy. -1 takes the id-compare
            # branch instead and reads as hostile. Lab-only deviation for
            # the practice creature; real spawns keep the live constant.
            reply = self.worker.build({"kind": "entity-spawn", "entityId": world_id,
                                       "templateIndex": TUTORIAL_PRACTICE_DUMMY_ROW,
                                       "position": position, "stat": -1})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_dummy_failed", "error": str(error)})
            return
        row = self.stats_rows.get(str(TUTORIAL_PRACTICE_DUMMY_ROW)) or {}
        hit_points = int(row.get("hp") or 1828)
        record = {"key": TUTORIAL_PRACTICE_DUMMY_KEY, "row": TUTORIAL_PRACTICE_DUMMY_ROW,
                  "id": world_id, "x": position["x"], "z": position["z"],
                  "click_event": ""}
        self.objects_by_id[world_id] = record
        self.monsters[TUTORIAL_PRACTICE_DUMMY_KEY] = {**record, "hp": hit_points,
                                                      "max_hp": hit_points, "exp": 0,
                                                      "death_event": ""}
        self.outbox.append((f"tutorial:practice-dummy:{world_id}", reply["wire"]))
        self.record({"kind": "tutorial_dummy", "world_id": world_id,
                     "position": [position["x"], position["z"]], "hp": hit_points})

    def _path(self, x: float, z: float, y: float) -> list[tuple[float, float, float]]:
        """Samples from the previous report to this one (see TUTORIAL_SAMPLE_STEP).

        A walk that crosses a box between two reports still triggers it, while a
        segment that is too long for the elapsed time (or drops/rises too much,
        e.g. a warp) is used as a single point and sweeps nothing.
        """
        previous = self.sampled
        elapsed = self.clock() - (self.sampled_at or self.clock())
        self.sampled = (x, z, y)
        self.sampled_at = self.clock()
        if previous is None:
            return [(x, z, y)]
        previous_x, previous_z, previous_y = previous
        span = math.hypot(x - previous_x, z - previous_z)
        allowed = max(TUTORIAL_WALK_SPAN, TUTORIAL_WALK_SPEED * elapsed)
        if span <= 1.0 or span > allowed or abs(y - previous_y) > TUTORIAL_WALK_RISE:
            return [(x, z, y)]
        steps = int(span // TUTORIAL_SAMPLE_STEP)
        return [(previous_x + (x - previous_x) * step / steps,
                 previous_z + (z - previous_z) * step / steps,
                 previous_y + (y - previous_y) * step / steps)
                for step in range(1, steps + 1)]

    def _flush_timers(self) -> None:
        now = self.clock()
        due = sorted(item for item in self.timers if item[0] <= now)
        self.timers = [item for item in self.timers if item[0] > now]
        for _at, timer in due:
            self.queue.append((f"timer:{timer}", timer))

    def _drain(self) -> None:
        while self.queue:
            origin, handler = self.queue.pop(0)
            self._fire(origin, handler)

    def _fire(self, origin: str | None, handler: str) -> None:
        delivered: list[str] = []
        pending: list[str] = []
        for action in self.spec["handlers"].get(handler, []):
            kind = action["type"]
            if kind == "object":
                # Only the collision boxes are collision-tested here; the client
                # also needs to know which objects are live, which is the
                # recorded script's SetObjectActivate: 0x6a carries the object's
                # world id and turns it on, 0x68 turns it off.
                self._set_box_armed(action["key"], action["on"])
                if self._activate(action["key"], state=1 if action["on"] else 0,
                                  trigger=handler):
                    delivered.append(f"object {'on' if action['on'] else 'off'}:{action['key']}")
                else:
                    pending.append(f"object {'on' if action['on'] else 'off'}:{action['key']}")
            elif kind == "script":
                if self._script(origin, action):
                    delivered.append(f"script:{action['name']}")
                else:
                    pending.append(f"script:{action['name']}")
            elif kind == "timer":
                self.timers.append((self.clock() + action["seconds"], action["timer"]))
                delivered.append(f"timer:{action['timer']}+{action['seconds']}s")
            elif kind == "event":
                if self._event(origin, action):
                    delivered.append(f"event:{action['trigger']}")
                else:
                    pending.append(f"event:{action['trigger']}")
            elif kind == "pause":
                if self._pause(action["level"]):
                    if action["level"]:
                        # A cutscene pause may hand its release the next
                        # conversation page (TUTORIAL_SCENE_RELEASE_PAGES,
                        # live t=12.789 pause off -> t=15.117 statue page).
                        self.release_page = TUTORIAL_SCENE_RELEASE_PAGES.get(
                            handler.upper())
                    delivered.append(f"pause:{'on' if action['level'] else 'off'}")
                else:
                    pending.append(f"pause:{action['level']}")
            else:
                pending.append(f"{kind}:{action.get('device', '')}")
        self.record({"kind": "tutorial_trigger", "origin": origin, "handler": handler,
                     "delivered": delivered, "pending": pending,
                     "position": self.position, "armed": len(self.armed),
                     "inside": sorted(self.inside)})

    def _pause(self, level: int) -> bool:
        """Deliver SetPause(hZone, level) as S2C 0x22 (see TUTORIAL_PAUSE_MODE).

        The packet is a separate frame from the scene's 0x6c call, exactly like
        the recorded server (capture: 0x6c at t=2.938, 0x22 at t=2.939), so both
        ride the frame being answered.
        """
        mode = TUTORIAL_PAUSE_MODE if level else TUTORIAL_PAUSE_RUN_MODE
        try:
            reply = self.worker.build({"kind": "zone-pause", "mode": mode,
                                       "flag": TUTORIAL_PAUSE_FLAG})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "pause": mode,
                         "error": str(error)})
            return False
        self.outbox.append((f"tutorial:pause:{'on' if level else 'off'}", reply["wire"]))
        self.paused = bool(level)
        if not self.paused and self.deferred_tips:
            # The cutscene ended, so the tips that arrived during it can show.
            for tip_origin, tip_trigger, tip in self.deferred_tips:
                self._send_tip(tip_origin, tip_trigger, tip)
            self.deferred_tips.clear()
        return True

    def _is_stoneman_gate(self, key: str) -> bool:
        """True for a TU_STONEMAN_GATE pair member (Gate or its ColBox1)."""
        placement = self.objects.get(key)
        return (placement is not None
                and placement.get("deviceRow") in TUTORIAL_STONEMAN_GATE_ROWS
                and (key.endswith("_Gate") or key.endswith("_ColBox1")))

    def _spawn_entry_devices_once(self) -> None:
        """Spawn the entry-burst visual devices at first entry.

        Live carries rows 584-586/611-613/818/863-870 in its entry burst
        (t=1.282/1.289) with per-device fieldC/tail, so statues, arrows,
        portals and break pieces exist in the client from the start; the
        lab fixture entry omits them (InitZone switches them off
        server-side), and spawning them only at first activation
        inverted the stone-man gate behaviour (user report, 9 Des).
        """
        if self._entry_devices_spawned:
            return
        self._entry_devices_spawned = True
        for key in sorted(self.objects):
            placement = self.objects[key]
            if placement.get("id") in self.spawned:
                continue
            if self._is_stoneman_gate(key):
                self._device_spawn(key, placement,
                                   fieldC=TUTORIAL_STONEMAN_GATE_SPAWN_FIELDC)
            elif key in TUTORIAL_DEVICE_ENTRY_STATES:
                fieldC, tail = TUTORIAL_DEVICE_ENTRY_STATES[key]
                self._device_spawn(key, placement, fieldC=fieldC, tail=tail)

    def _stoneman_gate_status(self, key: str, record_name: str) -> bool:
        """Answer a crystal-death record for a stone-man gate with 0x3d.

        Live clusters: the pair's own crystal death sends state 3
        (t=80.687 M1, t=131.101 M2, t=227.993 M4), and Mon_Crystal4_Dead
        re-activating the M1 pair sends state 1 (t=227.996).
        """
        placement = self.objects[key]
        object_id = placement.get("id")
        if object_id is None:
            return False
        if object_id not in self.spawned and not self._device_spawn(
                key, placement, fieldC=TUTORIAL_STONEMAN_GATE_SPAWN_FIELDC):
            return False
        area = key.split("_Dev_M")[1][0]
        state = (TUTORIAL_STONEMAN_GATE_STATE_OPEN
                 if record_name == f"Mon_Crystal{area}_Dead"
                 else TUTORIAL_STONEMAN_GATE_STATE_LIVE)
        try:
            reply = self.worker.build({"kind": "object-status",
                                        "objectId": object_id,
                                        "state": state, "flags": 0})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "object": key,
                         "object_id": object_id, "error": str(error)})
            return False
        self.outbox.append((f"tutorial:object-status:{object_id}", reply["wire"]))
        return True

    def _set_box_armed(self, key: str, on: bool) -> None:
        """Arm or disarm a collision box after a SetObjectActivate action.

        Both action paths need this: the zone-script handlers (_fire) and
        the zone event records (fire_event). The records turn the four
        HUGE boxes on at each crystal death (Mon_Crystal1..4_Dead); without
        arming here EF_M*_HUGEBOX1 can never fire and its TIP_CONRTOL tip
        (TIP_Tutorial021, live right after each Z36_Event005*) is lost.
        """
        if key not in self.boxes:
            return
        if on:
            self.armed.add(key)
        else:
            self.armed.discard(key)

    def _device_use(self, frame: dict) -> None:
        """Answer a client device-use report (C2S 0x3d, body = device id u16).

        Live evidence (t=162.998): pressing X at the M3 lever sends the
        lever's world id, and the server answers 1 ms later with S2C
        0x3d status state 1 for the same id. Entry-burst devices answer
        through the same status path as script activations, with the
        use counting as their state-1 action.
        """
        body = bytes.fromhex(frame.get("bodyHex") or "")
        if len(body) < 2:
            return
        object_id = int.from_bytes(body[:2], "little")
        record = self.objects_by_id.get(object_id)
        if record is None:
            self.record({"kind": "tutorial_device_use", "object_id": object_id,
                         "known": False})
            return
        key = record["key"]
        delivered = False
        if key in TUTORIAL_DEVICE_ENTRY_STATES:
            placement = self.objects.get(key)
            delivered = self._device_status(key, placement, False, "device-use")
        self.record({"kind": "tutorial_device_use", "object": key,
                     "object_id": object_id, "delivered": delivered})
        # LinkToDevice: using this device also activates its linked
        # devices (lever -> bridge + its collision box).
        for linked_key in self.device_links.get(key, []):
            if self._activate(linked_key, 1, trigger="device-use"):
                self.record({"kind": "tutorial_device_link", "object": key,
                             "linked": linked_key})

    def _device_status(self, key: str, placement: dict, on: bool,
                       trigger: str | None) -> bool:
        """Answer SetObjectActivate for an entry-burst visual device with 0x3d.

        Live never sends 0x6a/0x68 for these devices: the spawn applies
        the status logic once at entry (wrapper 0x4896ad -> 0x508a60)
        and every later switch is a 0x3d status frame (handler
        0x4da965 -> 0x486015), state 3 for on and state 1 for off,
        except the demon-gate break pieces whose on is state 1 with
        flags 0x8000. Per-trigger overrides cover the record actions
        that are off in the live run despite the plain Key_ name.
        """
        object_id = placement.get("id")
        if object_id is None:
            return False
        if object_id not in self.spawned:
            fieldC, tail = TUTORIAL_DEVICE_ENTRY_STATES[key]
            if not self._device_spawn(key, placement, fieldC=fieldC, tail=tail):
                return False
        row = placement.get("deviceRow")
        flags = TUTORIAL_DEVICE_BREAK_FLAGS if row in TUTORIAL_DEVICE_BREAK_ROWS else 0
        override = (TUTORIAL_DEVICE_STATUS_OVERRIDES.get((trigger, key))
                    if trigger else None)
        if override is not None:
            state, flags = override
        elif row in TUTORIAL_DEVICE_BREAK_ROWS:
            state = 1
        else:
            state = 3 if on else 1
        try:
            reply = self.worker.build({"kind": "object-status",
                                        "objectId": object_id,
                                        "state": state, "flags": flags})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "object": key,
                         "object_id": object_id, "error": str(error)})
            return False
        self.outbox.append((f"tutorial:object-status:{object_id}", reply["wire"]))
        return True

    def _activate(self, key: str, state: int = 1, trigger: str | None = None) -> bool:
        """Deliver SetObjectActivate(hZone, key, state) as S2C 0x6a or 0x68.

        The client looks the object up by its world id, which both handlers
        read as a u16 at body+6: 0x6a (handler 0x4dae42) calls the object's
        activation with 1 and 0x68 (handler 0x4dae26) calls the method that
        sets the object's 0x300000 render flags, so the pair switches the
        tutorial's monsters, gates and arrows on and off, exactly like the
        recorded script's SetObjectActivate(hZone, key, 1|0).

        An InitZone-off creature switching on for the first time has no wire
        body to activate: the recorded server answers that moment with a full S2C
        0x42 entity spawn instead (Kasias 4042..4044 arriving with the
        Z36_Event003 0x6c at t=44.825/6, BOSS 4048 with Z36_Event007 at
        t=241.072/4), so a first activation becomes the spawn itself.

        Visual devices take the same path with a 0x3f device spawn (see
        _device_spawn): the live entry burst carries the InitZone-off
        arrows/portals/gates at 5600+seq (t=1.289, portal eid 5708 among
        them) so the later activation finds a client object, but the lab
        fixture entry carries only its 17 device spawns, so a plain 0x6a
        named a portal the client never received and nothing appeared
        (user report, Stone Barriers gate, run 142919). Entry-burst
        visual devices answer through _device_status (0x3d) instead;
        trigger volumes (BBox_* rows) send no wire frame at all --
        live never spawns them and sends no activation for them.
        """
        placement = self.objects.get(key)
        object_id = placement.get("id") if placement else None
        if object_id is None:
            return False
        if state and key in self.lazy_keys and object_id not in self.spawned:
            return self._lazy_spawn(key, placement)
        if key in TUTORIAL_DEVICE_ENTRY_STATES:
            return self._device_status(key, placement, bool(state), trigger)
        if key in self.boxes:
            # Trigger volumes are server-side only: the live entry burst
            # excludes every BBox_* row and sends no activation frame
            # for them (arming is server state, kept by _set_box_armed
            # in the callers). The client never received these objects,
            # so a plain 0x6a/0x68 would only name a missing id.
            return True
        if state and self._device_needs_spawn(key, placement):
            if not self._device_spawn(key, placement):
                return False
        try:
            reply = self.worker.build({"kind": "object-activate", "objectId": object_id,
                                       "state": 1 if state else 0})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "object": key,
                         "object_id": object_id, "error": str(error)})
            return False
        self.outbox.append((f"tutorial:object:{key}", reply["wire"]))
        return True

    def _device_needs_spawn(self, key: str, placement: dict) -> bool:
        """True for an InitZone-off visual device the client never received.

        The lab entry set (self.spawned) holds every non-InitZone-off
        placement, so an InitZone-off device reaching its first activation
        still needs its 0x3f spawn. Trigger volumes stay out: the live
        entry burst excludes every BBox_* row (gate boxes are spawned
        at entry instead, see _spawn_entry_devices_once).
        """
        if placement.get("deviceRow") is None:
            return False
        if key.lower() not in self.init_off_keys:
            return False
        if placement.get("id") in self.spawned:
            return False
        name = str(placement.get("name") or "")
        return not (name.startswith("BBox_") or name == "TU_STONEMAN_GATE_BOX")

    def _device_spawn(self, key: str, placement: dict,
                      fieldC: int | None = None, tail: int | None = None) -> bool:
        """Spawn one visual device with a fresh S2C 0x3f before activating it.

        Mirrors the lazy creature spawn: the recorded server carried these
        devices in its entry burst (portal row 818 at (7207,6440,18058),
        live eid 5708, t=1.289) and turned them on later; the lab fixture
        entry omits them, so first activation delivers the spawn first and
        the plain 0x6a that follows in _activate. The id is the placement's
        own world id, the same id the activation names.
        """
        object_id = placement["id"]
        row = placement["deviceRow"]
        position = {"x": round(placement["x"]), "y": round(placement["y"] or 0),
                    "z": round(placement["z"]),
                    "heading": int(round(placement["heading"])) % 512}
        request = {"kind": "device-spawn", "entityId": object_id,
                   "templateIndex": row, "position": position}
        if fieldC is not None:
            request["fieldC"] = fieldC
        if tail is not None:
            request["tail"] = tail
        try:
            reply = self.worker.build(request)
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_device_spawn_failed", "key": key,
                         "object_id": object_id, "error": str(error)})
            return False
        self.spawned.add(object_id)
        self.outbox.append((f"tutorial:device:{object_id}", reply["wire"]))
        self.record({"kind": "tutorial_device_spawn", "key": key, "row": row,
                     "id": object_id,
                     "position": [position["x"], position["z"], position["y"]]})
        return True

    def _lazy_spawn(self, key: str, placement: dict, template_index: int | None = None,
                    hp: int | None = None, exp: int | None = None,
                    death_event: str | None = None) -> bool:
        """Spawn one scene-managed creature with a fresh S2C 0x42 (live t=44.826).

        Kasias/BOSS/palor rows already sit in the catalog with their keys, so
        their template/hp come from the creature stats the driver built at
        init; the event-table crystals (MON_Tu_Crystal_N_1/2/4) have no keyed
        placement of their own and take the placement of the sibling crystal
        key plus the monster row resolved by name.
        """
        entity_id = TUTORIAL_ENTITY_ID_BASE + self.lazy_seq
        self.lazy_seq += 1
        row = template_index if template_index is not None else placement.get("row")
        position = {"x": round(placement["x"]), "y": round(placement["y"] or 0),
                    "z": round(placement["z"]), "heading": 0}
        # Same lab-only hostility stat as the practice dummy (see
        # _spawn_practice_dummy): tutorial monsters spawn with -1 at
        # body+0x18 so the client's relation check reads them hostile
        # and Z/targeted skills can lock them.
        row_stats = self.stats_rows.get(str(row)) or {}
        request = {"kind": "entity-spawn", "entityId": entity_id,
                   "templateIndex": row, "position": position}
        if row_stats.get("monster"):
            request["stat"] = -1
        try:
            reply = self.worker.build(request)
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_lazy_spawn_failed", "key": key,
                         "error": str(error)})
            return False
        self.spawned.add(entity_id)
        record = {"key": key, "row": row, "id": entity_id,
                  "x": position["x"], "z": position["z"],
                  "click_event": ""}
        self.objects_by_id[entity_id] = record
        existing = self.monsters.get(key)
        if existing is not None:
            # The catalog-recorded creature keeps one monster dict across its
            # life; a lazy spawn only swaps its world id/coordinates to the
            # fresh entity (entry never carried it, so the old id is unused).
            existing.update({"id": entity_id, "x": record["x"], "z": record["z"]})
            self.objects_by_id[entity_id] = existing
        else:
            entry = (self.stats_rows or {}).get(str(row)) or {}
            hit_points = hp if hp is not None else int(entry.get("hp") or 0)
            self.monsters[key] = {**record, "hp": hit_points, "max_hp": hit_points,
                                  "exp": exp if exp is not None else entry.get("exp", 0),
                                  "death_event": death_event
                                  if death_event is not None else entry.get("deathEvent", "")}
        self.outbox.append((f"tutorial:entity:{entity_id}", reply["wire"]))
        self.record({"kind": "tutorial_spawn", "key": key, "row": row,
                     "id": entity_id, "position": [position["x"], position["z"]]})
        return True

    def _event(self, origin: str | None, action: dict) -> bool:
        """Deliver a user event trigger the zone event table resolves.

        The recorded script raises DoUserEventTrigger(hZone, "<trigger>") and
        the zone event table resolves each trigger to a client-facing action.
        Two kinds exist:

        * a tutorial tip (most triggers): the client shows the tip whose id
          the table names, which is S2C 0x33 with subtype 0x08 and the tip id
          as an ASCII string (handler 0x4eae79 reads the string and 0x4bdc1c
          looks it up in the tip table's name map).
        * WarpTown: the table resolves it to event_GameStartPoint_Change with
          the zone Chico_Beach03, so the lab answers with that zone's entry --
          the same bundle the [Potal] warp and the tutorial skip use.
        """
        trigger = action.get("trigger")
        tip = self.events.get("tips", {}).get(trigger or "")
        if tip:
            return self._tip(origin, trigger, tip["tip"])
        event = self.events.get("events", {}).get(trigger or "")
        if not event or not event.get("value"):
            return False
        zone = event["value"]
        try:
            reply = self.worker.build({"kind": "entry", "zone": zone,
                                        **self.state(), "stats": True,
                                        "quickSlots": True})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "event": trigger,
                         "zone": zone, "error": str(error)})
            return False
        self.outbox.append((f"tutorial:warp:{zone}", reply["wire"]))
        if self.map_state is not None and reply.get("mapId") is not None:
            self.map_state["map_id"] = reply["mapId"]
        self.record({"kind": "tutorial_warp", "origin": origin, "trigger": trigger,
                     "zone": zone, "scene": reply.get("scene"), "map_id": reply.get("mapId"),
                     "frames": reply.get("frames"), "bytes": len(reply["wire"])})
        return True

    def _tip(self, origin: str | None, trigger: str, tip: str) -> bool:
        """Deliver a tutorial tip as S2C 0x33 subtype 0x08 (the tip id).

        The client shows the tip in its own window, which a running cutscene
        covers, so a tip that arrives while the zone is paused waits until the
        scene ends and the client releases the pause (its own C2S 0x01).
        """
        if self.paused:
            self.deferred_tips.append((origin, trigger, tip))
            return True
        return self._send_tip(origin, trigger, tip)

    def _send_tip(self, origin: str | None, trigger: str, tip: str) -> bool:
        try:
            reply = self.worker.build({"kind": "message", "subtype": 0x08, "name": tip})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "event": trigger,
                         "tip": tip, "error": str(error)})
            return False
        self.outbox.append((f"tutorial:tip:{tip}", reply["wire"]))
        self.record({"kind": "tutorial_tip", "origin": origin, "trigger": trigger,
                     "tip": tip, "bytes": len(reply["wire"])})
        return True

    def _script(self, origin: str | None, action: dict) -> bool:
        placement = self.objects.get(action.get("object") or "")
        if placement is None:
            # A handler without an object (TF_*) speaks for the player.
            placement = self.boxes.get(origin or "")
        if placement is None or placement["y"] is None:
            return False
        try:
            reply = self.worker.build({
                "kind": "client-script", "name": action["name"],
                "position": {"x": int(placement["x"]), "y": int(placement["y"]),
                             "z": int(placement["z"]), "heading": 0}})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "script": action["name"],
                         "error": str(error)})
            return False
        self.outbox.append((f"tutorial:{action['name']}", reply["wire"]))
        return True

    def record(self, event: dict) -> None:
        self.trigger_log.write(json.dumps(event) + "\n")
        self.trigger_log.flush()
        self.log_event(event)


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
