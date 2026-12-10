"""Persistent lab profile: character list and world state survive runs.

Why this exists: the recorded transcript answers the character-list request
with one fixed frame (byte-empty list in the golden-path fixture), so every
lab run starts at the "Buat Karakter" form. This responder replaces that reply
with one generated from a small versioned profile and records the client's own
create (0x13) and select (0x15) requests, so a relog shows the character
again.

World restore keeps the recorded world-entry frames (0x0b) and only patches
what the profile owns:

* 0x15 spawn: the 8-byte packed position at body offset 40.
* 0x16 subtype 0xe0: the owned-skill u16 list (two 900-byte blocks).
* a final 0x16 subtype-3 storage sync (gold + bag + page headers) and the
  0x01 cash push, appended so the entry's own bag/wallet burst cannot
  overwrite them.

Re-encoding the entry's recorded logical frames through the lab encoder
reproduces the recorded wire response byte for byte (verified), so a patched
entry differs from the known-good one only in the bytes above.

Record layout, parsed from capture ``sesi-referensi`` (S2C 0x12,
270 B wire, two records, body consumed exactly):

    u32 id | u32 packed | u16 | u16 | u32 | 12 x 9-byte item entries | name NUL

The id sits at offset 0 and the level at byte 5 (the cross-session diff for
"Ab" was 22 -> 23 at exactly that byte). All other header bytes are unknown
and copied verbatim from the record template; nothing here invents them. The
0x12 body is::

    u32 mask0 = 0 | u32 mask1 = 0 | u8 count | count records

The profile is scratch state (``var/work/lab-profile/state.json`` by
default), never a fixture.
"""

from __future__ import annotations

import json
from pathlib import Path
import os
import threading
import time
from typing import Callable

from .constants import (
    BAG_ITEM_SLOTS, BAG_PAGE_HEADERS, CASH_ITEM_SLOTS, CASH_PREFIX_BYTES,
    CASH_SUBTYPE, ITEM_ENTRY_BYTES, STORAGE_SUBTYPE, TABLES, TUTORIAL_MAP_ID,
)
from .database.profile_store import (
    HEADER_BYTES, RECORD_ITEM_BYTES, SPAWN_POSITION_BYTES,
    STATE_VERSION,  # noqa: F401  (re-exported for facade/tests)
    JsonProfileStore, load_state,  # noqa: F401  (load_state re-exported for facade/tests)
    _validate_world,  # noqa: F401  (re-exported for tests)
)
from .database.snapshot import WorldSnapshot
from .database.sqlite_store import SqliteProfileStore
from .proto import parse_position_frame, unpack_position
from .common.xtb import get_xtb_store
from .tables import encode_item_entry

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
STORAGE_HEADER_BYTES = 9
OWNED_SKILL_SUBTYPE = 0xE0
OWNED_SKILL_BLOCK_BYTES = 900
CASH_SUBTYPE_BYTE = 4
CASH_BODY_OFFSET = 3
CASH_BODY_BYTES = 4

# Template record taken from the recorded 0x13 create reply for "teste"
# (qeon/fixtures/world-pirke-npc.json, step 6), decoded with s2cDecode.ts on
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


# Profile format (validation, migration, atomic save) lives in
# labserver/database/profile_store.py; names are re-exported above.


class Persistence:
    """Answer C2S 0x12/0x0b from the profile and keep it current from the client.

    ``build_reply`` is the Node reply worker (world_packets.cjs): it encodes
    the bodies this module builds, so the record and blob layouts have exactly
    one owner on the Python side.
    """

    def __init__(self, state_path: Path, build_reply: Callable[[dict], dict],
                 log_event: Callable[[dict], None],
                 map_state: dict | None = None, shop=None, store=None):
        self.state_path = state_path
        self.build_reply = build_reply
        self.log_event = log_event
        self.map_state = map_state
        self.shop = shop
        self.store = store if store is not None else JsonProfileStore(state_path)
        self.state = self.store.load()
        # Egress-born Lv1 worlds saved before the novice reset existed
        # carry template vitals/owned skills. Sanitize in memory (the
        # next commit/snapshot persists the correction); map 4 +
        # record-level 1 identifies exactly those worlds.
        for _character in self.state["characters"]:
            _world = _character.get("world") or {}
            try:
                _level = int(_character.get("level", 1))
            except (TypeError, ValueError):
                continue
            if _level <= 1 and _world.get("map_id") == 4:
                _vitals = _world.get("vitals") or {}
                if int(_vitals.get("max_hp", 0) or 0) > 160:
                    _world["vitals"] = {"hp": 160, "mp": 50,
                                        "max_hp": 160, "max_mp": 50}
                if _world.get("owned_skills"):
                    _world["owned_skills"] = []
        self.lock = threading.Lock()
        self.entry_frames: list[tuple[int, bytes]] | None = None
        self.tutorial_entry_frames: list[tuple[int, bytes]] | None = None
        self.select_frame: tuple[int, bytes] | None = None
        self.close_requested = False
        # Return-to-character-selection (live flow, 10 Des): C2S 0x1c
        # (+ following C2S 0x01) on the WORLD connection gets NO reply
        # there; the server FINs that socket and pushes 0x1c + the
        # char list on the LOGIN connection. pending_leave_push holds
        # the encoded wire until a login-role session loop drains it.
        self.pending_leave_push: bytes | None = None
        self.close_for: int | None = None
        self.leave_at = 0.0
        self._leave_pending = False
        self._selected_id: int | None = None
        self._in_world = False
        # Set by a character select, cleared by the world entry that
        # follows it. The accept loop reads it to give the NEXT
        # connection the world role (drivers + world steps), whatever
        # its absolute conn_id — after a return-to-select the re-entry
        # connection is conn3+, and a plain login/world toggle put it
        # on the login role with no tutorial/warp drivers.
        self._handoff: dict | None = None
        self._position: str | None = None
        self._skill_rows: list | None = None
        self._level_rows: list | None = None

    @property
    def characters(self) -> list[dict]:
        return self.state["characters"]

    @property
    def world(self) -> dict | None:
        character = self.selected_character()
        return character.get("world") if character else None

    def _set_world(self, world: dict | None) -> None:
        character = self.selected_character()
        if character is not None:
            character["world"] = world

    def world_snapshot(self) -> WorldSnapshot | None:
        """Typed view of the selected character's world (None = no world).

        Absent keys stay absent: only fields in ``present`` round-trip
        through ``to_dict``, preserving the fixture-fallback semantics
        entry patching depends on. The live-dict ``world`` property
        remains the compatibility shim until the Fase 7b cutover.
        """
        return WorldSnapshot.from_dict(self.world)

    def apply_world_snapshot(self, snapshot: WorldSnapshot | None) -> None:
        self._set_world(snapshot.to_dict() if snapshot is not None else None)

    @property
    def awaiting_world(self) -> bool:
        """True while a character select is pending its world entry.

        Backed by the one-shot handoff record (character id minted at
        select time) instead of a bare bool: the accept loop peeks it
        to role the next connection, and the world entry that follows
        clears it through the setter, exactly as the bool behaved.
        """
        return self._handoff is not None

    @awaiting_world.setter
    def awaiting_world(self, value: bool) -> None:
        if value:
            self._handoff = {"character_id": self._selected_id}
        else:
            self._handoff = None

    def peek_handoff(self) -> dict | None:
        """The pending world handoff record, without consuming it."""
        return dict(self._handoff) if self._handoff is not None else None

    def take_handoff(self) -> dict | None:
        """Consume and return the pending world handoff record."""
        handoff, self._handoff = self._handoff, None
        return handoff

    def has_characters(self) -> bool:
        return bool(self.characters)

    def selected_character(self) -> dict | None:
        """The character named by the last select, defaulting to the first."""
        for character in self.characters:
            if character["id"] == self._selected_id:
                return character
        return self.characters[0] if self.characters else None

    def character_level(self) -> int:
        """Level of the selected character, as its 0x12 record shows it.

        The client can hold several characters; select (0x15) names the one
        entering the world, so its level drives the 0x15 spawn patch. Before
        any select the first character stays the default.
        """
        character = self.selected_character()
        return int(character["level"]) if character else 1

    def world_exp(self) -> int:
        return int((self.world or {}).get("exp", 0))

    def record_level_up(self, level: int, exp: int) -> int | None:
        """Store a level-up produced by the combat driver.

        The level goes back into the 0x12 record, the per-level EXP into the
        world. SP follows list_level.xtb column ``습득 SP`` for the transition
        that just happened. Returns the new SP when it changed, so the caller
        can push the 0x61 subtype-e0 display update; the 0x5b tail itself stays
        zeros because its layout is not understood.
        """
        sp_gain = self._level_sp(level)
        with self.lock:
            # Fase 5a fix (decision 2026-12-10 #9): the level belongs
            # to the selected character, not always characters[0].
            character = self.selected_character()
            if character is not None:
                character["level"] = int(level)
            snapshot = WorldSnapshot.from_dict(self.world) or WorldSnapshot()
            snapshot.set(exp=int(exp))
            if sp_gain:
                current_sp = snapshot.sp if snapshot.sp is not None else (self._entry_field(0x3A) or 0)
                snapshot.set(sp=int(current_sp) + sp_gain)
            self.apply_world_snapshot(snapshot)
            self._save_locked()
            new_sp = int(snapshot.sp) if sp_gain else None
        self.log_event({"kind": "persist_level_up", "level": level, "exp": exp,
                        "sp_gain": sp_gain})
        return new_sp

    def world_quests(self) -> tuple[list[dict], list[int]]:
        """Active quest slots and completed quest rows from the world."""
        quests = (self.world or {}).get("quests") or {}
        active = [dict(item) for item in quests.get("active", [])
                  if isinstance(item, dict) and "slot" in item and "row" in item]
        completed: list[int] = []
        for row in quests.get("completed", []):
            try:
                completed.append(int(row))
            except (TypeError, ValueError):
                continue
        return active, completed

    def record_quests(self, active: list[dict], completed: list[int]) -> None:
        """Store quest slots/completed rows produced by the quest driver."""
        with self.lock:
            snapshot = WorldSnapshot.from_dict(self.world) or WorldSnapshot()
            snapshot.set(quests={
                "active": [dict(item) for item in active],
                "completed": [int(row) for row in completed],
            })
            self.apply_world_snapshot(snapshot)
            self._save_locked()
        self.log_event({"kind": "persist_quests", "active": len(active),
                        "completed": len(completed)})

    def record_exp(self, exp: int) -> None:
        """Store per-level EXP gained outside combat (quest rewards)."""
        with self.lock:
            snapshot = WorldSnapshot.from_dict(self.world) or WorldSnapshot()
            snapshot.set(exp=int(exp))
            self.apply_world_snapshot(snapshot)
            self._save_locked()
        self.log_event({"kind": "persist_exp", "exp": int(exp)})

    def record_xp_loss(self, amount: int) -> None:
        """Store a death penalty produced by the combat driver."""
        amount = int(amount)
        if amount <= 0:
            return
        with self.lock:
            snapshot = WorldSnapshot.from_dict(self.world) or WorldSnapshot()
            exp = max(0, int(snapshot.exp or 0) - amount)
            snapshot.set(exp=exp)
            self.apply_world_snapshot(snapshot)
            self._save_locked()
        self.log_event({"kind": "persist_xp_loss", "amount": amount, "exp": exp})

    def _level_sp(self, level: int) -> int:
        """SP granted by reaching ``level`` (list_level.xtb row level-1)."""
        try:
            rows = get_xtb_store(TABLES).rows("list_level.xtb")
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            return 0
        index = level - 1
        if not 0 <= index < len(rows):
            return 0
        cells = rows[index]
        if len(cells) < 3:
            return 0
        try:
            return int(cells[2])
        except ValueError:
            return 0

    def has_world(self) -> bool:
        return bool(self.world)

    @staticmethod
    def _parse_entry_frames(logical_frames: list[str]) -> list[tuple[int, bytes]]:
        frames = []
        for frame_hex in logical_frames:
            raw = bytes.fromhex(frame_hex)
            if len(raw) < 6:
                continue
            frames.append((int.from_bytes(raw[2:4], "little"), raw[6:]))
        return frames

    def set_entry_frames(self, logical_frames: list[str]) -> None:
        """Keep the recorded world-entry frames that restore patches."""
        self.entry_frames = self._parse_entry_frames(logical_frames)

    def set_tutorial_entry_frames(self, logical_frames: list[str]) -> None:
        """Keep the recorded tutorial entry for characters without a world.

        The session fixture is chosen once at startup, but a character can be
        created after that (create -> select -> Mulai in one session). Those
        characters have no saved world, so their first entry must come from
        the tutorial recording (map 36), not from the startup fixture.
        """
        self.tutorial_entry_frames = self._parse_entry_frames(logical_frames)

    def _active_entry_frames(self) -> list[tuple[int, bytes]] | None:
        """Entry frames for the selected character, per character not per run."""
        character = self.selected_character()
        if (character is not None and not character.get("world")
                and self.tutorial_entry_frames is not None):
            return self.tutorial_entry_frames
        if self.entry_frames is not None:
            return self.entry_frames
        return self.tutorial_entry_frames

    def set_select_frame(self, logical_hex: str) -> None:
        """Keep the recorded select reply (0x0f connect-to-game) for any id.

        The body is port u16, a u32 session token, the next-connection key and
        the host string. The live capture shows the u32 is not the character id
        (0xa76343e9 while the list record id was 17), so it is replayed
        verbatim; only the request's id varies and it is not echoed here.
        """
        raw = bytes.fromhex(logical_hex)
        if len(raw) < 6:
            return
        self.select_frame = (int.from_bytes(raw[2:4], "little"), raw[6:])

    def filter_steps(self, steps: list[dict]) -> list[dict]:
        """Drop the create flow when a character already exists.

        The transcript matches strictly in order: after a relog the client
        sends 0x12 then 0x15, never the name check/create steps in between.
        Keeping those steps would make the select request mismatch.
        """
        if not self.has_characters():
            return steps
        return [step for step in steps
                if step_opcode(step) not in (NAME_CHECK_OPCODE, CHAR_CREATE_OPCODE)]

    def owns(self, step: dict) -> bool:
        """Whether this responder replaces the step's recorded reply."""
        opcode = step_opcode(step)
        if opcode in (CHAR_LIST_OPCODE, NAME_CHECK_OPCODE, CHAR_CREATE_OPCODE,
                      SESSION_OPCODE):
            return True
        if opcode == CHAR_SELECT_OPCODE:
            return self.select_frame is not None
        if opcode == WORLD_ENTRY_OPCODE:
            return self._active_entry_frames() is not None and (
                self.has_world() or self.selected_character() is not None)
        return False

    def claim(self, frame: dict) -> bool:
        """Consume a character-flow frame the transcript no longer expects.

        The recorded transcript has one create flow; a second character, a
        repeated name check or a return to the list arrives after those steps
        are used. Claiming keeps the connection alive while ``handle`` answers.
        Select and world entry are claimed too when their body names a
        different known character than the recorded one (id 1).
        """
        opcode = frame.get("opcode")
        if opcode == CHAR_SELECT_OPCODE:
            return self.select_frame is not None
        if opcode == WORLD_ENTRY_OPCODE:
            return (self._active_entry_frames() is not None
                    and self.selected_character() is not None)
        return opcode in (CHAR_LIST_OPCODE, NAME_CHECK_OPCODE,
                          CHAR_CREATE_OPCODE, SESSION_OPCODE,
                          CHAR_DELETE_OPCODE)

    def handle(self, frame: dict) -> list[tuple[str, bytes]]:
        packed = parse_position_frame(frame.get("logicalHex", ""))
        if packed is not None:
            self._position = packed
        opcode = frame.get("opcode")
        body = bytes.fromhex(frame.get("bodyHex") or "")
        if opcode == CHAR_LIST_OPCODE:
            return [("persist-char-list", self._char_list_reply())]
        if opcode == NAME_CHECK_OPCODE:
            # The client's own name validator runs before this; the recorded
            # server answer is a bare zero status byte.
            return [("persist-name-check",
                     self._encode_frames([(NAME_CHECK_OPCODE, b"\0")]))]
        if opcode == CHAR_CREATE_OPCODE:
            character = self._on_create(body)
            if character is None:
                return []
            # Recorded create reply: 00 + the same 0x12 record + name NUL.
            return [("persist-char-create", self._encode_frames(
                [(CHAR_CREATE_OPCODE, b"\0" + build_record(character))]))]
        if opcode == SESSION_OPCODE and self._in_world:
            # "Back to select" pressed on the world connection. Live
            # flow (6 comparison captures): the client sends 0x1c, then a
            # 0x01 ~200 ms later; the server FINs the world socket
            # with NO application reply and pushes 0x1c + the char
            # list on the LOGIN connection. The Qeon client sends NO
            # trailing 0x01 (user run 20261210-064211: 0x1c at t=28.8,
            # then silence until disconnect) — the version that armed
            # the close only on 0x01 waited forever. Arm the close
            # and queue the push right here; the session loop FINs
            # this socket after a short grace for the trailing 0x01.
            if not self._leave_pending:
                self._leave_pending = True
                self.leave_at = time.monotonic()
                self.close_requested = True
                with self.lock:
                    listing = build_char_list_body(self.characters)
                self.pending_leave_push = self._encode_frames(
                    [(SESSION_OPCODE, b"\0" * 5), (CHAR_LIST_OPCODE, listing)])
                self.log_event({"kind": "persist_leave_world"})
            return []
        if opcode == 0x01 and self._leave_pending:
            # Trailing frame some clients send ~200 ms after the 0x1c
            # leave request (comparison captures). Swallow it; the close
            # is already armed and the push already queued.
            return []
        if opcode == SESSION_OPCODE:
            # On the login connection (not in world): answer in place.
            with self.lock:
                listing = build_char_list_body(self.characters)
            return [("persist-session", self._encode_frames(
                [(SESSION_OPCODE, b"\0" * 5), (CHAR_LIST_OPCODE, listing)]))]
        if opcode == CHAR_DELETE_OPCODE:
            return self._on_delete(body)
        if opcode == CHAR_SELECT_OPCODE:
            self._on_select(body)
            if self.select_frame is None:
                return []
            proto, select_body = self.select_frame
            return [("persist-select",
                     self._encode_frames([(proto, select_body)]))]
        if (opcode == WORLD_ENTRY_OPCODE and self._active_entry_frames() is not None
                and (self.has_world() or self.selected_character() is not None)):
            self._in_world = True
            self._handoff: dict | None = None
            return self._entry_replies()
        elif opcode == LEARN_SKILL_OPCODE:
            return self._on_learn(body)
        return []
    def snapshot(self, shop=None) -> None:
        """Store the world state the profile keeps across runs.

        Called when a connection closes. The live shop owns gold/bag/cash;
        the last position report was traced from the client's own frames.
        """
        with self.lock:
            if not self._in_world and self._position is None:
                # The character connection closed before any world entry or
                # position report: a world invented from the shop seed and
                # the startup map_state would wrongly mark a just-created
                # character as saved (and keep it out of the tutorial).
                return
            if (self.map_state is not None
                    and self.map_state.get("map_id") == TUTORIAL_MAP_ID):
                # Still inside the tutorial: the character has no world yet, so
                # a relog restarts it instead of restoring a half state.
                return
            snapshot = WorldSnapshot.from_dict(self.world) or WorldSnapshot()
            self._overlay_shop_snapshot(snapshot, shop)
            if snapshot:
                self.apply_world_snapshot(snapshot)
                self._save_locked()

    def _overlay_shop_snapshot(self, snapshot: WorldSnapshot, shop) -> None:
        """Overlay live shop state (and position/map) onto a snapshot.

        Shared by snapshot() (disconnect) and commit_from_shop()
        (pre-send transactional commit, Fase 7b). Vitals/worn/appearance
        ride along only when the shop carries them, which is how the
        SQLite backend persists them without changing JSON files that
        never had those keys (the overlay runs only on snapshot paths;
        JSON worlds gain the keys on first snapshot after this change,
        which the tolerant loader preserves).
        """
        if self._position is not None:
            snapshot.set(position=self._position)
        if self.map_state is not None and self.map_state.get("map_id") is not None:
            snapshot.set(map_id=int(self.map_state["map_id"]))
        if shop is not None:
            snapshot.set(
                gold=int(shop.gold),
                cash=int(shop.cash),
                headers=[dict(header) for header in shop.headers],
                slots={str(slot): dict(entry)
                       for slot, entry in shop.slots.items()},
                cash_slots={str(slot): dict(entry)
                            for slot, entry in shop.cash_slots.items()},
                clone_worn={str(slot): dict(entry)
                            for slot, entry in getattr(shop, "clone_worn", {}).items()},
                clone_storage={str(slot): dict(entry)
                               for slot, entry in getattr(shop, "clone_storage", {}).items()},
            )
            # Vitals/worn/appearance persist only on the SQLite backend
            # (Fase 7b): JSON worlds keep their historical shape.
            if isinstance(self.store, SqliteProfileStore):
                vitals = getattr(shop, "vitals", None)
                if isinstance(vitals, dict) and vitals:
                    snapshot.set(vitals=dict(vitals))
                worn = getattr(shop, "worn", None)
                if isinstance(worn, dict) and worn:
                    snapshot.set(worn={f"{cont}:{slot}": dict(entry)
                                       for (cont, slot), entry in worn.items()})
                appearance = getattr(shop, "appearance", None)
                if isinstance(appearance, int) and appearance:
                    snapshot.set(appearance=int(appearance))
        if snapshot.owned_skills is None:
            if snapshot.map_id == 4 and self.character_level() <= 1:
                # Egress-born novice: owned stays empty instead of
                # seeding the startup fixture's template skill list.
                snapshot.set(owned_skills=[])
            else:
                owned = self._entry_owned_skills()
                if owned:
                    snapshot.set(owned_skills=owned)

    def commit_from_shop(self, shop=None) -> None:
        """Pre-send transactional commit for the SQLite backend (Fase 7b).

        No-op on the JSON backend (disconnect snapshot remains the
        commit point there). On SQLite, session.handle calls this
        after handlers have built replies and before any byte is
        handed to the transport, so an acked reply is always durable.
        Tutorial guard mirrors snapshot(): no world row is born from
        shop state inside map 36, but a partial row already birthed
        by record_* does receive shop fields.
        """
        if not isinstance(self.store, SqliteProfileStore):
            return
        if shop is None:
            shop = self.shop
        if shop is None:
            return
        with self.lock:
            if not self._in_world and self._position is None:
                return
            if (self.map_state is not None
                    and self.map_state.get("map_id") == TUTORIAL_MAP_ID
                    and self.world is None):
                return
            snapshot = WorldSnapshot.from_dict(self.world) or WorldSnapshot()
            self._overlay_shop_snapshot(snapshot, shop)
            if snapshot:
                self.apply_world_snapshot(snapshot)
                self._save_locked()

    def _char_list_reply(self) -> bytes:
        with self.lock:
            body = build_char_list_body(self.characters)
        return self._encode_frames([(CHAR_LIST_OPCODE, body)])

    def _encode_frames(self, frames: list[tuple[int, bytes]]) -> bytes:
        result = self.build_reply({
            "kind": "encode",
            "frames": [{"proto": proto, "body_hex": body.hex()}
                       for proto, body in frames],
        })
        return result["wire"]

    def _entry_replies(self) -> list[tuple[str, bytes]]:
        source_frames = self._active_entry_frames()
        if source_frames is None:
            raise RuntimeError("world entry frames were not provided")
        world = self.world or {}
        frames = [(proto, bytes(body)) for proto, body in source_frames]
        storage_index = next(
            (index for index, (proto, body) in enumerate(frames)
             if proto == 0x16 and body[:1] == bytes([STORAGE_SUBTYPE])), None)
        cash_index = next(
            (index for index, (proto, body) in enumerate(frames)
             if proto == 0x01 and len(body) >= 7
             and body[0] == 0xF0 and body[1] == 1), None)
        cash_item_index = next(
            (index for index, (proto, body) in enumerate(frames)
             if proto == 0x16 and body[:1] == bytes([CASH_SUBTYPE])), None)
        entry_map = next(
            (int.from_bytes(body[38:40], "little") for proto, body in frames
             if proto == 0x15 and len(body) >= 40), None)
        saved_map = world.get("map_id")
        restore_position = bool(world.get("position")) and (
            saved_map is None or entry_map is None or saved_map == entry_map)
        if world.get("position") and not restore_position:
            self.log_event({"kind": "persist_position_foreign_map",
                            "saved_map": saved_map, "entry_map": entry_map})
        if saved_map is not None and entry_map is not None and saved_map != entry_map:
            # Resume into a different map than the startup entry: send
            # ONLY the resume bundle. Stacking both entries in one
            # flush (recorded Pirke entry, then generated beach entry)
            # crashed the client during the second zone load
            # (manual session 053313: both loads in one recv buffer,
            # client echoed the beach position then died; the zone-97
            # load never settled). The resume bundle is a complete
            # generated entry (spawn/containers/devices/spawns), so
            # nothing from the startup entry is needed.
            resumed = self._resume_entry(saved_map)
            if resumed is not None:
                if self.map_state is not None:
                    self.map_state["map_id"] = saved_map
                replies = [("persist-map-resume", resumed)]
                if self.shop is not None and (getattr(self.shop, "clone_worn", None)
                                              or getattr(self.shop, "clone_storage", None)):
                    replies.extend(self.shop.clone_entry_replies(
                        world.get("position")))
                return replies
        patched = []
        for proto, body in frames:
            if proto == 0x52:
                # Quest slot registrations from the recorded template
                # carry comparison-capture row indexes; the Qeon client's
                # quest table rows differ, so its window renders wrong
                # quests, shows "[LV004_02_1] not found", and crashes
                # when a detail with unresolvable rewards is clicked
                # (user-verified 10 Des). Profile quests are restored
                # separately by QuestHandler._on_entry with lab table
                # indexes; drop the template's 0x52 frames here.
                continue
            if proto == 0x15:
                body = self._patch_spawn(body, restore_position)
            elif proto == 0x23 and world.get("vitals"):
                # Restored HP/MP (Fase 7b): patch the ready frame at the
                # same offsets shop.ready_reply uses (hp u32 at +2,
                # mp u32 at +6), instead of appending a second 0x23.
                vitals = world["vitals"]
                buf = bytearray(body)
                if len(buf) >= 10:
                    if vitals.get("hp") is not None:
                        buf[2:6] = int(vitals["hp"]).to_bytes(4, "little")
                    if vitals.get("mp") is not None:
                        buf[6:10] = int(vitals["mp"]).to_bytes(4, "little")
                    body = bytes(buf)
            elif (world and proto == 0x16
                  and body[:1] == bytes([OWNED_SKILL_SUBTYPE])):
                body = self._patch_owned(body)
            patched.append((proto, body))
        if world and storage_index is not None and (
                "gold" in world or "slots" in world or "headers" in world):
            storage = self._patch_storage(frames[storage_index][1])
            patched.append((0x16, storage))
        if world and cash_index is not None and "cash" in world:
            patched.append((0x01, self._patch_cash(frames[cash_index][1])))
        if world and cash_item_index is not None and "cash_slots" in world:
            patched.append((0x16, self._patch_cash_items(
                frames[cash_item_index][1])))
        if self.map_state is not None and entry_map is not None:
            # The client is being told to load this map; a snapshot taken
            # before any later warp must record it.
            self.map_state["map_id"] = entry_map
        result = self.build_reply({
            "kind": "encode",
            "frames": [{"proto": proto, "body_hex": body.hex()}
                       for proto, body in patched],
        })
        replies = [("persist-world-entry" if world else "persist-tutorial-entry",
                    result["wire"])]
        if self.shop is not None and (getattr(self.shop, "clone_worn", None)
                                      or getattr(self.shop, "clone_storage", None)):
            # Clone bundle after the main entry (NATIVE-CLONE.md section 3):
            # the 0x51 worn/storage sync and, when a creature is worn, its
            # 0x7a spawn at the (possibly restored) entry position.
            spawn_body = next((body for proto, body in patched
                               if proto == 0x15 and len(body) >= 48), None)
            entry_position = spawn_body[40:48].hex() if spawn_body else None
            replies.extend(self.shop.clone_entry_replies(entry_position))
        return replies

    def _resume_entry(self, map_id: int) -> bytes | None:
        """Warp the relogged character into its last map at the saved position.

        The recorded entry initializes the character for the start map; the
        resume reuses the same generated zone entry a live [Potal] warp sends,
        so the client loads the map the player actually left. Returns None
        (keeping the recorded entry) when the map has no lab scene.
        """
        world = self.world
        character = self.selected_character()
        request = {
            "kind": "entry", "mapId": int(map_id),
            "gold": int(world.get("gold", 0)),
            "cash": int(world.get("cash", 0)),
            "level": self.character_level(),
            # The builder defaults characterId to 1. Resuming any other
            # character with id 1 in the spawn left the client on the
            # selection screen (spawn identity != selected character)
            # while the resumed zone and its mobs loaded behind it
            # (user run 20261210-065143, character fyp id 2).
            "characterId": int(character["id"]) if character else 1,
            # The generated entry must rebuild THIS character, not the
            # builder defaults: without the name it enters as "teste",
            # and without stats:true it enters at profile level with no
            # template head values (user report 10 Des: jp Lv70 became
            # teste Lv1 after resume). stats:true copies the live
            # template HEAD values only (level/job/hp/mp + head block);
            # the full record blocks crash this client at render after
            # resume (REA subagent, 10 Des), so worn-gear tables stay
            # empty until bisected per entry. quickSlots restores the
            # action bar entries for the resumed character.
            "stats": True,
            "quickSlots": True,
            **({"name": character["name"]} if character else {}),
            "headers": [dict(header) for header in world.get("headers", [])],
            "items": [dict(entry, slot=int(slot))
                      for slot, entry in sorted(world.get("slots", {}).items(),
                                                key=lambda pair: int(pair[0]))],
        }
        # Novice derivation for egress-born Lv1 characters (live-caught
        # 10 Des): a fresh character must resume with the novice head
        # (job 1, hp/mp 160/50, empty owned/SP), not the Lv70 template
        # head stats:true copies. Existing Lv70-record characters keep
        # the template path byte-identical.
        if self.character_level() <= 1 and world.get("map_id") == 4:
            request.update({"job": 1, "hp": 160, "mp": 50, "owned": [],
                            "statHead": [2, 2, 2, 2, 2, 0, 0, 4]})
        position = (unpack_position(world["position"])
                    if world.get("position") else None)
        if position is not None:
            request["position"] = {"x": position[0], "y": position[2],
                                   "z": position[1], "heading": position[3]}
        try:
            reply = self.build_reply(request)
        except (OSError, RuntimeError, ValueError) as error:
            self.log_event({"kind": "persist_map_resume_failed",
                            "map_id": map_id, "error": str(error)})
            return None
        self.log_event({"kind": "persist_map_resume", "map_id": map_id,
                        "position": world.get("position"),
                        "frames": reply.get("frames")})
        return reply["wire"]

    def _patch_spawn(self, body: bytes, restore_position: bool) -> bytes:
        patched = bytearray(body)
        character = self.selected_character()
        if character is not None:
            # The entry names the character it belongs to: u32 id at the start
            # (live 17 = the 0x12 record id) and the name as the final
            # NUL-terminated field. The recorded template is character 1, so
            # selecting another one must rewrite both or the client enters
            # with the wrong identity.
            if len(patched) >= 4:
                patched[0:4] = int(character["id"]).to_bytes(4, "little")
            name = character["name"].encode("ascii")
            start = len(patched) - 1
            if start >= 0 and patched[start] == 0:
                while start > 0 and 0x20 <= patched[start - 1] <= 0x7E:
                    start -= 1
                patched = patched[:start] + name + b"\0"
        # Quest slots ride in Blok2 (spawn body+776 copied to
        # char+0x33f3 by handler 0x4df197 after its slot clear).
        # The recorded template carries the live character's comparison
        # quest rows there; on the Qeon client they render as a
        # stale list (one entry even shows "[LV004_02_1] not found")
        # and clicking a detail crashes in an unchecked quest
        # lookup (REA, 10 Des). Zero the 20-slot table (600 B);
        # QuestHandler restores profile quests with lab indexes.
        if len(patched) > 776:
            patched[776:min(len(patched), 776 + 600)] = bytes(
                min(len(patched), 776 + 600) - 776)
        # Worn-costume appearance byte (Fase 7b): body[4] is the same
        # field the 0x10 char-info frame writes through its setter, so
        # restoring it here renders the costume at spawn directly.
        stored_world = self.world or {}
        if stored_world.get("appearance") and len(patched) > 4:
            patched[4] = int(stored_world["appearance"]) & 0xFF
        if restore_position:
            position = bytes.fromhex(self.world["position"])
            end = SPAWN_POSITION_OFFSET + SPAWN_POSITION_BYTES
            if len(patched) < end:
                raise ValueError("0x15 spawn body is too short for a position")
            patched[SPAWN_POSITION_OFFSET:end] = position
            # Level follows the profile only when its world is restored; the
            # tutorial entry keeps the recorded template level (70), the M4
            # "level in-world" gap documented in catatan riset.
            level = int(character["level"]) if character is not None else 1
            if len(patched) >= SPAWN_LEVEL_OFFSET + 2:
                patched[SPAWN_LEVEL_OFFSET:SPAWN_LEVEL_OFFSET + 2] = \
                    level.to_bytes(2, "little")
        return bytes(patched)

    def _patch_storage(self, body: bytes) -> bytes:
        patched = bytearray(body)
        patched[1:9] = int(self.world.get("gold", 0)).to_bytes(8, "little")
        headers = self.world.get("headers", [])
        slots = self.world.get("slots", {})
        for index in range(BAG_PAGE_HEADERS):
            offset = STORAGE_HEADER_BYTES + index * ITEM_ENTRY_BYTES
            entry = headers[index] if index < len(headers) else None
            patched[offset:offset + ITEM_ENTRY_BYTES] = (
                encode_item_entry(entry) if entry else EMPTY_ITEM)
        for slot in range(BAG_ITEM_SLOTS):
            offset = STORAGE_HEADER_BYTES + (BAG_PAGE_HEADERS + slot) * ITEM_ENTRY_BYTES
            entry = slots.get(str(slot))
            patched[offset:offset + ITEM_ENTRY_BYTES] = (
                encode_item_entry(entry) if entry else EMPTY_ITEM)
        return bytes(patched)

    def _patch_cash(self, body: bytes) -> bytes:
        patched = bytearray(body)
        end = CASH_BODY_OFFSET + CASH_BODY_BYTES
        patched[CASH_BODY_OFFSET:end] = int(self.world.get("cash", 0)).to_bytes(4, "little")
        return bytes(patched)

    def _patch_cash_items(self, body: bytes) -> bytes:
        patched = bytearray(body)
        slots = self.world.get("cash_slots", {})
        for slot in range(CASH_ITEM_SLOTS):
            offset = CASH_PREFIX_BYTES + slot * ITEM_ENTRY_BYTES
            entry = slots.get(str(slot))
            patched[offset:offset + ITEM_ENTRY_BYTES] = (
                encode_item_entry(entry) if entry else EMPTY_ITEM)
        return bytes(patched)

    def _patch_owned(self, body: bytes) -> bytes:
        skills = self.world.get("owned_skills") or []
        if not skills:
            return body
        block = encode_u16_list(skills, OWNED_SKILL_BLOCK_BYTES)
        return bytes([OWNED_SKILL_SUBTYPE]) + block + block

    def _entry_owned_skills(self) -> list[int]:
        if self.entry_frames is None:
            return []
        for proto, body in self.entry_frames:
            if proto == 0x16 and body[:1] == bytes([OWNED_SKILL_SUBTYPE]):
                start = 1
                return decode_u16_list(body[start:start + OWNED_SKILL_BLOCK_BYTES])
        return []

    def _on_create(self, body: bytes) -> dict | None:
        name = parse_create_name(body)
        if name is None:
            self.log_event({"kind": "persist_create_ignored", "body": body.hex()})
            return None
        with self.lock:
            existing = next((c for c in self.characters if c["name"] == name), None)
            if existing is None:
                character = {
                    "id": max((c["id"] for c in self.characters), default=0) + 1,
                    "name": name,
                    "level": 1,
                    "header": DEFAULT_HEADER.hex(),
                    "items": DEFAULT_ITEMS.hex(),
                    # No world yet: the first entry is the tutorial.
                    "world": None,
                }
                self.characters.append(character)
                self._save_locked()
                self.log_event({"kind": "persist_create", "id": character["id"],
                                "name": name})
                return character
            self.log_event({"kind": "persist_create_existing",
                            "id": existing["id"], "name": name})
            return existing

    def take_pending_leave_push(self) -> bytes | None:
        """Pop the queued return-to-select wire (0x1c + char list) for
        delivery on a login-role connection, or None if not pending."""
        with self.lock:
            wire = self.pending_leave_push
            self.pending_leave_push = None
            return wire

    def _on_select(self, body: bytes) -> None:
        character_id = parse_select_id(body)
        with self.lock:
            known = any(c["id"] == character_id for c in self.characters)
            if known:
                self._selected_id = character_id
                # The last position belongs to the previous character.
                self._position = None
                self._in_world = False
                # The next accepted connection is this character's
                # world entry (see awaiting_world in __init__).
                self.awaiting_world = True
                # A fresh select ends any leave cycle: the sticky
                # close flag used to slam every later connection shut
                # on its first frame (its check ran in every session
                # loop sharing this object).
                self.close_requested = False
                self.close_for = None
                self._leave_pending = False
                self.leave_at = 0.0
                self.pending_leave_push = None
        if known and self.shop is not None:
            # Switch the live shop to this character's world; None restores
            # the fixture state (a character that never entered: tutorial).
            self.shop.apply_world(self.world)
            # Generated zone entries (portal warps, death respawn) read
            # their spawn identity from the shop via portal_state; keep
            # it pointed at the selected character or they rebuild the
            # builder-default character 1.
            character = self.selected_character()
            if character is not None:
                self.shop.character_id = int(character["id"])
                self.shop.character_name = character["name"]
        self.log_event({"kind": "persist_select", "id": character_id, "known": known})

    def _on_delete(self, body: bytes) -> list[tuple[str, bytes]]:
        """C2S 0x14 -> S2C 0x14 (id, status, name) + refreshed 0x12 list.

        Contract from live capture ``sesi-referensi``: the
        successful reply body is ``u32 id | u8 status=0 | name NUL``, sent
        right before the updated character list. The client's own handler
        (0x5bda63 in the Qeon dump) ignores the id, maps status 1..6 to error
        strings, and on status 0 removes the list record found by name.
        """
        name = parse_delete_name(body)
        if name is None:
            self.log_event({"kind": "persist_delete_ignored", "body": body.hex()})
            return []
        with self.lock:
            index = next((i for i, character in enumerate(self.characters)
                          if character["name"] == name), None)
            if index is None:
                self.log_event({"kind": "persist_delete_missing", "name": name})
                return []
            character = self.characters.pop(index)
            was_selected = self._selected_id == character["id"]
            if was_selected:
                self._selected_id = None
                # The last position belonged to the deleted character.
                self._position = None
            self._save_locked()
            listing = build_char_list_body(self.characters)
        if was_selected and self.shop is not None:
            # Keep the live shop on the character the select screen now
            # defaults to; otherwise a later snapshot would write the deleted
            # character's items into its neighbour.
            self.shop.apply_world(self.world)
        self.log_event({"kind": "persist_delete", "id": character["id"],
                        "name": name})
        reply_body = (int(character["id"]).to_bytes(4, "little") + b"\0"
                      + name.encode("ascii") + b"\0")
        return [
            ("persist-delete",
             self._encode_frames([(CHAR_DELETE_OPCODE, reply_body)])),
            ("persist-char-list",
             self._encode_frames([(CHAR_LIST_OPCODE, listing)])),
        ]

    def _entry_field(self, offset: int) -> int | None:
        """u16 at an offset of the recorded entry 0x15 body, when present."""
        if self.entry_frames is None:
            return None
        for proto, body in self.entry_frames:
            if proto == 0x15 and len(body) >= offset + 2:
                return int.from_bytes(body[offset:offset + 2], "little")
        return None

    def _skill_sp_cost(self, row: int) -> int | None:
        try:
            rows = get_xtb_store(TABLES).rows("skill_list.xtb")
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            return None
        if not 0 <= row < len(rows):
            return None
        cells = rows[row]
        if len(cells) <= LEARN_SP_COLUMN:
            return None
        try:
            return int(cells[LEARN_SP_COLUMN])
        except ValueError:
            return None

    def _on_learn(self, body: bytes) -> list[tuple[str, bytes]]:
        """C2S 0x61 learn request ``96 <row u16>`` -> the 14-byte S2C reply.

        SP and the owned list live in the profile; the level and starting SP
        come from the recorded entry (0x15 +21 and +0x3a, both read off the
        Qeon template). The client's own gate already checked job/prereq/level;
        this server re-checks ownership and SP and never invents a row.
        """
        if len(body) != 3 or body[0] != LEARN_REQUEST_PREFIX:
            self.log_event({"kind": "persist_learn_ignored", "body": body.hex()})
            return []
        row = int.from_bytes(body[1:3], "little")
        level = self._entry_field(21) or 1
        cost = self._skill_sp_cost(row)
        if cost is None:
            self.log_event({"kind": "persist_learn_unknown_row", "row": row})
            return []
        with self.lock:
            world = dict(self.world or {})
            owned = list(world.get("owned_skills") or [])
            sp = int(world.get("sp", self._entry_field(0x3A) or 0))
            if row in owned:
                self.log_event({"kind": "persist_learn_owned", "row": row})
                return []
            if sp < cost:
                self.log_event({"kind": "persist_learn_no_sp", "row": row,
                                "sp": sp, "cost": cost})
                return []
            world["sp"] = sp - cost
            world["owned_skills"] = owned + [row]
            self._set_world(world)
            self._save_locked()
        fee = LEARN_FEE_FACTOR * level * level
        if self.shop is not None:
            debit = getattr(self.shop, "debit_gold", None)
            if callable(debit):
                debit(fee)
            else:  # shop stubs in tests may only carry a raw gold field
                self.shop.gold = max(self.shop.gold - fee, 0)
        reply = self.build_reply({"kind": "learn-skill", "level": level,
                                  "row": row, "sp": sp - cost, "fee": fee})
        self.log_event({"kind": "persist_learn", "row": row, "level": level,
                        "sp": sp - cost, "fee": fee})
        replies = [("persist-learn-skill", reply["wire"])]
        sp_push = self._sp_reply(sp - cost)
        if sp_push is not None:
            replies.append(("persist-sp", sp_push))
        return replies

    def _sp_reply(self, sp: int) -> bytes | None:
        """0x61 subtype-e0 SP display update, or None when the worker fails."""
        try:
            reply = self.build_reply({"kind": "sp", "sp": int(sp)})
        except (OSError, RuntimeError, ValueError) as error:
            self.log_event({"kind": "persist_sp_failed", "sp": sp,
                            "error": str(error)})
            return None
        return reply["wire"]

    def _save_locked(self) -> None:
        # Storage delegated to the profile store (Fase 2 Gate A seam);
        # the JSON backend keeps the historical atomic whole-file bytes.
        self.store.save(self.state)


def open_persistence(profile: Path | None, worker,
                     log_event: Callable[[dict], None],
                     fixture: list[dict] | None = None,
                     map_state: dict | None = None,
                     shop=None, tutorial_fixture: list[dict] | None = None) -> Persistence | None:
    """Open the profile responder, or None when disabled/unavailable."""
    if profile is None:
        return None
    if worker is None:
        log_event({"kind": "persist_unavailable",
                   "reason": "reply worker unavailable"})
        print("Persistence disabled: reply worker unavailable.", flush=True)
        return None

    # Default flipped to sqlite after the Fase 7a shadow proof and the
    # lossless import check against the live profile (10 Des 2026).
    # HEVALAB_PROFILE_BACKEND=json remains the instant rollback hatch
    # (state.json is kept beside state.db and re-exportable any time).
    backend = os.environ.get("HEVALAB_PROFILE_BACKEND", "sqlite")
    if backend not in ("json", "sqlite"):
        raise ValueError(f"unknown HEVALAB_PROFILE_BACKEND {backend!r} (want json|sqlite)")
    store = None
    if backend == "sqlite":
        from .database.sqlite_store import SqliteProfileStore

        store = SqliteProfileStore(profile / "state.db", profile / "state.json")
    try:
        persistence = Persistence(profile / "state.json", worker.build, log_event,
                                  map_state=map_state, shop=shop, store=store)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        log_event({"kind": "persist_unavailable", "error": str(error)})
        print(f"Persistence disabled: {error}", flush=True)
        return None
    if fixture:
        entry = next((step for step in fixture
                      if step_opcode(step) == WORLD_ENTRY_OPCODE
                      and step.get("response_logical_frames")), None)
        if entry is not None:
            persistence.set_entry_frames(entry["response_logical_frames"])
        select = next((step for step in fixture
                       if step_opcode(step) == CHAR_SELECT_OPCODE
                       and step.get("response_logical_hex")), None)
        if select is not None:
            persistence.set_select_frame(select["response_logical_hex"])
    if tutorial_fixture:
        tutorial_entry = next((step for step in tutorial_fixture
                               if step_opcode(step) == WORLD_ENTRY_OPCODE
                               and step.get("response_logical_frames")), None)
        if tutorial_entry is not None:
            persistence.set_tutorial_entry_frames(
                tutorial_entry["response_logical_frames"])
    log_event({"kind": "persist_ready", "profile": str(profile),
               "characters": len(persistence.characters),
               "world": persistence.has_world()})
    print(f"Profile {profile}: {len(persistence.characters)} character(s), "
          f"world {'saved' if persistence.has_world() else 'new'}.", flush=True)
    return persistence
