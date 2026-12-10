"""Extract the live character-info body (S2C 0x15) into a fixture template.

The lab used to invent its character: buildSpawn wrote level 1, job 1, 80 HP
and an empty skill list, so the client opened the tutorial with a locked skill
tree and an empty hotbar. The recorded server sends the real character instead --
captures/sesi-referensi S2C 0x15 at t=0.322 carries level 70, job
122 (warrior), 9869 HP, 2677 MP and six learned-skill records, and the client
draws its hotbar from exactly that body.

This tool freezes one recorded body into qeon/catalog/char-info-template.json
so the fixture builder can clone it, patch the fields a lab run owns
(character id, level, hit points, name, zone, position) and keep everything
else byte-identical. The character name is removed before writing: the body
ends with the name as NUL-terminated ASCII, and that offset is recorded
instead.

Usage:
    python3 qeon/tools/char_template.py --capture captures/<file>.txt \
        --out qeon/catalog/char-info-template.json [--time 0.322]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

# Field offsets inside the 0x15 body, all little-endian, verified against the
# live capture and mirrored by world_packets.cjs buildSpawn.
OFFSETS = {
    "characterId": (0, 4),
    "appearance": (4, 1),
    "hp": (13, 4),
    "mp": (17, 4),
    "level": (21, 2),
    "job": (23, 2),
    "mapId": (38, 2),
    "position": (40, 8),
    # Skill points: the live tutorial character carries 399 here, and copying
    # these bytes is what turns the skill window's "Skill Point 0" into 399.
    "skillPoints": (0x3a, 2),
    "skillPointsTotal": (0x3c, 2),
}
# Where buildSpawn().body puts the name in the bodies this lab sends.
LAB_NAME_OFFSET = 0x800

FRAME = re.compile(r"t=\s*([\d.]+)\s+S2C proto=0x0015 len=(\d+) wire=\d+"
                   r"(?: idx=\d+)? body=([0-9a-f]+)")
ANY_FRAME = re.compile(r"t=\s*([\d.]+)\s+S2C proto=0x([0-9a-f]+) len=(\d+) wire=\d+"
                       r"(?: idx=\d+)? body=([0-9a-f]+)")

# Opcodes the lab builds itself (0x15 spawn, 0x16 containers, 0x23 ready, 0x01
# subtype 0xf0 cash, 0x0f transfer, 0x33 url, 0x12/0x08/0x04 login) stay out of
# the replayed entry bundle: the lab replaces them with its own state.
BUNDLE_OPCODES = {0x51, 0x18, 0x21, 0x56, 0x87}
BUNDLE_CASH_SUBTYPES = {0x01: {0xe0, 0xe1, 0xe2, 0xe3}}


def read_bodies(capture: Path) -> list[tuple[float, bytes]]:
    bodies = []
    for line in capture.read_text(errors="replace").splitlines():
        match = FRAME.search(line)
        if match:
            bodies.append((float(match.group(1)), bytes.fromhex(match.group(3))))
    return bodies


def name_span(body: bytes) -> tuple[int, int]:
    """(start, end) of the NUL-terminated ASCII name that ends the body."""
    end = len(body) - 1 if body.endswith(b"\0") else len(body)
    start = body.rfind(b"\0", 0, end) + 1
    return start, end


def entry_bundle(capture: Path) -> list[dict]:
    """S2C frames the recorded server pushes right after the character spawn.

    The lab builds the character and its containers itself, but never sends the
    skill/state blocks the recorded server follows them with. Replaying them one at
    a time is how the skill window gets bisected without guessing layouts.
    """
    frames = []
    for line in capture.read_text(errors="replace").splitlines():
        match = ANY_FRAME.search(line)
        if not match:
            continue
        seconds = float(match.group(1))
        opcode = int(match.group(2), 16)
        body = bytes.fromhex(match.group(4))
        if seconds > 2.5 or not body:
            continue
        allowed = BUNDLE_CASH_SUBTYPES.get(opcode)
        if opcode in BUNDLE_OPCODES or (allowed and body[0] in allowed):
            frames.append({"seconds": seconds, "opcode": opcode, "hex": body.hex()})
    return frames


def structured_blocks(body: bytes, name_start: int) -> list[dict]:
    """Byte ranges outside the head and the name that carry records.

    The live body is mostly zero: a head, a small table at 0x170, the
    equipment records at 0x620, then the name. Freezing those ranges lets a
    lab run copy one table at a time instead of cloning the whole body (which
    crashed the client in beach-skill-02).
    """
    runs: list[list[int]] = []
    for offset in range(0x30, name_start):
        if body[offset]:
            if runs and offset - runs[-1][1] <= 0x10:
                runs[-1][1] = offset + 1
            else:
                runs.append([offset, offset + 1])
    blocks = []
    for start, end in runs:
        start -= start % 4
        blocks.append({"offset": start, "bytes": end - start,
                       "hex": body[start:end].hex()})
    return blocks


def describe(body: bytes, time: float, capture: Path) -> dict:
    name_start, name_end = name_span(body)
    name = body[name_start:name_end]
    if not name.isascii():
        raise ValueError("the trailing name is not ASCII")
    fields = {name_: int.from_bytes(body[start:start + size], "little")
              for name_, (start, size) in OFFSETS.items()}
    # Learned skills live in the two blocks the client fills its hotbar from;
    # record them so a later reader can see what the template carries.
    skills = []
    for offset in range(0x288, name_start - 4, 4):
        value = int.from_bytes(body[offset:offset + 4], "little")
        if value and 0x10000 <= value <= 0xFFFFF:
            skills.append({"offset": offset, "id": value})
    sanitized = bytearray(body)
    sanitized[name_start:name_end] = b"\0" * (name_end - name_start)
    return {
        "source": {
            "capture": str(capture),
            "seconds": time,
            "note": "S2C 0x15 character info of the live tutorial character; the "
                    "trailing name was blanked before writing, see nameOffset.",
        },
        "bodyBytes": len(body),
        "bodySha256": hashlib.sha256(body).hexdigest(),
        "nameOffset": name_start,
        "nameLength": name_end - name_start,
        "fields": fields,
        "skillCandidates": skills,
        "blocks": structured_blocks(body, name_start),
        "bodyHex": bytes(sanitized).hex(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--time", type=float, default=None,
                        help="pick the frame at this second (default: the first)")
    parser.add_argument("--bundle-out", type=Path, default=None,
                        help="also write the live entry frames (skill/state blocks)")
    args = parser.parse_args()
    bodies = read_bodies(args.capture)
    if not bodies:
        raise SystemExit("no S2C 0x15 body in that capture")
    time, body = next(((t, b) for t, b in bodies if t == args.time), bodies[0]) \
        if args.time is not None else bodies[0]
    if args.time is not None and time != args.time:
        raise SystemExit(f"no S2C 0x15 at t={args.time}")
    template = describe(body, time, args.capture)
    args.out.write_text(json.dumps(template, indent=2) + "\n")
    if args.bundle_out:
        frames = entry_bundle(args.capture)
        args.bundle_out.write_text(json.dumps(
            {"source": str(args.capture), "frames": frames}, indent=2) + "\n")
        print(f"wrote {args.bundle_out}: {len(frames)} entry frames")
    fields = template["fields"]
    print(f"wrote {args.out}: {template['bodyBytes']} B, "
          f"{len(template['blocks'])} blocks, level {fields['level']}, "
          f"job {fields['job']}, hp {fields['hp']}, mp {fields['mp']}, "
          f"name offset {template['nameOffset']}, "
          f"{len(template['skillCandidates'])} skill-like dwords")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
