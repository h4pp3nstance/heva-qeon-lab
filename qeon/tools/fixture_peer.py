"""Exact transcript responder for controlled experiments, not a game server.

Only explicitly listed request bytes trigger a reply. TCP segmentation and
coalescing are independent of the transcript boundaries. After the last step,
remaining client bytes are left for the probe's raw recorder and later analysis.

``FrameLog`` is the readable C2S frame record shared by the probe and the
interactive server: one JSON object per decoded frame with the opcode and body
hex, so a run can be read (or diffed) without running the wire codec again.
"""

from __future__ import annotations

import json
from pathlib import Path


def load_steps(path: Path) -> list[dict]:
    raw = json.loads(path.read_text())
    steps = raw if isinstance(raw, list) else [raw]
    if not 1 <= len(steps) <= 100:
        raise ValueError("Reply fixture must have 1..100 steps")
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError("Reply steps must be objects")
        # An explicitly empty response_hex marks an absorb-only step: the
        # transcript still has to match the client frame, but nothing is sent
        # back (used for the client's natural 0x4e/0x23 frames after entry).
        if "response_hex" not in step:
            raise ValueError("Reply steps require a response_hex")
        if not step.get("request_hex") and not step.get("request_logical_hex"):
            raise ValueError("Reply steps require raw or logical request bytes")
        if "request_packet_index" in step:
            index = step["request_packet_index"]
            if type(index) is not int or not 0 <= index < 512:
                raise ValueError("request_packet_index must be an integer in 0..511")
        if "connection" in step and (type(step["connection"]) is not int or not 1 <= step["connection"] <= 16):
            raise ValueError("connection must be an integer in 1..16")
        for key in ("request_hex", "request_logical_hex", "response_hex"):
            if key not in step:
                continue
            value = bytes.fromhex(step[key])
            lower = 0 if (key == "response_hex" and step[key] == "") else 1
            if not lower <= len(value) <= 65536:
                raise ValueError("Fixture request/response must have 1..65536 bytes")
    return steps


class FrameLog:
    """Append-only JSONL log of decoded C2S frames from the Node wire codec.

    Every record is a self-contained frame view: connection, opcode (decimal and
    hex), decoded body hex, full logical hex and wire byte count. The probe and
    the interactive server both write it, so the same ``frames-<conn>.jsonl``
    reading works for automated runs and for the user's manual session (where
    the transcript is exhausted and the raw stream alone is hard to read).

    Frames are decoded only on the decoded-reply path; exact-wire runs record
    raw streams and have nothing to decode here.
    """

    def __init__(self, path: Path):
        self.path = path
        self.handle = path.open("x")

    def write(self, connection_id: int, frame: dict) -> dict:
        opcode = frame.get("opcode")
        if type(opcode) is not int or not 0 <= opcode <= 0xFFFF:
            raise ValueError("decoded frame requires an opcode in 0..0xffff")
        record = {"connection": connection_id, "opcode": opcode,
                  "opcode_hex": f"0x{opcode:02x}",
                  "body_hex": frame.get("bodyHex", ""),
                  "logical_hex": frame.get("logicalHex", ""),
                  "wire_bytes": frame.get("wireBytes")}
        self.handle.write(json.dumps(record) + "\n")
        self.handle.flush()
        return record

    def close(self) -> None:
        if not self.handle.closed:
            self.handle.close()


class FixturePeer:
    def __init__(self, steps: list[dict]):
        if any(not step.get("request_hex") for step in steps):
            raise ValueError("Exact-wire mode requires request_hex for every step")
        self.steps = steps
        self.index = 0
        self.pending = bytearray()

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        replies = []
        if self.index == len(self.steps):
            return replies
        self.pending.extend(data)
        while self.index < len(self.steps):
            request = bytes.fromhex(self.steps[self.index]["request_hex"])
            compared = min(len(request), len(self.pending))
            if self.pending[:compared] != request[:compared]:
                raise ValueError(f"Request differs from exact reply fixture at step {self.index + 1}")
            if len(self.pending) < len(request):
                break
            del self.pending[:len(request)]
            replies.append((self.index + 1, bytes.fromhex(self.steps[self.index]["response_hex"])))
            self.index += 1
        if self.index == len(self.steps):
            self.pending.clear()
        return replies
