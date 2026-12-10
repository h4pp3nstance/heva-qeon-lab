"""MCP server protocol tests with a portable stdio client (Windows-safe).

``test_mcp_qeon_logs.py`` drives the server through ``select.select`` on the
child's stdout pipe, which Windows rejects (``WinError 10038``: ``select``
accepts sockets only). The server itself is fine — ``--list-tools`` and real
clients work — so this file covers the same surface with one reader thread per
pipe instead of ``select``. On POSIX both files run; on Windows the original is
skipped by ``conftest.py`` because its harness, not the server, is POSIX-only.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "tools" / "research" / "mcp_qeon_logs.py"
# On Windows the server must run through the wrapper: it forces UTF-8 on stdio
# (the original writes with the ANSI code page, which any MCP client decodes
# as UTF-8). On POSIX the wrapper is a no-op.
WRAPPER = ROOT / "server" / "hevalab" / "windows" / "mcp_qeon_logs_win.py"
ENTRY = WRAPPER if WRAPPER.is_file() else SERVER
VERSION_WIRE = "c1c3086505e425b95ebbb16352c6ab1eb270e95b"
NODE_DEPS = (ROOT / "node_modules" / "ts-node").is_dir()
_EOF = object()


class PortableMcpClient:
    """Line-delimited JSON-RPC client: one daemon thread reads stdout."""

    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, "-B", str(ENTRY)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            bufsize=1, text=True, cwd=str(ROOT))
        self._lines: queue.Queue = queue.Queue()
        self._next_id = 0
        threading.Thread(target=self._pump, name="mcp-stdout", daemon=True).start()

    def _pump(self) -> None:
        try:
            for line in self.proc.stdout:
                self._lines.put(line)
        finally:
            self._lines.put(_EOF)

    def request(self, method, params=None, timeout=120.0):
        self._next_id += 1
        message = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError(f"timeout waiting for {method}")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                raise AssertionError(f"timeout waiting for {method}") from None
            if line is _EOF:
                raise AssertionError(f"server exited while waiting for {method}")
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            if record.get("id") == self._next_id:
                return record

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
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


class PortableMcpServerTests(unittest.TestCase):
    def setUp(self):
        self.client = PortableMcpClient()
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

    def test_session_digest_serves_the_fresh_run_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run-cached"
            run.mkdir()
            (run / "summary.json").write_text(json.dumps({"reply_mode": "decoded",
                                                          "events": []}))
            (run / "digest.md").write_text("# Run digest - MARKER-CACHED\n")
            now = time.time()
            os.utime(run / "summary.json", (now - 10, now - 10))
            os.utime(run / "digest.md", (now, now))
            response = self.call("session_digest", {"run": str(run)})
            self.assertIn("MARKER-CACHED", response["result"]["content"][0]["text"])
            response = self.call("session_digest", {"run": str(run), "max_frames": 5})
            self.assertNotIn("MARKER-CACHED", response["result"]["content"][0]["text"])

    def test_missing_run_is_a_tool_error(self):
        response = self.call("session_digest", {"run": str(Path(tempfile.gettempdir())
                                                          / "qeon-missing-run-dir")})
        self.assertTrue(response["result"]["isError"])
        self.assertIn("not found", response["result"]["content"][0]["text"])

    def test_server_survives_tool_error(self):
        failed = self.call("does-not-exist", {})
        self.assertTrue(failed["result"]["isError"])
        again = self.client.request("tools/list")
        self.assertTrue(again["result"]["tools"])

    def test_unknown_method_gets_jsonrpc_error(self):
        response = self.client.request("bogus/method")
        self.assertEqual(response["error"]["code"], -32601)

    def test_list_tools_cli(self):
        completed = subprocess.run([sys.executable, "-B", str(ENTRY), "--list-tools"],
                                   capture_output=True, text=True, cwd=str(ROOT), timeout=60)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        definitions = json.loads(completed.stdout)
        self.assertTrue(any(tool["name"] == "session_digest" for tool in definitions["tools"]))


if __name__ == "__main__":
    unittest.main()
