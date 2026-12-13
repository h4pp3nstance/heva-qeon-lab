"""Bag page, item use, and random-box answers. Mixin for QashShop; bag/wallet state lives on the QashShop instance."""

from __future__ import annotations

from .common.item_container import BAG, CASH
from .constants import (
    BAG_PAGE_HEADERS, BAG_PAGE_HEADER_VALUE8, EMPTY_BAG_PAGE,
    LAB_PLAYER_WORLD_ID, USE_CONTAINER_CASH,
)
from .inventory import consume_bag_item
from .shop_catalog import roll_gamble, slot_entries


class BagUseMixin:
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
