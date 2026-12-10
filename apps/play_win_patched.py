"""Windows launcher with the in-memory startup patch (counterpart of lab_startup.py).

Experimental. lab_startup.py does this on Linux through /proc; here it is done
with the Win32 process API. Same three addresses, same replacement bytes
(``mov al, 1; ret``), same rules:

* only for the exact original HevaID.exe (SHA-256 checked before launch);
* only process memory is changed, the .exe on disk is never touched;
* each address must still hold its expected original bytes right before the
  write, otherwise nothing is written and the client is stopped.

Usage: run Play-Patched.bat (try without Administrator first), or
    python -B apps\\play_win_patched.py
"""

from __future__ import annotations

import ctypes
import hashlib
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "var" / "work" / "client"
PORT = "50000"

ORIGINAL_SHA256 = "8d6c0a81f006fb3a29648449991737687e866c0b15c6404c6386ccb2a795216f"
PATCHES = (
    ("startup wrapper A", 0x4035E5, "558bec81ec14040000"),
    ("startup wrapper B", 0x4034DF, "558bec81ec1c060000"),
    ("startup wrapper C", 0x40342F, "558bec81ec08010000"),
)
REPLACEMENT = bytes.fromhex("b001c3")  # mov al, 1; ret

CREATE_SUSPENDED = 0x00000004
PAGE_EXECUTE_READWRITE = 0x40
WAIT_OBJECT_0 = 0
STILL_ACTIVE = 259


def say(text: str = "") -> None:
    print(text, flush=True)


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
    ]


class Win32:
    def __init__(self) -> None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        n = ctypes.WinDLL("ntdll", use_last_error=True)
        k.CreateProcessW.argtypes = [
            wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
            wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
            ctypes.POINTER(STARTUPINFOW), ctypes.POINTER(PROCESS_INFORMATION)]
        k.CreateProcessW.restype = wintypes.BOOL
        k.ResumeThread.argtypes = [wintypes.HANDLE]
        k.ResumeThread.restype = wintypes.DWORD
        k.ReadProcessMemory.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t)]
        k.ReadProcessMemory.restype = wintypes.BOOL
        k.WriteProcessMemory.argtypes = k.ReadProcessMemory.argtypes
        k.WriteProcessMemory.restype = wintypes.BOOL
        k.VirtualProtectEx.argtypes = [
            wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD)]
        k.VirtualProtectEx.restype = wintypes.BOOL
        k.FlushInstructionCache.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t]
        k.FlushInstructionCache.restype = wintypes.BOOL
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.WaitForSingleObject.restype = wintypes.DWORD
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.TerminateProcess.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        n.NtSuspendProcess.argtypes = [wintypes.HANDLE]
        n.NtResumeProcess.argtypes = [wintypes.HANDLE]
        self.k, self.n = k, n

    def create_suspended(self, exe: Path, args: str, cwd: Path) -> PROCESS_INFORMATION:
        startup = STARTUPINFOW()
        startup.cb = ctypes.sizeof(startup)
        info = PROCESS_INFORMATION()
        cmd = ctypes.create_unicode_buffer(f'"{exe}" {args}')
        if not self.k.CreateProcessW(str(exe), cmd, None, None, False,
                                     CREATE_SUSPENDED, None, str(cwd),
                                     ctypes.byref(startup), ctypes.byref(info)):
            raise OSError(ctypes.get_last_error(), "CreateProcessW failed")
        return info

    def read(self, proc, address: int, size: int) -> bytes | None:
        buffer = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t(0)
        if not self.k.ReadProcessMemory(proc, address, buffer, size, ctypes.byref(got)):
            return None
        return buffer.raw[:got.value] if got.value == size else None

    def write(self, proc, address: int, data: bytes) -> None:
        old = wintypes.DWORD(0)
        if not self.k.VirtualProtectEx(proc, address, len(data), PAGE_EXECUTE_READWRITE,
                                       ctypes.byref(old)):
            raise OSError(ctypes.get_last_error(), "VirtualProtectEx failed")
        got = ctypes.c_size_t(0)
        ok = self.k.WriteProcessMemory(proc, address, data, len(data), ctypes.byref(got))
        err = ctypes.get_last_error()
        self.k.VirtualProtectEx(proc, address, len(data), old.value, ctypes.byref(wintypes.DWORD(0)))
        if not ok or got.value != len(data):
            raise OSError(err, "WriteProcessMemory failed")
        self.k.FlushInstructionCache(proc, address, len(data))

    def alive(self, proc) -> bool:
        return self.k.WaitForSingleObject(proc, 0) != WAIT_OBJECT_0


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def apply_startup(api: Win32, proc, timeout: float = 30.0) -> list[dict]:
    expected = [(label, addr, bytes.fromhex(sig)) for label, addr, sig in PATCHES]
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        if not api.alive(proc):
            raise RuntimeError("Client exited before the startup patch was applied")
        current = [api.read(proc, addr, len(sig)) for _, addr, sig in expected]
        if current != [sig for _, _, sig in expected]:
            time.sleep(0.001)  # packed image not unpacked yet
            continue
        api.n.NtSuspendProcess(proc)
        try:
            for _, addr, sig in expected:
                if api.read(proc, addr, len(sig)) != sig:
                    raise RuntimeError("Startup bytes changed before patching; nothing written")
            applied = []
            for label, addr, sig in expected:
                api.write(proc, addr, REPLACEMENT)
                if api.read(proc, addr, len(REPLACEMENT)) != REPLACEMENT:
                    raise RuntimeError(f"Readback mismatch at {hex(addr)}")
                applied.append({"label": label, "address": hex(addr),
                                "expected": sig.hex(), "replacement": REPLACEMENT.hex()})
        finally:
            api.n.NtResumeProcess(proc)
        return applied
    raise RuntimeError("Original unpacked startup signatures were not seen within "
                       f"{timeout:.0f}s (wrong build, or not running as Administrator?)")


def find_client() -> Path | None:
    for name in ("HevaID.exe", "Hevaid-Dual.exe"):
        path = CLIENT / name
        if path.is_file():
            return path
    return None


def main() -> int:
    if sys.platform != "win32":
        say("This launcher is for Windows only.")
        return 1
    say("=" * 64)
    say("  Heva Online - Qeon local lab (patched startup, experimental)")
    say("=" * 64)
    executable = find_client()
    if executable is None:
        say(f"\n  No HevaID.exe / Hevaid-Dual.exe in {CLIENT}\n")
        return 1
    digest = sha256_file(executable)
    if digest != ORIGINAL_SHA256:
        say(f"\n  {executable.name} is not the researched build.\n"
            f"  expected {ORIGINAL_SHA256}\n  found    {digest}\n"
            "  Patch refused; the addresses are only valid for the original hash.\n")
        return 1
    say(f"  Client : {executable.name} (hash OK)")
    say(f"  Server : 127.0.0.1:{PORT}\n")

    api = Win32()
    server = subprocess.Popen(
        [sys.executable, "-B", str(ROOT / "server" / "hevalab" / "windows" / "lab_server_win.py"),
         "--start", "pirke", "--port", PORT, "--client-exe", str(executable)],
        cwd=str(ROOT))
    time.sleep(2)

    say("  Starting the game window (suspended, patching in memory)...")
    info = api.create_suspended(executable, f"127.0.0.1 {PORT}", CLIENT)
    code = 0
    try:
        api.k.ResumeThread(info.hThread)
        try:
            applied = apply_startup(api, info.hProcess)
        except Exception as error:  # noqa: BLE001 - report and stop the client
            say(f"\n  Patch failed: {error}\n")
            api.k.TerminateProcess(info.hProcess, 1)
            return 1
        for item in applied:
            say(f"  patched {item['label']} at {item['address']}")
        say("  Startup patch applied (process memory only).")
        while api.alive(info.hProcess):
            if server.poll() is not None:
                say("\n  The lab server stopped unexpectedly. Read the messages above.")
                code = 1
                break
            time.sleep(1)
        else:
            say("\n  Game window closed.")
    except KeyboardInterrupt:
        pass
    finally:
        if api.alive(info.hProcess):
            api.k.TerminateProcess(info.hProcess, 0)
        api.k.CloseHandle(info.hThread)
        api.k.CloseHandle(info.hProcess)
        if server.poll() is None:
            server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
    return code


if __name__ == "__main__":
    sys.exit(main())
