"""Session digest builder, writer, and CLI behavior on synthetic runs."""

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
from session_digest import (build_digest, find_latest, main,  # noqa: E402
                            render_markdown, write_digest)

VERSION_WIRE = "c1c3086505e425b95ebbb16352c6ab1eb270e95b"
ACK_WIRE = "c2c30861199535b85ebbb1"


def decoded_result(index, wire, frames, *, partial=False):
    size = len(wire) // 2
    return {
        "id": index,
        "source": "stub",
        "bytes": size,
        "decoded_bytes": size - 1 if partial else size,
        "undecodable_at": None,
        "frames": frames,
    }


def frame(proto_hex, size, body_hex="", summary=None):
    return {"proto": int(proto_hex, 16), "proto_hex": proto_hex, "size": size,
            "body_hex": body_hex, "body_bytes": len(body_hex) // 2,
            "truncated": False, "summary": summary}


def stub_ok(index, wire, *, partial=False):
    return decoded_result(index, wire, [frame("0x8", 20, "aa")], partial=partial)


class RunBuilder:
    def __init__(self, run: Path):
        self.run = run
        self.run.mkdir(parents=True, exist_ok=True)

    def summary(self, payload):
        (self.run / "summary.json").write_text(json.dumps(payload))
        return self

    def frames(self, conn, records):
        (self.run / f"frames-{conn}.jsonl").write_text(
            "".join(json.dumps(record) + "\n" for record in records))
        return self

    def jsonl(self, name, records):
        (self.run / name).write_text(
            "".join(json.dumps(record) + "\n" for record in records))
        return self

    def bin_file(self, name, data: bytes):
        (self.run / name).write_bytes(data)
        return self

    def screenshot(self, name):
        (self.run / name).write_bytes(b"")
        return self


class DigestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_probe_shape_and_decoder_batching(self):
        builder = RunBuilder(self.base / "probe-01").summary({
            "reply_mode": "decoded",
            "executable_sha256": "a" * 64,
            "elapsed_seconds": 12.5,
            "connections": [{"id": 1, "peer": ["127.0.0.1", 4000], "bytes": 19},
                            {"id": 2, "peer": None, "bytes": 157}],
            "screenshots": [{"file": "screen-final.png", "returncode": 0}],
            "events": [
                {"kind": "decoded", "connection": 1, "opcode": 3, "bodyHex": "aa",
                 "wireBytes": 19, "seconds": 1.0},
                {"kind": "decoded", "connection": 2, "opcode": 81,
                 "bodyHex": "0402000100000000", "wireBytes": 15, "seconds": 2.0},
                {"kind": "sent", "connection": 1, "step": 1, "bytes": 20,
                 "hex": VERSION_WIRE, "seconds": 1.1},
                {"kind": "sent", "connection": 2, "step": "use", "bytes": 44,
                 "hex": ACK_WIRE, "seconds": 2.1},
                {"kind": "use", "container": 4, "slot": 2,
                 "item": {"type": 4, "content": 618, "count": 1},
                 "count_before": 1, "count_after": 0, "seconds": 2.2},
                {"kind": "use_deduplicated", "slot": 2, "seconds": 2.3},
                {"kind": "windows", "windows": [], "seconds": 0.5},
            ],
        })
        builder.jsonl("uses.jsonl", [{"kind": "use", "slot": 2}])
        builder.jsonl("purchases.jsonl", [{"kind": "purchase", "row": 3}])
        builder.screenshot("screen-final.png")

        seen = {}

        def decoder(blobs):
            seen["blobs"] = blobs
            return [decoded_result(0, VERSION_WIRE,
                                   [frame("0x8", 20, "1000000000484556410001000000")]),
                    decoded_result(1, ACK_WIRE, [frame("0xc", 11, "0001000000")])]

        digest = build_digest(builder.run, decoder=decoder)
        self.assertEqual(seen["blobs"], [VERSION_WIRE, ACK_WIRE])
        self.assertEqual(digest["digest"], 1)
        self.assertEqual(digest["run"]["kind"], "probe")
        self.assertEqual(digest["run"]["reply_mode"], "decoded")
        self.assertIn("does not record the fixture path", " ".join(digest["run"]["notes"]))

        conn1, conn2 = digest["connections"]
        self.assertEqual(conn1["by_opcode"], {"0x03": 1})
        self.assertEqual(conn1["c2s_bytes"], 19)
        self.assertEqual(conn2["by_opcode"], {"0x51": 1})
        self.assertEqual(conn2["c2s_bytes"], 157)
        self.assertEqual(conn2["s2c"]["frames_total"], 1)
        self.assertEqual(conn2["s2c"]["by_proto"], {"0xc": 1})
        self.assertEqual(conn2["s2c"]["decode"], "ok")
        self.assertFalse(conn2["s2c"]["partial"])
        self.assertEqual(digest["screenshots"], ["screen-final.png"])
        self.assertEqual(len(digest["uses"]), 1)
        self.assertEqual(len(digest["purchases"]), 1)
        timeline = "\n".join(digest["timeline"])
        self.assertIn("c2s conn=1 0x03 aa", timeline)
        self.assertIn("use_deduplicated", timeline)
        anomaly_kinds = [item["kind"] for item in digest["anomalies"]]
        self.assertIn("use_deduplicated", anomaly_kinds)
        self.assertEqual(digest["event_counts"].get("windows"), 1)

    def test_interactive_fields_and_empty_bin(self):
        builder = RunBuilder(self.base / "interactive-01").summary({
            "executable_sha256_after": "b" * 64,
            "events": [
                {"kind": "interactive_start", "fixture": "qeon/fixtures/world-pirke-npc.json",
                 "executable_sha256": "a" * 64, "item_delivery": "additem", "seconds": 0.01},
                {"kind": "connected", "connection": 1, "peer": ["127.0.0.1", 1],
                 "reply_steps": 2, "seconds": 0.5},
                {"kind": "received", "connection": 2, "bytes": 100, "hex": "aa", "seconds": 1.0},
                {"kind": "decoded", "connection": 2, "opcode": 11, "bodyHex": "01",
                 "wireBytes": 47, "seconds": 1.1},
                {"kind": "sent", "connection": 2, "step": "x", "bytes": 11,
                 "hex": ACK_WIRE, "seconds": 1.2},
            ],
        })
        builder.bin_file("connection-1.s2c.bin", b"")

        def decoder(blobs):
            self.assertEqual(blobs, [ACK_WIRE])
            return [decoded_result(0, ACK_WIRE, [frame("0xc", 11)])]

        digest = build_digest(builder.run, decoder=decoder)
        self.assertEqual(digest["run"]["kind"], "interactive")
        self.assertEqual(digest["run"]["fixture"], "qeon/fixtures/world-pirke-npc.json")
        self.assertEqual(digest["run"]["delivery"], "additem")
        self.assertEqual(digest["run"]["executable_sha256"], "a" * 64)
        self.assertEqual(digest["run"]["executable_sha256_after"], "b" * 64)
        conn1, conn2 = digest["connections"]
        self.assertEqual(conn1["s2c"]["decode"], "empty")
        self.assertEqual(conn1["s2c"]["frames_total"], 0)
        self.assertEqual(conn2["c2s_bytes"], 100)
        self.assertEqual(conn2["s2c"]["decode"], "ok")

    def test_replay_shape(self):
        builder = RunBuilder(self.base / "replay-01").summary({
            "events": [
                {"kind": "interactive_start", "fixture": "f.json", "mode": "replay",
                 "seconds": 0.0},
                {"kind": "replay_chunk", "offset": 0, "bytes": 160, "seconds": 0.5},
                {"kind": "decoded", "connection": 2, "opcode": 11, "bodyHex": "01",
                 "wireBytes": 47, "seconds": 0.6},
                {"kind": "sent", "connection": 2, "step": "x", "bytes": 11,
                 "hex": ACK_WIRE, "seconds": 0.7},
                {"kind": "replay_done", "source": "stream.bin", "bytes": 160, "seconds": 1.0},
            ],
        })

        def decoder(blobs):
            return [decoded_result(0, ACK_WIRE, [frame("0xc", 11)])]

        digest = build_digest(builder.run, decoder=decoder)
        self.assertEqual(digest["run"]["kind"], "replay")
        self.assertIn("replay run", " ".join(digest["run"]["notes"]))
        conn = digest["connections"][0]
        self.assertEqual(conn["c2s_bytes"], 160)
        self.assertEqual(conn["s2c"]["decode"], "ok")

    def test_frames_jsonl_fallback_when_events_lack_decoded(self):
        builder = RunBuilder(self.base / "fallback-01").summary({
            "events": [{"kind": "connected", "connection": 1, "peer": None, "seconds": 0.1}],
        })
        builder.frames(1, [
            {"connection": 1, "opcode": 3, "opcode_hex": "0x03", "body_hex": "aa",
             "logical_hex": "0e0003", "wire_bytes": 19},
        ])
        digest = build_digest(builder.run, decoder=lambda blobs: [])
        conn = digest["connections"][0]
        self.assertEqual(conn["frames_total"], 1)
        self.assertEqual(conn["examples"][0]["opcode"], "0x03")

    def test_partial_and_error_s2c_results(self):
        builder = RunBuilder(self.base / "partial-01").summary({
            "reply_mode": "decoded",
            "events": [
                {"kind": "sent", "connection": 1, "step": 1, "bytes": 20,
                 "hex": VERSION_WIRE, "seconds": 1.0},
                {"kind": "sent", "connection": 2, "step": 1, "bytes": 11,
                 "hex": ACK_WIRE, "seconds": 1.1},
            ],
        })

        def decoder(blobs):
            return [decoded_result(0, VERSION_WIRE, [frame("0x8", 20)], partial=True),
                    {"id": 1, "error": "boom"}]

        digest = build_digest(builder.run, decoder=decoder)
        conn1, conn2 = digest["connections"]
        self.assertTrue(conn1["s2c"]["partial"])
        self.assertEqual(conn2["s2c"]["decode"], "error")
        notes = " ".join(digest["run"]["notes"])
        self.assertIn("partial S2C decode for conn 1", notes)
        self.assertIn("decode failed for conn 2", notes)

    def test_timeline_renders_new_event_kinds_and_ignores_noise(self):
        builder = RunBuilder(self.base / "kinds-01").summary({
            "reply_mode": "decoded",
            "events": [
                {"kind": "move", "container": 3, "from": 1, "to": 2, "rule": "swapped",
                 "item": {"type": 4, "content": 21, "count": 40}, "opcode": 81, "cmd": 3,
                 "seconds": 3.0},
                {"kind": "bag_page", "container": 4, "slot": 3,
                 "item": {"type": 4, "content": 619, "count": 1}, "page": 1,
                 "page_slots": 20, "count_before": 1, "count_after": 0, "seconds": 4.0},
                {"kind": "operation_ignored", "container": 3, "slot": 52,
                 "reason": "unmapped operation", "cmd": 255, "seconds": 5.0},
                {"kind": "future_kind", "payload": "x", "seconds": 6.0},
                {"kind": "windows", "windows": [], "seconds": 0.5},
                {"kind": "received", "connection": 2, "bytes": 10, "hex": "aa",
                 "seconds": 0.6},
            ],
        })
        digest = build_digest(builder.run, decoder=lambda blobs: [])
        timeline = "\n".join(digest["timeline"])
        self.assertIn("move", timeline)
        self.assertIn("1->2", timeline)
        self.assertIn("bag_page", timeline)
        self.assertIn("operation_ignored", timeline)
        self.assertIn("future_kind", timeline)  # generic fallback keeps it visible
        self.assertNotIn("windows", timeline)
        self.assertNotIn("received", timeline)
        kinds = [item["kind"] for item in digest["anomalies"]]
        self.assertIn("operation_ignored", kinds)

    def test_timeline_prefers_interaction_events_when_capped(self):
        events = []
        for index in range(5):
            events.append({"kind": "decoded", "connection": 1, "opcode": 81,
                           "bodyHex": "aa", "wireSeconds": 0, "seconds": float(index)})
        for index in range(3):
            events.append({"kind": "move", "container": 3, "from": index, "to": index + 1,
                           "rule": "swapped", "seconds": 10.0 + index})
        builder = RunBuilder(self.base / "cap-01").summary({
            "reply_mode": "decoded", "events": events})
        digest = build_digest(builder.run, limits={"timeline": 4}, decoder=lambda blobs: [])
        self.assertEqual(digest["timeline_total"], 8)
        self.assertEqual(len(digest["timeline"]), 4)
        self.assertEqual(sum(1 for line in digest["timeline"] if " c2s " in line), 1)
        self.assertEqual(sum(1 for line in digest["timeline"] if " move " in line), 3)

    def test_limits_and_markdown_render(self):
        builder = RunBuilder(self.base / "limits-01").summary({
            "reply_mode": "decoded",
            "events": [{"kind": "decoded", "connection": 1, "opcode": 3, "bodyHex": "aa",
                        "wireBytes": 19, "seconds": float(index)}
                       for index in range(5)],
        })
        digest = build_digest(builder.run, limits={"timeline": 2}, decoder=lambda blobs: [])
        self.assertEqual(len(digest["timeline"]), 2)
        self.assertEqual(digest["timeline_total"], 5)
        markdown = render_markdown(digest)
        self.assertTrue(markdown.startswith("# Run digest — limits-01 (probe)"))
        for section in ("## Timeline", "## Connections", "## Uses", "## Purchases",
                        "## Screenshots", "## Anomalies", "## Event counts"):
            self.assertIn(section, markdown)

    def test_write_digest_is_atomic_and_never_leaves_tmp(self):
        builder = RunBuilder(self.base / "write-01").summary({"reply_mode": "decoded", "events": []})
        result = write_digest(builder.run, decoder=lambda blobs: [])
        self.assertNotIn("error", result)
        self.assertTrue((builder.run / "digest.md").is_file())
        self.assertTrue((builder.run / "digest.json").is_file())
        self.assertEqual(list(builder.run.glob("*.tmp")), [])
        payload = json.loads((builder.run / "digest.json").read_text())
        self.assertEqual(payload["digest"], 1)

    def test_cli_prints_without_writing(self):
        builder = RunBuilder(self.base / "cli-01").summary({"reply_mode": "decoded", "events": []})
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main([str(builder.run), "--no-s2c"])
        self.assertEqual(code, 0)
        self.assertTrue(buffer.getvalue().startswith("# Run digest"))
        self.assertFalse((builder.run / "digest.md").exists())

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main([str(builder.run), "--json", "--no-s2c"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buffer.getvalue())["digest"], 1)

    def test_find_latest_prefers_summary_freshness(self):
        artifacts = self.base / "artifacts"
        old = RunBuilder(artifacts / "old").summary({})
        new = RunBuilder(artifacts / "new").summary({})
        live = artifacts / "live"
        live.mkdir(parents=True)
        now = time.time()
        os.utime(old.run / "summary.json", (now + 100, now + 100))
        os.utime(new.run / "summary.json", (now + 200, now + 200))
        os.utime(live, (now + 300, now + 300))
        self.assertEqual(find_latest(artifacts), new.run)
        self.assertEqual(find_latest(artifacts, require_summary=False), live)

    def test_missing_directory_raises(self):
        with self.assertRaises(FileNotFoundError):
            build_digest(self.base / "absent")


if __name__ == "__main__":
    unittest.main()
