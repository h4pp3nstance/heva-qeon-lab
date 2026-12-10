"""Bounded read-only observations of primary-Qeon world/scene state.

Offsets come from the primary loaded image, not from pembanding. The caller owns
and stops the private client; this module only reads the supplied memory file.
An unavailable range is recorded as an error, never replaced with zero bytes.
Entity slots prove registry insertion only, not rendering or movement.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server" / "hevalab"))
from labserver.common.lab_startup import ORIGINAL_SHA256

ROOTS = {
    "application": (0x78C130, 0x140),
    "character": (0x78C334, 0x6800),
    "scene": (0x78C338, 0xC90),
    "zones": (0x78C330, 0x20),
}
MAX_READ_BYTES = 768 * 1024
ZONE_ROW_BYTES = 0x1CC
WORLD_POINTER = 0x78C340
ENTITY_ID_SLOT_TABLE = 0x802C  # u16 slot per entity id
ENTITY_OBJECT_TABLE = 0x24  # u32 object pointer per slot
ENTITY_ID_FIELD = 0xCA  # u16 entity id echoed by the spawn factory (0x508df0)
ENTITY_SELECTABLE_FIELD = 0x494  # byte 0 = the client accepts the creature as a target
CURRENT_TARGET_FIELD = 0x28030  # world+0x28030 = the creature the client has selected
ENTITY_MODEL_FIELD = 0xD0   # first resource/model slot of a device object (0x4866e0)
ENTITY_MODEL_POSITION = 0x178  # f32 xyz triple the position setter writes there
ENTITY_IDS = (1, *range(2000, 2064))
ENTITY_REGISTRY_SCAN_IDS = 4096  # u16 id->slot window; covers server-set ids and lab device ids
NPC_TEMPLATE_POINTER = 0x78C364
NPC_ENTRY_BYTES = 0xA4  # 0x508df0 stride; entry+1 selects the actor class
NPC_SAMPLE_ROWS = (527, 2250, 2253, 2320)
NPC_NAME_FIELDS = (0x68, 0x7C)  # char* fields filled by the heva_NPC table builder
NPC_STRING_BYTES = 48
CREATURE_POINTER = 0x78C33C
CREATURE_COUNT_FIELD = 0x10
CREATURE_TABLE_FIELD = 0x14
CREATURE_STRIDE = 0xC8  # 0x4fd426 default path indexes this table by heva_NPC row
CREATURE_SAMPLE_ROWS = (448, 449, 450, 2047, 2250, 2253, 2269, 3005)
# Native 0x4dcb0a (0x16 subtype 3) stores the wallet u64 at +0x1234/+0x1238
# through SetMoney 0x48f3e5, which clamps it to globals 0x78c868/0x78c86c
# (system_option.xtb Server_OP_LimitGold; lab client reads 300000000).
WALLET_MONEY_OFFSET = 0x1234
WALLET_CASH_CANDIDATES = (0x282C, 0x2830, 0x5778, 0x577C)
# Same handler copies 130 x 24-byte entries (5 page headers + 125 bag slots) to
# [[0x78C334]]+0x123c = AInventory+0xd; the full object spans 0x15f0 bytes
# (5 headers + 225 items + 4 headers). Entry key (u64 LE at +0): bits 0..5 type,
# bits 6..19 contentNum, bits 20..51 count (0x4f3dd8 / 0x4f8e7f).
INVENTORY_BLOB = 0x123C
INVENTORY_BYTES = 0x15F0
INVENTORY_ENTRY_BYTES = 24
INVENTORY_PAGE_HEADERS = 5
INVENTORY_SLOT_COUNT = 225
# Sibling containers on the same character manager (0x4e9905 routes AddItem
# 0x4f45d7 either to AInventory+0x122f or to the 125-slot wrapper +0x2836).
CONTAINERS = {
    "inventory": (0x123C, 225, 5),   # AInventory items at object+0x85 = blob index 5
    "wrapper125": (0x283B, 125, 0),  # array at object+5
    "container130": (0x38F8, 130, 0),
    "small60": (0x463, 60, 0),
}
# Native 0x4ebd95 (opcode 0x01) routes subtype 0xf0 to the shared cash
# dispatcher 0x4d3623; response type 1 (0x4d37ca -> 0x4d3296) calls
# SetCashInfo 0x551241, which stores on the manager object at global 0x7ada58:
# cash +0x28, point +0x2c, total (cash+point) +0x30, connected/valid byte +0x34.
# The same setter is used by the HTTP/charge paths (0x4d32bf/0x4d3475/0x4d35a8).
CASH_MANAGER = 0x7ADA58
CASH_MANAGER_BYTES = 0x38
CASH_MANAGER_CASH_OFFSET = 0x28
# Item category tables: the loader keeps a 6-entry root array at 0x78C0E4
# (type -> table object); a table object stores its row count at +0x10 and the
# row array pointer at +0x14 (verified against the items-05 image: type0 2401 /
# type1 2273 / type2 1163 / type3 1901 / type4 5051 / type5 851 rows).
#
# Row stride is 0x7C for every type: tagBaseItem::IsCashItem 0x4f7546 reloads
# the row as `imul esi, esi, 0x7c` before reading the cash flag byte at +0x16
# (`0x4f75bc`), and the sibling accessors 0x4f75c6 (+0x17) and 0x4f7646 do the
# same. An earlier probe assumed 0x68 for type 4; that was wrong (dump rows
# misaligned, see docs/research/heva-qeon/NATIVE-WORLD.md).
#
# The cash flag is row byte +0x16: nonzero = the client routes the item to the
# cash wrapper (container 4), zero = ordinary bag (container 3). It is the
# authoritative classification for every type and is only available from the
# live client, hence the item-catalog dump below.
ITEM_TABLE_ROOT = 0x78C0E4
ITEM_TABLE_TYPES = range(6)
ITEM_TABLE_COUNT_FIELD = 0x10
ITEM_TABLE_RECORDS_FIELD = 0x14
ITEM_TABLE_STRIDES = {type_number: 0x7C for type_number in ITEM_TABLE_TYPES}
ITEM_CASH_FLAG_OFFSET = 0x16
ITEM_SAMPLE_CONTENTS = (1, 2, 8, 12, 21, 28, 92, 131, 132, 133, 134)
ITEM_RECORD_BYTES = 0x80
ITEM_SAMPLE_DWORDS = 8
ITEM_POINTER_SCAN_DWORDS = 16
ITEM_POINTER_MIN = 0x10000
ITEM_POINTER_MAX = 0x7FFFFFFF
ITEM_STRING_BYTES = 48
ITEM_STRING_MIN = 3
ITEM_TABLE_DUMP_ROWS = 4
# Name resolution for the catalog dump: item identity strings (e.g.
# "cu_HPPotion_Small") are char* fields inside the row. The row's FIRST pointer
# field (content-1 records measured at +0x0C) holds the identity name; the scan
# order below matches that field first, then falls back to other pointer-like
# dwords of the first 16 in offset order.
ITEM_NAME_OFFSET = 0x0C
ITEM_NAME_SCAN_DWORDS = 16
ITEM_NAME_DWORDS = 8  # raw dwords reported per row in item-catalog-raw.json
ITEM_NAME_STRING_MIN = 2
# A fake "string table" is a sequence of printable bytes containing at least one
# ASCII letter; it filters out binary fields that also pass the printable test.
ITEM_NAME_LETTERS = bytes("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", "ascii")
CATALOG_READ_BYTES = 5_000_000  # full rows + bounded name pool (worst case measured ~2.3 MB)


def decode_item_entry(entry: bytes, blob_index: int) -> dict:
    key, unique = struct.unpack_from("<QI", entry, 0)
    return {"blob_index": blob_index, "type": key & 0x3F, "content": (key >> 6) & 0x3FFF,
            "count": (key >> 20) & 0xFFFFFFFF, "payload": entry[8:].hex(), "unique": unique}


def decode_inventory(raw: bytes) -> dict:
    """Decode the AInventory blob: 5 page headers + 225 item slots of 24 bytes."""
    entries = []
    headers = []
    for index in range(len(raw) // INVENTORY_ENTRY_BYTES):
        entry = raw[index * INVENTORY_ENTRY_BYTES:(index + 1) * INVENTORY_ENTRY_BYTES]
        row = decode_item_entry(entry, index)
        if index < INVENTORY_PAGE_HEADERS:
            if row["type"] or row["content"] or row["count"]:
                headers.append(row)
        elif row["type"] or row["content"] or row["count"]:
            row["slot"] = index - INVENTORY_PAGE_HEADERS
            entries.append(row)
    return {"base": hex(INVENTORY_BLOB), "page_headers": headers, "items": entries,
            "slots": INVENTORY_SLOT_COUNT,
            "source": "AInventory blob (0x15f0 bytes, base [[0x78C334]]+0x123c): 5 page headers + "
                      "225 item slots; key = type(6) | content(14)<<6 | count(32)<<20",
            "limitations": "Reads the client-side copy after the 0x16 subtype-3 copy; it proves the "
                           "client stored the entries, not that the bag window rendered them."}


def decode_containers(block: bytes, offset: int, count: int, item_base: int) -> list[dict]:
    """Decode one sibling container of the character manager block."""
    items = []
    for index in range(count):
        entry = block[offset + item_base + index * INVENTORY_ENTRY_BYTES:
                      offset + item_base + (index + 1) * INVENTORY_ENTRY_BYTES]
        row = decode_item_entry(entry, index + item_base // INVENTORY_ENTRY_BYTES)
        if row["type"] or row["content"] or row["count"]:
            row["slot"] = index
            items.append(row)
    return items


def printable_c_string(raw: bytes, minimum: int = ITEM_STRING_MIN) -> str | None:
    """A bounded NUL-terminated printable-ASCII string, or None.

    Item identity fields are char* pointers into a heap string pool. A read can
    land on unrelated bytes, so callers only accept a clean bounded string.
    """
    end = raw.find(b"\0")
    text = raw[:end if end >= 0 else len(raw)]
    if len(text) < minimum or not all(0x20 <= byte <= 0x7E for byte in text):
        return None
    try:
        return text.decode("ascii")
    except UnicodeDecodeError:
        return None


def looks_like_string_table(text: str) -> bool:
    """Prefer real identity strings over printable binary fields."""
    return any(character.encode("ascii") in ITEM_NAME_LETTERS for character in text)


def dump_item_catalog(read, store, remaining, out: Path) -> dict:
    """Dump every live item-table row and classify it by the cash flag.

    ``read(address, size, budget)`` is the bounded memory accessor owned by
    ``observe_world``; ``store(label, address, size)`` writes the raw bytes to
    ``<label>.bin`` and returns the file observation; ``remaining(scope)``
    reports the bytes left in a read budget. Row bytes are fixed at
    ITEM_TABLE_STRIDES (0x7C for all types, proven by IsCashItem 0x4f7546).
    """
    catalog = {"types": {}, "read_bytes": CATALOG_READ_BYTES,
               "source": "root [0x78C0E4 + type*4]; count u32 at table+0x10; row array at "
                         "table+0x14; stride 0x7C (imul in IsCashItem 0x4f7546); cash flag "
                         "byte row+0x16 (0x4f75bf); row name = first printable ASCII string "
                         "resolved from a pointer-like dword in the first 0x40 bytes",
               "limitations": "A name is the resolved identity string, not a guaranteed "
                              "column: rows whose name pointer is elsewhere stay unnamed. "
                              "Flag semantics are proven by IsCashItem; the labeled column "
                              "behind it is still unnamed."}
    name_cache = {}
    pointer_offsets = {}
    catalog["pointer_offsets"] = pointer_offsets
    for item_type in ITEM_TABLE_TYPES:
        row = {"table": None, "count": None, "records": None,
               "stride": ITEM_TABLE_STRIDES[item_type], "file": None, "rows": []}
        catalog["types"][str(item_type)] = row
        try:
            table = struct.unpack("<I", read(ITEM_TABLE_ROOT + item_type * 4, 4, "world"))[0]
            row["table"] = hex(table)
            count, records = struct.unpack("<II", read(table + ITEM_TABLE_COUNT_FIELD, 8, "world"))
            row["count"] = count
            row["records"] = hex(records)
            if not records:
                raise ValueError("Item table records pointer is empty")
            if not 0 < count <= 65536:
                raise ValueError("Item table row count outside the bounded range")
            stride = ITEM_TABLE_STRIDES[item_type]
        except (OSError, ValueError, struct.error) as error:
            row["error"] = str(error)
            continue
        try:
            _, observation = store(f"{item_type}.rows", records, count * stride, "catalog")
        except FileExistsError:
            raise  # output-directory error, not a table error
        except OSError as error:
            row["error"] = str(error)
            continue
        row["file"] = observation["file"]
        row["sha256"] = observation["sha256"]
        pointer_offsets[str(item_type)] = {}
        for content in range(count):
            try:
                data = read(records + content * stride, stride, "catalog")
            except (OSError, ValueError) as error:
                row["error"] = f"row {content}: {error}"
                break
            head = struct.unpack_from(f"<{ITEM_NAME_DWORDS}I", data)
            named, name_offset = None, None
            fallback = None
            for offset in range(ITEM_NAME_SCAN_DWORDS):
                pointer = struct.unpack_from("<I", data, offset * 4)[0]
                if not ITEM_POINTER_MIN <= pointer <= ITEM_POINTER_MAX:
                    continue
                key = (pointer, ITEM_NAME_STRING_MIN)
                if key in name_cache:
                    text = name_cache[key]
                else:
                    try:
                        raw = read(pointer, ITEM_STRING_BYTES, "catalog")
                    except (OSError, ValueError):
                        text = None
                    else:
                        text = printable_c_string(raw, ITEM_NAME_STRING_MIN)
                        if text is not None and not looks_like_string_table(text):
                            text = None
                    name_cache[key] = text
                if text is None:
                    continue
                pointer_offsets[str(item_type)][hex(offset * 4)] = \
                    pointer_offsets[str(item_type)].get(hex(offset * 4), 0) + 1
                if offset * 4 == ITEM_NAME_OFFSET:
                    named, name_offset = text, hex(offset * 4)
                    break
                if fallback is None:
                    fallback = (text, hex(offset * 4))
            if named is None and fallback is not None:
                named, name_offset = fallback
            row["rows"].append({"i": content, "cash": 1 if data[ITEM_CASH_FLAG_OFFSET] else 0,
                                "head": [hex(value) for value in head],
                                "name": named, "name_at": name_offset})
        row["named"] = sum(1 for entry in row["rows"] if entry["name"])
        row["cash_rows"] = sum(entry["cash"] for entry in row["rows"])
        catalog["pointer_offsets"] = pointer_offsets
    catalog["budget_spent"] = CATALOG_READ_BYTES - remaining("catalog")
    with (out / "item-catalog-raw.json").open("x") as handle:
        json.dump(catalog, handle, indent=1)
    return catalog


def probe_item_catalog(memory, out: Path, source_sha256: str, world: dict) -> dict:
    """Direct caller entry point: dump the live catalog and merge it into world.

    boot_probe.py wires the dump through observe_world(..., item_catalog=True);
    this helper re-runs only the catalog observation for callers that already
    hold a world-state result. It writes world-state.json itself so the merged
    result matches what process_image.py stores.
    """
    if source_sha256 != ORIGINAL_SHA256:
        raise ValueError("Item catalog offsets require the exact primary Qeon executable")
    result = observe_world(memory, out, source_sha256, item_catalog=True,
                           keep_world_state_file=False)
    world["item_catalog"] = result["item_catalog"]
    with (out / "world-state.json").open("x") as handle:
        json.dump(world, handle, indent=2)
    return world["item_catalog"]


def observe_world(memory, out: Path, source_sha256: str, item_catalog: bool = False,
                  keep_world_state_file: bool = True) -> dict:
    if source_sha256 != ORIGINAL_SHA256:
        raise ValueError("World offsets require the exact primary Qeon executable")
    budgets = {"world": MAX_READ_BYTES, "catalog": CATALOG_READ_BYTES}
    result = {"source_sha256": source_sha256, "objects": {}, "zone_rows": [],
              "limitations": ["Selected fields and rows only; not a complete process snapshot.",
                              "A scene ID alone does not prove terrain rendering."]}
    blocks = {}

    def read(address, size, scope="world"):
        if not 0x10000 <= address <= 0xFFFFFFFF - size or not 0 < size <= budgets[scope]:
            raise ValueError("Invalid address or world observation budget exceeded")
        budgets[scope] -= size
        memory.seek(address)
        data = memory.read(size)
        if len(data) != size:
            raise OSError("Short world-state read")
        return data

    def store(label, address, size, scope="world"):
        data = read(address, size, scope)
        filename = f"{label}.bin" if label.endswith(".rows") else f"world-{label}.bin"
        with (out / filename).open("xb") as handle:
            handle.write(data)
        return data, {"address": hex(address), "bytes": size, "file": filename,
                      "sha256": hashlib.sha256(data).hexdigest()}

    for label, (root, size) in ROOTS.items():
        row = {"root_address": hex(root)}
        result["objects"][label] = row
        try:
            address = struct.unpack("<I", read(root, 4))[0]
            row["pointer"] = hex(address)
            data, observation = store(label, address, size)
            row.update(observation)
            blocks[label] = data
        except (OSError, ValueError) as error:
            row["error"] = str(error)

    if "application" in blocks:
        result["application_state"] = struct.unpack_from("<I", blocks["application"], 0x12C)[0]
    if "character" in blocks:
        money_lo, money_hi = struct.unpack_from("<II", blocks["character"], WALLET_MONEY_OFFSET)
        wallet = {"gold": (money_hi << 32) | money_lo, "gold_lo": money_lo, "gold_hi": money_hi,
                  "source": "0x16 subtype-3 wallet u64 -> SetMoney 0x48f3e5 -> character manager "
                            "+0x1234/+0x1238; clamp globals 0x78c868/0x78c86c come from "
                            "system_option.xtb Server_OP_LimitGold",
                  "cash_candidates": {hex(offset): struct.unpack_from("<I", blocks["character"], offset)[0]
                                      for offset in WALLET_CASH_CANDIDATES},
                  "limitations": "Cash fields marked as candidates come from the character manager only; "
                                 "the Item Shop balance lives on the separate manager at 0x7ada58 "
                                 "(reported under cash)."}
        result["wallet"] = wallet
        raw = blocks["character"][INVENTORY_BLOB:INVENTORY_BLOB + INVENTORY_BYTES]
        result["inventory"] = decode_inventory(raw)
        result["containers"] = {
            name: decode_containers(blocks["character"], offset, count, item_base * INVENTORY_ENTRY_BYTES)
            for name, (offset, count, item_base) in CONTAINERS.items()
        }
    try:
        cash_block, observation = store("cash-manager", CASH_MANAGER, CASH_MANAGER_BYTES)
    except (OSError, ValueError) as error:
        result["cash"] = {"manager": hex(CASH_MANAGER), "error": str(error)}
    else:
        cash_value, cash_point, cash_total = struct.unpack_from("<III", cash_block, CASH_MANAGER_CASH_OFFSET)
        result["cash"] = {
            "manager": hex(CASH_MANAGER),
            "cash": cash_value,
            "point": cash_point,
            "total": cash_total,
            "connected": cash_block[0x34],
            "file": observation["file"],
            "sha256": observation["sha256"],
            "source": "0x01 subtype-0xf0 type-1 push -> 0x4d3623 -> 0x4d37ca -> SetCashInfo 0x551241 "
                      "(same setter the HTTP/charge paths use)",
            "limitations": "Fields prove the client accepted the cash push; store purchases still need "
                           "the original web/cash server.",
        }
    if "scene" in blocks:
        result["current_zone"] = struct.unpack_from("<H", blocks["scene"], 0xC84)[0]
    if "zones" in blocks:
        table, count = struct.unpack_from("<II", blocks["zones"], 4)
        result["zone_count"] = count
        # Include the selected scene and comparison rows without scanning the heap.
        for index in sorted({4, 31, 36, 39, result.get("current_zone", 0)}):
            row = {"index": index}
            result["zone_rows"].append(row)
            try:
                if not 0 <= index < min(count, 4096):
                    raise ValueError("Zone row outside the bounded table")
                data, observation = store(f"zone-{index}", table + index * ZONE_ROW_BYTES,
                                          ZONE_ROW_BYTES)
                row.update(observation)
                # 0x511ba3 requires both of these pointed-to strings to be nonempty.
                row["required_strings"] = {}
                for offset in (0x20, 0x34):
                    pointer = struct.unpack_from("<I", data, offset)[0]
                    string = {"pointer": hex(pointer)}
                    row["required_strings"][hex(offset)] = string
                    try:
                        raw = read(pointer, 192)
                        end = raw.find(b"\0")
                        string.update(hex=raw[:end if end >= 0 else len(raw)].hex(),
                                      text=raw[:end if end >= 0 else len(raw)].decode("latin-1"),
                                      terminated=end >= 0)
                    except (OSError, ValueError) as error:
                        string["error"] = str(error)
            except (OSError, ValueError) as error:
                row["error"] = str(error)
    registry = {"world_address": None, "entries": [],
                "source": "world 0x78C340; id->slot u16 at +0x802c (0x412086); "
                          "slot->object u32 at +0x24 (0x4120a0); id echo u16 at +0xca (0x508df0)"}
    result["entity_registry"] = registry
    # The client's current target: the world manager keeps the selected
    # creature at +0x28030 (SetCurrentTarget 0x488596). A skill cast reads it
    # (UseSkill 0x5a4377) and answers "you need a target" when it is 0.
    target = {"pointer": None, "id": None, "vtable": None}
    result["current_target"] = target
    world = None
    try:
        world = struct.unpack("<I", read(WORLD_POINTER, 4))[0]
        registry["world_address"] = hex(world)
    except (OSError, ValueError) as error:
        registry["error"] = str(error)
    if world is not None:
        try:
            pointer = struct.unpack("<I", read(world + CURRENT_TARGET_FIELD, 4))[0]
            target["pointer"] = hex(pointer) if pointer else None
            if pointer:
                target["vtable"] = hex(struct.unpack("<I", read(pointer, 4))[0])
                target["id"] = struct.unpack("<H", read(pointer + ENTITY_ID_FIELD, 2))[0]
        except (OSError, ValueError) as error:
            target["error"] = str(error)
        for entity_id in ENTITY_IDS:
            row = {"id": entity_id}
            registry["entries"].append(row)
            try:
                slot = struct.unpack("<H", read(world + ENTITY_ID_SLOT_TABLE + entity_id * 2, 2))[0]
                row["slot"] = slot
                if slot:
                    obj = struct.unpack("<I", read(world + ENTITY_OBJECT_TABLE + slot * 4, 4))[0]
                    row["object"] = hex(obj)
                    if obj:
                        row["vtable"] = hex(struct.unpack("<I", read(obj, 4))[0])
                        row["id_echo"] = struct.unpack("<H", read(obj + ENTITY_ID_FIELD, 2))[0]
                        # 0x49172b (the entity vtable slot 0x50) is the client's
                        # "may this creature be selected" check: it returns 1
                        # only while object+0x494 is 0. The entity constructor
                        # (0x492bb5) sets 3 there when the creature row's
                        # classification is 11 or more, so a lab spawn of an NPC
                        # row is never a target and a monster row is.
                        try:
                            row["selectable"] = read(obj + ENTITY_SELECTABLE_FIELD, 1)[0] == 0
                        except (OSError, ValueError):
                            row["selectable"] = None
            except (OSError, ValueError) as error:
                row["error"] = str(error)
    scan = {"ids": ENTITY_REGISTRY_SCAN_IDS,
            "source": "world+0x802c u16 id->slot over 0..4095 (one bulk read); "
                      "world+0x24 u32 slot->object (one bulk read); object+0xca id "
                      "echo and object+0x18 slot echo via 0x487e78; vtables counted "
                      "only for the first 128 non-preset hits",
            "alive_total": 0, "vtable_counts": {}, "found": []}
    result["entity_scan"] = scan
    try:
        world_scan = struct.unpack("<I", read(WORLD_POINTER, 4))[0]
        slot_map = read(world_scan + ENTITY_ID_SLOT_TABLE, 2 * ENTITY_REGISTRY_SCAN_IDS)
        object_table = read(world_scan + ENTITY_OBJECT_TABLE, 4 * ENTITY_REGISTRY_SCAN_IDS)
        for entity_id in range(ENTITY_REGISTRY_SCAN_IDS):
            slot = struct.unpack_from("<H", slot_map, entity_id * 2)[0]
            if not slot or slot >= ENTITY_REGISTRY_SCAN_IDS:
                continue
            obj = struct.unpack_from("<I", object_table, slot * 4)[0]
            if not obj:
                continue
            scan["alive_total"] += 1
            if entity_id in ENTITY_IDS or len(scan["found"]) >= 128:
                continue
            row = {"id": entity_id, "slot": slot, "object": hex(obj),
                   "vtable": hex(struct.unpack("<I", read(obj, 4))[0])}
            scan["vtable_counts"][row["vtable"]] = scan["vtable_counts"].get(row["vtable"], 0) + 1
            try:
                row["id_echo"] = struct.unpack("<H", read(obj + ENTITY_ID_FIELD, 2))[0]
                row["slot_echo"] = struct.unpack("<H", read(obj + 0x18, 2))[0]
            except (OSError, ValueError) as error:
                row["detail_error"] = str(error)
            try:
                # World position travels through the first resource/model slot
                # (0x508df0 tail 0x4866e0 writes floats to [slot]+0x178).
                model = struct.unpack("<I", read(obj + ENTITY_MODEL_FIELD, 4))[0]
                if model:
                    row["model"] = hex(model)
                    row["position"] = [round(v, 1) for v in struct.unpack(
                        "<fff", read(model + ENTITY_MODEL_POSITION, 12))]
            except (OSError, ValueError, struct.error) as error:
                row["position_error"] = str(error)
            scan["found"].append(row)
    except (OSError, ValueError) as error:
        scan["error"] = str(error)
    templates = {"address": None, "rows": [],
                 "source": "manager 0x78C364; table u32/count u32 at +4/+8; "
                           "0xa4-byte rows indexed by heva_NPC row (0x508df0)"}
    result["npc_templates"] = templates
    try:
        manager = struct.unpack("<I", read(NPC_TEMPLATE_POINTER, 4))[0]
        templates["address"] = hex(manager)
        table, count = struct.unpack("<II", read(manager + 4, 8))
        templates["table"] = hex(table)
        templates["count"] = count
        if 0 < count <= 4096:
            _, observation = store("npc-template-table", table, count * NPC_ENTRY_BYTES)
            templates["table_dump"] = observation
        for index in NPC_SAMPLE_ROWS:
            row = {"index": index}
            templates["rows"].append(row)
            try:
                if not 0 <= index < min(count, 65536):
                    raise ValueError("NPC row outside the bounded table")
                _, observation = store(f"npc-entry-{index}", table + index * NPC_ENTRY_BYTES,
                                       NPC_ENTRY_BYTES)
                row.update(observation)
                row["kind_byte"] = read(table + index * NPC_ENTRY_BYTES + 1, 1)[0]
            except (OSError, ValueError) as error:
                row["error"] = str(error)
        if 0 < count <= 4096:
            names = {"rows": [], "fields": [hex(field) for field in NPC_NAME_FIELDS],
                     "source": "char* at entry+0x68/0x7c filled by the heva_NPC builder; "
                               "truncated to a bounded ASCII prefix"}
            templates["names"] = names
            for index in range(count):
                entry = table + index * NPC_ENTRY_BYTES
                name_row = {"index": index, "kind": read(entry + 1, 1)[0]}
                names["rows"].append(name_row)
                for field in NPC_NAME_FIELDS:
                    pointer = struct.unpack("<I", read(entry + field, 4))[0]
                    if not pointer:
                        continue
                    raw = read(pointer, NPC_STRING_BYTES)
                    end = raw.find(b"\0")
                    text = raw[:end if end >= 0 else len(raw)].decode("latin-1")
                    name_row[hex(field)] = text
            with (out / "world-npc-names.json").open("x") as handle:
                json.dump(names, handle, indent=2)
    except (OSError, ValueError) as error:
        templates["error"] = str(error)
    creatures = {"address": None, "rows": [],
                 "source": "manager 0x78C33C; count u32 at +0x10; 0xc8-byte rows at +0x14 "
                           "(0x4fd426 entity default path); template index is the heva_NPC row"}
    result["creature_templates"] = creatures
    try:
        manager = struct.unpack("<I", read(CREATURE_POINTER, 4))[0]
        creatures["address"] = hex(manager)
        count = struct.unpack("<I", read(manager + CREATURE_COUNT_FIELD, 4))[0]
        table = struct.unpack("<I", read(manager + CREATURE_TABLE_FIELD, 4))[0]
        creatures["count"] = count
        creatures["table"] = hex(table)
        for index in CREATURE_SAMPLE_ROWS:
            row = {"index": index}
            creatures["rows"].append(row)
            try:
                if not 0 <= index < min(count, 65536):
                    raise ValueError("creature row outside the bounded table")
                address = table + index * CREATURE_STRIDE
                _, observation = store(f"creature-{index}", address, CREATURE_STRIDE)
                row.update(observation)
                row["factory_word_0x70"] = struct.unpack("<H", read(address + 0x70, 2))[0]
                row["byte_1"] = read(address + 1, 1)[0]
                row["byte_2"] = read(address + 2, 1)[0]
            except (OSError, ValueError) as error:
                row["error"] = str(error)
    except (OSError, ValueError) as error:
        creatures["error"] = str(error)
    # Item category tables: full live dump behind the 0x78C0E4 root array,
    # classified by the IsCashItem flag byte; see the ITEM_* constants. The
    # catalog is a separate observation the caller must request explicitly.
    if item_catalog:
        def remaining(scope):
            return budgets[scope]

        catalog = dump_item_catalog(read, store, remaining, out)
        result["item_catalog"] = {
            "types": {key: {"table": row.get("table"), "count": row.get("count"),
                            "records": row.get("records"), "stride": row.get("stride"),
                            "file": row.get("file"), "sha256": row.get("sha256"),
                            "named": row.get("named"), "cash_rows": row.get("cash_rows"),
                            "error": row.get("error")}
                      for key, row in catalog["types"].items()},
            "pointer_offsets": catalog["pointer_offsets"],
            "budget_spent": catalog["budget_spent"],
            "source": catalog["source"],
            "limitations": catalog["limitations"] + " Row-by-row values live in "
                           "item-catalog-raw.json; <type>.rows.bin holds the raw rows."}
    result["read_bytes_budgeted"] = MAX_READ_BYTES - budgets["world"]
    if keep_world_state_file:
        with (out / "world-state.json").open("x") as handle:
            json.dump(result, handle, indent=2)
    return result
