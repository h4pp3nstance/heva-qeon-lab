"""Decode complete variable-wire requests before matching a lab transcript.

The Node worker supplies existing game tables/codec behind strict wire-length
checks. This adapter owns TCP buffering and replies only to known logical bytes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import select
import subprocess


def _repo_root() -> Path:
    """Marker walk-up (kept local until this module joins the package)."""
    env = os.environ.get("HEVALAB_REPO")
    if env:
        return Path(env).expanduser().resolve()
    cur = Path(__file__).resolve().parent
    for cand in (cur, *cur.parents):
        if not (cand / "package.json").is_file():
            continue
        if ((cand / "qeon" / "catalog").is_dir()
                or (cand / "data" / "catalog").is_dir()
                or (cand / "server" / "hevalab").is_dir()):
            return cand
    # Fallback only: marker walk-up above is the real resolution. From
    # labserver/common/ the repo root is four parents up (common ->
    # labserver -> tools -> qeon -> repo).
    return cur.parents[4] if len(cur.parents) > 4 else cur.parents[-1]


class DecodedPeer:
    def __init__(self, steps: list[dict], log_path: Path, on_frame, shop=None):
        # shop is accepted for call-site parity with boot_probe/interactive
        # server peers; the transcript-only peer never answers generated frames.
        del shop
        self.steps = steps
        self.step = 0
        self.last_index = None
        self.pending = bytearray()
        self.on_frame = on_frame
        # Optional predicate: a frame the transcript does not expect can still
        # be consumed when a responder owns it (e.g. a character-management
        # request repeated after the recorded step was used).
        self.claim = None
        for step in steps:
            if not step.get("request_logical_hex"):
                raise ValueError("Decoded transcript steps require request_logical_hex")
        self.log = log_path.open("xb")
        root = _repo_root()
        script = next((c for c in (root / "qeon" / "tools" / "wire_codec.cjs",
                                   root / "server" / "hevalab" / "common" / "wire_codec.cjs",
                                   root / "server" / "hevalab" / "game" / "wire_codec.cjs")
                       if c.is_file()), root / "qeon" / "tools" / "wire_codec.cjs")
        env = {**os.environ, "HEVALAB_REPO": str(root)}
        self.worker = subprocess.Popen(
            ["node", str(script)],
            cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.log, text=True, bufsize=1, env=env,
        )

    def step_opcode(self) -> int | None:
        """Wire opcode of the next expected request, when it is still pending."""
        if self.step >= len(self.steps):
            return None
        logical = self.steps[self.step].get("request_logical_hex") or ""
        try:
            raw = bytes.fromhex(logical)
        except ValueError:
            return None
        return int.from_bytes(raw[2:4], "little") if len(raw) >= 4 else None

    def query(self, index):
        self.worker.stdin.write(json.dumps({"hex": self.pending.hex(), "index": index}) + "\n")
        self.worker.stdin.flush()
        ready, _, _ = select.select([self.worker.stdout], [], [], 10)
        if not ready:
            raise RuntimeError("Packet codec did not reply within ten seconds")
        line = self.worker.stdout.readline()
        if not line:
            raise RuntimeError("Packet codec exited unexpectedly; inspect codec log")
        result = json.loads(line)
        if not result.get("ok"):
            raise ValueError(result.get("error", "Packet codec rejected request"))
        return result["frame"]

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        self.pending.extend(data)
        replies = []
        while len(self.pending) >= 6:
            candidates = [0] if self.last_index is None else [
                (self.last_index + increment) % 512 for increment in (1, 2)
            ]
            if self.step < len(self.steps) and "request_packet_index" in self.steps[self.step]:
                # Explicit, captured protocol phase reset; never scan arbitrary
                # indices to make a mismatching packet appear valid.
                candidates = [self.steps[self.step]["request_packet_index"]]
            decoded = []
            incomplete = False
            errors = []
            for index in candidates:
                try:
                    frame = self.query(index)
                    if frame is None:
                        incomplete = True
                    else:
                        decoded.append(frame)
                except ValueError as error:
                    errors.append(str(error))
            if len(decoded) > 1:
                raise RuntimeError("Ambiguous packet-index candidates")
            if not decoded:
                if incomplete:
                    break
                raise RuntimeError(f"Packet rejected for candidate indices {candidates}: {errors}")
            frame = decoded[0]
            consumed = frame["wireBytes"]
            if not 6 <= consumed <= len(self.pending):
                raise RuntimeError("Codec returned an invalid consumed length")
            del self.pending[:consumed]
            self.last_index = frame["index"]
            self.on_frame(frame)
            if self.step < len(self.steps):
                expected = self.steps[self.step]["request_logical_hex"].lower()
                if frame["logicalHex"] != expected:
                    claim = getattr(self, "claim", None)
                    if claim is not None and claim(frame):
                        # The responder owns this request. If it is the same
                        # protocol step as the expected one, consume that step
                        # too: its recorded reply is replaced by the owner's,
                        # and later frames (e.g. the 0xe3 key echo) must not
                        # match against a step that already happened.
                        if self.step_opcode() == frame.get("opcode"):
                            self.step += 1
                        continue
                    raise RuntimeError(f"Unknown logical request at transcript step {self.step + 1}")
                step = self.steps[self.step]
                # Legacy: early fixtures kept live entry frames in replayed_hex
                # and sent them verbatim. Raw logical frames are *not* decoded
                # by the client, so world_packets.cjs now encodes them into
                # response_hex; the field is only kept for old artifacts.
                replies.append((self.step + 1,
                                bytes.fromhex(step["response_hex"] + step.get("replayed_hex", ""))))
                self.step += 1
        return replies

    def close(self):
        try:
            self.worker.stdin.close()
            self.worker.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.worker.kill()
            self.worker.wait(timeout=3)
        finally:
            self.worker.stdout.close()
            self.log.close()
