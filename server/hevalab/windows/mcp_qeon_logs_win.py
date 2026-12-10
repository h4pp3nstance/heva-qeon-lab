"""Windows wrapper for the Qeon MCP server: UTF-8 on stdout/stderr.

``qeon/tools/mcp_qeon_logs.py`` writes JSON-RPC frames with
``json.dumps(..., ensure_ascii=False)`` straight to ``sys.stdout``. On Windows
that stream is encoded with the ANSI code page (cp1252 / cp437), while every MCP
client decodes stdio as UTF-8 — a digest that contains an em dash or any
non-ASCII payload arrives as invalid UTF-8 and the client drops the connection.
Measured with Python 3.14 on Windows: the raw server works for ASCII replies and
dies on the first non-ASCII digest.

This wrapper reconfigures both streams before running the original server
unchanged. Register it instead of the original on Windows:

    "qeon-logs": {
      "type": "local",
      "command": ["python", "-B",
                  "C:\\\\path\\\\to\\\\repo\\\\qeon\\\\tools\\\\windows\\\\mcp_qeon_logs_win.py"],
      "enabled": true
    }

Same arguments and behaviour (``--list-tools`` included); on POSIX the
reconfigure is a no-op and the original server could be used directly.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[3] / "tools" / "research" / "mcp_qeon_logs.py"


def force_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
        except (AttributeError, OSError):  # pragma: no cover - exotic streams
            pass


if __name__ == "__main__":
    force_utf8_stdio()
    sys.argv[0] = str(SERVER)
    runpy.run_path(str(SERVER), run_name="__main__")
