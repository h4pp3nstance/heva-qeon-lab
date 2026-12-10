"""Deferred replies, event log, run digest, and the lab clock (moved verbatim)."""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from .common.fixture_peer import FrameLog

from .constants import CONNECTION_TICK, NOTABLE_OPCODES
from .dispatch import Dispatcher, FrameContext
from .paths import resolve_paths
from .peer import PurchasePeer

if TYPE_CHECKING:
    from .combat import ZoneCombat
    from .gm import GmConsole
    from .persistence import Persistence
    from .shop import QashShop
    from .tutorial import TutorialTriggers
    from .warps import PortalWarps


class DeferredReplies:
    """Replies that go out later — the second 0x66 hit tick and the 0x67
    settle, the live cast round's ~1 s pacing (captures/sesi-referensi
    061441.txt ticks at 56.544 and 57.612).

    An entry's reply is either the wire bytes or a callable returning bytes
    (or None to drop the entry). The second hit tick uses the callable form:
    whether it lands depends on where the player stands when it is due, which
    is not known when the cast is answered.

    The connection loop blocks on recv for at most CONNECTION_TICK seconds;
    whenever the client stays quiet the loop flushes whatever is due.
    """

    def __init__(self, clock=time.monotonic):
        self.items: list[tuple[float, str, object]] = []
        self.lock = threading.Lock()
        self.clock = clock

    def schedule(self, delay: float, step: str, reply) -> None:
        with self.lock:
            self.items.append((self.clock() + delay, step, reply))

    def _resolve(self, items) -> list[tuple[str, bytes]]:
        resolved = []
        for _at, step, reply in sorted(items):
            if callable(reply):
                reply = reply()
                if reply is None:
                    continue
            resolved.append((step, reply))
        return resolved

    def flush_due(self) -> list[tuple[str, bytes]]:
        now = self.clock()
        with self.lock:
            due = [item for item in self.items if item[0] <= now]
            self.items = [item for item in self.items if item[0] > now]
        return self._resolve(due)

    def flush_all(self) -> list[tuple[str, bytes]]:
        with self.lock:
            items, self.items = self.items, []
        return self._resolve(items)


def log(events: list, lock: threading.Lock, event: dict) -> None:
    event["seconds"] = round(time.monotonic() - T0, 3)
    with lock:
        events.append(event)


def write_run_digest(out: Path) -> None:
    """Best-effort Level-A digest for a finished run (TOOLING.md).

    Never raises: a digest failure must not break the lab run or hide the
    summary that was already written.
    """
    try:
        import sys

        research = resolve_paths().repo / "tools" / "research"
        if research.is_dir() and str(research) not in sys.path:
            sys.path.insert(0, str(research))
        from session_digest import write_digest
        result = write_digest(out)
        if "error" in result and "digest" not in result:
            print(f"digest failed: {result['error']}", flush=True)
        else:
            print(f"digest written: {out / 'digest.md'}", flush=True)
    except Exception as error:  # noqa: BLE001 - digest is best effort
        print(f"digest failed: {error}", flush=True)


T0 = time.monotonic()

# Return-to-select timing (live captures): the server FINs the world
# socket ~150-500 ms after the client's 0x1c (some clients send a
# trailing 0x01 in between). The queued 0x1c+char-list push goes to a
# freshly accepted login connection immediately; on the still-open
# login connection it waits this long first, in case the client
# reconnects instead (both variants occur live).
LEAVE_CLOSE_DELAY = 0.35
LEAVE_PUSH_GRACE = 0.6

def handle(conn: socket.socket, conn_id: int, steps: list[dict], out: Path,
           events: list, lock: threading.Lock, stop: threading.Event,
           shop: QashShop | None = None, warps: PortalWarps | None = None,
           tutorial: TutorialTriggers | None = None,
           combat: ZoneCombat | None = None,
           persistence: Persistence | None = None,
           quest=None, gm: GmConsole | None = None, inbox=None,
           is_login_conn: bool = False) -> None:
    conn_started_at = time.monotonic()
    frame_log = FrameLog(out / f"frames-{conn_id}.jsonl")

    def on_frame(frame, cid=conn_id):
        frame_log.write(cid, frame)
        log(events, lock, {"kind": "decoded", "connection": cid, **frame})
        if frame.get("opcode") in NOTABLE_OPCODES:
            print(f"[conn {cid}] c2s frame 0x{frame['opcode']:02x} "
                  f"body={frame.get('bodyHex', '')}", flush=True)

    deferred = DeferredReplies()
    for driver in (tutorial, combat):
        if driver is not None:
            driver.set_scheduler(deferred.schedule)
    # Per-connection dispatch context, frozen at session start: the
    # accept loop already filtered which drivers attach to this conn,
    # and has_world is the accept-time snapshot (a world born later by
    # record_* must not detach the tutorial mid-session).
    _current_map = None
    for _driver in (tutorial, warps, combat):
        _current_map = getattr(_driver, "map_state", None)
        if _current_map is not None:
            break
    frame_context = FrameContext(
        connection_id=conn_id,
        role="login" if is_login_conn else "world",
        current_map=_current_map,
        has_world=persistence is not None and persistence.world is not None,
        scheduler=deferred.schedule)
    dispatcher = Dispatcher.from_drivers(
        persistence=persistence, shop=shop, warps=warps, tutorial=tutorial,
        combat=combat, quest=quest, gm=gm)
    peer = PurchasePeer(steps, out / f"codec-{conn_id}.log", on_frame, shop, warps, tutorial,
                        combat, persistence, quest=quest, gm=gm,
                        connection_id=conn_id, dispatcher=dispatcher,
                        frame_context=frame_context)
    c2s = (out / f"connection-{conn_id}.c2s.bin").open("ab")
    s2c = (out / f"connection-{conn_id}.s2c.bin").open("ab")

    def send(step: str, reply: bytes) -> None:
        conn.sendall(reply)
        s2c.write(reply)
        s2c.flush()
        log(events, lock, {"kind": "sent", "connection": conn_id, "step": step,
                           "bytes": len(reply), "hex": reply.hex()})

    def drain_console_inbox() -> None:
        # Terminal-console calls/wires (labserver/console.py) execute here so
        # socket writes stay on this thread, serialized with peer replies.
        if inbox is not None:
            from .console import drain_inbox
            drain_inbox(inbox, send)

    def drain_leave_push() -> None:
        # Return-to-character-selection push (0x1c + char list) queued
        # by Persistence when the world connection asked to leave.
        # Delivered only on a login-role connection, on this thread.
        # A login connection accepted AFTER the leave request gets it
        # at once (live variant: client reconnects, server's first
        # bytes are 0x1c+0x12). The login connection that predates the
        # leave gets it after LEAVE_PUSH_GRACE, in case no reconnect
        # comes (live variant: push on the still-open login conn).
        if not is_login_conn or persistence is None:
            return
        if persistence.pending_leave_push is None or not persistence.leave_at:
            return
        fresh_conn = conn_started_at >= persistence.leave_at
        aged = time.monotonic() - persistence.leave_at > LEAVE_PUSH_GRACE
        if fresh_conn or aged:
            wire = persistence.take_pending_leave_push()
            if wire:
                send("persist-leave-push", wire)

    try:
        conn.settimeout(CONNECTION_TICK)
        while not stop.is_set():
            try:
                data = conn.recv(65536)
            except socket.timeout:
                drain_console_inbox()
                drain_leave_push()
                due = deferred.flush_due()
                if persistence is not None:
                    try:
                        persistence.commit_from_shop(shop)
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        log(events, lock, {"kind": "persist_commit_failed",
                                           "error": str(error)})
                for step, reply in due:
                    send(step, reply)
                if (persistence is not None
                        and persistence.close_for == conn_id
                        and persistence.leave_at
                        and time.monotonic() - persistence.leave_at
                        > LEAVE_CLOSE_DELAY):
                    # Grace for the client's trailing 0x01 (some
                    # clients send one, the Qeon client does not);
                    # then FIN the world socket, no app reply.
                    break
                continue
            except (ConnectionResetError, OSError):
                break
            if not data:
                break
            c2s.write(data)
            c2s.flush()
            log(events, lock, {"kind": "received", "connection": conn_id,
                               "bytes": len(data), "hex": data.hex()})
            try:
                replies = peer.feed(data)
            except (RuntimeError, ValueError) as error:
                log(events, lock, {"kind": "unanswered", "connection": conn_id,
                                   "error": str(error)})
                print(f"[conn {conn_id}] UNANSWERED: {error}", flush=True)
                print(f"  bytes logged to connection-{conn_id}.c2s.bin; retry the step in-game.",
                      flush=True)
                continue
            if persistence is not None:
                # Transactional pre-send commit (Fase 7b, SQLite backend):
                # handlers have built replies from mutated memory; the
                # commit lands before any byte reaches the transport.
                # A commit failure is logged, never fatal to the session:
                # the already-built replies still go out (same policy as
                # the disconnect snapshot failure above).
                try:
                    persistence.commit_from_shop(shop)
                except (OSError, RuntimeError, TypeError, ValueError) as error:
                    log(events, lock, {"kind": "persist_commit_failed",
                                       "error": str(error)})
            for step, reply in replies:
                send(step, reply)
            drain_console_inbox()
            drain_leave_push()
            due = deferred.flush_due()
            if persistence is not None:
                try:
                    persistence.commit_from_shop(shop)
                except (OSError, RuntimeError, TypeError, ValueError) as error:
                    log(events, lock, {"kind": "persist_commit_failed",
                                       "error": str(error)})
            for step, reply in due:
                send(step, reply)
            if (persistence is not None and persistence.close_for == conn_id
                    and persistence.leave_at
                    and time.monotonic() - persistence.leave_at
                    > LEAVE_CLOSE_DELAY):
                # "Back to select" from THIS world connection: end it
                # after the grace above (no app reply on the world
                # socket; the leave push goes to a login connection).
                break
    finally:
        if persistence is not None:
            try:
                persistence.snapshot(shop)
            except (OSError, ValueError, TypeError) as error:
                log(events, lock, {"kind": "persist_snapshot_failed",
                                   "error": str(error)})
        peer.close()
        frame_log.close()
        c2s.close()
        s2c.close()
        conn.close()
        log(events, lock, {"kind": "disconnected", "connection": conn_id})
