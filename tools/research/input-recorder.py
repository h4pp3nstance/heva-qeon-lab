#!/usr/bin/env python3
"""Rekam klik mouse + tombol keyboard dari /dev/input, lalu putar ulang via ydotool.

Workspace: Wayland OK (evdev membaca event mentah dari kernel, bukan X11).

Contoh:
  ./tools/input-recorder.py list
  ./tools/input-recorder.py record -o /tmp/rec.json --countdown 3 --duration 5
  ./tools/input-recorder.py replay /tmp/rec.json --lead 3
"""

import argparse
import json
import os
import selectors
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from evdev import InputDevice, ecodes, list_devices
except ImportError:
    sys.exit("python-evdev belum ada. Pasang: sudo dnf install python3-evdev")

# BTN_LEFT..BTN_TASK => nomor tombol yang dipakai `ydotool click` (0x00..0x07).
MOUSE_BUTTONS = {
    0x110: 0,  # BTN_LEFT
    0x111: 1,  # BTN_RIGHT
    0x112: 2,  # BTN_MIDDLE
    0x113: 3,  # BTN_SIDE
    0x114: 4,  # BTN_EXTRA
    0x115: 5,  # BTN_FORWARD
    0x116: 6,  # BTN_BACK
    0x117: 7,  # BTN_TASK
}
SKIP_NAME_PARTS = ("ydotool", "uinput", "virtual")


def ev_name(etype, code):
    try:
        return ecodes.bytype[etype][code]
    except (KeyError, IndexError):
        return str(code)


def open_devices(paths):
    devices = []
    for path in paths:
        try:
            devices.append(InputDevice(path))
        except OSError as exc:
            sys.exit(f"Gagal membuka {path}: {exc}. "
                     "Cek grup `input` (sudo usermod -aG input $USER, lalu login ulang).")
    if not devices:
        sys.exit("Tidak ada device input yang dipilih. Jalankan `list` dulu.")
    return devices


def auto_devices():
    found = []
    for path in list_devices():
        try:
            dev = InputDevice(path)
        except OSError:
            continue
        if any(part in dev.name.lower() for part in SKIP_NAME_PARTS):
            continue  # hindari loop umpan balik dari device virtual ydotool
        caps = dev.capabilities()
        keys = set(caps.get(ecodes.EV_KEY, []))
        rel = set(caps.get(ecodes.EV_REL, []))
        # Touchpad murni (EV_ABS tanpa EV_REL) tidak diambil default; bisa dipilih manual.
        if ecodes.EV_ABS in caps and ecodes.EV_REL not in caps:
            continue
        is_keyboard = any(k in keys for k in
                          (ecodes.KEY_A, ecodes.KEY_Z, ecodes.KEY_ENTER, ecodes.KEY_SPACE))
        is_mouse = any(k in keys for k in MOUSE_BUTTONS) or (
            ecodes.REL_X in rel and ecodes.REL_Y in rel)
        if is_keyboard or is_mouse:
            found.append(path)
    return found


def cmd_list(_args):
    print("PATH                 NAME                                 KEYS  REL")
    for path in list_devices():
        try:
            dev = InputDevice(path)
            caps = dev.capabilities()
            keys = len(caps.get(ecodes.EV_KEY, []))
            rel = len(caps.get(ecodes.EV_REL, []))
            print(f"{path:<20} {dev.name[:35]:<35} {keys:>5} {rel:>4}")
        except OSError:
            continue


def cmd_record(args):
    paths = args.device or auto_devices()
    devices = open_devices(paths)
    for dev in devices:
        print(f"merekam: {dev.path}  {dev.name}", file=sys.stderr)

    selector = selectors.DefaultSelector()
    for dev in devices:
        selector.register(dev, selectors.EVENT_READ)

    if args.countdown:
        print(f"mulai dalam {args.countdown} detik ...", file=sys.stderr)
        time.sleep(args.countdown)

    device_names = [dev.name for dev in devices]
    events = []
    pending_move = None
    last_ts = None
    deadline = time.monotonic() + args.duration if args.duration else None
    print("Merekam. Tekan Ctrl+C atau --stop-key untuk berhenti.", file=sys.stderr)

    def flush_move():
        nonlocal pending_move
        if pending_move is not None:
            events.append(pending_move)
            pending_move = None

    try:
        while True:
            if deadline and time.monotonic() >= deadline:
                break
            timeout = max(0, deadline - time.monotonic()) if deadline else 0.2
            for key, _ in selector.select(timeout):
                dev = key.fileobj
                for ev in dev.read():
                    etype, code, value = ev.type, ev.code, ev.value
                    if args.stop_key and etype == ecodes.EV_KEY and value == 1:
                        if ev_name(etype, code) == args.stop_key:
                            flush_move()
                            raise KeyboardInterrupt
                    now = time.monotonic()
                    dt = int((now - last_ts) * 1000) if last_ts is not None else 0
                    last_ts = now

                    # Gabungkan deretan REL_X/REL_Y jadi satu mousemove agar replay tidak lambat.
                    if etype == ecodes.EV_REL and code in (ecodes.REL_X, ecodes.REL_Y):
                        if pending_move is None:
                            pending_move = {"dt": dt, "kind": "move", "dx": 0, "dy": 0}
                        if code == ecodes.REL_X:
                            pending_move["dx"] += value
                        else:
                            pending_move["dy"] += value
                        continue

                    flush_move()

                    if etype == ecodes.EV_KEY and value in (0, 1):
                        if code in MOUSE_BUTTONS:
                            events.append({
                                "dt": dt, "kind": "mouse",
                                "button": MOUSE_BUTTONS[code], "down": bool(value),
                            })
                        else:
                            events.append({
                                "dt": dt, "kind": "key",
                                "code": code, "down": bool(value),
                            })
                    elif etype == ecodes.EV_REL and code == ecodes.REL_WHEEL and value:
                        events.append({
                            "dt": dt, "kind": "wheel",
                            "dir": 1 if value > 0 else -1, "steps": abs(value),
                        })
    except KeyboardInterrupt:
        pass
    finally:
        flush_move()
        selector.close()
        for dev in devices:
            dev.close()

    payload = {
        "version": 1,
        "created": datetime.now(timezone.utc).isoformat(),
        "devices": [{"path": p, "name": n} for p, n in zip(paths, device_names)],
        "events": events,
    }
    out = Path(args.output)
    out.write_text(json.dumps(payload, indent=1) + "\n")
    kinds = {}
    for event in events:
        kinds[event["kind"]] = kinds.get(event["kind"], 0) + 1
    print(f"Tersimpan {len(events)} event ke {out} ({kinds})", file=sys.stderr)


def ydotool_socket():
    runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return Path(runtime) / ".ydotool_socket"


def cmd_replay(args):
    if not ydotool_socket().exists():
        sys.exit("ydotoold belum jalan. Jalankan: ydotoold &  (socket: "
                 f"{ydotool_socket()})")
    data = json.loads(Path(args.file).read_text())
    events = data.get("events", [])
    if not events:
        sys.exit("File rekaman kosong.")

    if args.lead:
        print(f"Fokuskan jendela target. Mulai dalam {args.lead} detik ...",
              file=sys.stderr)
        time.sleep(args.lead)

    skipped = 0
    for event in events:
        if event["dt"]:
            time.sleep(max(0, event["dt"] * args.speed / 1000))
        kind = event["kind"]
        if kind == "key":
            value = 1 if event["down"] else 0
            subprocess.run(["ydotool", "key", f'{event["code"]}:{value}'], check=True)
        elif kind == "mouse":
            mask = 0x40 if event["down"] else 0x80
            subprocess.run(["ydotool", "click", hex(mask | event["button"])], check=True)
        elif kind == "move":
            if event["dx"] or event["dy"]:
                subprocess.run(["ydotool", "mousemove", "--",
                                str(event["dx"]), str(event["dy"])], check=True)
        elif kind == "wheel":
            button = "4" if event["dir"] > 0 else "5"
            for _ in range(event["steps"]):
                subprocess.run(["ydotool", "click", button], check=True)
        else:
            skipped += 1
    if skipped:
        print(f"{skipped} event tidak dikenal dilewati.", file=sys.stderr)
    print(f"Selesai memutar {len(events)} event.", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="tampilkan device input yang tersedia").set_defaults(func=cmd_list)

    rec = sub.add_parser("record", help="rekam event keyboard/mouse")
    rec.add_argument("-o", "--output", default="input-rec.json", help="file JSON output")
    rec.add_argument("-d", "--device", action="append", default=[],
                     help="path /dev/input/eventX, bisa diulang (default: semua device non-virtual)")
    rec.add_argument("--duration", type=float, help="durasi rekam dalam detik")
    rec.add_argument("--countdown", type=float, default=2, help="tunda sebelum rekam (default 2)")
    rec.add_argument("--stop-key", help="nama keycode, mis. KEY_ESC, yang menghentikan rekaman")
    rec.set_defaults(func=cmd_record)

    play = sub.add_parser("replay", help="putar ulang rekaman via ydotool")
    play.add_argument("file", help="file JSON hasil record")
    play.add_argument("--lead", type=float, default=2, help="tunda sebelum replay (default 2)")
    play.add_argument("--speed", type=float, default=1.0,
                      help="pengali jeda; 0.5 = dua kali lebih cepat")
    play.set_defaults(func=cmd_replay)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
