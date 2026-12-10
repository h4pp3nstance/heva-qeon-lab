"""Hash-bound, in-memory startup experiment for the archived Qeon client.

The three cdecl boolean wrappers were identified from the original loaded image
in boot-original-04. Each receives an explicit true return in the private lab.
This changes observed behavior and must be recorded as an instrumented run.
"""

from __future__ import annotations

import os
from pathlib import Path
import signal
import time

from .assets import sha256

ORIGINAL_SHA256 = "8d6c0a81f006fb3a29648449991737687e866c0b15c6404c6386ccb2a795216f"
PATCHES = (
    ("startup wrapper A", 0x4035E5, "558bec81ec14040000"),
    ("startup wrapper B", 0x4034DF, "558bec81ec1c060000"),
    ("startup wrapper C", 0x40342F, "558bec81ec08010000"),
)
REPLACEMENT = bytes.fromhex("b001c3")  # mov al, 1; ret (caller pops arguments)


def apply_startup(executable: Path, pid: int, timeout: float = 30) -> dict:
    if os.environ.get("QEON_ISOLATED") != "1" or sha256(executable) != ORIGINAL_SHA256:
        raise RuntimeError("Startup experiment requires the exact original in the private lab")
    proc = Path("/proc") / str(pid)
    started = time.monotonic()
    mutation_started = False
    while time.monotonic() - started < timeout:
        if not proc.exists():
            raise RuntimeError("Client exited before startup instrumentation")
        try:
            maps = (proc / "maps").read_text()
            if not any(line.endswith(" " + str(executable)) for line in maps.splitlines()):
                time.sleep(0.005)
                continue
            with (proc / "mem").open("r+b", buffering=0) as memory:
                originals = []
                for _, address, expected in PATCHES:
                    memory.seek(address)
                    originals.append(memory.read(len(bytes.fromhex(expected))))
                if originals != [bytes.fromhex(p[2]) for p in PATCHES]:
                    time.sleep(0.005)
                    continue
                os.kill(pid, signal.SIGSTOP)
                try:
                    _, status = os.waitpid(pid, os.WUNTRACED)
                    if not os.WIFSTOPPED(status):
                        raise RuntimeError("Client did not stop for instrumentation")
                    for _, address, expected in PATCHES:
                        memory.seek(address)
                        if memory.read(len(bytes.fromhex(expected))) != bytes.fromhex(expected):
                            raise RuntimeError("Startup bytes changed before instrumentation")
                    applied = []
                    mutation_started = True
                    for label, address, expected in PATCHES:
                        memory.seek(address)
                        if memory.write(REPLACEMENT) != len(REPLACEMENT):
                            raise RuntimeError("Short instrumentation write")
                        memory.seek(address)
                        if memory.read(len(REPLACEMENT)) != REPLACEMENT:
                            raise RuntimeError("Instrumentation readback mismatch")
                        applied.append({"label": label, "address": hex(address),
                                        "expected": expected, "replacement": REPLACEMENT.hex()})
                finally:
                    os.kill(pid, signal.SIGCONT)
                return {"pid": pid, "elapsed_seconds": round(time.monotonic() - started, 3),
                        "source_sha256": ORIGINAL_SHA256, "patches": applied,
                        "scope": "process memory only; instrumented local startup"}
        except (PermissionError, FileNotFoundError, ProcessLookupError) as error:
            raise RuntimeError(f"Cannot instrument the owned client: {error}") from error
        except OSError as error:
            if mutation_started:
                raise RuntimeError(f"Startup instrumentation failed: {error}") from error
            # The packed image may not have mapped its original code pages yet.
            time.sleep(0.005)
    raise RuntimeError("Original unpacked startup signatures were not observed within budget")
