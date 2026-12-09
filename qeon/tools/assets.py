#!/usr/bin/env python3
"""Inspect/extract Qeon assets using DB1-selected PBZ records (Python 3.11+)."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import fnmatch
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

MAGIC = b"PlayBuster package archive v0.02\x1a\x00"
RECORD = struct.Struct("<B7IHH")
MIB = 1024 * 1024
MAX_RECORDS = 500_000


class AssetError(ValueError):
    """Malformed, inconsistent, or unsupported input."""


def safe_name(raw: bytes) -> str:
    # Latin-1 preserves byte identity; the publisher's non-ASCII encoding is unknown.
    name = raw.decode("latin-1").replace("\\", "/")
    parts = name.split("/")
    if (
        not name
        or any(ord(c) < 32 or ord(c) == 127 or c == ":" for c in name)
        or any(p in ("", ".", "..") for p in parts)
    ):
        raise AssetError(f"Unsafe asset path: {name!r}")
    return name


def regular_file(root: Path, name: str) -> Path:
    path = root
    for part in safe_name(name.encode("latin-1")).split("/"):
        path = path / part
        if path.is_symlink():
            raise AssetError(f"Symlink input rejected: {path}")
    if not path.is_file():
        raise AssetError(f"Missing regular file: {path}")
    return path


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@dataclass(frozen=True)
class Entry:
    flag: int
    crc32: int
    revision: int
    compressed_size: int
    second_size: int
    header_offset: int
    payload_offset: int
    size: int
    marker: int
    package: int
    name: str


@dataclass(frozen=True)
class Index:
    packages: tuple[str, ...]
    primary: tuple[Entry, ...]
    history: tuple[Entry, ...]
    sha256: str


def read_index(path: Path) -> Index:
    if path.stat().st_size > 64 * MIB:
        raise AssetError("Index exceeds 64 MiB")
    data = path.read_bytes()
    offset = 0

    def take(length: int) -> bytes:
        nonlocal offset
        end = offset + length
        if end > len(data):
            raise AssetError(f"Truncated index at {offset}")
        result = data[offset:end]
        offset = end
        return result

    def string() -> str:
        end = data.find(b"\0", offset, offset + 4097)
        if end < 0:
            raise AssetError(f"Unterminated/oversized index name at {offset}")
        value = safe_name(take(end - offset))
        take(1)
        return value

    package_count = struct.unpack("<I", take(4))[0]
    if not 1 <= package_count <= 64:
        raise AssetError("Invalid package count")
    packages = tuple(string() for _ in range(package_count))
    if len(set(p.lower() for p in packages)) != len(packages):
        raise AssetError("Duplicate package names")
    primary_count, history_count = struct.unpack("<II", take(8))
    if primary_count + history_count > MAX_RECORDS:
        raise AssetError("Index record budget exceeded")
    records = []
    names: set[str] = set()
    for number in range(primary_count + history_count):
        fields = RECORD.unpack(take(RECORD.size))
        entry = Entry(*fields, string())
        expected_flag = int(number >= primary_count)
        if entry.flag != expected_flag or entry.package >= package_count:
            raise AssetError(f"Unsupported flag/package: {entry.name}")
        if not entry.compressed_size:
            raise AssetError(f"Empty compressed range: {entry.name}")
        if expected_flag == 0:
            key = entry.name.lower()
            if key in names:
                raise AssetError(f"Duplicate primary index name: {entry.name}")
            names.add(key)
        records.append(entry)
    if offset != len(data):
        raise AssetError(f"Unparsed index tail: {len(data) - offset} bytes")
    return Index(
        packages, tuple(records[:primary_count]), tuple(records[primary_count:]),
        hashlib.sha256(data).hexdigest(),
    )


def read_archive(path: Path) -> dict[int, tuple[str, int, int]]:
    """Keep physical offsets; duplicate names are valid update history."""
    result = {}
    length = path.stat().st_size
    with path.open("rb") as handle:
        if handle.read(len(MAGIC)) != MAGIC or len(handle.read(4)) != 4:
            raise AssetError(f"Invalid PBZ header: {path.name}")
        while handle.tell() < length:
            offset = handle.tell()
            header = handle.read(24)
            if len(header) != 24:
                raise AssetError(f"Truncated PBZ record: {path.name}:{offset}")
            name_size = header[3]
            compressed_size = struct.unpack_from("<I", header, 19)[0]
            raw_name = handle.read(name_size)
            if len(raw_name) != name_size or not name_size or not compressed_size:
                raise AssetError(f"Invalid PBZ name/size: {path.name}:{offset}")
            name = safe_name(raw_name)
            payload = handle.tell()
            if payload + compressed_size > length:
                raise AssetError(f"Truncated PBZ payload: {path.name}:{offset}")
            result[offset] = (name, payload, compressed_size)
            if len(result) > MAX_RECORDS:
                raise AssetError(f"PBZ record budget exceeded: {path.name}")
            handle.seek(compressed_size, 1)
    return result


def new_directory(path: Path) -> Path:
    """Create a new output root, rejecting existing paths and symlink ancestors."""
    path = path.absolute()
    for parent in reversed(path.parents):
        if parent.is_symlink():
            raise AssetError(f"Symlink output ancestor: {parent}")
        if parent.exists() and not parent.is_dir():
            raise AssetError(f"Non-directory output ancestor: {parent}")
    if path.exists() or path.is_symlink():
        raise AssetError(f"Output already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.mkdir(mode=0o700)
    return path


def write_new(path: Path, data: bytes) -> None:
    for parent in reversed(path.absolute().parents):
        if parent.is_symlink():
            raise AssetError(f"Symlink output ancestor: {parent}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)


class AssetStore:
    def __init__(self, root: Path, index_name: str = "FileBuster.db1"):
        self.root = root.resolve(strict=True)
        self.index = read_index(regular_file(self.root, index_name))
        self.paths = [regular_file(self.root, name) for name in self.index.packages]
        self.archives = [read_archive(path) for path in self.paths]
        for entry in self.index.primary:
            actual = self.archives[entry.package].get(entry.header_offset)
            expected = (entry.name.lower(), entry.payload_offset, entry.compressed_size)
            if actual is None or (actual[0].lower(), *actual[1:]) != expected:
                raise AssetError(f"Index/PBZ mismatch: {self.paths[entry.package].name}: {entry.name}")

    def select(self, patterns: list[str]) -> list[Entry]:
        return [
            entry for entry in self.index.primary
            if any(fnmatch.fnmatchcase(entry.name.lower(), p.lower()) for p in patterns)
        ]

    def payload(self, entry: Entry, max_bytes: int = 64 * MIB) -> bytes:
        if entry.size > max_bytes or entry.compressed_size > 128 * MIB:
            raise AssetError(f"Payload budget exceeded: {entry.name}")
        with self.paths[entry.package].open("rb") as handle:
            handle.seek(entry.payload_offset)
            compressed = handle.read(entry.compressed_size)
        if len(compressed) != entry.compressed_size:
            raise AssetError(f"Payload changed/truncated: {entry.name}")
        output = None
        for window in (15, -15):
            try:
                decoder = zlib.decompressobj(window)
                candidate = decoder.decompress(compressed, max_bytes + 1)
            except zlib.error:
                continue
            if len(candidate) > max_bytes or not decoder.eof or decoder.unused_data:
                continue
            output = candidate
            break
        if output is None:
            raise AssetError(f"Invalid or oversized deflate stream: {entry.name}")
        if len(output) != entry.size or zlib.crc32(output) != entry.crc32:
            raise AssetError(f"Payload size/CRC mismatch: {entry.name}")
        return output

    def inspect(self, verify: str = "tables") -> dict:
        chosen = self.select(["*.xtb", "*.as"] if verify == "tables" else ["*"])
        if verify == "none":
            chosen = []
        total = 0
        for entry in chosen:
            total += len(self.payload(entry))
        return {
            "source": str(self.root), "index_sha256": self.index.sha256,
            "primary_records": len(self.index.primary), "history_records": len(self.index.history),
            "matched_primary_records": len(self.index.primary),
            "verified_payloads": len(chosen), "verified_bytes": total, "verify_mode": verify,
            "primary_flag_runtime_meaning": "candidate-active; loader behavior unverified",
            "packages": [
                {"name": path.name, "bytes": path.stat().st_size, "sha256": sha256(path),
                 "physical_records": len(archive),
                 "unique_names": len({v[0].lower() for v in archive.values()})}
                for path, archive in zip(self.paths, self.archives)
            ],
            "extensions": dict(sorted(Counter(Path(e.name).suffix.lower() for e in self.index.primary).items())),
        }

    def extract(self, out: Path, patterns: list[str], max_file: int, max_total: int) -> dict:
        if max_file < 1 or max_total < 1:
            raise AssetError("Extraction budgets must be positive")
        if out.resolve().is_relative_to(self.root):
            raise AssetError("Extraction output must be outside the source client")
        chosen = self.select(patterns)
        if not chosen:
            raise AssetError("No matching entries")
        if sum(e.size for e in chosen) > max_total or any(e.size > max_file for e in chosen):
            raise AssetError("Extraction budget exceeded")
        out = new_directory(out)
        manifest = {"source": str(self.root), "index_sha256": self.index.sha256, "entries": []}
        for entry in chosen:
            data = self.payload(entry, max_file)
            write_new(out / entry.name, data)
            manifest["entries"].append({
                **asdict(entry), "archive": self.index.packages[entry.package],
                "sha256": hashlib.sha256(data).hexdigest(),
            })
        write_new(out / "qeon-extraction.json", json.dumps(manifest, indent=2).encode() + b"\n")
        return {"out": str(out), "files": len(chosen), "bytes": sum(e.size for e in chosen)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("inspect", "extract"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--index", default="FileBuster.db1")
    parser.add_argument("--verify", choices=("none", "tables", "all"), default="tables")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--match", action="append", default=[])
    parser.add_argument("--max-file-mib", type=int, default=64)
    parser.add_argument("--max-total-mib", type=int, default=512)
    args = parser.parse_args(argv)
    if args.command == "extract" and (not args.out or not args.match):
        parser.error("extract requires --out and at least one --match")
    try:
        store = AssetStore(args.root, args.index)
        if args.command == "inspect":
            result = store.inspect(args.verify)
        else:
            result = store.extract(args.out, args.match, args.max_file_mib * MIB, args.max_total_mib * MIB)
        text = json.dumps(result, indent=2) + "\n"
        if args.report:
            if args.report.resolve().is_relative_to(store.root):
                raise AssetError("Report must be outside the source client")
            write_new(args.report, text.encode())
        print(text, end="")
        return 0
    except (AssetError, OSError, struct.error) as error:
        print(f"Asset inspection failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
