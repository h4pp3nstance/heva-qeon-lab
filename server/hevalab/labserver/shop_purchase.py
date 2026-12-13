"""Cash-shop purchase answer. Mixin for QashShop; wallet/bag state lives on the QashShop instance."""

from __future__ import annotations

from .common.item_container import BAG, CASH
from .constants import CONTAINER_NAMES, USE_CONTAINER_BAG, USE_CONTAINER_CASH
from .shop_catalog import slot_entries


class PurchaseMixin:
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
