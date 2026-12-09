#!/usr/bin/env python3
"""Cross-validate the dumped live item catalog against known item cases.

Reads ``item-catalog-raw.json`` from a probe run and checks the items whose
classification is already known from other evidence, then writes a small report
(and exits nonzero when any expectation fails, so the run can gate CI).

    python3 -B qeon/tools/catalog_validate.py \
        --run qeon/artifacts/item-catalog-01 \
        --report qeon/catalog/item-catalog-validation.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# (type, content, expected live name, expected cash flag, basis)
CASES = [
    (4, 1, "cu_HPPotion_Small", 0, "heva_itemetc.xtb row 1; lab fallback item (4:1)"),
    (4, 21, "cu_MPPotion_Small", 0, "heva_itemetc.xtb row 21"),
    (4, 131, "bg_ShabbyBag", 0, "heva_itemetc.xtb row 131; live byte +0x16 = 0 confirms the "
     "task's expectation of cash=1 does NOT hold; the client's own flag decides"),
    (4, 619, "CASH_Bag2_etc", 1, "user purchase replay interactive-20261017-222911 "
     "(cash slot 3)"),
    (3, 1131, "CASH_Avatar_body_panda_T2", 1, "user purchase replay interactive-20261017-222911 "
     "(cash slot 2)"),
    (4, 394, "Gb_GoldenMarble_C", 1, "live row, GB_ prefix without CASH_"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    raw = json.loads((args.run / "item-catalog-raw.json").read_text())
    results = []
    failures = []
    for item_type, content, expected_name, expected_cash, basis in CASES:
        row = raw["types"][str(item_type)]["rows"][content]
        live_upper = (row["name"] or "").upper() == expected_name.upper()
        cash_ok = expected_cash is None or row["cash"] == expected_cash
        entry = {"type": item_type, "content": content, "expected_name": expected_name,
                 "live_name": row["name"], "name_matches": live_upper,
                 "expected_cash": expected_cash, "live_cash": row["cash"],
                 "cash_matches": cash_ok, "basis": basis}
        results.append(entry)
        if not live_upper or not cash_ok:
            failures.append(entry)

    prefix_counts = {}
    for type_key, table in raw["types"].items():
        for row in table["rows"]:
            name = row.get("name") or ""
            if name.upper().startswith("CASH_"):
                key = "cash=1" if row["cash"] else "cash=0"
                prefix_counts.setdefault(key, []).append(
                    {"type": int(type_key), "content": row["i"], "name": name})
    report = {"run": str(args.run), "cases": results, "failures": failures,
              "cash_prefix": {key: {"count": len(value), "sample": value[:8]}
                              for key, value in sorted(prefix_counts.items())},
              "note": "Names are compared case-insensitively: the live table stores identity "
                      "names upper-cased while extracted XTB keeps the authored case."}
    with args.report.open("w") as handle:
        json.dump(report, handle, indent=1)
    for entry in results:
        state = "OK" if entry["name_matches"] and entry["cash_matches"] else "FAIL"
        print(f"{state} ({entry['type']},{entry['content']}) live={entry['live_name']!r} "
              f"cash={entry['live_cash']} expected_cash={entry['expected_cash']}")
    print(json.dumps({key: value["count"] for key, value in report["cash_prefix"].items()}))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
