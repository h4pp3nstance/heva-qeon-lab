"""Stream/transcript state tests with a synthetic length-delimited codec.

Game-codec behavior is tested separately by wire_codec.test.cjs.
"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from labserver.common.codec_peer import DecodedPeer  # noqa: E402


class MemoryPeer(DecodedPeer):
    def __init__(self, steps):
        self.steps = steps
        self.step = 0
        self.last_index = None
        self.pending = bytearray()
        self.frames = []
        self.on_frame = self.frames.append

    def query(self, index):
        if self.pending[0] != index:
            raise ValueError("Wrong synthetic index")
        size = self.pending[1]
        if len(self.pending) < size:
            return None
        return {"index": index, "wireBytes": size, "logicalHex": self.pending[2:size].hex()}


class DecodedPeerTest(unittest.TestCase):
    def setUp(self):
        self.first = b"\0\x07abcde"
        self.second = b"\x01\x07fghij"
        self.steps = [
            {"request_logical_hex": b"abcde".hex(), "response_hex": "aabb"},
            {"request_logical_hex": b"fghij".hex(), "response_hex": "ccdd"},
        ]

    def test_every_tcp_split_and_coalescing(self):
        wire = self.first + self.second
        for split in range(len(wire) + 1):
            with self.subTest(split=split):
                peer = MemoryPeer(self.steps)
                replies = peer.feed(wire[:split]) + peer.feed(wire[split:])
                self.assertEqual(replies, [(1, b"\xaa\xbb"), (2, b"\xcc\xdd")])
                self.assertEqual([f["index"] for f in peer.frames], [0, 1])
                self.assertEqual(peer.pending, b"")

    def test_incomplete_waits(self):
        peer = MemoryPeer(self.steps)
        self.assertEqual(peer.feed(self.first[:-1]), [])
        self.assertEqual(peer.frames, [])
        self.assertEqual(peer.feed(self.first[-1:]), [(1, b"\xaa\xbb")])

    def test_plus_two_index_candidate(self):
        peer = MemoryPeer(self.steps)
        peer.feed(self.first)
        self.assertEqual(peer.feed(b"\x02" + self.second[1:]), [(2, b"\xcc\xdd")])
        self.assertEqual(peer.last_index, 2)

    def test_wrong_logical_body_never_replies(self):
        peer = MemoryPeer(self.steps)
        with self.assertRaisesRegex(RuntimeError, "Unknown logical"):
            peer.feed(b"\0\x07wrong")
        self.assertEqual(peer.step, 0)

    def test_unknown_index_rejected(self):
        peer = MemoryPeer(self.steps)
        with self.assertRaisesRegex(RuntimeError, "candidate indices"):
            peer.feed(b"\x05\x07abcde")

    def test_explicit_captured_index_reset(self):
        steps = [self.steps[0], {**self.steps[1], "request_packet_index": 1}]
        peer = MemoryPeer(steps)
        peer.feed(self.first)
        peer.last_index = 7
        self.assertEqual(peer.feed(self.second), [(2, b"\xcc\xdd")])
        self.assertEqual(peer.last_index, 1)

    def test_index_reset_not_inferred_for_unknown_step(self):
        peer = MemoryPeer(self.steps)
        peer.feed(self.first)
        peer.last_index = 7
        with self.assertRaisesRegex(RuntimeError, "candidate indices"):
            peer.feed(self.second)

    def test_after_transcript_continues_recording(self):
        peer = MemoryPeer(self.steps[:1])
        self.assertEqual(peer.feed(self.first + self.second), [(1, b"\xaa\xbb")])
        self.assertEqual(len(peer.frames), 2)


if __name__ == "__main__":
    unittest.main()
