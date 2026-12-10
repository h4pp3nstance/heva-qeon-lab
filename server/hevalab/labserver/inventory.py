"""Pure bag-slot operations (Fase 5a extraction from shop.py).

Stateless helpers over the slots dict; QashShop keeps owning the
containers themselves and re-exports these names for compatibility.
"""

from __future__ import annotations

from .common.item_container import CASH
from .constants import BAG_ITEM_SLOTS, CASH_ITEM_SLOTS


def consume_bag_item(slots: dict, slot: int, amount: int = 1) -> dict:
    """Decrement the lab bag stack at `slot`; 1 -> 0 removes the entry.

    Pure helper over the lab slot map ({slot: entry}); it returns a new map and
    never mutates the input. Empty/unknown slots and amounts above the stack are
    rejected instead of guessed, so the caller can answer nothing (the client
    keeps its item). Stack entries follow the value8 = count << 16 convention
    used by the fixture generator.
    """
    if amount < 1:
        raise ValueError("amount must be positive")
    entry = slots.get(slot)
    if entry is None:
        return {"ok": False, "reason": "empty slot", "slot": slot, "slots": dict(slots)}
    before = int(entry.get("count", 0))
    if before < amount:
        return {"ok": False, "reason": "count below amount", "slot": slot,
                "slots": dict(slots), "count_before": before}
    after = before - amount
    updated = {key: dict(value) for key, value in slots.items()}
    if after == 0:
        del updated[slot]
        slot_entry = None
    else:
        updated[slot]["count"] = after
        updated[slot]["value8"] = after << 16
        slot_entry = updated[slot]
    return {"ok": True, "slot": slot, "slots": updated, "removed": after == 0,
            "count_before": before, "count_after": after, "entry": slot_entry}


def move_item(slots: dict, src: int, dst: int, stack: int | None = None) -> dict:
    """Relocate one entry inside a lab container map (click-to-move semantics).

    Mirrors what the client does when the player clicks a slot and then another
    one (C2S 0x51 container/cmd 3 for the bag, 4 for the Spesial wrapper):
    the destination is empty -> the entry moves; it holds the same identity and
    the item is stackable (``stack`` > 1) -> merge up to that limit; it holds a
    different item -> swap. Everything else is rejected with a reason instead of
    guessed, so the caller can log it and still answer the lab's own state.
    Pure over the {slot: entry} map: returns a new map, never mutates the input.
    """
    if src == dst:
        return {"ok": False, "reason": "same slot", "slots": dict(slots)}
    entry = slots.get(src)
    if entry is None:
        return {"ok": False, "reason": "empty source", "slots": dict(slots)}
    if src not in range(BAG_ITEM_SLOTS) or dst not in range(BAG_ITEM_SLOTS):
        return {"ok": False, "reason": "slot outside the container", "slots": dict(slots)}
    updated = {key: dict(value) for key, value in slots.items()}
    target = updated.get(dst)
    if target is None:
        del updated[src]
        updated[dst] = dict(entry)
        return {"ok": True, "rule": "moved", "slots": updated, "entry": updated[dst]}
    same = (target.get("type"), target.get("content")) \
        == (entry.get("type"), entry.get("content"))
    if not same or stack is None or stack < 2:
        # Different identity, or the catalog cannot prove stackability: the
        # client's own rule for that case is a straight swap.
        updated[src], updated[dst] = dict(target), dict(entry)
        return {"ok": True, "rule": "swapped", "slots": updated, "entry": updated[dst]}
    room = stack - int(target.get("count", 0))
    if room <= 0:
        return {"ok": False, "reason": "destination stack full", "slots": dict(slots)}
    moved = min(int(entry.get("count", 1)), room)
    count = int(target.get("count", 0)) + moved
    updated[dst] = {**target, "count": count, "value8": count << 16}
    if moved >= int(entry.get("count", 1)):
        del updated[src]
        source_entry = None
    else:
        left = int(entry.get("count", 1)) - moved
        updated[src] = {**entry, "count": left, "value8": left << 16}
        source_entry = updated[src]
    return {"ok": True, "rule": "merged", "slots": updated, "entry": updated[dst],
            "moved": moved, "source_entry": source_entry}


class InventoryService:
    """Bag/cash placement operations over the facade containers.

Containers stay owned by QashShop; every method reads them via
``self._shop`` per call so shop-side rebinding during
copy-then-commit flows is always seen fresh.
    """

    def __init__(self, shop):
        self._shop = shop

    def next_slot(self) -> int | None:
        for slot in range(BAG_ITEM_SLOTS):
            if slot not in self._shop.slots:
                return slot
        return None

    def next_cash_slot(self) -> int | None:
        """First free slot of the Spesial container itself (125 entries)."""
        for slot in range(CASH_ITEM_SLOTS):
            if slot not in self._shop.cash_slots:
                return slot
        return None

    def _classify_entry(self, entry: dict) -> tuple[bool, str]:
        """Route one item identity through the client's IsCashItem rule.

        Uses the live-catalog classifier when the server has one; a test/stub
        without it falls back to the bag (the client routes CASH_ rows to the
        cash wrapper through its own table byte, and the real server always
        passes ShopCatalog.classify).
        """
        if self._shop.classify is None:
            return False, "no-classifier"
        container, rule = self._shop.classify(entry["type"], entry["content"], None, False)
        return container == CASH, rule

    def _place_item(self, slots: dict, item: dict, cash_item: bool,
                    stack: int = 1) -> dict:
        """Place an item into one container map (the AddItem merge rule).

        Returns a new ``{"ok", "slot", "merged", "slots"}``; the caller commits
        the map only after its reply was built, so a failed build leaves the lab
        state untouched. The map is the item's only container: cash items never
        get a same-index bag copy.
        """
        label = "cash full" if cash_item else "bag full"
        capacity = CASH_ITEM_SLOTS if cash_item else BAG_ITEM_SLOTS
        if stack > 1:
            for existing in sorted(slots):
                entry = slots[existing]
                if (entry["type"], entry["content"]) == (item["type"], item["content"]):
                    merged_count = int(entry.get("count", 0)) + int(item.get("count", 1))
                    slots[existing] = {**entry, "count": merged_count,
                                       "value8": merged_count << 16}
                    return {"ok": True, "slot": existing, "merged": True,
                            "slots": slots}
        slot = next((index for index in range(capacity) if index not in slots), None)
        if slot is None:
            return {"ok": False, "reason": label}
        count = int(item.get("count", 1))
        slots[slot] = {"type": item["type"], "content": item["content"], "count": count,
                       "value8": count << 16, "unique": 0, "payload": 0}
        return {"ok": True, "slot": slot, "merged": False, "slots": slots}

    def grant_item(self, item: dict, cash_item: bool, stack: int = 1) -> dict:
        """Place a granted item in its single container, the way AddItem does.

        Stackable identities (item-table max stack > 1) merge into the existing
        stack like 0x4f45d7 does; everything else takes the next free slot of
        that container. Returns {"ok": False, "reason": ...} when it is full.
        """
        source = self._shop.cash_slots if cash_item else self._shop.slots
        placement = self._place_item({slot: dict(entry) for slot, entry in source.items()},
                                     item, cash_item, stack)
        if placement["ok"]:
            if cash_item:
                self._shop.cash_slots = placement["slots"]
            else:
                self._shop.slots = placement["slots"]
        return {"ok": placement["ok"], "slot": placement.get("slot"),
                "merged": placement.get("merged"), "reason": placement.get("reason")}
