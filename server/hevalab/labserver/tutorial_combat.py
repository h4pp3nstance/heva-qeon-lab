"""Tutorial creature combat, loot drops and roam/chase (Fase 5b mixin).

Methods run on the TutorialTriggers instance (shared state
and cross-mixin calls resolve through the class MRO).
"""

from __future__ import annotations

from .proto import pack_position, unpack_position
from .constants import (
    GROUND_ITEM_OWNER_ID, LAB_PLAYER_WORLD_ID, TUTORIAL_ATTACK_RANGE_UNITS, TUTORIAL_COUNTER_DAMAGE, TUTORIAL_COUNTER_FLOOR, TUTORIAL_GROUND_LOOT, TUTORIAL_GROUND_LOOT_ITEM, TUTORIAL_LAB_PLAYER_HP, TUTORIAL_MAP_ID, TUTORIAL_PRACTICE_DUMMY_KEY, TUTORIAL_ROAM_ATTACK_COOLDOWN_SECONDS, TUTORIAL_ROAM_LEASH_UNITS, TUTORIAL_ROAM_SIGHT_UNITS, TUTORIAL_ROAM_TICK_SECONDS, ZONE_ROAM_BODY_ALLOWANCE_UNITS
)
from .damage import damage_roll
from .mob import advance_toward, counter_pacing as _shared_counter_pacing
import math


class CombatMixin:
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
                # Server-side melee envelope (live-caught 10 Des): the
                # targeted branch used to land at any distance because
                # only the untargeted fallback was range-checked.
                if math.hypot(float(monster["x"]) - x,
                              float(monster["z"]) - z) > TUTORIAL_ATTACK_RANGE_UNITS:
                    self.record({"kind": "tutorial_attack", "position": [x, z],
                                 "target": world_id,
                                 "reason": "target out of reach"})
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
        # Defer the kill chain until the 0x66 tick is on the wire (live
        # order damage -> script at t=275.827/8); answer() flushes via
        # _flush_pending_kill_chains right after the responder returns.
        self._pending_kill_chains.append(monster)
        return damage, killing

    def _finish_kill(self, monster: dict, kind: str) -> None:
        self._kill_chain(monster, kind)
        self._loot_ground(monster)
        self._restore_npc_sibling(monster)
        self._reward(monster)
        # The boss body stays for the whole ON_SCENE08 scene in live
        # (no 0x68 anywhere in t=275.8..378.8); despawning it in the
        # same flush as the script call is a prime suspect for the
        # client ending the scene after ~1 s instead of ~103 s.
        if monster.get("death_event") != "Mon_M1_BloodKnight_Dead":
            self._despawn(monster)

    def _flush_pending_kill_chains(self) -> None:
        pending, self._pending_kill_chains = self._pending_kill_chains, []
        for monster in pending:
            self._finish_kill(monster, "skill:")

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
        self._finish_kill(monster, "attack:")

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
                                       "serial": (int(self.shop.character_id)
                                                  if self.shop is not None
                                                  and getattr(self.shop, "character_id", None) is not None
                                                  else GROUND_ITEM_OWNER_ID),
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
        # Bite-reach gate (zone _bite already had it): a counter only
        # lands inside the creature row's range + body allowance of
        # the player's last reported position.
        if self.position:
            decoded = unpack_position(self.position)
            if decoded is not None:
                _walk, _run, reach = self._roam_speeds(monster)
                if math.hypot(float(monster["x"]) - decoded[0],
                              float(monster["z"]) - decoded[1]) > reach:
                    self.record({"kind": "tutorial_counter_skipped",
                                 "target": monster["key"],
                                 "player_hp": self.player_hp,
                                 "reason": "out of bite reach"})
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

