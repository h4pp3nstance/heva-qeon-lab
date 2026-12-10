"""XTB table reader and bag-entry decoder (moved verbatim)."""

from __future__ import annotations

import struct
from pathlib import Path


def read_xtb(path: Path) -> dict:
    """Read a Qeon XTB table the way src/libs/hevaReader/xtbReader.ts does.

    The reader drops the first stored column name, so extracted rows pair with
    ``names[1:]``; checked against six captured shop requests whose price field
    matches cash_store_id row 25/89/92/108/177/181/198/380/470 (e.g. row 380
    "Avatar_eye_SiverMask_T2" = 6325, row 470 "Avatar_helmet_Diver_T2" = 6900).
    """
    data = path.read_bytes()
    if data[:4] != b"xTB1":
        raise ValueError(f"not an XTB table: {path}")
    _, row_count, column_count = struct.unpack_from("<iii", data, 4)
    position = 20 + 2 * column_count + 2
    position += 2  # u16 unknown2
    position += 2 * (column_count - 1)  # per-column type words
    names = []
    for _ in range(column_count):
        length, = struct.unpack_from("<h", data, position)
        position += 2
        names.append(data[position:position + length].decode("euc-kr", "replace"))
        position += length
    skip, = struct.unpack_from("<h", data, position)
    position += 2 + skip
    for _ in range(row_count - 2):  # per-row comment strings
        length, = struct.unpack_from("<h", data, position)
        position += 2 + length
    rows = []
    for _ in range(row_count - 2):
        row = []
        for _ in range(column_count - 1):
            length, = struct.unpack_from("<h", data, position)
            position += 2
            row.append(data[position:position + length].decode("euc-kr", "replace"))
            position += length
        rows.append(row)
    return {"columns": names[1:], "rows": rows}


def decode_item_entry(entry: bytes) -> dict:
    """AInventory 24-byte entry: key u64 at +0, dwords at +8/+0xc/+0x10."""
    key = int.from_bytes(entry[0:8], "little")
    return {"type": key & 0x3F, "content": (key >> 6) & 0x3FFF,
            "count": (key >> 20) & 0xFFFFFFFF,
            "value8": int.from_bytes(entry[8:12], "little"),
            "unique": int.from_bytes(entry[12:16], "little"),
            "payload": int.from_bytes(entry[16:20], "little")}


def encode_item_entry(entry: dict) -> bytes:
    """Inverse of decode_item_entry (same bit layout as world_packets.cjs).

    The tail dword (+20) is left zero, exactly like the Node encoder.
    """
    key = (int(entry["type"]) & 0x3F)
    key |= (int(entry["content"]) & 0x3FFF) << 6
    key |= (int(entry["count"]) & 0xFFFFFFFF) << 20
    out = bytearray(24)
    out[0:8] = key.to_bytes(8, "little")
    out[8:12] = int(entry.get("value8", 0)).to_bytes(4, "little")
    out[12:16] = int(entry.get("unique", 0)).to_bytes(4, "little")
    out[16:20] = int(entry.get("payload", 0)).to_bytes(4, "little")
    return bytes(out)
