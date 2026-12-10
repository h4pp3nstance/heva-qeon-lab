#!/usr/bin/env python3
"""Build a per-zone spawn catalog (NPC/MOB + DEVICE Info + REGEN Point) from a MIF.

The original server read these sections and pushed them to the client, so the
lab needs the same list to re-create a zone after a [Potal] warp: the client
destroys the previous zone's objects on a map load, which is why a warp must
carry the destination's NPCs, enemies and devices again.

Sections read (the record order below is what the committed
qeon/catalog/pirke-npcs.json already encodes, verified at runtime):

  [NPC/MOB]     key; seq; row; NAME; x; z; unused; height; heading; ...
  [DEVICE Info] key; seq; row; NAME; kind; ?; ?; ?; heading; x; y; z; ...
  [REGEN Point] key; pool; No-Name; x; y; z; radius; count; ?; ?
                { row; NAME; ?; ?; ?;  ... }   (one entry per enemy spawn)

Enemies are NOT in [NPC/MOB]: the static list holds quest NPCs, gather nodes
and boxes, while the roaming monsters live in [REGEN Point] pools (Avalon:
Draco/Priest/DarkGuardian, Marimo: Dodo/Marimi). Each pool entry spawns at the
pool position; the pool radius is recorded for future scatter work.

`row` is the heva_NPC row for NPC/MOB and REGEN entries, and the client object
row for DEVICE Info entries. Object rows are resolved by NAME_ID against
qeon/catalog/list-object-rows.json (dumped from data/list_object.xtb by
qeon/tools/object_rows.ts): the zone MIFs were authored against an older object
list, so e.g. ah_gaul_north's gate row 813 is BG_BRIDGE2 in this build while
BG_gate_ff_01 is row 818. `mifRow` keeps the original number.

DEVICE Info rows get a `worldId` (base + seq) so the lab can spawn them
deterministically; the 0x3f body carries that id.

Usage:
  mif_spawns.py --mif <zone.mif> --zone <name> --zone-row <n> --out <catalog.json>
  mif_spawns.py --mif <zone.mif> --check <catalog.json>   # npcs parity
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

NPC_TABLE = "data/heva_NPC.xTB"
NPC_INTERPRETATION = (
    "Field order x, z, ? , height, heading taken from the MIF line; the third "
    "field is not used by the lab yet. Template index is the heva_NPC row."
)
DEVICE_INTERPRETATION = (
    "Field order heading, x, height, z taken from the MIF [DEVICE Info] line. "
    "row is the client object row (data/list_object.xtb) the 0x3f spawn "
    "resolves, matched by NAME_ID (mifRow keeps the MIF number). worldId is the "
    "lab id (base+seq) written into the spawn body."
)
REGEN_INTERPRETATION = (
    "Enemy pool: each sub-entry is one spawn placed at the pool position "
    "(x, height, z). radius is the pool's MIF radius; extra holds the two "
    "trailing numbers that are not interpreted yet (rate/respawn candidates)."
)
OBJECT_ROWS_DEFAULT = Path(__file__).resolve().parents[2] / "data" / "catalog" / "list-object-rows.json"


def load_object_rows(path: Path | None) -> dict[str, dict]:
    """NAME_ID (lowercased) -> object row, first match wins (lowest row)."""
    if path is None or not path.is_file():
        return {}
    by_name: dict[str, dict] = {}
    for row in json.loads(path.read_text()).get("rows", []):
        name = (row.get("name") or "").strip().lower()
        if name and name not in by_name:
            by_name[name] = row
    return by_name


def read_sections(path: Path) -> dict[str, list[str]]:
    """Map section name -> its raw record lines (headers and braces removed)."""
    sections: dict[str, list[str]] = {}
    name = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1]
            sections[name] = []
            continue
        if name is None or not line or line in ("{", "}"):
            continue
        sections[name].append(line)
    return sections


def record_fields(record: str) -> list[str]:
    return [part.strip() for part in record.split(";")]


def numeric_fields(record: str, count: int, indexes: tuple[int, ...]) -> list[str] | None:
    """Fields of a real record, or None for MIF trailer/marker lines.

    The sections interleave device/NPC records with per-object trailer blocks
    (`{ -1; -1; ... }`) and bare marker lines like `13;`, so records are
    accepted only when they carry the full field count and integers where the
    seq/row fields must be.
    """
    fields = record_fields(record)
    if len(fields) < count:
        return None
    for index in indexes:
        try:
            int(fields[index])
        except ValueError:
            return None
    return fields


def parse_npcs(path: Path) -> list[dict]:
    npcs = []
    for record in read_sections(path).get("NPC/MOB", []):
        fields = numeric_fields(record, 9, (1, 2))
        if fields is None:
            continue
        npcs.append({
            "seq": int(fields[1]),
            "templateIndex": int(fields[2]),
            "name": fields[3],
            "key": fields[0],
            "x": float(fields[4]),
            "z": float(fields[5]),
            "unusedField": float(fields[6]),
            "height": float(fields[7]),
            "headingDegrees": float(fields[8]),
        })
    return npcs


def parse_devices(path: Path, id_base: int, object_rows: dict[str, dict] | None = None) -> list[dict]:
    object_rows = object_rows or {}
    devices = []
    for record in read_sections(path).get("DEVICE Info", []):
        fields = numeric_fields(record, 12, (1, 2, 4))
        if fields is None:
            continue
        mif_row = int(fields[2])
        resolved = object_rows.get(fields[3].strip().lower())
        devices.append({
            "seq": int(fields[1]),
            "row": resolved["row"] if resolved else mif_row,
            "mifRow": mif_row,
            "name": fields[3],
            "key": fields[0],
            "kind": int(fields[4]),
            "headingDegrees": float(fields[8]),
            "x": float(fields[9]),
            "y": float(fields[10]),
            "z": float(fields[11]),
            "worldId": id_base + int(fields[1]),
            "clientComment": resolved.get("comment") if resolved else None,
            "actionType": resolved.get("actionType") if resolved else None,
            "jumpPower": resolved.get("jumpPower") if resolved else None,
            "collisionMesh": resolved.get("collisionMesh") if resolved else None,
        })
    return devices


def parse_regen(path: Path) -> list[dict]:
    """[REGEN Point] pools -> one record per enemy spawn (see module docstring)."""
    mobs: list[dict] = []
    pool = None
    in_block = False
    in_section = False
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            if line == "[REGEN Point]":
                in_section = True
                continue
            if in_section:
                break
        if not in_section or not line:
            continue
        if line == "{":
            # The section's own brace arrives before any pool header; each pool
            # then opens its own sub-block with the spawn entries.
            in_block = pool is not None
            continue
        if line == "}":
            in_block = False
            continue
        fields = record_fields(line)
        if not in_block:
            if fields[0] == "None_Key" and len(fields) >= 7:
                pool = {
                    "index": int(fields[1]),
                    "x": float(fields[3]),
                    "height": float(fields[4]),
                    "z": float(fields[5]),
                    "radius": float(fields[6]) if fields[6] else 0.0,
                    "count": int(fields[7]) if len(fields) > 7 and fields[7] else None,
                }
            continue
        if pool is None or len(fields) < 2:
            continue
        try:
            row = int(fields[0])
        except ValueError:
            continue
        mobs.append({
            "seq": len(mobs),
            "pool": pool["index"],
            "poolIndex": sum(1 for mob in mobs if mob["pool"] == pool["index"]),
            "row": row,
            "name": fields[1],
            "x": pool["x"],
            "z": pool["z"],
            "height": pool["height"],
            "radius": pool["radius"],
            "extra": [int(value) for value in fields[2:5] if value.strip().isdigit()],
        })
    return mobs


def build(mif: Path, zone: str, zone_row: int, id_base: int,
          object_rows: dict[str, dict] | None = None) -> dict:
    return {
        "source": {
            "mif": str(mif).split("extracted/core/")[-1],
            "mifSha256": hashlib.sha256(mif.read_bytes()).hexdigest(),
            "zone": zone,
            "zoneRow": zone_row,
            "table": NPC_TABLE,
            "objectRows": "qeon/catalog/list-object-rows.json",
            "npcInterpretation": NPC_INTERPRETATION,
            "deviceInterpretation": DEVICE_INTERPRETATION,
            "regenInterpretation": REGEN_INTERPRETATION,
        },
        "npcs": parse_npcs(mif),
        "mobs": parse_regen(mif),
        "devices": parse_devices(mif, id_base, object_rows),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mif", type=Path, required=True)
    parser.add_argument("--zone")
    parser.add_argument("--zone-row", type=int)
    parser.add_argument("--device-id-base", type=int, default=101)
    parser.add_argument("--object-rows", type=Path, default=OBJECT_ROWS_DEFAULT,
                        help="list_object.xtb dump used to resolve device rows by name")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", type=Path,
                        help="Compare the regenerated npcs with a committed catalog.")
    args = parser.parse_args()
    if not args.mif.is_file():
        parser.error(f"no such MIF: {args.mif}")
    if args.check is not None:
        committed = json.loads(args.check.read_text())
        regenerated = parse_npcs(args.mif)
        if committed.get("npcs") == regenerated:
            print(f"npcs parity OK: {args.check} ({len(regenerated)} entries)")
            return 0
        print(f"npcs parity FAILED for {args.check}")
        return 1
    if not (args.zone and args.zone_row is not None and args.out):
        parser.error("--zone, --zone-row and --out are required to build a catalog")
    catalog = build(args.mif, args.zone, args.zone_row, args.device_id_base,
                    load_object_rows(args.object_rows))
    args.out.write_text(json.dumps(catalog, indent=2) + "\n")
    print(f"{args.out}: {len(catalog['npcs'])} npcs, {len(catalog['mobs'])} mobs, "
          f"{len(catalog['devices'])} devices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
