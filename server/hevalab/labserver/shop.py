"""Shop/economy domain: catalog, bag helpers, lab shop state, open_shop (moved verbatim)."""

from __future__ import annotations

import json
import random
import struct
import threading
import time
from pathlib import Path

from .common.item_container import BAG, CASH, ItemContainers

from .constants import (
    BAG_ITEM_SLOTS, BAG_PAGE_HEADERS, BAG_PAGE_HEADER_VALUE8,
    BAG_PAGE_ITEM_FAMILY, BAG_PAGE_SLOTS_COLUMN, BAG_SYNC_SUBTYPE,
    CASH_ITEM_SLOTS, CASH_PREFIX_BYTES, CASH_SUBTYPE,
    CLONE_CAST_COOLDOWN_SECONDS, CLONE_CONTAINER_STORAGE, CLONE_CONTAINER_WORN,
    CLONE_EQUIP_CMD, CLONE_MODE_AUTO, CLONE_MODE_DEFAULT, CLONE_MODE_PASSIVE,
    CLONE_MODE_RETURN, CLONE_MODE_STANDBY, CLONE_SLOT_BY_ITEMTYPE,
    CLONE_STATE_KIND, CLONE_UNEQUIP_CMD, CLONE_WORLD_ID, CONTAINER_NAMES,
    COSTUME_PART_BITS, DEFAULT_COSTUME_PART_BIT, DELIVERIES,
    DROP_OPERATION_ARG4, DROP_OPERATION_CMD, EMPTY_BAG_PAGE, FALLBACK_ITEM,
    GAMBLE_COUNT_COLUMN, GAMBLE_END_COLUMN, GAMBLE_ID_COLUMN,
    GAMBLE_REWARD_COLUMN, GAMBLE_START_COLUMN, GAMBLE_TABLE,
    GAMBLE_WEIGHT_COLUMN, GROUND_DROP_OPERATION_CMD, GROUND_ITEM_FIRST_ID,
    GROUND_ITEM_FLAG, GROUND_ITEM_OWNER_ID, HOTBAR_OPERATIONS,
    ITEM_ENTRY_BYTES, ITEMETC_EFFECT_COLUMN, ITEMETC_ITEM_ID_COLUMN,
    ITEMETC_TYPE_COLUMN, ITEMETC_WARP_ZONE_COLUMN, ITEM_PACKET_BODY_BYTES,
    ITEM_PACKET_OPCODE, ITEM_PACKET_SUBTYPE_ACQUIRED, ITEM_TABLES,
    LAB_PLAYER_WORLD_ID, LAB_MAX_GOLD, LOOT_RADIUS_UNITS, MALL_LIST_SUBTYPE,
    MONEY_SYNC_BODY_BYTES, MONEY_SYNC_OPCODE, MONEY_SYNC_PREFIX,
    MOVE_OPERATIONS, OPERATION_USE_CMDS, PET_NAME_MARKERS, QUICK_SLOTS_PATH,
    ROOT, STORAGE_SUBTYPE, STORE_NAME_COLUMN, STORE_PRICE_COLUMN, STORE_TABLE,
    TABLES, USE_BURST_WINDOW_SECONDS, USE_CONTAINER_BAG, USE_CONTAINER_CASH,
    WARP_ITEM_TYPE, WEAR_OPERATIONS,
)
from .fixture_data import load_quick_slots
from .proto import (
    parse_clone_order_frame, parse_loot_frame, parse_operation_frame,
    parse_position_frame, parse_purchase_frame, parse_use_frame,
    unpack_position,
)
from .session import log
from .tables import decode_item_entry, read_xtb
from .worker import PurchaseReplyWorker

def costume_part_bit(name: str | None) -> int:
    """Appearance mask bit for a costume item name (fallback: helmet bit)."""
    upper = (name or "").upper()
    for marker, bit in COSTUME_PART_BITS:
        if marker in upper:
            return bit
    return DEFAULT_COSTUME_PART_BIT

def slot_entries(slots: dict) -> list:
    """Slot-tagged entries for the Node builders (explicit slot, dense order)."""
    return [{**entry, "slot": slot} for slot, entry in sorted(slots.items())]


def make_clone_entry(content: int, seq: int = 1, level: int = 1) -> dict:
    """A fresh clone instance entry (type 5) in the capture's wire shape.

    Live clone keys pack a unique id above the type/content bits:
    base 0x01fdffc000000000 | seq<<20 | content<<6 | 5 (verified against
    the storage entries of capture sesi 2026-10-25). The +8
    dword (grade) stays 0 for a fresh grant and the +12 dword carries
    the level-group value the live storage entries show.
    """
    key = 0x01fdffc000000000 | (int(seq) << 20) | (int(content) << 6) | 5
    return {"type": 5, "content": int(content), "count": 1, "value8": 0,
            "unique": 0, "payload": int(level),
            "keyHex": key.to_bytes(8, "little").hex()}


def roll_gamble(block: dict, rng) -> tuple:
    """Pick one reward row of a gamble block uniformly over its weight total.

    Returns ``(roll, reward)`` with the 0-based roll inside
    ``block["weight_total"]``; checked blocks total exactly 100000, matching
    the table's 구간확률값(최대10만) column. ``rng`` is any object exposing
    ``randrange`` (tests pass a seeded ``random.Random``).
    """
    total = block["weight_total"]
    roll = rng.randrange(total)
    position = 0
    for reward in block["rewards"]:
        position += reward["weight"]
        if roll < position:
            return roll, reward
    return roll, block["rewards"][-1]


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


def initial_shopping_state(steps: list[dict]) -> dict:
    """Seed the lab shop from the fixture's own cash push and storage blobs.

    The transcript already tells the client its balance (0x01 subtype 0xf0 type
    1) and its containers (0x16 subtype 3 = bag, subtype 4 = cash), so the
    server keeps answering from the same numbers instead of a second, hidden
    source of truth. Native 0x54 subtype-5 AddItem frames are collected too and
    routed later by the same IsCashItem classification the client uses; the
    entry lands in exactly one lab map at the frame's slot.
    """
    state = {"cash": 0, "cash_known": False, "gold": 0, "headers": [], "slots": {},
             "cash_slots": {}, "additems": [], "spawn_body": None, "mall_ready": False,
             "hp": 0, "mp": 0, "max_hp": 0, "max_mp": 0, "sync_body": None,
             "ready_body": None, "cash_body": None}
    for step in steps:
        for frame_hex in step.get("response_logical_frames", []):
            try:
                frame = bytes.fromhex(frame_hex)
            except ValueError:
                continue
            if len(frame) < 7:
                continue
            proto = int.from_bytes(frame[2:4], "little")
            body = frame[6:]
            if proto == 0x15 and state["spawn_body"] is None:
                # The world-entry char-info frame; the appearance update (0x10)
                # clones it and only patches body[4] so every other field stays
                # idempotent (see QashShop.answer_equip).
                state["spawn_body"] = body.hex()
            if proto == 0x23 and len(body) >= 10:
                # The ready frame carries the character's hit points (hp u32 at
                # body+2, mp u32 at body+6). The lab uses them as the living
                # pool: a potion has to know the current HP to decide whether
                # it can heal, and the reply has to tell the client the new
                # value (the bar copy of the count is server state as well).
                state["hp"] = int.from_bytes(body[2:6], "little")
                state["mp"] = int.from_bytes(body[6:10], "little")
                state["max_hp"] = state["hp"]
                state["max_mp"] = state["mp"]
                if state["ready_body"] is None:
                    # Keep the logical body so the GM console can re-encode the
                    # ready frame with new HP/MP (the offsets above).
                    state["ready_body"] = body.hex()
            if proto == 0x01 and len(body) >= 7 and body[0] == 0xF0 and body[1] == 1:
                state["cash"] = int.from_bytes(body[3:7], "little")
                state["cash_known"] = True
                # Keep the latest carrier so the GM console can re-push cash.
                state["cash_body"] = body.hex()
            elif proto == 0x16 and len(body) >= CASH_PREFIX_BYTES + CASH_ITEM_SLOTS * ITEM_ENTRY_BYTES \
                    and body[0] == CASH_SUBTYPE:
                state["cash_slots"] = {}
                for slot in range(CASH_ITEM_SLOTS):
                    entry = decode_item_entry(body[CASH_PREFIX_BYTES + slot * ITEM_ENTRY_BYTES:
                                                   CASH_PREFIX_BYTES + (slot + 1) * ITEM_ENTRY_BYTES])
                    if entry["type"] or entry["content"] or entry["count"]:
                        state["cash_slots"][slot] = entry
            elif (proto == 0x16 and len(body) >= 9 + 130 * ITEM_ENTRY_BYTES
                    and body[0] == STORAGE_SUBTYPE):
                state["gold"] = int.from_bytes(body[1:9], "little")
                state["headers"] = []
                for index in range(BAG_PAGE_HEADERS):
                    entry = decode_item_entry(body[9 + index * ITEM_ENTRY_BYTES:
                                                  9 + (index + 1) * ITEM_ENTRY_BYTES])
                    if entry["type"] or entry["content"] or entry["count"]:
                        state["headers"].append(entry)
                state["slots"] = {}
                for slot in range(BAG_ITEM_SLOTS):
                    index = BAG_PAGE_HEADERS + slot
                    entry = decode_item_entry(body[9 + index * ITEM_ENTRY_BYTES:
                                                  9 + (index + 1) * ITEM_ENTRY_BYTES])
                    if entry["type"] or entry["content"] or entry["count"]:
                        state["slots"][slot] = entry
            elif proto == 0x16 and body[0] == MALL_LIST_SUBTYPE:
                # 0x16 subtype 0xe2 initializes the pending mall-item lists the
                # subtype-0 sync validates (AItem.cpp:840 assert) -- only a
                # session whose fixture sent it may receive later syncs.
                state["mall_ready"] = True
            elif proto == 0x16 and body[0] == BAG_SYNC_SUBTYPE and state["sync_body"] is None:
                # The subtype-0 sync is the frame that makes the client redraw
                # the action bar (0x4b904e); a reply that changed the bar keeps
                # the same body so the redraw stays consistent.
                state["sync_body"] = body.hex()
            elif (proto == ITEM_PACKET_OPCODE and len(body) >= ITEM_PACKET_BODY_BYTES
                    and body[2] == ITEM_PACKET_SUBTYPE_ACQUIRED):
                state["additems"].append({
                    "slot": int.from_bytes(body[3:5], "little"),
                    "entry": decode_item_entry(body[5:5 + ITEM_ENTRY_BYTES])})
    return state


class ShopCatalog:
    """Resolve a cash_store_id row to its item identity + container/stack metadata.

    ``cash`` marks items the client routes to the container-4 wrapper (Spesial):
    the live client reads the per-row IsCashItem byte at row+0x16 (0x4f7546).
    ``ItemContainers`` reproduces that flag from the live table dump
    (qeon/catalog/item-catalog.json) with the heva_itemetc item-type column as
    the offline fallback, and ``container_rule`` records which rule fired.
    ``stack`` is the table's max-stack column when present (1 for equipment),
    used to reproduce AddItem's stack merge on repeat purchases.
    """

    STACK_COLUMNS = ("중첩 갯수", "Max Stack")

    def __init__(self, tables_dir: Path = TABLES):
        self.tables_dir = tables_dir
        self._store = None
        self._items = None
        self._gamble = None
        self._names: dict | None = None
        self._by_name: dict | None = None
        self._blocks: dict = {}
        self.containers = ItemContainers()
        self._itemetc_attached = False

    def _store_table(self) -> dict:
        if self._store is None:
            table = read_xtb(self.tables_dir / STORE_TABLE)
            columns = table["columns"]
            table["name_index"] = columns.index(STORE_NAME_COLUMN) if STORE_NAME_COLUMN in columns else 2
            table["price_index"] = columns.index(STORE_PRICE_COLUMN) if STORE_PRICE_COLUMN in columns else 7
            self._store = table
        return self._store

    def _item_table(self, name: str) -> dict:
        if self._items is None:
            self._items = {}
        if name not in self._items:
            self._items[name] = read_xtb(self.tables_dir / name)
        return self._items[name]

    def _ensure_itemetc_types(self) -> None:
        """Attach heva_itemetc ``아이템타입`` per content index (offline rule)."""
        if self._itemetc_attached:
            return
        self._itemetc_attached = True
        try:
            table = self._item_table("heva_itemetc.xtb")
        except (OSError, ValueError, struct.error):
            return
        if ITEMETC_TYPE_COLUMN not in table["columns"]:
            return
        index = table["columns"].index(ITEMETC_TYPE_COLUMN)
        types = {}
        for content, entry in enumerate(table["rows"]):
            if index < len(entry) and entry[index]:
                try:
                    types[content] = int(entry[index])
                except ValueError:
                    continue
        self.containers.attach_itemetc_types(types)

    def classify(self, item_type: int, content: int, name: str | None,
                 from_store: bool = False) -> tuple[str, str]:
        """Umum/Spesial classification for one item identity (rule included)."""
        self._ensure_itemetc_types()
        return self.containers.classify(item_type, content, name, from_store)

    def bag_page_slots(self, item_type: int, content: int) -> int | None:
        """Page capacity when the identity is a bag-page item, else None.

        ``heva_itemetc.xtb`` marks the family with 아이템타입 521/1521 and fills
        가방 슬롯 갯수 for exactly those 11 rows (bg_ShabbyBag/bg_SmallBag/
        bg_StarBag/bg_StarBag15, CASH_Bag1..3, bg_EventTw01_Bag1..4), so the
        identity is checked against both columns instead of item names.
        """
        if item_type != 4:
            return None
        try:
            table = self._item_table("heva_itemetc.xtb")
        except (OSError, ValueError, struct.error):
            return None
        columns = table["columns"]
        if ITEMETC_TYPE_COLUMN not in columns or BAG_PAGE_SLOTS_COLUMN not in columns:
            return None
        if not 0 <= content < len(table["rows"]):
            return None
        row = table["rows"][content]
        type_index = columns.index(ITEMETC_TYPE_COLUMN)
        slots_index = columns.index(BAG_PAGE_SLOTS_COLUMN)
        if type_index >= len(row) or slots_index >= len(row):
            return None
        try:
            family = int(row[type_index]) % 1000
            slots = int(row[slots_index])
        except ValueError:
            return None
        if family != BAG_PAGE_ITEM_FAMILY or slots < 1:
            return None
        return slots

    def warp_item(self, item_type: int, content: int) -> dict | None:
        """Destination of a warp item (heva_itemetc 아이템타입 514), else None.

        The return-scroll family names its target zone in 워프할 존 ID. The Qeon
        tutorial skip row is content 92 ``tp_Chico_Beach03`` -> zone
        ``Chico_Beach03``; the live capture answered that exact use with a mapId
        4 entry (see ``WARP_ITEM_TYPE``). Rows without a zone (e.g. the dynamic
        ``tp_Return``) simply return None, and the KR ``tp_T_Chico`` row is never
        granted by this client's init set.
        """
        if item_type != 4:
            return None
        try:
            table = self._item_table("heva_itemetc.xtb")
        except (OSError, ValueError, struct.error):
            return None
        columns = table["columns"]
        if ITEMETC_TYPE_COLUMN not in columns or ITEMETC_WARP_ZONE_COLUMN not in columns:
            return None
        if not 0 <= content < len(table["rows"]):
            return None
        row = table["rows"][content]

        def cell(name: str) -> str:
            if name not in columns:
                return ""
            index = columns.index(name)
            return row[index] if index < len(row) else ""

        try:
            family = int(cell(ITEMETC_TYPE_COLUMN))
        except ValueError:
            return None
        zone = cell(ITEMETC_WARP_ZONE_COLUMN).strip()
        if family != WARP_ITEM_TYPE or not zone:
            return None
        return {"zone": zone, "itemId": cell(ITEMETC_ITEM_ID_COLUMN).strip(),
                "effect": cell(ITEMETC_EFFECT_COLUMN).strip()}

    def find_item_by_name(self, name: str):
        """(item_type, content) of the first ITEM_TABLES row named `name`.

        The lookup order is the client's own category order (0..5), the same
        order ``resolve`` uses; the index is built once per catalog.
        """
        if not name:
            return None
        if self._by_name is None:
            self._build_name_index()
        found = self._by_name.get(name)
        if found is None and getattr(self, "_by_name_errors", 0):
            # A table failed during the one-time build (a wrong QEON_TABLES
            # directory is the usual cause) and the partial index would
            # otherwise poison every later miss for the whole session.
            # Rebuild once; _item_table only caches successes, so the
            # failed tables get a fresh read attempt.
            self._by_name = None
            self._build_name_index()
            found = self._by_name.get(name)
        return found

    def _build_name_index(self) -> None:
        index: dict = {}
        errors = 0
        for item_type, table_name in ITEM_TABLES:
            try:
                table = self._item_table(table_name)
            except (OSError, ValueError, struct.error):
                errors += 1
                continue
            for content, entry in enumerate(table["rows"]):
                if entry and entry[0] and entry[0] not in index:
                    index[entry[0]] = (item_type, content)
        self._by_name_errors = errors
        self._by_name = index

    def _gamble_table(self) -> dict:
        if self._gamble is None:
            self._gamble = read_xtb(self.tables_dir / GAMBLE_TABLE)
        return self._gamble

    def gamble_block(self, item_type: int, content: int) -> dict | None:
        """Reward block of a random-box identity, else None.

        ``heva_itemetc`` 겜블ID시작/겜블ID끝 name an *inclusive* row range of
        ``heva_gamble_id.xtb`` (checked blocks sum to exactly 100000: excluding
        the *_End row leaves RandomBox_Hair at 99200 of 100000). Each reward row
        carries 결과 아이템 ID (an item name), 결과갯수 and its 구간확률값 weight.
        """
        if item_type != 4:
            return None
        try:
            table = self._item_table("heva_itemetc.xtb")
            columns = table["columns"]
            start_index = columns.index(GAMBLE_START_COLUMN)
            end_index = columns.index(GAMBLE_END_COLUMN)
            if not 0 <= content < len(table["rows"]):
                return None
            row = table["rows"][content]
            start = row[start_index].strip()
            end = row[end_index].strip() or start
        except (OSError, ValueError, struct.error, IndexError):
            return None
        if not start:
            return None
        key = (start, end)
        if key not in self._blocks:
            self._blocks[key] = self._read_gamble_block(start, end)
        return self._blocks[key]

    def _read_gamble_block(self, start: str, end: str) -> dict | None:
        try:
            table = self._gamble_table()
            columns = table["columns"]
            id_index = columns.index(GAMBLE_ID_COLUMN)
            reward_index = columns.index(GAMBLE_REWARD_COLUMN)
            count_index = columns.index(GAMBLE_COUNT_COLUMN)
            weight_index = columns.index(GAMBLE_WEIGHT_COLUMN)
        except (OSError, ValueError, struct.error):
            return None
        rows = table["rows"]
        first = next((index for index, row in enumerate(rows) if row[id_index] == start), None)
        stop = next((index for index, row in enumerate(rows) if row[id_index] == end), None)
        if first is None or stop is None or stop < first:
            return None
        rewards = []
        for row in rows[first:stop + 1]:
            name = row[reward_index].strip()
            try:
                weight = int(row[weight_index])
                count = max(int(row[count_index] or 1), 1)
            except ValueError:
                continue
            if not name or weight < 1:
                continue
            rewards.append({"name": name, "count": count, "weight": weight})
        if not rewards:
            return None
        return {"start": start, "end": end, "rewards": rewards,
                "weight_total": sum(reward["weight"] for reward in rewards)}

    def item_name(self, item_type: int, content: int) -> str | None:
        """Best-effort item-table name for one identity (cached, None offline).

        Used to classify a use as equip instead of consume: costumes are the
        client's own type-3 category and pets are heva_itemetc *AUTOPET* rows.
        """
        if self._names is None:
            self._names = {}
        key = (item_type, content)
        if key not in self._names:
            name = None
            table_name = dict(ITEM_TABLES).get(item_type)
            if table_name is not None:
                try:
                    table = self._item_table(table_name)
                    if 0 <= content < len(table["rows"]):
                        row = table["rows"][content]
                        if row and row[0]:
                            name = row[0]
                except (OSError, ValueError, struct.error, IndexError):
                    name = None
            self._names[key] = name
        return self._names[key]

    def equip_info(self, item_type: int, content: int) -> dict:
        """Classify one identity as a costume/pet equip (else kind None).

        Costumes are the client's own table category (type 3); the S2C 0x50
        type-3 tail (0x4e294a) is the only costume-aware branch, and the worn
        mask lives on the character (char+0x63bc). Pets are *AUTOPET* itemetc
        rows: the client sends C2S 0x51 cmd 0x0e for them and the S2C 0x50 tail
        use-type 0x226 creates the pet object (0x47a3a5 -> 0x4fdbca).
        """
        name = self.item_name(item_type, content)
        if item_type == 3:
            return {"kind": "costume", "name": name, "part_bit": costume_part_bit(name)}
        if item_type == 4 and name and any(marker in name.upper()
                                           for marker in PET_NAME_MARKERS):
            return {"kind": "pet", "name": name, "part_bit": None}
        if item_type == 5:
            # Clone combat item (NATIVE-CLONE.md): worn slot comes from the
            # clone_list 아이템타입 (600 creature, 611 pendant, 612 ring,
            # 613 bead), the same map the client's required-type table uses.
            slot = self.clone_slot(content)
            if slot is not None:
                return {"kind": "clone", "name": name, "part_bit": None, "slot": slot}
        return {"kind": None, "name": name, "part_bit": None}

    def _clone_table(self):
        return self._item_table(dict(ITEM_TABLES)[5])

    def clone_row(self, content: int) -> dict | None:
        """One clone_list row as ints: itemtype, job, physical/magic attack."""
        try:
            table = self._clone_table()
        except (OSError, ValueError, struct.error):
            return None
        if not 0 <= content < len(table["rows"]):
            return None
        row = table["rows"][content]
        if not row or not row[0]:
            return None
        columns = table["columns"]
        def number(name, default=0):
            if name not in columns:
                return default
            value = row[columns.index(name)] if columns.index(name) < len(row) else ""
            try:
                return int(value)
            except (TypeError, ValueError):
                return default
        return {"name": row[0], "itemtype": number("아이템타입"),
                "job": number("직업번호"), "atk": number("물리공격력"),
                "matk": number("마법공격력"), "hp": number("최대HP")}

    def clone_slot(self, content: int) -> int | None:
        """Worn clone slot (0..3) for a clone_list row, else None."""
        row = self.clone_row(content)
        if row is None:
            return None
        return CLONE_SLOT_BY_ITEMTYPE.get(row["itemtype"])

    def clone_cast_info(self, content: int, rng) -> dict | None:
        """Pick one clone skill for a creature row (weighted by the tree).

        clone_skilltree.xtb keys six skills per clone job with a frequency
        column each; the pick is weighted by those frequencies. Skill ids
        are skill_list.xtb row indices (the wire uses the index, the tree
        names the skill). Returns {"skill_id", "skill", "atk"} or None.
        """
        row = self.clone_row(content)
        if row is None:
            return None
        try:
            tree = self._item_table("clone_skilltree.xtb")
            skills = self._item_table("skill_list.xtb")
        except (OSError, ValueError, struct.error):
            return None
        columns = tree["columns"]
        job_index = columns.index("직업번호") if "직업번호" in columns else None
        if job_index is None:
            return None
        weights = []
        for entry in tree["rows"]:
            if not entry or job_index >= len(entry) or entry[job_index] != str(row["job"]):
                continue
            for index in range(6):
                name_index = 4 + index * 2
                freq_index = name_index + 1
                if freq_index >= len(entry) or not entry[name_index]:
                    continue
                try:
                    weights.append((entry[name_index], max(0, int(entry[freq_index]))))
                except ValueError:
                    continue
            break
        if not weights:
            return None
        total = sum(weight for _name, weight in weights)
        if total <= 0:
            return None
        roll = rng.random() * total
        picked = weights[-1][0]
        acc = 0.0
        for name, weight in weights:
            acc += weight
            if roll < acc:
                picked = name
                break
        skill_ids = getattr(self, "_skill_ids", None)
        if skill_ids is None:
            skill_ids = {entry[0]: index for index, entry in enumerate(skills["rows"])
                         if entry}
            self._skill_ids = skill_ids
        skill_id = skill_ids.get(picked)
        if skill_id is None:
            return None
        return {"skill_id": skill_id, "skill": picked, "atk": row["atk"]}

    def stack_limit(self, item_type: int, content: int) -> int | None:
        """Max stack of one identity from the extracted item tables.

        Same column ``resolve()`` reads (중첩 갯수), but addressed by the table
        row index the lab uses as ``content`` -- needed by click-to-move merges,
        which have to respect the real stack cap instead of adding counts
        without bound. None when the table is unavailable or the row has no
        value, so the caller can fall back to a swap.
        """
        table_name = dict(ITEM_TABLES).get(item_type)
        if table_name is None:
            return None
        try:
            table = self._item_table(table_name)
        except (OSError, ValueError, struct.error):
            return None
        columns = table["columns"]
        stack_index = next((columns.index(column) for column in self.STACK_COLUMNS
                            if column in columns), None)
        if stack_index is None or not 0 <= content < len(table["rows"]):
            return None
        row = table["rows"][content]
        if not row or stack_index >= len(row) or not row[stack_index]:
            return None
        try:
            return max(int(row[stack_index]), 1)
        except ValueError:
            return None

    def resolve(self, row: int) -> dict:
        try:
            store = self._store_table()
        except (OSError, ValueError, struct.error) as error:
            return {"item": dict(FALLBACK_ITEM), "name": None, "table": None,
                    "fallback": True, "cash": False, "stack": 1,
                    "container": BAG, "container_rule": "unresolved",
                    "reason": f"{STORE_TABLE} unavailable: {error}"}
        if not 0 <= row < len(store["rows"]):
            return {"item": dict(FALLBACK_ITEM), "name": None, "table": None, "fallback": True,
                    "cash": False, "stack": 1,
                    "container": BAG, "container_rule": "unresolved",
                    "reason": f"row {row} outside {STORE_TABLE} ({len(store['rows'])} rows)"}
        name = store["rows"][row][store["name_index"]]
        price = store["rows"][row][store["price_index"]]
        if name:
            for item_type, table_name in ITEM_TABLES:
                try:
                    table = self._item_table(table_name)
                except (OSError, ValueError, struct.error):
                    continue
                columns = table["columns"]
                stack_index = next((columns.index(column) for column in self.STACK_COLUMNS
                                    if column in columns), None)
                for index, entry in enumerate(table["rows"]):
                    if entry and entry[0] == name:
                        stack = 1
                        if stack_index is not None and stack_index < len(entry) and entry[stack_index]:
                            try:
                                stack = max(int(entry[stack_index]), 1)
                            except ValueError:
                                stack = 1
                        container, container_rule = self.classify(item_type, index, name,
                                                                  from_store=True)
                        return {"item": {"type": item_type, "content": index, "count": 1},
                                "name": name, "table": table_name, "fallback": False,
                                "cash": container == CASH, "container": container,
                                "container_rule": container_rule, "stack": stack,
                                "store_price": price}
        container, container_rule = self.classify(-1, -1, name, from_store=bool(name))
        return {"item": dict(FALLBACK_ITEM), "name": name or None, "table": None, "fallback": True,
                "cash": container == CASH, "container": container,
                "container_rule": container_rule, "stack": 1,
                "reason": f"row {row} ({name or 'no name'}) not found in the extracted item tables",
                "store_price": price}


class QashShop:
    """Lab-side qash balance, bag and cash containers for generated replies."""

    def __init__(self, state: dict, resolve_item, build_reply, log_event, log_path: Path,
                 delivery: str = "additem", bag_page=None, clock=None, equip_info=None,
                 appearance_updates: bool = True, spawn_body: str | None = None,
                 gamble=None, resolve_name=None, classify=None, random_source=None,
                 stack_limit=None, warp_item=None, loot_radius=LOOT_RADIUS_UNITS,
                 map_state: dict | None = None, clone_info=None):
        if delivery not in DELIVERIES:
            raise ValueError(f"delivery must be one of {DELIVERIES}")
        self.cash = int(state["cash"])
        self.gold = int(state["gold"])
        # The character's living pool. The spawn frames carry the real values
        # (the live character: 9869 HP / 2677 MP), so a potion has to know the
        # current HP to decide whether it can heal and the reply has to carry
        # the new value (S2C 0x23). The dict is shared with the combat drivers
        # so a monster's counter hit and a potion use move the same number.
        self.vitals = {"hp": int(state.get("hp", 0)), "mp": int(state.get("mp", 0)),
                       "max_hp": int(state.get("max_hp", state.get("hp", 0))),
                       "max_mp": int(state.get("max_mp", state.get("mp", 0)))}
        # Identity of the character this shop state belongs to, bound by
        # Persistence on select. portal_state forwards it into generated
        # zone entries (warps/respawn), whose builder otherwise defaults
        # the spawn to characterId 1 / name "teste".
        self.character_id: int | None = None
        self.character_name: str | None = None
        # The subtype-0 sync body of the fixture: the frame that makes the
        # client redraw the action bar after the bar state changed.
        self.sync_body = state.get("sync_body")
        # The entry 0x23 body, kept for the GM console's HP/MP refresh.
        self.ready_body = state.get("ready_body")
        # The entry 0x01 body, kept for the GM console's cash push.
        self.cash_body = state.get("cash_body")
        # The action bar catalog: which bar entry mirrors which bag item and
        # what that item does (heal amount, HP or MP).
        self.quick_slots = load_quick_slots(QUICK_SLOTS_PATH)
        self.headers = [dict(header) for header in state["headers"]]
        self.slots = {slot: dict(entry) for slot, entry in state["slots"].items()}
        self.cash_slots = {slot: dict(entry) for slot, entry in state.get("cash_slots", {}).items()}
        # bag_page(type, content) -> page capacity for a bag page item (or None).
        # Only the real ShopCatalog supplies it; a stub keeps the plain use path.
        self.bag_page = bag_page
        # Random-box hooks from the same catalog: gamble(type, content) -> reward
        # block, resolve_name(name) -> (type, content), classify(...) -> container.
        self.gamble = gamble
        self.resolve_name = resolve_name
        self.classify = classify
        self.rng = random_source or random.Random()
        # stack_limit(type, content) -> max stack (None when unknown): click-to-
        # move merges stop at the real cap instead of adding counts without bound.
        self.stack_limit = stack_limit or (lambda item_type, content: None)
        # warp_item(type, content) -> {"zone", "itemId", "effect"} for the
        # return-scroll family (heva_itemetc 아이템타입 514); a successful use of
        # one appends the destination zone entry to the use reply.
        self.warp_item = warp_item or (lambda item_type, content: None)
        # Only a session whose fixture pushed the 0xe2 mall list may receive the
        # 0x16 subtype-0 bag sync later (AItem.cpp:840 assert otherwise).
        self.sync_ready = bool(state.get("mall_ready", False))
        # equip_info(type, content) -> {"kind": "costume"|"pet"|None, ...} keeps
        # costumes and pets in the container instead of consuming them.
        self.equip_info = equip_info or (lambda item_type, content: {"kind": None})
        self.appearance_updates = appearance_updates
        self.spawn_body = spawn_body or state.get("spawn_body")
        # Latest 8-byte packed position from C2S 0x4e; the fixture's own spawn
        # position is the fallback so a drop before the first report still has
        # a valid location. `position` stays hex because the Node builder takes
        # bytes.
        self.position = None
        if self.spawn_body and len(self.spawn_body) >= 96:
            try:
                self.position = bytes.fromhex(self.spawn_body)[40:48].hex()
            except ValueError:
                self.position = None
        # Shared session map: the entry 0x15 names it, and a warp item (shop)
        # or a [Potal] gate (warps.py) updates it. Persistence reads it at
        # snapshot so a position is never restored into a different map.
        self.map_state = map_state
        if map_state is not None and map_state.get("map_id") is None \
                and self.spawn_body and len(self.spawn_body) >= 40:
            try:
                map_state["map_id"] = int.from_bytes(
                    bytes.fromhex(self.spawn_body)[38:40], "little")
            except ValueError:
                pass
        self.next_ground_id = GROUND_ITEM_FIRST_ID
        self.appearance = 0
        self.worn: dict = {}
        # Clone combat state (NATIVE-CLONE.md): worn slots 0..3 in container
        # 11 and owned clones in container 0x0d, both {slot: entry}. The
        # creature in worn slot 0 is spawned into the zone with S2C 0x7a;
        # clone_spawned tracks whether the client holds that object.
        # clone_info(content, rng) -> {"skill_id", ...} is the catalog's
        # clone cast picker (only the real ShopCatalog supplies it).
        self.clone_info = clone_info
        self.clone_worn: dict = {}
        self.clone_storage: dict = {}
        self.clone_spawned = False
        self.clone_last_position: str | None = None
        self.clone_ready_at = 0.0
        self._clone_seq = 0
        # Stance bits from C2S 0x87 orders (1 passive, 2 return, 4 auto,
        # 8 standby); default passive so a fresh spawn follows and casts
        # like the live entry bundle shows.
        self.clone_mode = CLONE_MODE_DEFAULT
        # Burst guard for C2S 0x51: key -> (monotonic time, reply or None).
        # The clock is injectable so tests can move past the window.
        self.clock = clock or time.monotonic
        self.recent_uses: dict = {}
        # Fixture-carried AddItem frames (0x54 subtype 5): the client routes
        # each entry itself through IsCashItem, so the lab places it at the
        # frame's slot in exactly one map (cash -> cash_slots, else slots) and
        # skips a slot the blob already filled in that same container.
        self.additems = []
        for additem in state.get("additems", []):
            slot = additem["slot"]
            entry = {**additem["entry"]}
            cash_item, rule = self._classify_entry(entry)
            target = self.cash_slots if cash_item else self.slots
            if slot in target:
                continue
            target[slot] = dict(entry)
            self.additems.append({"slot": slot, "entry": entry,
                                  "container": CASH if cash_item else BAG,
                                  "container_rule": rule})
        self.delivery = delivery
        self.resolve_item = resolve_item
        self.build_reply = build_reply
        self.log_event = log_event
        self.purchase_log = log_path.open("x")
        self.use_log = log_path.with_name("uses.jsonl").open("x")
        # Click-to-move / hotbar operations are their own stream: they must be
        # auditable next to uses.jsonl to prove a move never consumed anything.
        self.move_log = log_path.with_name("moves.jsonl").open("x")
        # Drop-to-ground requests (0x51 cmd 0xff) and the resulting ground-item
        # spawn (S2C 0x44) are auditable on their own.
        self.drop_log = log_path.with_name("drops.jsonl").open("x")
        # Trash-bin deletes (0x51 cmd 5) and ground pickups (0x45 + 0x54) have
        # their own streams so a delete can never be confused with a drop.
        self.delete_log = log_path.with_name("deletes.jsonl").open("x")
        self.loot_log = log_path.with_name("loot.jsonl").open("x")
        # Ground items persist here until looted (see answer_loot): each
        # {"objectId", "position", "entry", "cash"}. The entry is the exact copy
        # the 0x44 spawn carried, so a loot can return the same identity.
        self.ground_items: list[dict] = []
        self.loot_radius = int(loot_radius)
        # S2C 0x51 money-sync ledger (buildMoneySync): the tutorial's gold
        # pickups. Live starts this ledger at 0 (its entry bundle carries the
        # same zeroed frame at t=1.273, and the tutorial fixture's sub3 wallet
        # is baked 0 to match -- the client's first inventory shows 0), then
        # each money bundle adds its count -- 4, 8, 12, 16 across the statue
        # loot. It boots from the seeded storage-block gold so the ledger and
        # the wallet never disagree about the starting number, and the 300 M
        # default stays for fixtures that bake it (economy zones).
        self.money_ledger = int(self.gold)
        # Fixture-seeded state, kept so apply_world(None) can return to it when
        # a character without a saved world (or the tutorial) is selected.
        self._default_world = {
            "gold": self.gold, "cash": self.cash,
            "headers": [dict(header) for header in self.headers],
            "slots": {slot: dict(entry) for slot, entry in self.slots.items()},
            "cash_slots": {slot: dict(entry) for slot, entry in self.cash_slots.items()},
            "money_ledger": self.money_ledger,
            "vitals": dict(self.vitals),
            "spawn_body": self.spawn_body,
            "sync_body": self.sync_body,
            "mall_ready": self.sync_ready,
            "clone_worn": {},
            "clone_storage": {},
        }

    def register_ground_item(self, object_id: int, position: str, item: dict,
                             money: bool = False) -> bool:
        """Put a tutorial/event-spawned ground item into the loot store.

        The tutorial kill drops its S2C 0x44 through the tutorial driver, but
        the pickup answer (answer_loot) only knows items in ``ground_items`` --
        run interactive-20261026-102300 t=26.1: the client picked the 0x44 loot
        up with C2S 0x54 c509 and got ``loot_rejected unknown ground item``
        because only the drop path appended there. The duplicate check keeps
        the drop path (self-assigned ids) and this path (fixed TUTORIAL ids)
        from shadowing each other.

        ``money`` marks a gold bundle (the tutorial statue loot): the entry's
        count is the gold amount and the pickup answers with the live gold
        sync instead of an inventory AddItem (sesi-referensi
        t=18.940: 0x45 + 0x51 28 B, wallet 4 -> 16).
        """
        for ground in self.ground_items:
            if ground["objectId"] == object_id:
                return False
        self.ground_items.append({"objectId": int(object_id),
                                  "position": str(position),
                                  "entry": dict(item), "cash": False,
                                  "money": bool(money)})
        return True

    def next_slot(self) -> int | None:
        for slot in range(BAG_ITEM_SLOTS):
            if slot not in self.slots:
                return slot
        return None

    def next_cash_slot(self) -> int | None:
        """First free slot of the Spesial container itself (125 entries)."""
        for slot in range(CASH_ITEM_SLOTS):
            if slot not in self.cash_slots:
                return slot
        return None

    def _classify_entry(self, entry: dict) -> tuple[bool, str]:
        """Route one item identity through the client's IsCashItem rule.

        Uses the live-catalog classifier when the server has one; a test/stub
        without it falls back to the bag (the client routes CASH_ rows to the
        cash wrapper through its own table byte, and the real server always
        passes ShopCatalog.classify).
        """
        if self.classify is None:
            return False, "no-classifier"
        container, rule = self.classify(entry["type"], entry["content"], None, False)
        return container == CASH, rule

    def record_drop(self, event: dict) -> None:
        self.drop_log.write(json.dumps(event) + "\n")
        self.drop_log.flush()
        self.log_event(event)

    def record(self, event: dict) -> None:
        self.purchase_log.write(json.dumps(event) + "\n")
        self.purchase_log.flush()
        self.log_event(event)

    def record_use(self, event: dict) -> None:
        self.use_log.write(json.dumps(event) + "\n")
        self.use_log.flush()
        self.log_event(event)

    def record_move(self, event: dict) -> None:
        self.move_log.write(json.dumps(event) + "\n")
        self.move_log.flush()
        self.log_event(event)

    def record_delete(self, event: dict) -> None:
        self.delete_log.write(json.dumps(event) + "\n")
        self.delete_log.flush()
        self.log_event(event)

    def record_loot(self, event: dict) -> None:
        self.loot_log.write(json.dumps(event) + "\n")
        self.loot_log.flush()
        self.log_event(event)

    @staticmethod
    def operation_extra(request: dict) -> dict:
        return {key: request[key] for key in ("opcode", "cmd", "arg4", "arg5")
                if key in request}

    def candidate_entry(self, container: int, slot: int):
        """The entry a 0x51 frame names, resolved in its own container only."""
        return (self.cash_slots if container == USE_CONTAINER_CASH else self.slots).get(slot)

    def answer(self, frame: dict) -> tuple[str, bytes] | None:
        position = parse_position_frame(frame.get("logicalHex", ""))
        if position is not None:
            previous = self.position
            self.position = position
            # Clone follow correction (NATIVE-CLONE.md section 5): live sends
            # only a handful of 0x47 syncs per session, so the lab answers a
            # position report with one only after the player has moved well
            # away from the clone's last synced spot. Body is the captured
            # 12 bytes [id u16][packed pos 8][u16]: the handler (0x4d9f1f)
            # unpacks the position at body+2 and reads the moving flag from
            # its heading bits, so there is no separator byte.
            if self.clone_spawned and previous and self.clone_last_position:
                before = unpack_position(self.clone_last_position)
                after = unpack_position(position)
                if before and after:
                    moved = max(abs(after[0] - before[0]), abs(after[1] - before[1]))
                    if moved > 800 and not (self.clone_mode & CLONE_MODE_STANDBY):
                        wire = self._clone_follow_wire(position)
                        if wire:
                            self.clone_last_position = position
                            return "clone-follow", wire
            return None
        request = parse_purchase_frame(frame.get("logicalHex", ""))
        if request is not None:
            return self.answer_purchase(request)
        loot = parse_loot_frame(frame.get("logicalHex", ""))
        if loot is not None:
            return self.answer_loot(loot)
        use = parse_use_frame(frame.get("logicalHex", ""))
        if use is not None:
            return self.answer_use(use)
        operation = parse_operation_frame(frame.get("logicalHex", ""))
        if operation is not None:
            # The C2S 0x51 (container, cmd) pair is what separates a move from a
            # use; only the ops listed in OPERATION_USE_CMDS may consume, and the
            # lab never falls back to the same-index bag copy here (a cash slot
            # frame names the container it acts on).
            return self.answer_operation(operation)
        order = parse_clone_order_frame(frame.get("logicalHex", ""))
        if order is not None:
            return self.answer_clone_order(order)
        return None

    def answer_operation(self, request: dict) -> tuple[str, bytes] | None:
        """Route a C2S 0x51 operation: delete, drop, move, hotbar, wear, or use.

        Mappings come from the primary dump (see the constant table above): the
        old lab answered every 0x51 as a use, which consumed items the user was
        only moving. Unknown (container, cmd) pairs are logged and left
        unanswered without touching the containers -- an unmapped op must never
        cost the player an item.
        """
        key = (request["container"], request["cmd"])
        extra = self.operation_extra(request)
        if request["cmd"] == DROP_OPERATION_CMD:
            return self.answer_delete(request, extra)
        if request["cmd"] == GROUND_DROP_OPERATION_CMD:
            return self.answer_drop(request, extra)
        if key in MOVE_OPERATIONS:
            return self.answer_move(request, extra)
        if key in HOTBAR_OPERATIONS:
            self.record_move({"kind": "hotbar", "container": request["container"],
                              "slot": request["slot"], "bag_unchanged": True,
                              **extra})
            return None
        if key in WEAR_OPERATIONS:
            return self.answer_wear(request, extra)
        if request["container"] == CLONE_CONTAINER_WORN and request["cmd"] == CLONE_UNEQUIP_CMD:
            return self.answer_clone_unequip(request, extra)
        if request["container"] == CLONE_CONTAINER_WORN and request["cmd"] == CLONE_EQUIP_CMD:
            return self.answer_clone_start(request, extra)
        if request["cmd"] == CLONE_EQUIP_CMD and request["container"] in (
                USE_CONTAINER_BAG, USE_CONTAINER_CASH):
            return self.answer_clone_equip(request, extra)
        if request["cmd"] in OPERATION_USE_CMDS:
            return self.answer_use(request)
        self.record_move({"kind": "operation_ignored", "container": request["container"],
                          "slot": request["slot"], "reason": "unmapped operation",
                          "bag_unchanged": True, **extra})
        return None

    def answer_wear(self, request: dict, extra: dict) -> tuple[str, bytes] | None:
        """Storage -> worn avatar move (0x51 container 4 cmd 1): keep the item.

        The client's own writer only sends this frame for costume rows after its
        table check (0x4f1105), so the equip path answers with the slot's current
        entry (item stays) plus the 0x10 appearance update. Anything the catalog
        cannot classify as an equip is logged and left alone instead of being
        consumed -- a wear move must never cost the player an item.
        """
        container, slot = request["container"], request["slot"]
        entry = self.candidate_entry(container, slot)
        if entry is not None:
            info = self.equip_info(entry["type"], entry["content"])
            if info.get("kind"):
                return self.answer_equip(request, entry, info, extra)
        self.record_move({"kind": "equip_rejected", "container": container, "slot": slot,
                          "reason": "no equip identity at the slot", **extra})
        return None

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
        reply = self.build_reply(
            {"kind": "encode",
             "frames": [{"proto": 0x47, "body_hex": body.hex()}]})
        return reply["wire"] if reply else None

    def _clone_stance_wire(self) -> bytes | None:
        """S2C 0x87 stance sync (kind 0x81): [0x81][stance][u16 0][u32 0].

        The client handler (0x4de858) stores the stance byte on the clone
        container object and refreshes the HUD state buttons from it.
        """
        body = (bytes([CLONE_STATE_KIND, self.clone_mode & 0xFF])
                + b"\x00\x00" + b"\x00\x00\x00\x00")
        reply = self.build_reply(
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
        if 0 not in self.clone_worn:
            self.record_move({"kind": "clone_order_ignored", "mode": mode,
                              "word": request["word"], "reason": "no creature worn"})
            return None
        if mode == CLONE_MODE_RETURN:
            if self.clone_mode == 0:
                self.clone_mode = CLONE_MODE_DEFAULT
            parts = []
            stance = self._clone_stance_wire()
            if stance:
                parts.append(stance)
            if self.position:
                follow = self._clone_follow_wire(self.position)
                if follow:
                    parts.append(follow)
                    self.clone_last_position = self.position
            self.record_move({"kind": "clone_order", "mode": mode,
                              "word": request["word"], "stance": self.clone_mode,
                              "action": "return"})
            return ("clone-order", b"".join(parts)) if parts else None
        if mode >= 0x10:
            self.record_move({"kind": "clone_order_ignored", "mode": mode,
                              "word": request["word"], "reason": "unhandled mode"})
            return None
        self.clone_mode = mode
        wire = self._clone_stance_wire()
        self.record_move({"kind": "clone_order", "mode": mode,
                          "word": request["word"], "stance": self.clone_mode})
        return ("clone-order", wire) if wire else None

    def _clone_spawn_wire(self) -> bytes | None:
        creature = self.clone_worn.get(0)
        if creature is None or not self.position:
            return None
        reply = self.build_reply({"kind": "clone-spawn",
                                  "cloneId": CLONE_WORLD_ID,
                                  "ownerId": LAB_PLAYER_WORLD_ID,
                                  "position": self.position,
                                  "entry": dict(creature)})
        return reply["wire"] if reply else None

    def _clone_reply(self, kind: str, records: list, spawn: bool = False,
                     despawn: bool = False):
        sync = self.build_reply({"kind": "container-sync", "records": records})
        if sync is None:
            return None
        parts = [sync["wire"]]
        if despawn and self.clone_spawned:
            gone = self.build_reply({"kind": "object-remove",
                                     "objectIds": [CLONE_WORLD_ID]})
            if gone:
                parts.append(gone["wire"])
                self.clone_spawned = False
        if spawn:
            spawned = self._clone_spawn_wire()
            if spawned:
                parts.append(spawned)
                self.clone_spawned = True
                self.clone_last_position = self.position
        return kind, b"".join(parts)

    def clone_entry_replies(self, position: str | None = None) -> list:
        """World-entry clone bundle: worn+storage sync and the 0x7a spawn.

        Sent right after the entry bag sync (live order, NATIVE-CLONE.md
        section 3). Returns [] when nothing is worn or stored. The spawn
        uses the entry position when given (a fresh zone entry), else the
        last reported player position.
        """
        records = [self._clone_record(CLONE_CONTAINER_WORN, slot, entry)
                   for slot, entry in sorted(self.clone_worn.items())]
        records += [self._clone_record(CLONE_CONTAINER_STORAGE, slot, entry)
                    for slot, entry in sorted(self.clone_storage.items())]
        if not records:
            return []
        replies = []
        sync = self.build_reply({"kind": "container-sync", "records": records})
        if sync is None:
            return []
        replies.append(("clone-sync", sync["wire"]))
        if 0 in self.clone_worn:
            # Live order in the entry bundle: syncs, then the S2C 0x87
            # stance frame, then the 0x7a spawn after the zone burst.
            stance = self._clone_stance_wire()
            if stance:
                replies.append(("clone-stance", stance))
        creature = self.clone_worn.get(0)
        spawn_position = position or self.position
        if creature is not None and spawn_position:
            saved = self.position
            self.position = spawn_position
            wire = self._clone_spawn_wire()
            self.position = saved
            if wire:
                replies.append(("clone-spawn", wire))
                self.clone_spawned = True
                self.clone_last_position = spawn_position
        return replies

    def _clone_reject(self, request: dict, extra: dict, reason: str) -> None:
        self.record_move({"kind": "clone_rejected", "container": request["container"],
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
        entry = self.candidate_entry(container, slot)
        info = self.equip_info(entry["type"], entry["content"]) if entry else None
        if dest is None:
            return self._clone_reject(request, extra, "invalid destination")
        if entry is None or not info or info.get("kind") != "clone":
            return self._clone_reject(request, extra, "no clone identity at the slot")
        if info.get("slot") != dest:
            return self._clone_reject(
                request, extra,
                f"clone type for slot {dest} required, got slot {info.get('slot')}")
        source = self.cash_slots if container == USE_CONTAINER_CASH else self.slots
        old = self.clone_worn.get(dest)
        moved = dict(entry)
        if old is None:
            source.pop(slot, None)
        else:
            source[slot] = dict(old)
        self.clone_worn[dest] = moved
        records = [self._clone_record(CLONE_CONTAINER_WORN, dest, moved),
                   self._clone_record(container, slot, old)]
        reply = self._clone_reply("clone-equip", records, spawn=dest == 0,
                                  despawn=dest == 0 and old is not None)
        self.record_move({"kind": "clone_equip", "container": container,
                          "slot": slot, "dest": dest,
                          "item": {"type": moved["type"], "content": moved["content"]},
                          "spawned": self.clone_spawned, **extra})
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
        entry = self.clone_worn.get(slot)
        if entry is None or not 0 <= slot <= 3:
            return self._clone_reject(request, extra, "nothing worn at the slot")
        old_bag = self.slots.get(bag_slot)
        if old_bag is not None:
            info = self.equip_info(old_bag["type"], old_bag["content"])
            if not info or info.get("kind") != "clone" or info.get("slot") != slot:
                return self._clone_reject(request, extra, "bag slot occupied")
        moved = dict(entry)
        self.clone_worn.pop(slot, None)
        if old_bag is not None:
            self.clone_worn[slot] = dict(old_bag)
        self.slots[bag_slot] = moved
        records = [self._clone_record(CLONE_CONTAINER_WORN, slot, old_bag),
                   self._clone_record(USE_CONTAINER_BAG, bag_slot, moved)]
        reply = self._clone_reply("clone-unequip", records,
                                  despawn=slot == 0 and self.clone_spawned)
        self.record_move({"kind": "clone_unequip", "slot": slot,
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
        entry = self.clone_storage.get(index)
        info = self.equip_info(entry["type"], entry["content"]) if entry else None
        if dest is None or entry is None or not info or info.get("kind") != "clone" \
                or info.get("slot") != dest:
            return self._clone_reject(request, extra, "no matching clone in storage")
        old = self.clone_worn.get(dest)
        moved = dict(entry)
        if old is None:
            self.clone_storage.pop(index, None)
        else:
            self.clone_storage[index] = dict(old)
        self.clone_worn[dest] = moved
        records = [self._clone_record(CLONE_CONTAINER_STORAGE, index, old),
                   self._clone_record(CLONE_CONTAINER_WORN, dest, moved)]
        reply = self._clone_reply("clone-start", records, spawn=dest == 0,
                                  despawn=dest == 0 and old is not None)
        self.record_move({"kind": "clone_start", "storage_slot": index,
                          "dest": dest,
                          "item": {"type": moved["type"], "content": moved["content"]},
                          "spawned": self.clone_spawned, **extra})
        return reply

    def clone_cast_info(self) -> dict | None:
        """Next clone cast for the combat drivers, or None when not ready.

        The creature in worn slot 0 casts on its own cooldown; the skill
        pick comes from the catalog's weighted skilltree roll. Combat
        drivers call this once per player swing and answer `0x63`+`0x68`
        +`0x66` with actor = the clone (the live shape).
        """
        creature = self.clone_worn.get(0)
        if creature is None or not self.clone_spawned or self.clone_info is None:
            return None
        if self.clone_mode & CLONE_MODE_STANDBY:
            return None
        if not (self.clone_mode & (CLONE_MODE_PASSIVE | CLONE_MODE_AUTO)):
            return None
        now = self.clock()
        if now < self.clone_ready_at:
            return None
        info = self.clone_info(creature["content"], self.rng)
        if info is None:
            return None
        self.clone_ready_at = now + CLONE_CAST_COOLDOWN_SECONDS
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
        identity = self.resolve_name(name) if self.resolve_name is not None else None
        if identity is None:
            return None
        info = self.equip_info(identity[0], identity[1])
        if not info or info.get("kind") != "clone":
            return None
        dest = info["slot"]
        self._clone_seq += 1
        entry = make_clone_entry(identity[1], seq=self._clone_seq)
        old = self.clone_worn.get(dest)
        self.clone_worn[dest] = entry
        records = [self._clone_record(CLONE_CONTAINER_WORN, dest, entry)]
        reply = self._clone_reply("console-clone-equip", records,
                                  spawn=dest == 0, despawn=dest == 0 and old is not None)
        self.record_move({"kind": "clone_equip_console", "via": "console",
                          "name": name, "dest": dest,
                          "item": {"type": entry["type"], "content": entry["content"]},
                          "spawned": self.clone_spawned})
        return reply

    def unequip_clone_console(self):
        """Console unequip of the worn creature into the first free bag slot."""
        entry = self.clone_worn.get(0)
        if entry is None:
            return None
        bag_slot = self.next_slot()
        if bag_slot is None:
            return None
        moved = dict(entry)
        self.clone_worn.pop(0, None)
        self.slots[bag_slot] = moved
        records = [self._clone_record(CLONE_CONTAINER_WORN, 0, None),
                   self._clone_record(USE_CONTAINER_BAG, bag_slot, moved)]
        reply = self._clone_reply("console-clone-unequip", records,
                                  despawn=self.clone_spawned)
        self.record_move({"kind": "clone_unequip_console", "via": "console",
                          "bag_slot": bag_slot,
                          "item": {"type": moved["type"], "content": moved["content"]}})
        return reply

    @staticmethod
    def burst_key(request: dict):
        """Dedupe key for the C2S 0x51 burst, None for plain 0x50 uses.

        One double-click on a bag page item produces several frames with the
        same container/cmd/slot/arg5 that differ only in arg4 (one per empty
        page, see 0x4a7e97); every frame means the same user action. The 0x50
        path is left alone: each of its frames is a separate double-click.
        """
        if "cmd" not in request:
            return None
        return (request["container"], request["cmd"], request["slot"], request.get("arg5", 0))

    def _replay_burst(self, key) -> tuple:
        """Return (reply, hit) for a repeated burst frame inside the window."""
        if key is None:
            return None, False
        cached = self.recent_uses.get(key)
        if cached is None:
            return None, False
        when, reply = cached
        if self.clock() - when > USE_BURST_WINDOW_SECONDS:
            del self.recent_uses[key]
            return None, False
        return reply, True

    def _remember_burst(self, key, reply) -> None:
        if key is None:
            return
        now = self.clock()
        self.recent_uses = {other: value for other, value in self.recent_uses.items()
                            if now - value[0] <= USE_BURST_WINDOW_SECONDS}
        self.recent_uses[key] = (now, reply)

    @staticmethod
    def _page_used(pages: list, index: int) -> bool:
        """A page exists once its header key (type/content) is non-zero."""
        if index >= len(pages):
            return False
        entry = pages[index]
        return bool(entry.get("type") or entry.get("content"))

    def answer_bag_page(self, request: dict, entry: dict, page_slots: int,
                        extra: dict) -> tuple | None:
        """Use of a bag page item: add its page header, consume it, push blobs.

        The requested page (arg4) wins while it is still empty; otherwise the
        first empty page is used (the client only sends empty pages, but a burst
        frame may arrive for a page a previous frame already filled). All five
        pages occupied -> reject without consuming, like a full bag.
        """
        container, slot = request["container"], request["slot"]
        pages = [dict(header) for header in self.headers]
        page = None
        if "cmd" in request and 0 <= request["arg4"] < BAG_PAGE_HEADERS \
                and not self._page_used(pages, request["arg4"]):
            page = request["arg4"]
        if page is None:
            page = next((index for index in range(BAG_PAGE_HEADERS)
                         if not self._page_used(pages, index)), None)
        if page is None:
            self.record_use({"kind": "use_rejected", "container": container, "slot": slot,
                             "reason": "bag full", **extra})
            return None
        cash_container = container == USE_CONTAINER_CASH
        own = self.cash_slots if cash_container else self.slots
        outcome = consume_bag_item(own, slot)
        if not outcome["ok"]:
            self.record_use({"kind": "use_rejected", "container": container, "slot": slot,
                             "reason": outcome["reason"], **extra})
            return None
        while len(pages) <= page:
            pages.append(dict(EMPTY_BAG_PAGE))
        pages[page] = {"type": entry["type"], "content": entry["content"], "count": 0,
                       "value8": BAG_PAGE_HEADER_VALUE8, "unique": 0, "payload": 0}
        if cash_container:
            cash_after, bag_after = outcome["slots"], self.slots
        else:
            cash_after, bag_after = self.cash_slots, outcome["slots"]
        options = {"kind": "use", "actorId": LAB_PLAYER_WORLD_ID, "container": container,
                   "slot": slot, "item": {"type": entry["type"], "content": entry["content"],
                                          "count": outcome["count_before"]},
                   "gold": self.gold, "entry": outcome["entry"], "headers": pages,
                   "items": slot_entries(bag_after), "sync": bool(self.sync_ready)}
        if cash_container:
            # A page header lives in the bag blob, so a cash bag-page use still
            # has to carry the updated bag state; no other bag slot is copied.
            options["cashItems"] = slot_entries(cash_after)
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record_use({"kind": "use_failed", "container": container, "slot": slot,
                             "error": str(error), **extra})
            return None
        self.cash_slots, self.slots, self.headers = cash_after, bag_after, pages
        event = {"kind": "bag_page", "container": container, "slot": slot,
                 "item": {"type": entry["type"], "content": entry["content"],
                          "count": outcome["count_before"]},
                 "page": page, "page_slots": page_slots,
                 "page_header": {"type": entry["type"], "content": entry["content"]},
                 "count_before": outcome["count_before"], "count_after": outcome["count_after"],
                 "removed": outcome["removed"], "headers": len(pages),
                 "reply_bytes": len(reply["wire"]), **extra}
        self.record_use(event)
        return "use", reply["wire"]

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
        source = self.cash_slots if cash_item else self.slots
        placement = self._place_item({slot: dict(entry) for slot, entry in source.items()},
                                     item, cash_item, stack)
        if placement["ok"]:
            if cash_item:
                self.cash_slots = placement["slots"]
            else:
                self.slots = placement["slots"]
        return {"ok": placement["ok"], "slot": placement.get("slot"),
                "merged": placement.get("merged"), "reason": placement.get("reason")}

    def answer_random_box(self, request: dict, entry: dict, block: dict,
                          extra: dict) -> tuple | None:
        """Use of a random box: consume it, roll the reward, grant it natively.

        The box identity comes from heva_itemetc 겜블ID시작/끝 (catalog
        gamble_block); one uniform roll over the block's 구간확률값 weights picks
        the reward row, whose 결과 아이템 ID names an item-table row. The reward
        is granted the way a purchase is (native 0x54 subtype-5 AddItem: the
        client routes it to the bag or the cash wrapper through its own
        IsCashItem byte and refreshes that window) and placed in that one lab
        slot map. A reward that does not resolve in the extracted tables is
        logged with ``reward_unresolved`` and simply not granted (the box is
        still consumed, like the native roll).
        """
        container, slot = request["container"], request["slot"]
        cash_container = container == USE_CONTAINER_CASH
        own = self.cash_slots if cash_container else self.slots
        outcome = consume_bag_item(own, slot)
        if not outcome["ok"]:
            self.record_use({"kind": "use_rejected", "container": container, "slot": slot,
                             "reason": outcome["reason"], **extra})
            return None
        cash_after = outcome["slots"] if cash_container else self.cash_slots
        bag_after = self.slots if cash_container else outcome["slots"]
        roll, reward_row = roll_gamble(block, self.rng)
        reward = {"name": reward_row["name"], "count": reward_row["count"],
                  "weight": reward_row["weight"]}
        granted = None
        reward_container = None
        if self.resolve_name is not None:
            identity = self.resolve_name(reward_row["name"])
            if identity is not None:
                item = {"type": identity[0], "content": identity[1],
                        "count": reward_row["count"]}
                reward_container, reward_rule = BAG, "unclassified"
                if self.classify is not None:
                    reward_container, reward_rule = self.classify(identity[0], identity[1],
                                                                  reward_row["name"], False)
                target = cash_after if reward_container == CASH else bag_after
                placement = self._place_item(target, item, reward_container == CASH, 1)
                if placement["ok"]:
                    if reward_container == CASH:
                        cash_after = placement["slots"]
                    else:
                        bag_after = placement["slots"]
                    granted = {**item, "slot": placement["slot"],
                               "merged": placement["merged"], "container": reward_container,
                               "container_rule": reward_rule}
                    reward.update({"type": item["type"], "content": item["content"],
                                   "slot": placement["slot"], "container": reward_container})
        options = {"kind": "use", "actorId": LAB_PLAYER_WORLD_ID, "container": container,
                   "slot": slot, "item": {"type": entry["type"], "content": entry["content"],
                                          "count": outcome["count_before"]},
                   "gold": self.gold, "entry": outcome["entry"]}
        if cash_container:
            options["cashItems"] = slot_entries(cash_after)
        else:
            options["items"] = slot_entries(bag_after)
        if self.headers:
            options["headers"] = self.headers
        if granted is not None:
            options["rewards"] = [granted]
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record_use({"kind": "use_failed", "container": container, "slot": slot,
                             "error": str(error), **extra})
            return None
        self.cash_slots, self.slots = cash_after, bag_after
        event = {"kind": "random_box", "container": container, "slot": slot,
                 "item": {"type": entry["type"], "content": entry["content"],
                          "count": outcome["count_before"]},
                 "box": block["start"], "roll": roll, "weight_total": block["weight_total"],
                 "reward": reward, "granted": granted is not None,
                 "count_before": outcome["count_before"], "count_after": outcome["count_after"],
                 "removed": outcome["removed"], "reply_bytes": len(reply["wire"]), **extra}
        if granted is None:
            event["reward_unresolved"] = True
        self.record_use(event)
        return "use", reply["wire"]

    def answer_use(self, request: dict) -> tuple[str, bytes] | None:
        """Answer a use-item request: consume 1 and push the effect + blobs.
        The reply's S2C 0x50 body follows the captured 31-byte layout and ends
        with the consumed slot's post-use entry (zeros when the stack emptied),
        which the client's container vcall (0x4f453e) copies into the container
        named by the frame; the 0x16 blob then keeps the lab copy in step.
        Container 4 (cash wrapper [char+0x283b], 0x16 subtype 4) is handled
        symmetrically. Each item lives in exactly one lab map, so a container-4
        request only ever reads/consumes the cash map and a container-3 request
        only the bag map; there is no same-index fallback. Empty and foreign
        slots answer nothing and are logged as use_rejected.

        The newer C2S 0x51 (cash-item operation, sender 0x4f0f76) is answered
        the same way: the user's double-click on a Spesial slot is a use from
        their point of view, and the lab has no other consumer for that request.
        One click emits a burst of frames that share (container, cmd, slot,
        arg5) and differ only in arg4, so the first frame acts and the rest of
        the burst inside USE_BURST_WINDOW_SECONDS replays that first reply
        without consuming again. When the catalog identifies the item as
        a bag-page item (heva_itemetc 521 family), the use instead adds that
        item's page header to the bag blob (answer_bag_page): the client derives
        the page capacity from the header itself. A random box (heva_itemetc
        겜블ID시작) rolls its reward block and answers the same effect + blobs
        plus native 0x54 subtype-5 AddItem frames for the reward
        (answer_random_box).
        """
        container, slot = request["container"], request["slot"]
        extra = {key: request[key] for key in ("opcode", "cmd", "arg4", "arg5")
                 if key in request}
        key = self.burst_key(request)
        cached, hit = self._replay_burst(key)
        if hit:
            self.record_use({"kind": "use_deduplicated", "container": container, "slot": slot,
                             "reply_bytes": len(cached[1]) if cached else 0, **extra})
            return cached
        # Costumes and pets are equips, not consumables: the reply echoes the
        # slot's *current* entry back into the container (so the item stays) and
        # a costume also appends the 0x10 char-info appearance update. This runs
        # before the bag-page path and the consume path for both 0x50/0x51.
        candidate = self.cash_slots.get(slot) if container == USE_CONTAINER_CASH \
            else self.slots.get(slot)
        if candidate is not None:
            info = self.equip_info(candidate["type"], candidate["content"])
            if info.get("kind"):
                answer = self.answer_equip(request, candidate, info, extra)
                self._remember_burst(key, answer)
                return answer
        if self.bag_page is not None:
            if candidate is not None:
                page_slots = self.bag_page(candidate["type"], candidate["content"])
                if page_slots is not None:
                    answer = self.answer_bag_page(request, candidate, page_slots, extra)
                    self._remember_burst(key, answer)
                    return answer
        if self.gamble is not None:
            if candidate is not None:
                block = self.gamble(candidate["type"], candidate["content"])
                if block is not None:
                    answer = self.answer_random_box(request, candidate, block, extra)
                    self._remember_burst(key, answer)
                    return answer
        source = self.cash_slots if container == USE_CONTAINER_CASH else self.slots
        entry = source.get(slot)
        if entry is None:
            self.record_use({"kind": "use_rejected", "container": container, "slot": slot,
                             "reason": "empty slot", **extra})
            return None
        # Qeon's original server applies a potion even when the pool it
        # restores is already full: the stack is consumed and the client caps
        # the (zero) heal at the current value. Do not copy the recorded server's
        # "HP is already full" refusal here -- that behaviour came from a
        # different build and made a full character unable to use the bar.
        effect = self.quick_slots["byBag"].get((entry["type"], entry["content"]))
        outcome = consume_bag_item(source, slot)
        if not outcome["ok"]:
            self.record_use({"kind": "use_rejected", "container": container, "slot": slot,
                             "reason": outcome["reason"], **extra})
            return None
        own_slots = outcome["slots"]
        options = {"kind": "use", "actorId": LAB_PLAYER_WORLD_ID, "container": container,
                   "slot": slot, "item": {"type": entry["type"], "content": entry["content"],
                                          "count": outcome["count_before"]},
                   "gold": self.gold, "entry": outcome["entry"]}
        if container == USE_CONTAINER_CASH:
            options["cashItems"] = slot_entries(own_slots)
        else:
            options["items"] = slot_entries(own_slots)
        if self.headers:
            options["headers"] = self.headers
        # The effect and the bar copy of the stack count are server state: the
        # client shows the new HP (S2C 0x23) and the new number on the bar
        # icon (0x16 subtype 0xe2 plus the subtype-0 sync that redraws it).
        self._apply_effect(effect)
        bar_counts = self._bar_counts(entry, outcome)
        if bar_counts:
            options["barCounts"] = bar_counts
        # The recorded server answers a potion use with the 0x50 effect frame only:
        # the client applies the heal from its own item table, so the lab keeps
        # its copy of the pool for the "already full" refusal and sends no hit
        # point frame of its own.
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            self.record_use({"kind": "use_failed", "container": container, "slot": slot,
                             "error": str(error), **extra})
            return None
        if container == USE_CONTAINER_CASH:
            self.cash_slots = own_slots
        else:
            self.slots = own_slots
        wire = reply["wire"]
        warp = self.warp_item(entry["type"], entry["content"])
        if warp is not None:
            wire = self.answer_warp_item(warp, entry, wire, extra)
        event = {"kind": "use", "container": container, "slot": slot, "item": options["item"],
                 "count_before": outcome["count_before"], "count_after": outcome["count_after"],
                 "removed": outcome["removed"], "reply_bytes": len(wire), **extra}
        self.record_use(event)
        self._remember_burst(key, ("use", wire))
        return "use", wire

    def _apply_effect(self, effect: dict | None) -> bool:
        """Apply the item's effect to the character's pool; True when it changed."""
        if not effect or not effect.get("heal"):
            return False
        heal = int(effect["heal"])
        if effect.get("effect") == "mp":
            if self.vitals["max_mp"]:
                self.vitals["mp"] = min(self.vitals["max_mp"], self.vitals["mp"] + heal)
            else:
                self.vitals["mp"] += heal
            return True
        if self.vitals["max_hp"]:
            self.vitals["hp"] = min(self.vitals["max_hp"], self.vitals["hp"] + heal)
        else:
            self.vitals["hp"] += heal
        return True

    def _bar_counts(self, entry: dict, outcome: dict) -> dict:
        """Stack counts for the bar entries the used item mirrors.

        The action bar keeps its own copy of every stack count, so a use has to
        push the new number for the bar entry that points at the item.
        """
        bar = self.quick_slots["byBag"].get((entry["type"], entry["content"]))
        if bar is None:
            return {}
        return {f"{bar['kind']}:{bar['index']}": outcome["count_after"]}

    def set_default_world(self, state: dict) -> None:
        """Replace the fixture-seeded fallback with another fixture's state.

        A default interactive session can enter characters from two
        recordings: the startup fixture (probe world for saved characters)
        and the tutorial (first entry of a character without a world).
        Selecting such a character calls ``apply_world(None)``, which must
        restore the tutorial wallet/bag/vitals, not the startup fixture's.
        ``state`` is an ``initial_shopping_state`` result.
        """
        self._default_world = {
            "gold": int(state.get("gold", 0)), "cash": int(state.get("cash", 0)),
            "headers": [dict(header) for header in state.get("headers", [])],
            "slots": {int(slot): dict(entry)
                      for slot, entry in state.get("slots", {}).items()},
            "cash_slots": {int(slot): dict(entry)
                           for slot, entry in state.get("cash_slots", {}).items()},
            "money_ledger": int(state.get("gold", 0)),
            "vitals": {"hp": int(state.get("hp", 0)), "mp": int(state.get("mp", 0)),
                       "max_hp": int(state.get("max_hp", state.get("hp", 0))),
                       "max_mp": int(state.get("max_mp", state.get("mp", 0)))},
            "spawn_body": state.get("spawn_body"),
            "sync_body": state.get("sync_body"),
            "mall_ready": bool(state.get("mall_ready", False)),
        }

    def ready_reply(self, hp: int | None = None, mp: int | None = None) -> bytes | None:
        """Re-encode the entry 0x23 ready frame with new HP/MP (GM console).

        The client reads hp u32 at body+2 and mp u32 at body+6, the same offsets
        ``initial_shopping_state`` seeds the living pool from. The layout is
        proven; refreshing the HUD mid-session by re-sending 0x23 is a
        hypothesis borrowed from the Heva Reborn build, not yet proven on Qeon.
        """
        if not self.ready_body:
            return None
        body = bytearray.fromhex(self.ready_body)
        if len(body) < 10:
            return None
        if hp is not None:
            body[2:6] = int(hp).to_bytes(4, "little")
        if mp is not None:
            body[6:10] = int(mp).to_bytes(4, "little")
        reply = self.build_reply({"kind": "encode",
                                  "frames": [{"proto": 0x23, "body_hex": body.hex()}]})
        return bytes.fromhex(reply["response_hex"])

    def set_cash(self, value: int) -> bytes | None:
        """Set the qash wallet and re-push its 0x01 carrier (GM ``!cash``)."""
        value = max(0, min(int(value), 0xFFFFFFFF))
        self.cash = value
        if not self.cash_body:
            return None
        body = bytearray.fromhex(self.cash_body)
        if len(body) < 7:
            return None
        body[3:7] = value.to_bytes(4, "little")
        reply = self.build_reply({"kind": "encode",
                                  "frames": [{"proto": 0x01, "body_hex": body.hex()}]})
        return reply["wire"]

    def credit_gold(self, amount: int) -> int:
        """Add gold keeping the ledger invariant; returns the new balance.

        Single writer for the gold+money_ledger pair (Fase 5a): quest
        rewards credit through here instead of assigning both fields.
        """
        value = min(int(getattr(self, "money_ledger", self.gold)) + int(amount),
                    LAB_MAX_GOLD)
        self.gold = value
        self.money_ledger = value
        return value

    def debit_gold(self, amount: int) -> int:
        """Subtract gold keeping the ledger invariant; returns new balance."""
        value = max(int(getattr(self, "money_ledger", self.gold)) - int(amount), 0)
        self.gold = value
        self.money_ledger = value
        return value

    def set_gold(self, value: int) -> bytes | None:
        """Set the gold wallet and push the 28-byte 0x51 money sync (GM ``!gold``)."""
        value = max(0, min(int(value), LAB_MAX_GOLD))
        self.gold = value
        self.money_ledger = value
        body = bytearray(MONEY_SYNC_BODY_BYTES)
        body[:4] = bytes.fromhex(MONEY_SYNC_PREFIX)
        body[4:8] = value.to_bytes(4, "little")
        reply = self.build_reply({"kind": "encode",
                                  "frames": [{"proto": MONEY_SYNC_OPCODE,
                                              "body_hex": body.hex()}]})
        return reply["wire"]

    def grant_by_name(self, name: str, count: int = 1) -> tuple[str, bytes] | None:
        """Grant an item by its text name through the native AddItem reply (GM ``!item``).

        The container is the client's own IsCashItem classification, the same
        one a purchase uses; the item is placed in that one lab container.
        """
        identity = self.resolve_name(name) if self.resolve_name is not None else None
        if identity is None:
            return None
        item = {"type": identity[0], "content": identity[1], "count": count}
        container, rule = BAG, "unclassified"
        if self.classify is not None:
            container, rule = self.classify(identity[0], identity[1], name, False)
        cash_item = container == CASH
        before = (dict(self.slots), dict(self.cash_slots))
        placement = self.grant_item(item, cash_item, count)
        if not placement["ok"]:
            return None
        try:
            reply = self.build_reply({"kind": "additem", "cash": self.cash, "price": 0,
                                      "item": item, "slot": placement["slot"]})
        except (OSError, RuntimeError, ValueError):
            self.slots, self.cash_slots = before
            return None
        self.record_use({"kind": "gm_grant", "name": name, "item": item,
                         "slot": placement["slot"], "merged": placement["merged"],
                         "container": CONTAINER_NAMES[
                             USE_CONTAINER_CASH if cash_item else USE_CONTAINER_BAG],
                         "container_rule": rule, "reply_bytes": len(reply["wire"])})
        return "gm:item", reply["wire"]

    def apply_world(self, world: dict | None) -> None:
        """Adopt a persisted world snapshot as the live lab state.

        Called at startup when a profile exists and again when the player
        selects a character, so purchases, uses and warps answer from that
        character's wallet/bag. ``None`` restores the fixture-seeded state
        (a character that never entered the world, i.e. the tutorial).
        """
        base = self._default_world
        self.gold = base["gold"]
        self.cash = base["cash"]
        self.headers = [dict(header) for header in base["headers"]]
        self.slots = {slot: dict(entry) for slot, entry in base["slots"].items()}
        self.cash_slots = {slot: dict(entry)
                           for slot, entry in base["cash_slots"].items()}
        self.money_ledger = base["money_ledger"]
        if "vitals" in base:
            # In place: the combat/tutorial drivers hold this dict by reference.
            self.vitals.update(base["vitals"])
        if "spawn_body" in base:
            self.spawn_body = base["spawn_body"]
            self.position = None
            if self.spawn_body and len(self.spawn_body) >= 96:
                self.position = bytes.fromhex(self.spawn_body)[40:48].hex()
        if "sync_body" in base:
            self.sync_body = base["sync_body"]
        if "mall_ready" in base:
            self.sync_ready = base["mall_ready"]
        self.clone_worn = {int(slot): dict(entry)
                           for slot, entry in base.get("clone_worn", {}).items()}
        self.clone_storage = {int(slot): dict(entry)
                              for slot, entry in base.get("clone_storage", {}).items()}
        self.clone_spawned = False
        self.clone_last_position = None
        self.clone_mode = CLONE_MODE_DEFAULT
        if not world:
            return
        if "gold" in world:
            self.gold = int(world["gold"])
        if "cash" in world:
            self.cash = int(world["cash"])
        if "headers" in world:
            self.headers = [dict(header) for header in world["headers"]]
        if "slots" in world:
            self.slots = {int(slot): dict(entry)
                          for slot, entry in world["slots"].items()}
        if "cash_slots" in world:
            self.cash_slots = {int(slot): dict(entry)
                               for slot, entry in world["cash_slots"].items()}
        self.clone_worn = {int(slot): dict(entry)
                           for slot, entry in world.get("clone_worn", {}).items()}
        self.clone_storage = {int(slot): dict(entry)
                              for slot, entry in world.get("clone_storage", {}).items()}
        # A restored world re-sends the clone spawn with its entry bundle
        # (persistence), so nothing is spawned client-side yet.
        self.clone_spawned = False
        self.clone_last_position = None
        self.clone_mode = CLONE_MODE_DEFAULT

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
                      "item": dict(item), "serial": GROUND_ITEM_OWNER_ID,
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

    def answer_purchase(self, request: dict) -> tuple[str, bytes] | None:
        row, price = request["row"], request["price"]
        resolved = self.resolve_item(row)
        item = dict(resolved["item"])
        # Umum/Spesial comes from the authoritative classification (live catalog
        # row+0x16 byte first, ordered offline rules as fallback); the legacy
        # boolean ``cash`` is only kept in the resolved dict for compatibility.
        container = resolved.get("container")
        if container is None:
            container = CASH if resolved.get("cash") else BAG
        cash_item = container == CASH
        container_rule = resolved.get("container_rule")
        stack = int(resolved.get("stack", 1) or 1)
        cash_before = self.cash
        # Too large a price still answers (balance clamped to zero) so the shop
        # dialog cannot hang, but nothing is granted and the rejection is logged.
        granted = price <= self.cash
        placement = None
        state_before = None
        item_container = USE_CONTAINER_CASH if cash_item else USE_CONTAINER_BAG
        if granted:
            state_before = (dict(self.slots), dict(self.cash_slots))
            placement = self.grant_item(item, cash_item, stack)
            if not placement["ok"]:
                self.record({"kind": "purchase_rejected", "row": row, "price": price,
                             "cash": self.cash, "reason": placement["reason"],
                             "cash_item": cash_item})
                return None
            # The builder receives the pre-placement state of the item's one
            # container plus the explicit slot the lab allocated, so a blob
            # always places the item where the lab believes it is (sparse slot
            # maps would shift a dense append after a use emptied a slot).
            options = {"cash": self.cash, "price": price, "row": row, "gold": self.gold,
                       "item": item, "container": CONTAINER_NAMES[item_container],
                       "slot": placement["slot"]}
            if item_container == USE_CONTAINER_CASH:
                options["cashItems"] = slot_entries(state_before[1])
            else:
                options["items"] = slot_entries(state_before[0])
                if self.headers:
                    options["headers"] = self.headers
            if self.delivery == "additem":
                # Native acquisition: 0x01 balance push + 0x54 subtype 5. The
                # client routes the entry itself (IsCashItem) and notifies.
                options["kind"] = "additem"
        else:
            options = {"cash": self.cash, "price": price, "row": row, "gold": self.gold,
                       "items": slot_entries(self.slots), "item": item}
            if self.headers:
                options["headers"] = self.headers
        try:
            reply = self.build_reply(options)
        except (OSError, RuntimeError, ValueError) as error:
            if state_before is not None:
                # The client never saw the reply, so it must not hold the item
                # either: roll the granted placement back.
                self.slots, self.cash_slots = state_before
            self.record({"kind": "purchase_failed", "row": row, "price": price,
                         "container_rule": container_rule, "error": str(error)})
            return None
        self.cash = reply["cash"]
        event = {"kind": "purchase" if reply["granted"] else "purchase_rejected",
                 "row": row, "price": price, "cash_before": cash_before,
                 "cash_after": self.cash, "granted": reply["granted"], "item": item,
                 "item_name": resolved["name"], "item_table": resolved["table"],
                 "item_fallback": resolved["fallback"], "item_note": resolved.get("reason"),
                 "cash_item": cash_item, "delivery": self.delivery if reply["granted"] else None,
                 "container": CONTAINER_NAMES[item_container] if reply["granted"] else None,
                 "container_rule": container_rule,
                 "slot": placement["slot"] if (reply["granted"] and placement) else None,
                 "merged": placement["merged"] if (reply["granted"] and placement) else None,
                 "reply_bytes": len(reply["wire"])}
        self.record(event)
        return "purchase", reply["wire"]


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


def open_shop(fixture: list[dict], delivery: str, out: Path, events: list,
              lock: threading.Lock, appearance_updates: bool = True, clock=None,
              map_state: dict | None = None) \
        -> tuple[PurchaseReplyWorker | None, QashShop | None]:
    """Warm the Node reply worker and seed the shop from the fixture's own frames."""
    try:
        worker = PurchaseReplyWorker(ROOT, out / "purchase-worker.log")
        worker.warmup()
    except (OSError, RuntimeError, ValueError) as error:
        log(events, lock, {"kind": "shop_unavailable", "error": str(error)})
        print(f"Qash shop disabled ({error}); purchases will be logged unanswered.", flush=True)
        return None, None
    state = initial_shopping_state(fixture)
    catalog = ShopCatalog()
    shop = QashShop(state, catalog.resolve, worker.build,
                    lambda event: log(events, lock, event), out / "purchases.jsonl",
                    delivery=delivery, bag_page=catalog.bag_page_slots,
                    equip_info=catalog.equip_info, appearance_updates=appearance_updates,
                    gamble=catalog.gamble_block, resolve_name=catalog.find_item_by_name,
                    classify=catalog.classify, stack_limit=catalog.stack_limit,
                    warp_item=catalog.warp_item, clock=clock, map_state=map_state,
                    clone_info=catalog.clone_cast_info)
    log(events, lock, {"kind": "shop_ready", "cash": shop.cash, "gold": shop.gold,
                       "cash_known": state["cash_known"], "delivery": delivery,
                       "bag_items": len(shop.slots), "cash_items": len(shop.cash_slots),
                       "headers": len(shop.headers), "appearance_updates": appearance_updates,
                       "spawn_body": bool(shop.spawn_body), "sync_ready": shop.sync_ready})
    print(f"Qash shop ready ({delivery} delivery): cash {shop.cash}, gold {shop.gold}, "
          f"{len(shop.slots)} bag item(s), {len(shop.cash_slots)} cash item(s).", flush=True)
    return worker, shop


