"""Talk/kill chains, event interpreter entry, timers and pause (Fase 5b mixin).

Methods run on the TutorialTriggers instance (shared state
and cross-mixin calls resolve through the class MRO).
"""

from __future__ import annotations

from .proto import unpack_position
from .tutorial_spec import inside_tutorial_box
from .constants import (
    TUTORIAL_ENTITY_ID_BASE, TUTORIAL_EVENT_DEPTH, TUTORIAL_KILL_COMPLETION_LINKS, TUTORIAL_PAUSE_FLAG, TUTORIAL_PAUSE_MODE, TUTORIAL_PAUSE_RUN_MODE, TUTORIAL_PRACTICE_DUMMY_KEY, TUTORIAL_PRACTICE_DUMMY_OFFSET, TUTORIAL_PRACTICE_DUMMY_ROW, TUTORIAL_PRACTICE_DUMMY_SEQ, TUTORIAL_SAMPLE_STEP, TUTORIAL_SCENE_RELEASE_PAGES, TUTORIAL_TALK_KILLS, TUTORIAL_TALK_PAGES, TUTORIAL_TALK_PREREQS, TUTORIAL_TARGET_OFFSET, TUTORIAL_WALK_RISE, TUTORIAL_WALK_SPAN, TUTORIAL_WALK_SPEED
)
import json
import math


class EventMixin:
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

    def record(self, event: dict) -> None:
        self.trigger_log.write(json.dumps(event) + "\n")
        self.trigger_log.flush()
        self.log_event(event)


