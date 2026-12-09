#!/usr/bin/env python3
"""Analisis capture Heva pembanding untuk riset DEF / RES / avoidance sisi player.

Masukan: hasil decode `tools/decode-pcap.ts` (berkas .txt), bukan pcap mentah.
Tidak menulis parser wire baru; format body mengikuti catatan riset:

    0x4E (8 B)   : attacker u16 | victim u16 | flag u8 | damage u16 | 00
    0x66 (9+ B)  : victim u16   | attacker u16 | skill u16 | flag u8 | damage u16 | ...

Urutan field 0x4E dan 0x66 BERBEDA (diverifikasi 7 Nov 2026):
- 0x4E: attacker dulu, lalu victim. Bukti: tiga monster (2049/2050/2051)
  memukul player 17 dalam 13 ms — mustahil bila 17 yang menyerang tiga
  target dengan satu normal attack.
- 0x66: victim dulu, lalu attacker. Bukti: frame 0x63 `[skill][caster][target]`
  dan pemilik skill (Burn = monster, Fire Arrow = player) cocok dengan urutan
  ini; pada capture attr-1 pemain yang menekan Paralyse Shot ada di field
  kedua.

Arti `flag`: `0x02` = crit, `0x01` = killing blow (catatan riset 25 Okt), `0x03` =
crit + killing. Damage 0 dengan flag 0 = kandidat miss/dodge (belum
dikonfirmasi terpisah).

Pemakaian:

    python3 tools/def-research.py captures/heva-def-20261107-1635.txt
    python3 tools/def-research.py <txt> --player 17 --atk 907
    python3 tools/def-research.py <txt> --json

Tanpa `--player`, tool menebak entitas player dari pasangan (attacker, victim)
yang menerima damage terbanyak dengan nilai berulang.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path

LINE = re.compile(r"t=\s*([\d.]+).*proto=(0x004e|0x0066).*body=([0-9a-f]+)")


def parse(path: Path) -> list[dict]:
    out: list[dict] = []
    for line in path.read_text(errors="replace").splitlines():
        m = LINE.search(line)
        if not m:
            continue
        t, proto, hexbody = float(m.group(1)), m.group(2), m.group(3)
        b = bytes.fromhex(hexbody)
        if proto == "0x004e":
            if len(b) < 7:
                continue
            atk, vic = struct.unpack("<HH", b[0:4])
            out.append({"t": t, "proto": "0x4E", "attacker": atk, "victim": vic,
                        "result": b[4], "damage": struct.unpack("<H", b[5:7])[0],
                        "skill": None})
        else:
            if len(b) < 9:
                continue
            vic, atk, skill = struct.unpack("<HHH", b[0:6])
            out.append({"t": t, "proto": "0x66", "attacker": atk, "victim": vic,
                        "result": b[6], "damage": struct.unpack("<H", b[7:9])[0],
                        "skill": skill})
    return out


def guess_player(rows: list[dict]) -> int | None:
    """Entity yang paling sering jadi victim dengan damage berulang."""
    recv: Counter[int] = Counter()
    for r in rows:
        if r["proto"] == "0x4E" and r["damage"] > 0:
            recv[r["victim"]] += 1
    return recv.most_common(1)[0][0] if recv else None


def table(rows: list[dict], player: int) -> dict:
    incoming = [r for r in rows if r["proto"] == "0x4E" and r["victim"] == player]
    normal = [r for r in incoming if not (r["result"] & 0x02)]
    crit = [r for r in incoming if r["result"] & 0x02]
    hits = [r for r in incoming if r["damage"] > 0]
    miss = [r for r in incoming if r["damage"] == 0]
    kills = [r for r in incoming if r["result"] & 0x01]

    per_attacker: dict[int, list[int]] = defaultdict(list)
    for r in hits:
        per_attacker[r["attacker"]].append(r["damage"])

    skills: dict[int, list[int]] = defaultdict(list)
    for r in rows:
        if r["proto"] == "0x66" and r["victim"] == player and r["damage"] > 0:
            skills[r["skill"]].append(r["damage"])

    return {
        "player": player,
        "normal_frames": len(incoming),
        "hits": len(hits),
        "misses": len(miss),
        "killing_blows": len(kills),
        "miss_rate": (len(miss) / len(incoming)) if incoming else None,
        "normal_damage": sorted(Counter(r["damage"] for r in normal).items()),
        "crit_damage": sorted(Counter(r["damage"] for r in crit).items()),
        "per_attacker": {k: {"n": len(v), "min": min(v), "max": max(v),
                             "mean": round(sum(v) / len(v), 1)}
                         for k, v in sorted(per_attacker.items())},
        "skills": {k: {"n": len(v), "min": min(v), "max": max(v),
                       "mean": round(sum(v) / len(v), 1)}
                   for k, v in sorted(skills.items())},
    }


def implied_def(atk_table: int, damage: int) -> float:
    """DEF tersirat dari satu hit normal: damage = ATK - DEF*0.5."""
    return (atk_table - damage) * 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("txt", type=Path)
    ap.add_argument("--player", type=int, default=None)
    ap.add_argument("--atk", type=int, default=None,
                    help="ATK tabel monster penyerang (heva_npc.xtb col 12) "
                         "untuk menghitung DEF tersirat")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    rows = parse(args.txt)
    if not rows:
        print("tidak ada frame 0x4E/0x66 di berkas ini")
        return 1
    player = args.player if args.player is not None else guess_player(rows)
    res = table(rows, player)

    if args.json:
        print(json.dumps(res, indent=1))
        return 0

    print(f"berkas      : {args.txt}")
    print(f"player id   : {res['player']}  (tebakan otomatis)"
          if args.player is None else f"player id   : {res['player']}")
    print(f"frame 0x4E  : {res['normal_frames']}  "
          f"(hit {res['hits']}, miss {res['misses']}, "
          f"miss rate {res['miss_rate']:.1%})" if res["miss_rate"] is not None
          else f"frame 0x4E  : {res['normal_frames']}")
    print()
    print("damage normal yang diterima (non-crit):")
    for dmg, n in res["normal_damage"]:
        extra = ""
        if args.atk:
            extra = f"   -> DEF tersirat {implied_def(args.atk, dmg):.0f}"
        print(f"  {dmg:>6} x{n:<4}{extra}")
    if res["crit_damage"]:
        print("crit:")
        for dmg, n in res["crit_damage"]:
            print(f"  {dmg:>6} x{n}")
    print()
    print("per penyerang:")
    for atk, s in res["per_attacker"].items():
        extra = ""
        if args.atk:
            extra = f"  -> DEF tersirat {implied_def(args.atk, s['mean']):.0f}"
        print(f"  attacker {atk:>5}: n={s['n']:<3} {s['min']}-{s['max']} "
              f"rata {s['mean']}{extra}")
    if res["skills"]:
        print()
        print("damage skill yang diterima (0x66):")
        for sk, s in res["skills"].items():
            print(f"  skill {sk:>5}: n={s['n']:<3} {s['min']}-{s['max']} "
                  f"rata {s['mean']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
