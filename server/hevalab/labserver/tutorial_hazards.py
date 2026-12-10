"""Platform/water/cannon/fire/gate-warp hazards and their schedulers (Fase 5b mixin).

Methods run on the TutorialTriggers instance (shared state
and cross-mixin calls resolve through the class MRO).
"""

from __future__ import annotations

from .proto import unpack_position
from .constants import (
    LAB_PLAYER_WORLD_ID, TUTORIAL_CANNONS, TUTORIAL_CANNON_RADIUS_UNITS, TUTORIAL_FIRE_CYCLE_SECONDS, TUTORIAL_FIRE_FIRST_DELAY_SECONDS, TUTORIAL_FIRE_STATUS_STATE, TUTORIAL_GATE_SPAWN, TUTORIAL_GATE_WARP, TUTORIAL_GATE_WARP_RADIUS_UNITS, TUTORIAL_MAP_ID, TUTORIAL_PLATFORM_OBJECT_ID, TUTORIAL_PLATFORM_STATUS_STATE, TUTORIAL_PLATFORM_SYNC_FIRST_DELAY, TUTORIAL_PLATFORM_SYNC_INTERVAL, TUTORIAL_ROAM_TICK_SECONDS, TUTORIAL_WATER_COOLDOWN_SECONDS, TUTORIAL_WATER_GROUND_BANDS, TUTORIAL_WATER_OBJECT_ID, TUTORIAL_WATER_RADIUS_UNITS, TUTORIAL_WATER_STATUS_FLAGS, TUTORIAL_WATER_STATUS_STATE, TUTORIAL_WATER_TICK_SECONDS, TUTORIAL_WATER_X, TUTORIAL_WATER_Z
)


class HazardMixin:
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

