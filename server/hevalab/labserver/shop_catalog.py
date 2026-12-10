"""Shop catalog reference data (Fase 5a extraction from shop.py).

ShopCatalog plus its pure helpers (costume bit, clone entry minting,
gamble rolls). Lazy-cache semantics are preserved verbatim: tables
build on first use with per-method fallbacks, not eager freezing.
shop.py re-exports every name here for import compatibility.
"""

from __future__ import annotations

from .constants import (
    BAG_PAGE_ITEM_FAMILY, BAG_PAGE_SLOTS_COLUMN, CLONE_SLOT_BY_ITEMTYPE, COSTUME_PART_BITS, DEFAULT_COSTUME_PART_BIT, FALLBACK_ITEM, GAMBLE_COUNT_COLUMN, GAMBLE_END_COLUMN, GAMBLE_ID_COLUMN, GAMBLE_REWARD_COLUMN, GAMBLE_START_COLUMN, GAMBLE_TABLE, GAMBLE_WEIGHT_COLUMN, ITEMETC_EFFECT_COLUMN, ITEMETC_ITEM_ID_COLUMN, ITEMETC_TYPE_COLUMN, ITEMETC_WARP_ZONE_COLUMN, ITEM_TABLES, PET_NAME_MARKERS, STORE_NAME_COLUMN, STORE_PRICE_COLUMN, STORE_TABLE, TABLES, WARP_ITEM_TYPE
)
from .common.item_container import BAG, CASH, ItemContainers
from .tables import read_xtb
import struct
from pathlib import Path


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


