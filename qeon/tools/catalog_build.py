#!/usr/bin/env python3
"""Build the clean item catalog from a live dump run.

``item-catalog-raw.json`` in the run folder keeps the full evidence (raw dwords,
name offsets, per-row probe data). This tool reduces it to the small catalog
consumed by other lab tools: per type, ``{c, id, cash}`` per named row plus
counts. Rows without a resolved name are omitted from ``types`` but counted.

    python3 -B qeon/tools/catalog_build.py \
        --run qeon/artifacts/item-catalog-01 --out qeon/catalog/item-catalog.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    raw = json.loads((args.run / "item-catalog-raw.json").read_text())
    payload = {"source": raw["source"], "limitations": raw["limitations"],
               "run": str(args.run), "types": {}, "summary": {}}
    for type_key in sorted(raw["types"], key=int):
        table = raw["types"][type_key]
        named = []
        for row in table["rows"]:
            if row.get("name"):
                named.append({"c": row["i"], "id": row["name"], "cash": row["cash"]})
        cash = sum(entry["cash"] for entry in named)
        payload["types"][type_key] = named
        payload["summary"][type_key] = {
            "count": table["count"], "stride": table["stride"],
            "records": table["records"], "rows_file": table["file"],
            "rows_sha256": table["sha256"], "named": len(named),
            "cash": cash, "normal": len(named) - cash,
            "unnamed": (table["count"] or 0) - len(named)}
    payload["cash_total"] = sum(summary["cash"] for summary in payload["summary"].values())
    payload["normal_total"] = sum(summary["normal"]
                                  for summary in payload["summary"].values())
    with args.out.open("w") as handle:
        json.dump(payload, handle, indent=1)
    print(json.dumps({"out": str(args.out), "summary": payload["summary"],
                      "cash_total": payload["cash_total"],
                      "normal_total": payload["normal_total"]}, indent=2))


if __name__ == "__main__":
    main()
