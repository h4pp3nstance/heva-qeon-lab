"""Profile codec: character record layout and u16 list packing (moved verbatim from persistence.py)."""

from __future__ import annotations

from .constants import ITEM_ENTRY_BYTES
from .database.profile_store import HEADER_BYTES, RECORD_ITEM_BYTES


# Template record taken from the recorded 0x13 create reply for "teste"
# (qeon/fixtures/world-pirke-npc.json, step 6), decoded with s2cDecode.ts on
CHAR_LIST_OPCODE = 0x12
CHAR_CREATE_OPCODE = 0x13
CHAR_SELECT_OPCODE = 0x15
CHAR_DELETE_OPCODE = 0x14
NAME_CHECK_OPCODE = 0x11
SESSION_OPCODE = 0x1C
WORLD_ENTRY_OPCODE = 0x0B
LEARN_SKILL_OPCODE = 0x61
LEARN_REQUEST_PREFIX = 0x96
LEARN_SP_COLUMN = 15  # skill_list.xtb 소모스킬포인트 (skill_wiki C_SP)
LEARN_FEE_FACTOR = 30  # fee = 30 * level^2 (capture 1 Nov + dialog client)

RECORD_ITEM_ENTRY_BYTES = 9
LEVEL_OFFSET = 5
ID_OFFSET = 0

SPAWN_POSITION_OFFSET = 40
SPAWN_LEVEL_OFFSET = 21  # buildSpawn writes the level here (Qeon layout)
# Blok2 in the 0x15 spawn body (copied 1272 B to char+0x33f3 by handler
# 0x4df197): 20 quest slots at +776, then the completed-quest bitmap
# at rel740. The NPC store-window accept filter reads bit row in
# that bitmap (getter 0x48d632 via 0x48fb24; builder 0x4b7312 ->
# check 0x48fb3c) and hides set rows unless the quest repeat byte
# bypasses it. Client set/clear bound is row <= 0xfff.
SPAWN_QUEST_SLOTS_OFFSET = 776
SPAWN_QUEST_BITMAP_OFFSET = SPAWN_QUEST_SLOTS_OFFSET + 740
SPAWN_QUEST_BITMAP_MAX_ROW = 0xFFF
STORAGE_HEADER_BYTES = 9
OWNED_SKILL_SUBTYPE = 0xE0
OWNED_SKILL_BLOCK_BYTES = 900
CASH_SUBTYPE_BYTE = 4
CASH_BODY_OFFSET = 3
CASH_BODY_BYTES = 4

# 7 Dec 2026: body ``00`` + record + name NUL. Only the unknown bytes are
# reused; id and level are always patched from the profile.
DEFAULT_HEADER = bytes.fromhex("010000000001000100000000001f0000")
DEFAULT_ITEMS = bytes.fromhex(
    "f00000000000000000" * 8
    + "f00200000000000000"
    + "f00000000000000000" * 3
)

EMPTY_ITEM = bytes(ITEM_ENTRY_BYTES)


def step_opcode(step: dict) -> int | None:
    """Wire opcode of a transcript step (logical frame: len, proto, flags, body)."""
    logical = step.get("request_logical_hex")
    if not logical:
        return None
    raw = bytes.fromhex(logical)
    if len(raw) < 4:
        return None
    return int.from_bytes(raw[2:4], "little")


def parse_create_name(body: bytes) -> str | None:
    """Character name from a C2S 0x13 body, validated like the client.

    Recorded body: nine zero bytes, then the NUL-terminated name. The client's
    own validator (NATIVE-NAME.md) takes 2..9 printable ASCII characters and
    rejects a leading digit; anything else is left unanswered.
    """
    if len(body) < 11 or body[-1] != 0:
        return None
    name = body[9:-1]
    if not 2 <= len(name) <= 9:
        return None
    if not all(0x20 <= byte <= 0x7E for byte in name):
        return None
    if name[:1].isdigit():
        return None
    return name.decode("ascii")


def parse_select_id(body: bytes) -> int | None:
    """Character id from a C2S 0x15 body (u32 LE + one padding byte)."""
    if len(body) < 4:
        return None
    return int.from_bytes(body[:4], "little")


def parse_delete_name(body: bytes) -> str | None:
    """Character name from a C2S 0x14 body.

    Recorded bodies (lab runs 20261208-014853/102855, 20261209-033615) start
    with two fixed bytes ``00 01`` and carry the name twice, each
    NUL-terminated. The second copy is treated as confirmation: a frame whose
    copies differ is not answered.
    """
    if len(body) < 4 or body[-1] != 0:
        return None
    first, sep, rest = body[2:].partition(b"\0")
    second = rest.split(b"\0", 1)[0]
    if not sep or first != second or not first:
        return None
    if not all(0x20 <= byte <= 0x7E for byte in first):
        return None
    return first.decode("ascii")


def build_record(character: dict) -> bytes:
    """One 0x12 record: template header/items with id and level patched."""
    header = bytearray(bytes.fromhex(character["header"]))
    items = bytes.fromhex(character["items"])
    if len(header) != HEADER_BYTES or len(items) != RECORD_ITEM_BYTES:
        raise ValueError("record template has the wrong size")
    header[ID_OFFSET:ID_OFFSET + 4] = int(character["id"]).to_bytes(4, "little")
    header[LEVEL_OFFSET] = int(character["level"]) & 0xFF
    name = character["name"].encode("ascii") + b"\0"
    return bytes(header) + items + name


def build_char_list_body(characters: list[dict]) -> bytes:
    """S2C 0x12 body for the given profile characters."""
    return (b"\0" * 8 + bytes([len(characters)])
            + b"".join(build_record(character) for character in characters))


def decode_u16_list(block: bytes) -> list[int]:
    """Non-zero u16 LE entries of a fixed skill block, in order."""
    ids = []
    for offset in range(0, len(block) - 1, 2):
        value = int.from_bytes(block[offset:offset + 2], "little")
        if value == 0:
            break
        ids.append(value)
    return ids


def encode_u16_list(ids: list[int], size: int) -> bytes:
    block = bytearray(size)
    if len(ids) * 2 > size:
        raise ValueError("owned skill list does not fit its block")
    for index, skill_id in enumerate(ids):
        block[index * 2:index * 2 + 2] = int(skill_id).to_bytes(2, "little")
    return bytes(block)
