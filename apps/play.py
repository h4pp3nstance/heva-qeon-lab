"""Double-click launcher for the Qeon lab (Linux).

Starts the lab server, opens the game client, and keeps a terminal window open
for the logs. No command line needed: run ``bash play.sh`` or double-click it
from a file manager that offers "Run in terminal".

What it does:
  1. checks that the client is at qeon/work/client (asks where it is otherwise);
  2. picks the Wine binary (QEON_WINE, then common Lutris/system paths);
  3. starts qeon/tools/labserver/app.py on 127.0.0.1:50000.

Exits with a readable message instead of a traceback when something is missing.
"""

from __future__ import annotations

import os
import shutil
import sys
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
WINE_CANDIDATES = (
    os.environ.get("QEON_WINE", ""),
    str(Path.home() / ".local/share/lutris/runners/wine/wine-GE-Proton8-26/bin/wine"),
    str(Path.home() / ".local/share/lutris/runners/wine/wine-ge-8-26-x86_64/bin/wine"),
    "/usr/bin/wine",
    "/usr/bin/wine64",
)


def say(text: str) -> None:
    print(text, flush=True)


def fail(text: str, hint: str) -> int:
    say(f"\n  {text}\n\n  {hint}\n")
    return 1


def find_wine() -> str | None:
    for candidate in WINE_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return candidate
    for name in ("wine", "wine64"):
        found = shutil.which(name)
        if found:
            return found
    return None


def default_tables_dir() -> Path:
    # The lab reads loose .xtb tables from QEON_TABLES (frozen at import in
    # labserver.constants). The extracted tables live in data/tables/data
    # in this repo; pointing at the raw client folder (packed archives
    # only, no loose .xtb) silently empties every catalog lookup. Prefer
    # the catalog extraction when present.
    for catalog_tables in (ROOT / "data" / "tables" / "data",
                           ROOT / "qeon" / "catalog" / "tables" / "data"):
        if (catalog_tables / "cash_store_id.xtb").is_file():
            return catalog_tables
    return CLIENT / "data"


def find_executable() -> Path | None:
    for name in ("HevaID.exe", "Hevaid-Dual.exe"):
        path = CLIENT / name
        if path.is_file():
            return path
    return None


def main() -> int:
    say("=" * 64)
    say("  Heva Online — Qeon local lab")
    say("=" * 64)

    if not CLIENT.is_dir():
        return fail(
            f"Client folder not found: {CLIENT}",
            f"Copy your Heva client into {CLIENT}, then run this file "
            "again. See the README section 'Playing without a terminal'.")

    executable = find_executable()
    if executable is None:
        return fail(
            f"No HevaID.exe or Hevaid-Dual.exe in {CLIENT}",
            "The client folder must contain the game executable. "
            "Both files are the same client; Dual only allows several windows.")

    wine = find_wine()
    if wine is None:
        return fail(
            "Wine was not found.",
            "Install Wine (or Lutris' Wine build) and set QEON_WINE to its path.")

    os.environ.setdefault("QEON_WINE", wine)
    os.environ.setdefault("QEON_TABLES", str(default_tables_dir()))

    say(f"  Client : {executable.name}")
    say(f"  Wine   : {wine}")
    say("")
    say("  The game window opens next. When it asks you to connect, the local")
    say("  server is already running. Close the game window to stop everything.")
    say("")

    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "server" / "hevalab"))
    from labserver.app import main as lab_main  # noqa: E402

    # The practice Kasias stands next to the character from the first move:
    # the tutorial's Statues of Despair are X-attack objects in the client
    # (clicking one shows its info frame but never becomes the skill
    # target, and Z skips it), so targeted skills (521/267/2331) need a
    # real creature to aim at. Launching labserver/app.py directly keeps
    # the dummy off.
    return lab_main(["--executable", executable.name, "--practice-dummy"])


if __name__ == "__main__":
    sys.exit(main())
