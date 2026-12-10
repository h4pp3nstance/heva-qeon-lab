#!/usr/bin/env python3
"""Query the offline Qeon item catalogs (no client, no ``.xtb`` access).

Two shipped sources are read, both under ``qeon/catalog/``:

* ``item-catalog.json`` — the live table dump of run ``item-catalog-01``
  (``{c, id, cash}`` per type); ``cash`` is the client's own container flag,
  the row byte ``+0x16`` read by ``tagBaseItem::IsCashItem 0x4f7546``.
* ``cash-shop-catalog.json`` — the 471 ``cash_store_id.xtb`` rows mapped to
  those identities (type/content/price), used to annotate/merge store items.

Examples:

    # case-insensitive name search
    python3 qeon/tools/catalog_query.py --name potion --limit 10

    # one exact identity: (4, 131) bg_ShabbyBag is Umum (bag)
    python3 qeon/tools/catalog_query.py --type 4 --content 131

    # only Spesial (cash container) rows
    python3 qeon/tools/catalog_query.py --cash-only --limit 5

    # one type, only the bag rows
    python3 qeon/tools/catalog_query.py --type 4 --container bag --limit 5

    # per-type item/cash/bag counts + totals (filters apply when given)
    python3 qeon/tools/catalog_query.py --stats
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server" / "hevalab"))
from labserver.common.item_container import BAG, CASH  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "data"
CATALOG_PATH = ROOT / "catalog" / "item-catalog.json"
STORE_CATALOG_PATH = ROOT / "catalog" / "cash-shop-catalog.json"


def load_catalog(path: Path) -> dict[tuple[int, int], dict]:
    """Named live rows keyed by ``(type, content)``; unnamed rows are skipped."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows: dict[tuple[int, int], dict] = {}
    for key, entries in (data.get("types") or {}).items():
        item_type = int(key)
        for entry in entries:
            name = (entry.get("id") or "").strip()
            if not name:
                continue
            content = int(entry["c"])
            rows[(item_type, content)] = {"type": item_type, "content": content,
                                          "name": name, "cash": bool(entry.get("cash")),
                                          "store_rows": [], "price": None}
    return rows


def attach_store(rows: dict[tuple[int, int], dict], path: Path) -> int:
    """Annotate/merge the qash store rows; returns the number of store rows read."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    store_rows = data.get("rows") if isinstance(data, dict) else data
    count = 0
    for row in store_rows or []:
        count += 1
        item_type, content = row.get("type"), row.get("content")
        if item_type is None or content is None:
            continue
        key = (int(item_type), int(content))
        entry = rows.get(key)
        if entry is None:
            entry = {"type": key[0], "content": key[1],
                     "name": (row.get("id") or "").strip().upper(),
                     "cash": bool(row.get("cash", 1)), "store_rows": [], "price": None}
            rows[key] = entry
        entry["store_rows"].append(row.get("row"))
        entry["price"] = row.get("price")
    return count


def filter_rows(rows: list[dict], args: argparse.Namespace) -> list[dict]:
    selected = rows
    if args.item_type is not None:
        selected = [row for row in selected if row["type"] == args.item_type]
    if args.content is not None:
        selected = [row for row in selected if row["content"] == args.content]
    if args.name:
        needle = args.name.upper()
        selected = [row for row in selected if needle in row["name"].upper()]
    container = CASH if args.cash_only else args.container
    if container:
        selected = [row for row in selected if (CASH if row["cash"] else BAG) == container]
    return selected


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Rules: live catalog flag -> costume -> itemetc type -> quest block -> "
               "equipment -> store -> CASH_ prefix -> bag (see item_container.py).")
    parser.add_argument("--name", help="case-insensitive substring match on the item name")
    parser.add_argument("--type", type=int, dest="item_type", metavar="N",
                        help="item category (0..5)")
    parser.add_argument("--content", type=int, metavar="M",
                        help="content index inside --type (0-based table row)")
    parser.add_argument("--cash-only", action="store_true",
                        help="only Spesial rows (container cash)")
    parser.add_argument("--container", choices=(BAG, CASH),
                        help="only rows routed to this container")
    parser.add_argument("--limit", type=int, default=25,
                        help="max table rows to print (default 25)")
    parser.add_argument("--stats", action="store_true",
                        help="print item/cash/bag counts per type plus totals")
    return parser


def print_stats(rows: list[dict], store_count: int) -> None:
    types = sorted({row["type"] for row in rows})
    header = ("type", "items", "cash", "bag")
    table = [header]
    for item_type in types:
        group = [row for row in rows if row["type"] == item_type]
        cash = sum(1 for row in group if row["cash"])
        table.append((str(item_type), str(len(group)), str(cash), str(len(group) - cash)))
    cash_total = sum(1 for row in rows if row["cash"])
    table.append(("total", str(len(rows)), str(cash_total), str(len(rows) - cash_total)))
    widths = [max(len(line[column]) for line in table) for column in range(len(header))]
    for index, line in enumerate(table):
        if index == len(table) - 1:
            print("  ".join("-" * width for width in widths))
        print("  ".join(value.ljust(widths[column]) for column, value in enumerate(line)).rstrip())
    print(f"store rows read: {store_count} (all cash; cash_store_id.xtb)")


def print_table(rows: list[dict], limit: int) -> None:
    header = ("type", "content", "container", "nama")
    table = [header]
    for row in rows[:limit]:
        table.append((str(row["type"]), str(row["content"]),
                      CASH if row["cash"] else BAG, row["name"]))
    widths = [max(len(line[column]) for line in table) for column in range(len(header))]
    for line in table:
        print("  ".join(value.ljust(widths[column]) for column, value in enumerate(line)).rstrip())
    bag_total = sum(1 for row in rows if not row["cash"])
    cash_total = len(rows) - bag_total
    print(f"showing {min(len(rows), limit)} of {len(rows)} match(es) (limit {limit}): "
          f"{bag_total} bag, {cash_total} cash")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.content is not None and args.item_type is None:
        parser.error("--content requires --type")
    if args.cash_only and args.container == BAG:
        parser.error("--cash-only conflicts with --container bag")
    try:
        rows = load_catalog(CATALOG_PATH)
        store_count = attach_store(rows, STORE_CATALOG_PATH)
    except (OSError, ValueError) as error:
        print(f"cannot read catalog: {error}", file=sys.stderr)
        return 1
    selected = filter_rows(sorted(rows.values(), key=lambda row: (row["type"], row["content"])),
                           args)
    if args.stats:
        print_stats(selected, store_count)
        return 0
    if not selected:
        print(f"no item matches (catalog: {len(rows)} named row(s), "
              f"{store_count} store row(s))")
        return 0
    print_table(selected, args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
