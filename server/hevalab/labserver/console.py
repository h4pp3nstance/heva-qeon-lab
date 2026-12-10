"""Terminal admin console (``HEVA> `` prompt) for the interactive lab server.

The main lab process is Python (``labserver/app.py`` via ``play.py``); the
Node process beside it is only the reply worker (``world_packets.cjs
--reply-worker``) whose stdin is a JSON-lines pipe owned by Python, so a
readline prompt cannot attach there without breaking the worker protocol.
This module is the stdlib-only equivalent on the process that owns the
sessions: a daemon stdin thread, a command dispatcher whose handlers get a
``reply(msg)`` callback (so the same handlers can serve in-game chat later),
and handlers that only call packet/state helpers the lab already has
(``GmConsole``, ``QashShop.grant_by_name``, ``PortalWarps.warp_to``, the
worker's S2C 0x33 message builder).

Session actions run on the connection thread: the console thread enqueues a
``PendingCall`` (or a raw ``(step, wire)`` tuple) on the session inbox and
``session.handle`` drains it between client frames, so socket writes stay
serialized in the loop that already logs them to the ``.s2c.bin`` artifact.

Headless runs (probes, replay, CI) never start the thread: stdin must be a
TTY. EOF (Ctrl-D) ends only the console thread, never the server.
"""

from __future__ import annotations

import os
import queue
import shlex
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from .constants import LAB_PLAYER_WORLD_ID

PROMPT = "HEVA> "
COMMAND_PREFIXES = ". /!".replace(" ", "")


class ParseError(ValueError):
    """A console line could not be tokenized (e.g. unbalanced quotes)."""


def parse_command(line: str) -> tuple[str, list[str]] | None:
    """Split a console line into (lowercase command, args), or None if blank.

    One optional leading ``.``, ``/`` or ``!`` is stripped (``!`` matches the
    in-game GM chat habit). Quoted strings follow shell rules via shlex.
    """
    text = line.strip()
    if not text:
        return None
    if text[0] in COMMAND_PREFIXES and len(text) > 1 and not text[1].isspace():
        text = text[1:]
    try:
        tokens = shlex.split(text)
    except ValueError as error:
        raise ParseError(str(error)) from error
    if not tokens:
        return None
    return tokens[0].lower(), tokens[1:]


@dataclass
class Command:
    name: str
    handler: Callable[[list[str], Callable[[str], None]], None]
    usage: str = ""
    description: str = ""
    aliases: tuple[str, ...] = ()


class Dispatcher:
    """Command map with alias lookup; handlers reply through a callback."""

    def __init__(self):
        self._commands: dict[str, Command] = {}
        self._by_name: dict[str, Command] = {}

    def register(self, name, handler, usage="", description="", aliases=()):
        command = Command(name.lower(), handler, usage, description,
                          tuple(alias.lower() for alias in aliases))
        self._commands[command.name] = command
        self._by_name[command.name] = command
        for alias in command.aliases:
            self._by_name[alias] = command
        return command

    def commands(self) -> list[Command]:
        return [self._commands[name] for name in sorted(self._commands)]

    def find(self, name: str) -> Command | None:
        return self._by_name.get(name.lower().lstrip(COMMAND_PREFIXES))

    def dispatch(self, line: str, reply: Callable[[str], None]) -> bool:
        """Run one console line. Returns False only for a blank line."""
        try:
            parsed = parse_command(line)
        except ParseError as error:
            reply(f"tidak bisa dibaca: {error}")
            return True
        if parsed is None:
            return False
        name, args = parsed
        command = self.find(name)
        if command is None:
            reply(f"perintah tidak dikenal: {name}. ketik 'help'.")
            return True
        try:
            command.handler(args, reply)
        except (OSError, RuntimeError, TimeoutError, TypeError, ValueError) as error:
            reply(f"{command.name}: gagal ({error})")
        return True


class PendingCall:
    """A callable executed by the connection thread, result handed back."""

    def __init__(self, fn):
        self.fn = fn
        self.result = None
        self.error: BaseException | None = None
        self.done = threading.Event()

    def run(self) -> None:
        try:
            self.result = self.fn()
        except BaseException as error:  # noqa: BLE001 - reported to the console caller
            self.error = error
        finally:
            self.done.set()


def drain_inbox(inbox: queue.Queue, send: Callable[[str, bytes], None]) -> None:
    """Run queued console work on the connection thread (called by handle())."""
    while True:
        try:
            item = inbox.get_nowait()
        except queue.Empty:
            return
        try:
            if isinstance(item, PendingCall):
                item.run()
            elif isinstance(item, tuple) and len(item) == 2:
                send(item[0], item[1])
            elif callable(item):
                for step, wire in item() or []:
                    send(step, wire)
        except (OSError, RuntimeError, TypeError, ValueError):
            # A console-originated frame must never kill the session loop;
            # the console side sees a timeout if its call never lands.
            continue


def _seconds_text(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


@dataclass
class SessionHandle:
    conn_id: int
    peer: str
    inbox: queue.Queue = field(default_factory=queue.Queue)
    connected_at: float = field(default_factory=time.monotonic)
    character: Callable[[], str | None] | None = None
    _kick: Callable[[str], None] | None = None

    def character_name(self) -> str | None:
        if self.character is None:
            return None
        try:
            return self.character()
        except (OSError, RuntimeError, TypeError, ValueError):
            return None

    def call(self, fn, timeout: float = 15.0):
        """Run fn on the connection thread and return its result."""
        pending = PendingCall(fn)
        self.inbox.put(pending)
        if not pending.done.wait(timeout):
            raise TimeoutError(f"conn {self.conn_id} tidak merespons dalam {timeout:g} dtk")
        if pending.error is not None:
            raise pending.error
        return pending.result

    def send_wire(self, step: str, wire: bytes) -> None:
        self.inbox.put((step, wire))

    def kick(self, reason: str = "") -> None:
        if self._kick is not None:
            self._kick(reason)

    def describe(self, map_id, now: float | None = None) -> str:
        now = time.monotonic() if now is None else now
        name = self.character_name() or "-"
        return (f"conn {self.conn_id} {name} map {map_id} terhubung "
                f"{_seconds_text(now - self.connected_at)} ({self.peer})")


def socket_kick(conn: socket.socket) -> Callable[[str], None]:
    """Kick by shutting the socket down; the recv loop then ends the session."""
    def _kick(_reason: str = "") -> None:
        try:
            conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            conn.close()
        except OSError:
            pass
    return _kick


class SessionRegistry:
    """Live connections by id; the lab profile holds one selected character."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sessions: dict[int, SessionHandle] = {}

    def register(self, session: SessionHandle) -> SessionHandle:
        with self._lock:
            self._sessions[session.conn_id] = session
        return session

    def unregister(self, conn_id: int) -> None:
        with self._lock:
            self._sessions.pop(conn_id, None)

    def list(self) -> list[SessionHandle]:
        with self._lock:
            return [self._sessions[key] for key in sorted(self._sessions)]

    def find_by_character(self, name: str) -> list[SessionHandle]:
        wanted = (name or "").lower()
        return [s for s in self.list()
                if (s.character_name() or "").lower() == wanted and wanted]


def _chat_frame(text: str) -> dict:
    body = b"\x00\x00\x00" + text.encode() + b"\x00"
    return {"opcode": 0x33, "bodyHex": body.hex()}


@dataclass
class TerminalContext:
    registry: SessionRegistry
    started_at: float = field(default_factory=time.monotonic)
    persistence: object = None
    map_state: dict | None = None
    shop: object = None
    warps: object = None
    worker: object = None
    gm: object = None
    log_event: Callable[[dict], None] | None = None

    def _log(self, event: dict) -> None:
        if self.log_event is not None:
            self.log_event(event)

    def sessions_text(self) -> list[str]:
        map_id = self.map_state.get("map_id") if self.map_state is not None else None
        now = time.monotonic()
        return [session.describe(map_id, now) for session in self.registry.list()]

    def target(self, args: list[str], reply) -> tuple[SessionHandle | None, list[str]]:
        """Resolve [charName] target session; returns (session, remaining args)."""
        sessions = self.registry.list()
        if args:
            matches = self.registry.find_by_character(args[0])
            if matches:
                return matches[-1], args[1:]
        if len(sessions) == 1:
            return sessions[0], args
        if not sessions:
            reply("tidak ada sesi terhubung.")
        else:
            reply("sebutkan nama karakter. sesi online:")
            for line in self.sessions_text():
                reply(f"  {line}")
        return None, args

    # -- commands ---------------------------------------------------------

    def cmd_status(self, args, reply) -> None:
        sessions = self.registry.list()
        reply(f"uptime {_seconds_text(time.monotonic() - self.started_at)} "
              f"sesi online: {len(sessions)}")
        for line in self.sessions_text():
            reply(f"  {line}")

    def cmd_kick(self, args, reply) -> None:
        if not args:
            reply("pakai: kick <charName> [alasan]")
            return
        name, reason = args[0], " ".join(args[1:])
        matches = self.registry.find_by_character(name)
        if not matches:
            reply(f"kick {name}: tidak ada sesi online dengan nama itu.")
            return
        for session in matches:
            session.kick(reason)
            self._log({"kind": "console_kick", "connection": session.conn_id,
                       "character": name, "reason": reason})
            reply(f"kick {name} (conn {session.conn_id})"
                  + (f": {reason}" if reason else "") + " diputus.")

    def cmd_announce(self, args, reply) -> None:
        text = " ".join(args).strip()
        if not text:
            reply("pakai: announce <pesan>")
            return
        if self.worker is None:
            reply("announce: reply worker tidak aktif (builder S2C 0x33 tidak tersedia).")
            return
        # Same verified builder the in-game GM chat uses (gm.GmConsole._message):
        # S2C 0x33 subtype 0, string at body+3, speaker = the lab player id.
        try:
            wire = self.worker.build({"kind": "message", "subtype": 0,
                                      "objectId": LAB_PLAYER_WORLD_ID,
                                      "name": text})["wire"]
        except (OSError, RuntimeError, TypeError, ValueError, KeyError) as error:
            reply(f"announce: gagal membuat packet ({error})")
            return
        sessions = self.registry.list()
        for session in sessions:
            session.send_wire("console:announce", wire)
        self._log({"kind": "console_announce", "text": text, "sessions": len(sessions)})
        reply(f"announce terkirim ke {len(sessions)} sesi: {text}")

    def _selected_name(self) -> str | None:
        if self.persistence is None:
            return None
        try:
            character = self.persistence.selected_character()
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
            return None
        return character.get("name") if character else None

    def cmd_additem(self, args, reply) -> None:
        session, rest = self.target(args, reply)
        if session is None:
            return
        qty = 1
        words = list(rest)
        if len(words) > 1 and words[-1].isdigit():
            qty = int(words.pop())
        name = " ".join(words).strip()
        if not name or qty < 1:
            reply("pakai: additem [charName] <namaItem> [qty]")
            return
        if self.shop is None or not hasattr(self.shop, "grant_by_name"):
            reply("additem: shop tidak aktif.")
            return

        def grant():
            return self.shop.grant_by_name(name, qty)

        granted = session.call(grant, timeout=15.0)
        if granted is None:
            hint = ""
            selected = self._selected_name()
            if selected and words and words[0].lower() != selected.lower():
                hint = f" (karakter terpilih sekarang: {selected})"
            reply(f"additem {name} x{qty}: tidak ditemukan atau tas penuh.{hint}")
            return
        _step, wire = granted
        session.send_wire("console:additem", wire)
        who = session.character_name() or self._selected_name() or "?"
        self._log({"kind": "console_additem", "connection": session.conn_id,
                   "character": who, "item": name, "qty": qty})
        reply(f"additem {name} x{qty} -> {who} (conn {session.conn_id}) terkirim.")

    def cmd_cloneequip(self, args, reply) -> None:
        session, rest = self.target(args, reply)
        if session is None:
            return
        name = " ".join(rest).strip()
        if not name:
            reply("pakai: cloneequip [charName] <namaClone>")
            return
        if self.shop is None or not hasattr(self.shop, "equip_clone_by_name"):
            reply("cloneequip: shop tidak aktif.")
            return

        def equip():
            return self.shop.equip_clone_by_name(name)

        granted = session.call(equip, timeout=15.0)
        if granted is None:
            # Name the failing check so a live miss is diagnosable from the
            # console alone: unknown item name vs resolved-but-not-a-clone.
            resolve = getattr(self.shop, "resolve_name", None)
            info_of = getattr(self.shop, "equip_info", None)
            identity = resolve(name) if resolve is not None else None
            if identity is None:
                catalog = getattr(resolve, "__self__", None)
                detail = ""
                if catalog is not None:
                    index = getattr(catalog, "_by_name", None) or {}
                    detail = (f" [tables_dir={getattr(catalog, 'tables_dir', '?')} "
                              f"index={len(index)} "
                              f"errors={getattr(catalog, '_by_name_errors', '?')} "
                              f"clone_list_loaded="
                              f"{'clone_list.xtb' in getattr(catalog, '_items', {})}]")
                reply(f"cloneequip {name}: tidak ditemukan di tabel item{detail} "
                      "(pakai nama persis clone_list, mis. P_CI_bird_02_01).")
            else:
                info = info_of(identity[0], identity[1]) if info_of else None
                reply(f"cloneequip {name}: bukan clone (type {identity[0]}, "
                      f"kind {(info or {}).get('kind')}).")
            self._log({"kind": "console_cloneequip_failed", "connection": session.conn_id,
                        "character": session.character_name(), "item": name,
                        "identity": list(identity) if identity else None})
            return
        _step, wire = granted
        session.send_wire("console:cloneequip", wire)
        who = session.character_name() or self._selected_name() or "?"
        self._log({"kind": "console_cloneequip", "connection": session.conn_id,
                    "character": who, "item": name})
        reply(f"clone {name} terpasang -> {who} (conn {session.conn_id}) terkirim.")

    def cmd_cloneunequip(self, args, reply) -> None:
        session, _rest = self.target(args, reply)
        if session is None:
            return
        if self.shop is None or not hasattr(self.shop, "unequip_clone_console"):
            reply("cloneunequip: shop tidak aktif.")
            return

        def unequip():
            return self.shop.unequip_clone_console()

        granted = session.call(unequip, timeout=15.0)
        if granted is None:
            reply("cloneunequip: tidak ada clone creature yang terpasang.")
            return
        _step, wire = granted
        session.send_wire("console:cloneunequip", wire)
        who = session.character_name() or self._selected_name() or "?"
        self._log({"kind": "console_cloneunequip", "connection": session.conn_id,
                    "character": who})
        reply(f"clone dilepas -> {who} (conn {session.conn_id}) terkirim.")

    def cmd_warp(self, args, reply) -> None:
        session, rest = self.target(args, reply)
        if session is None:
            return
        if not rest:
            reply("pakai: warp [charName] <mapId|namaScene|namaPortal>")
            return
        target = " ".join(rest).strip()
        who = session.character_name() or self._selected_name() or "?"

        def run_gm(text: str):
            return self.gm.answer(_chat_frame(text)) if self.gm is not None else None

        # Portal on the current map first (single token, existing watcher).
        if " " not in target and self.warps is not None:
            def fire_portal():
                return self.warps.warp_to(target)

            warped = session.call(fire_portal, timeout=30.0)
            if warped is not None:
                _step, wire = warped
                session.send_wire("console:warp", wire)
                reply(f"warp {target} -> {who} (conn {session.conn_id}) terkirim.")
                return

        map_id = int(target) if target.isdigit() else None
        if map_id is None:
            from .combat import map_id_for_scene
            map_id = map_id_for_scene(target)
        if map_id is None:
            hint = ""
            selected = self._selected_name()
            if selected and rest and rest[0].lower() != selected.lower() and len(rest) > 1:
                hint = f" (karakter terpilih sekarang: {selected})"
            reply(f"warp {target}: bukan mapId, scene (scenes.json), atau portal map ini.{hint}")
            return
        if self.gm is None:
            reply("warp: GM console tidak aktif (builder entry tidak tersedia).")
            return

        def load_map():
            return run_gm(f"!map {map_id}")

        before = self.map_state.get("map_id") if self.map_state is not None else None
        replies = session.call(load_map, timeout=30.0) or []
        for step, wire in replies:
            session.send_wire(step, wire)
        after = self.map_state.get("map_id") if self.map_state is not None else None
        if after == map_id:
            note = "sudah di map itu" if before == map_id else "dimuat"
            reply(f"warp {who} (conn {session.conn_id}) ke map {map_id}: {note}.")
        else:
            reply(f"warp ke map {map_id} gagal (klien menerima pesan di chat).")

    def cmd_quit(self, args, reply) -> None:
        reply("console berhenti; server tetap jalan. Ctrl-C di terminal server untuk berhenti.")
        raise _ConsoleQuit


class _ConsoleQuit(Exception):
    pass


def build_dispatcher(context: TerminalContext) -> Dispatcher:
    dispatcher = Dispatcher()

    def help_handler(args, reply) -> None:
        if args:
            command = dispatcher.find(args[0])
            if command is None:
                reply(f"help {args[0]}: perintah tidak dikenal.")
                return
            reply(f"{command.name} {command.usage}".rstrip())
            if command.description:
                reply(f"  {command.description}")
            return
        reply("perintah:")
        for command in dispatcher.commands():
            aliases = f" ({', '.join(command.aliases)})" if command.aliases else ""
            reply(f"  {command.name}{aliases} {command.usage}".rstrip()
                  + (f" - {command.description}" if command.description else ""))

    dispatcher.register("help", help_handler, "[command]",
                        "daftar perintah, atau detail satu perintah")
    dispatcher.register("status", context.cmd_status, "",
                        "uptime server dan sesi yang sedang online",
                        aliases=("online",))
    dispatcher.register("kick", context.cmd_kick, "<charName> [alasan]",
                        "putus sesi pemain yang online")
    dispatcher.register("announce", context.cmd_announce, "<pesan>",
                        "pesan S2C 0x33 subtype 0 ke semua sesi online")
    dispatcher.register("additem", context.cmd_additem, "[charName] <namaItem> [qty]",
                        "beri item lewat jalur AddItem shop yang sama dengan !item")
    dispatcher.register("cloneequip", context.cmd_cloneequip, "[charName] <namaClone>",
                        "pasang clone dari nama (equip slot worn + spawn 0x7a langsung)",
                        aliases=("spawnclone",))
    dispatcher.register("cloneunequip", context.cmd_cloneunequip, "[charName]",
                        "lepas clone creature slot 0 ke tas + despawn")
    dispatcher.register("warp", context.cmd_warp, "[charName] <mapId|scene|portal>",
                        "muat map (scene catalog) atau tembak portal map saat ini")
    dispatcher.register("quit", context.cmd_quit, "", "tutup console terminal saja",
                        aliases=("exit",))
    return dispatcher


def console_enabled(stdin=None, environ=None) -> bool:
    """True only for a real terminal; probes/replay/CI stay headless-safe."""
    environ = os.environ if environ is None else environ
    if environ.get("HEVA_NO_CONSOLE"):
        return False
    stdin = sys.stdin if stdin is None else stdin
    isatty = getattr(stdin, "isatty", None)
    try:
        return bool(isatty()) if callable(isatty) else False
    except (OSError, ValueError):
        return False


def start_terminal_console(dispatcher: Dispatcher, *, stdin=None, stdout=None,
                           prompt: str = PROMPT, stop_event: threading.Event | None = None,
                           enabled: bool = True) -> threading.Thread | None:
    """Start the ``HEVA> `` reader thread, or return None when headless.

    The thread is a daemon blocked in readline: process shutdown (SIGINT /
    SIGTERM handled by the main thread) never waits on it, and EOF ends only
    this thread. Server prints share stdout, so a log line can land between
    prompt and typed characters; replies always start on a fresh line.
    """
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    if not enabled or not console_enabled(stdin):
        return None
    stop_event = threading.Event() if stop_event is None else stop_event

    def reply(message: str) -> None:
        stdout.write(f"{message}\n")
        stdout.flush()

    def run() -> None:
        while not stop_event.is_set():
            try:
                stdout.write(prompt)
                stdout.flush()
                line = stdin.readline()
            except (OSError, ValueError):
                return
            if not line:  # EOF: console ends, server keeps running
                return
            try:
                dispatcher.dispatch(line.rstrip("\n"), reply)
            except _ConsoleQuit:
                return

    thread = threading.Thread(target=run, name="terminal-console", daemon=True)
    thread.start()
    return thread
