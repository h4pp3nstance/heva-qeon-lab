"""Double-click launcher for the Qeon lab (Windows).

Starts the lab server natively (no Wine, real Direct3D9) and then opens the
game client by hand, because the client must run in the same Windows session as
its own Direct3D9. The window stays open so the logs are readable.

Usage: double-click ``Play.bat``. No command line needed.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

def _find_repo() -> Path:
    cur = Path(__file__).resolve().parent
    for cand in (cur, *cur.parents):
        if (cand / "package.json").is_file() and (
                (cand / "data" / "catalog").is_dir()
                or (cand / "qeon" / "catalog").is_dir()):
            return cand
    return cur.parent


def _work_dir(repo: Path) -> Path:
    moved = repo / "var" / "work"
    return moved if moved.is_dir() else repo / "qeon" / "work"


ROOT = _find_repo()
CLIENT = _work_dir(ROOT) / "client"
PORT = "50000"


def say(text: str) -> None:
    print(text, flush=True)


def fail(text: str, hint: str) -> int:
    say(f"\n  {text}\n\n  {hint}\n")
    return 1


def find_client() -> Path | None:
    for name in ("HevaID.exe", "Hevaid-Dual.exe"):
        path = CLIENT / name
        if path.is_file():
            return path
    return None


def main() -> int:
    say("=" * 64)
    say("  Heva Online - Qeon local lab")
    say("=" * 64)

    if not CLIENT.is_dir():
        return fail(
            f"Client folder not found: {CLIENT}",
            f"Copy your Heva client into {CLIENT} and run Play.bat again.\n"
            "  The folder must contain HevaID.exe.")

    executable = find_client()
    if executable is None:
        return fail(
            f"No HevaID.exe or Hevaid-Dual.exe in {CLIENT}",
            "Both files are the same client; Dual only allows several windows.")

    say(f"  Client : {executable.name}")
    say(f"  Server : 127.0.0.1:{PORT}")
    say("")

    server_env = {**os.environ,
                  "PYTHONPATH": str(ROOT / "server" / "hevalab")}
    server = subprocess.Popen(
        [sys.executable, "-B", str(ROOT / "server" / "hevalab" / "windows" / "lab_server_win.py"),
         "--start", "pirke", "--port", PORT, "--client-exe", str(executable)],
        cwd=str(ROOT), env=server_env)
    time.sleep(2)

    say("  Starting the game window...")
    game = subprocess.Popen([str(executable), "127.0.0.1", PORT], cwd=str(CLIENT))

    try:
        while True:
            if game.poll() is not None:
                say("\n  Game window closed.")
                break
            if server.poll() is not None:
                return fail("The lab server stopped unexpectedly.",
                            "Read the messages above; they usually name the missing file.")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if game.poll() is None:
            game.terminate()
        if server.poll() is None:
            server.terminate()
        try:
            game.wait(timeout=10)
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
