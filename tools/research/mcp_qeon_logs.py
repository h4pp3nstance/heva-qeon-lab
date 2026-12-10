#!/usr/bin/env python3
"""Minimal stdio MCP server exposing Qeon lab read tools (TOOLING Level D).

Read-only, bounded wrappers around qeon/tools/session_digest.py and
qeon/tools/image_query.py, plus one persistent s2c_decode_cli.cjs worker so a
wire decode pays the Node startup cost once per session instead of per call.

The MCP transport used here is line-delimited JSON-RPC over stdio, which is
what standard local MCP clients speak. stdout is protocol-only; every
diagnostic goes to stderr. No third-party dependency.

Register with your MCP client:

    "qeon-logs": {
      "type": "local",
      "command": ["python3", "-B",
                  "<repo>/qeon/tools/mcp_qeon_logs.py"],
      "enabled": true
    }

CLI helper: --list-tools prints the tool definitions and exits.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repository root
TOOLS_DIR = ROOT / "tools" / "research"
sys.path.insert(0, str(TOOLS_DIR))

OUTPUT_CAP = 20000
PROTOCOL_FALLBACK = "2025-06-18"
SERVER_NAME = "qeon-logs"
SERVER_VERSION = "1.0.0"


class ToolError(Exception):
    """Tool-level failure reported to the client as an isError result."""


def _cap(text: str) -> str:
    if len(text) <= OUTPUT_CAP:
        return text
    return text[:OUTPUT_CAP] + f"\n...[truncated at {OUTPUT_CAP} chars]"


def _text_result(text: str, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": _cap(text)}], "isError": is_error}


def _run_command(command: list[str], timeout: float = 300.0) -> str:
    completed = subprocess.run(command, capture_output=True, text=True,
                               cwd=str(ROOT), timeout=timeout)
    output = (completed.stdout or "").strip()
    if completed.returncode != 0:
        detail = (completed.stderr or output or "no output").strip()[:800]
        raise ToolError(f"{Path(command[2] if len(command) > 2 else command[0]).name} "
                        f"exited {completed.returncode}: {detail}")
    return output


def _resolve_run(value) -> Path:
    from session_digest import find_latest
    if isinstance(value, str) and value:
        target = Path(value)
        if not target.is_absolute():
            target = (ROOT / target).resolve()
        if not target.is_dir():
            raise ToolError(f"run directory not found: {target}")
        return target
    latest = find_latest()
    if latest is None:
        raise ToolError("no finished run found under qeon/artifacts "
                        "(pass run=... or finish an interactive/probe session first)")
    return latest


def _read_cached_digest(run: Path, json_mode: bool) -> str | None:
    """The run's own digest file when it is fresh, else None.

    Every finished run writes digest.md/digest.json (TOOLING Level A), so a
    plain read should serve that file instead of re-decoding every S2C blob. A
    summary.json newer than the digest means the run kept writing after the
    digest was generated (stale) — rebuild in that case.
    """
    digest_file = run / ("digest.json" if json_mode else "digest.md")
    if not digest_file.is_file():
        return None
    summary = run / "summary.json"
    try:
        if summary.is_file() and summary.stat().st_mtime > digest_file.stat().st_mtime:
            return None
        return digest_file.read_text(errors="replace")
    except OSError:
        return None


def _session_digest(arguments: dict) -> dict:
    from session_digest import build_digest, render_markdown
    target = _resolve_run(arguments.get("run"))
    filtered = (bool(arguments.get("opcode"))
                or isinstance(arguments.get("conn"), int)
                or isinstance(arguments.get("max_frames"), int))
    if not filtered:
        cached = _read_cached_digest(target, json_mode=bool(arguments.get("json")))
        if cached is not None:
            return _text_result(cached)
    limits = {}
    if isinstance(arguments.get("max_frames"), int):
        limits["examples"] = arguments["max_frames"]
    opcode = arguments.get("opcode")
    if isinstance(opcode, str):
        opcode_value = int(opcode, 0)
    elif isinstance(opcode, int):
        opcode_value = opcode
    else:
        opcode_value = None
    conn = arguments.get("conn") if isinstance(arguments.get("conn"), int) else None
    digest = build_digest(target, limits=limits, decoder=_digest_decoder,
                          conn_filter=conn, opcode_filter=opcode_value)
    if arguments.get("json"):
        return _text_result(json.dumps(digest, indent=2, ensure_ascii=False))
    return _text_result(render_markdown(digest))


def _session_tail(arguments: dict) -> dict:
    from session_digest import find_latest, read_jsonl
    value = arguments.get("run")
    if isinstance(value, str) and value:
        target = Path(value)
        if not target.is_absolute():
            target = (ROOT / value).resolve()
        candidates = [target]
    else:
        candidates = []
        latest = find_latest(require_summary=False)
        if latest is not None:
            candidates.append(latest)
        artifacts = ROOT / "qeon" / "artifacts"
        if artifacts.is_dir():
            others = sorted((entry for entry in artifacts.iterdir() if entry.is_dir()),
                            key=lambda path: path.stat().st_mtime, reverse=True)
            candidates.extend(entry for entry in others if entry not in candidates)
    target = next((entry for entry in candidates
                   if entry.is_dir() and list(entry.glob("frames-*.jsonl"))), None)
    if target is None:
        raise ToolError("no frames-*.jsonl found in any run directory yet "
                        "(pass run=... or start a session first)")
    lines = arguments.get("lines")
    lines = lines if isinstance(lines, int) and lines > 0 else 20
    records = []
    for path in sorted(target.glob("frames-*.jsonl")):
        for record in read_jsonl(path):
            records.append({"file": path.name, **record})
    records = records[-lines:]
    return _text_result("".join(json.dumps(record) + "\n" for record in records)
                        if records else "no frames recorded yet")


_WORKER: subprocess.Popen | None = None
_WORKER_ID = 0


def _start_worker() -> subprocess.Popen:
    return subprocess.Popen(
        ["node", str(TOOLS_DIR / "s2c_decode_cli.cjs"), "--stdin"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, bufsize=1, cwd=str(ROOT))


def _ensure_worker() -> subprocess.Popen:
    global _WORKER
    if _WORKER is None or _WORKER.poll() is not None:
        _WORKER = _start_worker()
    return _WORKER


def _worker_batch(hexes: list[str]) -> list[dict] | None:
    """Decode a batch through the persistent worker; None when unavailable.

    One long-lived Node process pays the decoder startup once per MCP session
    instead of once per digest rebuild; the fallback path spawns a fresh
    process through session_digest.decode_s2c.
    """
    global _WORKER, _WORKER_ID
    if not hexes:
        return []
    try:
        worker = _ensure_worker()
    except OSError:
        return None
    request_ids = []
    try:
        for hex_text in hexes:
            _WORKER_ID += 1
            request_ids.append(_WORKER_ID)
            worker.stdin.write(json.dumps({"id": _WORKER_ID, "hex": hex_text}) + "\n")
        worker.stdin.flush()
        results: dict[int, dict] = {}
        while len(results) < len(request_ids):
            line = worker.stdout.readline()
            if not line:
                _WORKER = None
                return None
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            results[record.get("id")] = record
        return [results[request_id] for request_id in request_ids]
    except (BrokenPipeError, OSError, ValueError, KeyError):
        _WORKER = None
        return None


def _digest_decoder(hexes: list[str]) -> list[dict] | None:
    result = _worker_batch(hexes)
    if result is None:
        from session_digest import decode_s2c
        result = decode_s2c(hexes)
    return result


def _wire_decode(arguments: dict) -> dict:
    global _WORKER, _WORKER_ID
    hex_text = arguments.get("hex")
    if not isinstance(hex_text, str) or not hex_text:
        raise ToolError("a non-empty hex string is required")
    try:
        worker = _ensure_worker()
    except OSError as error:
        raise ToolError(f"node unavailable: {error}") from error
    _WORKER_ID += 1
    request_id = _WORKER_ID
    try:
        worker.stdin.write(json.dumps({"id": request_id, "hex": hex_text}) + "\n")
        worker.stdin.flush()
    except (BrokenPipeError, OSError) as error:
        _WORKER = None
        raise ToolError(f"decode worker write failed: {error}") from error
    while True:
        line = worker.stdout.readline()
        if not line:
            _WORKER = None
            raise ToolError("decode worker exited before answering")
        line = line.strip()
        if not line:
            continue
        record = json.loads(line)
        if record.get("id") == request_id:
            return _text_result(json.dumps(record, ensure_ascii=False))


def _image_command(*parts: str) -> dict:
    command = [sys.executable or "python3", "-B", str(TOOLS_DIR / "image_query.py"),
               *parts, "--json"]
    return _text_result(_run_command(command))


def _image_disasm(arguments: dict) -> dict:
    va = arguments.get("va")
    if not va:
        raise ToolError("va is required, e.g. \"0x4f7546\"")
    parts = ["disasm", str(va)]
    if arguments.get("length"):
        parts.append(str(arguments["length"]))
    if arguments.get("annotate"):
        parts.append("--annotate")
    return _image_command(*parts)


def _image_refs(arguments: dict) -> dict:
    va = arguments.get("va")
    if not va:
        raise ToolError("va is required")
    parts = ["refs", str(va)]
    if arguments.get("kind"):
        parts += ["--kind", str(arguments["kind"])]
    if isinstance(arguments.get("limit"), int):
        parts += ["--limit", str(arguments["limit"])]
    return _image_command(*parts)


def _image_jumptable(arguments: dict) -> dict:
    va = arguments.get("va")
    if not va:
        raise ToolError("va is required")
    parts = ["jumptable", str(va)]
    if isinstance(arguments.get("count"), int):
        parts += ["--count", hex(arguments["count"])]
    if isinstance(arguments.get("width"), int):
        parts += ["--width", str(arguments["width"])]
    return _image_command(*parts)


def _image_callsites(arguments: dict) -> dict:
    va = arguments.get("va")
    if not va:
        raise ToolError("va is required")
    parts = ["callsites", str(va)]
    if isinstance(arguments.get("window"), int):
        parts += ["--window", str(arguments["window"])]
    if isinstance(arguments.get("limit"), int):
        parts += ["--limit", str(arguments["limit"])]
    if arguments.get("args"):
        parts.append("--args")
    return _image_command(*parts)


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties,
                            "required": required, "additionalProperties": False}}


TOOL_DEFINITIONS = [
    _tool("session_digest",
          "Read a Qeon lab run as a bounded digest (timeline, C2S frames, "
          "decoded S2C replies, uses/purchases, screenshots, anomalies). "
          "Serves the run's own digest.md/digest.json when present (instant); "
          "opcode/conn/max_frames force a rebuild. Default: latest finished run.",
          {"run": {"type": "string", "description": "Run directory (default: latest finished run)."},
           "json": {"type": "boolean", "description": "Return digest JSON instead of markdown."},
           "opcode": {"type": "string", "description": "Only this C2S opcode, e.g. 0x51."},
           "conn": {"type": "integer", "description": "Only this connection."},
           "max_frames": {"type": "integer", "description": "Cap example frames."}},
          []),
    _tool("session_tail",
          "Last decoded C2S frames of the newest run (works while a session is still live).",
          {"run": {"type": "string"}, "lines": {"type": "integer"}},
          []),
    _tool("wire_decode_hex",
          "Decode one S2C wire blob (hex) with the lab decoder; returns proto/size/body "
          "preview and the documented 0x16/0x50 layout summary.",
          {"hex": {"type": "string", "description": "Wire bytes as hex."}},
          ["hex"]),
    _tool("image_disasm",
          "Disassemble the primary image dump at a VA (base 0x400000).",
          {"va": {"type": "string"}, "length": {"type": "string"},
           "annotate": {"type": "boolean"}},
          ["va"]),
    _tool("image_refs",
          "Find imm32/rel32 references to a VA in the primary image dump.",
          {"va": {"type": "string"}, "kind": {"type": "string", "enum": ["imm", "calls", "all"]},
           "limit": {"type": "integer"}},
          ["va"]),
    _tool("image_jumptable",
          "Dump a dispatch table around a VA; width 1 = byte table, width 4 = dword handlers.",
          {"va": {"type": "string"}, "count": {"type": "integer"}, "width": {"type": "integer"}},
          ["va"]),
    _tool("image_callsites",
          "Call sites of a VA from the linear-sweep cache (heuristic boundaries) with "
          "optional push arguments.",
          {"va": {"type": "string"}, "window": {"type": "integer"},
           "limit": {"type": "integer"}, "args": {"type": "boolean"}},
          ["va"]),
]

HANDLERS = {
    "session_digest": _session_digest,
    "session_tail": _session_tail,
    "wire_decode_hex": _wire_decode,
    "image_disasm": _image_disasm,
    "image_refs": _image_refs,
    "image_jumptable": _image_jumptable,
    "image_callsites": _image_callsites,
}


def call_tool(name: str, arguments: dict) -> dict:
    handler = HANDLERS.get(name)
    if handler is None:
        return _text_result(f"unknown tool: {name}", is_error=True)
    try:
        return handler(arguments)
    except ToolError as error:
        return _text_result(str(error), is_error=True)
    except Exception as error:  # noqa: BLE001 - never kill the server over one call
        return _text_result(f"{type(error).__name__}: {error}", is_error=True)


def _send(message: dict) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _handle(message: dict) -> None:
    method = message.get("method")
    message_id = message.get("id")
    if message_id is None:
        return  # notification (e.g. notifications/initialized): no reply
    if method == "initialize":
        params = message.get("params") or {}
        version = params.get("protocolVersion")
        if not isinstance(version, str):
            version = PROTOCOL_FALLBACK
        _send({"jsonrpc": "2.0", "id": message_id,
               "result": {"protocolVersion": version,
                          "capabilities": {"tools": {}},
                          "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION}}})
    elif method == "tools/list":
        _send({"jsonrpc": "2.0", "id": message_id,
               "result": {"tools": TOOL_DEFINITIONS}})
    elif method == "tools/call":
        params = message.get("params") or {}
        arguments = params.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}
        result = call_tool(params.get("name"), arguments)
        _send({"jsonrpc": "2.0", "id": message_id, "result": result})
    elif method == "ping":
        _send({"jsonrpc": "2.0", "id": message_id, "result": {}})
    else:
        _send({"jsonrpc": "2.0", "id": message_id,
               "error": {"code": -32601, "message": f"method not found: {method}"}})


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--list-tools" in argv:
        print(json.dumps({"tools": TOOL_DEFINITIONS}, indent=2))
        return 0
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            _send({"jsonrpc": "2.0", "id": None,
                   "error": {"code": -32700, "message": "parse error"}})
            continue
        try:
            _handle(message)
        except Exception as error:  # noqa: BLE001 - keep serving
            print(f"qeon-logs: handler error: {error}", file=sys.stderr, flush=True)
            if message.get("id") is not None:
                _send({"jsonrpc": "2.0", "id": message.get("id"),
                       "error": {"code": -32603, "message": str(error)}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
