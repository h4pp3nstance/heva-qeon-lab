"""Create/select/delete/learn character handlers. Mixin for Persistence; profile state lives on the Persistence instance."""

from __future__ import annotations

from .common.xtb import get_xtb_store
from .constants import TABLES
from .persistence_codec import (
    CHAR_DELETE_OPCODE,
    CHAR_LIST_OPCODE,
    DEFAULT_HEADER,
    DEFAULT_ITEMS,
    LEARN_FEE_FACTOR,
    LEARN_REQUEST_PREFIX,
    LEARN_SP_COLUMN,
    build_char_list_body,
    parse_create_name,
    parse_delete_name,
    parse_select_id,
)


class CharacterMixin:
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
