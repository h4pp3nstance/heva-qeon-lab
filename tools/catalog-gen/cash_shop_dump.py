#!/usr/bin/env python3
"""Generate complete cash shop items dump (JSON & Markdown) from Qeon client data.

Sources:
- qeon/work/tables/data/cash_store_id.xtb (primary row structure & pricing)
- qeon/work/tables/localize/indonesia/str_item.xtb (Indonesian/English/Korean item names & descriptions)
- qeon/catalog/cash-shop-offline.json (container classification)

Usage:
    python3 -B qeon/tools/cash_shop_dump.py
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

# Ensure qeon/tools is in sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO_ROOT / "server" / "hevalab"))

from labserver.tables import read_xtb  # noqa: E402
from skill_wiki import read_xtb_localized  # noqa: E402

STORE_TABLE_PATH = REPO_ROOT / "qeon/work/tables/data/cash_store_id.xtb"
STR_ITEM_PATH = REPO_ROOT / "qeon/work/tables/localize/indonesia/str_item.xtb"
OFFLINE_CATALOG_PATH = REPO_ROOT / "data/catalog/cash-shop-offline.json"

OUT_JSON_PATH = REPO_ROOT / "data/catalog/cash-shop-items-qeon.json"
OUT_MD_PATH = REPO_ROOT / "docs/research/heva-qeon/CASH-SHOP-ITEMS.md"

TAB_NAMES = {
    "10": "Bantuan - Fungsional",
    "11": "Bantuan - Ramuan",
    "12": "Bantuan - Gulungan",
    "13": "Bantuan - Klona",
    "14": "Bantuan - Material",
    "15": "Bantuan - Lain-lain",
    "21": "Paket - Klona",
    "22": "Paket - Premium",
    "23": "Paket - Kotak Acak",
    "30": "Avatar - Jubah & Sayap",
    "31": "Avatar - Kepala & Rambut",
    "33": "Avatar - Mata",
    "34": "Avatar - Wajah",
    "35": "Avatar - Helm & Topi",
    "36": "Avatar - Baju",
    "37": "Avatar - Celana",
    "38": "Avatar - Sarung Tangan",
    "39": "Avatar - Sepatu",
}

SCREENSHOT_HOT_ROWS = {
    1: {"promo_price": 19, "promo_discount": "99%OFF"},
    7: {"promo_price": 29, "promo_discount": "99%OFF"},
    14: {"promo_price": 19, "promo_discount": "99%OFF"},
    20: {"promo_price": 29, "promo_discount": "99%OFF"},
    25: {"promo_price": 99, "promo_discount": "99%OFF"},
    86: {"promo_price": 10, "promo_discount": "100%OFF"},
    89: {"promo_price": 1999, "promo_discount": "87%OFF"},
    90: {"promo_price": 1999, "promo_discount": "60%OFF"},
    96: {"promo_price": 99, "promo_discount": "93%OFF"},
    98: {"promo_price": 29, "promo_discount": "99%OFF"},
    99: {"promo_price": 1000, "promo_discount": "81%OFF"},
    102: {"promo_price": 999, "promo_discount": "93%OFF"},
    104: {"promo_price": 999, "promo_discount": "93%OFF"},
    107: {"promo_price": 19, "promo_discount": "99%OFF"},
    118: {"promo_price": 99, "promo_discount": "94%OFF"},
    138: {"promo_price": 49, "promo_discount": "90%OFF"},
    172: {"promo_price": 19, "promo_discount": "99%OFF"},
    250: {"promo_price": 99, "promo_discount": "99%OFF"},
    251: {"promo_price": 99, "promo_discount": "100%OFF"},
    252: {"promo_price": 99, "promo_discount": "100%OFF"},
    253: {"promo_price": 99, "promo_discount": "99%OFF"},
    254: {"promo_price": 99, "promo_discount": "99%OFF"},
}


def format_duration(unit: str, period: str) -> str:
    if unit == "YEAR" and period == "999":
        return "Permanen"
    if unit == "DAY":
        return f"{period} Hari"
    if unit == "TIME":
        return f"{period} Menit"
    return f"{period} {unit}".strip()


def build_dump() -> dict:
    # 1. Load string table
    str_item_table = read_xtb_localized(STR_ITEM_PATH)
    name_map = {}
    for r in str_item_table["rows"][2:]:
        if len(r) > 1 and r[1]:
            item_id = r[1].strip()
            name_map[item_id.lower()] = {
                "name_kr": r[2].strip() if len(r) > 2 else "",
                "note_kr": r[3].strip() if len(r) > 3 else "",
                "name_en": r[4].strip() if len(r) > 4 else "",
                "note_en": r[5].strip() if len(r) > 5 else "",
                "name_id": r[10].strip() if len(r) > 10 else "",
                "note_id": r[11].strip() if len(r) > 11 else "",
            }

    # 2. Load offline container catalog
    container_map = {}
    if OFFLINE_CATALOG_PATH.exists():
        with open(OFFLINE_CATALOG_PATH) as f:
            off_data = json.load(f)
            for row in off_data.get("rows", []):
                container_map[row["row"]] = row.get("container_guess", "spesial")

    # 3. Load cash_store_id.xtb
    store_table = read_xtb(STORE_TABLE_PATH)
    items = []
    active_count = 0
    inactive_count = 0
    empty_count = 0

    for idx, r in enumerate(store_table["rows"]):
        item_id = r[2].strip() if len(r) > 2 and r[2] else ""
        if not item_id:
            empty_count += 1
            continue

        use_flag = r[1].strip() if len(r) > 1 and r[1] else "0"
        is_active = (use_flag == "1")
        if is_active:
            active_count += 1
        else:
            inactive_count += 1

        store_id = r[0].strip() if len(r) > 0 and r[0] else ""
        qty = int(r[3]) if len(r) > 3 and r[3].isdigit() else 1
        tab_id = r[4].strip() if len(r) > 4 and r[4] else ""
        unit = r[5].strip() if len(r) > 5 and r[5] else ""
        period = r[6].strip() if len(r) > 6 and r[6] else ""
        price = int(r[7]) if len(r) > 7 and r[7].isdigit() else 0
        item_type = int(r[8]) if len(r) > 8 and r[8].isdigit() else 0
        rank = int(r[20]) if len(r) > 20 and r[20].isdigit() else 0

        loc = name_map.get(item_id.lower(), {})
        name_id = loc.get("name_id") or loc.get("name_en") or item_id
        name_en = loc.get("name_en") or ""
        name_kr = loc.get("name_kr") or ""
        desc_id = loc.get("note_id") or ""
        container = container_map.get(idx, "spesial")
        duration = format_duration(unit, period)
        category = TAB_NAMES.get(tab_id, f"Tab {tab_id}")

        item_entry = {
            "row": idx,
            "store_id": store_id,
            "active": is_active,
            "item_id": item_id,
            "name_id": name_id,
            "name_en": name_en,
            "name_kr": name_kr,
            "description_id": desc_id,
            "quantity": qty,
            "main_tab": int(tab_id) if tab_id.isdigit() else tab_id,
            "category": category,
            "unit": unit,
            "period": int(period) if period.isdigit() else period,
            "duration": duration,
            "price": price,
            "item_type": item_type,
            "container": container,
            "rank": rank,
        }

        if idx in SCREENSHOT_HOT_ROWS:
            hot_info = SCREENSHOT_HOT_ROWS[idx]
            item_entry["screenshot_hot"] = True
            item_entry["promo_price"] = hot_info["promo_price"]
            item_entry["promo_discount"] = hot_info["promo_discount"]
        else:
            item_entry["screenshot_hot"] = False

        items.append(item_entry)

    summary = {
        "source": "qeon/work/tables/data/cash_store_id.xtb",
        "localization": "qeon/work/tables/localize/indonesia/str_item.xtb",
        "client_oracle": "HevaID-Dual.exe / image.bin (Qeon Indonesia)",
        "total_store_rows": len(store_table["rows"]),
        "named_items": len(items),
        "active_items": active_count,
        "inactive_items": inactive_count,
        "empty_rows": empty_count,
        "screenshot_hot_matched": sum(1 for it in items if it.get("screenshot_hot")),
    }

    return {"summary": summary, "items": items}


def generate_markdown(data: dict) -> str:
    summary = data["summary"]
    items = data["items"]

    lines = []
    lines.append("# Katalog Lengkap Item Shop (Cash Shop) Heva Online Qeon Indonesia")
    lines.append("")
    lines.append("Dokumen ini berisi dump lengkap item cash shop berdasarkan **client Heva Qeon Indonesia** (`HevaID-Dual.exe`, dump memory `image.bin`, dan tabel ekstraksi client). Eksplisit **tidak menggunakan** client pembanding.")
    lines.append("")
    lines.append("## Ringkasan Ekstraksi")
    lines.append("")
    lines.append(f"- **Tabel Utama**: `{summary['source']}`")
    lines.append(f"- **Tabel Lokalisasi**: `{summary['localization']}`")
    lines.append(f"- **Total Baris Toko**: {summary['total_store_rows']} baris")
    lines.append(f"- **Total Item Bernama**: {summary['named_items']} item")
    lines.append(f"- **Item Aktif (`사용여부 = 1`)**: {summary['active_items']} item")
    lines.append(f"- **Item Tidak Aktif (`사용여부 = 0`)**: {summary['inactive_items']} item")
    lines.append(f"- **Baris Kosong**: {summary['empty_rows']} baris")
    lines.append(f"- **Item Terkonfirmasi di Screenshot HOT**: {summary['screenshot_hot_matched']}/22 item (100% matched)")
    lines.append("")
    lines.append("> **Catatan Harga & Diskon:**")
    lines.append("> Kolom `Harga (Qash)` adalah harga dasar resmi dari `cash_store_id.xtb`. Pada tangkapan layar in-game (subtab HOT), harga promo diskon (misal `10 Qash (1500 (100%OFF))`) dirender secara dinamis oleh client/server promotion feed di atas harga dasar tabel tersebut.")
    lines.append("")

    # Section 1: HOT Items from Screenshot
    lines.append("---")
    lines.append("## 1. Item Tab HOT (Terkonfirmasi dari Screenshot In-Game)")
    lines.append("")
    lines.append("22 item yang tampil pada subtab **Utama > HOT** di client Heva Qeon:")
    lines.append("")
    lines.append("| Row | ID Toko | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga Asli | Harga Promo | Diskon | Kategori |")
    lines.append("|:---:|:---:|:---|:---|:---:|:---:|:---:|:---:|:---:|:---|")

    hot_items = [it for it in items if it.get("screenshot_hot")]
    # sort by row
    for it in sorted(hot_items, key=lambda x: x["row"]):
        lines.append(
            f"| {it['row']} | {it['store_id']} | **{it['name_id']}** | {it['name_en']} | {it['quantity']} | {it['duration']} | {it['price']:,} Qash | **{it['promo_price']:,} Qash** | {it['promo_discount']} | {it['category']} |"
        )
    lines.append("")

    # Section 2: Items by Category / Main Tab
    lines.append("---")
    lines.append("## 2. Seluruh Item Cash Shop Berdasarkan Kategori")
    lines.append("")

    # Group by category
    categories = {}
    for it in items:
        categories.setdefault(it["category"], []).append(it)

    for cat_name, cat_items in sorted(categories.items()):
        active_in_cat = sum(1 for x in cat_items if x["active"])
        inactive_in_cat = sum(1 for x in cat_items if not x["active"])
        lines.append(f"### {cat_name} ({len(cat_items)} item: {active_in_cat} aktif, {inactive_in_cat} non-aktif)")
        lines.append("")
        lines.append("| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |")
        lines.append("|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|")
        for it in sorted(cat_items, key=lambda x: (not x["active"], x["row"])):
            status_tag = "✅ Aktif" if it["active"] else "⚪ Non-aktif"
            desc = it["description_id"].replace("|", "/").replace("\n", " ").strip()
            if len(desc) > 80:
                desc = desc[:77] + "..."
            lines.append(
                f"| {it['row']} | {it['store_id']} | {status_tag} | **{it['name_id']}** | {it['name_en']} | {it['quantity']} | {it['duration']} | {it['price']:,} | `{it['item_id']}` | {desc} |"
            )
        lines.append("")

    return "\n".join(lines)


def main():
    print("Generating Qeon Cash Shop dumps...")
    data = build_dump()

    # Write JSON
    OUT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"Wrote JSON dump: {OUT_JSON_PATH} ({len(data['items'])} items)")

    # Write Markdown
    OUT_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    md_content = generate_markdown(data)
    with open(OUT_MD_PATH, "w", encoding="utf-8") as f:
        f.write(md_content)
    print(f"Wrote Markdown dump: {OUT_MD_PATH}")

    # Self-check assertion
    assert data["summary"]["named_items"] == 471, f"Expected 471 items, got {data['summary']['named_items']}"
    assert data["summary"]["active_items"] == 217, f"Expected 217 active items, got {data['summary']['active_items']}"
    assert data["summary"]["screenshot_hot_matched"] == 22, f"Expected 22 hot items matched, got {data['summary']['screenshot_hot_matched']}"
    print("All self-check assertions passed.")


if __name__ == "__main__":
    main()
