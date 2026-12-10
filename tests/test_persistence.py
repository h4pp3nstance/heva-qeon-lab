"""Persistent lab profile: record layout, state transitions, world restore.

The golden vector is an S2C 0x12 body captured from a reference session: two
records, "Ab" and "Cde" (names replaced, byte lengths preserved), which the
native parser consumes exactly. Regenerating that body from
profile state proves the record builder and the id/level patch offsets.

The world-restore tests use the recorded Pirke entry (a repo fixture): its
logical frames re-encode to the recorded wire byte for byte, so asserting that
only the profile-owned bytes change is meaningful.
"""

from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.constants import TABLES  # noqa: E402
from labserver.persistence import (  # noqa: E402
    DEFAULT_HEADER, DEFAULT_ITEMS, OWNED_SKILL_BLOCK_BYTES, OWNED_SKILL_SUBTYPE,
    Persistence, build_char_list_body, build_record, decode_u16_list,
    encode_u16_list, load_state, parse_create_name, parse_select_id, step_opcode,
)
from labserver.tables import decode_item_entry, encode_item_entry  # noqa: E402
from labserver.app import resolve_start  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures"
TABLES_PRESENT = (TABLES / "list_level.xtb").is_file()
TABLES_SKIP = "client tables not extracted; set QEON_TABLES"

# S2C 0x12 body from sesi-referensi (270 B wire frame, 264 B body):
# mask 0/0, count 2, record "Ab" (id 17) then "Cde" (id 36).
C1_CHAR_LIST_BODY = bytes.fromhex(
    "00000000000000000211000000111700020000000000020000016505000000000000f00000000000000000f00000000000000000016c0400000000000001a804000000000000016605000000000000016405000000000000f00000000000000000003402000000000000f00000000000000000f00200000000000000f03d0000000000000041620024000000000100010000000000040000f00000000000000000f00000000000000000f00000000000000000f00000000000000000f00000000000000000f00000000000000000f00000000000000000f00000000000000000006305000000000000f00000000000000000f00000000000000000f0000000000000000043646500"
)

CREATE_BODY = bytes.fromhex("000000000000000000746573746500")
CREATE_2_BODY = bytes.fromhex("00000000000000000064756100")  # "dua"
# Decoded S2C 0x13 body recorded for "teste" (qeon/fixtures/world-pirke-npc.json).
CREATE_REPLY_BODY = bytes.fromhex(
    "00010000000001000100000000001f0000"
    "f00000000000000000f00000000000000000f00000000000000000f00000000000000000"
    "f00000000000000000f00000000000000000f00000000000000000f00000000000000000"
    "f00200000000000000f00000000000000000f00000000000000000f00000000000000000"
    "746573746500"
)

# A real C2S 0x48 move report (digest body "00a37f903a02c90a4e02").
POSITION_LOGICAL = "100048000000" + "00a37f903a02c90a4e02"
POSITION_PACKED = "00a37f903a02c90a"


def split_record(record: bytes) -> dict:
    """Profile character from one captured record, id/level zeroed out."""
    header = bytearray(record[:16])
    header[0:4] = b"\0" * 4
    header[5] = 0
    return {
        "id": int.from_bytes(record[0:4], "little"),
        "name": record[124:-1].decode("ascii"),
        "level": record[5],
        "header": bytes(header).hex(),
        "items": record[16:124].hex(),
    }


def entry_frames() -> list[str]:
    fixture = json.loads((FIXTURES / "world-pirke-npc.json").read_text())
    step = next(step for step in fixture
                if step.get("connection") == 2 and step.get("response_logical_frames"))
    return step["response_logical_frames"]


def tutorial_entry_frames() -> list[str]:
    fixture = json.loads((FIXTURES / "world-tutorial-npc.json").read_text())
    step = next(step for step in fixture
                if step.get("connection") == 2 and step.get("response_logical_frames"))
    return step["response_logical_frames"]


def spawn_map(frames: list[tuple[int, bytes]]) -> int:
    spawn = next(body for proto, body in frames if proto == 0x15)
    return int.from_bytes(spawn[38:40], "little")


class CharacterListBodyTest(unittest.TestCase):
    def test_rebuilds_the_captured_two_record_body(self):
        first = 9
        second = first + 127  # 16 header + 108 items + "Ab" + NUL
        characters = [split_record(C1_CHAR_LIST_BODY[first:second]),
                      split_record(C1_CHAR_LIST_BODY[second:])]
        self.assertEqual([c["name"] for c in characters], ["Ab", "Cde"])
        self.assertEqual([c["id"] for c in characters], [17, 36])
        self.assertEqual([c["level"] for c in characters], [23, 1])
        self.assertEqual(build_char_list_body(characters), C1_CHAR_LIST_BODY)

    def test_empty_list_is_nine_zero_bytes(self):
        self.assertEqual(build_char_list_body([]), b"\0" * 9)

    def test_record_template_defaults_are_full_size(self):
        self.assertEqual(len(DEFAULT_HEADER), 16)
        self.assertEqual(len(DEFAULT_ITEMS), 108)
        record = build_record({"id": 3, "name": "abc", "level": 7,
                               "header": DEFAULT_HEADER.hex(),
                               "items": DEFAULT_ITEMS.hex()})
        self.assertEqual(record[0:4], b"\x03\0\0\0")
        self.assertEqual(record[5], 7)
        self.assertTrue(record.endswith(b"abc\0"))


class RequestParseTest(unittest.TestCase):
    def test_create_name_from_recorded_body(self):
        self.assertEqual(parse_create_name(CREATE_BODY), "teste")

    def test_create_name_rejects_client_invalid_names(self):
        for name in (b"a", b"1abc", b"\x80bc", b"abcdefghij"):
            with self.subTest(name=name):
                body = b"\0" * 9 + name + b"\0"
                self.assertIsNone(parse_create_name(body))
        self.assertIsNone(parse_create_name(CREATE_BODY[:-1]))  # no NUL

    def test_select_id(self):
        self.assertEqual(parse_select_id(bytes.fromhex("1100000000")), 17)
        self.assertEqual(parse_select_id(bytes.fromhex("0100000000")), 1)
        self.assertIsNone(parse_select_id(b"\x01"))

    def test_step_opcode(self):
        self.assertEqual(step_opcode({"request_logical_hex": "060012000000"}), 0x12)
        self.assertEqual(
            step_opcode({"request_logical_hex": "0b00150000000100000000"}), 0x15)
        self.assertIsNone(step_opcode({"request_logical_hex": ""}))
        self.assertIsNone(step_opcode({}))

    def test_item_entry_roundtrip(self):
        entry = {"type": 1, "content": 5, "count": 30, "value8": 7,
                 "unique": 0, "payload": 9}
        encoded = encode_item_entry(entry)
        self.assertEqual(len(encoded), 24)
        self.assertEqual(encoded[20:], b"\0" * 4)
        self.assertEqual(decode_item_entry(encoded), entry)

    def test_owned_skill_block_roundtrip(self):
        ids = [31, 37, 43, 2356]
        block = encode_u16_list(ids, OWNED_SKILL_BLOCK_BYTES)
        self.assertEqual(len(block), OWNED_SKILL_BLOCK_BYTES)
        self.assertEqual(decode_u16_list(block), ids)
        with self.assertRaises(ValueError):
            encode_u16_list([1] * (OWNED_SKILL_BLOCK_BYTES // 2 + 1),
                            OWNED_SKILL_BLOCK_BYTES)


class PersistenceStateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.profile = Path(self.temp.name) / "profile"
        self.events = []
        self.worker_requests = []

        def build(options):
            self.worker_requests.append(options)
            return {"wire": b"WIRE"}

        self.build = build
        self.persistence = Persistence(self.profile / "state.json", build,
                                       self.events.append)

    def test_empty_profile_answers_the_list_request(self):
        replies = self.persistence.handle({"opcode": 0x12, "bodyHex": ""})
        self.assertEqual(replies, [("persist-char-list", b"WIRE")])
        request = self.worker_requests[-1]
        self.assertEqual(request["kind"], "encode")
        self.assertEqual(request["frames"][0]["proto"], 0x12)
        self.assertEqual(request["frames"][0]["body_hex"], "00" * 9)

    def test_create_then_relog_keeps_the_character(self):
        replies = self.persistence.handle(
            {"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.assertEqual([name for name, _ in replies], ["persist-char-create"])
        encoded = self.worker_requests[-1]["frames"][0]
        self.assertEqual(encoded["proto"], 0x13)
        self.assertEqual(bytes.fromhex(encoded["body_hex"]), CREATE_REPLY_BODY)
        self.assertEqual([(c["id"], c["name"], c["level"])
                          for c in self.persistence.characters],
                         [(1, "teste", 1)])
        self.assertTrue((self.profile / "state.json").is_file())

        reloaded = Persistence(self.profile / "state.json", self.build,
                               self.events.append)
        reloaded.handle({"opcode": 0x12, "bodyHex": ""})
        body = bytes.fromhex(self.worker_requests[-1]["frames"][0]["body_hex"])
        self.assertEqual(body[8], 1)          # count
        self.assertEqual(body[9:13], b"\x01\0\0\0")  # id
        self.assertTrue(body.endswith(b"teste\0"))

    def test_second_character_gets_the_next_id(self):
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        self.assertEqual([(c["id"], c["name"]) for c in self.persistence.characters],
                         [(1, "teste"), (2, "dua")])
        self.persistence.handle({"opcode": 0x12, "bodyHex": ""})
        body = bytes.fromhex(self.worker_requests[-1]["frames"][0]["body_hex"])
        self.assertEqual(body[8], 2)
        self.assertTrue(body.endswith(b"dua\0"))

    def test_name_check_and_session_frames(self):
        # 0x11 answers the recorded bare status byte; 0x1c mirrors the live
        # capture (same 5-byte body back) and then pushes the character list.
        self.assertFalse(self.persistence.claim({"opcode": 0x0B}))
        self.assertTrue(self.persistence.claim({"opcode": 0x11}))
        self.assertTrue(self.persistence.claim({"opcode": 0x14}))
        replies = self.persistence.handle({"opcode": 0x11,
                                           "bodyHex": "746573746500"})
        self.assertEqual([name for name, _ in replies], ["persist-name-check"])
        self.assertEqual(self.worker_requests[-1]["frames"],
                         [{"proto": 0x11, "body_hex": "00"}])
        replies = self.persistence.handle({"opcode": 0x1C,
                                           "bodyHex": "0000000000"})
        self.assertEqual([name for name, _ in replies], ["persist-session"])
        self.assertEqual([frame["proto"] for frame in self.worker_requests[-1]["frames"]],
                         [0x1C, 0x12])

    def test_delete_answers_like_the_live_server_and_drops_the_character(self):
        # C2S body recorded in runs 014853/102855: 00 01 + name twice.
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        replies = self.persistence.handle(
            {"opcode": 0x14, "bodyHex": "0001746573746500746573746500"})
        self.assertEqual([name for name, _ in replies],
                         ["persist-delete", "persist-char-list"])
        # Live S2C 0x14 body: u32 id, status 0, name NUL.
        delete_request = self.worker_requests[-2]["frames"]
        self.assertEqual(delete_request,
                         [{"proto": 0x14,
                           "body_hex": "0100000000746573746500"}])
        list_body = bytes.fromhex(
            self.worker_requests[-1]["frames"][0]["body_hex"])
        self.assertEqual(list_body[8], 1)  # count
        self.assertTrue(list_body.endswith(b"dua\0"))
        self.assertEqual([c["name"] for c in self.persistence.characters],
                         ["dua"])
        saved = json.loads((self.profile / "state.json").read_text())
        self.assertEqual([c["name"] for c in saved["characters"]], ["dua"])

    def test_delete_of_unknown_or_malformed_name_is_not_answered(self):
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        # Unknown name (well-formed body).
        self.assertEqual(self.persistence.handle(
            {"opcode": 0x14, "bodyHex": "00016475610064756100"}), [])
        # Only one name copy and no trailing NUL: malformed.
        self.assertEqual(self.persistence.handle(
            {"opcode": 0x14, "bodyHex": "00017465737465"}), [])
        # Both copies must agree.
        self.assertEqual(self.persistence.handle(
            {"opcode": 0x14, "bodyHex": "000174657374650064756100"}), [])
        kinds = [event["kind"] for event in self.events]
        self.assertIn("persist_delete_missing", kinds)
        self.assertIn("persist_delete_ignored", kinds)
        self.assertEqual([c["name"] for c in self.persistence.characters],
                         ["teste"])

    def test_deleting_the_selected_character_clears_the_selection(self):
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        self.persistence.handle({"opcode": 0x15, "bodyHex": "0200000000"})
        self.assertEqual(self.persistence.selected_character()["name"], "dua")
        self.persistence.handle(
            {"opcode": 0x14, "bodyHex": "00016475610064756100"})
        self.assertIsNone(self.persistence._selected_id)
        self.assertEqual(self.persistence.selected_character()["name"], "teste")

    def test_duplicate_create_keeps_the_existing_id(self):
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.assertEqual(len(self.persistence.characters), 1)
        self.assertEqual(self.persistence.characters[0]["id"], 1)

    def test_select_reply_is_reused_for_any_known_id(self):
        select_step = {"request_logical_hex": "0b00150000000100000000"}
        self.assertFalse(self.persistence.owns(select_step))
        self.persistence.set_select_frame(
            "1a000f00000050c30100000012efcdab3132372e302e302e3100")
        self.assertTrue(self.persistence.owns(select_step))
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        with self.persistence.lock:
            self.persistence.characters[1]["level"] = 5
        frame = {"opcode": 0x15, "bodyHex": "0200000000"}
        self.assertTrue(self.persistence.claim(frame))
        replies = self.persistence.handle(frame)
        self.assertEqual([name for name, _ in replies], ["persist-select"])
        self.assertEqual(self.worker_requests[-1]["frames"],
                         [{"proto": 0x0F,
                           "body_hex": "50c30100000012efcdab3132372e302e302e3100"}])
        self.assertEqual(self.persistence.character_level(), 5)

    def test_select_logs_whether_the_id_is_known(self):
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.persistence.handle({"opcode": 0x15, "bodyHex": "0100000000"})
        self.persistence.handle({"opcode": 0x15, "bodyHex": "0900000000"})
        selects = [e for e in self.events if e["kind"] == "persist_select"]
        self.assertEqual([(e["id"], e["known"]) for e in selects],
                         [(1, True), (9, False)])

    def test_filter_steps_drops_create_flow_only_after_a_character_exists(self):
        steps = [
            {"request_logical_hex": "060012000000"},
            {"request_logical_hex": "0c0011000000746573746500"},
            {"request_logical_hex": "150013000000000000000000000000746573746500"},
            {"request_logical_hex": "0b00150000000100000000"},
        ]
        self.assertEqual(self.persistence.filter_steps(steps), steps)
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        filtered = self.persistence.filter_steps(steps)
        self.assertEqual([step_opcode(step) for step in filtered], [0x12, 0x15])

    def test_v1_profile_migrates_without_world(self):
        self.profile.mkdir(parents=True)
        state = {"version": 1, "characters": [
            {"id": 1, "name": "teste", "level": 1,
             "header": DEFAULT_HEADER.hex(), "items": DEFAULT_ITEMS.hex()}]}
        (self.profile / "state.json").write_text(json.dumps(state))
        loaded = load_state(self.profile / "state.json")
        self.assertEqual(loaded["version"], 3)
        self.assertIsNone(loaded["characters"][0]["world"])
        self.assertEqual(len(loaded["characters"]), 1)

    def test_v2_shared_world_migrates_to_the_first_character(self):
        self.profile.mkdir(parents=True)
        state = {"version": 2,
                 "characters": [
                     {"id": 1, "name": "teste", "level": 1,
                      "header": DEFAULT_HEADER.hex(), "items": DEFAULT_ITEMS.hex()},
                     {"id": 2, "name": "dua", "level": 1,
                      "header": DEFAULT_HEADER.hex(), "items": DEFAULT_ITEMS.hex()}],
                 "world": {"gold": 7, "position": "006e3b4046066603"}}
        (self.profile / "state.json").write_text(json.dumps(state))
        loaded = load_state(self.profile / "state.json")
        self.assertEqual(loaded["characters"][0]["world"]["gold"], 7)
        self.assertIsNone(loaded["characters"][1]["world"])

    def test_unsupported_profile_version_is_rejected(self):
        self.profile.mkdir(parents=True)
        (self.profile / "state.json").write_text(json.dumps(
            {"version": 99, "characters": []}))
        with self.assertRaises(ValueError):
            Persistence(self.profile / "state.json", self.build,
                        self.events.append)


class WorldRestoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.profile = Path(self.temp.name) / "profile"
        self.frames = entry_frames()
        self.requests = []
        self.events = []

        def build(options):
            self.requests.append(options)
            return {"wire": b"WIRE"}

        self.persistence = Persistence(self.profile / "state.json", build,
                                       self.events.append)
        self.persistence.set_entry_frames(self.frames)
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})

    def test_spawn_quest_slots_are_zeroed(self):
        # The recorded template spawn carries live quest rows in Blok2
        # (body+776); the Qeon client renders them as stale slots and
        # crashes on detail click. _patch_spawn must zero the 20-slot
        # table (600 B) while leaving the rest of Blok2 intact.
        spawn = next(body for proto, body in self.recorded_frames()
                     if proto == 0x15)
        body = bytearray(spawn)
        body[776:776 + 600] = b"\x34\x08" + bytes(598)  # stale row 2100 in slot 0
        patched = self.persistence._patch_spawn(bytes(body), False)
        self.assertEqual(patched[776:776 + 600], bytes(600))
        self.assertEqual(patched[776 + 600:1800], bytes(body)[776 + 600:1800])

    def recorded_frames(self) -> list[tuple[int, bytes]]:
        frames = []
        for frame_hex in self.frames:
            raw = bytes.fromhex(frame_hex)
            frames.append((int.from_bytes(raw[2:4], "little"), raw[6:]))
        return frames

    def test_entry_before_a_world_exists_keeps_recorded_frames(self):
        self.assertFalse(self.persistence.has_world())
        replies = self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.assertEqual([name for name, _ in replies], ["persist-tutorial-entry"])
        sent = [(frame["proto"], bytes.fromhex(frame["body_hex"]))
                for frame in self.requests[-1]["frames"]]
        # No saved world: the tutorial template (level 70, position) is kept;
        # only the identity fields are rewritten (same character 1 here),
        # and the template's quest slots are zeroed (Blok2 table).
        expected = []
        for proto, body in self.recorded_frames():
            if proto == 0x15 and len(body) > 776:
                body = bytearray(body)
                body[776:min(len(body), 1376)] = bytes(
                    min(len(body), 1376) - 776)
            expected.append((proto, bytes(body)))
        self.assertEqual(sent, expected)
        entry_step = {"request_logical_hex": "2a000b000000" + "00" * 37}
        self.assertTrue(self.persistence.owns(entry_step))

    def test_character_created_this_session_enters_the_tutorial(self):
        # Regression (run interactive-20261209-033939): the startup fixture
        # was Pirke because every profile character already had a world, and
        # a character created afterwards entered Pirke too. With tutorial
        # frames loaded, the per-character choice at 0x0b must send the new
        # character to map 36 while a saved character keeps its world.
        self.persistence.set_tutorial_entry_frames(tutorial_entry_frames())
        self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.persistence.snapshot()  # teste now has a saved world
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        self.persistence.handle({"opcode": 0x15, "bodyHex": "0200000000"})
        self.assertFalse(self.persistence.has_world())
        replies = self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.assertEqual([name for name, _ in replies],
                         ["persist-tutorial-entry"])
        sent = [(frame["proto"], bytes.fromhex(frame["body_hex"]))
                for frame in self.requests[-1]["frames"]]
        self.assertEqual(spawn_map(sent), 36)
        spawn = next(body for proto, body in sent if proto == 0x15)
        self.assertEqual(int.from_bytes(spawn[:4], "little"), 2)
        self.assertTrue(spawn.endswith(b"dua\0"))
        # The saved character still enters through the startup entry.
        self.persistence.handle({"opcode": 0x15, "bodyHex": "0100000000"})
        self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        sent = [(frame["proto"], bytes.fromhex(frame["body_hex"]))
                for frame in self.requests[-1]["frames"]]
        self.assertEqual(spawn_map(sent), 97)

    def test_snapshot_keeps_position_wallet_bag_and_skills(self):
        shop = SimpleNamespace(
            gold=1234, cash=5678,
            headers=[{"type": 40, "content": 1, "count": 1, "value8": 0,
                      "unique": 0, "payload": 0}],
            slots={5: {"type": 1, "content": 101, "count": 3, "value8": 0,
                       "unique": 0, "payload": 0}},
            cash_slots={})
        self.persistence.handle({"opcode": 0x48, "bodyHex": POSITION_PACKED + "4e02",
                                 "logicalHex": POSITION_LOGICAL})
        self.persistence.snapshot(shop)
        world = self.persistence.world
        self.assertEqual(world["position"], POSITION_PACKED)
        self.assertEqual((world["gold"], world["cash"]), (1234, 5678))
        self.assertEqual(world["slots"]["5"]["content"], 101)
        self.assertEqual(world["headers"][0]["type"], 40)
        # No owned list was saved yet, so the entry's own list is adopted.
        self.assertTrue(world["owned_skills"])

    def test_restore_patches_only_profile_owned_bytes(self):
        shop = SimpleNamespace(
            gold=1234, cash=5678, headers=[],
            slots={5: {"type": 1, "content": 101, "count": 3, "value8": 0,
                       "unique": 0, "payload": 0}},
            cash_slots={})
        self.persistence.handle({"opcode": 0x48, "bodyHex": POSITION_PACKED + "4e02",
                                 "logicalHex": POSITION_LOGICAL})
        self.persistence.snapshot(shop)
        with self.persistence.lock:
            self.persistence.world["owned_skills"] = [31, 37, 43]
        replies = self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.assertEqual(replies, [("persist-world-entry", b"WIRE")])
        sent = [(frame["proto"], bytes.fromhex(frame["body_hex"]))
                for frame in self.requests[-1]["frames"]]
        recorded = self.recorded_frames()

        # The entry keeps its recorded frame order and length; only the spawn
        # position and the owned-skill list change in place.
        self.assertEqual(len(sent), len(recorded) + 2)
        differing = [index for index, ((proto, body), (old_proto, old_body))
                     in enumerate(zip(sent, recorded))
                     if (proto, body) != (old_proto, old_body)]
        self.assertEqual(len(differing), 2)
        spawn_diff, owned_diff = differing
        proto, body = sent[spawn_diff]
        self.assertEqual(proto, 0x15)
        expected = bytearray(recorded[spawn_diff][1])
        expected[40:48] = bytes.fromhex(POSITION_PACKED)
        expected[21:23] = (1).to_bytes(2, "little")  # profile level
        expected[776:1376] = bytes(600)  # template quest slots zeroed
        self.assertEqual(body, bytes(expected))
        proto, body = sent[owned_diff]
        self.assertEqual((proto, body[0]), (0x16, OWNED_SKILL_SUBTYPE))
        self.assertEqual(decode_u16_list(body[1:1 + OWNED_SKILL_BLOCK_BYTES]),
                         [31, 37, 43])

        # Two appended syncs: storage (gold + item) and the cash push.
        storage = next(body for proto, body in sent[len(recorded):]
                       if proto == 0x16)
        self.assertEqual(int.from_bytes(storage[1:9], "little"), 1234)
        slot = 9 + (5 + 5) * 24  # 5 page headers, then bag slot 5
        self.assertEqual(decode_item_entry(storage[slot:slot + 24])["content"], 101)
        cash = next(body for proto, body in sent[len(recorded):]
                    if proto == 0x01)
        self.assertEqual(int.from_bytes(cash[3:7], "little"), 5678)

    def test_second_character_spawn_carries_its_own_identity(self):
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        self.persistence.handle({"opcode": 0x15, "bodyHex": "0200000000"})
        self.persistence.handle({"opcode": 0x48, "bodyHex": POSITION_PACKED + "4e02",
                                 "logicalHex": POSITION_LOGICAL})
        self.persistence.snapshot()
        replies = self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.assertEqual(replies, [("persist-world-entry", b"WIRE")])
        sent = [(frame["proto"], bytes.fromhex(frame["body_hex"]))
                for frame in self.requests[-1]["frames"]]
        spawn = next(body for proto, body in sent if proto == 0x15)
        self.assertEqual(int.from_bytes(spawn[:4], "little"), 2)
        self.assertTrue(spawn.endswith(b"dua\0"))

    def test_resume_entry_carries_the_selected_character_id(self):
        # Run 20261210-065143: character "fyp" (id 2) returned to select
        # and re-entered its saved map 4, but the generated resume entry
        # carried the builder-default characterId 1. The client stayed
        # on the selection screen (spawn identity != selected character)
        # while the zone scene and its mobs loaded behind it. The resume
        # request must name the selected character, and awaiting_world
        # must bracket select -> entry for the accept-loop role choice.
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        self.persistence.handle({"opcode": 0x15, "bodyHex": "0200000000"})
        self.assertTrue(self.persistence.awaiting_world)
        self.persistence.characters[1]["world"] = {
            "map_id": 4, "position": POSITION_PACKED}
        replies = self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.assertEqual([name for name, _ in replies], ["persist-map-resume"])
        self.assertFalse(self.persistence.awaiting_world)
        request = self.requests[-1]
        self.assertEqual(request["kind"], "entry")
        self.assertEqual(request["mapId"], 4)
        self.assertEqual(request["characterId"], 2)
        self.assertEqual(request["name"], "dua")
        # Egress-born Lv1 resume carries the novice head, not the
        # Lv70 template stats (live-caught 10 Des: class stayed Bloodier).
        self.assertEqual((request["job"], request["hp"], request["mp"]), (1, 160, 50))
        self.assertEqual(request["owned"], [])
        self.assertEqual(request["statHead"], [2, 2, 2, 2, 2, 0, 0, 4])

    def test_leave_world_request_closes_the_session(self):
        self.persistence.snapshot()
        self.assertFalse(self.persistence.close_requested)
        self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        # Live flow: 0x1c on the world conn is swallowed (no reply
        # there) and immediately arms the close + queues the
        # 0x1c+char-list push for a LOGIN connection. It must not
        # wait for a trailing 0x01: the Qeon client never sends one
        # (user run 20261210-064211) and the old gating hung it.
        replies = self.persistence.handle({"opcode": 0x1C, "bodyHex": "0000000000"})
        self.assertEqual(replies, [])
        self.assertTrue(self.persistence.close_requested)
        # A trailing 0x01 (comparison clients send one ~200 ms later) is
        # swallowed and leaves the queued push untouched.
        replies = self.persistence.handle({"opcode": 0x01, "bodyHex": "00000000"})
        self.assertEqual(replies, [])
        wire = self.persistence.take_pending_leave_push()
        self.assertIsNotNone(wire)
        self.assertIsNone(self.persistence.take_pending_leave_push())

    def test_return_to_select_before_world_keeps_the_session(self):
        replies = self.persistence.handle({"opcode": 0x1C, "bodyHex": "0000000000"})
        self.assertEqual([name for name, _ in replies], ["persist-session"])
        self.assertFalse(self.persistence.close_requested)

    def test_entry_request_is_claimed_once_a_character_is_selected(self):
        self.assertTrue(self.persistence.claim(
            {"opcode": 0x0B, "bodyHex": "01000000" + "0000"}))
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_2_BODY.hex()})
        self.assertTrue(self.persistence.claim(
            {"opcode": 0x0B, "bodyHex": "02000000" + "0000"}))

    def test_reloaded_profile_owns_the_entry_step(self):
        self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.persistence.snapshot()
        reloaded = Persistence(self.profile / "state.json", lambda o: {"wire": b"W"},
                               lambda event: None)
        reloaded.set_entry_frames(self.frames)
        self.assertTrue(reloaded.has_world())
        self.assertTrue(reloaded.owns(
            {"request_logical_hex": "2a000b000000" + "00" * 37}))

    def test_xp_loss_reduces_world_exp(self):
        with self.persistence.lock:
            self.persistence.characters[0]["world"] = {"owned_skills": [], "exp": 500}
        self.persistence.record_xp_loss(120)
        self.assertEqual(self.persistence.world["exp"], 380)
        self.persistence.record_xp_loss(0)  # no-op, no world created
        self.assertEqual(self.persistence.world["exp"], 380)
        self.assertTrue(any(event["kind"] == "persist_xp_loss"
                            and event["amount"] == 120 for event in self.events))

    @unittest.skipUnless(TABLES_PRESENT, TABLES_SKIP)
    def test_level_up_updates_record_exp_and_sp(self):
        self.persistence.handle({"opcode": 0x13, "bodyHex": CREATE_BODY.hex()})
        self.assertEqual(self.persistence.record_level_up(3, 55), 400)
        self.assertEqual(self.persistence.characters[0]["level"], 3)
        self.assertEqual(self.persistence.world["exp"], 55)
        # list_level.xtb row 2 (2 -> 3) grants 1 SP; entry SP is 399.
        self.assertEqual(self.persistence.world["sp"], 400)
        saved = json.loads((self.profile / "state.json").read_text())
        self.assertEqual(saved["characters"][0]["level"], 3)
        self.assertTrue(any(event["kind"] == "persist_level_up"
                            and event["sp_gain"] == 1 for event in self.events))

    def test_snapshot_records_the_session_map(self):
        map_state = {"map_id": None}
        persistence = Persistence(self.profile / "state.json", lambda o: {"wire": b"W"},
                                  self.events.append, map_state=map_state)
        persistence.set_entry_frames(self.frames)
        persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        map_state["map_id"] = 4  # a warp moved the session to another map
        persistence.snapshot()
        self.assertEqual(persistence.world["map_id"], 4)

    @unittest.skipUnless(TABLES_PRESENT, TABLES_SKIP)
    def test_learn_skill_updates_sp_owned_gold_and_replies(self):
        # C2S 0x61 "96 <row u16>"; row 1948 = sk_m_act_Heal_01, SP cost 2.
        # Entry 0x15 carries level 70 and 399 SP, so fee = 30*70^2.
        self.persistence.shop = SimpleNamespace(gold=1_000_000)
        replies = self.persistence.handle({"opcode": 0x61,
                                           "bodyHex": "969c07"})
        self.assertEqual(replies, [("persist-learn-skill", b"WIRE"),
                                   ("persist-sp", b"WIRE")])
        learn_request = next(r for r in self.requests if r.get("kind") == "learn-skill")
        self.assertEqual(learn_request, {"kind": "learn-skill", "level": 70,
                                         "row": 1948, "sp": 397, "fee": 147000})
        sp_request = next(r for r in self.requests if r.get("kind") == "sp")
        self.assertEqual(sp_request, {"kind": "sp", "sp": 397})
        self.assertEqual(self.persistence.world["sp"], 397)
        self.assertIn(1948, self.persistence.world["owned_skills"])
        self.assertEqual(self.persistence.shop.gold, 853000)

        # Re-learning the same row is refused without touching the state.
        self.assertEqual(self.persistence.handle({"opcode": 0x61,
                                                  "bodyHex": "969c07"}), [])
        self.assertEqual(self.persistence.world["sp"], 397)
        self.assertTrue(any(event["kind"] == "persist_learn_owned"
                            for event in self.events))

    @unittest.skipUnless(TABLES_PRESENT, TABLES_SKIP)
    def test_learn_skill_refusals_keep_state(self):
        self.persistence.shop = SimpleNamespace(gold=1_000_000)
        # Unknown row.
        self.assertEqual(self.persistence.handle({"opcode": 0x61,
                                                  "bodyHex": "96ff7f"}), [])
        # Not enough SP: row 1558 costs 2, profile SP forced to 1.
        with self.persistence.lock:
            self.persistence.characters[0]["world"] = {"owned_skills": [], "sp": 1}
        self.assertEqual(self.persistence.handle({"opcode": 0x61,
                                                  "bodyHex": "961606"}), [])
        self.assertEqual(self.persistence.world["sp"], 1)
        self.assertEqual(self.persistence.shop.gold, 1_000_000)
        kinds = {event["kind"] for event in self.events}
        self.assertIn("persist_learn_unknown_row", kinds)
        self.assertIn("persist_learn_no_sp", kinds)

    def test_position_is_not_restored_into_a_different_map(self):
        # Run 1 ended in Chico Beach (map 4) after a warp scroll; the Pirke
        # entry (map 97) must not place the character at those coordinates.
        # Only the generated resume entry is sent: stacking the recorded
        # entry and the resume entry in one flush crashed the client
        # during the second zone load (manual session 053313).
        shop = SimpleNamespace(gold=1234, cash=5678, headers=[], slots={},
                               cash_slots={})
        self.persistence.handle({"opcode": 0x48, "bodyHex": POSITION_PACKED + "4e02",
                                 "logicalHex": POSITION_LOGICAL})
        self.persistence.snapshot(shop)
        with self.persistence.lock:
            self.persistence.world["map_id"] = 4
        replies = self.persistence.handle({"opcode": 0x0b, "bodyHex": "00" * 38})
        self.assertEqual([name for name, _ in replies],
                         ["persist-map-resume"])
        entry_request = next(r for r in self.requests if r.get("kind") == "entry")
        self.assertEqual(entry_request["mapId"], 4)
        self.assertEqual(entry_request["level"], 1)
        self.assertEqual(entry_request["position"],
                         {"x": 16337, "y": 5522, "z": 9129, "heading": 256})
        self.assertTrue(any(event["kind"] == "persist_position_foreign_map"
                            and event["saved_map"] == 4 and event["entry_map"] == 97
                            for event in self.events))


class StartResolutionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.profile = Path(self.temp.name) / "profile"

    def write_characters(self, characters: list[dict]) -> None:
        self.profile.mkdir(parents=True)
        (self.profile / "state.json").write_text(json.dumps(
            {"version": 3, "characters": characters}))

    def character(self, character_id: int, world: dict | None) -> dict:
        return {"id": character_id, "name": f"c{character_id}", "level": 1,
                "header": DEFAULT_HEADER.hex(), "items": DEFAULT_ITEMS.hex(),
                "world": world}

    def test_explicit_start_wins(self):
        self.assertEqual(resolve_start("pirke", self.profile), "pirke")
        self.assertEqual(resolve_start("tutorial", self.profile), "tutorial")

    def test_empty_profile_starts_the_tutorial(self):
        self.assertEqual(resolve_start(None, self.profile), "tutorial")

    def test_profile_with_a_new_character_starts_the_tutorial(self):
        self.write_characters([self.character(1, {"map_id": 97}),
                               self.character(2, None)])
        self.assertEqual(resolve_start(None, self.profile), "tutorial")

    def test_profile_with_worlds_only_stays_in_pirke(self):
        self.write_characters([self.character(1, {"map_id": 97})])
        self.assertEqual(resolve_start(None, self.profile), "pirke")

    def test_no_profile_stays_in_pirke(self):
        self.assertEqual(resolve_start(None, None), "pirke")


if __name__ == "__main__":
    unittest.main()
