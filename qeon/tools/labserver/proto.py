"""C2S frame parsers: purchase/use/operation/position/loot/cast (moved verbatim)."""

from __future__ import annotations

from .constants import (
    CLONE_CONTAINER_STORAGE,
    CLONE_CONTAINER_WORN,
    CLONE_ORDER_OPCODE,
    ITEM_PACKET_OPCODE,
    POSITION_REPORTS,
    PURCHASE_REQUEST_BYTES,
    PURCHASE_SUBTYPE,
    PURCHASE_TYPE,
    SKILL_CAST_BODY_BYTES,
    USE_CONTAINER_BAG,
    USE_CONTAINER_CASH,
    USE_OPERATION_BYTES,
    USE_OPERATION_OPCODE,
    USE_REQUEST_BYTES,
    USE_REQUEST_OPCODE,
)


def parse_skill_cast(body_hex: str) -> dict | None:
    """Read the client's own cast frame (C2S 0x62).

    Returns the owned-skill index the client used and the position it cast
    from, or None when the frame is too short to be a cast.
    """
    payload = bytes.fromhex(body_hex or "")
    if len(payload) < SKILL_CAST_BODY_BYTES:
        return None
    position = unpack_position(payload[1:9].hex())
    if position is None:
        return None
    x, z, y, heading = position
    return {"slot": payload[0], "position": [x, z, y], "heading": heading}

def attack_damage(max_hp: int) -> int:
    """Hit points one swing takes off a creature with the given maximum.

    A third of the creature's own maximum, so every tutorial creature dies in
    exactly three accepted swings -- the live Statue of Despair did (879+870+79
    = 1828), and the client only accepts a swing every few seconds, so a fixed
    value made the 8834 HP Kasias need more swings than a 178 s lab run can
    deliver. The recorded server derives damage from the attacker's stats and the
    target's defence; this is a lab pacing choice, not that formula.
    """
    return max(1, (max_hp + 2) // 3)


def parse_purchase_frame(logical_hex: str) -> dict | None:
    """Return {"row", "price"} for a qash-shop buy request, else None.

    Captured body: f0 06 00 <cash_store_id row u16 LE> <price u32 LE> inside a
    15-byte logical opcode-0x01 frame (interactive-20261017-130902).
    """
    try:
        frame = bytes.fromhex(logical_hex)
    except ValueError:
        return None
    if len(frame) < 6 or int.from_bytes(frame[2:4], "little") != 0x01:
        return None
    body = frame[6:]
    if (len(body) != PURCHASE_REQUEST_BYTES or body[0] != PURCHASE_SUBTYPE
            or body[1] != PURCHASE_TYPE):
        return None
    return {"row": int.from_bytes(body[3:5], "little"),
            "price": int.from_bytes(body[5:9], "little")}


def parse_use_frame(logical_hex: str) -> dict | None:
    """Return {"container", "slot"} for a use-item request, else None.

    Captured body: opcode 0x50 with body[0] = container (3 = bag AInventory
    +0x12b4, 4 = cash container +0x283b) and body[1] = slot. Special use-types
    append arg4/arg5, so a longer body is accepted as long as the container
    byte is one of the two known ones.
    """
    try:
        frame = bytes.fromhex(logical_hex)
    except ValueError:
        return None
    if len(frame) < 8 or int.from_bytes(frame[2:4], "little") != USE_REQUEST_OPCODE:
        return None
    body = frame[6:]
    if len(body) < USE_REQUEST_BYTES or body[0] not in (USE_CONTAINER_BAG, USE_CONTAINER_CASH):
        return None
    return {"container": body[0], "slot": body[1]}


def parse_operation_frame(logical_hex: str) -> dict | None:
    """Return the cash-item operation request (C2S 0x51), else None.

    The sender 0x4f0f76 / 0x4f1200 writes body
    [container u8][cmd u8][slot u8][arg4 u8][arg5 u32]; the lab treats it as a
    use of the named slot because that is what a double-click on the Spesial
    grid means to the user, and logs the cmd/arg4 bytes for the mapping that is
    still unknown. Containers other than the bag (3) and the cash wrapper (4)
    are left alone: 0x51 also carries page/drag operations for the other UI
    containers (0, 1, 7, 0x13, 0x16 ...). The clone containers (11 worn,
    0x0d storage; NATIVE-CLONE.md) are accepted too so the shop can route
    equip/unequip operations; every other container stays ignored.
    """
    try:
        frame = bytes.fromhex(logical_hex)
    except ValueError:
        return None
    if len(frame) < 6 + USE_OPERATION_BYTES:
        return None
    if int.from_bytes(frame[2:4], "little") != USE_OPERATION_OPCODE:
        return None
    body = frame[6:]
    if body[0] not in (USE_CONTAINER_BAG, USE_CONTAINER_CASH,
                       CLONE_CONTAINER_WORN, CLONE_CONTAINER_STORAGE):
        return None
    return {"container": body[0], "slot": body[2], "opcode": USE_OPERATION_OPCODE,
            "cmd": body[1], "arg4": body[3],
            "arg5": int.from_bytes(body[4:8], "little")}


def parse_clone_order_frame(logical_hex: str) -> dict | None:
    """Return {"mode", "word"} for a C2S clone-order frame (opcode 0x87).

    Sender 0x4f151e writes body [mode u8][word u16] (9-byte logical frame):
    the bits are the HUD/F-key stance toggles (1 passive, 2 return,
    4 auto, 8 standby; see labserver.constants). 0x80-heartbeat and other
    modes parse too; the shop decides which to act on.
    """
    try:
        frame = bytes.fromhex(logical_hex)
    except ValueError:
        return None
    if len(frame) < 9 or int.from_bytes(frame[2:4], "little") != CLONE_ORDER_OPCODE:
        return None
    body = frame[6:]
    return {"mode": body[0], "word": int.from_bytes(body[1:3], "little")}


def unpack_position(packed_hex: str) -> tuple | None:
    """Decode the 8-byte packed position into (x, z, y, heading).

    Layout (same as 0x4df585 / world_packets.cjs unpackPosition): bits 0..8
    heading, 9..27 X signed19, 28..46 Z signed19, 47..63 Y signed17. Values are
    world units x100 (the client multiplies by 0.01), which is what the loot
    proximity rule compares against LOOT_RADIUS_UNITS.
    """
    try:
        data = bytes.fromhex(packed_hex)
    except (ValueError, TypeError):
        return None
    if len(data) != 8:
        return None
    packed = int.from_bytes(data, "little")
    heading = packed & 0x1FF
    x = (packed >> 9) & 0x7FFFF
    z = (packed >> 28) & 0x7FFFF
    y = (packed >> 47) & 0x1FFFF
    if x >= 1 << 18:
        x -= 1 << 19
    if z >= 1 << 18:
        z -= 1 << 19
    if y >= 1 << 16:
        y -= 1 << 17
    return x, z, y, heading


def pack_position(x: int, z: int, y: int, heading: int = 0) -> bytes:
    """Inverse of unpack_position: (x, z, y, heading) -> 8 packed bytes."""
    packed = ((heading & 0x1FF) | ((x & 0x7FFFF) << 9)
              | ((z & 0x7FFFF) << 28) | ((y & 0x1FFFF) << 47))
    return packed.to_bytes(8, "little")


def parse_position_frame(logical_hex: str) -> str | None:
    """Return the 8-byte packed position of a C2S position report, else None.

    The client reports its own position as one 8-byte packed value (same format
    as 0x15/0x42; digest frame "00a27f903a02c90a" = 16337,9129,5522,heading 0).
    POSITION_REPORTS lists the carriers: 0x4e at world entry, 0x46 while
    walking, 0x48 for a move with a trailing u16 (10-byte body, "100048000000b9
    563a8055066603c201") and the 0x49/0x4b walk reports. Only the leading 8
    bytes are the position.
    """
    try:
        frame = bytes.fromhex(logical_hex)
    except ValueError:
        return None
    if len(frame) < 6:
        return None
    expected = POSITION_REPORTS.get(int.from_bytes(frame[2:4], "little"))
    if expected is None or len(frame) != 6 + expected:
        return None
    return frame[6:14].hex()


def parse_loot_frame(logical_hex: str) -> int | None:
    """Return the ground-object id of a C2S 0x54 loot request, else None.

    Live session interactive-20261018-143848 (client click on a ground item):
    C2S 0x54 with body = u16 object id little-endian -- "c5 09" = 2501, sent
    five times, and "c6 09" = 2502 once. The opcode is two-directional: S2C
    0x54 subtype 5 is the AddItem/acquisition frame (see buildItemPacket), so
    only the C2S dispatcher feeds this parser. A longer body is still a loot
    request; the id is the leading u16.
    """
    try:
        frame = bytes.fromhex(logical_hex)
    except ValueError:
        return None
    if len(frame) < 6 + 2 or int.from_bytes(frame[2:4], "little") != ITEM_PACKET_OPCODE:
        return None
    return int.from_bytes(frame[6:8], "little")
