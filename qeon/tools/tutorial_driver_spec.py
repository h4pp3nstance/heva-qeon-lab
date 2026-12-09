"""Build the tutorial driver spec from the recorded server zone script.

`script/zone/tutorial_map.gm` (CP949) is the Qeon *server* script for map 36:
`InitZone` disables the boxes/gates/arrows/mobs, `SetEventFunction` binds each
collision box to an `EF_*` handler, and the handlers drive the client through
`RunClientScript` (S2C 0x6c), `DoUserEventTrigger` (tip/message triggers),
`SetObjectActivate`, `LinkToDevice` and `AddTimeEventFuncion` timers. The lab
responder replays that logic from this spec (`interactive_server.py`,
`TutorialTriggers`), and `qeon/tests/test_tutorial_driver_spec.py` regenerates
the JSON from the extracted script so the spec cannot drift from the recorded
evidence.

Usage:
  python3 -B qeon/tools/tutorial_driver_spec.py [--script PATH] --out qeon/catalog/tutorial-driver.json
  python3 -B qeon/tools/tutorial_driver_spec.py --check qeon/catalog/tutorial-driver.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME_SCRIPT = "script/zone/tutorial_map.gm"
DEFAULT_SCRIPT = ROOT / "extracted" / "core" / "script" / "zone" / "tutorial_map.gm"
MAP_ID = 36

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_FUNCTION = re.compile(r"^global\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*function", re.M)
# One call per statement; the .gm keeps a single call per line.
_CALL = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(([^;]*)\)\s*;", re.S)
_STRING = re.compile(r'"([^"]*)"')
_NUMBER = re.compile(r"-?\d+")


class SpecError(RuntimeError):
    """The script does not look like the recorded tutorial zone script."""


def read_script(path: Path) -> str:
    data = path.read_bytes()
    for encoding in ("utf-8", "cp949"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def strip_comments(text: str) -> str:
    # The script only comments out whole calls with `//`, and string literals
    # never contain `//` or `/*`, so a plain line/block strip is enough.
    text = _BLOCK_COMMENT.sub("", text)
    return "\n".join(line.split("//")[0] for line in text.splitlines())


def iter_functions(text: str) -> dict[str, str]:
    """Name -> body for every `global NAME = function(...) { ... };`."""
    bodies: dict[str, str] = {}
    for match in _FUNCTION.finditer(text):
        name = match.group(1)
        start = text.find("{", match.end())
        if start < 0:
            continue
        depth = 0
        for index in range(start, len(text)):
            char = text[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    bodies[name] = text[start + 1:index]
                    break
        else:
            raise SpecError(f"unterminated function body: {name}")
    if not bodies:
        raise SpecError("no global functions found")
    return bodies


def parse_actions(body: str) -> list[dict]:
    """Translate one function body into ordered driver actions."""
    actions: list[dict] = []
    for match in _CALL.finditer(body):
        call = match.group(1)
        args = match.group(2)
        strings = _STRING.findall(args)
        numbers = _NUMBER.findall(args)
        if call == "SetObjectActivate" and len(strings) >= 1 and numbers:
            actions.append({"type": "object", "key": strings[0],
                            "on": numbers[-1] == "1"})
        elif call == "RunClientScript" and len(strings) >= 2:
            actions.append({"type": "script", "object": strings[0],
                            "name": strings[1]})
        elif call == "DoUserEventTrigger" and strings:
            actions.append({"type": "event", "trigger": strings[0]})
        elif call == "AddTimeEventFuncion" and strings:
            actions.append({"type": "timer", "timer": strings[0],
                            "seconds": int(numbers[-1]) if numbers else 0})
        elif call == "SetPause" and numbers:
            actions.append({"type": "pause", "level": int(numbers[-1])})
        elif call == "LinkToDevice" and len(strings) >= 2:
            actions.append({"type": "link", "device": strings[0],
                            "target": strings[1]})
    return actions


def build(script_path: Path) -> dict:
    text = strip_comments(read_script(script_path))
    functions = iter_functions(text)
    if "InitZone" not in functions or "EF_TIP_SKIP" not in functions:
        raise SpecError(f"{script_path} is not the recorded tutorial_map.gm")

    bindings: dict[str, str] = {}
    links: list[dict] = []
    init_objects: list[dict] = []
    for match in _CALL.finditer(functions["InitZone"]):
        call = match.group(1)
        strings = _STRING.findall(match.group(2))
        if call == "SetEventFunction" and len(strings) >= 2:
            bindings[strings[0]] = strings[1]
        elif call == "LinkToDevice" and len(strings) >= 2:
            links.append({"device": strings[0], "target": strings[1]})
        elif call == "SetObjectActivate" and strings and _NUMBER.findall(match.group(2)):
            init_objects.append({"key": strings[0],
                                 "on": _NUMBER.findall(match.group(2))[-1] == "1"})

    handlers = {name: parse_actions(body) for name, body in functions.items()
                if name != "InitZone"}

    missing = sorted(set(bindings.values()) - set(handlers))
    if missing:
        raise SpecError(f"bindings without handlers: {missing}")
    timers = sorted({action["timer"] for actions in handlers.values()
                     for action in actions if action["type"] == "timer"})
    unknown_timers = sorted(set(timers) - set(handlers))
    if unknown_timers:
        raise SpecError(f"timer actions without functions: {unknown_timers}")

    return {
        "source": {
            "script": GAME_SCRIPT,
            "sha256": hashlib.sha256(script_path.read_bytes()).hexdigest(),
            "mapId": MAP_ID,
        },
        "bindings": bindings,
        "links": links,
        "initOff": sorted(entry["key"] for entry in init_objects if not entry["on"]),
        "initOn": sorted(entry["key"] for entry in init_objects if entry["on"]),
        "handlers": handlers,
        "timers": timers,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--script", type=Path, default=DEFAULT_SCRIPT)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", type=Path,
                        help="Compare the regenerated spec with a committed catalog.")
    args = parser.parse_args(argv)
    if not args.script.is_file():
        parser.error(f"no such script: {args.script}")
    spec = build(args.script)
    if args.check is not None:
        committed = json.loads(args.check.read_text())
        if committed == spec:
            print(f"spec parity OK: {args.check} "
                  f"({len(spec['bindings'])} bindings, {len(spec['handlers'])} handlers)")
            return 0
        print(f"spec parity FAILED for {args.check}")
        return 1
    if args.out is None:
        parser.error("either --out or --check is required")
    args.out.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n")
    print(f"{args.out}: {len(spec['bindings'])} bindings, {len(spec['initOff'])} init-off, "
          f"{len(spec['handlers'])} handlers, {len(spec['links'])} device links")
    return 0


if __name__ == "__main__":
    sys.exit(main())
