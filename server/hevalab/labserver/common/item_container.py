"""Umum/Spesial (bag vs cash container) classification for Qeon items.

Authoritative source is the client itself: ``tagBaseItem::IsCashItem 0x4f7546``
reads byte ``+0x16`` of the parsed item row (stride 0x7c) and the click path
``0x4b13d5`` routes cash items to container 4 (Spesial, ``[char+0x283b]``) and
everything else to container 3 (tas, ``[char+0x12b4]``).

A full dump of the six live item tables (run ``item-catalog-01``, 2026-10-17)
lives in ``qeon/catalog/item-catalog.json`` and reports: type 3 costume
1260/1901 cash, type 4 "etc" 386/5051 cash, types 0/1/2/5 all normal. Offline
corroboration from the extracted tables: ``heva_itemetc.xtb`` column
``아이템타입 >= 1000`` reproduces the live type-4 flag for every labelled row
(386 rows), ``heva_costume_id`` rows are all cash, and all 471
``cash_store_id.xtb`` rows are cash (``qeon/catalog/cash-shop-catalog.json``).
"""

from __future__ import annotations

import json
from pathlib import Path

from ..paths import resolve_paths

BAG = "bag"
CASH = "cash"

# Content root via the central resolver (this module moved one level
# deeper into labserver/common/ during Fase 1 hygiene, so a parents[1]
# derivation here would silently point at labserver/ instead).
ROOT = resolve_paths().data
CATALOG_PATH = ROOT / "catalog" / "item-catalog.json"
STORE_CATALOG_PATH = ROOT / "catalog" / "cash-shop-catalog.json"

# heva_itemetc: content indexes 0..3310 come from the table, 3311..4000 are
# reserved/empty rows and 4001..5050 replay quest_item.xtb rows 1..1050 (all
# non-cash); the live table therefore has 5051 rows.
ITEMETC_ROWS = 3311
ITEMETC_CASH_THRESHOLD = 1000
QUEST_BLOCK_START = 3311


class ItemContainers:
    """Classify an item identity into ``bag`` (Umum) or ``cash`` (Spesial)."""

    def __init__(self, catalog_path: Path | None = None,
                 store_catalog_path: Path | None = None) -> None:
        self.catalog_path = catalog_path or CATALOG_PATH
        self.store_catalog_path = store_catalog_path or STORE_CATALOG_PATH
        self._live = self._load_live()
        self._store = self._load_store()
        self._itemetc_types: dict[int, int] = {}

    def _load_live(self) -> dict[int, dict[int, dict]]:
        try:
            data = json.loads(Path(self.catalog_path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        live: dict[int, dict[int, dict]] = {}
        for key, rows in (data.get("types") or {}).items():
            try:
                item_type = int(key)
            except (TypeError, ValueError):
                continue
            live[item_type] = {int(row["c"]): row for row in rows
                               if isinstance(row, dict) and "c" in row}
        return live

    def _load_store(self) -> dict[str, dict]:
        try:
            data = json.loads(Path(self.store_catalog_path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        rows = data.get("rows") if isinstance(data, dict) else data
        store: dict[str, dict] = {}
        for row in rows or []:
            name = (row.get("id") or row.get("item") or "").strip().upper()
            if name:
                store[name] = row
        return store

    def attach_itemetc_types(self, types: dict[int, int]) -> None:
        """Provide heva_itemetc ``아이템타입`` per content index (offline rule)."""
        self._itemetc_types = {int(content): int(value) for content, value in types.items()}

    def itemetc_type(self, content: int) -> int | None:
        return self._itemetc_types.get(int(content))

    @property
    def live_rows(self) -> int:
        return sum(len(rows) for rows in self._live.values())

    @property
    def store_rows(self) -> int:
        return len(self._store)

    def classify(self, item_type: int, content: int, name: str | None = None,
                 from_store: bool = False) -> tuple[str, str]:
        """Return ``(container, rule)`` for one item identity.

        Precedence: live catalog flag -> costume table -> itemetc type column ->
        reserved/quest block -> equipment tables -> store purchase -> name
        prefix -> bag. The rule string is logged so lab runs stay auditable.
        """
        try:
            item_type = int(item_type)
            content = int(content)
        except (TypeError, ValueError):
            return BAG, "invalid"
        row = self._live.get(item_type, {}).get(content)
        if row is not None and row.get("id"):
            return (CASH if row.get("cash") else BAG), "catalog"
        if item_type == 3:
            return CASH, "costume"
        if item_type == 4:
            value = self.itemetc_type(content)
            if value is not None:
                return (CASH if value >= ITEMETC_CASH_THRESHOLD else BAG), "itemetc"
            if content >= QUEST_BLOCK_START:
                return BAG, "quest-block"
        if item_type in (0, 1, 2, 5):
            return BAG, "equipment"
        if from_store and (name or "").strip():
            return CASH, "store"
        if (name or "").strip().upper().startswith("CASH_"):
            return CASH, "name-prefix"
        return BAG, "default"

    def is_cash(self, item_type: int, content: int, name: str | None = None,
                from_store: bool = False) -> bool:
        return self.classify(item_type, content, name, from_store)[0] == CASH
