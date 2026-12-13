"""Ground loot, drop, move, delete, equip, and warp-item answers. Mixin for QashShop; bag/wallet/ground state lives on the QashShop instance."""

from __future__ import annotations

from .constants import (
    CONTAINER_NAMES, DEFAULT_COSTUME_PART_BIT, DROP_OPERATION_ARG4,
    GROUND_ITEM_FLAG, GROUND_ITEM_OWNER_ID, LAB_MAX_GOLD,
    LAB_PLAYER_WORLD_ID, USE_CONTAINER_BAG, USE_CONTAINER_CASH,
)
from .inventory import consume_bag_item, move_item
from .proto import unpack_position
from .shop_catalog import slot_entries


class LootMixin:
    def answer_loot(self, object_id: int) -> tuple[str, bytes] | None:
        """Pick a ground item up: C2S 0x54 body = u16 ground-object id.

        The id must be in the lab's ground-item store; an unknown id is only
        logged (loot_rejected) and answered with nothing, so a stale click can
        never mint an item. The reply despawns the picker with S2C 0x45 and
        returns the entry through the native 0x54 subtype-5 AddItem path -- the
        client routes it to the container its own IsCashItem byte names -- plus
        that container's blob so the lab's authoritative state is on the wire.
        The radius check is advisory (it only records ``within_radius``): the
        client sends this request for an item it can see, and the lab has no
        better position source than the same client reports. A full container
        rejects the pickup and the item stays on the ground, like the real
        "can't pick up item" message (STRID_CANT_PICK_UP_ITEM, 0x4e9b93).
        """
        index = next((i for i, ground in enumerate(self.ground_items)
                      if ground["objectId"] == object_id), None)
        if index is None:
            self.record_loot({"kind": "loot_rejected", "objectId": object_id,
                              "reason": "unknown ground item"})
            return None
        ground = self.ground_items[index]
        cash = bool(ground.get("cash"))
        entry = dict(ground["entry"])
        item = {"type": entry["type"], "content": entry["content"],
                "count": int(entry.get("count", 1))}
        distance = None
        if self.position and ground.get("position"):
            here, there = unpack_position(self.position), unpack_position(ground["position"])
            if here is not None and there is not None:
                distance = round(((here[0] - there[0]) ** 2 + (here[1] - there[1]) ** 2) ** 0.5)
        if ground.get("money"):
            return self._loot_money(object_id, ground, item, distance)
        state_before = {slot: dict(value) for slot, value in
                        (self.cash_slots if cash else self.slots).items()}
        stack = self.stack_limit(item["type"], item["content"]) or 1
        placement = self.grant_item(item, cash, stack)
        if not placement["ok"]:
            self.record_loot({"kind": "loot_rejected", "objectId": object_id, "item": item,
                              "container": CONTAINER_NAMES[USE_CONTAINER_CASH if cash
                                                           else USE_CONTAINER_BAG],
                              "reason": placement["reason"], "distance": distance,
                              "position": ground["position"]})
            return None
        options = {"kind": "loot", "objectIds": [object_id], "gold": self.gold,
                   "additems": [{"groundId": object_id, "slot": placement["slot"],
                                 "type": item["type"], "content": item["content"],
                                 "count": item["count"]}]}
        if cash:
            options["cashItems"] = slot_entries(self.cash_slots)
        else:
            options["items"] = slot_entries(self.slots)
            if self.headers:
                options["headers"] = self.headers
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            # The client never saw the acquisition, so the lab must not keep it
            # either: roll the placement back (the item stays on the ground).
            if cash:
                self.cash_slots = state_before
            else:
                self.slots = state_before
            self.record_loot({"kind": "loot_failed", "objectId": object_id, "item": item,
                              "error": str(error)})
            return None
        del self.ground_items[index]
        event = {"kind": "loot", "objectId": object_id, "item": item,
                 "container": CONTAINER_NAMES[USE_CONTAINER_CASH if cash else USE_CONTAINER_BAG],
                 "slot": placement["slot"], "merged": placement.get("merged"),
                 "position": ground["position"], "distance": distance,
                 "within_radius": (distance is not None and distance <= self.loot_radius),
                 "reply_bytes": len(reply["wire"])}
        self.record_loot(event)
        return "loot", reply["wire"]

    def _loot_money(self, object_id: int, ground: dict, item: dict,
                    distance: int | None) -> tuple[str, bytes] | None:
        """Pick up a gold bundle the way live does (S2C 0x45 + 0x51 28 B).

        sesi-referensi t=18.940: the statue bundle's pickup answered
        the picker removal and a 28-byte 0x51 (prefix "0001 0a00", the absolute
        gold total -- 4, 8, 12, 16 across the four bundles, re-asserted every
        ~60 s, and 16 again in the re-entry 0x16 subtype-3 block). No AddItem
        and no container blob: a money bundle never reaches the bag. The count
        is the gold amount, and the total is the money ledger that starts at 0
        the way the live (and the lab replayed) entry bundle carried it --
        crediting the 300 M lab wallet instead is what run
        interactive-20261026-105008 showed as 0 -> 300 M -> 300 M.
        """
        amount = int(item.get("count", 1))
        self.money_ledger = min(self.money_ledger + amount, LAB_MAX_GOLD)
        # One wallet, not two sources of truth: after a money pickup the lab
        # wallet IS the ledger, so the container blobs the use/drop/purchase
        # paths answer with carry the same number the S2C 0x51 sync asserted.
        # The 300 M-seeded sub3 blob is what made run 110306 look like a
        # client value revert (tip "-299,999,996*Gold berkurang").
        self.gold = self.money_ledger
        options = {"kind": "loot", "objectIds": [object_id], "gold": self.money_ledger,
                   "additems": [], "money": amount}
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.money_ledger -= amount
            self.record_loot({"kind": "loot_failed", "objectId": object_id, "item": item,
                              "money": amount, "error": str(error)})
            return None
        index = next(i for i, ground_item in enumerate(self.ground_items)
                     if ground_item["objectId"] == object_id)
        del self.ground_items[index]
        self.record_loot({"kind": "loot", "objectId": object_id, "item": item,
                          "container": "gold", "money": amount,
                          "gold": self.money_ledger,
                          "position": ground["position"], "distance": distance,
                          "within_radius": (distance is not None and distance <= self.loot_radius),
                          "reply_bytes": len(reply["wire"])})
        return "loot", reply["wire"]

    def answer_drop(self, request: dict, extra: dict) -> tuple[str, bytes] | None:
        """Drop arg5 items from the slot to the ground (0x51 cmd 5).

        Live inversion evidence (18 Oct 2026): the drag-out drop goes out as
        cmd 5 with arg5 = the count on the cursor (1 per item in run 143848's
        three attempts, the whole 40 stack in run 131105), so arg5 drops that
        many and the rest of the stack stays in the bag. The lab removes them
        from its one map, answers the container blob (and the bag sync when
        the fixture initialized the mall list), then spawns the ground item
        with S2C 0x44 at the last reported player position for the native
        loot circle: a later C2S 0x54 returns the same entry. Everything is
        written to drops.jsonl; no position still removes the items (the
        event records ground_spawn="no position").
        """
        container, slot = request["container"], request["slot"]
        cash = container == USE_CONTAINER_CASH
        source = self.cash_slots if cash else self.slots
        entry = source.get(slot)
        if entry is None:
            self.record_drop({"kind": "drop_rejected", "container": container, "slot": slot,
                              "reason": "empty slot", **extra})
            return None
        before = int(entry.get("count", 1))
        wanted = min(int(request.get("arg5") or 0) or before, before)
        outcome = consume_bag_item(source, slot, wanted)
        if not outcome["ok"]:
            self.record_drop({"kind": "drop_rejected", "container": container, "slot": slot,
                              "reason": outcome["reason"], **extra})
            return None
        dropped = outcome["count_before"] - outcome["count_after"]
        item = {"type": entry["type"], "content": entry["content"], "count": dropped}
        remaining = outcome["slots"]
        ground = None
        options = {"kind": "drop", "container": container, "gold": self.gold,
                   "sync": bool(self.sync_ready), "slot": slot, "item": item}
        if cash:
            options["cashItems"] = slot_entries(remaining)
        else:
            options["items"] = slot_entries(remaining)
            if self.headers:
                options["headers"] = self.headers
        if self.position:
            object_id = self.next_ground_id
            self.next_ground_id = (self.next_ground_id + 1) & 0xFFFF
            ground = {"objectId": object_id, "position": self.position,
                      "item": dict(item),
                      "serial": (int(self.character_id)
                                 if getattr(self, "character_id", None) is not None
                                 else GROUND_ITEM_OWNER_ID),
                      "flag": GROUND_ITEM_FLAG}
            options["ground"] = ground
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record_drop({"kind": "drop_failed", "container": container, "slot": slot,
                              "item": item, "error": str(error), **extra})
            return None
        if cash:
            self.cash_slots = remaining
        else:
            self.slots = remaining
        event = {"kind": "drop", "container": container, "slot": slot, "item": item,
                 "removed_count": dropped, "count_before": outcome["count_before"],
                 "count_after": outcome["count_after"], "removed": outcome["removed"],
                 "ground_spawn": "sent" if ground is not None else "no position",
                 "ground": ground, "reply_bytes": len(reply["wire"]), **extra}
        if ground is not None:
            # Persist the ground item so a later C2S 0x54 loot request can
            # return the same entry to its original container (see answer_loot).
            self.ground_items.append({"objectId": ground["objectId"],
                                      "position": ground["position"],
                                      "entry": dict(item), "cash": cash})
        self.record_drop(event)
        return "drop", reply["wire"]

    def answer_move(self, request: dict, extra: dict) -> tuple[str, bytes] | None:
        """Answer a click-to-move inside one container: relocate, never consume.

        The client already relocated the entry in its own container (the frame
        is the notification), so the lab applies the same rule to its map and
        re-asserts the resulting state with the container blob; nothing is
        consumed and no effect frame is sent. The bag blob rides with the
        subtype-0 sync (when the fixture initialized the mall list) because
        subtype 3 only copies the blob without rebuilding the grid -- without it
        a moved item keeps rendering in its old cell. A rejected move (empty
        source, same slot, full destination stack) still sends the unchanged blob
        so the client's grid falls back to the lab's state.
        """
        container = request["container"]
        source, destination = request["slot"], request["arg4"]
        cash = container == USE_CONTAINER_CASH
        primary = self.cash_slots if cash else self.slots
        entry = primary.get(source)
        stack = self.stack_limit(entry["type"], entry["content"]) if entry is not None else None
        outcome = move_item(primary, source, destination, stack)
        options = {"kind": "move", "container": container, "gold": self.gold,
                   "sync": bool(self.sync_ready)}
        if cash:
            options["cashItems"] = slot_entries(outcome["slots"])
        else:
            options["items"] = slot_entries(outcome["slots"])
        if self.headers:
            options["headers"] = self.headers
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record_move({"kind": "move_failed", "container": container,
                              "from": source, "to": destination, "error": str(error),
                              **extra})
            return None
        if cash:
            self.cash_slots = outcome["slots"]
        else:
            self.slots = outcome["slots"]
        event = {"kind": "move" if outcome["ok"] else "move_rejected",
                 "container": container, "from": source, "to": destination,
                 "rule": outcome.get("rule") or outcome.get("reason"),
                 "item": ({"type": entry["type"], "content": entry["content"],
                           "count": int(entry.get("count", 1))} if entry is not None else None),
                 "moved": outcome.get("moved"),
                 "reply_bytes": len(reply["wire"]), **extra}
        self.record_move(event)
        return "move", reply["wire"]

    def answer_delete(self, request: dict, extra: dict) -> tuple[str, bytes] | None:
        """Trash-bin delete (0x51 cmd 0xff + arg4 0xff): permanent removal.

        The user's live tests swapped the earlier static guess: dragging onto
        the trash icon sends cmd 0xff (run 143848 slots 5 and 2), while the
        drag-out drop sends cmd 5 (see answer_drop). arg5 is the number of
        items the client already discarded (0 = the whole stack, 40 in run
        131105; 1 in run 143848). The lab removes exactly that many, answers
        the container blob (+ the bag sync when the fixture initialized the
        mall list) and never spawns 0x44: a binned item cannot be looted back.
        """
        container, slot = request["container"], request["slot"]
        if request.get("arg4", 0) != DROP_OPERATION_ARG4:
            self.record_delete({"kind": "delete_rejected", "container": container,
                                "slot": slot, "reason": "arg4 not 0xff", **extra})
            return None
        cash = container == USE_CONTAINER_CASH
        source = self.cash_slots if cash else self.slots
        entry = source.get(slot)
        if entry is None:
            self.record_delete({"kind": "delete_rejected", "container": container,
                                "slot": slot, "reason": "empty slot", **extra})
            return None
        count = int(entry.get("count", 1))
        amount = int(request.get("arg5") or 0)
        # arg5 is the number of items the client removed; 0 falls back to the
        # whole stack (the client never sends 0 for a confirmed delete).
        wanted = count if amount <= 0 else min(amount, count)
        outcome = consume_bag_item(source, slot, wanted)
        if not outcome["ok"]:
            self.record_delete({"kind": "delete_rejected", "container": container,
                                "slot": slot, "reason": outcome["reason"], **extra})
            return None
        item = {"type": entry["type"], "content": entry["content"], "count": count}
        options = {"kind": "delete", "container": container, "gold": self.gold,
                   "sync": bool(self.sync_ready)}
        if cash:
            options["cashItems"] = slot_entries(outcome["slots"])
        else:
            options["items"] = slot_entries(outcome["slots"])
            if self.headers:
                options["headers"] = self.headers
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record_delete({"kind": "delete_failed", "container": container, "slot": slot,
                                "item": item, "error": str(error), **extra})
            return None
        if cash:
            self.cash_slots = outcome["slots"]
        else:
            self.slots = outcome["slots"]
        event = {"kind": "delete", "container": container, "slot": slot, "item": item,
                 "removed_count": wanted, "count_before": outcome["count_before"],
                 "count_after": outcome["count_after"], "removed": outcome["removed"],
                 "reply_bytes": len(reply["wire"]), **extra}
        self.record_delete(event)
        return "delete", reply["wire"]

    def answer_equip(self, request: dict, entry: dict, info: dict,
                     extra: dict) -> tuple[str, bytes] | None:
        """Answer a costume/pet use as an equip: keep the item, push the effect.

        Fixed 18 Oct 2026 (run interactive-20261018-014149): the lab used to
        consume type-3 costumes and the pet item, so the paid item vanished
        without being worn or summoned. Now the effect frame carries the slot's
        current entry, so the client's container write (vcall+0x3c -> 0x4f453e)
        keeps the item, and the client's own S2C 0x50 tail runs the equip branch
        -- use-type 0x226 (pet) calls 0x47a3a5 -> 0x4fdbca, which creates the
        pet object at actor+0x65c. A costume additionally appends the 0x10
        char-info frame with body[4] = the accumulated part mask (the only
        client path that writes the worn state char+0x63bc through the setter
        0x47af28); the frame is cloned from the fixture's own 0x15 body, so
        every other field stays idempotent. The named container keeps its entry.
        For the pet, cmd 0x0e arrives with a free pet-slot index in arg4 (client
        0x4a8821); the lab logs it and keeps the item, the client's pet branch
        does the summon from the effect frame.
        """
        container, slot = request["container"], request["slot"]
        cash_container = container == USE_CONTAINER_CASH
        options = {"kind": "equip", "actorId": LAB_PLAYER_WORLD_ID, "container": container,
                   "slot": slot, "item": {"type": entry["type"], "content": entry["content"],
                                          "count": int(entry.get("count", 1))},
                   "gold": self.gold, "entry": dict(entry)}
        if cash_container:
            options["cashItems"] = slot_entries(self.cash_slots)
        else:
            options["items"] = slot_entries(self.slots)
        if self.headers:
            options["headers"] = self.headers
        appearance = None
        if info["kind"] == "costume" and self.appearance_updates and self.spawn_body:
            appearance = self.appearance | int(info.get("part_bit") or DEFAULT_COSTUME_PART_BIT)
            options["appearance"] = appearance
            options["spawnBodyHex"] = self.spawn_body
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record_use({"kind": "equip_failed", "container": container, "slot": slot,
                             "error": str(error), **extra})
            return None
        self.worn[(container, slot)] = {"type": entry["type"], "content": entry["content"],
                                        "count": int(entry.get("count", 1)),
                                        "kind": info["kind"]}
        if appearance is not None:
            self.appearance = appearance
        event = {"kind": "equip", "equip_kind": info["kind"], "container": container,
                 "slot": slot, "item": options["item"], "worn": True,
                 "name": info.get("name"), "appearance": appearance,
                 "reply_bytes": len(reply["wire"]), **extra}
        if info["kind"] == "costume" and appearance is None:
            event["appearance_skipped"] = "disabled" if not self.appearance_updates \
                else "no fixture spawn body"
        self.record_use(event)
        return "equip", reply["wire"]

    def answer_warp_item(self, warp: dict, entry: dict, wire: bytes, extra: dict) -> bytes:
        """Append the destination zone entry to a warp item's use reply.

        The recorded recorded server answers the tutorial SKIP click with the 0x50
        use effect and then a fresh 0x15 entry for the item row's zone; the
        client loads the destination map from that entry (capture
        captures/sesi-referensi: C2S 0x50 slot 2 at t=10.037, S2C 0x50
        at t=10.038, S2C 0x15 mapId 4 at t=10.052). The entry carries the
        post-use wallet/bag so the consumed scroll is not re-asserted. A failed
        entry build keeps the use reply and logs the error instead of dropping
        both answers.
        """
        item = {"type": entry["type"], "content": entry["content"],
                "id": warp.get("itemId"), "effect": warp.get("effect")}
        try:
            target = self.build_reply({"kind": "entry", "zone": warp["zone"],
                                       **portal_state(self)})
        except (OSError, RuntimeError, ValueError) as error:
            self.record_use({"kind": "warp_item_failed", "zone": warp["zone"],
                             "item": item, "error": str(error), **extra})
            return wire
        self.record_use({"kind": "warp_item", "zone": warp["zone"],
                         "scene": target.get("scene"), "map_id": target.get("mapId"),
                         "item": item, "frames": target.get("frames"),
                         "devices": target.get("devices"), "npcs": target.get("npcs"),
                         "mobs": target.get("mobs"), "entry_bytes": len(target["wire"]),
                         **extra})
        if self.map_state is not None and target.get("mapId") is not None:
            self.map_state["map_id"] = target["mapId"]
        return wire + target["wire"]


def portal_state(shop) -> dict:
    """Live wallet/bag copy a zone-entry warp re-asserts (empty without a shop)."""
    if shop is None:
        return {}
    state = {"gold": shop.gold, "cash": shop.cash,
             "items": [dict(entry, slot=slot) for slot, entry in sorted(shop.slots.items())],
             "headers": [dict(header) for header in shop.headers],
             "vitals": shop.vitals}
    character_id = getattr(shop, "character_id", None)
    if character_id is not None:
        state["characterId"] = int(character_id)
    character_name = getattr(shop, "character_name", None)
    if character_name:
        state["name"] = character_name
    return state
