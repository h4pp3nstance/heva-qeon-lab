"""Interactive Qeon lab server + client launcher for manual testing.

Runs the exact-transcript lab responder on 127.0.0.1:50000 and launches
HevaID.exe on the USER's display so the flow can be clicked through by hand:
HEVA -> Hubungkan -> CH-01 -> Hubungkan -> Buat (name "teste", defaults) ->
select teste -> Mulai -> world.

The world a new character enters is chosen with --start: without it, the
startup fixture is "tutorial" when the profile has a character without a
saved world, else "pirke", and persistence then decides per selected
character at world entry (a character without a world always enters the
tutorial recording, even when created after a Pirke startup); "pirke" drops
you in Qeon's Pirke/Santiago Village (map 97) to map
and probe any zone without the tutorial, while "tutorial" starts on the
recorded new-character map
(tutorial_map row 36, marker Tutorial_s) with the map's own [NPC/MOB] catalog
(Iris, Seal Jewel, the Kasias camp) and the recorded init set in the bag
(cu_HPPotion_Lower x30, cu_MPPotion_Lower x30, tp_Chico_Beach03 x1 -- the
region-ID skip scroll). An explicit --fixture still wins over --start. Close
the "Operasi Dasar" tip using its X before walking. The tutorial's own SKIP
button/evt progression is not answered by this responder yet.

Purchases: qash-shop buys ("f0 06 00 <row> <price>" in an opcode-0x01 body)
are answered with the new balance (0x01 subtype 0xf0 type 1) plus the bought
item, keeping balance and container state between purchases and appending each
buy to purchases.jsonl. The item is resolved best-effort from var/work/tables
(cash_store_id.xtb -> item table row); an unresolvable row falls back to 4:1
(cu_HPPotion_Small) and is logged as unresolved. Delivery is either the native
acquisition path (0x54 subtype 5, AddItem: the client routes to the cash
wrapper or the bag through its own IsCashItem table byte, notifies and refreshes
that window -- default) or a container blob (0x16 subtype 3 for the bag, 4 for
the cash container) for a lab-authoritative placement; --item-delivery selects
it. The container comes from the client's own classification: item_container.py
reproduces tagBaseItem::IsCashItem (row byte +0x16) from the live table dump
(qeon/catalog/item-catalog.json), with the heva_itemetc 아이템타입 column, the
qash store and the name prefix as ordered offline fallbacks. An item lives in
exactly one container, the one its IsCashItem byte names: cash -> Spesial
(container 4), everything else -> Umum (container 3). There is no mirror copy,
so the client cannot render the same item in both tabs; every purchase logs the
resolved container and the rule that fired (container_rule).

Item use is generated too: the client sends opcode 0x50 with body
[container][slot] when a bag slot is double-clicked (sender 0x4f06a0 in the
0x4b21ee -> 0x4b1330 use path), and opcode 0x51 with body
[container][cmd][slot][arg4][arg5] when a Spesial/cash slot is double-clicked
(sender 0x4f0f76). C2S 0x51 is *not* always a use: the (container, cmd) pair
decides. cmd 3 on the bag and cmd 4 on the cash wrapper are click-to-move
(move_item), cmd 7 on the bag copies the entry into the shortcut container (the
hotbar assign, bag untouched), cmd 1 on the cash wrapper puts an avatar on a
worn slot. Those are answered without consuming anything and logged to
moves.jsonl; only cmd 2 (bag page) and the pet/equip path touch counts. Uses
are answered with the S2C 0x50 effect frame in the captured 31-byte layout: the
client applies the item's stat row (cu_HPPotion_Small +150 HP,
cu_MPPotion_Small +100 MP), copies the trailing post-use entry into its own
container slot (or clears the slot for a zero entry) and refreshes the window.
Two containers exist: 3 = bag ([char+0x12b4], 0x16 subtype 3) and 4 = the cash
"Spesial" wrapper ([char+0x283b], 0x16 subtype 4). Each lab map is independent:
an item is in exactly the container the client's IsCashItem byte names, and a
reply only carries that container's blob. Each use is appended to uses.jsonl.
A double click always produces a request the lab can answer; ignoring them is
what made items look unusable before this.

The client is instrumented in RAM only (same three startup shims as
the automated runs); the .exe on disk is never modified. No account system
exists in this client flow; "login" is server/channel/character selection.

Golden path only: name check/create steps expect the exact bytes for name
"teste" with default appearance. Anything else is logged with its bytes and
left unanswered; the client stays connected so you can retry.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path

from .common.assets import sha256
from .common.fixture_peer import FrameLog, load_steps
from .common.lab_startup import apply_startup

from .constants import DELIVERIES, START_FIXTURES, TUTORIAL_MAP_ID
from .console import (SessionHandle, SessionRegistry, TerminalContext,
                      build_dispatcher, socket_kick, start_terminal_console)
from .gm import GmConsole
from .peer import PurchasePeer
from .database.profile_store import JsonProfileStore
from .persistence import open_persistence
from .session import DeferredReplies, handle, log, write_run_digest
from .shop import initial_shopping_state, open_shop, portal_state
from .warps import open_warps
from .tutorial import open_tutorial
from .combat import open_zone_combat, scene_name_for_map
from .quest import open_quest
from .fixture_data import entry_spawn
from .paths import assert_required as _assert_required_paths
from .paths import resolve_paths as _resolve_paths

_PATHS = _resolve_paths()


def _zone_respawn(fixture: list[dict], shop):
    """Respawn scene (the session's entry map) and the live entry state."""
    spawn = entry_spawn(fixture)
    return (scene_name_for_map(spawn[1]) if spawn is not None else None,
            (lambda: portal_state(shop)) if shop is not None else None)


def _bind_shop_identity(persistence, shop) -> None:
    """Point generated zone entries at the currently selected character."""
    if persistence is None or shop is None:
        return
    character = persistence.selected_character()
    if character is not None:
        shop.character_id = int(character["id"])
        shop.character_name = character["name"]


def _resume_combat_map(persistence) -> int | None:
    """Map to arm zone combat for when the startup fixture has none.

    A profile character resumes in its saved map regardless of the
    startup fixture's entry map (Pirke), so combat must arm for the
    saved monster zone (e.g. Chico Beach after the tutorial) or that
    zone silently has no combat driver for the whole session.
    """
    if persistence is None:
        return None
    for character in persistence.characters:
        map_id = (character.get("world") or {}).get("map_id")
        if map_id and int(map_id) != TUTORIAL_MAP_ID:
            return int(map_id)
    return None


def run_replay(args, fixture: list[dict], out: Path, events: list, lock: threading.Lock) -> int:
    """Smoke mode: feed a recorded C2S stream through the same peer/shop offline.

    No socket and no client: each 4096-byte chunk goes through PurchasePeer, and
    every generated reply is written to connection-<n>.s2c.bin exactly like the
    recorded server would send it. Unknown transcript frames are logged as
    ``unanswered`` and consumed, mirroring handle().
    """
    _assert_required_paths()
    map_state = {"map_id": None}
    worker, shop = open_shop(fixture, args.item_delivery, out, events, lock,
                             appearance_updates=args.equip_appearance,
                             map_state=map_state)
    warps = None if args.no_portals else open_warps(
        fixture, worker, shop, out, events, lock, self_warp=args.self_warp,
        map_state=map_state)
    tutorial = None if args.no_tutorial else open_tutorial(fixture, worker, out, events, lock,
                                                             shop=shop,
                                                             practice_dummy=args.practice_dummy,
                                                             map_state=map_state)
    respawn_scene, entry_state = _zone_respawn(fixture, shop)
    combat = open_zone_combat(fixture, worker, out, events, lock,
                              vitals=shop.vitals if shop is not None else None,
                              respawn_scene=respawn_scene, entry_state=entry_state,
                              map_state=map_state,
                              clone_provider=(shop.clone_cast_info
                                              if shop is not None else None))
    persistence = open_persistence(None if args.no_profile else args.profile, worker,
                                    lambda event: log(events, lock, event), fixture,
                                    map_state=map_state, shop=shop)
    if combat is None and (resume_map := _resume_combat_map(persistence)) is not None:
        combat = open_zone_combat(fixture, worker, out, events, lock,
                                  vitals=shop.vitals if shop is not None else None,
                                  respawn_scene=respawn_scene, entry_state=entry_state,
                                  map_state=map_state,
                                  clone_provider=(shop.clone_cast_info
                                                  if shop is not None else None),
                                  map_id_override=resume_map)
    if persistence is not None:
        fixture = persistence.filter_steps(fixture)
        if persistence.world is not None and shop is not None:
            shop.apply_world(persistence.world)
            _bind_shop_identity(persistence, shop)
        if combat is not None:
            combat.attach_progression(persistence.character_level(),
                                      persistence.world_exp(),
                                      on_level_up=persistence.record_level_up,
                                      on_xp_loss=persistence.record_xp_loss)
    quest = None
    if persistence is not None:
        quest = open_quest(fixture, worker, out, events, lock,
                           persistence=persistence, shop=shop, map_state=map_state)
    steps = [step for step in fixture if step.get("connection", 1) == args.replay_connection]
    frame_log = FrameLog(out / f"frames-{args.replay_connection}.jsonl")

    def on_frame(frame, cid=args.replay_connection):
        frame_log.write(cid, frame)
        log(events, lock, {"kind": "decoded", "connection": cid, **frame})

    gm = GmConsole(shop=shop, warps=warps, persistence=persistence, map_state=map_state,
                   combat=combat,
                   build=worker.build if worker is not None else None,
                   log_event=lambda event: log(events, lock, event))
    peer = PurchasePeer(steps, out / f"codec-{args.replay_connection}.log", on_frame, shop,
                        warps if warps is not None
                        and warps.connection == args.replay_connection else None,
                        tutorial if tutorial is not None
                        and tutorial.connection == args.replay_connection else None,
                        combat if combat is not None
                        and combat.connection == args.replay_connection else None,
                        persistence,
                        quest if quest is not None
                        and quest.connection == args.replay_connection else None,
                        connection_id=args.replay_connection,
                        gm=gm)
    deferred = DeferredReplies()
    for driver in (tutorial, combat):
        if driver is not None:
            driver.set_scheduler(deferred.schedule)
    s2c = (out / f"connection-{args.replay_connection}.s2c.bin").open("xb")
    data = args.replay.read_bytes()
    try:
        for offset in range(0, len(data), 4096):
            chunk = data[offset:offset + 4096]
            log(events, lock, {"kind": "replay_chunk", "offset": offset, "bytes": len(chunk)})
            try:
                replies = peer.feed(chunk)
            except (RuntimeError, ValueError) as error:
                log(events, lock, {"kind": "unanswered", "error": str(error)})
                print(f"UNANSWERED: {error}", flush=True)
                continue
            for step, reply in replies:
                s2c.write(reply)
                log(events, lock, {"kind": "sent", "connection": args.replay_connection,
                                   "step": step, "bytes": len(reply), "hex": reply.hex()})
            for step, reply in deferred.flush_due():
                s2c.write(reply)
                log(events, lock, {"kind": "sent", "connection": args.replay_connection,
                                   "step": step, "bytes": len(reply), "hex": reply.hex()})
        for step, reply in deferred.flush_all():
            s2c.write(reply)
            log(events, lock, {"kind": "sent", "connection": args.replay_connection,
                               "step": step, "bytes": len(reply), "hex": reply.hex()})
        log(events, lock, {"kind": "replay_done", "source": str(args.replay),
                           "bytes": len(data)})
    finally:
        if persistence is not None:
            try:
                persistence.snapshot(shop)
            except (OSError, ValueError, TypeError) as error:
                log(events, lock, {"kind": "persist_snapshot_failed",
                                   "error": str(error)})
        s2c.close()
        peer.close()
        frame_log.close()
        if shop is not None:
            shop.purchase_log.close()
            shop.use_log.close()
            shop.move_log.close()
            shop.drop_log.close()
            shop.delete_log.close()
            shop.loot_log.close()
        if worker is not None:
            worker.close()
        if warps is not None:
            warps.warp_log.close()
        # Inside finally so Ctrl-C/SIGTERM still leaves summary + digest behind.
        with (out / "summary.json").open("x") as fh:
            json.dump({"events": events}, fh, indent=2)
        write_run_digest(out)
    print(f"Replay of {args.replay} done; artifacts in {out}", flush=True)
    return 0


def resolve_start(start: str | None, profile: Path | None) -> str:
    """Run world when --start is absent.

    A character that never entered a world (no world snapshot) starts in the
    recorded tutorial map, like the real server; otherwise the probe world
    stays the default.
    """
    if start is not None:
        return start
    # Startup fixture only: persistence re-decides per character at world
    # entry, because a character created during this session is invisible
    # to this startup-time check.
    if profile is not None:
        try:
            state = JsonProfileStore(profile / "state.json").load()
        except (OSError, ValueError, json.JSONDecodeError):
            state = None
        if state is not None and (not state["characters"]
                                  or any(c.get("world") is None
                                         for c in state["characters"])):
            return "tutorial"
    return "pirke"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", choices=tuple(START_FIXTURES), default=None,
                        help="World a new character enters: 'pirke' (map 97, Santiago "
                             "Village, for exploring/probing any zone) or 'tutorial' "
                             "(map 36, the recorded new-character map: Iris, the Seal "
                             "Jewel and the region skip scroll in the bag). Without "
                             "this flag: the startup fixture is tutorial when the "
                             "profile has a character that never entered a world, "
                             "else pirke, and the entry is then re-chosen per "
                             "selected character (no saved world -> tutorial).")
    parser.add_argument("--fixture", type=Path,
                        help="Explicit fixture file; overrides --start.")
    parser.add_argument("--port", type=int, default=50000)
    parser.add_argument("--executable", default="HevaID.exe")
    parser.add_argument("--server-only", action="store_true",
                        help="Run only the responder (for smoke tests).")
    parser.add_argument("--replay", type=Path,
                        help="Smoke mode: feed a recorded C2S stream (no socket, no client).")
    parser.add_argument("--replay-connection", type=int, default=2,
                        help="Transcript connection number used for --replay (default 2).")
    parser.add_argument("--out", type=Path,
                        help="Explicit output folder (default artifacts/interactive-<stamp>).")
    parser.add_argument("--profile", type=Path,
                        help="Persistent lab profile directory (state.json): the character "
                             "list survives runs. Interactive mode defaults to "
                             "var/work/lab-profile; --replay stays stateless unless set.")
    parser.add_argument("--no-profile", action="store_true",
                        help="Disable the profile (scripted runs that expect the create "
                             "form must not inherit var/work/lab-profile).")
    parser.add_argument("--item-delivery", choices=DELIVERIES, default="additem",
                        help="Grant purchases through the native 0x54 subtype-5 AddItem "
                             "(client routes container + notifies) or a container blob.")
    parser.add_argument("--self-warp", metavar="PORTAL@SECONDS",
                        help="Test hook: fire the named [Potal] portal warp SECONDS after "
                             "the world-entry position report, on the next client frame.")
    parser.add_argument("--no-equip-appearance", dest="equip_appearance", action="store_false",
                        default=True,
                        help="Skip the 0x10 appearance update that marks a costume as worn "
                             "(control runs; the item stays either way).")
    parser.add_argument("--no-portals", action="store_true",
                        help="Lab control: do not arm the [Potal]/launcher watcher, so a "
                             "fixture can stand on a gate or cannon to observe the client's "
                             "own trajectory preview.")
    parser.add_argument("--no-tutorial", action="store_true",
                        help="Lab control: do not arm the tutorial box watcher (map 36), so "
                             "a fixture can walk the tutorial map without the recorded "
                             "EF_* handlers firing.")
    # Default on for interactive play: the tutorial's Statues of Despair
    # are X-attack objects in the client (clicking one shows its info
    # frame but never becomes the skill target, and Z skips it), so
    # targeted skills need a real creature to aim at. Automated probes
    # (boot_probe.py) pass their own flag and are unaffected.
    parser.add_argument("--practice-dummy", action=argparse.BooleanOptionalAction,
                        default=True,
                        help="Place one practice creature (the tutorial's own Kasias row) "
                             "next to the character on map 36 (default: on; "
                             "--no-practice-dummy disables). The recorded tutorial map "
                             "keeps every monster more than two thousand units away, so "
                             "without it a cast skill never has a target in range.")
    parser.add_argument("--no-console", action="store_true",
                        help="Disable the HEVA> terminal console. It only starts on a "
                             "real TTY anyway (pipes/CI stay off); this flag plus "
                             "HEVA_NO_CONSOLE=1 force it off in a terminal.")
    args = parser.parse_args(argv)
    _assert_required_paths()

    # SIGTERM (e.g. a shell `timeout`) must run the cleanup path so the summary
    # and digest are still written; single-shot to survive a second signal.
    stopping = False

    def _terminate(_signum, _frame):
        nonlocal stopping
        if not stopping:
            stopping = True
            raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _terminate)

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = args.out or (_PATHS.artifacts / f"interactive-{stamp}")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    events: list = []
    lock = threading.Lock()
    profile = args.profile
    if profile is None and not args.no_profile:
        profile = _PATHS.work / "lab-profile"
    if args.no_profile:
        profile = None
    start = resolve_start(args.start, profile if args.replay is None else args.profile)
    fixture_path = args.fixture or (_PATHS.fixtures / START_FIXTURES[start])
    fixture = load_steps(fixture_path)
    # Per-character tutorial entry (interactive default only): an explicit
    # --start/--fixture still wins for the whole session, and scripted
    # no-profile runs keep answering from their fixture alone.
    per_character_tutorial = (args.replay is None and args.start is None
                              and args.fixture is None and profile is not None)
    tutorial_fixture = (load_steps(_PATHS.fixtures / START_FIXTURES["tutorial"])
                        if per_character_tutorial else None)

    if args.replay is not None:
        log(events, lock, {"kind": "interactive_start", "fixture": str(fixture_path),
                           "start": start,
                           "mode": "replay", "replay": str(args.replay),
                           "item_delivery": args.item_delivery})
        return run_replay(args, fixture, out, events, lock)

    try:
        client = (_PATHS.work / "client").resolve(strict=True)
    except FileNotFoundError:
        parser.error("client not found at var/work/client; see qeon/README.md")
    executable = client / args.executable
    if executable.parent != client or not executable.is_file():
        parser.error("executable must sit directly inside var/work/client")
    prefix = _PATHS.work / "wineprefix"
    wine = Path(os.environ.get(
        "QEON_WINE", Path.home() /
        ".local/share/lutris/runners/wine/wine-GE-Proton8-26/bin/wine"))
    if not wine.is_file():
        parser.error(f"wine not found: {wine}")

    stop = threading.Event()
    console_stop = threading.Event()
    log(events, lock, {"kind": "interactive_start", "fixture": str(fixture_path),
                       "start": start,
                       "per_character_tutorial": per_character_tutorial,
                       "executable_sha256": sha256(executable),
                       "item_delivery": args.item_delivery})

    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", args.port))
    server.listen()
    server.settimeout(0.5)
    log(events, lock, {"kind": "listener_ready", "port": args.port})
    print(f"Lab responder on 127.0.0.1:{args.port}, logging to {out}", flush=True)

    # Qash shop: the reply is generated per purchase from live balance/bag/cash
    # state through the Node encoder, so warm it up before the client starts.
    map_state = {"map_id": None}
    worker, shop = open_shop(fixture, args.item_delivery, out, events, lock,
                             appearance_updates=args.equip_appearance,
                             map_state=map_state)
    if tutorial_fixture is not None and shop is not None:
        # apply_world(None) on selecting a character without a world must
        # restore the tutorial seed, not this startup fixture's.
        shop.set_default_world(initial_shopping_state(tutorial_fixture))
    warps = None if args.no_portals else open_warps(
        fixture, worker, shop, out, events, lock, self_warp=args.self_warp,
        map_state=map_state)
    tutorial = None if args.no_tutorial else open_tutorial(
        tutorial_fixture or fixture, worker, out, events, lock,
        shop=shop, practice_dummy=args.practice_dummy, map_state=map_state)
    respawn_scene, entry_state = _zone_respawn(fixture, shop)
    combat = open_zone_combat(fixture, worker, out, events, lock,
                              vitals=shop.vitals if shop is not None else None,
                              respawn_scene=respawn_scene, entry_state=entry_state,
                              map_state=map_state,
                              clone_provider=(shop.clone_cast_info
                                              if shop is not None else None))
    persistence = open_persistence(profile, worker,
                                    lambda event: log(events, lock, event), fixture,
                                    map_state=map_state, shop=shop,
                                    tutorial_fixture=tutorial_fixture)
    if combat is None and (resume_map := _resume_combat_map(persistence)) is not None:
        combat = open_zone_combat(fixture, worker, out, events, lock,
                                  vitals=shop.vitals if shop is not None else None,
                                  respawn_scene=respawn_scene, entry_state=entry_state,
                                  map_state=map_state,
                                  clone_provider=(shop.clone_cast_info
                                                  if shop is not None else None),
                                  map_id_override=resume_map)
    if persistence is not None:
        fixture = persistence.filter_steps(fixture)
        if persistence.world is not None and shop is not None:
            shop.apply_world(persistence.world)
            _bind_shop_identity(persistence, shop)
        if combat is not None:
            combat.attach_progression(persistence.character_level(),
                                      persistence.world_exp(),
                                      on_level_up=persistence.record_level_up,
                                      on_xp_loss=persistence.record_xp_loss)
    quest = None
    if persistence is not None:
        quest = open_quest(fixture, worker, out, events, lock,
                           persistence=persistence, shop=shop, map_state=map_state)
    gm = GmConsole(shop=shop, warps=warps, persistence=persistence, map_state=map_state,
                   combat=combat,
                   build=worker.build if worker is not None else None,
                   log_event=lambda event: log(events, lock, event))

    # Terminal console (HEVA> ): same domain objects as the in-game !chat
    # console, driven from stdin. start_terminal_console returns None unless
    # stdin is a TTY, so server-only/probe runs on pipes are unaffected.
    sessions = SessionRegistry()
    terminal = TerminalContext(
        registry=sessions, started_at=time.monotonic(), persistence=persistence,
        map_state=map_state, shop=shop, warps=warps, worker=worker, gm=gm,
        log_event=lambda event: log(events, lock, event))
    console_thread = None
    if not args.no_console:
        console_thread = start_terminal_console(
            build_dispatcher(terminal), stop_event=console_stop,
            enabled=not args.no_console)
        if console_thread is not None:
            print("Terminal console aktif: ketik 'help' di prompt HEVA> "
                  "(Ctrl-D menutup console, bukan server).", flush=True)

    def accept_loop() -> None:
        conn_id = 0
        # Connection roles follow the client flow, not an absolute
        # toggle: a connection is a WORLD connection once a character
        # select is pending (persistence.awaiting_world), a LOGIN
        # connection otherwise — including the fresh connection some
        # clients open after return-to-select, and the re-entry
        # connection after re-selecting on the long-lived login socket
        # (conn3+ in run 20261210-065143, which a toggle mislabeled as
        # login, stripping its tutorial/warp drivers and world steps).
        # Without a profile (fixture-only mode) fall back to strict
        # login/world alternation. Drivers key off the role, with
        # driver.connection rebound per world connection.
        epoch = {"expect_world": False}
        while not stop.is_set():
            try:
                conn, addr = server.accept()
            except socket.timeout:
                continue
            except OSError:
                # The main thread closes the listener on shutdown, so a
                # blocked accept() wakes with EBADF. That is the normal stop,
                # not a crash.
                if stop.is_set():
                    return
                raise
            conn_id += 1
            if persistence is not None:
                is_world_role = bool(persistence.awaiting_world)
            else:
                is_world_role = epoch["expect_world"]
                epoch["expect_world"] = not is_world_role
            if is_world_role:
                for driver in (tutorial, warps, combat, quest):
                    if driver is not None:
                        driver.connection = conn_id
            steps_conn = 2 if is_world_role else 1
            steps = [s for s in fixture if s.get("connection", 1) == steps_conn]
            log(events, lock, {"kind": "connected", "connection": conn_id,
                               "peer": addr, "reply_steps": len(steps)})
            print(f"[conn {conn_id}] connected from {addr} "
                  f"({len(steps)} scripted replies)", flush=True)
            conn_tutorial = (tutorial if tutorial is not None
                             and is_world_role else None)
            if (conn_tutorial is not None and persistence is not None
                    and persistence.world is not None):
                # A character with its own saved world enters it; the map-36
                # tutorial scripts must not fire for that session.
                conn_tutorial = None
            conn_warps = (warps if warps is not None
                          and is_world_role else None)
            # Combat answers are frame-driven and conn-agnostic; attach
            # it on login-role conns too so a return-to-select reuse of
            # the login connection (second session entry there) still
            # has a combat driver. The tutorial-entry detach below
            # still suppresses it inside map 36.
            conn_combat = combat
            if (conn_tutorial is not None and persistence is not None
                    and persistence.world is None
                    and persistence.selected_character() is not None
                    and persistence.tutorial_entry_frames is not None):
                # A character without a world enters the tutorial recording
                # this session; the startup fixture's portal/combat drivers
                # (armed for its map) must not answer inside map 36.
                conn_combat = None
                conn_warps = None
            session_handle = sessions.register(SessionHandle(
                conn_id=conn_id, peer=f"{addr[0]}:{addr[1]}",
                character=lambda: ((persistence.selected_character() or {}).get("name")
                                   if persistence is not None else None),
                _kick=socket_kick(conn)))

            def run_conn(session_handle=session_handle, conn_id=conn_id, steps=steps,
                         conn_warps=conn_warps, conn_tutorial=conn_tutorial,
                         conn_combat=conn_combat, is_world_role=is_world_role):
                try:
                    handle(conn, conn_id, steps, out, events, lock, stop, shop,
                           conn_warps, conn_tutorial, conn_combat, persistence,
                           quest, gm, inbox=session_handle.inbox,
                           is_login_conn=not is_world_role)
                finally:
                    sessions.unregister(conn_id)

            threading.Thread(target=run_conn, daemon=True).start()

    accept_thread = threading.Thread(target=accept_loop, daemon=True)
    accept_thread.start()

    wine_proc = None
    if not args.server_only:
        # Same guard as the automated runs: client only ever talks to the
        # loopback lab responder started above.
        os.environ["QEON_ISOLATED"] = "1"
        env = dict(os.environ, WINEPREFIX=str(prefix), WINEARCH="win32",
                   WINEESYNC="0", WINEFSYNC="0",
                   WINEDLLOVERRIDES="mscoree,mshtml,winemenubuilder.exe=d")
        wine_proc = subprocess.Popen([str(wine), args.executable, "127.0.0.1",
                                      str(args.port)], cwd=client, env=env)
        try:
            info = apply_startup(executable, wine_proc.pid)
        except RuntimeError as error:
            print(f"Startup instrumentation failed: {error}", flush=True)
            wine_proc.terminate()
            stop.set()
            return 1
        log(events, lock, {"kind": "startup_instrumented", **info})
        print("Client patched in RAM; click through in the game window.", flush=True)
        print("Golden path: HEVA -> Hubungkan -> CH-01 -> Hubungkan -> Buat,", flush=True)
        print('  name exactly "teste" (lowercase), leave appearance defaults,', flush=True)
        print("  Check -> Buat -> select teste -> Mulai. Close the tip's X, then use arrow keys.",
              flush=True)
        print("  Item Shop buy: open the shop, buy with qash; the balance updates and the",
              flush=True)
        print("  item is granted by the client's own AddItem routing (cash items go to the",
              flush=True)
        print("  Spesial wallet, others to the bag; press I to see the bag copy).",
              flush=True)
        print("  Use item: press I, then double-click a slot; a cash item sends container 4",
              flush=True)
        print("  and the lab answers the 0x50 effect plus the matching container blob.",
              flush=True)
    try:
        if wine_proc is not None:
            wine_proc.wait()
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping...", flush=True)
    finally:
        stop.set()
        console_stop.set()
        server.close()
        if worker is not None:
            worker.close()
        if warps is not None:
            warps.warp_log.close()
        if shop is not None:
            shop.purchase_log.close()
            shop.use_log.close()
            shop.move_log.close()
            shop.drop_log.close()
            shop.delete_log.close()
            shop.loot_log.close()
        if wine_proc is not None and wine_proc.poll() is None:
            try:
                subprocess.run([str(wine.parent / "wineserver"), "-k"],
                               env={"WINEPREFIX": str(prefix)},
                               capture_output=True, timeout=10)
            except subprocess.TimeoutExpired:
                print("wineserver -k timed out; continuing with summary/digest",
                      flush=True)
        with (out / "summary.json").open("x") as fh:
            json.dump({"events": events,
                       "executable_sha256_after": sha256(executable)}, fh, indent=2)
        write_run_digest(out)
    return 0
