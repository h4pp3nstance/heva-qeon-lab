"""Run the Qeon lab responder natively on Windows — no Wine, no Xvfb, real D3D9.

The lab responder itself is pure Python + sockets, so it runs natively. What
does not run natively is the *launcher* half of ``labserver/app.py`` (Wine
prefix, ``wine HevaID.exe 127.0.0.1 <port>``, ``wineserver -k``, RAM patch via
``/proc``) and the pipe wait used by the Node reply worker (see
``pipe_compat.py``). This entry point supplies both from the outside and then
calls the original ``labserver.app.main()`` unchanged.

    python qeon/tools/windows/lab_server_win.py --start pirke --port 50000

    # client started by hand (native, so the game's own d3d9 wrapper, RenderDoc,
    # PIX and the local overlay DLL all see a real Direct3D9):
    #   HevaID.exe 127.0.0.1 50000

Options before ``--`` belong to this launcher; everything else is forwarded to
the original CLI (``--start``, ``--fixture``, ``--port``, ``--item-delivery``,
``--no-portals``, ``--practice-dummy``, ...). ``--server-only`` is implied
because this launcher never starts the client itself.

Two inert placeholders exist only because ``labserver/app.py`` resolves them
before it looks at ``--server-only`` (that resolution is otherwise useful: the
run records the client hash):

* ``qeon/work/client/<exe>`` — copy your client here, or pass ``--client-exe``;
* ``$QEON_WINE`` — a marker file; nothing in a server-only run executes it.

Nothing in ``qeon/tools/labserver`` or ``qeon/tools/codec_peer.py`` is modified.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
ROOT = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(HERE))

import pipe_compat  # noqa: E402


def _prepare_client(client_exe: Path | None) -> str | None:
    """Make ``qeon/work/client/<exe>`` resolvable; return the exe name, if known."""
    client_dir = ROOT / "qeon" / "work" / "client"
    client_dir.mkdir(parents=True, exist_ok=True)
    if client_exe is not None:
        if not client_exe.is_file():
            raise SystemExit(f"--client-exe tidak ada: {client_exe}")
        target = client_dir / client_exe.name
        if not target.is_file():
            shutil.copy2(client_exe, target)
            print(f"client disalin ke {target}", flush=True)
        return target.name
    found = sorted(path.name for path in client_dir.glob("*.exe"))
    return found[0] if len(found) == 1 else None


def _wine_placeholder() -> Path:
    """A file that satisfies app.py's wine check without being runnable."""
    marker = ROOT / "qeon" / "work" / "windows" / "no-wine-native-windows"
    marker.parent.mkdir(parents=True, exist_ok=True)
    if not marker.is_file():
        marker.write_text(
            "Placeholder only: lab_server_win.py runs --server-only, where\n"
            "labserver/app.py never executes a Wine binary. The real client is\n"
            "started by the user, natively, against 127.0.0.1.\n",
            encoding="utf-8", newline="\n")
    return marker


def _hints(port: int, exe_name: str) -> None:
    print("=" * 78, flush=True)
    print(f"1) lab responder  : 127.0.0.1:{port} (this process)", flush=True)
    print(f"2) client         : {exe_name or '<client>.exe'} 127.0.0.1 {port}", flush=True)
    print("   (jalankan dari folder client; D3D9 asli, bukan Wine)", flush=True)
    print("=" * 78, flush=True)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="lab_server_win.py", add_help=False,
        epilog="Opsi lain diteruskan ke qeon/tools/interactive_server.py "
               "(lihat --start, --fixture, --item-delivery, --no-portals, ...).")
    parser.add_argument("--client-exe", type=Path,
                        help="client .exe to record (copied into qeon/work/client)")
    parser.add_argument("--port", type=int, default=50000)
    parser.add_argument("--no-hints", action="store_true")
    parser.add_argument("-h", "--help", action="store_true")
    known, forwarded = parser.parse_known_args(argv)
    if known.help:
        print(__doc__)
        return 0
    if forwarded and forwarded[0] == "--":
        forwarded = forwarded[1:]

    if not pipe_compat.install():
        print("pipe_compat: tidak dipasang (POSIX atau modul lab tidak "
              "ter-import); jalur asli dipakai.", flush=True)

    exe_name = _prepare_client(known.client_exe)
    has_exec_arg = any(arg == "--executable" or arg.startswith("--executable=")
                       for arg in forwarded)
    if exe_name and not has_exec_arg:
        forwarded = ["--executable", exe_name, *forwarded]
    elif not has_exec_arg:
        print("client belum ada di qeon/work/client.\n"
              "  taruh client .exe di sana, atau jalankan ulang dengan\n"
              "  --client-exe 'C:\\\\path\\\\ke\\\\HevaID.exe' (disalin otomatis).",
              flush=True)
        return 2
    os.environ.setdefault("QEON_WINE", str(_wine_placeholder()))

    if not known.no_hints:
        _hints(known.port, exe_name)

    sys.argv = ["interactive_server.py", "--server-only", *forwarded]
    from labserver.app import main as app_main  # noqa: E402  (after the patch)

    return app_main()


if __name__ == "__main__":
    raise SystemExit(main())
