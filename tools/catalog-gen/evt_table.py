#!/usr/bin/env python3
"""Parse the tutorial zone event table into qeon/catalog/tutorial-events.json.

The recorded server keeps the tutorial's event table in
Event/Dungeon/Tutoral.evt (extracted copy under qeon/work/evt-raw). The table
is a list of records; each record is one trigger name and the actions the
server runs when that trigger fires. The recorded zone script
(script/zone/tutorial_map.gm) raises the triggers by name
(DoUserEventTrigger(hZone, "TIP_CONRTOL2")) and the table resolves each one:

    TIP_CONRTOL2            -> TIP_Tutorial001      (show the tip)
    CL_Tu_M1_Irise          -> On_Scene04, Key_...  (scene, object switches)
    WarpTown                -> event_GameStartPoint_Change Chico_Beach03

Record layout (little endian, read from the file):

    u8   0x00 | 0x01        record kind
    u32  id
    u32  id
    u16  name length        the name without its terminating NUL
    ...  name bytes
    ...  payload            the action list, each action a NUL terminated name

Action names are typed by their shape, because the payload repeats the same
name shapes the zone script uses: a tip id (TIP_Tutorial*), an object key
(Key_*, plus the On_/Off_ prefixed variants), a zone script handler
(On_Scene*, ON_SCENE*), a spawn row (NPC_*, MON_*), an item (cu_*), a text id
(@...@), a start point change and the trigger names themselves.

Usage:
    python3 -B qeon/tools/evt_table.py [--evt PATH] [--out PATH] [--check]
"""
from __future__ import annotations

import argparse
import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "data"
DEFAULT_EVT = Path(__file__).resolve().parents[2] / "qeon" / "work" / "evt-raw" / "event" / "dungeon" / "tutoral.evt"
DEFAULT_OUT = ROOT / "catalog" / "tutorial-events.json"

# A printable, NUL terminated run inside a record payload.
NAME_RUN = re.compile(rb"[\x20-\x7e]{2,60}\x00")

TIP_ID = re.compile(r"^TIP_Tutorial\d+$")
OBJECT_KEY = re.compile(r"^(?:Key|On|Off)_[A-Za-z0-9_]+$")
HANDLER = re.compile(r"^(?:ON_SCENE|On_Scene)[A-Za-z0-9_]*$")
SPAWN_ROW = re.compile(r"^(?:NPC|MON)_[A-Za-z0-9_]+$")
ITEM_ID = re.compile(r"^cu_[A-Za-z0-9_]+$")
TEXT_ID = re.compile(r"^@[A-Za-z0-9_]+@$")
TRIGGER = re.compile(
    r"^(?:TIP_[A-Z0-9_]+|MSG_[A-Z0-9_]+|ON_[A-Z0-9_]+|TUTORIAL_MSG_[A-Z0-9_]+"
    r"|CL_[A-Za-z0-9_]+|Mon_[A-Za-z0-9_]*_Dead)$")
START_POINT = "event_GameStartPoint_Change"


def parse_records(data: bytes) -> list[dict]:
    """Return the records of the event table in file order."""
    records: list[dict] = []
    index = 0
    while index + 11 <= len(data):
        if data[index] not in (0x00, 0x01):
            index += 1
            continue
        kind = data[index]
        first, second = struct.unpack_from("<II", data, index + 1)
        length = struct.unpack_from("<H", data, index + 9)[0]
        if not 2 <= length <= 64 or index + 11 + length > len(data):
            index += 1
            continue
        raw = data[index + 11:index + 11 + length]
        if raw.endswith(b"\x00"):
            raw = raw[:-1]
        if not raw or not all(32 <= byte < 127 for byte in raw):
            index += 1
            continue
        records.append({"offset": hex(index), "kind": kind, "id": first,
                        "id2": second, "name": raw.decode(), "body": index + 11 + length})
        index = index + 11 + length
    return records


def typed_actions(names: list[str], record_name: str) -> list[dict]:
    """Type the action names of one record."""
    actions: list[dict] = []
    index = 0
    while index < len(names):
        name = names[index]
        if name == START_POINT and index + 1 < len(names):
            actions.append({"type": "startpoint", "action": name, "value": names[index + 1]})
            index += 2
            continue
        if TIP_ID.match(name):
            actions.append({"type": "tip", "id": name})
        elif HANDLER.match(name):
            actions.append({"type": "handler", "name": name})
        elif OBJECT_KEY.match(name):
            # "Off_Eff_..." is a trigger that switches its object off; a plain
            # "Key_..." switches the object on.
            on = not (record_name.startswith("Off_") or name.startswith("Off_"))
            actions.append({"type": "object", "key": name, "on": on})
        elif SPAWN_ROW.match(name):
            actions.append({"type": "spawn", "row": name})
        elif ITEM_ID.match(name):
            actions.append({"type": "item", "id": name})
        elif TEXT_ID.match(name):
            actions.append({"type": "text", "id": name})
        elif TRIGGER.match(name):
            actions.append({"type": "trigger", "name": name})
        else:
            actions.append({"type": "unknown", "value": name})
        index += 1
    return actions


def parent_name(name: str) -> str | None:
    """The trigger a "-0"/"_1" suffixed record belongs to."""
    match = re.match(r"^(.*?)[-_]\d+$", name)
    if not match:
        return None
    return match.group(1)


def build_table(evt_path: Path) -> dict:
    data = evt_path.read_bytes()
    records = parse_records(data)
    table: dict[str, dict] = {}
    for position, record in enumerate(records):
        if position + 1 < len(records):
            end = int(records[position + 1]["offset"], 16)
        else:
            end = len(data)
        names = [match.group(0)[:-1].decode() for match in NAME_RUN.finditer(data[record["body"]:end])]
        table[record["name"]] = {
            "offset": record["offset"],
            "kind": record["kind"],
            "actions": typed_actions(names, record["name"]),
        }
    tips: dict[str, dict] = {}
    handlers: dict[str, str] = {}
    triggers: dict[str, dict] = {}
    events: dict[str, dict] = {}
    for name, record in table.items():
        for action in record["actions"]:
            if action["type"] == "tip":
                tips.setdefault(name, {"tip": action["id"], "offset": record["offset"]})
            elif action["type"] == "handler":
                handlers[name] = action["name"]
            elif action["type"] == "trigger":
                triggers.setdefault(name, {"action": action["name"], "offset": record["offset"]})
            elif action["type"] == "startpoint":
                events[name] = {"action": action["action"], "value": action["value"],
                                "offset": record["offset"],
                                "note": ("End of the tutorial: the start point moves to "
                                         "Chico_Beach03 (zone row 4). The KR sibling "
                                         "WarpTown_01 -> T_Chino is not part of this client.")}
    return {
        "source": {
            "table": "Event/Dungeon/Tutoral.evt",
            "extracted": "qeon/work/evt-raw/event/dungeon/tutoral.evt",
            "records": len(table),
            "note": ("Zone event table of tutorial_map. The recorded zone script raises the "
                     "triggers by name (DoUserEventTrigger(hZone, \"TIP_CONRTOL2\")) and the "
                     "table resolves each one to client-facing actions. The tip ids live in "
                     "data/tip_list.xtb rows 129..151 (TIP_Tutorial001..023, no 020/022) and "
                     "the tip images in localize/indonesia/tips/tutorialtips_001..019.dds."),
        },
        "tips": tips,
        "handlers": handlers,
        "triggers": triggers,
        "events": events,
        "records": table,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evt", type=Path, default=DEFAULT_EVT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true",
                        help="fail when the catalog differs from the parsed table")
    args = parser.parse_args(argv)
    table = build_table(args.evt)
    text = json.dumps(table, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if args.check:
        current = args.out.read_text() if args.out.exists() else ""
        if current != text:
            print(f"{args.out} differs from the parsed event table")
            return 1
        print(f"{args.out} matches the parsed event table")
        return 0
    args.out.write_text(text)
    print(f"wrote {args.out} ({len(table['records'])} records, {len(table['tips'])} tips)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
