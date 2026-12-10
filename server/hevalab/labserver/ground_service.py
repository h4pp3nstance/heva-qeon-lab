"""Ground item store service (Fase 5a extraction from QashShop).

Owns tutorial/event ground-item registration; the loot store list
itself stays on the shop facade (``ground_items``) so drop/loot
handlers keep one list object. QashShop delegates
``register_ground_item`` here.
"""

from __future__ import annotations


class GroundService:
    def __init__(self, shop):
        self._shop = shop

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
        for ground in self._shop.ground_items:
            if ground["objectId"] == object_id:
                return False
        self._shop.ground_items.append({"objectId": int(object_id),
                                  "position": str(position),
                                  "entry": dict(item), "cash": False,
                                  "money": bool(money)})
        return True
