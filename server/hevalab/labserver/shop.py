"""Shop/economy domain: catalog, bag helpers, lab shop state, open_shop (moved verbatim)."""

from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path

from .common.item_container import BAG, CASH

from .constants import (
    BAG_ITEM_SLOTS, BAG_PAGE_HEADERS, BAG_SYNC_SUBTYPE,
    CASH_ITEM_SLOTS, CASH_PREFIX_BYTES, CASH_SUBTYPE,
    CLONE_CONTAINER_WORN,
    CLONE_EQUIP_CMD, CLONE_MODE_DEFAULT, CLONE_MODE_STANDBY, CLONE_UNEQUIP_CMD, CONTAINER_NAMES,
    DELIVERIES,
    DROP_OPERATION_CMD, GROUND_DROP_OPERATION_CMD, GROUND_ITEM_FIRST_ID,
    HOTBAR_OPERATIONS,
    ITEM_ENTRY_BYTES, ITEM_PACKET_BODY_BYTES,
    ITEM_PACKET_OPCODE, ITEM_PACKET_SUBTYPE_ACQUIRED, LAB_MAX_GOLD, LOOT_RADIUS_UNITS, MALL_LIST_SUBTYPE,
    MONEY_SYNC_BODY_BYTES, MONEY_SYNC_OPCODE, MONEY_SYNC_PREFIX,
    MOVE_OPERATIONS, OPERATION_USE_CMDS, QUICK_SLOTS_PATH,
    ROOT, STORAGE_SUBTYPE, USE_BURST_WINDOW_SECONDS, USE_CONTAINER_BAG, USE_CONTAINER_CASH,
    WEAR_OPERATIONS,
)
from .fixture_data import load_quick_slots
from .proto import (
    parse_clone_order_frame, parse_loot_frame, parse_operation_frame,
    parse_position_frame, parse_purchase_frame, parse_use_frame,
    unpack_position,
)
from .session import log
from .shop_bag import BagUseMixin
from .shop_catalog import ShopCatalog, costume_part_bit, make_clone_entry, roll_gamble, slot_entries  # noqa: F401  (re-exported)
from .shop_loot import LootMixin, portal_state  # noqa: F401  (portal_state re-exported)
from .shop_purchase import PurchaseMixin
from .inventory import consume_bag_item, move_item  # noqa: F401  (re-exported)
from .tables import decode_item_entry
from .worker import PurchaseReplyWorker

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


class QashShop(BagUseMixin, LootMixin, PurchaseMixin):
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

    def _ground(self):
        svc = self.__dict__.get("_ground_service")
        if svc is None:
            from .ground_service import GroundService

            svc = self.__dict__["_ground_service"] = GroundService(self)
        return svc

    def _inventory(self):
        svc = self.__dict__.get("_inventory_service")
        if svc is None:
            from .inventory import InventoryService

            svc = self.__dict__["_inventory_service"] = InventoryService(self)
        return svc

    def register_ground_item(self, object_id: int, position: str, item: dict,
                             money: bool = False) -> bool:
        return self._ground().register_ground_item(object_id, position, item, money)

    def next_slot(self) -> int | None:
        return self._inventory().next_slot()

    def next_cash_slot(self) -> int | None:
        return self._inventory().next_cash_slot()

    def _classify_entry(self, entry: dict) -> tuple[bool, str]:
        return self._inventory()._classify_entry(entry)

    def _place_item(self, slots: dict, item: dict, cash_item: bool, stack: int = 1) -> dict:
        return self._inventory()._place_item(slots, item, cash_item, stack)

    def grant_item(self, item: dict, cash_item: bool, stack: int = 1) -> dict:
        return self._inventory().grant_item(item, cash_item, stack)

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

    def _clone(self):
        svc = self.__dict__.get("_clone_service")
        if svc is None:
            from .clone_service import CloneService

            svc = self.__dict__["_clone_service"] = CloneService(self)
        return svc

    def _clone_follow_wire(self, position: str) -> bytes | None:
        return self._clone()._clone_follow_wire(position)

    def answer_clone_order(self, request: dict):
        return self._clone().answer_clone_order(request)

    def clone_entry_replies(self, position: str | None = None) -> list:
        return self._clone().clone_entry_replies(position)

    def answer_clone_equip(self, request: dict, extra: dict):
        return self._clone().answer_clone_equip(request, extra)

    def answer_clone_unequip(self, request: dict, extra: dict):
        return self._clone().answer_clone_unequip(request, extra)

    def answer_clone_start(self, request: dict, extra: dict):
        return self._clone().answer_clone_start(request, extra)

    def clone_cast_info(self) -> dict | None:
        return self._clone().clone_cast_info()

    def equip_clone_by_name(self, name: str):
        return self._clone().equip_clone_by_name(name)

    def unequip_clone_console(self):
        return self._clone().unequip_clone_console()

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
        # Worn/appearance reset with the base seed (Fase 7b): worn state
        # must not leak across character selects through apply_world.
        self.worn = {(int(c), int(s)): dict(e) for (c, s), e in
                     ((k if isinstance(k, tuple) else tuple(k.split(":")), v)
                      for k, v in base.get("worn", {}).items())}
        self.appearance = int(base.get("appearance", 0))
        if not world:
            return
        if "gold" in world:
            self.gold = int(world["gold"])
            # Ledger invariant (DB review): restore re-syncs the ledger
            # to the restored gold instead of keeping the seed value.
            self.money_ledger = self.gold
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
        if "vitals" in world:
            # In place: combat/tutorial hold this dict by reference.
            self.vitals.update(world["vitals"])
        self.appearance = int(world.get("appearance", 0))
        self.worn = {}
        for key, entry in (world.get("worn") or {}).items():
            cont_s, sep, slot_s = str(key).partition(":")
            if not sep:
                cont_s, slot_s = "3", cont_s
            self.worn[(int(cont_s), int(slot_s))] = dict(entry)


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
