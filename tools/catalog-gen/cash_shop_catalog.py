#!/usr/bin/env python3
"""Map every cash_store_id.xtb row onto the dumped live item catalog.

The catalog (type, content, cash flag, resolved name) comes from the live
client dump ``item-catalog-raw.json`` in a probe run folder; the shop rows come
from the extracted ``cash_store_id.xtb``. Matching is by item name,
case-insensitive, because the live table stores names upper-cased
("CU_HPPOTION_SMALL") while the shop table stores them as authored
("cu_HPPotion_Small"). Usage:

    python3 -B qeon/tools/cash_shop_catalog.py \
        --run qeon/artifacts/item-catalog-01 \
        --out data/catalog/cash-shop-catalog.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server" / "hevalab"))
from interactive_server import read_xtb

STORE_TABLE = "qeon/work/tables/data/cash_store_id.xtb"  # pre-var extracted-tables input
NAME_COLUMN = "아이템 ID"
PRICE_COLUMN = "가격"
ICON_COLUMN = "아이콘"


def load_catalog(run: Path) -> tuple[dict, dict]:
    raw = json.loads((run / "item-catalog-raw.json").read_text())
    by_name = {}
    for type_key, table in raw["types"].items():
        for row in table["rows"]:
            name = row.get("name")
            if not name:
                continue
            key = name.casefold()
            candidate = {"type": int(type_key), "content": row["i"],
                         "name": name, "cash": row["cash"]}
            current = by_name.get(key)
            if current is None:
                by_name[key] = candidate
            elif not isinstance(current, list):
                if (current["type"], current["content"]) != (candidate["type"], candidate["content"]):
                    by_name[key] = [current, candidate]
            elif candidate not in current:
                current.append(candidate)
    return raw, by_name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True,
                        help="probe run folder holding item-catalog-raw.json")
    parser.add_argument("--store", type=Path, default=Path(STORE_TABLE))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    raw, by_name = load_catalog(args.run)
    store = read_xtb(args.store)
    columns = store["columns"]
    name_index = columns.index(NAME_COLUMN) if NAME_COLUMN in columns else 2
    price_index = columns.index(PRICE_COLUMN) if PRICE_COLUMN in columns else 7
    icon_index = columns.index(ICON_COLUMN) if ICON_COLUMN in columns else 1

    rows = []
    summary = {"store_rows": 0, "matched": 0, "missing": 0, "ambiguous": 0,
               "cash": 0, "normal": 0, "store": str(args.store),
               "catalog_run": str(args.run),
               "catalog_source": raw["source"],
               "matching": "item name, case-insensitive; duplicate names listed"}
    for index, store_row in enumerate(store["rows"]):
        name = store_row[name_index]
        if not name:
            continue
        summary["store_rows"] += 1
        price = store_row[price_index] or ""
        entry = {"row": index, "id": name, "price": int(price) if price.isdigit() else None,
                 "cash": None, "type": None, "content": None,
                 "catalog_name": None, "icon": store_row[icon_index]}
        candidate = by_name.get(name.casefold())
        if isinstance(candidate, list):
            summary["ambiguous"] += 1
            entry["candidates"] = candidate
        elif candidate is not None:
            entry.update(cash=candidate["cash"], type=candidate["type"],
                         content=candidate["content"], catalog_name=candidate["name"])
            summary["matched"] += 1
            summary["cash" if candidate["cash"] else "normal"] += 1
        else:
            summary["missing"] += 1
            summary["missing_rows"] = summary.get("missing_rows", []) + [index]
        rows.append(entry)

    payload = {"summary": summary, "rows": rows}
    with args.out.open("w") as handle:
        json.dump(payload, handle, indent=1)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
