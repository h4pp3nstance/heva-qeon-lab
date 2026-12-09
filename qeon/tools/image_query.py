#!/usr/bin/env python3
"""Read-only static queries over the Qeon primary image dump (Level C toolkit).

Replaces the ad-hoc ``/tmp/qeon-lab/re_*.py`` scripts with one stable CLI.
Default target: ``qeon/artifacts/boot-original-04/image.bin`` (5,922,816 bytes,
sha256 ``2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c``),
a loaded-memory image whose file offset equals the RVA and whose base VA is
``0x400000``; override with ``--image`` or ``QEON_IMAGE``.

Subcommands (all read-only): ``disasm``, ``refs``, ``callsites``, ``funcstart``,
``jumptable``, ``backwalk``, ``strings``, ``pattern``. Exit codes: 0 success,
1 validation failure, 2 usage error, 3 image missing.

Sweep cache -- used only by ``callsites``, ``backwalk`` and ``funcstart``:

* path ``qeon/work/cache/disasm-<sha256[:16]>.bin`` (``qeon/work`` gitignored),
* ``QDASM1`` format, sections are fixed-width ``array`` blocks plus one op_str
  blob, so loading costs tens of MB of RSS instead of the ~800 MB the old
  pickle-of-tuples cache needed,
* written atomically (tmp file + :func:`os.replace`), rebuilt when the image
  hash changes or the file fails validation; ``--no-cache`` keeps it in memory.

Format ``QDASM1`` (little-endian, native ``array`` layout)::

    magic      7s    b"QDASM1\\0"
    count      u32   number of swept instructions
    blob_len   u32   total op_str bytes
    image_size u32   image length the sweep was built from
    mnem_count u32   distinct mnemonics
    addr       u32[count]  absolute VAs, strictly ascending
    size       u8 [count]
    mnem_id    u16[count]  index into the mnemonic table
    op_off     u32[count]  op_str start offset into the blob
    blob       u8 [blob_len]
    mnemonics  (u8 len + bytes)[mnem_count]

Examples::

    python3 qeon/tools/image_query.py disasm 0x4f7546 0x40 --annotate
    python3 qeon/tools/image_query.py refs 0x4f0f76
    python3 qeon/tools/image_query.py callsites 0x4f0f76 --args --limit 3
    python3 qeon/tools/image_query.py jumptable 0x4d2166 --count 0x20 --width 4
    python3 qeon/tools/image_query.py strings --match AItem.cpp --wide
"""

from __future__ import annotations

import argparse
import array
import bisect
import hashlib
import json
import os
import re
import struct
import sys
import time
from pathlib import Path

try:
    import capstone
except ImportError:  # optional: only disassembly and xref commands need it
    capstone = None

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IMAGE = ROOT / "artifacts" / "boot-original-04" / "image.bin"
CACHE_DIR = ROOT / "work" / "cache"
BASE = 0x400000
MAGIC = b"QDASM1\0"
MAX_DISASM = 0x4000
MAX_INSNS = 1 << 24
MAX_MNEMONICS = 1 << 12
MAX_BLOB = 1 << 26
HEADER = struct.Struct("<7sIIII")
BOUNDARIES = frozenset({"call", "jmp", "leave"})
CALL_OPCODE = 0xE8
JMP_OPCODE = 0xE9
SWEEP_SOURCE = "linear-sweep (heuristic boundaries); prologue_validated: false"

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_USAGE = 2
EXIT_NO_IMAGE = 3

PROLOGUES = {
    b"\x55\x8b\xec": "55 8b ec",
    b"\x55\x89\xe5": "55 89 e5",
}
PUSH_OPCODES = (0x53, 0x56, 0x57)
PUSH_FOLLOW = (0x8b, 0x83, 0x6a)


class ValidationError(Exception):
    """A request that cannot be answered against this image (exit code 1)."""


class Image:
    """Byte image with VA helpers; the file offset equals the RVA."""

    def __init__(self, data: bytes, path: Path):
        if not data:
            raise ValueError("image is empty")
        self.data = data
        self.path = Path(path)
        self.sha256 = hashlib.sha256(data).hexdigest()

    @classmethod
    def load(cls, path: Path) -> Image:
        """Read the whole image; raises OSError when the file is unreadable."""
        path = Path(path)
        return cls(path.read_bytes(), path)

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def end(self) -> int:
        return BASE + len(self.data)

    def contains(self, va: int) -> bool:
        return BASE <= va < self.end

    def offset(self, va: int) -> int:
        return va - BASE

    def read(self, va: int, length: int) -> bytes:
        return self.data[self.offset(va):self.offset(va) + length]

    def check(self, va: int, length: int = 0) -> None:
        if not self.contains(va) or va + length > self.end:
            raise ValidationError(
                f"range {va:#x}+{length:#x} is outside the image "
                f"[{BASE:#x}, {self.end:#x})")


def _disassembler(detail: bool = False) -> capstone.Cs:
    if capstone is None:
        raise RuntimeError(
            "capstone is required for disassembly; "
            "install it with: pip install -r requirements.txt")
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    decoder.detail = detail
    return decoder


class Sweep:
    """Compact linear-sweep index over one image (see the QDASM1 layout)."""

    __slots__ = ("image_size", "addrs", "sizes", "mnem_ids", "op_offsets", "blob", "mnemonics")

    def __init__(self, image_size: int, addrs: array.array, sizes: array.array,
                 mnem_ids: array.array, op_offsets: array.array, blob: bytes,
                 mnemonics: tuple[str, ...]):
        self.image_size = image_size
        self.addrs = addrs
        self.sizes = sizes
        self.mnem_ids = mnem_ids
        self.op_offsets = op_offsets
        self.blob = blob
        self.mnemonics = mnemonics

    def __len__(self) -> int:
        return len(self.addrs)

    def address(self, index: int) -> int:
        return self.addrs[index]

    def size(self, index: int) -> int:
        return self.sizes[index]

    def mnemonic(self, index: int) -> str:
        return self.mnemonics[self.mnem_ids[index]]

    def operand(self, index: int) -> str:
        begin = self.op_offsets[index]
        end = self.op_offsets[index + 1] if index + 1 < len(self.op_offsets) else len(self.blob)
        return self.blob[begin:end].decode("latin-1")

    def instruction(self, index: int) -> tuple[int, int, str, str]:
        return (self.addrs[index], self.sizes[index], self.mnemonic(index), self.operand(index))

    def index_at(self, va: int) -> int:
        """Return the sweep index whose instruction starts at ``va`` or -1."""
        index = bisect.bisect_left(self.addrs, va)
        if index < len(self.addrs) and self.addrs[index] == va:
            return index
        return -1

    def index_before(self, va: int) -> int:
        """Return the last sweep index with ``address < va`` or -1."""
        return bisect.bisect_left(self.addrs, va) - 1


def build_sweep(image: Image, note=None) -> Sweep:
    """Linear-sweep the whole image once, resyncing +1 byte on bad decode."""
    started = time.monotonic()
    decoder = _disassembler()
    data = image.data
    total = len(data)
    addrs = array.array("I")
    sizes = array.array("B")
    mnem_ids = array.array("H")
    op_offsets = array.array("I")
    blob = bytearray()
    mnemonic_ids: dict[str, int] = {}
    mnemonics: list[str] = []
    position = 0
    while position < total:
        for address, size, mnemonic, operand in decoder.disasm_lite(
                data[position:position + 16], BASE + position):
            mnem_id = mnemonic_ids.get(mnemonic)
            if mnem_id is None:
                mnem_id = len(mnemonics)
                mnemonic_ids[mnemonic] = mnem_id
                mnemonics.append(mnemonic)
            addrs.append(address)
            sizes.append(size)
            mnem_ids.append(mnem_id)
            op_offsets.append(len(blob))
            blob += operand.encode("latin-1", "replace")
            position += size
            break
        else:
            position += 1
    if note is not None:
        note(f"sweep: {len(addrs)} instruction(s) in {time.monotonic() - started:.1f} s")
    return Sweep(total, addrs, sizes, mnem_ids, op_offsets, bytes(blob), tuple(mnemonics))


def cache_path(image: Image, cache_dir: Path | None = None) -> Path:
    """Cache file for this image identity (first 16 sha256 hex digits)."""
    return Path(cache_dir or CACHE_DIR) / f"disasm-{image.sha256[:16]}.bin"


def write_sweep(sweep: Sweep, path: Path) -> None:
    """Serialize the sweep atomically (tmp file + :func:`os.replace`)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp{os.getpid()}")
    try:
        with temporary.open("wb") as handle:
            handle.write(HEADER.pack(MAGIC, len(sweep), len(sweep.blob),
                                     sweep.image_size, len(sweep.mnemonics)))
            sweep.addrs.tofile(handle)
            sweep.sizes.tofile(handle)
            sweep.mnem_ids.tofile(handle)
            sweep.op_offsets.tofile(handle)
            handle.write(sweep.blob)
            for name in sweep.mnemonics:
                raw = name.encode("ascii", "replace")
                handle.write(bytes((len(raw),)) + raw)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def load_sweep(image: Image, path: Path) -> Sweep:
    """Load and validate one QDASM1 cache file; raises ValueError when invalid."""
    if array.array("I").itemsize != 4 or array.array("H").itemsize != 2:
        raise ValueError("QDASM1 requires 4-byte 'I' and 2-byte 'H' array items")
    with Path(path).open("rb") as handle:
        magic, count, blob_len, image_size, mnem_count = HEADER.unpack(handle.read(HEADER.size))
        if magic != MAGIC:
            raise ValueError("bad magic")
        if image_size != image.size:
            raise ValueError(f"image size mismatch ({image_size} != {image.size})")
        if not 0 < count <= MAX_INSNS:
            raise ValueError(f"implausible instruction count {count}")
        if not 0 <= blob_len <= MAX_BLOB:
            raise ValueError(f"implausible op_str blob length {blob_len}")
        if not 0 < mnem_count <= MAX_MNEMONICS:
            raise ValueError(f"implausible mnemonic count {mnem_count}")
        addrs = array.array("I")
        sizes = array.array("B")
        mnem_ids = array.array("H")
        op_offsets = array.array("I")
        addrs.fromfile(handle, count)
        sizes.fromfile(handle, count)
        mnem_ids.fromfile(handle, count)
        op_offsets.fromfile(handle, count)
        blob = handle.read(blob_len)
        if len(blob) != blob_len:
            raise ValueError("truncated op_str blob")
        mnemonics = []
        for _ in range(mnem_count):
            length = handle.read(1)
            if len(length) != 1:
                raise ValueError("truncated mnemonic table")
            raw = handle.read(length[0])
            if len(raw) != length[0] or not raw:
                raise ValueError("truncated mnemonic name")
            mnemonics.append(raw.decode("ascii", "replace"))
        if handle.read(1):
            raise ValueError("trailing bytes after the mnemonic table")
    if addrs[0] < BASE or addrs[-1] >= image.end:
        raise ValueError("instruction address outside the image")
    if op_offsets[0] != 0 or op_offsets[-1] >= max(blob_len, 1):
        raise ValueError("op_str offsets are inconsistent")
    for index in range(count):
        if not 1 <= sizes[index] <= 15 or mnem_ids[index] >= mnem_count:
            raise ValueError(f"instruction entry {index} is inconsistent")
        if index and addrs[index - 1] >= addrs[index]:
            raise ValueError(f"instruction {index} is not ordered after {index - 1}")
        if index and op_offsets[index - 1] > op_offsets[index]:
            raise ValueError(f"op_str offset {index} is not ordered")
    return Sweep(image_size, addrs, sizes, mnem_ids, op_offsets, blob, tuple(mnemonics))


def _note(message: str) -> None:
    print(message, file=sys.stderr)


def open_sweep(image: Image, *, use_cache: bool = True, cache_dir: Path | None = None,
               note=_note) -> Sweep:
    """Load the cached sweep or rebuild it; corrupt caches are replaced."""
    path = cache_path(image, cache_dir)
    if use_cache:
        if path.exists():
            try:
                return load_sweep(image, path)
            except (ValueError, EOFError, struct.error, OSError) as error:
                note(f"cache: {path.name} is invalid ({error}); rebuilding")
        else:
            note(f"cache: {path.name} is missing; building the sweep (~15 s on the full image)")
    else:
        path = None
    sweep = build_sweep(image, note=note)
    if path is not None:
        try:
            write_sweep(sweep, path)
            note(f"cache: wrote {path} ({path.stat().st_size} bytes)")
        except OSError as error:
            note(f"cache: cannot write {path} ({error}); continuing without one")
    return sweep


def scan_imm32(data: bytes, value: int) -> list[int]:
    """Absolute VAs of every little-endian dword equal to ``value``."""
    needle = struct.pack("<I", value & 0xFFFFFFFF)
    found = []
    start = 0
    while True:
        position = data.find(needle, start)
        if position < 0:
            return found
        found.append(BASE + position)
        start = position + 1


def scan_rel32(data: bytes, target: int, opcodes=(CALL_OPCODE, JMP_OPCODE)) -> list[int]:
    """Absolute VAs of every ``e8``/``e9 rel32`` instruction targeting ``target``."""
    found = []
    for opcode in opcodes:
        needle = bytes((opcode,))
        start = 0
        while True:
            position = data.find(needle, start)
            if position < 0:
                break
            if position + 5 <= len(data):
                relative = struct.unpack_from("<i", data, position + 1)[0]
                if BASE + position + 5 + relative == target:
                    found.append(BASE + position)
            start = position + 1
    return sorted(found)


def format_insn(address: int, raw: bytes | None, mnemonic: str, operand: str) -> str:
    body = f"{raw.hex():<20} {mnemonic} {operand}".rstrip() if raw is not None \
        else f"{mnemonic} {operand}".rstrip()
    return f"{address:#010x}  {body}"


def window_before(sweep: Sweep, index: int, count: int) -> list[int]:
    """Sweep indices of the instructions before ``index``, stopping at a boundary."""
    out = []
    for cursor in range(index - 1, -1, -1):
        out.append(cursor)
        mnemonic = sweep.mnemonic(cursor)
        if mnemonic in BOUNDARIES or mnemonic.startswith("ret"):
            break
        if len(out) >= count:
            break
    out.reverse()
    return out


def call_sites(image: Image, sweep: Sweep, target: int) -> list[int]:
    """VAs of direct ``e8 rel32`` calls whose target is ``target``."""
    found = []
    for index in range(len(sweep)):
        if sweep.sizes[index] != 5 or sweep.mnemonics[sweep.mnem_ids[index]] != "call":
            continue
        address = sweep.addrs[index]
        offset = image.offset(address)
        if image.data[offset] != CALL_OPCODE:
            continue
        relative = struct.unpack_from("<i", image.data, offset + 1)[0]
        if address + 5 + relative == target:
            found.append(address)
    return found


def prologue_pattern(data: bytes, offset: int) -> str | None:
    """Common prologue at ``offset``: ``55 8b ec`` / ``55 89 e5`` / push+op."""
    window = data[offset:offset + 3]
    if len(window) >= 3 and bytes(window[:3]) in PROLOGUES:
        return PROLOGUES[bytes(window[:3])]
    if len(window) >= 2 and window[0] in PUSH_OPCODES and window[1] in PUSH_FOLLOW:
        return bytes(window[:2]).hex(" ")
    return None


def find_func_start(image: Image, sweep: Sweep, va: int, limit: int) -> dict:
    """Nearest preceding sweep boundary that looks like a function prologue."""
    image.check(va)
    lowest = max(BASE, va - limit)
    cursor = sweep.index_at(va)
    if cursor < 0:
        cursor = sweep.index_before(va)
    scanned = 0
    first = None
    while cursor >= 0 and sweep.addrs[cursor] >= lowest:
        if first is None:
            first = sweep.addrs[cursor]
        scanned += 1
        pattern = prologue_pattern(image.data, image.offset(sweep.addrs[cursor]))
        if pattern:
            return {"query": va, "candidate": sweep.addrs[cursor], "pattern": pattern,
                    "confidence": "heuristic", "scanned_instructions": scanned,
                    "scanned_from": first, "limit": limit, "sweep_boundary": True}
        cursor -= 1
    return {"query": va, "candidate": None, "pattern": None, "confidence": "heuristic",
            "scanned_instructions": scanned, "scanned_from": first, "limit": limit,
            "sweep_boundary": True}


def read_table(image: Image, va: int, count: int, width: int) -> list[int]:
    """Read ``count`` entries of ``width`` bytes at ``va``."""
    if count <= 0:
        raise ValidationError("--count must be positive")
    image.check(va, count * width)
    offset = image.offset(va)
    if width == 1:
        return list(image.data[offset:offset + count])
    return list(struct.unpack_from(f"<{count}I", image.data, offset))


def compile_pattern(pattern: str) -> re.Pattern:
    """Translate a hex pattern with ``??`` wildcards into a byte regex."""
    tokens = pattern.split()
    if not tokens:
        raise ValueError("empty pattern")
    parts = []
    for token in tokens:
        if token in ("?", "??"):
            parts.append(b".")
        elif re.fullmatch(r"[0-9a-fA-F]{2}", token):
            parts.append(re.escape(bytes.fromhex(token)))
        else:
            raise ValueError(f"bad pattern token {token!r} (use hex bytes or ??)")
    return re.compile(b"".join(parts))


def cmd_disasm(image: Image, args: argparse.Namespace) -> dict:
    length = min(args.length, MAX_DISASM)
    if length <= 0:
        raise ValidationError("LEN must be positive")
    image.check(args.start)
    code = image.read(args.start, length)
    decoder = _disassembler(detail=args.annotate)
    instructions = []
    for insn in decoder.disasm(code, args.start):
        notes = []
        if args.annotate:
            for operand in insn.operands:
                if operand.type == capstone.x86.X86_OP_IMM and image.contains(operand.imm):
                    notes.append(f"-> {operand.imm:#x}")
                elif operand.type == capstone.x86.X86_OP_MEM and image.contains(operand.mem.disp):
                    notes.append(f"mem {operand.mem.disp:#x}")
        instructions.append({"address": insn.address, "bytes": insn.bytes.hex(),
                             "mnemonic": insn.mnemonic, "op_str": insn.op_str,
                             "annotation": "; ".join(notes)})
    return {"start": args.start, "length": length, "capped": length != args.length,
            "annotate": bool(args.annotate), "instructions": instructions,
            "source": "capstone CS_ARCH_X86/CS_MODE_32"}


def render_disasm(result: dict) -> list[str]:
    lines = [f"disasm {result['start']:#x} {result['length']:#x} "
             f"({len(result['instructions'])} instruction(s){', capped' if result['capped'] else ''})"]
    for row in result["instructions"]:
        line = format_insn(row["address"], bytes.fromhex(row["bytes"]),
                           row["mnemonic"], row["op_str"])
        if row["annotation"]:
            line += f"  ; {row['annotation']}"
        lines.append(line)
    return lines


def cmd_refs(image: Image, args: argparse.Namespace) -> dict:
    if args.limit < 0:
        raise ValidationError("--limit must not be negative")
    imm = scan_imm32(image.data, args.target) if args.kind in ("imm", "all") else []
    calls = scan_rel32(image.data, args.target) if args.kind in ("calls", "all") else []
    entries = sorted([{"kind": "imm32", "address": va} for va in imm]
                     + [{"kind": "call/jmp", "address": va} for va in calls],
                     key=lambda row: (row["address"], row["kind"]))
    return {"target": args.target, "kind": args.kind, "counts": {"imm32": len(imm),
            "calls": len(calls)}, "total": len(entries), "limit": args.limit,
            "entries": entries[:args.limit], "truncated": len(entries) > args.limit}


def render_refs(result: dict) -> list[str]:
    counts = result["counts"]
    lines = [f"refs to {result['target']:#x}: {result['total']} total "
             f"(imm32: {counts['imm32']}, call/jmp: {counts['calls']}, "
             f"kind: {result['kind']}, limit: {result['limit']})"]
    for row in result["entries"]:
        lines.append(f"  {row['address']:#x}  {row['kind']}")
    if result["truncated"]:
        lines.append(f"showing {len(result['entries'])} of {result['total']} reference(s)")
    return lines


def cmd_callsites(image: Image, args: argparse.Namespace) -> dict:
    if args.limit < 0:
        raise ValidationError("--limit must not be negative")
    if args.window <= 0:
        raise ValidationError("--window must be positive")
    sweep = open_sweep(image, use_cache=not args.no_cache, note=args.note)
    sites = call_sites(image, sweep, args.target)
    entries = []
    for address in sites[:args.limit]:
        index = sweep.index_at(address)
        window = window_before(sweep, index, args.window)
        pushes = [{"address": sweep.addrs[i], "operand": sweep.operand(i)}
                  for i in window if sweep.mnemonic(i) == "push"]
        entries.append({"address": address, "window": [
            {"address": sweep.addrs[i], "size": sweep.sizes[i],
             "bytes": image.read(sweep.addrs[i], sweep.sizes[i]).hex(),
             "mnemonic": sweep.mnemonic(i), "op_str": sweep.operand(i)} for i in window],
            "pushes": pushes})
    return {"target": args.target, "source": SWEEP_SOURCE, "prologue_validated": False,
            "boundaries": ["call", "ret", "jmp", "leave"], "window": args.window,
            "limit": args.limit, "args": bool(args.args), "site_count": len(sites),
            "shown": min(len(sites), args.limit), "truncated": len(sites) > args.limit,
            "sites": entries}


def render_callsites(result: dict) -> list[str]:
    lines = [f"source: {result['source']}",
             f"target: {result['target']:#x}  sites: {result['site_count']} "
             f"(showing {result['shown']}, limit {result['limit']}, window {result['window']}, "
             f"boundaries {'|'.join(result['boundaries'])})"]
    for site in result["sites"]:
        lines.append("")
        lines.append(f"### {site['address']:#x} -> {result['target']:#x}")
        if result["args"]:
            for push in site["pushes"]:
                lines.append(f"  push {push['operand']}   ({push['address']:#010x})")
            lines.append(f"  call {result['target']:#x}   ({site['address']:#010x})")
            lines.append(f"  pushes: {len(site['pushes'])}")
        else:
            for row in site["window"]:
                line = "  " + format_insn(row["address"], bytes.fromhex(row["bytes"]),
                                          row["mnemonic"], row["op_str"])
                lines.append(line + ("   <-- site" if row["address"] == site["address"] else ""))
            lines.append("  " + format_insn(site["address"], None, "call",
                                            f"{result['target']:#x}") + "   <-- site")
    if result["truncated"]:
        lines.append(f"showing {result['shown']} of {result['site_count']} site(s)")
    return lines


def cmd_funcstart(image: Image, args: argparse.Namespace) -> dict:
    if args.limit <= 0:
        raise ValidationError("--limit must be positive")
    sweep = open_sweep(image, use_cache=not args.no_cache, note=args.note)
    return find_func_start(image, sweep, args.start, args.limit)


def render_funcstart(result: dict) -> list[str]:
    origin = f" from {result['scanned_from']:#x}" if result["scanned_from"] is not None else ""
    if result["candidate"] is None:
        return [f"funcstart {result['query']:#x}: unknown (confidence: {result['confidence']})",
                f"  no common prologue within {result['limit']:#x} bytes "
                f"({result['scanned_instructions']} sweep instruction(s) back{origin})"]
    return [f"funcstart {result['query']:#x}: candidate {result['candidate']:#x} "
            f"(confidence: {result['confidence']}, prologue {result['pattern']}, "
            f"sweep boundary: {'yes' if result['sweep_boundary'] else 'no'})",
            f"  scanned {result['scanned_instructions']} sweep instruction(s) back "
            f"within {result['limit']:#x} bytes"]


def cmd_jumptable(image: Image, args: argparse.Namespace) -> dict:
    if args.count < 0:
        raise ValidationError("--count must not be negative")
    entries = read_table(image, args.va, args.count, args.width)
    rows = []
    resolved = 0
    for index, value in enumerate(entries):
        is_resolved = args.width == 4 and args.base <= value < args.base + image.size
        resolved += int(is_resolved)
        rows.append({"index": index, "value": value, "resolved": bool(is_resolved)})
    ratio = resolved / len(entries) if entries else 0.0
    if args.width == 4 and entries and resolved == 0:
        raise ValidationError(
            f"no dword at {args.va:#x} resolves into [{args.base:#x}, "
            f"{args.base + image.size:#x}) -- refusing to report this as a table; "
            f"check the VA (TOOLING.md section 6: byte table and dword table "
            f"are separate)")
    return {"va": args.va, "width": args.width, "count": len(entries), "base": args.base,
            "image_range": [args.base, args.base + image.size], "entries": rows,
            "resolved": resolved, "resolved_ratio": ratio}


def render_jumptable(result: dict) -> list[str]:
    lines = [f"jumptable {result['va']:#x} width {result['width']} count {result['count']} "
             f"base {result['base']:#x}"]
    for row in result["entries"]:
        if result["width"] == 4:
            mark = "resolved" if row["resolved"] else "unresolved"
            lines.append(f"  [{row['index']:#04x}]  {row['value']:#010x}  {mark}")
        else:
            lines.append(f"  [{row['index']:#04x}]  {row['value']:#04x}")
    if result["width"] == 4:
        lines.append(f"resolved {result['resolved']} of {result['count']} "
                     f"(ratio {result['resolved_ratio']:.3f})")
    return lines


def cmd_backwalk(image: Image, args: argparse.Namespace) -> dict:
    if args.count <= 0:
        raise ValidationError("--count must be positive")
    image.check(args.start)
    sweep = open_sweep(image, use_cache=not args.no_cache, note=args.note)
    index = sweep.index_at(args.start)
    if index < 0:
        index = sweep.index_before(args.start) + 1
    window = window_before(sweep, index, args.count)
    return {"query": args.start, "count": args.count, "source": "linear-sweep",
            "instructions": [{"address": sweep.addrs[i], "size": sweep.sizes[i],
                              "bytes": image.read(sweep.addrs[i], sweep.sizes[i]).hex(),
                              "mnemonic": sweep.mnemonic(i), "op_str": sweep.operand(i)}
                             for i in window]}


def render_backwalk(result: dict) -> list[str]:
    lines = [f"backwalk {result['query']:#x}: {len(result['instructions'])} instruction(s) "
             f"(source: {result['source']}, stop after call/ret/jmp/leave)"]
    for row in result["instructions"]:
        lines.append("  " + format_insn(row["address"], bytes.fromhex(row["bytes"]),
                                        row["mnemonic"], row["op_str"]))
    return lines


def scan_strings(data: bytes, minimum: int, wide: bool) -> list[tuple[int, str]]:
    """Runs of printable strings (ASCII, or UTF-16LE when ``wide``)."""
    if wide:
        pattern = re.compile(rb"(?:[\x20-\x7e]\x00){%d,}" % minimum)
        return [(BASE + m.start(), m.group(0).decode("utf-16-le")) for m in pattern.finditer(data)]
    pattern = re.compile(rb"[\x20-\x7e]{%d,}" % minimum)
    return [(BASE + m.start(), m.group(0).decode("latin-1")) for m in pattern.finditer(data)]


def cmd_strings(image: Image, args: argparse.Namespace) -> dict:
    if args.minimum <= 0:
        raise ValidationError("--min must be positive")
    if args.limit < 0:
        raise ValidationError("--limit must not be negative")
    matcher = None
    if args.match:
        try:
            matcher = re.compile(args.match)
        except re.error as error:
            raise ValidationError(f"bad --match regex: {error}") from error
    entries = [(va, text) for va, text in scan_strings(image.data, args.minimum, args.wide)
               if matcher is None or matcher.search(text)]
    shown = entries[:args.limit]
    return {"min": args.minimum, "match": args.match, "wide": bool(args.wide),
            "total": len(entries), "limit": args.limit, "shown": len(shown),
            "truncated": len(entries) > args.limit,
            "entries": [{"address": va, "text": text[:200],
                         "truncated": len(text) > 200} for va, text in shown]}


def render_strings(result: dict) -> list[str]:
    scope = "utf-16le" if result["wide"] else "printable-ascii"
    lines = [f"strings ({scope}, min {result['min']}"
             f"{', match ' + result['match'] if result['match'] else ''}): "
             f"{result['total']} match(es) (showing {result['shown']}, limit {result['limit']})"]
    for row in result["entries"]:
        lines.append(f"  {row['address']:#010x}  {row['text']}{'...' if row['truncated'] else ''}")
    if result["truncated"]:
        lines.append(f"showing {result['shown']} of {result['total']} string(s)")
    return lines


def cmd_pattern(image: Image, args: argparse.Namespace) -> dict:
    if args.limit < 0:
        raise ValidationError("--limit must not be negative")
    try:
        matcher = compile_pattern(args.pattern)
    except ValueError as error:
        raise ValidationError(str(error)) from error
    addresses = [BASE + match.start() for match in matcher.finditer(image.data)]
    return {"pattern": args.pattern, "total": len(addresses), "limit": args.limit,
            "shown": min(len(addresses), args.limit), "truncated": len(addresses) > args.limit,
            "addresses": addresses[:args.limit]}


def render_pattern(result: dict) -> list[str]:
    lines = [f"pattern {result['pattern']!r}: {result['total']} match(es) "
             f"(showing {result['shown']}, limit {result['limit']})"]
    for address in result["addresses"]:
        lines.append(f"  {address:#x}")
    if result["truncated"]:
        lines.append(f"showing {result['shown']} of {result['total']} match(es)")
    return lines


def _number(text: str) -> int:
    return int(text, 0)


def _pattern_type(text: str) -> str:
    try:
        compile_pattern(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    return text


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--image", metavar="PATH", default=argparse.SUPPRESS,
                        help="image dump (default qeon/artifacts/boot-original-04/image.bin, "
                             "env QEON_IMAGE)")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="print one JSON object instead of text")
    common.add_argument("--no-cache", action="store_true", default=argparse.SUPPRESS,
                        help="build the linear sweep in memory, never read/write the cache")
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter, parents=[common])
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    disasm = subparsers.add_parser("disasm", parents=[common],
                                   help="disassemble START for LEN bytes (cap 0x4000)")
    disasm.add_argument("start", type=_number, help="start VA, e.g. 0x4f7546")
    disasm.add_argument("length", type=_number, nargs="?", default=0x40, help="byte length")
    disasm.add_argument("--annotate", action="store_true",
                        help="mark imm/mem operands that point inside the image")
    disasm.set_defaults(handler=cmd_disasm, render=render_disasm)

    refs = subparsers.add_parser("refs", parents=[common],
                                 help="find imm32 and e8/e9 references to TARGET")
    refs.add_argument("target", type=_number, help="target VA")
    refs.add_argument("--kind", choices=("imm", "calls", "all"), default="all",
                      help="which reference kinds to scan (default all)")
    refs.add_argument("--limit", type=int, default=200, help="max lines to print (default 200)")
    refs.set_defaults(handler=cmd_refs, render=render_refs)

    callsites = subparsers.add_parser("callsites", parents=[common],
                                      help="e8 calls to TARGET with a backwalk context")
    callsites.add_argument("target", type=_number, help="callee VA")
    callsites.add_argument("--window", type=int, default=12,
                           help="instructions to backwalk per site (default 12)")
    callsites.add_argument("--args", action="store_true", dest="args",
                           help="print the push sequence in front of each call, no labels")
    callsites.add_argument("--limit", type=int, default=50, help="max sites to print")
    callsites.set_defaults(handler=cmd_callsites, render=render_callsites)

    funcstart = subparsers.add_parser("funcstart", parents=[common],
                                      help="nearest preceding prologue-like sweep boundary")
    funcstart.add_argument("start", type=_number, help="VA inside the function")
    funcstart.add_argument("--limit", type=_number, default=0x3000,
                           help="how many bytes back to scan (default 0x3000)")
    funcstart.set_defaults(handler=cmd_funcstart, render=render_funcstart)

    jumptable = subparsers.add_parser("jumptable", parents=[common],
                                      help="read and resolve a table (width 1 or 4)")
    jumptable.add_argument("va", type=_number, help="table VA")
    jumptable.add_argument("--count", type=_number, default=0x100, help="entries (default 0x100)")
    jumptable.add_argument("--width", type=int, choices=(1, 4), default=4,
                           help="entry width in bytes (default 4)")
    jumptable.add_argument("--base", type=_number, default=BASE,
                           help="image base for the resolved check (default 0x400000)")
    jumptable.set_defaults(handler=cmd_jumptable, render=render_jumptable)

    backwalk = subparsers.add_parser("backwalk", parents=[common],
                                     help="previous instructions from the linear sweep")
    backwalk.add_argument("start", type=_number, help="VA to walk back from")
    backwalk.add_argument("--count", type=int, default=12, help="max instructions (default 12)")
    backwalk.set_defaults(handler=cmd_backwalk, render=render_backwalk)

    strings = subparsers.add_parser("strings", parents=[common],
                                    help="printable string runs with an optional regex filter")
    strings.add_argument("--min", type=int, default=5, dest="minimum",
                         help="minimum run length (default 5)")
    strings.add_argument("--match", metavar="REGEX", help="only strings matching this regex")
    strings.add_argument("--limit", type=int, default=100, help="max strings to print")
    strings.add_argument("--wide", action="store_true",
                         help="scan UTF-16LE runs instead of printable ASCII")
    strings.set_defaults(handler=cmd_strings, render=render_strings)

    pattern = subparsers.add_parser("pattern", parents=[common],
                                    help="byte search with '??' wildcards, e.g. 'b9 ?? ?? ?? ?? e8'")
    pattern.add_argument("pattern", type=_pattern_type,
                         help="hex bytes separated by spaces; ?? is a wildcard")
    pattern.add_argument("--limit", type=int, default=50, help="max matches to print")
    pattern.set_defaults(handler=cmd_pattern, render=render_pattern)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    emit_json = bool(getattr(args, "json", False))
    image_path = getattr(args, "image", None) or os.environ.get("QEON_IMAGE") or str(DEFAULT_IMAGE)
    args.no_cache = bool(getattr(args, "no_cache", False))
    args.note = lambda message: None if emit_json else _note(message)
    try:
        image = Image.load(Path(image_path))
    except OSError as error:
        message = f"image not available: {image_path} ({error})"
        hint = "pass --image PATH or set QEON_IMAGE"
        if emit_json:
            print(json.dumps({"error": message, "hint": hint}))
        print(f"error: {message}\nhint: {hint}", file=sys.stderr)
        return EXIT_NO_IMAGE
    try:
        result = args.handler(image, args)
    except ValidationError as error:
        if emit_json:
            print(json.dumps({"error": str(error)}))
        print(f"error: {error}", file=sys.stderr)
        return EXIT_INVALID
    if emit_json:
        print(json.dumps(result, indent=2))
    else:
        for line in args.render(result):
            print(line)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
