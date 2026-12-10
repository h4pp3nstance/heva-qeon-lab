#!/usr/bin/env python3
"""Build the full [Potal] gate catalog from client data (xtb + MIFs).

The Qeon client never sends a portal request: the original server watched
position reports and answered a gate crossing with a fresh zone entry. Which
gates exist, where they stand and where they lead is client data, in two
places:

  data/heva_zone_new.xtb   zone row = wire mapId; column 3 (model file) and
                           column 39 (MIF file path) name the zone's MIF.
  <zone>.mif [Potal]       type-0 records are gates:
                           idx; NAME; 0; x; height; z; destZoneRow;
                           destMarker; destX; destY; destZ; ...

The lab previously hand-transcribed the gates of four zones. This tool reads
every zone MIF instead and emits qeon/catalog/portals.json, which warps.py
loads as PORTALS_BY_MAP_ID (plus the hand-kept [DEVICE Info] cannon links,
which are not [Potal] gates). Destination coordinates come from the arrival
marker in the destination MIF when it exists (any [Potal] type), else from
the gate's own inline destination fields. A gate whose destZoneRow equals its
own row is a same-zone hop (mode "move", S2C 0x19); anything else is a zone
entry (mode "entry", fresh 0x15 bundle).

--write-zone-catalogs additionally generates, for every resolved zone that
qeon/catalog/scenes.json does not already cover, a spawn catalog
(<slug>-spawns.json via mif_spawns) and an entry in
qeon/catalog/scenes-generated.json, so every gate destination is hostable.
Zones already in scenes.json keep their hand scenes as the first match.

Usage:
  portal_catalog.py [--out portals.json] [--check portals.json]
                    [--write-zone-catalogs]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server" / "hevalab"))
import mif_spawns  # noqa: E402
from labserver.tables import read_xtb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TABLES_DEFAULT = ROOT / "data" / "tables" / "data"
TABLES_FALLBACK = ROOT / "qeon" / "work" / "tables" / "data"
MIF_ROOT_DEFAULT = ROOT / "extracted" / "core"
ZONE_TABLE = "heva_zone_new.xtb"
CATALOG_DIR = ROOT / "data" / "catalog"


def potal_records(mif: Path) -> list[list[str]]:
    """[Potal] records as stripped field lists (idx; name; type; ...)."""
    records = []
    for record in mif_spawns.read_sections(mif).get("Potal", []):
        fields = mif_spawns.record_fields(record)
        if len(fields) >= 11 and fields[2].isdigit():
            records.append(fields)
    return records


def _rounded(fields: list[str], indexes: tuple[int, int, int]) -> dict:
    return {axis: int(round(float(fields[i])))
            for axis, i in zip(("x", "y", "z"), indexes)}


def resolve_zones(rows: list[list[str]], columns: list[str],
                  mif_root: Path) -> dict[int, dict]:
    """Zone rows whose MIF exists under mif_root (d39 preferred, else d3)."""
    index = {name: i for i, name in enumerate(columns)}
    files = {str(p.relative_to(mif_root)).lower(): p
             for p in mif_root.glob("ground/**/*.mif")}
    zones: dict[int, dict] = {}
    for row_number, row in enumerate(rows):
        rel = ""
        for column in ("MIF파일 경로", "모델 파일"):
            value = row[index[column]].strip().replace("\\", "/").lower() \
                if column in index else ""
            if value:
                rel = value if value.endswith(".mif") else value + ".mif"
                break
        path = files.get(rel)
        if path is None:
            continue
        zones[row_number] = {
            "row": row_number,
            "zone": row[index["ZONE ID"]].strip(),
            "music": row[index["배경음악"]].strip(),
            "warpIds": [row[index[c]].strip()
                        for c in ("WarpID 1", "WarpID 2", "WarpID 3")
                        if c in index and row[index[c]].strip()],
            "mif": str(path.relative_to(mif_root)),
            "path": path,
        }
    return zones


def build(tables_dir: Path, mif_root: Path) -> dict:
    table_path = tables_dir / ZONE_TABLE
    if not table_path.is_file() and TABLES_FALLBACK / ZONE_TABLE != table_path:
        table_path = TABLES_FALLBACK / ZONE_TABLE
    table = read_xtb(table_path)
    zones = resolve_zones(table["rows"], table["columns"], mif_root)

    records_by_row = {row: potal_records(zone["path"])
                      for row, zone in zones.items()}
    markers_by_row = {
        row: {rec[1]: rec for rec in records if rec[1]}
        for row, records in records_by_row.items()
    }

    catalog_zones: dict[str, dict] = {}
    portals: dict[str, list[dict]] = {}
    undestined: list[dict] = []
    problems: list[str] = []
    for row in sorted(zones):
        zone = zones[row]
        records = records_by_row[row]
        spawn = next((rec for rec in records
                      if rec[2] == "2" and rec[1].upper().endswith("_S")),
                     next((rec for rec in records if rec[2] == "2"), None))
        catalog_zones[str(row)] = {
            "zone": zone["zone"],
            "music": zone["music"],
            "mif": zone["mif"],
            "spawnMarker": ({"name": spawn[1], **_rounded(spawn, (3, 4, 5))}
                            if spawn else None),
            "warpIds": zone["warpIds"],
        }
        gates = []
        for rec in records:
            if rec[2] != "0":
                continue
            try:
                dest_row = int(rec[6])
            except ValueError:
                dest_row = -1
            if dest_row <= 0:
                undestined.append({"srcRow": row, "gate": rec[1]})
                continue
            if dest_row not in zones:
                problems.append(f"row {row} gate {rec[1]!r}: dest row "
                                f"{dest_row} has no MIF")
                continue
            marker = markers_by_row[dest_row].get(rec[7])
            if marker is not None:
                dest, source = _rounded(marker, (3, 4, 5)), "marker"
            elif all(v not in ("", "0", "0.00") for v in rec[8:11]):
                dest, source = _rounded(rec, (8, 9, 10)), "inline"
            else:
                problems.append(f"row {row} gate {rec[1]!r}: marker "
                                f"{rec[7]!r} not in dest MIF and no inline dest")
                continue
            gates.append({
                "gate": rec[1],
                **_rounded(rec, (3, 4, 5)),
                "destRow": dest_row,
                "destZone": zones[dest_row]["zone"],
                "destMarker": rec[7],
                "dest": dest,
                "destSource": source,
                "mode": "entry" if dest_row != row else "move",
            })
        if gates:
            portals[str(row)] = gates
    if problems:
        raise ValueError("unresolvable gates:\n" + "\n".join(problems[:20]))

    gates = [gate for entries in portals.values() for gate in entries]
    return {
        "source": {
            "table": f"data/{ZONE_TABLE}",
            "tableSha256": hashlib.sha256(table_path.read_bytes()).hexdigest(),
            "mifRoot": "extracted/core/ground",
            "rows": len(table["rows"]),
            "zonesResolved": len(zones),
            "gates": len(gates),
            "crossZone": sum(g["mode"] == "entry" for g in gates),
            "sameZone": sum(g["mode"] == "move" for g in gates),
        },
        "zones": catalog_zones,
        "portals": portals,
        "undestined": undestined,
    }


def slug_for(row: int, zone: str, taken: set[str]) -> str:
    slug = zone.lower().replace("_", "-").strip("-") or f"zone-{row}"
    candidate, suffix = slug, 2
    while candidate in taken:
        candidate = f"{slug}-{row}" if suffix == 2 else f"{slug}-{row}-{suffix}"
        suffix += 1
    taken.add(candidate)
    return candidate


def write_zone_catalogs(catalog: dict, mif_root: Path,
                        catalog_dir: Path) -> dict:
    """Spawn catalogs + generated scenes for zones scenes.json lacks."""
    scenes_path = catalog_dir / "scenes.json"
    covered = {entry["zone"] for entry in json.loads(scenes_path.read_text()).values()}
    object_rows = mif_spawns.load_object_rows(mif_spawns.OBJECT_ROWS_DEFAULT)
    taken = set(json.loads(scenes_path.read_text()))
    generated: dict[str, dict] = {}
    written: list[str] = []
    for row_text in sorted(catalog["zones"], key=int):
        row = int(row_text)
        zone_info = catalog["zones"][row_text]
        if zone_info["zone"] in covered:
            continue
        slug = slug_for(row, zone_info["zone"], taken)
        mif = mif_root / zone_info["mif"]
        spawn_catalog = mif_spawns.build(mif, zone_info["zone"], row, 101,
                                         object_rows)
        spawn_file = f"{slug}-spawns.json"
        (catalog_dir / spawn_file).write_text(
            json.dumps(spawn_catalog, indent=1, ensure_ascii=False) + "\n")
        written.append(spawn_file)
        marker = zone_info["spawnMarker"]
        generated[slug] = {
            "mapId": row,
            "zone": zone_info["zone"],
            "music": zone_info["music"],
            "position": {**{k: marker[k] for k in ("x", "y", "z")},
                         "heading": 0} if marker else None,
            "spawnCatalog": spawn_file,
            "source": {
                "table": catalog["source"]["table"],
                "tableSha256": catalog["source"]["tableSha256"],
                "row": row,
                "mif": zone_info["mif"],
                "mifSha256": hashlib.sha256(mif.read_bytes()).hexdigest(),
                "marker": marker["name"] if marker else None,
                "markerPosition": ([marker["x"], marker["y"], marker["z"]]
                                   if marker else None),
                "interpretation": "Generated by portal_catalog.py from the "
                                  "zone MIF [Potal] spawn marker; candidate "
                                  "entry point, not proof of the original "
                                  "server spawn rule.",
            },
        }
    (catalog_dir / "scenes-generated.json").write_text(
        json.dumps(generated, indent=1, ensure_ascii=False) + "\n")
    return {"spawnCatalogs": written, "scenes": list(generated)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tables-dir", type=Path, default=TABLES_DEFAULT)
    parser.add_argument("--mif-root", type=Path, default=MIF_ROOT_DEFAULT)
    parser.add_argument("--out", type=Path, default=CATALOG_DIR / "portals.json")
    parser.add_argument("--check", type=Path,
                        help="Compare the regenerated catalog with a committed one.")
    parser.add_argument("--write-zone-catalogs", action="store_true",
                        help="Also write <slug>-spawns.json + scenes-generated.json "
                             "for zones scenes.json does not cover.")
    args = parser.parse_args()
    if not args.mif_root.is_dir():
        parser.error(f"no MIF root: {args.mif_root}")
    catalog = build(args.tables_dir, args.mif_root)
    if args.check is not None:
        committed = json.loads(args.check.read_text())
        if committed == catalog:
            print(f"portals parity OK: {args.check} "
                  f"({catalog['source']['gates']} gates, "
                  f"{catalog['source']['zonesResolved']} zones)")
            return 0
        print(f"portals parity FAIL: {args.check} differs from regenerated catalog")
        return 1
    args.out.write_text(json.dumps(catalog, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"out": str(args.out), **catalog["source"]}, indent=2))
    if args.write_zone_catalogs:
        summary = write_zone_catalogs(catalog, args.mif_root, CATALOG_DIR)
        print(f"zone catalogs: {len(summary['spawnCatalogs'])} spawn files, "
              f"{len(summary['scenes'])} generated scenes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
