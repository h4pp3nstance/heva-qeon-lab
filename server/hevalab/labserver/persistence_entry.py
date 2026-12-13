"""World-entry frame filtering, reply building, and entry patching (spawn/storage/cash/owned skills). Mixin for Persistence; profile/entry state lives on the Persistence instance."""

from __future__ import annotations

from .constants import (
    BAG_ITEM_SLOTS, BAG_PAGE_HEADERS, CASH_ITEM_SLOTS,
    CASH_PREFIX_BYTES, CASH_SUBTYPE, ITEM_ENTRY_BYTES,
    STORAGE_SUBTYPE,
)
from .database.profile_store import SPAWN_POSITION_BYTES
from .persistence_codec import (
    CASH_BODY_BYTES,
    CASH_BODY_OFFSET,
    CHAR_CREATE_OPCODE,
    CHAR_DELETE_OPCODE,
    CHAR_LIST_OPCODE,
    CHAR_SELECT_OPCODE,
    EMPTY_ITEM,
    NAME_CHECK_OPCODE,
    OWNED_SKILL_BLOCK_BYTES,
    OWNED_SKILL_SUBTYPE,
    SESSION_OPCODE,
    SPAWN_LEVEL_OFFSET,
    SPAWN_POSITION_OFFSET,
    SPAWN_QUEST_BITMAP_MAX_ROW,
    SPAWN_QUEST_BITMAP_OFFSET,
    SPAWN_QUEST_SLOTS_OFFSET,
    STORAGE_HEADER_BYTES,
    WORLD_ENTRY_OPCODE,
    build_char_list_body,
    decode_u16_list,
    encode_u16_list,
    step_opcode,
)
from .proto import unpack_position
from .tables import encode_item_entry


class EntryMixin:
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
            # Completed quest rows ride the entry Blok2 bitmap (see
            # _patch_spawn): without them the client store window
            # re-offers every completed quest after relog.
            "completedQuests": [int(row) for row in self.world_quests()[1]],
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
            # The generated entry heals the wire to the forced novice
            # head (0x15 hp@13 and the builder's 0x23 both carry 160/50,
            # verified on the wire in run 152040), but the combat
            # driver's HP shadow seeds from the saved vitals (32/160
            # after run 145906). That desync let the second echinoid
            # counter kill a client whose own bar still showed ~128.
            # Heal-on-resume is therefore explicit on this path: sync
            # both vitals dicts to the values the entry just sent, so
            # shadow and wire agree by construction. The fixture entry
            # path keeps saved-HP carry-over (its 0x23 is patched from
            # vitals, wire and shadow agree there too).
            for vitals in (world.get("vitals"), getattr(self.shop, "vitals", None)):
                if isinstance(vitals, dict):
                    vitals.update({"hp": 160, "mp": 50,
                                   "max_hp": 160, "max_mp": 50})
            self.log_event({"kind": "persist_resume_heal", "hp": 160,
                            "mp": 50, "map_id": int(map_id)})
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
        if len(patched) > SPAWN_QUEST_SLOTS_OFFSET:
            end = SPAWN_QUEST_SLOTS_OFFSET + 600
            patched[SPAWN_QUEST_SLOTS_OFFSET:min(len(patched), end)] = bytes(
                min(len(patched), end) - SPAWN_QUEST_SLOTS_OFFSET)
        # Completed-quest bitmap (Blok2 rel740): OR the selected
        # character's completed rows in so its giver NPCs stop
        # offering them after relog (run 20261210-140119: 2192
        # completed in the profile but listed again at Kai because
        # the generated/template entry bitmap was zero). Never
        # cleared: the same bitmap also carries learned-skill bits
        # the template entry relies on, and repeat quests bypass
        # the filter client-side via their struct repeat byte.
        if len(patched) > SPAWN_QUEST_BITMAP_OFFSET:
            for row in self.world_quests()[1]:
                if 0 <= row <= SPAWN_QUEST_BITMAP_MAX_ROW:
                    at = SPAWN_QUEST_BITMAP_OFFSET + (row >> 3)
                    if at < len(patched):
                        patched[at] |= 1 << (row & 7)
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

    def _entry_field(self, offset: int) -> int | None:
        """u16 at an offset of the recorded entry 0x15 body, when present."""
        if self.entry_frames is None:
            return None
        for proto, body in self.entry_frames:
            if proto == 0x15 and len(body) >= offset + 2:
                return int.from_bytes(body[offset:offset + 2], "little")
        return None
