"""MCP server (Level D) protocol tests through a real stdio session."""

import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools" / "research"
ROOT = Path(__file__).resolve().parents[1]
SERVER = TOOLS_DIR / "mcp_qeon_logs.py"
VERSION_WIRE = "c1c3086505e425b95ebbb16352c6ab1eb270e95b"
NODE_DEPS = (ROOT / "node_modules" / "ts-node").is_dir()


class McpClient:
    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, "-B", str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            bufsize=0, cwd=str(ROOT))
        self._buffer = b""
        self._next_id = 0

    def request(self, method, params=None, timeout=120.0):
        self._next_id += 1
        message = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write((json.dumps(message) + "\n").encode())
        self.proc.stdin.flush()
        while True:
            if b"\n" in self._buffer:
                line, self._buffer = self._buffer.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line.decode())
                if record.get("id") == self._next_id:
                    return record
                continue
            ready, _, _ = select.select([self.proc.stdout], [], [], timeout)
            if not ready:
                raise AssertionError(f"timeout waiting for {method}")
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                raise AssertionError(f"server exited while waiting for {method}")
            self._buffer += chunk

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write((json.dumps(message) + "\n").encode())
        self.proc.stdin.flush()

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
        for stream in (self.proc.stdout, self.proc.stderr):
            try:
                stream.close()
            except OSError:
                pass


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.client = McpClient()
        response = self.client.request("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"}})
        self.assertEqual(response["result"]["serverInfo"]["name"], "qeon-logs")
        self.assertEqual(response["result"]["protocolVersion"], "2025-06-18")
        self.client.notify("notifications/initialized")

    def tearDown(self):
        self.client.close()

    def call(self, name, arguments=None):
        return self.client.request("tools/call", {"name": name, "arguments": arguments or {}})

    def test_tools_list_has_all_surfaces(self):
        response = self.client.request("tools/list")
        names = {tool["name"] for tool in response["result"]["tools"]}
        self.assertLessEqual({"session_digest", "session_tail", "wire_decode_hex",
                              "image_disasm", "image_refs", "image_jumptable",
                              "image_callsites"}, names)

    @unittest.skipUnless(NODE_DEPS, "node dependencies not installed (npm install)")
    def test_wire_decode_hex_roundtrip(self):
        response = self.call("wire_decode_hex", {"hex": VERSION_WIRE})
        self.assertFalse(response["result"]["isError"])
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["frames"][0]["proto"], 8)

    def test_session_digest_synthetic_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run-01"
            run.mkdir()
            (run / "summary.json").write_text(json.dumps({
                "reply_mode": "decoded",
                "events": [{"kind": "decoded", "connection": 1, "opcode": 3,
                            "bodyHex": "aa", "wireBytes": 19, "seconds": 1.0}],
            }))
            response = self.call("session_digest", {"run": str(run)})
            self.assertFalse(response["result"]["isError"])
            text = response["result"]["content"][0]["text"]
            self.assertTrue(text.startswith("# Run digest"))
            self.assertIn("run-01", text)
            self.assertIn("0x03", text)

    def test_missing_run_is_a_tool_error(self):
        response = self.call("session_digest", {"run": "/nonexistent/run-dir"})
        self.assertTrue(response["result"]["isError"])
        self.assertIn("not found", response["result"]["content"][0]["text"])

    def test_session_digest_serves_the_fresh_run_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run-cached"
            run.mkdir()
            (run / "summary.json").write_text(json.dumps({"reply_mode": "decoded",
                                                          "events": []}))
            (run / "digest.md").write_text("# Run digest — MARKER-CACHED\n")
            now = time.time()
            os.utime(run / "summary.json", (now - 10, now - 10))
            os.utime(run / "digest.md", (now, now))
            response = self.call("session_digest", {"run": str(run)})
            self.assertFalse(response["result"]["isError"])
            self.assertIn("MARKER-CACHED", response["result"]["content"][0]["text"])
            # Filters force a rebuild, so the cached marker must disappear.
            response = self.call("session_digest", {"run": str(run), "max_frames": 5})
            self.assertFalse(response["result"]["isError"])
            self.assertNotIn("MARKER-CACHED", response["result"]["content"][0]["text"])
            # A summary newer than the digest (stale) also forces a rebuild.
            (run / "digest.md").write_text("# Run digest — MARKER-STALE\n")
            os.utime(run / "digest.md", (now - 20, now - 20))
            os.utime(run / "summary.json", (now, now))
            response = self.call("session_digest", {"run": str(run)})
            self.assertFalse(response["result"]["isError"])
            self.assertNotIn("MARKER-STALE", response["result"]["content"][0]["text"])

    def test_image_disasm_returns_the_annotated_call(self):
        image = ROOT / "qeon" / "artifacts" / "boot-original-04" / "image.bin"
        if not image.is_file():
            self.skipTest("primary image dump is not present in this clone")
        response = self.call("image_disasm",
                             {"va": "0x4f7546", "length": "0x20", "annotate": True})
        self.assertFalse(response["result"]["isError"])
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["start"], 0x4F7546)
        self.assertTrue(any(insn["mnemonic"] == "call" and insn["op_str"] == "0x43cc00"
                            and insn["annotation"] == "-> 0x43cc00"
                            for insn in payload["instructions"]))

    def test_server_survives_tool_error(self):
        failed = self.call("does-not-exist", {})
        self.assertTrue(failed["result"]["isError"])
        again = self.client.request("tools/list")
        self.assertTrue(again["result"]["tools"])

    def test_unknown_method_gets_jsonrpc_error(self):
        response = self.client.request("bogus/method")
        self.assertEqual(response["error"]["code"], -32601)

    def test_list_tools_cli(self):
        completed = subprocess.run([sys.executable, "-B", str(SERVER), "--list-tools"],
                                   capture_output=True, text=True, cwd=str(ROOT), timeout=60)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        definitions = json.loads(completed.stdout)
        self.assertTrue(any(tool["name"] == "session_digest" for tool in definitions["tools"]))


if __name__ == "__main__":
    unittest.main()
