"""Read a mapped PE image from the private boot-probe PID namespace."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import signal
import struct


def dump_image(executable: Path, out: Path, *, world_state: bool = False,
               item_catalog: bool = False) -> dict:
    # This helper is called only by boot_probe inside its private PID namespace.
    if os.environ.get("QEON_ISOLATED") != "1":
        raise RuntimeError("Image observation requires the private boot namespace")
    data = executable.read_bytes()
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    optional = pe_offset + 24
    if data[pe_offset:pe_offset + 4] != b"PE\0\0" or struct.unpack_from("<H", data, optional)[0] != 0x10B:
        raise ValueError("Image observation supports PE32 only")
    base = struct.unpack_from("<I", data, optional + 28)[0]
    size = struct.unpack_from("<I", data, optional + 56)[0]
    if not 0 < size <= 32 * 1024 * 1024:
        raise ValueError("Image size exceeds observation budget")
    candidates = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            maps = (proc / "maps").read_text()
            if any(line.endswith(" " + str(executable)) for line in maps.splitlines()):
                candidates.append((proc, maps))
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
    if len(candidates) != 1:
        raise RuntimeError(f"Expected one mapped client process, found {len(candidates)}")
    proc, maps = candidates[0]
    pid = int(proc.name)
    result = {"pid": pid, "base": hex(base), "size": size,
              "source_sha256": hashlib.sha256(data).hexdigest(),
              "cmdline": (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace"),
              "ranges": [], "missing_ranges": []}
    image = bytearray(size)
    os.kill(pid, signal.SIGSTOP)
    try:
        _, status = os.waitpid(pid, os.WUNTRACED)
        if not os.WIFSTOPPED(status):
            raise RuntimeError("Client did not stop for memory observation")
        with (proc / "mem").open("rb", buffering=0) as memory:
            for line in maps.splitlines():
                fields = line.split(maxsplit=5)
                lo, hi = (int(v, 16) for v in fields[0].split("-"))
                lo, hi = max(lo, base), min(hi, base + size)
                if hi <= lo:
                    continue
                row = {"start": hex(lo), "end_exclusive": hex(hi), "permissions": fields[1]}
                try:
                    memory.seek(lo)
                    chunk = memory.read(hi - lo)
                    if len(chunk) != hi - lo:
                        raise OSError("Short image read")
                    image[lo - base:hi - base] = chunk
                    result["ranges"].append(row)
                except OSError as error:
                    result["missing_ranges"].append({**row, "reason": str(error)})
            if world_state or item_catalog:
                from world_state import observe_world
                result["world_state"] = observe_world(memory, out, result["source_sha256"],
                                                      item_catalog=item_catalog)
    finally:
        os.kill(pid, signal.SIGCONT)
    observed = sum(int(r["end_exclusive"], 16) - int(r["start"], 16) for r in result["ranges"])
    result["observed_bytes"] = observed
    result["complete_image"] = observed == size
    result["sha256"] = hashlib.sha256(image).hexdigest()
    result["format"] = "loaded-memory-image; file offset equals RVA; absent bytes zero-filled"
    for name, content in (("image.bin", image), ("image-maps.txt", maps.encode()),
                          ("image.json", (json.dumps(result, indent=2) + "\n").encode())):
        with (out / name).open("xb") as handle:
            handle.write(content)
    return result
