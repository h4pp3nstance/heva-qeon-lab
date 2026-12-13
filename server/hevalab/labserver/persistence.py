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
    TABLES, TUTORIAL_MAP_ID,
)
from .database.profile_store import (
    STATE_VERSION,  # noqa: F401  (re-exported for facade/tests)
    JsonProfileStore, load_state,  # noqa: F401  (load_state re-exported for facade/tests)
    _validate_world,  # noqa: F401  (re-exported for tests)
)
from .database.snapshot import WorldSnapshot
from .database.sqlite_store import SqliteProfileStore
from .persistence_characters import CharacterMixin
from .persistence_codec import (
    CASH_BODY_BYTES,  # noqa: F401
    CASH_BODY_OFFSET,  # noqa: F401
    CASH_SUBTYPE_BYTE,  # noqa: F401
    CHAR_CREATE_OPCODE,
    CHAR_DELETE_OPCODE,
    CHAR_LIST_OPCODE,
    CHAR_SELECT_OPCODE,
    DEFAULT_HEADER,  # noqa: F401  (re-exported for tests)
    DEFAULT_ITEMS,  # noqa: F401  (re-exported for tests)
    ID_OFFSET,  # noqa: F401
    LEARN_FEE_FACTOR,  # noqa: F401
    LEARN_REQUEST_PREFIX,  # noqa: F401
    LEARN_SKILL_OPCODE,
    LEARN_SP_COLUMN,  # noqa: F401
    LEVEL_OFFSET,  # noqa: F401
    NAME_CHECK_OPCODE,
    OWNED_SKILL_BLOCK_BYTES,  # noqa: F401
    OWNED_SKILL_SUBTYPE,  # noqa: F401
    RECORD_ITEM_ENTRY_BYTES,  # noqa: F401
    SESSION_OPCODE,
    SPAWN_LEVEL_OFFSET,  # noqa: F401
    SPAWN_POSITION_OFFSET,  # noqa: F401
    SPAWN_QUEST_BITMAP_MAX_ROW,  # noqa: F401
    SPAWN_QUEST_BITMAP_OFFSET,  # noqa: F401
    SPAWN_QUEST_SLOTS_OFFSET,  # noqa: F401
    STORAGE_HEADER_BYTES,  # noqa: F401
    WORLD_ENTRY_OPCODE,
    build_char_list_body,
    build_record,
    decode_u16_list,  # noqa: F401
    encode_u16_list,  # noqa: F401
    parse_create_name,  # noqa: F401
    parse_delete_name,  # noqa: F401
    parse_select_id,  # noqa: F401
    step_opcode,
)
from .persistence_entry import EntryMixin
from .proto import parse_position_frame
from .common.xtb import get_xtb_store


# Profile format (validation, migration, atomic save) lives in
# labserver/database/profile_store.py; names are re-exported above.


class Persistence(EntryMixin, CharacterMixin):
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
