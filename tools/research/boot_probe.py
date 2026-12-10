#!/usr/bin/env python3
"""Bounded Qeon startup observation inside the supplied bwrap namespace.

Owns an Xvfb display, a loopback byte recorder, and a dedicated Wine prefix.
The listener records incoming TCP bytes. --version-reply optionally sends one
fixture response after the exact observed version request, recording both ways.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server" / "hevalab"))
from labserver.common.assets import new_directory, sha256
from labserver.map_state import CurrentMap
from labserver.common.codec_peer import DecodedPeer
from labserver.common.fixture_peer import FixturePeer, FrameLog, load_steps
from interactive_server import (DeferredReplies, PurchasePeer, entry_spawn, open_quest,
                                open_reply_worker, open_shop, open_tutorial, open_zone_combat,
                                open_persistence, portal_state, TUTORIAL_MAP_ID)
from labserver.common.lab_startup import apply_startup
from process_image import dump_image



def _tool_sha256() -> dict:
    """Provenance hashes across the post-move encoder/tool buckets."""
    repo = Path(__file__).resolve().parents[2]
    out = {}
    for base in (repo / "server" / "hevalab" / "common", Path(__file__).resolve().parent):
        for path in sorted(base.iterdir()):
            if path.is_file() and path.suffix in (".py", ".cjs", ".sh"):
                out[str(path.relative_to(repo))] = sha256(path)
    return out


def validate_actions(actions: list, duration: int) -> None:
    # at_seconds is absolute run time, except the first timed action after a
    # wait_packet, which counts seconds after that wait completes.
    if not isinstance(actions, list) or len(actions) > 100:
        raise ValueError("UI actions must be a list of at most 100 actions")
    previous = -1
    held_keys = set()
    for action in actions:
        kind = action["type"]
        if kind == "wait_packet":
            want_event = action.get("event", "decoded")
            if want_event == "sent":
                ok = (isinstance(action.get("connection"), int)
                      and isinstance(action.get("step"), int)
                      and 1 <= action.get("timeout", 90) <= duration)
            else:
                ok = (isinstance(action.get("connection"), int)
                      and isinstance(action.get("opcode"), int)
                      and 1 <= action.get("timeout", 90) <= duration)
            if not ok:
                raise ValueError("wait_packet needs connection + opcode/step, timeout<=duration")
            previous = -1
            continue
        at = action["at_seconds"]
        if kind not in ("click", "drag", "key", "key_down", "key_up", "text", "snapshot", "move",
                       "mouse_down", "mouse_up") \
                or not previous <= at < duration:
            raise ValueError("UI actions must be ordered and inside the run duration")
        if kind == "click" and not (0 <= action["x"] < 1280 and 0 <= action["y"] < 800):
            raise ValueError("UI coordinates exceed the private display")
        if kind == "drag":
            # Drag and drop: the client only assigns a skill to a quick slot
            # when the press, the move and the release arrive as one gesture.
            for point in (action.get("from"), action.get("to")):
                if (not isinstance(point, list) or len(point) != 2
                        or not all(type(v) is int and 0 <= v < 1280 for v in point[:1] + point[1:2])
                        or not 0 <= point[1] < 800):
                    raise ValueError("drag needs from/to as [x, y] inside the display")
            steps = action.get("steps", 12)
            if type(steps) is not int or not 2 <= steps <= 60:
                raise ValueError("drag steps must be an integer in 2..60")
        if kind == "click":
            # repeat/delay_ms build a real double-click inside a single xdotool
            # invocation: the probe's per-action overhead (snapshot + window
            # focus + click) is ~0.9s, far outside the client's double-click
            # window, so two separate click actions are never a double-click.
            repeat = action.get("repeat", 1)
            if type(repeat) is not int or not 1 <= repeat <= 4:
                raise ValueError("click repeat must be an integer in 1..4")
            delay = action.get("delay_ms", 60)
            if type(delay) is not int or not 1 <= delay <= 500:
                raise ValueError("click delay_ms must be an integer in 1..500")
        if kind in ("key_down", "key_up"):
            key = action.get("key")
            if not isinstance(key, str) or not key or key.startswith("-") or "\0" in key:
                raise ValueError("Held-key actions require a key name")
            if kind == "key_down":
                if key in held_keys:
                    raise ValueError("Key is already held")
                held_keys.add(key)
            elif key not in held_keys:
                raise ValueError("Cannot release a key that is not held")
            else:
                held_keys.remove(key)
        previous = at
    if held_keys:
        raise ValueError("Every held key must have a matching key_up")


def run(args: argparse.Namespace) -> dict:
    if os.environ.get("QEON_ISOLATED") != "1":
        raise RuntimeError("Run through the documented bwrap command")
    client = args.client.resolve(strict=True)
    executable = client / args.executable
    if executable.parent != client or not executable.is_file():
        raise ValueError("Choose an existing executable directly inside the client directory")
    prefix = args.prefix.resolve()
    prefix.parent.mkdir(parents=True, exist_ok=True)
    out = new_directory(args.out)
    started = time.monotonic()

    # SIGTERM (e.g. a shell `timeout`) sets this so the run loop exits cleanly
    # and the finally block still writes summary.json + the Level-A digest.
    stop_requested = threading.Event()
    try:
        signal.signal(signal.SIGTERM, lambda _signum, _frame: stop_requested.set())
    except ValueError:
        pass  # not the main thread (tests)
    env = dict(os.environ, DISPLAY=":93", WINEPREFIX=str(prefix), WINEARCH="win32",
               WINEESYNC="0", WINEFSYNC="0", LIBGL_ALWAYS_SOFTWARE="1",
               GALLIUM_DRIVER="llvmpipe", __GLX_VENDOR_LIBRARY_NAME="mesa",
               __EGL_VENDOR_LIBRARY_FILENAMES="/usr/share/glvnd/egl_vendor.d/50_mesa.json",
               WINEDLLOVERRIDES="mscoree,mshtml,winemenubuilder.exe=d",
               WINEDEBUG="+timestamp,+pid,+tid,+seh,+loaddll,+winsock")
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    events = []
    connections = []
    screenshots = []
    command = [str(args.wine), executable.name, "127.0.0.1", str(args.port)]
    actions = json.loads(args.ui_actions.read_text()) if args.ui_actions else []
    validate_actions(actions, args.duration)
    fixture = []
    if args.version_reply:
        fixture_path = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "version-handshake.json"
        fixture = load_steps(fixture_path)
    elif args.replies:
        fixture = load_steps(args.replies)
    elif args.decoded_replies:
        fixture = load_steps(args.decoded_replies)
    summary = {
        "client": str(client), "executable": executable.name,
        "executable_sha256": sha256(executable), "wine": str(args.wine),
        "prefix": str(prefix), "command": command,
        "network_interfaces": subprocess.check_output(["ip", "-j", "address"], text=True),
        "duration_requested": args.duration, "connections": connections,
        "screenshots": screenshots, "events": events,
        "version_reply_fixture": fixture,
        "tool_sha256": _tool_sha256(),
        "ui_actions": actions,
        "reply_mode": "decoded" if args.decoded_replies else "exact-wire",
        "generated_replies": args.shop,
    }
    wine = None
    display = None
    server = socket.socket()
    selector = selectors.DefaultSelector()
    clients = {}
    peers = {}
    deferred_by_connection = {}
    sock_by_connection = {}
    frame_logs = {}
    held_keys = set()
    lock = threading.Lock()
    shop = None
    reply_worker = None
    map_state = CurrentMap()
    if args.shop:
        if not args.decoded_replies:
            raise RuntimeError("--shop requires --decoded-replies to seed lab state")
        reply_worker, shop = open_shop(fixture, args.item_delivery, out, events, lock,
                                       map_state=map_state)
        if shop is None:
            raise RuntimeError("--shop could not start the Node reply worker")
        summary["shop"] = {"delivery": args.item_delivery, "cash": shop.cash, "gold": shop.gold,
                           "bag_items": len(shop.slots), "cash_items": len(shop.cash_slots)}
    tutorial = None
    tutorial_worker = None
    combat = None
    if fixture and args.decoded_replies and not args.no_tutorial:
        spawn = entry_spawn(fixture)
        if spawn is not None and spawn[1] == TUTORIAL_MAP_ID:
            # The tutorial driver answers a collision box with the recorded
            # handler's S2C 0x6c frame; --shop already provides the Node encoder.
            worker = reply_worker if reply_worker is not None else open_reply_worker(
                out, events, lock, "tutorial-worker.log")
            if worker is not None and worker is not reply_worker:
                tutorial_worker = worker
            tutorial = open_tutorial(fixture, worker, out, events, lock, shop=shop,
                                     practice_dummy=args.practice_dummy) if worker else None
            summary["tutorial_driver"] = bool(tutorial)
    if fixture and args.decoded_replies and tutorial is None:
        # Any zone other than the tutorial answers swings from its own spawn
        # table, so the client keeps fighting after the final warp.
        worker = reply_worker if reply_worker is not None else open_reply_worker(
            out, events, lock, "zone-combat-worker.log")
        if worker is not None and worker is not reply_worker:
            tutorial_worker = worker
        if worker is not None:
            combat = open_zone_combat(fixture, worker, out, events, lock,
                                      counter_damage=args.counter_damage,
                                      respawn_scene=args.respawn_scene,
                                      entry_state=(lambda: portal_state(shop))
                                      if shop is not None else None,
                                      map_state=map_state)
        summary["zone_combat"] = bool(combat)

    def event(kind, **data):
        events.append({"seconds": round(time.monotonic() - started, 3), "kind": kind, **data})

    persistence = None
    quest = None
    if args.profile is not None:
        if reply_worker is None:
            event("persist_unavailable", reason="--profile needs --shop for the reply worker")
        else:
            persistence = open_persistence(
                args.profile, reply_worker, lambda entry: event(**entry),
                fixture, map_state=map_state, shop=shop)
        if persistence is not None:
            fixture = persistence.filter_steps(fixture)
            if persistence.world is not None and shop is not None:
                shop.apply_world(persistence.world)
            if combat is not None:
                combat.attach_progression(persistence.character_level(),
                                          persistence.world_exp() + args.levelup_exp,
                                          on_level_up=persistence.record_level_up)
            quest = open_quest(fixture, reply_worker, out, events, lock,
                               persistence=persistence, shop=shop, map_state=map_state)
            summary["persistence"] = {"profile": str(args.profile),
                                      "characters": len(persistence.characters),
                                      "world": persistence.has_world()}

    def snapshot(label):
        result = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "."],
                                capture_output=True, text=True, env=env, timeout=5)
        windows = []
        for window in result.stdout.split():
            title = subprocess.run(["xdotool", "getwindowname", window], env=env,
                                   capture_output=True, text=True, timeout=5)
            windows.append({"id": window, "title": title.stdout.strip()})
        event("windows", windows=windows)
        target = out / f"screen-{label}.png"
        result = subprocess.run(["import", "-display", ":93", "-window", "root", str(target)],
                                capture_output=True, text=True, env=env, timeout=10)
        screenshots.append({"file": target.name, "returncode": result.returncode,
                            "stderr": result.stderr[-1000:]})

    def interact(action, number):
        snapshot(f"action-{number}-before")
        if action["type"] == "snapshot":
            # Observation only: never touch the window or the input queue. A
            # focus call here measurably cost the scenario its later taps.
            event("ui_action", number=number, action=action, window=None)
            return
        windows = subprocess.check_output(
            ["xdotool", "search", "--onlyvisible", "--name", "^Heva SE"],
            env=env, text=True, timeout=5).split()
        if len(windows) != 1:
            raise RuntimeError("UI action requires exactly one visible Heva game window")
        subprocess.run(["xdotool", "windowfocus", "--sync", windows[0]], env=env,
                       check=True, capture_output=True, timeout=5)
        if action["type"] == "click":
            # No --sync: software rendering can stall window replies; the
            # before/after screenshots and game response are the evidence.
            command = ["xdotool", "mousemove", str(action["x"]), str(action["y"]), "click"]
            if action.get("repeat", 1) > 1:
                command += ["--repeat", str(action["repeat"]),
                            "--delay", str(action.get("delay_ms", 60))]
            # xdotool button numbers: 1 = left, 2 = middle, 3 = right.
            command += [str(action.get("button", 1))]
        elif action["type"] == "move":
            # Move the pointer only. The client announces the creature under
            # the cursor on mouse motion (C2S 0x52), so a hover probe needs no
            # click at all.
            subprocess.run(["xdotool", "mousemove", str(action["x"]), str(action["y"])],
                           env=env, check=True, capture_output=True, timeout=5)
        elif action["type"] in ("mouse_down", "mouse_up"):
            # Press or release one mouse button and hold it across frames; the
            # client only picks a creature while the button is down.
            operation = "mousedown" if action["type"] == "mouse_down" else "mouseup"
            subprocess.run(["xdotool", operation, str(action.get("button", 1))],
                           env=env, check=True, capture_output=True, timeout=5)
            command = None
        elif action["type"] == "drag":
            x1, y1 = action["from"]
            x2, y2 = action["to"]
            steps = action.get("steps", 12)
            step_ms = action.get("step_ms", 25)
            subprocess.run(["xdotool", "mousemove", str(x1), str(y1)], env=env,
                           check=True, capture_output=True, timeout=5)
            subprocess.run(["xdotool", "mousedown", "1"], env=env, check=True,
                           capture_output=True, timeout=5)
            for step in range(1, steps + 1):
                x = x1 + (x2 - x1) * step // steps
                y = y1 + (y2 - y1) * step // steps
                subprocess.run(["xdotool", "mousemove", str(x), str(y)], env=env,
                               check=True, capture_output=True, timeout=5)
                time.sleep(step_ms / 1000)
            subprocess.run(["xdotool", "mouseup", "1"], env=env, check=True,
                           capture_output=True, timeout=5)
            command = None
        elif action["type"] == "key":
            command = ["xdotool", "key", "--clearmodifiers", action["key"]]
        elif action["type"] in ("key_down", "key_up"):
            operation = "keydown" if action["type"] == "key_down" else "keyup"
            command = ["xdotool", operation, "--clearmodifiers", action["key"]]
            if operation == "keydown":
                held_keys.add(action["key"])
        else:
            command = ["xdotool", "type", "--clearmodifiers", "--delay", "30", "--", action["text"]]
        if command is not None:
            subprocess.run(command, env=env, check=True, capture_output=True, timeout=10)
        if action["type"] == "key_up":
            held_keys.discard(action["key"])
        event("ui_action", number=number, action=action, window=windows[0])

    with (out / "xvfb.log").open("xb") as xlog, (out / "wine.log").open("xb") as wlog:
        try:
            Path("/tmp/.X11-unix").mkdir(mode=0o1777, exist_ok=True)
            display = subprocess.Popen(["Xvfb", ":93", "-screen", "0", "1280x800x24",
                                        "-nolisten", "tcp", "-ac"], env=env, stdout=xlog, stderr=xlog)
            deadline = time.monotonic() + 10
            while True:
                result = subprocess.run(["xdotool", "getdisplaygeometry"], env=env,
                                        capture_output=True, timeout=2)
                if result.returncode == 0:
                    break
                if display.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("Private X display did not start")
                time.sleep(0.1)
            if args.install_physx:
                installer = client / "tools" / "PhysX_Game_installer_281.msi"
                def windows_path(path):
                    return "Z:" + str(path).replace("/", "\\")
                setup_command = [str(args.wine), "msiexec", "/i", windows_path(installer),
                                 "/qn", "/norestart", "/L*V",
                                 windows_path(out / "physx-install.log")]
                event("physx_setup_started", command=setup_command,
                      installer_sha256=sha256(installer))
                setup = subprocess.run(setup_command, env=env, cwd=client,
                                       stdout=wlog, stderr=wlog, timeout=90)
                event("physx_setup_completed", returncode=setup.returncode)
                if setup.returncode not in (0, 194):
                    raise RuntimeError(f"PhysX setup failed: {setup.returncode}")
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("127.0.0.1", args.port))
            server.listen()
            server.setblocking(False)
            selector.register(server, selectors.EVENT_READ)
            event("listener_ready", address="127.0.0.1", port=args.port)
            wine = subprocess.Popen(command, cwd=client, env=env, stdout=wlog, stderr=wlog)
            event("wine_started", pid=wine.pid)
            if args.lab_startup:
                summary["startup_instrumentation"] = apply_startup(executable, wine.pid)
                event("startup_instrumented", **summary["startup_instrumentation"])
            checkpoints = [5, 15, args.duration]
            launched = time.monotonic()
            next_action = 0
            segment_base = launched
            wait_started: float | None = None
            decoded_seen = 0
            while not stop_requested.is_set() and time.monotonic() - launched < args.duration:
                elapsed = time.monotonic() - launched
                if checkpoints and elapsed >= checkpoints[0]:
                    snapshot(str(checkpoints.pop(0)))
                if next_action < len(actions):
                    pending = actions[next_action]
                    if pending["type"] == "wait_packet":
                        if wait_started is None:
                            wait_started = time.monotonic()
                        want_event = pending.get("event", "decoded")
                        matched = any(
                            e["kind"] == want_event and e.get("connection") == pending["connection"]
                            and (e.get("opcode") if want_event == "decoded"
                                 else e.get("step")) == pending.get("opcode", pending.get("step"))
                            for e in events[decoded_seen:])
                        if matched:
                            event("wait_satisfied", action=pending)
                            next_action += 1
                            segment_base = time.monotonic()
                            wait_started = None
                        elif time.monotonic() - wait_started > pending.get("timeout", 60):
                            raise RuntimeError(f"wait_packet timed out: {pending}")
                    elif time.monotonic() - segment_base >= pending["at_seconds"]:
                        interact(pending, next_action + 1)
                        next_action += 1
                decoded_seen = len(events)
                for key, _ in selector.select(timeout=0.2):
                    if key.fileobj is server:
                        sock, address = server.accept()
                        sock.setblocking(False)
                        item = {"id": len(connections) + 1, "peer": address, "bytes": 0}
                        connections.append(item)
                        clients[sock] = item
                        if fixture:
                            steps = [s for s in fixture if s.get("connection", 1) == item["id"]]
                            item["reply_steps"] = len(steps)
                            if args.decoded_replies:
                                connection_id = item["id"]
                                frame_logs[connection_id] = FrameLog(
                                    out / f"frames-{connection_id}.jsonl")
                                log = frame_logs[connection_id]

                                def on_frame(frame, cid=connection_id, log=log):
                                    log.write(cid, frame)
                                    event("decoded", connection=cid, **frame)

                                item["frame_log"] = log.path.name
                                # --shop answers generated requests (qash buys,
                                # 0x50/0x51 item uses) from live lab state and the
                                # tutorial driver answers box crossings with the
                                # recorded EF_* handler's frames; without either
                                # the decoded peer stays transcript-only.
                                if (args.shop or tutorial is not None or combat is not None
                                        or quest is not None):
                                    peers[connection_id] = PurchasePeer(
                                        steps, out / f"codec-{connection_id}.log", on_frame, shop,
                                        None,
                                        tutorial if tutorial is not None
                                        and tutorial.connection == connection_id else None,
                                        combat if combat is not None
                                        and combat.connection == connection_id else None,
                                        persistence,
                                        quest=quest if quest is not None
                                        and quest.connection == connection_id else None,
                                        connection_id=connection_id)
                                    # Deferred replies (skill second ticks,
                                    # tutorial periodic syncs, roaming tick)
                                    # ride the same slot session.handle arms;
                                    # boot runs flushed them on contact only
                                    # before, so periodic driver ticks never
                                    # fired here.
                                    deferred = DeferredReplies()
                                    deferred_by_connection[connection_id] = deferred
                                    sock_by_connection[connection_id] = sock
                                    for driver in (tutorial, combat):
                                        if (driver is not None
                                                and driver.connection == connection_id):
                                            driver.set_scheduler(deferred.schedule)
                                else:
                                    peers[connection_id] = DecodedPeer(
                                        steps, out / f"codec-{connection_id}.log", on_frame, shop)
                            else:
                                peers[item["id"]] = FixturePeer(steps)
                        selector.register(sock, selectors.EVENT_READ)
                        event("connected", connection=item["id"])
                    else:
                        sock = key.fileobj
                        item = clients[sock]
                        try:
                            data = sock.recv(65536)
                        except ConnectionResetError:
                            data = b""
                        if not data:
                            selector.unregister(sock)
                            sock.close()
                            del clients[sock]
                            event("disconnected", connection=item["id"])
                            continue
                        if item["bytes"] + len(data) > 8 * 1024 * 1024:
                            raise RuntimeError("Connection capture budget exceeded")
                        with (out / f"connection-{item['id']}.c2s.bin").open("ab") as handle:
                            handle.write(data)
                        item["bytes"] += len(data)
                        event("received", connection=item["id"], bytes=len(data), hex=data.hex())
                        if fixture:
                            for step, reply in peers[item["id"]].feed(data):
                                sock.sendall(reply)
                                with (out / f"connection-{item['id']}.s2c.bin").open("ab") as handle:
                                    handle.write(reply)
                                item["reply_bytes"] = item.get("reply_bytes", 0) + len(reply)
                                event("sent", connection=item["id"], bytes=len(reply), step=step,
                                      hex=reply.hex(), source=summary["reply_mode"] + " transcript fixture")
                # Flush deferred driver replies (skill ticks, periodic
                # syncs, roaming legs) due on every loop pass.
                for client_item in list(clients.values()):
                    deferred = deferred_by_connection.get(client_item["id"])
                    if deferred is None:
                        continue
                    for step, reply in deferred.flush_due():
                        sock_by_connection[client_item["id"]].sendall(reply)
                        with (out / f"connection-{client_item['id']}.s2c.bin").open("ab") as handle:
                            handle.write(reply)
                        client_item["reply_bytes"] = (client_item.get("reply_bytes", 0)
                                                      + len(reply))
                        event("sent", connection=client_item["id"], bytes=len(reply),
                              step=step, hex=reply.hex(), source="deferred")
            if stop_requested.is_set():
                event("stop_requested")
            snapshot("final")
            if args.dump_image or args.world_state or args.item_catalog:
                summary["loaded_image"] = dump_image(executable, out,
                                                     world_state=args.world_state,
                                                     item_catalog=args.item_catalog)
            summary["wine_returncode_before_cleanup"] = wine.poll()
        except Exception as error:
            summary["error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            if held_keys and display is not None and display.poll() is None:
                try:
                    subprocess.run(["xdotool", "keyup", "--clearmodifiers", *sorted(held_keys)],
                                   env=env, check=True, capture_output=True, timeout=5)
                except (subprocess.SubprocessError, OSError) as error:
                    summary["key_cleanup_error"] = str(error)
            for sock in clients:
                sock.close()
            selector.close()
            server.close()
            for peer in peers.values():
                if isinstance(peer, DecodedPeer):
                    peer.close()
            if combat is not None:
                combat.close()
            if persistence is not None:
                try:
                    persistence.snapshot(shop)
                except (OSError, ValueError, TypeError) as error:
                    summary["persistence_error"] = str(error)
            for frame_log in frame_logs.values():
                frame_log.close()
            if shop is not None:
                shop.purchase_log.close()
                shop.use_log.close()
                shop.move_log.close()
                shop.drop_log.close()
                shop.delete_log.close()
                shop.loot_log.close()
            if reply_worker is not None:
                reply_worker.close()
            if tutorial is not None:
                tutorial.trigger_log.close()
            if tutorial_worker is not None:
                tutorial_worker.close()
            if wine is not None:
                try:
                    cleanup = subprocess.run([str(args.wine.parent / "wineserver"), "-k"],
                                             env=env, capture_output=True, timeout=10)
                    summary["wineserver_cleanup_returncode"] = cleanup.returncode
                except subprocess.TimeoutExpired:
                    summary["wineserver_cleanup_error"] = "timeout"
                try:
                    wine.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    wine.kill()
                    wine.wait(timeout=5)
                reaped = reap_wine_clients(prefix)
                if reaped:
                    summary["wine_clients_reaped"] = reaped
            if display is not None:
                display.terminate()
                try:
                    display.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    display.kill()
                    display.wait(timeout=5)
            summary["elapsed_seconds"] = round(time.monotonic() - started, 3)
            summary["executable_sha256_after"] = sha256(executable)
            with (out / "summary.json").open("x") as handle:
                json.dump(summary, handle, indent=2)
            # Level-A digest; stderr only so the stdout summary stays machine-safe.
            try:
                from session_digest import write_digest
                result = write_digest(out)
                if "error" in result and "digest" not in result:
                    print(f"digest failed: {result['error']}", file=sys.stderr, flush=True)
            except Exception as error:  # noqa: BLE001 - digest is best effort
                print(f"digest failed: {error}", file=sys.stderr, flush=True)
    return summary


def process_prefix(pid: int) -> str | None:
    """Return the resolved WINEPREFIX of a process, or None."""
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return None
    for item in raw.split(b"\0"):
        if item.startswith(b"WINEPREFIX="):
            value = item.split(b"=", 1)[1].decode("utf-8", "replace")
            return os.path.realpath(value)
    return None


def reap_wine_clients(prefix: Path, names: tuple[str, ...] = ("HevaID.exe", "Hevaid-Dual.exe"),
                      timeout: float = 3.0) -> list[int]:
    """Kill client processes left behind in one Wine prefix.

    ``wineserver -k`` is the documented shutdown, but a hung client keeps the
    server alive and the launcher's ``wine`` process is not the client itself,
    so a run could leave one multi-gigabyte HevaID.exe behind (observed after
    repeated lab boots). Matching on the prefix and the executable name keeps
    this from touching any other Wine application on the machine.
    """
    wanted = os.path.realpath(prefix)
    victims: list[int] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid in (os.getpid(), os.getppid()) or process_prefix(pid) != wanted:
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        if not any(name in cmdline for name in names):
            continue
        victims.append(pid)
    for pid in victims:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    deadline = time.monotonic() + timeout
    remaining = victims
    while remaining and time.monotonic() < deadline:
        time.sleep(0.1)
        remaining = [pid for pid in remaining if Path(f"/proc/{pid}").exists()]
    for pid in remaining:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    return victims


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path, required=True)
    parser.add_argument("--wine", type=Path, required=True)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--executable", default="HevaID.exe")
    parser.add_argument("--install-physx", action="store_true")
    parser.add_argument("--dump-image", action="store_true")
    parser.add_argument("--world-state", action="store_true",
                        help="Observe hash-bound world/scene pointers; implies --dump-image.")
    parser.add_argument("--item-catalog", action="store_true",
                        help="Dump the live item tables (cash flag + names) into the run folder; "
                             "implies --world-state.")
    parser.add_argument("--lab-startup", action="store_true")
    parser.add_argument("--shop", action="store_true",
                        help="Answer generated requests (qash buys, 0x50/0x51 item uses) from "
                             "live lab state seeded by the decoded fixture; implies the "
                             "interactive server's QashShop/PurchasePeer.")
    parser.add_argument("--item-delivery", choices=("additem", "blob"), default="additem",
                        help="Grant generated purchases through the native 0x54 subtype-5 "
                             "AddItem (default) or a container blob (--shop).")
    replies = parser.add_mutually_exclusive_group()
    replies.add_argument("--version-reply", action="store_true")
    replies.add_argument("--replies", type=Path)
    replies.add_argument("--decoded-replies", type=Path)
    parser.add_argument("--no-tutorial", action="store_true",
                        help="Lab control: do not arm the tutorial box watcher (map 36), "
                             "so a fixture can walk the tutorial map without the recorded "
                             "EF_* handlers firing.")
    parser.add_argument("--practice-dummy", action="store_true",
                        help="Place one practice creature next to the character on map 36, "
                             "so a cast skill has a target in range.")
    parser.add_argument("--ui-actions", type=Path)
    parser.add_argument("--profile", type=Path,
                        help="Persistent lab profile directory (state.json). Enables the "
                             "0x12/0x0b restore, 0x61 skill learning and EXP level-ups in a "
                             "scripted client run; requires --shop for the reply worker.")
    parser.add_argument("--levelup-exp", type=int, default=0,
                        help="Test hook: extra per-level EXP attached to progression, so "
                             "the next kill crosses a level threshold.")
    parser.add_argument("--counter-damage", type=int,
                        help="Test hook: fixed creature counter damage (the live pacing is "
                             "a tenth of the pool). One bite of a surviving mob can then "
                             "expose the death flow.")
    parser.add_argument("--respawn-scene", metavar="SCENE",
                        help="Answer the townstone 0x3b with a zone entry to this lab scene "
                             "(the live session returned to a town map). Needs --shop.")
    parser.add_argument("--port", type=int, default=50000,
                        help="Loopback port the client and recorder share (default 50000).")
    parser.add_argument("--duration", type=int, default=35)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be 1024..65535")
    if not 1 <= args.duration <= 180:
        parser.error("duration must be 1..180 seconds")
    summary = run(args)
    print(json.dumps({"out": str(args.out), "connections": summary["connections"],
                      "wine_returncode_before_cleanup": summary.get("wine_returncode_before_cleanup"),
                      "events": summary["events"]}, indent=2))


if __name__ == "__main__":
    main()
