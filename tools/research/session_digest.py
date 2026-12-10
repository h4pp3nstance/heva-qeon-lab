#!/usr/bin/env python3
"""Session digest for Qeon lab runs (TOOLING.md Levels A+B).

Turns one run folder into a bounded, deterministic report so agents stop writing
ad-hoc parsers after interactive tests. Sources: summary.json events, the
frames-<conn>.jsonl FrameLog, purchases.jsonl, uses.jsonl, connection-*.bin and
the screenshots. S2C replies are decoded once per run through the existing
Node decoder (qeon/tools/s2c_decode_cli.cjs -> tools/s2cDecode.ts) with the lab
key; the decoded view includes the documented 0x16 sub 3/4 and 0x50 layouts.

Functions:
    build_digest(out_dir, limits=None, decoder=None) -> dict
    render_markdown(digest) -> str
    write_digest(out_dir) -> dict            # best effort, never raises for hooks
    find_latest(artifacts=ARTIFACTS) -> Path | None

CLI:
    python3 -B qeon/tools/session_digest.py [RUN] [--latest] [--json]
        [--write] [--follow] [--conn N] [--opcode 0x51] [--max-frames N]
        [--no-s2c]
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "qeon"  # legacy content husk (pre-var)
ARTIFACTS = ROOT / "artifacts"
RUNNER = Path(__file__).resolve().parent / "s2c_decode_cli.cjs"

DEFAULT_LIMITS = {
    "timeline": 60,
    "examples": 40,
    "body_bytes": 64,
    "sequence": 48,
    "s2c_items": 6,
}

ANOMALY_KINDS = ("unanswered", "use_rejected", "use_deduplicated", "use_failed",
                 "purchase_rejected", "shop_unavailable", "operation_ignored")

# Everything not in this list is rendered: known handlers below, plus a compact
# generic line for event kinds the lab added later (a run must stay readable
# without a tool change when a new feature starts emitting events).
TIMELINE_NOISE = ("windows", "listener_ready", "startup_instrumented", "shop_ready",
                  "interactive_start", "replay_chunk", "received")


def _natural_key(name: str) -> list:
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def read_jsonl(path: Path) -> list[dict]:
    records = []
    if not path.is_file():
        return records
    for line in path.read_text(errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            records.append({"error": f"unparsable line: {line[:120]}"})
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def find_latest(artifacts: Path = ARTIFACTS, require_summary: bool = True) -> Path | None:
    """Newest run directory: max mtime of summary.json (or of the folder itself)."""
    if not artifacts.is_dir():
        return None
    best = None
    best_mtime = -1.0
    for entry in artifacts.iterdir():
        if not entry.is_dir():
            continue
        anchor = (entry / "summary.json") if require_summary else entry
        if require_summary and not anchor.is_file():
            continue
        try:
            mtime = anchor.stat().st_mtime
        except OSError:
            continue
        if mtime > best_mtime:
            best, best_mtime = entry, mtime
    return best


def decode_s2c(hexes: list[str], seed: str | None = None, body_max: int = 64,
               timeout: float = 240.0) -> list[dict] | None:
    """Decode hex wire blobs through the Node decoder; None when unavailable."""
    payload = "".join(json.dumps({"id": i, "hex": text}) + "\n"
                      for i, text in enumerate(hexes))
    command = ["node", str(RUNNER), "--stdin", "--body-max", str(body_max)]
    if seed is not None:
        command += ["--seed", seed]
    try:
        completed = subprocess.run(command, input=payload, capture_output=True,
                                   text=True, timeout=timeout, cwd=str(ROOT.parent))
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    results: dict[int, dict] = {}
    for line in completed.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            return None
        results[record.get("id")] = record
    if set(results) != set(range(len(hexes))):
        return None
    return [results[i] for i in range(len(hexes))]


def _opcode_hex(value, fallback=None):
    if isinstance(value, int):
        return f"0x{value:02x}"
    return fallback


def _camel_frame(event: dict) -> dict:
    return {
        "conn": event.get("connection"),
        "opcode": event.get("opcode"),
        "opcode_hex": event.get("opcode_hex") or _opcode_hex(event.get("opcode")),
        "body_hex": event.get("bodyHex", ""),
        "wire_bytes": event.get("wireBytes"),
        "seconds": event.get("seconds"),
        "source": "events",
    }


def _snake_frame(record: dict) -> dict:
    return {
        "conn": record.get("connection"),
        "opcode": record.get("opcode"),
        "opcode_hex": record.get("opcode_hex"),
        "body_hex": record.get("body_hex", ""),
        "wire_bytes": record.get("wire_bytes"),
        "seconds": None,
        "source": "frames-jsonl",
    }


def _collect_frames(out_dir: Path, events: list[dict]) -> list[dict]:
    frames = [_camel_frame(event) for event in events if event.get("kind") == "decoded"]
    if not frames:
        for path in sorted(out_dir.glob("frames-*.jsonl"), key=lambda p: _natural_key(p.name)):
            frames.extend(_snake_frame(record) for record in read_jsonl(path)
                          if isinstance(record.get("opcode"), int))
    return frames


def _timeline_line(event: dict) -> str | None:
    kind = event.get("kind")
    if kind in TIMELINE_NOISE:
        return None
    seconds = event.get("seconds")
    stamp = f"t={seconds}" if seconds is not None else "t=?"
    conn = event.get("connection")
    where = f" conn={conn}" if conn is not None else ""
    if kind == "decoded":
        opcode = event.get("opcode_hex") or _opcode_hex(event.get("opcode")) or "?"
        return (f"{stamp} c2s{where} {opcode} "
                f"{event.get('bodyHex', '')[:64]}")
    if kind == "sent":
        return (f"{stamp} s2c{where} step={event.get('step')} "
                f"{event.get('bytes')}B {event.get('hex', '')[:32]}")
    if kind in ("use", "use_rejected", "use_deduplicated", "use_failed"):
        item = event.get("item") or {}
        detail = f"container={event.get('container')} slot={event.get('slot')}"
        if event.get("opcode") is not None:
            detail += f" opcode=0x{event['opcode']:02x}"
        if item:
            detail += f" item={item.get('type')}:{item.get('content')}"
        if event.get("count_before") is not None:
            detail += f" count {event.get('count_before')}->{event.get('count_after')}"
        if kind != "use":
            detail += f" reason={event.get('reason', '')}"
        return f"{stamp} {kind}{where} {detail.strip()}"
    if kind == "move":
        item = event.get("item") or {}
        detail = (f"move{where} container={event.get('container')} "
                  f"{event.get('from')}->{event.get('to')} rule={event.get('rule')}")
        if item:
            detail += f" item={item.get('type')}:{item.get('content')}x{item.get('count')}"
        if event.get("opcode") is not None:
            detail += f" opcode=0x{event['opcode']:02x} cmd={event.get('cmd')}"
        return f"{stamp} {detail}"
    if kind == "bag_page":
        item = event.get("item") or {}
        detail = (f"bag_page{where} container={event.get('container')} "
                  f"slot={event.get('slot')} page={event.get('page')}/{event.get('page_slots')}")
        if item:
            detail += f" item={item.get('type')}:{item.get('content')}x{item.get('count')}"
        if event.get("count_before") is not None:
            detail += f" count {event.get('count_before')}->{event.get('count_after')}"
        return f"{stamp} {detail}"
    if kind == "operation_ignored":
        return (f"{stamp} operation_ignored{where} container={event.get('container')} "
                f"slot={event.get('slot')} reason={event.get('reason')} cmd={event.get('cmd')}")
    if kind == "purchase":
        return (f"{stamp} purchase{where} slot={event.get('slot')} "
                f"container={event.get('container')} item={event.get('item')}")
    if kind == "purchase_rejected":
        return f"{stamp} purchase_rejected{where} reason={event.get('reason', '')}"
    if kind == "unanswered":
        return f"{stamp} unanswered{where} error={event.get('error', '')[:120]}"
    if kind == "connected":
        return f"{stamp} connected{where} peer={event.get('peer')} steps={event.get('reply_steps')}"
    if kind == "shop_unavailable":
        return f"{stamp} shop_unavailable error={event.get('error', '')[:120]}"
    if kind == "wait_satisfied":
        action = event.get("action") or {}
        return (f"{stamp} wait_satisfied type={action.get('type')} "
                f"opcode={action.get('opcode')} step={action.get('step')}")
    # Generic fallback keeps new event kinds visible without a code change.
    detail = {key: value for key, value in event.items()
              if key not in ("kind", "seconds", "hex", "windows", "action")}
    text = json.dumps(detail, separators=(",", ":"), ensure_ascii=False)
    return f"{stamp} {kind}{where} {text[:140]}"


def _run_kind(summary: dict | None, events: list[dict]) -> str:
    if summary is None:
        return "partial"
    if any(event.get("kind") == "replay_done" for event in events):
        return "replay"
    if "reply_mode" in summary:
        return "probe"
    if any(event.get("kind") == "interactive_start" for event in events):
        return "interactive"
    return "unknown"


def _first_event(events: list[dict], kind: str) -> dict:
    for event in events:
        if event.get("kind") == kind:
            return event
    return {}


def build_digest(out_dir: Path, limits: dict | None = None, decoder=None,
                 conn_filter: int | None = None, opcode_filter: int | None = None) -> dict:
    out_dir = Path(out_dir)
    if not out_dir.is_dir():
        raise FileNotFoundError(f"run directory not found: {out_dir}")
    limits = dict(DEFAULT_LIMITS, **(limits or {}))
    summary: dict | None = None
    summary_path = out_dir / "summary.json"
    if summary_path.is_file():
        try:
            summary = json.loads(summary_path.read_text())
        except ValueError:
            summary = None
    events: list[dict] = list((summary or {}).get("events") or [])
    kind = _run_kind(summary, events)
    start_event = _first_event(events, "interactive_start")
    shop_event = _first_event(events, "shop_ready")
    notes: list[str] = []
    if summary is None:
        notes.append("summary.json absent (live or partial run): fields derived from logs only")
    if kind == "replay":
        notes.append("replay run: no connections/screenshots/hash fields; C2S bytes from chunks")
    if kind == "probe" and not start_event.get("fixture"):
        notes.append("probe summary does not record the fixture path "
                     "(version_reply_fixture holds the reply steps)")

    # ---- C2S frames ----------------------------------------------------------
    frames = _collect_frames(out_dir, events)
    if opcode_filter is not None:
        frames = [frame for frame in frames if frame.get("opcode") == opcode_filter]
    if conn_filter is not None:
        frames = [frame for frame in frames if frame.get("conn") == conn_filter]

    # ---- connections ---------------------------------------------------------
    conn_ids: list[int] = []
    for item in (summary or {}).get("connections") or []:
        if isinstance(item.get("id"), int):
            conn_ids.append(item["id"])
    for frame in frames:
        if isinstance(frame.get("conn"), int) and frame["conn"] not in conn_ids:
            conn_ids.append(frame["conn"])
    for event in events:
        if isinstance(event.get("connection"), int) and event["connection"] not in conn_ids:
            conn_ids.append(event["connection"])
    conn_ids.sort()
    if conn_filter is not None:
        conn_ids = [cid for cid in conn_ids if cid == conn_filter]

    # ---- S2C decode (one runner invocation for the whole run) ----------------
    sent_by_conn: dict[int, list[dict]] = {}
    for event in events:
        if event.get("kind") == "sent" and isinstance(event.get("connection"), int):
            sent_by_conn.setdefault(event["connection"], []).append(event)
    blobs: list[tuple[int, str, str]] = []  # (conn, hex, source)
    empty_s2c: set[int] = set()
    for cid in conn_ids:
        if sent_by_conn.get(cid):
            for event in sent_by_conn[cid]:
                blobs.append((cid, event.get("hex", ""), "events_sent"))
        else:
            s2c_path = out_dir / f"connection-{cid}.s2c.bin"
            if s2c_path.is_file():
                data = s2c_path.read_bytes()
                if data:
                    blobs.append((cid, data.hex(), "s2c.bin"))
                else:
                    empty_s2c.add(cid)
    decoded_by_index: list[dict] | None = None
    if blobs:
        if decoder is not None:
            decoded_by_index = decoder([text for _, text, _ in blobs])
        elif summary is not None:  # live/partial runs without summary keep wire-only
            decoded_by_index = decode_s2c([text for _, text, _ in blobs],
                                          body_max=limits["body_bytes"])

    s2c_by_conn: dict[int, dict] = {}
    for cid in conn_ids:
        if cid in empty_s2c:
            s2c_by_conn[cid] = {"source": "s2c.bin", "wire_bytes": 0, "decoded_bytes": 0,
                                "frames_total": 0, "by_proto": {}, "sequence": [],
                                "frames": [], "partial": False, "decode": "empty"}
    for index, (cid, _, source) in enumerate(blobs):
        entry = s2c_by_conn.setdefault(cid, {
            "source": source, "wire_bytes": 0, "decoded_bytes": 0,
            "frames_total": 0, "by_proto": {}, "sequence": [], "frames": [],
            "partial": False, "decode": "unavailable" if decoded_by_index is None else "ok",
        })
        entry["wire_bytes"] += len(blobs[index][1]) // 2
        result = decoded_by_index[index] if decoded_by_index else None
        if result is None:
            continue
        if result.get("error"):
            entry["partial"] = True
            entry["decode"] = "error"
            continue
        if result.get("undecodable_at") is not None or (
                result.get("decoded_bytes") is not None
                and result["decoded_bytes"] != result.get("bytes")):
            entry["partial"] = True
        entry["decoded_bytes"] += result.get("decoded_bytes", 0)
        for frame in result.get("frames", []):
            proto_hex = frame.get("proto_hex", "?")
            entry["by_proto"][proto_hex] = entry["by_proto"].get(proto_hex, 0) + 1
            entry["frames_total"] += 1
            if len(entry["sequence"]) < limits["sequence"]:
                entry["sequence"].append(proto_hex)
            if len(entry["frames"]) < limits["sequence"]:
                entry["frames"].append({
                    "proto": frame.get("proto_hex"),
                    "size": frame.get("size"),
                    "body_hex": frame.get("body_hex", ""),
                    "summary": frame.get("summary"),
                })
    for cid in sorted(s2c_by_conn):
        entry = s2c_by_conn[cid]
        if entry["decode"] == "unavailable":
            notes.append(f"S2C decode unavailable for conn {cid}")
        elif entry["decode"] == "error":
            notes.append(f"S2C decode failed for conn {cid} (invalid blob)")
        elif entry["partial"]:
            notes.append(f"partial S2C decode for conn {cid}: sent-hex bytes differ "
                         "from decoded packet sizes (a send path may bypass the sent log)")

    # ---- uses / purchases ----------------------------------------------------
    uses = read_jsonl(out_dir / "uses.jsonl")
    purchases = read_jsonl(out_dir / "purchases.jsonl")

    # ---- screenshots ---------------------------------------------------------
    if summary is not None and summary.get("screenshots"):
        screenshots = [item.get("file") for item in summary["screenshots"]
                       if isinstance(item, dict) and item.get("file")]
    else:
        screenshots = [path.name for path in
                       sorted(out_dir.glob("screen-*.png"), key=lambda p: _natural_key(p.name))]

    # ---- timeline ------------------------------------------------------------
    timeline_entries = []
    for index, event in enumerate(events):
        if conn_filter is not None and event.get("connection") not in (None, conn_filter):
            continue
        if opcode_filter is not None and event.get("kind") == "decoded" \
                and event.get("opcode") != opcode_filter:
            continue
        line = _timeline_line(event)
        if not line:
            continue
        is_wire = event.get("kind") in ("decoded", "sent")
        timeline_entries.append((index, line, is_wire))
    # When the cap bites, interaction events (moves, uses, purchases, rejections)
    # outrank wire frames: they are what the user did and what the lab answered.
    limit = limits["timeline"]
    if len(timeline_entries) <= limit:
        selected = timeline_entries
    else:
        interaction = [entry for entry in timeline_entries if not entry[2]]
        wire = [entry for entry in timeline_entries if entry[2]]
        if len(interaction) >= limit:
            selected = interaction[:limit]
        else:
            selected = interaction + wire[: limit - len(interaction)]
        selected.sort(key=lambda entry: entry[0])
    timeline = [line for _, line, _ in selected]
    timeline_total = len(timeline_entries)

    # ---- anomalies -----------------------------------------------------------
    anomalies = []
    for event in events:
        if event.get("kind") in ANOMALY_KINDS:
            anomalies.append({"kind": event.get("kind"), "seconds": event.get("seconds"),
                              "connection": event.get("connection"),
                              "error": event.get("error"), "reason": event.get("reason")})
    if summary is not None:
        if summary.get("error"):
            anomalies.append({"kind": "probe_error", "error": summary["error"]})
        for key in ("wine_returncode_before_cleanup", "wineserver_cleanup_returncode"):
            value = summary.get(key)
            if isinstance(value, int) and value != 0:
                anomalies.append({"kind": key, "returncode": value})
    for note in notes:
        if "unavailable" in note or "partial" in note:
            anomalies.append({"kind": "digest_note", "note": note})

    # ---- per-connection report ----------------------------------------------
    connections = []
    summary_conn = {item.get("id"): item for item in (summary or {}).get("connections") or []}
    for cid in conn_ids:
        conn_frames = [frame for frame in frames if frame.get("conn") == cid]
        by_opcode: dict[str, int] = {}
        for frame in conn_frames:
            key = frame.get("opcode_hex") or "?"
            by_opcode[key] = by_opcode.get(key, 0) + 1
        examples = []
        if conn_frames:
            grouped: dict[str, list[dict]] = {}
            for frame in conn_frames:
                grouped.setdefault(frame.get("opcode_hex") or "?", []).append(frame)
            for opcode in sorted(grouped):
                group = grouped[opcode]
                picks = {id(group[0]): group[0]}
                if len(group) > 1:
                    picks[id(group[-1])] = group[-1]
                examples.extend(picks.values())
        examples = examples[:limits["examples"]]
        received = sum(event.get("bytes", 0) for event in events
                       if event.get("kind") == "received" and event.get("connection") == cid)
        replayed = sum(event.get("bytes", 0) for event in events
                       if event.get("kind") == "replay_chunk")
        if summary_conn.get(cid, {}).get("bytes") is not None:
            c2s_bytes = summary_conn[cid]["bytes"]
        elif received:
            c2s_bytes = received
        elif kind == "replay":
            c2s_bytes = replayed
        else:
            c2s_bytes = sum(frame.get("wire_bytes") or 0 for frame in conn_frames)
        sent = sent_by_conn.get(cid, [])
        s2c_entry = s2c_by_conn.get(cid)
        connections.append({
            "id": cid,
            "peer": (summary_conn.get(cid) or {}).get("peer"),
            "c2s_bytes": c2s_bytes,
            "s2c_bytes": sum(event.get("bytes", 0) for event in sent) if sent else None,
            "frames_total": len(conn_frames),
            "by_opcode": by_opcode,
            "examples": [{"seconds": frame.get("seconds"), "opcode": frame.get("opcode_hex"),
                          "body_hex": (frame.get("body_hex") or "")[:128]} for frame in examples],
            "examples_truncated": len(conn_frames) > len(examples),
            "s2c": s2c_entry,
        })

    event_counts: dict[str, int] = {}
    for event in events:
        key = str(event.get("kind"))
        event_counts[key] = event_counts.get(key, 0) + 1

    generated = {
        "digest": 1,
        "limits": limits,
        "run": {
            "id": out_dir.name,
            "dir": str(out_dir),
            "kind": kind,
            "date": datetime.datetime.fromtimestamp(
                (summary_path if summary_path.is_file() else out_dir).stat().st_mtime
            ).isoformat(timespec="seconds"),
            "fixture": start_event.get("fixture"),
            "delivery": start_event.get("item_delivery") or (shop_event.get("delivery")),
            "reply_mode": (summary or {}).get("reply_mode"),
            "executable_sha256": (summary or {}).get("executable_sha256")
                                 or start_event.get("executable_sha256"),
            "executable_sha256_after": (summary or {}).get("executable_sha256_after"),
            "elapsed_seconds": (summary or {}).get("elapsed_seconds")
                               or (events[-1].get("seconds") if events else None),
            "notes": notes,
        },
        "connections": connections,
        "timeline": timeline,
        "timeline_total": timeline_total,
        "uses": uses,
        "purchases": purchases,
        "screenshots": screenshots,
        "anomalies": anomalies,
        "event_counts": event_counts,
    }
    return generated


def _render_s2c_frame(frame: dict, item_cap: int) -> str:
    summary = frame.get("summary")
    label = f"{frame.get('proto')} size={frame.get('size')}"
    if not summary:
        return f"{label} {str(frame.get('body_hex'))[:32]}"
    if "subtype" in summary:
        subtype = summary["subtype"]
        label += f" sub=0x{subtype:02x}" if isinstance(subtype, int) else f" sub={subtype}"
    if summary.get("wallet"):
        label += f" wallet={summary['wallet']}"
    if "entries" in summary:
        label += f" entries={summary['entries']}"
    items = summary.get("items") or []
    if items:
        rendered = ", ".join(f"c{i['slot']} t{i['type']}:{i['content']}x{i['count']}"
                             for i in items[:item_cap])
        more = "" if len(items) <= item_cap else f" (+{len(items) - item_cap} shown cap)"
        label += f" items[{rendered}{more}]"
    if summary.get("actor_id") is not None:
        label += (f" actor={summary['actor_id']} type={summary.get('type')} "
                  f"content={summary.get('content')} container={summary.get('container')} "
                  f"slot={summary.get('slot')}")
    return label


def render_markdown(digest: dict) -> str:
    run = digest.get("run", {})
    limits = digest.get("limits", {})
    lines: list[str] = []
    lines.append(f"# Run digest — {run.get('id')} ({run.get('kind')})")
    lines.append("")
    fields = [f"dir: {run.get('dir')}", f"date: {run.get('date')}"]
    if run.get("fixture"):
        fields.append(f"fixture: {run['fixture']}")
    if run.get("delivery"):
        fields.append(f"delivery: {run['delivery']}")
    if run.get("reply_mode"):
        fields.append(f"reply_mode: {run['reply_mode']}")
    if run.get("executable_sha256"):
        fields.append(f"exe: {str(run['executable_sha256'])[:16]}…")
    if run.get("elapsed_seconds") is not None:
        fields.append(f"duration: {run['elapsed_seconds']}s")
    lines.append("- " + " | ".join(fields))
    for note in run.get("notes") or []:
        lines.append(f"- note: {note}")
    lines.append("")

    lines.append(f"## Timeline ({digest.get('timeline_total', 0)} lines, "
                 f"showing {len(digest.get('timeline') or [])})")
    timeline = digest.get("timeline") or []
    lines.extend(f"- {line}" for line in timeline) if timeline else lines.append("- none")
    lines.append("")

    lines.append("## Connections")
    connections = digest.get("connections") or []
    if not connections:
        lines.append("- none")
    for conn in connections:
        line = (f"### conn {conn.get('id')} — c2s {conn.get('c2s_bytes')}B, "
                f"frames {conn.get('frames_total')}")
        if conn.get("s2c_bytes") is not None:
            line += f", s2c {conn.get('s2c_bytes')}B"
        lines.append(line)
        opcodes = ", ".join(f"{key}x{value}" for key, value in sorted(conn.get("by_opcode", {}).items()))
        lines.append(f"- opcodes: {opcodes or 'none'}")
        for example in conn.get("examples") or []:
            stamp = f"t={example['seconds']}" if example.get("seconds") is not None else "t=?"
            body = str(example.get("body_hex") or "")[:64]
            lines.append(f"- {stamp} c2s {example.get('opcode')} {body}")
        if conn.get("examples_truncated"):
            lines.append("- (examples truncated)")
        s2c = conn.get("s2c")
        if s2c:
            protos = ", ".join(f"{key}x{value}" for key, value in sorted(s2c.get("by_proto", {}).items()))
            lines.append(f"- s2c ({s2c.get('source')}, {s2c.get('decode')}): "
                         f"{s2c.get('frames_total')} frames [{protos}]")
            sequence = s2c.get("sequence") or []
            if sequence:
                lines.append(f"- s2c sequence: {' '.join(sequence)}"
                             + (" …" if s2c.get("frames_total", 0) > len(sequence) else ""))
            for frame in (s2c.get("frames") or [])[:16]:
                lines.append(f"  - {_render_s2c_frame(frame, limits.get('s2c_items', 6))}")
        else:
            lines.append("- s2c: none")
    lines.append("")

    lines.append(f"## Uses ({len(digest.get('uses') or [])})")
    for record in (digest.get("uses") or [])[:20]:
        lines.append("- " + json.dumps(record, separators=(",", ":")))
    lines.append("")
    lines.append(f"## Purchases ({len(digest.get('purchases') or [])})")
    for record in (digest.get("purchases") or [])[:20]:
        lines.append("- " + json.dumps(record, separators=(",", ":")))
    lines.append("")

    lines.append(f"## Screenshots ({len(digest.get('screenshots') or [])})")
    shots = digest.get("screenshots") or []
    lines.append("- " + ", ".join(shots[:24]) if shots else "- none")
    if len(shots) > 24:
        lines.append(f"- (+{len(shots) - 24} more)")
    lines.append("")

    anomalies = digest.get("anomalies") or []
    lines.append(f"## Anomalies ({len(anomalies)})")
    if anomalies:
        for anomaly in anomalies:
            detail = {key: value for key, value in anomaly.items() if value is not None}
            lines.append("- " + json.dumps(detail, separators=(",", ":")))
    else:
        lines.append("- none")
    lines.append("")

    counts = digest.get("event_counts") or {}
    lines.append("## Event counts")
    lines.append("- " + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
    lines.append("")
    return "\n".join(lines)


def _atomic_write(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


def write_digest(out_dir: Path, limits: dict | None = None, decoder=None) -> dict:
    """Best-effort digest writer for run hooks; never raises."""
    try:
        digest = build_digest(Path(out_dir), limits=limits, decoder=decoder)
        _atomic_write(Path(out_dir) / "digest.md", render_markdown(digest))
        _atomic_write(Path(out_dir) / "digest.json",
                      json.dumps(digest, indent=2, ensure_ascii=False) + "\n")
        return digest
    except Exception as error:  # noqa: BLE001 - hooks must keep the run intact
        return {"error": f"{type(error).__name__}: {error}"}


def _parse_int(text: str) -> int:
    return int(text, 0)


def follow(directory: Path | None, conn: int | None = None, opcode: int | None = None,
           poll: float = 0.3) -> int:
    target = Path(directory) if directory is not None else find_latest(require_summary=False)
    if target is None:
        print("session_digest: no run directory found", file=sys.stderr)
        return 1
    print(f"# following {target} (new C2S frames; Ctrl-C to stop)", flush=True)
    offsets: dict[Path, int] = {}
    pending: dict[Path, str] = {}
    try:
        while True:
            for path in sorted(target.glob("frames-*.jsonl"), key=lambda p: _natural_key(p.name)):
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                start = offsets.get(path, 0)
                if size < start:
                    start = 0
                if size <= start:
                    offsets.setdefault(path, size)
                    continue
                with path.open("rb") as handle:
                    handle.seek(start)
                    chunk = handle.read()
                offsets[path] = start + len(chunk)
                buffer = pending.pop(path, "") + chunk.decode("utf-8", "replace")
                lines = buffer.split("\n")
                pending[path] = lines.pop()
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    _print_follow_line(path, line, conn, opcode)
            time.sleep(poll)
    except KeyboardInterrupt:
        print("# stopped", flush=True)
    return 0


def _print_follow_line(path: Path, line: str, conn: int | None, opcode: int | None) -> None:
    try:
        record = json.loads(line)
    except ValueError:
        print(f"[{path.name}] {line[:160]}", flush=True)
        return
    if conn is not None and record.get("connection") != conn:
        return
    if opcode is not None and record.get("opcode") != opcode:
        return
    print(f"[{path.name}] conn={record.get('connection')} "
          f"{record.get('opcode_hex')} {record.get('body_hex', '')}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", nargs="?", type=Path,
                        help="Run directory (default: latest finished run).")
    parser.add_argument("--latest", action="store_true",
                        help="Explicitly choose the newest finished run.")
    parser.add_argument("--json", dest="as_json", action="store_true",
                        help="Print the digest JSON instead of markdown.")
    parser.add_argument("--write", action="store_true",
                        help="Write digest.md + digest.json into the run folder.")
    parser.add_argument("--follow", action="store_true",
                        help="Tail frames-<conn>.jsonl of a live run.")
    parser.add_argument("--conn", type=int, help="Only this connection.")
    parser.add_argument("--opcode", type=_parse_int, help="Only this C2S opcode (e.g. 0x51).")
    parser.add_argument("--max-frames", type=int, help="Cap example frames (default 40).")
    parser.add_argument("--no-s2c", action="store_true", help="Skip the S2C decode step.")
    args = parser.parse_args(argv)

    if args.follow:
        return follow(args.run, conn=args.conn, opcode=args.opcode)

    target = args.run if args.run is not None else find_latest(require_summary=True)
    if target is None:
        print("session_digest: no finished run with summary.json found", file=sys.stderr)
        return 1

    limits = {}
    if args.max_frames is not None:
        limits["examples"] = args.max_frames
    decoder = None if args.no_s2c else decode_s2c
    if args.write:
        if not (target / "summary.json").is_file():
            print("session_digest: --write requires a finished run (summary.json present)",
                  file=sys.stderr)
            return 1
        result = write_digest(target, limits=limits, decoder=decoder)
        if "error" in result and "digest" not in result:
            print(f"session_digest: digest failed: {result['error']}", file=sys.stderr)
            return 1
        print(f"wrote {target / 'digest.md'} and {target / 'digest.json'}")
        return 0

    digest = build_digest(target, limits=limits, decoder=decoder,
                          conn_filter=args.conn, opcode_filter=args.opcode)
    if args.as_json:
        print(json.dumps(digest, indent=2, ensure_ascii=False))
    else:
        print(render_markdown(digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
