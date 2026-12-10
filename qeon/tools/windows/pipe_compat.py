"""Windows compatibility layer for the lab's Node worker pipes.

Why this exists (measured 1 Nov 2026 on Windows, Python 3.14, Node 20.19.6):
the lab awaits every Node reply with ``select.select`` on the worker's stdout
pipe — ``qeon/tools/labserver/worker.py`` (qash shop, tutorial driver, portal
warps) and ``qeon/tools/codec_peer.py`` (fixture/replay peer). Windows
``select`` accepts sockets only, so every generated-reply path died at warm-up:

    OSError: [WinError 10038] An operation was attempted on something that is
    not a socket

which the run log reports as "Qash shop disabled (...)", "Tutorial driver
disabled (...)" and "Reply worker unavailable (...)". The client then stays
connected but receives no generated S2C frame at all.

The lab files stay byte-identical to the Linux-verified originals: this module
supplies the missing piece from the outside.

* ``PumpedPipe`` replaces a ``Popen`` text stdout. One daemon thread reads the
  lines, the caller waits and reads independently, so ``select``-then-readline
  keeps its original meaning ("is a line available?" / "give me the line").
* ``install()`` wraps ``PurchaseReplyWorker.__init__`` and
  ``DecodedPeer.__init__`` so their ``self.worker.stdout`` becomes a
  ``PumpedPipe``, and teaches ``select.select`` to treat one as readable.

Nothing here runs on POSIX: ``install()`` returns ``False`` and no patch is
applied, so the Linux gate (``golden_baseline.py --check``) keeps exercising
the original code path. The equivalent in-tree fix would be
``readline_with_timeout()`` in those two files; this shim exists so the
verified lab code does not have to change for a Windows-only run.
"""

from __future__ import annotations

import collections
import select
import sys
import threading
import time

_REAL_SELECT = select.select


class PumpedPipe:
    """Line-oriented stand-in for ``Popen.stdout`` with a readable() probe."""

    def __init__(self, stream, name: str = "worker"):
        self._stream = stream
        self._name = name
        self._lines: collections.deque[str] = collections.deque()
        self._cond = threading.Condition()
        self._eof = False
        threading.Thread(target=self._pump, name=f"pumped-{name}", daemon=True).start()

    def _pump(self) -> None:
        try:
            for line in self._stream:
                with self._cond:
                    self._lines.append(line)
                    self._cond.notify_all()
        except (OSError, ValueError):
            # A closed pipe is EOF for the caller, not a crash in a daemon thread.
            pass
        finally:
            with self._cond:
                self._eof = True
                self._cond.notify_all()

    def wait_readable(self, timeout: float | None = None) -> bool:
        """True when a line (or EOF) is available, like ``select`` readiness."""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while not self._lines and not self._eof:
                if deadline is None:
                    self._cond.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(remaining)
            return True

    def readline(self, size: int = -1) -> str:
        del size  # Popen uses a line-buffered text pipe; keep the signature only.
        with self._cond:
            while not self._lines and not self._eof:
                self._cond.wait()
            return self._lines.popleft() if self._lines else ""

    def close(self) -> None:
        try:
            self._stream.close()
        except (OSError, ValueError):
            pass

    def fileno(self) -> int:
        return self._stream.fileno()

    @property
    def closed(self) -> bool:
        return self._stream.closed

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"<PumpedPipe {self._name} eof={self._eof} buffered={len(self._lines)}>"


def _portable_select(rlist, wlist, xlist, timeout=None):
    pumped = [obj for obj in rlist if isinstance(obj, PumpedPipe)]
    if not pumped:
        return _REAL_SELECT(rlist, wlist, xlist, timeout)
    if wlist or xlist or len(pumped) != len(rlist):
        raise OSError("pipe_compat: select over mixed sockets and pipes is unsupported")
    deadline = None if timeout is None else time.monotonic() + timeout
    while True:
        ready = [obj for obj in pumped if obj.wait_readable(0)]
        if ready:
            return ready, [], []
        if deadline is not None and time.monotonic() >= deadline:
            return [], [], []
        remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
        pumped[0].wait_readable(remaining)


def _wrap_init(module, class_name: str) -> bool:
    cls = getattr(module, class_name, None)
    if cls is None:
        return False
    original = cls.__init__
    if getattr(original, "_pumped_pipe_wrapped", False):
        return True

    def __init__(self, *args, **kwargs):
        original(self, *args, **kwargs)
        worker = getattr(self, "worker", None)
        stdout = getattr(worker, "stdout", None)
        if stdout is not None and not isinstance(stdout, PumpedPipe):
            worker.stdout = PumpedPipe(stdout, name=class_name)

    __init__._pumped_pipe_wrapped = True
    cls.__init__ = __init__
    return True


def install() -> bool:
    """Patch the Windows side of the lab pipes; no-op (False) on POSIX."""
    if sys.platform != "win32":
        return False
    if getattr(install, "_done", False):
        return True
    try:
        from labserver import worker as worker_module
        from labserver.common import codec_peer
    except ImportError:  # pragma: no cover - entry point puts qeon/tools on sys.path
        return False
    wrapped = _wrap_init(worker_module, "PurchaseReplyWorker")
    wrapped = _wrap_init(codec_peer, "DecodedPeer") or wrapped
    if not wrapped:
        return False
    select.select = _portable_select
    install._done = True
    return True
