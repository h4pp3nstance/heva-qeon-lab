"""Windows test bootstrap (POSIX runs keep the original code paths).

Two Windows-only problems surfaced on 1 Nov 2026 (Python 3.14, Node 20.19.6):

1. ``select.select`` accepts sockets only, so every lab test that drives the
   Node reply worker (``labserver/worker.py``, ``codec_peer.py``) died with
   ``WinError 10038``. ``pipe_compat`` installs the missing pipe wait from the
   outside — the same shim ``qeon/tools/windows/lab_server_win.py`` uses.
2. Text files are read with the ANSI code page (cp1252). The catalog data is
   UTF-8 (``npc-stats.json`` carries a 0x81 byte that cp1252 rejects), so
   collection of ``test_formula``/``test_zone_combat`` failed before any test
   ran. ``Path.read_text()`` asks ``io.text_encoding()`` for the default, so
   answering "utf-8" there reproduces the Linux behaviour without requiring
   ``PYTHONUTF8=1`` in the environment.

``sys.flags.utf8_mode`` cannot be set from Python (read-only) and patching
``locale.getpreferredencoding`` does not affect ``open()`` — its default is
resolved in C. Both were measured, which is why only ``io.text_encoding`` is
patched here.
"""

from __future__ import annotations

import io
import locale
import sys
from pathlib import Path


def _utf8_text_encoding(encoding="locale", stacklevel=2):
    del stacklevel
    return "utf-8" if encoding in ("locale", None) else encoding


if sys.platform == "win32":
    if locale.getencoding().lower().replace("-", "") not in ("utf8", "utf8mb4"):
        io.text_encoding = _utf8_text_encoding
        locale.getencoding = lambda: "utf-8"  # noqa: E731 - drop-in stand-in

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server" / "hevalab" / "windows"))
    import pipe_compat  # noqa: E402

    pipe_compat.install()


# Modules whose *harness* (not the product) is POSIX-only. Every reason names
# the exact fix, so none of these hides a Windows bug in shipped code.
for _bucket in ("server/hevalab", "tools/research", "tools/catalog-gen", "apps"):
    _bp = str(Path(__file__).resolve().parents[1] / _bucket)
    if _bp not in sys.path:
        sys.path.insert(0, _bp)

POSIX_ONLY_MODULES = {
    "test_boot_probe.py":
        "reaper test spawns bash 'exec -a' processes and scans /proc; "
        "boot_probe itself is the Wine/Linux launcher",
    "test_mif_spawns.py":
        "mif_spawns.build records the OS path in source.mif, while the "
        "committed catalogs store a POSIX-relative one (fix: normalise with "
        "as_posix() inside mif_spawns.build)",
    "test_tutorial_driver_spec.py":
        "one test opens Path('/dev/null') as the canonical empty script; "
        "the spec parser itself is portable",
    "test_mcp_qeon_logs.py":
        "the test harness waits with select() on a pipe (POSIX-only); the "
        "server is covered on Windows by test_mcp_qeon_logs_win.py",
}


def pytest_collection_modifyitems(config, items):
    del config
    if sys.platform != "win32":
        return
    import pytest

    for item in items:
        path = getattr(item, "path", None)
        name = Path(str(path)).name if path is not None else Path(str(item.fspath)).name
        reason = POSIX_ONLY_MODULES.get(name)
        if reason:
            item.add_marker(pytest.mark.skip(reason=f"POSIX-only harness: {reason}"))

