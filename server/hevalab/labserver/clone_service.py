"""Clone companion service (Fase 5a extraction from QashShop).

Owns clone equip/orders/spawn/follow/cast-info logic. State stays
on the QashShop facade (containers, position, catalog callbacks);
the service reaches it through ``self._shop`` so container
rebinding in shop code can never stale a cached dict reference.
QashShop keeps delegating facade methods with the same names.
"""

from __future__ import annotations

from .shop_catalog import make_clone_entry

from .constants import (
    CLONE_CAST_COOLDOWN_SECONDS, CLONE_CONTAINER_STORAGE, CLONE_CONTAINER_WORN, CLONE_MODE_AUTO, CLONE_MODE_DEFAULT, CLONE_MODE_PASSIVE, CLONE_MODE_RETURN, CLONE_MODE_STANDBY, CLONE_STATE_KIND, CLONE_WORLD_ID, LAB_PLAYER_WORLD_ID, USE_CONTAINER_BAG, USE_CONTAINER_CASH
)


class CloneService:
    def __init__(self, shop):
        self._shop = shop

    @staticmethod
    def _clone_dest(arg4) -> int | None:
        """Worn destination slot from a clone equip frame's arg4.

        The explicit UI path sends dest+4 (0x570f6e adds 4), the auto-dest
        path sends the type index 0..3 (0x570148); both forms are accepted
        and anything else is rejected (NATIVE-CLONE.md section 2).
        """
        value = int(arg4)
        dest = value - 4 if value >= 4 else value
        return dest if 0 <= dest <= 3 else None

    @staticmethod
    def _clone_record(container: int, slot: int, entry: dict | None) -> dict:
        return {"container": container, "slot": slot,
                "entry": dict(entry) if entry else None}

    def _clone_follow_wire(self, position: str) -> bytes | None:
        """One 0x47 correction placing the clone at `position` (packed hex).

        Body is the captured 12 bytes [id u16][packed pos][u16 0]: the
        handler (0x4d9f1f) unpacks the position at body+2 and derives the
        moving flag from its heading bits.
        """
        body = (CLONE_WORLD_ID.to_bytes(2, "little")
                + bytes.fromhex(position) + b"\x00\x00")
        reply = self._shop.build_reply(
            {"kind": "encode",
             "frames": [{"proto": 0x47, "body_hex": body.hex()}]})
        return reply["wire"] if reply else None

    def _clone_stance_wire(self) -> bytes | None:
        """S2C 0x87 stance sync (kind 0x81): [0x81][stance][u16 0][u32 0].

        The client handler (0x4de858) stores the stance byte on the clone
        container object and refreshes the HUD state buttons from it.
        """
        body = (bytes([CLONE_STATE_KIND, self._shop.clone_mode & 0xFF])
                + b"\x00\x00" + b"\x00\x00\x00\x00")
        reply = self._shop.build_reply(
            {"kind": "encode",
             "frames": [{"proto": 0x87, "body_hex": body.hex()}]})
        return reply["wire"] if reply else None

    def answer_clone_order(self, request: dict):
        """C2S 0x87 clone order (F1-F4 / HUD state buttons, sender 0x4f151e).

        Bits: 1 passive, 2 return (momentary), 4 auto toggle, 8 standby
        toggle; toggle-off arrives as mode 0 and clears the stance. The
        word is the passive target word (0 when the client had none);
        the lab answers every stance change with the S2C 0x81 sync and
        applies return as an immediate follow correction to the owner.
        Other modes (0x80 heartbeat etc.) are logged and ignored.
        """
        mode = request["mode"]
        if 0 not in self._shop.clone_worn:
            self._shop.record_move({"kind": "clone_order_ignored", "mode": mode,
                              "word": request["word"], "reason": "no creature worn"})
            return None
        if mode == CLONE_MODE_RETURN:
            if self._shop.clone_mode == 0:
                self._shop.clone_mode = CLONE_MODE_DEFAULT
            parts = []
            stance = self._clone_stance_wire()
            if stance:
                parts.append(stance)
            if self._shop.position:
                follow = self._clone_follow_wire(self._shop.position)
                if follow:
                    parts.append(follow)
                    self._shop.clone_last_position = self._shop.position
            self._shop.record_move({"kind": "clone_order", "mode": mode,
                              "word": request["word"], "stance": self._shop.clone_mode,
                              "action": "return"})
            return ("clone-order", b"".join(parts)) if parts else None
        if mode >= 0x10:
            self._shop.record_move({"kind": "clone_order_ignored", "mode": mode,
                              "word": request["word"], "reason": "unhandled mode"})
            return None
        self._shop.clone_mode = mode
        wire = self._clone_stance_wire()
        self._shop.record_move({"kind": "clone_order", "mode": mode,
                          "word": request["word"], "stance": self._shop.clone_mode})
        return ("clone-order", wire) if wire else None

    def _clone_spawn_wire(self) -> bytes | None:
        creature = self._shop.clone_worn.get(0)
        if creature is None or not self._shop.position:
            return None
        reply = self._shop.build_reply({"kind": "clone-spawn",
                                  "cloneId": CLONE_WORLD_ID,
                                  "ownerId": LAB_PLAYER_WORLD_ID,
                                  "position": self._shop.position,
                                  "entry": dict(creature)})
        return reply["wire"] if reply else None

    def _clone_reply(self, kind: str, records: list, spawn: bool = False,
                     despawn: bool = False):
        sync = self._shop.build_reply({"kind": "container-sync", "records": records})
        if sync is None:
            return None
        parts = [sync["wire"]]
        if despawn and self._shop.clone_spawned:
            gone = self._shop.build_reply({"kind": "object-remove",
                                     "objectIds": [CLONE_WORLD_ID]})
            if gone:
                parts.append(gone["wire"])
                self._shop.clone_spawned = False
        if spawn:
            spawned = self._clone_spawn_wire()
            if spawned:
                parts.append(spawned)
                self._shop.clone_spawned = True
                self._shop.clone_last_position = self._shop.position
        return kind, b"".join(parts)

    def clone_entry_replies(self, position: str | None = None) -> list:
        """World-entry clone bundle: worn+storage sync and the 0x7a spawn.

        Sent right after the entry bag sync (live order, NATIVE-CLONE.md
        section 3). Returns [] when nothing is worn or stored. The spawn
        uses the entry position when given (a fresh zone entry), else the
        last reported player position.
        """
        records = [self._clone_record(CLONE_CONTAINER_WORN, slot, entry)
                   for slot, entry in sorted(self._shop.clone_worn.items())]
        records += [self._clone_record(CLONE_CONTAINER_STORAGE, slot, entry)
                    for slot, entry in sorted(self._shop.clone_storage.items())]
        if not records:
            return []
        replies = []
        sync = self._shop.build_reply({"kind": "container-sync", "records": records})
        if sync is None:
            return []
        replies.append(("clone-sync", sync["wire"]))
        if 0 in self._shop.clone_worn:
            # Live order in the entry bundle: syncs, then the S2C 0x87
            # stance frame, then the 0x7a spawn after the zone burst.
            stance = self._clone_stance_wire()
            if stance:
                replies.append(("clone-stance", stance))
        creature = self._shop.clone_worn.get(0)
        spawn_position = position or self._shop.position
        if creature is not None and spawn_position:
            saved = self._shop.position
            self._shop.position = spawn_position
            wire = self._clone_spawn_wire()
            self._shop.position = saved
            if wire:
                replies.append(("clone-spawn", wire))
                self._shop.clone_spawned = True
                self._shop.clone_last_position = spawn_position
        return replies

    def _clone_reject(self, request: dict, extra: dict, reason: str) -> None:
        self._shop.record_move({"kind": "clone_rejected", "container": request["container"],
                          "slot": request["slot"], "reason": reason, **extra})
        return None

    def answer_clone_equip(self, request: dict, extra: dict):
        """Bag/cash -> worn clone slot (0x51 cmd 0x0b, NATIVE-CLONE.md s2).

        The client's own writer proves the shape: source container 3/4,
        cmd 11, slot = source slot, arg4 = dest (or dest+4). The lab swaps
        with whatever the worn slot held and answers with the 0x51 records
        for both containers, plus the 0x7a spawn when the creature slot
        (0) gains a creature.
        """
        container, slot = request["container"], request["slot"]
        dest = self._clone_dest(request.get("arg4", 0))
        entry = self._shop.candidate_entry(container, slot)
        info = self._shop.equip_info(entry["type"], entry["content"]) if entry else None
        if dest is None:
            return self._clone_reject(request, extra, "invalid destination")
        if entry is None or not info or info.get("kind") != "clone":
            return self._clone_reject(request, extra, "no clone identity at the slot")
        if info.get("slot") != dest:
            return self._clone_reject(
                request, extra,
                f"clone type for slot {dest} required, got slot {info.get('slot')}")
        source = self._shop.cash_slots if container == USE_CONTAINER_CASH else self._shop.slots
        old = self._shop.clone_worn.get(dest)
        moved = dict(entry)
        if old is None:
            source.pop(slot, None)
        else:
            source[slot] = dict(old)
        self._shop.clone_worn[dest] = moved
        records = [self._clone_record(CLONE_CONTAINER_WORN, dest, moved),
                   self._clone_record(container, slot, old)]
        reply = self._clone_reply("clone-equip", records, spawn=dest == 0,
                                  despawn=dest == 0 and old is not None)
        self._shop.record_move({"kind": "clone_equip", "container": container,
                          "slot": slot, "dest": dest,
                          "item": {"type": moved["type"], "content": moved["content"]},
                          "spawned": self._shop.clone_spawned, **extra})
        return reply

    def answer_clone_unequip(self, request: dict, extra: dict):
        """Worn clone slot -> bag (0x51 container 11 cmd 3; capture-proven).

        arg4 names the bag slot. An occupied bag slot swaps only when its
        item is itself a valid clone for that worn slot; anything else is
        rejected without touching state. Despawns the creature when slot 0
        is emptied (live answers with the sync records + 0x45).
        """
        slot = request["slot"]
        bag_slot = int(request.get("arg4", 0))
        entry = self._shop.clone_worn.get(slot)
        if entry is None or not 0 <= slot <= 3:
            return self._clone_reject(request, extra, "nothing worn at the slot")
        old_bag = self._shop.slots.get(bag_slot)
        if old_bag is not None:
            info = self._shop.equip_info(old_bag["type"], old_bag["content"])
            if not info or info.get("kind") != "clone" or info.get("slot") != slot:
                return self._clone_reject(request, extra, "bag slot occupied")
        moved = dict(entry)
        self._shop.clone_worn.pop(slot, None)
        if old_bag is not None:
            self._shop.clone_worn[slot] = dict(old_bag)
        self._shop.slots[bag_slot] = moved
        records = [self._clone_record(CLONE_CONTAINER_WORN, slot, old_bag),
                   self._clone_record(USE_CONTAINER_BAG, bag_slot, moved)]
        reply = self._clone_reply("clone-unequip", records,
                                  despawn=slot == 0 and self._shop.clone_spawned)
        self._shop.record_move({"kind": "clone_unequip", "slot": slot,
                          "bag_slot": bag_slot,
                          "item": {"type": moved["type"], "content": moved["content"]},
                          **extra})
        return reply

    def answer_clone_start(self, request: dict, extra: dict):
        """Clone-window storage -> worn (0x51 container 11 cmd 0x0b).

        Static shape from 0x570299: entry read at container-11 slot+4,
        type checked against required[mode], sent as [11][0x0b][slot+4]
        [mode+4][0]. The lab reads storage by (slot or slot−4) and treats
        it as a storage→worn swap; this mapping is a hypothesis
        (NATIVE-CLONE.md section 8), so rejects are logged, never fatal.
        """
        raw_slot = request["slot"]
        index = raw_slot - 4 if raw_slot >= 4 else raw_slot
        dest = self._clone_dest(request.get("arg4", 0))
        entry = self._shop.clone_storage.get(index)
        info = self._shop.equip_info(entry["type"], entry["content"]) if entry else None
        if dest is None or entry is None or not info or info.get("kind") != "clone" \
                or info.get("slot") != dest:
            return self._clone_reject(request, extra, "no matching clone in storage")
        old = self._shop.clone_worn.get(dest)
        moved = dict(entry)
        if old is None:
            self._shop.clone_storage.pop(index, None)
        else:
            self._shop.clone_storage[index] = dict(old)
        self._shop.clone_worn[dest] = moved
        records = [self._clone_record(CLONE_CONTAINER_STORAGE, index, old),
                   self._clone_record(CLONE_CONTAINER_WORN, dest, moved)]
        reply = self._clone_reply("clone-start", records, spawn=dest == 0,
                                  despawn=dest == 0 and old is not None)
        self._shop.record_move({"kind": "clone_start", "storage_slot": index,
                          "dest": dest,
                          "item": {"type": moved["type"], "content": moved["content"]},
                          "spawned": self._shop.clone_spawned, **extra})
        return reply

    def clone_cast_info(self) -> dict | None:
        """Next clone cast for the combat drivers, or None when not ready.

        The creature in worn slot 0 casts on its own cooldown; the skill
        pick comes from the catalog's weighted skilltree roll. Combat
        drivers call this once per player swing and answer `0x63`+`0x68`
        +`0x66` with actor = the clone (the live shape).
        """
        creature = self._shop.clone_worn.get(0)
        if creature is None or not self._shop.clone_spawned or self._shop.clone_info is None:
            return None
        if self._shop.clone_mode & CLONE_MODE_STANDBY:
            return None
        if not (self._shop.clone_mode & (CLONE_MODE_PASSIVE | CLONE_MODE_AUTO)):
            return None
        now = self._shop.clock()
        if now < self._shop.clone_ready_at:
            return None
        info = self._shop.clone_info(creature["content"], self._shop.rng)
        if info is None:
            return None
        self._shop.clone_ready_at = now + CLONE_CAST_COOLDOWN_SECONDS
        return {"clone_id": CLONE_WORLD_ID, "skill_id": info["skill_id"],
                "skill": info.get("skill"), "content": creature["content"]}

    def equip_clone_by_name(self, name: str):
        """Console/GM direct equip: grant a fresh clone instance into its worn slot.

        Same state transition and reply shape as answer_clone_equip, minus
        the bag: the instance is minted here (make_clone_entry) straight
        into the worn slot its clone_list type dictates, and a creature
        spawns at once. Returns (kind, wire) or None when the name does
        not resolve to a clone identity.
        """
        identity = self._shop.resolve_name(name) if self._shop.resolve_name is not None else None
        if identity is None:
            return None
        info = self._shop.equip_info(identity[0], identity[1])
        if not info or info.get("kind") != "clone":
            return None
        dest = info["slot"]
        self._shop._clone_seq += 1
        entry = make_clone_entry(identity[1], seq=self._shop._clone_seq)
        old = self._shop.clone_worn.get(dest)
        self._shop.clone_worn[dest] = entry
        records = [self._clone_record(CLONE_CONTAINER_WORN, dest, entry)]
        reply = self._clone_reply("console-clone-equip", records,
                                  spawn=dest == 0, despawn=dest == 0 and old is not None)
        self._shop.record_move({"kind": "clone_equip_console", "via": "console",
                          "name": name, "dest": dest,
                          "item": {"type": entry["type"], "content": entry["content"]},
                          "spawned": self._shop.clone_spawned})
        return reply

    def unequip_clone_console(self):
        """Console unequip of the worn creature into the first free bag slot."""
        entry = self._shop.clone_worn.get(0)
        if entry is None:
            return None
        bag_slot = self._shop.next_slot()
        if bag_slot is None:
            return None
        moved = dict(entry)
        self._shop.clone_worn.pop(0, None)
        self._shop.slots[bag_slot] = moved
        records = [self._clone_record(CLONE_CONTAINER_WORN, 0, None),
                   self._clone_record(USE_CONTAINER_BAG, bag_slot, moved)]
        reply = self._clone_reply("console-clone-unequip", records,
                                  despawn=self._shop.clone_spawned)
        self._shop.record_move({"kind": "clone_unequip_console", "via": "console",
                          "bag_slot": bag_slot,
                          "item": {"type": moved["type"], "content": moved["content"]}})
        return reply
