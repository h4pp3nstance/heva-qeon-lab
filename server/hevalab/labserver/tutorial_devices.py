"""Device lifecycle, stoneman gates and lazy spawns (Fase 5b mixin).

Methods run on the TutorialTriggers instance (shared state
and cross-mixin calls resolve through the class MRO).
"""

from __future__ import annotations

from .constants import (
    TUTORIAL_DEVICE_BREAK_FLAGS, TUTORIAL_DEVICE_BREAK_ROWS, TUTORIAL_DEVICE_ENTRY_STATES, TUTORIAL_DEVICE_STATUS_OVERRIDES, TUTORIAL_ENTITY_ID_BASE, TUTORIAL_STONEMAN_GATE_ROWS, TUTORIAL_STONEMAN_GATE_SPAWN_FIELDC, TUTORIAL_STONEMAN_GATE_STATE_LIVE, TUTORIAL_STONEMAN_GATE_STATE_OPEN
)


class DeviceMixin:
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
        sent_key = (state, flags)
        if getattr(self, "_device_status_sent", {}).get(key) == sent_key:
            # Already applied at that exact state (e.g. Arrow10 was
            # switched on at the first crystal and the boss record
            # turns it on again): live does not resend the frame.
            return True
        try:
            reply = self.worker.build({"kind": "object-status",
                                        "objectId": object_id,
                                        "state": state, "flags": flags})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "object": key,
                         "object_id": object_id, "error": str(error)})
            return False
        self.outbox.append((f"tutorial:object-status:{object_id}", reply["wire"]))
        self._device_status_sent = getattr(self, "_device_status_sent", {})
        self._device_status_sent[key] = sent_key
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
            # Tutorial egress reset (live-caught 10 Des): the live server
            # rebuilds the character as a Lv1 novice at WarpTown (job 1,
            # hp/mp 160/50, stat head [2,2,2,2,2,0,0,4], owned empty,
            # SP 0; capture t=378.997). stats:true alone copied the Lv70
            # template head, so the character stayed Lv70/Bloodier with
            # every tutorial skill until relog.
            reply = self.worker.build({"kind": "entry", "zone": zone,
                                        **self.state(), "stats": True,
                                        "quickSlots": True,
                                        "level": 1, "job": 1, "hp": 160, "mp": 50,
                                        "owned": [], "statHead": [2, 2, 2, 2, 2, 0, 0, 4]})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "event": trigger,
                         "zone": zone, "error": str(error)})
            return False
        self.outbox.append((f"tutorial:warp:{zone}", reply["wire"]))
        if self.shop is not None:
            # Reset the live shop into the novice state the egress spawn
            # declares, so subsequent answers and the disconnect
            # snapshot persist the Lv1 character instead of the Lv70
            # tutorial template it borrowed.
            try:
                self.shop.apply_world({
                    "gold": self.shop.gold, "cash": self.shop.cash,
                    "headers": [dict(h) for h in self.shop.headers],
                    "slots": {str(s): dict(e) for s, e in self.shop.slots.items()},
                    "cash_slots": {str(s): dict(e)
                                   for s, e in self.shop.cash_slots.items()},
                    "clone_worn": {}, "clone_storage": {},
                    "owned_skills": [],
                    "vitals": {"hp": 160, "mp": 50, "max_hp": 160, "max_mp": 50},
                    "appearance": 0, "worn": {},
                })
            except Exception as error:  # noqa: BLE001 - reset must not eat the warp reply
                self.record({"kind": "tutorial_warp_reset_failed", "error": str(error)})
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
            # Live passes the script object's own world id (DemonGate
            # 5600 at the boss scene, capture t=275.828); the 0xffff
            # fallback made this client build end the scene in ~1 s
            # instead of playing it (live: 103 s to TF_WARP). Coordinates
            # round rather than truncate (live packed z differs by 1).
            reply = self.worker.build({
                "kind": "client-script", "name": action["name"],
                "objectId": placement.get("id"),
                "position": {"x": round(placement["x"]), "y": round(placement["y"]),
                             "z": round(placement["z"]), "heading": 0}})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "tutorial_trigger_failed", "script": action["name"],
                         "error": str(error)})
            return False
        self.outbox.append((f"tutorial:{action['name']}", reply["wire"]))
        return True

