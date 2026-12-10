#!/usr/bin/env python3
"""Build a self-contained HTML skill tree from the offline Qeon skill catalog.

Inputs:

* ``qeon/catalog/skill-catalog.json`` — built by ``qeon/tools/skill_wiki.py``.
* ``qeon/work/icons-raw/interface/icon/skill/**.dds`` — skill icons extracted
  from the client archive (32x32 DDS).
* ``qeon/work/char-icons-raw/interface/icon/char_image/*.dds`` — job icons.

The page embeds every icon as a base64 PNG, so the output is one file that
works offline (no CDN, no fonts, no external images). Nodes are positioned by
prerequisite depth; hovering a node shows its Indonesian description and
clicking opens the full per-level table.

Usage:

    python3 -B qeon/tools/skill_tree_html.py
    python3 -B qeon/tools/skill_tree_html.py --out /tmp/skill-tree.html
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server" / "hevalab"))
from interactive_server import read_xtb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "data"
CATALOG = ROOT / "catalog" / "skill-catalog.json"
TABLES = Path(__file__).resolve().parents[2] / "qeon" / "work" / "tables"
ICONS = Path(__file__).resolve().parents[2] / "qeon" / "work" / "icons-raw"
CHAR_ICONS = Path(__file__).resolve().parents[2] / "qeon" / "work" / "char-icons-raw"
DEFAULT_OUT = ROOT.parent / "docs" / "live-pembanding" / "wiki" / "skills-html" / "index.html"

CLASS_TITLES = {
    "R": "Wanderer",
    "W": "Warrior",
    "H": "Hunter",
    "M": "Magician",
    "S": "Summoner",
}
CLASS_ORDER = ("R", "W", "H", "M", "S")

JOB_NAMES = {
    "JOB_R_1": "Novice", "JOB_R_11": "SuperNovice", "JOB_R_111": "HyperNovice",
    "JOB_W_2": "Warrior", "JOB_W_12": "Knight", "JOB_W_112": "Berserker",
    "JOB_W_1112": "RoyalKnight", "JOB_W_11112": "Bloodier",
    "JOB_H_3": "Hunter", "JOB_H_13": "Archer", "JOB_H_113": "Assassin",
    "JOB_H_1113": "DarkStalker", "JOB_H_11113": "StormRanger",
    "JOB_M_4": "Magician", "JOB_M_14": "Sorcerer", "JOB_M_114": "Cleric",
    "JOB_M_1114": "ArchMage", "JOB_M_11114": "Bishop",
    "JOB_S_5": "Summoner", "JOB_S_15": "SoulShooter", "JOB_S_115": "SoulBringer",
    "JOB_S_1115": "SoulEnchanter", "JOB_S_11115": "SoulEmperor",
}

NODE_W, NODE_H = 118, 126
GAP_X, GAP_Y = 74, 20
PAD = 48


def png_data_uri(path: Path, size: int = 64) -> str:
    image = Image.open(path).convert("RGBA")
    if image.size != (size, size):
        image = image.resize((size, size), Image.Resampling.NEAREST)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def load_jobs() -> dict[str, dict]:
    table = read_xtb(TABLES / "data" / "job_list.xtb")
    jobs = {}
    for row in table["rows"]:
        job_id = row[0].strip()
        if not job_id or job_id == "NO_JOB":
            continue
        number = int(row[1]) if row[1].strip().isdigit() else None
        if number is None:
            continue
        jobs[job_id] = {"id": job_id, "number": number, "icon": row[2].strip()}
    return jobs


def icon_uri(icon_path: str, cache: dict[str, str]) -> str | None:
    key = icon_path.lower().replace("\\", "/")
    if key in cache:
        return cache[key]
    root = ICONS if "/skill/" in key else CHAR_ICONS
    path = root / key
    uri = png_data_uri(path) if path.is_file() else None
    cache[key] = uri
    return uri


def levels_for(skill: dict) -> list[dict]:
    rows = []
    for level in skill["levels"]:
        rows.append({
            "l": level["level"],
            "req": level["req_level"],
            "sp": level["sp"],
            "mp": level["mp"],
            "hp": level["hp"],
            "cd": level["cooldown_ticks"],
            "pre": level["prerequisites"],
        })
    return rows


def skill_payload(skill: dict, icons: dict[str, str]) -> dict:
    reqs = [level["req_level"] for level in skill["levels"] if level["req_level"] is not None]
    return {
        "id": skill["id"],
        "name": skill["names"].get("indonesian") or skill["names"].get("english")
        or skill["names"].get("korean") or skill["id"],
        "nameEn": skill["names"].get("english") or "",
        "icon": icon_uri(skill.get("icon") or "", icons),
        "passive": skill["passive"],
        "desc": skill["notes"].get("indonesian") or skill["notes"].get("english") or "",
        "group": skill["job_group"],
        "jobs": skill["job_ids"],
        "minLevel": min(reqs) if reqs else None,
        "maxLevel": max(reqs) if reqs else None,
        "levels": levels_for(skill),
    }


def tier_of(number: int) -> int:
    return len(str(number))


def layout_class(skills: list[dict], edges: list[tuple[str, str, str]],
                 tier_by_id: dict[str, int], level_by_id: dict[str, int]) -> dict:
    ids = [skill["id"] for skill in skills]
    parents: dict[str, list[str]] = defaultdict(list)
    for source, target, _ in edges:
        parents[target].append(source)

    depth: dict[str, int] = {}

    def compute_depth(node: str, seen: tuple[str, ...] = ()) -> int:
        if node in depth:
            return depth[node]
        if node in seen:
            return 0
        value = 0 if not parents[node] else 1 + max(
            compute_depth(parent, seen + (node,)) for parent in parents[node])
        depth[node] = value
        return value

    for node in ids:
        compute_depth(node)

    layers: dict[int, list[str]] = defaultdict(list)
    for node in ids:
        layers[depth[node]].append(node)
    for layer in layers.values():
        layer.sort(key=lambda node: (tier_by_id.get(node, 9),
                                     level_by_id.get(node, 999),
                                     node.casefold()))

    # One barycenter pass per layer: order children under their parents.
    positions: dict[str, float] = {}
    for d in sorted(layers):
        layer = layers[d]
        if d:
            index = {node: i for i, node in enumerate(layers[d - 1])}
            scale = max(1, len(layers[d - 1]) - 1)

            def barycenter(node: str) -> float:
                ps = [p for p in parents[node] if p in index]
                if not ps:
                    return 0.5
                return sum(index[p] / scale for p in ps) / len(ps)

            layer.sort(key=lambda node: (barycenter(node), tier_by_id.get(node, 9),
                                         level_by_id.get(node, 999), node.casefold()))
        for i, node in enumerate(layer):
            positions[node] = (i + 0.5) / max(1, len(layer))

    max_rows = max((len(layer) for layer in layers.values()), default=0)
    canvas_height = max_rows * (NODE_H + GAP_Y) + 2 * PAD
    max_depth = max(layers, default=0)
    canvas_width = (max_depth + 1) * (NODE_W + GAP_X) + 2 * PAD

    result = {}
    for d, layer in layers.items():
        for i, node in enumerate(layer):
            result[node] = {
                "x": PAD + d * (NODE_W + GAP_X),
                "y": PAD + i * (NODE_H + GAP_Y),
            }
    return {"nodes": result, "width": canvas_width, "height": canvas_height,
            "depth": max_depth + 1}


def build(out: Path, catalog_path: Path = CATALOG) -> None:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    skills = {skill["id"].casefold(): skill for skill in catalog["skills"]}
    level_to_base = {}
    for skill in catalog["skills"]:
        for level in skill["levels"]:
            level_to_base[level["id"].casefold()] = skill["id"].casefold()

    jobs = load_jobs()
    icon_cache: dict[str, str] = {}

    job_payload = {}
    for job_id, job in jobs.items():
        job_payload[job_id] = {
            "id": job_id,
            "number": job["number"],
            "tier": tier_of(job["number"]),
            "class": job_id.split("_")[1],
            "icon": icon_uri(job["icon"], icon_cache),
        }

    class_jobs = defaultdict(list)
    for job_id, job in job_payload.items():
        if job["number"] < 1000:
            class_jobs[job["class"]].append(job)
    for value in class_jobs.values():
        value.sort(key=lambda job: (job["tier"], job["number"], job["id"]))

    common = [skill for skill in catalog["skills"]
              if skill["job_group"] == "JG_RWHM_ALL"
              and not skill["admin"] and not skill["internal"]]
    common_ids = {skill["id"].casefold() for skill in common}

    classes = {}
    for prefix in CLASS_ORDER:
        jobs_in_class = class_jobs.get(prefix, [])
        numbers = {job["number"] for job in jobs_in_class}
        tree = [skill for skill in catalog["skills"]
                if skill["job_group"] and not skill["admin"] and not skill["internal"]
                and skill["id"] not in ("",) and skill["job_group"] != "JG_RWHM_ALL"
                and set(skill["job_numbers"]) & numbers]
        tree.sort(key=lambda skill: (skill["id"]))
        tree_ids = {skill["id"].casefold() for skill in tree}

        tier_by_id = {}
        level_by_id = {}
        for skill in tree:
            tiers = [tier_of(skill_number) for skill_number in skill["job_numbers"]
                     if skill_number in numbers]
            tier_by_id[skill["id"]] = min(tiers) if tiers else 9
            levels = [level["req_level"] for level in skill["levels"]
                      if level["req_level"] is not None]
            level_by_id[skill["id"]] = min(levels) if levels else 999

        edge_levels: dict[tuple[str, str], set[int]] = defaultdict(set)
        external_ids = set()
        for skill in tree:
            for level in skill["levels"]:
                for prerequisite in level["prerequisites"]:
                    base = level_to_base.get(prerequisite.casefold())
                    if base is None:
                        continue
                    base_skill = skills.get(base)
                    if base_skill is None:
                        continue
                    if base in tree_ids:
                        source = base_skill["id"]
                    elif base in common_ids:
                        source = base_skill["id"]
                        external_ids.add(source)
                    else:
                        continue
                    source_level = next(
                        (item["level"] for item in base_skill["levels"]
                         if item["id"].casefold() == prerequisite.casefold()), None)
                    if source_level is not None:
                        edge_levels[(source, skill["id"])].add(source_level)

        tree_payload = [skill_payload(skill, icon_cache) for skill in tree]
        external_payload = []
        for skill in catalog["skills"]:
            if skill["id"] in external_ids:
                item = skill_payload(skill, icon_cache)
                item["external"] = True
                tree_payload.append(item)
                external_payload.append(skill["id"])
                tier_by_id[skill["id"]] = 0
                level_by_id[skill["id"]] = skill["levels"][0]["req_level"] or 1

        edges = [(source, target, "Lv " + "·".join(str(v) for v in sorted(values)))
                 for (source, target), values in sorted(edge_levels.items())]
        geometry = layout_class(tree_payload, edges, tier_by_id, level_by_id)

        classes[prefix] = {
            "title": CLASS_TITLES[prefix],
            "jobs": jobs_in_class,
            "skills": tree_payload,
            "edges": edges,
            "layout": geometry,
        }

    payload = {
        "classes": classes,
        "common": [skill_payload(skill, icon_cache) for skill in common],
        "jobNames": {
            job_id: f"{JOB_NAMES.get(job_id, job_id)} T{tier_of(job['number'])}"
            for job_id, job in job_payload.items()
        },
    }
    # id -> name lookup used by the tooltip for prerequisites.
    names = {}
    level_nums = {}
    for entry in list(classes.values()):
        for skill in entry["skills"]:
            names[skill["id"].casefold()] = skill["name"]
    for skill in common:
        names[skill["id"].casefold()] = skill["names"].get("indonesian") or skill["id"]
    for skill in catalog["skills"]:
        base_name = names.get(skill["id"].casefold(), skill["id"])
        for level in skill["levels"]:
            names.setdefault(level["id"].casefold(), base_name)
            level_nums[level["id"].casefold()] = level["level"]
    payload["names"] = names
    payload["levelNums"] = level_nums

    html = TEMPLATE.replace("__DATA__", json.dumps(payload, ensure_ascii=False,
                                                   separators=(",", ":")))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size / 1024 / 1024:.1f} MiB)")


TEMPLATE = r"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Skill Tree — Heva Online Qeon</title>
<style>
:root{
  --bg:#0b0f17; --panel:#141a24; --panel-2:#1a2230; --line:#263140;
  --text:#e8ecf3; --muted:#9aa7b8; --gold:#d8b25a; --gold-soft:#8d7434;
  --r:#6ec6b8; --w:#e07a5f; --h:#83c46f; --m:#6f9fe8; --s:#b48ce0;
}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--text);
  font:14px/1.45 "Segoe UI",Roboto,Helvetica,Arial,sans-serif}
body{min-height:100vh}
a{color:inherit}
header{display:flex;flex-wrap:wrap;gap:18px;align-items:flex-end;justify-content:space-between;
  padding:20px 26px 14px;border-bottom:1px solid var(--line);
  background:linear-gradient(180deg,#101725,#0b0f17)}
.brand h1{margin:0;font-size:24px;letter-spacing:.4px;color:var(--gold)}
.brand p{margin:4px 0 0;color:var(--muted);font-size:12.5px;max-width:760px}
.classes{display:flex;gap:8px;flex-wrap:wrap}
.class-tab{display:flex;align-items:center;gap:8px;padding:6px 12px 6px 8px;border-radius:10px;
  background:var(--panel);border:1px solid var(--line);color:var(--muted);cursor:pointer;
  font:inherit;font-size:13px}
.class-tab img{width:34px;height:34px;image-rendering:pixelated;border-radius:6px}
.class-tab:hover{border-color:var(--gold-soft);color:var(--text)}
.class-tab.active{background:var(--panel-2);border-color:var(--gold);color:var(--text);
  box-shadow:0 0 0 1px rgba(216,178,90,.25) inset}
.controls{display:flex;flex-wrap:wrap;gap:12px;align-items:center;padding:12px 26px;
  border-bottom:1px solid var(--line);background:rgba(20,26,36,.65);position:sticky;top:0;z-index:20;
  backdrop-filter:blur(6px)}
.tiers{display:flex;gap:6px;flex-wrap:wrap}
.chip{padding:5px 10px;border-radius:999px;border:1px solid var(--line);background:var(--panel);
  color:var(--muted);font:inherit;font-size:12px;cursor:pointer}
.chip:hover{color:var(--text);border-color:var(--gold-soft)}
.chip.active{background:rgba(216,178,90,.14);border-color:var(--gold);color:var(--gold)}
.search{margin-left:auto;display:flex;align-items:center;gap:8px}
.search input{background:var(--panel);border:1px solid var(--line);color:var(--text);
  border-radius:8px;padding:7px 11px;width:230px;font:inherit;font-size:12.5px}
.search input:focus{outline:none;border-color:var(--gold-soft)}
.stats{color:var(--muted);font-size:12px;white-space:nowrap}
main{display:grid;grid-template-columns:1fr;min-height:60vh}
.common{padding:16px 26px 4px}
.common h2{margin:0 0 2px;font-size:13px;letter-spacing:.8px;text-transform:uppercase;color:var(--muted)}
.common .hint{color:var(--muted);font-size:12px;margin-bottom:10px}
.common-grid{display:flex;flex-wrap:wrap;gap:10px}
.common .node{position:relative}
.canvas-wrap{overflow:auto;padding:10px 18px 40px}
.canvas{position:relative;margin:0 auto}
.canvas svg{position:absolute;inset:0;overflow:visible;pointer-events:none}
.canvas .nodes{position:absolute;inset:0}
.edge{fill:none;stroke:rgba(216,178,90,.38);stroke-width:1.6}
.edge.hot{stroke:var(--gold);stroke-width:2.4;filter:drop-shadow(0 0 4px rgba(216,178,90,.6))}
.edge.locked{opacity:.16}
.edge-label{fill:#c8b98a;font-size:9px;opacity:.72;paint-order:stroke;
  stroke:var(--bg);stroke-width:3px;stroke-linejoin:round}
.node{position:absolute;width:118px;height:126px;border-radius:12px;border:1px solid var(--line);
  background:linear-gradient(180deg,#1a2230,#141a24);color:var(--text);cursor:pointer;
  padding:7px 6px 6px;display:flex;flex-direction:column;align-items:center;gap:4px;
  font:inherit;text-align:center;transition:transform .12s ease,border-color .12s ease,
  box-shadow .12s ease,opacity .15s ease;overflow:hidden}
.node:hover,.node:focus-visible{transform:translateY(-2px) scale(1.03);border-color:var(--gold);
  box-shadow:0 8px 22px rgba(0,0,0,.45),0 0 0 1px rgba(216,178,90,.35);outline:none;z-index:5}
.node .icon-wrap{width:52px;height:52px;border-radius:9px;background:#090d14;
  border:1px solid rgba(255,255,255,.07);display:grid;place-items:center;flex:none}
.node .icon-wrap img{width:48px;height:48px;image-rendering:pixelated}
.node .name{font-size:10.5px;line-height:1.2;max-height:26px;overflow:hidden;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;color:#e6ebf3}
.node .meta{font-size:9px;color:var(--muted);display:flex;gap:5px;align-items:center;
  justify-content:center;flex-wrap:wrap}
.node .tier{font-size:8.5px;padding:1px 5px;border-radius:999px;border:1px solid var(--line);
  color:var(--gold)}
.node .lvl{font-size:9px;color:var(--muted)}
.node.passive{background:linear-gradient(180deg,#182430,#121a23)}
.node.passive .tier{color:#8fd0c2;border-color:#2e4a47}
.node.external{border-style:dashed;opacity:.9}
.node.external .tier{color:var(--muted)}
.node.locked{opacity:.24;filter:grayscale(.7)}
.node.locked:hover{opacity:.75;filter:none}
.node.dim{opacity:.18}
.node.match{box-shadow:0 0 0 2px rgba(216,178,90,.55)}
.canvas[data-class="W"] .node:not(.external){--accent:var(--w)}
.canvas[data-class="H"] .node:not(.external){--accent:var(--h)}
.canvas[data-class="M"] .node:not(.external){--accent:var(--m)}
.canvas[data-class="S"] .node:not(.external){--accent:var(--s)}
.canvas[data-class="R"] .node:not(.external){--accent:var(--r)}
.canvas .node:not(.external):hover{border-color:var(--accent,var(--gold))}
.canvas .node:not(.external) .tier{color:var(--accent,var(--gold));border-color:currentColor}
.empty{padding:40px;text-align:center;color:var(--muted);max-width:620px;margin:0 auto}
.empty strong{color:var(--gold);display:block;margin-bottom:6px}
#tooltip{position:fixed;z-index:100;max-width:360px;pointer-events:none;opacity:0;
  transform:translateY(4px);transition:opacity .1s ease,transform .1s ease;
  background:#0d131d;border:1px solid var(--gold-soft);border-radius:12px;
  box-shadow:0 18px 50px rgba(0,0,0,.55);padding:12px 14px}
#tooltip.show{opacity:1;transform:none}
#tooltip .tt-name{font-weight:700;color:var(--gold);font-size:13.5px}
#tooltip .tt-id{font-family:ui-monospace,Consolas,monospace;color:var(--muted);font-size:10px;
  display:block;margin-top:1px}
#tooltip .tt-meta{color:var(--muted);font-size:11px;margin-top:6px}
#tooltip .tt-desc{margin-top:7px;font-size:12px;color:#dfe6f1}
#tooltip .tt-desc:empty{display:none}
#tooltip .tt-facts{margin-top:7px;font-size:11px;color:#c9d3e2}
#tooltip .tt-pre{margin-top:6px;font-size:11px;color:#c8b98a}
aside#panel{position:fixed;top:0;right:0;height:100vh;width:min(430px,92vw);z-index:60;
  background:#0f1520;border-left:1px solid var(--line);box-shadow:-20px 0 60px rgba(0,0,0,.5);
  transform:translateX(102%);transition:transform .18s ease;display:flex;flex-direction:column}
aside#panel.open{transform:none}
.panel-head{padding:16px 18px;border-bottom:1px solid var(--line);display:flex;gap:12px;align-items:center}
.panel-head img{width:56px;height:56px;image-rendering:pixelated;border-radius:10px;background:#090d14}
.panel-head h2{margin:0;font-size:16px;color:var(--gold)}
.panel-head .sub{color:var(--muted);font-size:11.5px;font-family:ui-monospace,Consolas,monospace}
.panel-close{margin-left:auto;background:var(--panel);border:1px solid var(--line);color:var(--muted);
  border-radius:8px;width:30px;height:30px;cursor:pointer;font-size:16px}
.panel-body{overflow:auto;padding:14px 18px 30px}
.panel-body h3{font-size:11px;letter-spacing:.8px;text-transform:uppercase;color:var(--muted);margin:16px 0 6px}
.panel-body p{margin:0 0 8px}
.panel-body table{width:100%;border-collapse:collapse;font-size:11.5px}
.panel-body th,.panel-body td{border:1px solid var(--line);padding:4px 6px;text-align:left}
.panel-body th{background:#18202c;color:var(--muted);font-weight:600}
.panel-body tr:nth-child(even) td{background:rgba(255,255,255,.015)}
.panel-body .tag{display:inline-block;padding:1px 7px;border:1px solid var(--line);border-radius:999px;
  font-size:10.5px;color:var(--muted);margin-right:4px}
.legend{display:flex;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:11.5px;padding:0 26px 12px}
.legend span{display:flex;align-items:center;gap:6px}
.legend i{width:12px;height:12px;border-radius:3px;display:inline-block;border:1px solid var(--line)}
.legend .l1{background:linear-gradient(180deg,#1a2230,#141a24)}
.legend .l2{background:linear-gradient(180deg,#182430,#121a23)}
.legend .l3{border-style:dashed;background:transparent}
.legend .l4{background:#1a2230;opacity:.25}
@media(max-width:720px){.brand h1{font-size:19px}.search{margin-left:0;width:100%}
  .search input{width:100%}.stats{width:100%}}
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>Skill Tree — Heva Online Qeon</h1>
    <p>Dibangun offline dari <b>skill_list.xtb</b>, <b>job_group.xtb</b>, dan
    <b>str_skill.xtb</b>. Arah panah: prasyarat → skill; label di garis adalah
    level skill prasyarat yang dibutuhkan. Hover untuk deskripsi, klik untuk tabel level.</p>
  </div>
  <nav class="classes" id="classes" aria-label="Class"></nav>
</header>
<section class="controls">
  <div class="tiers" id="tiers" aria-label="Tier"></div>
  <div class="search"><input id="search" type="search" placeholder="Cari skill / ID…" aria-label="Cari skill"></div>
  <span class="stats" id="stats"></span>
</section>
<div class="legend">
  <span><i class="l1"></i>Aktif</span>
  <span><i class="l2"></i>Pasif</span>
  <span><i class="l3"></i>Skill umum (prasyarat)</span>
  <span><i class="l4"></i>Tidak tersedia di tier terpilih</span>
</div>
<section class="common">
  <h2>Skill umum (semua kelas)</h2>
  <div class="hint">Skill `JG_RWHM_ALL` yang terbuka untuk semua kelas.</div>
  <div class="common-grid" id="common"></div>
</section>
<main>
  <div class="canvas-wrap" id="wrap">
    <div id="canvases"></div>
  </div>
</main>
<aside id="panel" aria-hidden="true">
  <div class="panel-head" id="panel-head"></div>
  <div class="panel-body" id="panel-body"></div>
</aside>
<div id="tooltip" role="tooltip"></div>
<script>
const DATA = __DATA__;
const NODE_W = 118, NODE_H = 126;
const state = {cls:"W", job:null, query:""};
const classOrder = ["R","W","H","M","S"];
const $ = (s)=>document.querySelector(s);
const esc = (s)=>String(s??"").replace(/[&<>"']/g,(c)=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const nameOf = (id)=>DATA.names[String(id).toLowerCase()] || id;
const levelNum = (id)=>DATA.levelNums[String(id).toLowerCase()];

function skillById(cls, id){
  const entry = DATA.classes[cls];
  return entry.skills.find((s)=>s.id===id);
}

function nodeHtml(skill, cls){
  const tier = skill.external ? "umum" : ("T" + (skillTier(cls, skill)||"?"));
  const lvl = skill.minLevel!=null ? ("Lv " + skill.minLevel) : "";
  const icon = skill.icon ? `<img src="${skill.icon}" alt="">` : "";
  return `<button class="node${skill.passive?" passive":""}${skill.external?" external":""}"
    data-id="${esc(skill.id)}" data-cls="${cls}" aria-label="${esc(skill.name)}"
    style="left:0;top:0">
    <span class="icon-wrap">${icon}</span>
    <span class="name">${esc(skill.name)}</span>
    <span class="meta"><span class="tier">${tier}</span><span class="lvl">${lvl}</span></span>
  </button>`;
}

function skillTier(cls, skill){
  const entry = DATA.classes[cls];
  let best = 9;
  for(const job of entry.jobs){
    if(skill.jobs.includes(job.id)) best = Math.min(best, job.tier);
  }
  return best===9 ? null : best;
}

function renderClasses(){
  $("#classes").innerHTML = classOrder.map((key)=>{
    const entry = DATA.classes[key];
    const icon = entry.jobs[0]?.icon ? `<img src="${entry.jobs[0].icon}" alt="">` : "";
    return `<button class="class-tab${key===state.cls?" active":""}" data-cls="${key}">${icon}<span>${esc(entry.title)}</span></button>`;
  }).join("");
  $("#classes").querySelectorAll(".class-tab").forEach((btn)=>{
    btn.addEventListener("click", ()=>{ state.cls=btn.dataset.cls; state.job=null; renderAll(); });
  });
}

function renderTiers(){
  const entry = DATA.classes[state.cls];
  const chips = [`<button class="chip${state.job===null?" active":""}" data-job="">Semua tier</button>`];
  for(const job of entry.jobs){
    chips.push(`<button class="chip${state.job===job.id?" active":""}" data-job="${job.id}">${esc(jobLabel(job))}</button>`);
  }
  $("#tiers").innerHTML = chips.join("");
  $("#tiers").querySelectorAll(".chip").forEach((btn)=>{
    btn.addEventListener("click", ()=>{ state.job=btn.dataset.job || null; renderAll(); });
  });
}

function jobLabel(job){
  return DATA.jobNames[job.id] || `${job.id} T${job.tier}`;
}

function renderCanvas(){
  const entry = DATA.classes[state.cls];
  const wrap = $("#canvases");
  if(!entry.skills.length){
    wrap.innerHTML = `<div class="empty"><strong>Belum ada baris skill untuk ${esc(entry.title)}.</strong>
      Tabel <code>skill_list.xtb</code> tidak punya skill dengan grup job kelas ini;
      yang tersedia hanya skill umum di atas. Baris job varian 2차승급 (nomor 1xxx)
      juga tidak punya skill sendiri.</div>`;
    return;
  }
  const {width,height} = entry.layout;
  const pos = entry.layout.nodes;
  const paths = entry.edges.map(([source,target,label])=>{
    const a = pos[source], b = pos[target];
    if(!a||!b) return "";
    const x1=a.x+NODE_W, y1=a.y+NODE_H/2, x2=b.x, y2=b.y+NODE_H/2;
    const c=(x2-x1)*0.55;
    const d=`M${x1},${y1} C${x1+c},${y1} ${x2-c},${y2} ${x2},${y2}`;
    const mx=(x1+x2)/2, my=(y1+y2)/2;
    return `<g data-edge="${esc(source)}|${esc(target)}">
      <path class="edge" d="${d}" marker-end="url(#arrow)"></path>
      <text class="edge-label" x="${mx}" y="${my-4}" text-anchor="middle">${esc(label)}</text>
    </g>`;
  }).join("");
  const nodes = entry.skills.map((skill)=>{
    const p = pos[skill.id];
    const html = nodeHtml(skill, state.cls);
    return p ? html.replace('style="left:0;top:0"', `style="left:${p.x}px;top:${p.y}px"`) : "";
  }).join("");
  wrap.innerHTML = `<div class="canvas" data-class="${state.cls}" style="width:${width}px;height:${height}px">
    <svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">
      <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 0 L 10 5 L 0 10 z" fill="rgba(216,178,90,.75)"></path></marker></defs>
      ${paths}
    </svg>
    <div class="nodes">${nodes}</div>
  </div>`;
  wrap.querySelectorAll(".node").forEach(bindNode);
  applyFilters();
}

function renderCommon(){
  $("#common").innerHTML = DATA.common.map((skill)=>nodeHtml(skill, state.cls)).join("");
  $("#common").querySelectorAll(".node").forEach((node)=>{
    node.style.position="relative";
    bindNode(node);
  });
}

function bindNode(node){
  node.addEventListener("mouseenter", (event)=>showTooltip(event.currentTarget));
  node.addEventListener("mousemove", moveTooltip);
  node.addEventListener("mouseleave", hideTooltip);
  node.addEventListener("focus", (event)=>showTooltip(event.currentTarget, true));
  node.addEventListener("blur", hideTooltip);
  node.addEventListener("click", ()=>openPanel(node.dataset.id, node.dataset.cls||state.cls));
}

function showTooltip(node, focus){
  const cls = node.dataset.cls || state.cls;
  const skill = skillById(cls, node.dataset.id) || DATA.common.find((s)=>s.id===node.dataset.id);
  if(!skill) return;
  const pre = [];
  for(const level of skill.levels){
    for(const p of level.pre) pre.push(`${nameOf(p)} Lv ${levelNum(p)??"?"}`);
  }
  const facts = [];
  if(skill.minLevel!=null) facts.push(`Butuh Lv ${skill.minLevel}${skill.maxLevel&&skill.maxLevel!==skill.minLevel?"–"+skill.maxLevel:""}`);
  facts.push(`${skill.levels.length} level`);
  const totalSp = skill.levels.reduce((a,l)=>a+(l.sp||0),0);
  if(totalSp) facts.push(`total ${totalSp} SP`);
  const tt = $("#tooltip");
  tt.innerHTML = `<div class="tt-name">${esc(skill.name)}</div>
    <span class="tt-id">${esc(skill.id)}</span>
    <div class="tt-meta">${skill.passive?"Pasif":"Aktif"} · ${esc(skill.group||"")}${skill.external?" · skill umum":""}</div>
    ${skill.desc?`<div class="tt-desc">${esc(skill.desc)}</div>`:""}
    <div class="tt-facts">${facts.map(esc).join(" · ")}</div>
    ${pre.length?`<div class="tt-pre">Prasyarat: ${esc([...new Set(pre)].join(", "))}</div>`:""}`;
  tt.classList.add("show");
  if(focus){
    const r = node.getBoundingClientRect();
    moveTooltip({clientX:r.left+r.width/2, clientY:r.top});
  }
}

function moveTooltip(event){
  const tt = $("#tooltip");
  const pad = 14;
  const w = tt.offsetWidth, h = tt.offsetHeight;
  let x = event.clientX + 16, y = event.clientY + 16;
  if(x + w > innerWidth - pad) x = event.clientX - w - 16;
  if(y + h > innerHeight - pad) y = event.clientY - h - 16;
  tt.style.left = Math.max(pad, x) + "px";
  tt.style.top = Math.max(pad, y) + "px";
}
function hideTooltip(){ $("#tooltip").classList.remove("show"); }

function openPanel(id, cls){
  const skill = skillById(cls, id) || DATA.common.find((s)=>s.id===id);
  if(!skill) return;
  const panel = $("#panel");
  $("#panel-head").innerHTML = `${skill.icon?`<img src="${skill.icon}" alt="">`:""}
    <div><h2>${esc(skill.name)}</h2><div class="sub">${esc(skill.id)}</div></div>
    <button class="panel-close" aria-label="Tutup">×</button>`;
  const rows = skill.levels.map((l)=>{
    const pre = l.pre.map((p)=>`${nameOf(p)} Lv ${levelNum(p)??"?"}`).join(", ") || "—";
    return `<tr><td>${l.l??"—"}</td><td>${l.req??"—"}</td><td>${l.sp??0}</td>
      <td>${l.mp??"—"}</td><td>${l.hp??"—"}</td><td>${l.cd? (l.cd/10).toLocaleString("id-ID")+" s":"—"}</td>
      <td>${esc(pre)}</td></tr>`;
  }).join("");
  $("#panel-body").innerHTML = `
    <p>${skill.desc?esc(skill.desc):"<span style='color:var(--muted)'>Tidak ada deskripsi.</span>"}</p>
    <div><span class="tag">${skill.passive?"Pasif":"Aktif"}</span>
      <span class="tag">${esc(skill.group||"—")}</span>
      ${skill.jobs.map((j)=>`<span class="tag">${esc(DATA.jobNames[j]||j)}</span>`).join("")}</div>
    <h3>Tabel level</h3>
    <table><thead><tr><th>Lv</th><th>Butuh Lv</th><th>SP</th><th>MP</th><th>HP</th><th>Cooldown</th><th>Prasyarat</th></tr></thead>
    <tbody>${rows}</tbody></table>`;
  panel.classList.add("open");
  panel.setAttribute("aria-hidden","false");
  $("#panel-head").querySelector(".panel-close").addEventListener("click", closePanel);
}
function closePanel(){
  $("#panel").classList.remove("open");
  $("#panel").setAttribute("aria-hidden","true");
}

function applyFilters(){
  const q = state.query.trim().toLowerCase();
  let shown = 0, total = 0;
  document.querySelectorAll(".node").forEach((node)=>{
    const cls = node.dataset.cls || state.cls;
    const skill = skillById(cls, node.dataset.id) || DATA.common.find((s)=>s.id===node.dataset.id);
    if(!skill) return;
    total++;
    const matches = !q || skill.name.toLowerCase().includes(q) || skill.id.toLowerCase().includes(q);
    let locked = false;
    if(state.job && !skill.external){
      const job = DATA.classes[state.cls].jobs.find((j)=>j.id===state.job);
      const isCommon = DATA.common.some((s)=>s.id===skill.id);
      locked = job && !isCommon && !skill.jobs.includes(job.id);
    }
    node.classList.toggle("locked", !!locked);
    node.classList.toggle("dim", !!q && !matches);
    node.classList.toggle("match", !!q && matches);
    if(matches) shown++;
  });
  const job = state.job ? DATA.classes[state.cls].jobs.find((j)=>j.id===state.job) : null;
  $("#stats").textContent = `${job?jobLabel(job)+" · ":""}${shown}/${total} skill`;
}

function highlightEdges(node){
  const id = node.dataset.id;
  document.querySelectorAll("[data-edge]").forEach((g)=>{
    const [a,b] = g.dataset.edge.split("|");
    const hot = a===id || b===id;
    g.querySelector(".edge").classList.toggle("hot", hot);
  });
}

function renderAll(){
  renderClasses(); renderTiers(); renderCommon(); renderCanvas();
  const wrap = $("#wrap");
  wrap.scrollLeft = 0; wrap.scrollTop = 0;
}

document.addEventListener("keydown",(e)=>{ if(e.key==="Escape"){ closePanel(); hideTooltip(); }});
$("#search").addEventListener("input",(e)=>{ state.query=e.target.value; applyFilters(); });
document.addEventListener("mouseover",(e)=>{ const n=e.target.closest?.(".node"); if(n) highlightEdges(n); });
document.addEventListener("mouseout",(e)=>{ const n=e.target.closest?.(".node"); if(n) highlightEdges({dataset:{id:"__none__"}}); });
renderAll();
</script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args()
    build(args.out, args.catalog)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
