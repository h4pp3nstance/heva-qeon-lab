"""Transcript responder must never depend on recv boundaries."""

from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.common.fixture_peer import FixturePeer, FrameLog, load_steps  # noqa: E402


class FixturePeerTest(unittest.TestCase):
    def setUp(self):
        self.steps = [
            {"request_hex": "010203", "response_hex": "aabb"},
            {"request_hex": "0405", "response_hex": "ccdd"},
        ]

    def test_coalesced(self):
        peer = FixturePeer(self.steps)
        self.assertEqual(peer.feed(bytes.fromhex("0102030405")), [(1, b"\xaa\xbb"), (2, b"\xcc\xdd")])

    def test_every_split(self):
        stream = bytes.fromhex("0102030405")
        for split in range(len(stream) + 1):
            with self.subTest(split=split):
                peer = FixturePeer(self.steps)
                replies = peer.feed(stream[:split]) + peer.feed(stream[split:])
                self.assertEqual(replies, [(1, b"\xaa\xbb"), (2, b"\xcc\xdd")])

    def test_byte_at_a_time(self):
        peer = FixturePeer(self.steps)
        replies = []
        for byte in bytes.fromhex("0102030405"):
            replies.extend(peer.feed(bytes([byte])))
        self.assertEqual(replies, [(1, b"\xaa\xbb"), (2, b"\xcc\xdd")])

    def test_partial_does_not_reply(self):
        self.assertEqual(FixturePeer(self.steps).feed(b"\x01\x02"), [])

    def test_unknown_prefix_rejected(self):
        with self.assertRaisesRegex(ValueError, "step 1"):
            FixturePeer(self.steps).feed(b"\xff")

    def test_second_step_mismatch_rejected(self):
        peer = FixturePeer(self.steps)
        self.assertEqual(peer.feed(b"\x01\x02\x03"), [(1, b"\xaa\xbb")])
        with self.assertRaisesRegex(ValueError, "step 2"):
            peer.feed(b"\x04\xff")

    def test_trailing_unknown_after_final_step_is_not_interpreted(self):
        peer = FixturePeer(self.steps[:1])
        self.assertEqual(peer.feed(b"\x01\x02\x03\xff"), [(1, b"\xaa\xbb")])
        self.assertEqual(peer.feed(b"\x01\x02\x03"), [])
        self.assertEqual(peer.pending, b"")

    def test_observed_fixture(self):
        path = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "version-handshake.json"
        steps = load_steps(path)
        peer = FixturePeer(steps)
        wire = bytes.fromhex(steps[0]["request_hex"])
        for byte in wire[:-1]:
            self.assertEqual(peer.feed(bytes([byte])), [])
        self.assertEqual(peer.feed(wire[-1:]), [(1, bytes.fromhex(steps[0]["response_hex"]))])

    def test_logical_only_fixture_loads_but_exact_mode_rejects(self):
        raw = [{"request_logical_hex": "060012000000", "response_hex": "aabb"}]
        with patch.object(Path, "read_text", return_value=json.dumps(raw)):
            self.assertEqual(load_steps(Path("unused")), raw)
        with self.assertRaisesRegex(ValueError, "Exact-wire"):
            FixturePeer(raw)

    def test_loader_rejects_missing_or_empty_fields(self):
        for raw in ([], {}, {"response_hex": "aabb"},
                    {"request_hex": "01"},
                    {"request_hex": "", "request_logical_hex": "06", "response_hex": "01"}):
            with self.subTest(raw=raw), patch.object(Path, "read_text", return_value=json.dumps(raw)):
                with self.assertRaises(ValueError):
                    load_steps(Path("unused"))

    def test_loader_accepts_an_explicitly_empty_response_as_absorb_only(self):
        # Empty response_hex is a documented absorb-only step (keys 0x4e/0x23
        # after world entry): the request still has to match, nothing is sent.
        raw = [{"request_logical_hex": "060023000000", "response_hex": ""}]
        with patch.object(Path, "read_text", return_value=json.dumps(raw)):
            self.assertEqual(load_steps(Path("unused")), raw)

    def test_loader_rejects_non_hex_bytes(self):
        raw = {"request_logical_hex": "xyz", "response_hex": "01"}
        with patch.object(Path, "read_text", return_value=json.dumps(raw)):
            with self.assertRaises(ValueError):
                load_steps(Path("unused"))

    def test_loader_rejects_invalid_explicit_indices(self):
        for value in (-1, 512, 1.5, True, "1"):
            raw = {"request_logical_hex": "06", "response_hex": "01", "request_packet_index": value}
            with self.subTest(value=value), patch.object(Path, "read_text", return_value=json.dumps(raw)):
                with self.assertRaisesRegex(ValueError, "request_packet_index"):
                    load_steps(Path("unused"))

    def test_loader_rejects_invalid_connections(self):
        for value in (0, 17, 1.5, True, "1"):
            raw = {"request_logical_hex": "06", "response_hex": "01", "connection": value}
            with self.subTest(value=value), patch.object(Path, "read_text", return_value=json.dumps(raw)):
                with self.assertRaisesRegex(ValueError, "connection"):
                    load_steps(Path("unused"))

    def test_loader_accepts_explicit_followup_connection(self):
        raw = {"request_logical_hex": "06000b000000", "response_hex": "01", "connection": 2}
        with patch.object(Path, "read_text", return_value=json.dumps(raw)):
            self.assertEqual(load_steps(Path("unused")), [raw])


class FrameLogTest(unittest.TestCase):
    """Readable C2S frame records: opcode + body hex per decoded frame."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "frames-2.jsonl"

    @staticmethod
    def frame(opcode=0x50, body="0300"):
        return {"opcode": opcode, "bodyHex": body, "logicalHex": "080050000000" + body,
                "wireBytes": 8, "index": 3, "checksumValid": True}

    def test_writes_one_readable_json_record_per_frame(self):
        log = FrameLog(self.path)
        self.addCleanup(log.close)
        first = log.write(2, self.frame())
        log.write(2, self.frame(0x01, "f0060001000000"))
        lines = self.path.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0]), first)
        self.assertEqual(first, {"connection": 2, "opcode": 0x50, "opcode_hex": "0x50",
                                 "body_hex": "0300", "logical_hex": "0800500000000300",
                                 "wire_bytes": 8})
        self.assertEqual(json.loads(lines[1])["opcode_hex"], "0x01")

    def test_is_flushed_for_a_live_session(self):
        log = FrameLog(self.path)
        self.addCleanup(log.close)
        log.write(2, self.frame())
        # No close(): a manual session must be readable while the server runs.
        self.assertEqual(json.loads(self.path.read_text())["body_hex"], "0300")

    def test_rejects_a_frame_without_an_opcode(self):
        log = FrameLog(self.path)
        self.addCleanup(log.close)
        with self.assertRaisesRegex(ValueError, "opcode"):
            log.write(2, {"bodyHex": "0300"})
        with self.assertRaises(ValueError):
            log.write(2, self.frame(0x10000))
        self.assertEqual(self.path.read_text(), "")

    def test_close_is_idempotent(self):
        log = FrameLog(self.path)
        log.close()
        log.close()

    def test_refuses_to_overwrite_an_existing_log(self):
        self.path.write_text("")
        with self.assertRaises(FileExistsError):
            FrameLog(self.path)


if __name__ == "__main__":
    unittest.main()
