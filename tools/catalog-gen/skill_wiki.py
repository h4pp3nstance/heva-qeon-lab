#!/usr/bin/env python3
"""Build the offline Qeon skill catalog and the per-class skill wiki.

All inputs are extracted client tables; no client, server, or runtime test is
needed. Everything in the wiki is read from these shipped files:

* ``data/skill_list.xtb`` — one row per skill level: learnable job group,
  required character level, SP cost, prerequisites, MP/HP cost, cooldown.
* ``data/job_group.xtb`` — ``JG_*`` group id -> job numbers (+ nested groups).
* ``data/job_list.xtb`` — ``JOB_*`` id -> job number, Korean comment name, SP
  bonus.
* ``localize/indonesia/str_skill.xtb`` — skill names/notes in five languages
  (Korean, English, Japanese, Chinese, Indonesian). Unlike the data tables its
  cells are UTF-16LE.
* ``localize/indonesia/str_basic.xtb`` — ``JOB_*`` class names in the same
  five-language layout.

The currency printed for a class skill is **Skill Point (SP)**. The table has
no gold column and the client messages (``STRID_NEED_SKILL_POINT``,
``STA_SKILL_POINT``) speak of skill points; gold is only read for item skills
(``heva_itemetc`` rows whose ``스킬 아이디`` column names an item scroll).

Usage:

    python3 -B qeon/tools/skill_wiki.py
    python3 -B qeon/tools/skill_wiki.py --check
    python3 -B qeon/tools/skill_wiki.py --tables qeon/work/tables \
        --out-json qeon/catalog/skill-catalog.json \
        --out-wiki docs/live-pembanding/wiki/skills
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server" / "hevalab"))
from interactive_server import read_xtb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "data"
DEFAULT_TABLES = Path(__file__).resolve().parents[2] / "qeon" / "work" / "tables"
DEFAULT_JSON = ROOT / "catalog" / "skill-catalog.json"
DEFAULT_WIKI = ROOT.parent / "docs" / "live-pembanding" / "wiki" / "skills"

SCHEMA = "qeon-skill-catalog/1"

# skill_list.xtb columns used here (0-based, as printed by xtb-inspect.ts).
C_ID, C_ICON, C_TYPE = 0, 1, 9
C_BASE, C_LEVEL, C_JOB_GROUP, C_REQ_LEVEL, C_SP = 11, 12, 13, 14, 15
C_PREREQ1, C_PREREQ2 = 17, 18
C_RANGE, C_AREA = 20, 21
C_COOLDOWN = 27
C_CONSUME = ((48, 49), (50, 51), (52, 53))
C_MAX_TARGETS = 64

# Ability numbers are shared by items and skills (heva_itemetc +0x10): a HP
# potion spends ability 21, a MP potion ability 23.
ABILITY_HP, ABILITY_MP = 21, 23

LANGUAGES = ("korean", "english", "japanese", "chinese", "indonesian")

CLASS_LINES = (
    ("wanderer", "R", "Wanderer (Novice)"),
    ("warrior", "W", "Warrior"),
    ("hunter", "H", "Hunter"),
    ("magician", "M", "Magician"),
    ("summoner", "S", "Summoner"),
)
CLASS_BY_PREFIX = {prefix: (slug, title) for slug, prefix, title in CLASS_LINES}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_xtb_localized(path: Path) -> dict:
    """Read a ``localize/indonesia/str_*.xtb`` table.

    The container matches ``interactive_server.read_xtb`` but every stored
    string is UTF-16LE with a trailing NUL, so it must not go through the
    EUC-KR decoder used for ``data/*.xtb``.
    """
    data = path.read_bytes()
    if data[:4] != b"xTB1":
        raise ValueError(f"not an XTB table: {path}")
    _, row_count, column_count = struct.unpack_from("<iii", data, 4)
    position = 20 + 2 * column_count + 2
    position += 2  # u16 unknown2
    position += 2 * (column_count - 1)  # per-column type words

    def read_string() -> str:
        nonlocal position
        length, = struct.unpack_from("<h", data, position)
        position += 2
        raw = data[position:position + length]
        position += length
        try:
            text = raw.decode("utf-16-le")
        except UnicodeDecodeError:
            text = raw.decode("utf-8", "replace")
        return text.rstrip("\x00")

    for _ in range(column_count):
        read_string()
    skip, = struct.unpack_from("<h", data, position)
    position += 2 + skip
    for _ in range(row_count - 2):
        read_string()
    rows = []
    for _ in range(row_count - 2):
        rows.append([read_string() for _ in range(column_count - 1)])
    return {"rows": rows}


def localized_languages(row: list[str]) -> dict | None:
    """Split one localized row into id + five (name, notes) pairs.

    ``str_skill`` rows are ``[End, ID, KR name, KR notes, ..., ID notes]``;
    ``str_basic`` adds one more trailing ``End``. The ID is the first cell that
    is neither empty nor ``End``; the ten cells after it are the five pairs.
    """
    start = None
    for index, cell in enumerate(row):
        if cell and cell != "End":
            start = index
            break
    if start is None or start + 11 > len(row):
        return None
    values = row[start:start + 11]
    record = {"id": values[0], "names": {}, "notes": {}}
    for language, offset in zip(LANGUAGES, range(1, 11, 2)):
        record["names"][language] = values[offset]
        record["notes"][language] = values[offset + 1]
    return record


def to_int(value: str) -> int | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def row_job_numbers(data: list[str]) -> list[int]:
    return [number for number in (to_int(data[i]) for i in range(1, 7)) if number]


def row_job_refs(data: list[str]) -> list[str]:
    return [data[i].strip() for i in range(7, 10) if data[i].strip()]


def build(tables: Path) -> dict:
    data_dir = tables / "data"
    localize = tables / "localize" / "indonesia"

    skills_raw = read_xtb(data_dir / "skill_list.xtb")
    groups_raw = read_xtb(data_dir / "job_group.xtb")
    jobs_raw = read_xtb(data_dir / "job_list.xtb")
    str_skill = read_xtb_localized(localize / "str_skill.xtb")
    str_basic = read_xtb_localized(localize / "str_basic.xtb")

    localized = {}
    for row in str_skill["rows"]:
        record = localized_languages(row)
        if record and record["id"] not in ("ID", "End"):
            localized[record["id"].casefold()] = record

    job_names = {}
    for row in str_basic["rows"]:
        record = localized_languages(row)
        if record and record["id"].startswith("JOB_"):
            job_names[record["id"]] = record

    raw_groups = {}
    for row in groups_raw["rows"]:
        group_id = row[0].strip()
        if not group_id:
            continue
        raw_groups[group_id] = {
            "job_numbers": row_job_numbers(row),
            "refs": row_job_refs(row),
        }

    resolved_groups: dict[str, set[int]] = {}

    def resolve(group_id: str, seen: frozenset[str] = frozenset()) -> set[int]:
        if group_id in resolved_groups:
            return resolved_groups[group_id]
        if group_id in seen or group_id not in raw_groups:
            return set()
        entry = raw_groups[group_id]
        numbers = set(entry["job_numbers"])
        for ref in entry["refs"]:
            numbers |= resolve(ref, seen | {group_id})
        resolved_groups[group_id] = numbers
        return numbers

    for group_id in raw_groups:
        resolve(group_id)

    jobs = {}
    job_order = []
    for row in jobs_raw["rows"]:
        job_id = row[0].strip()
        if not job_id or job_id == "NO_JOB":
            continue
        job_number = to_int(row[1])
        if job_number is None:
            continue
        prefix = job_id.split("_")[1] if "_" in job_id else ""
        name_record = job_names.get(job_id, {"names": {}, "notes": {}})
        jobs[job_id] = {
            "id": job_id,
            "job_number": job_number,
            "class_line": prefix,
            "sp_bonus": to_int(row[8]),
            "name_korean": "",
            "names": name_record["names"],
        }
        job_order.append(job_id)
    # job_list row comments are not exposed by read_xtb; re-read with a light
    # parser to keep the authored Korean names.
    korean_names = read_job_comments(data_dir / "job_list.xtb")
    for job_id, job in jobs.items():
        job["name_korean"] = korean_names.get(job_id, "")

    job_number_to_jobs: dict[int, list[str]] = {}
    for job_id, job in jobs.items():
        job_number_to_jobs.setdefault(job["job_number"], []).append(job_id)

    levels_by_skill: dict[str, list[dict]] = {}
    skill_ids: dict[str, str] = {}
    for row in skills_raw["rows"]:
        skill_id = row[C_ID].strip()
        if not skill_id:
            continue
        base_id = row[C_BASE].strip() or skill_id
        key = base_id.casefold()
        skill_ids[key] = base_id
        job_group = row[C_JOB_GROUP].strip() or None
        consumes = {}
        for number_index, value_index in C_CONSUME:
            number = to_int(row[number_index])
            value = to_int(row[value_index])
            if number is not None and value is not None:
                consumes[number] = value
        levels_by_skill.setdefault(key, []).append({
            "id": skill_id,
            "icon": row[C_ICON].strip(),
            "level": to_int(row[C_LEVEL]),
            "req_level": to_int(row[C_REQ_LEVEL]),
            "sp": to_int(row[C_SP]) or 0,
            "job_group": job_group,
            "prerequisites": [value for value in
                              (row[C_PREREQ1].strip(), row[C_PREREQ2].strip())
                              if value],
            "type_code": to_int(row[C_TYPE]),
            "mp": consumes.get(ABILITY_MP),
            "hp": consumes.get(ABILITY_HP),
            "cooldown_ticks": to_int(row[C_COOLDOWN]),
            "range": to_int(row[C_RANGE]),
            "area": to_int(row[C_AREA]),
            "max_targets": to_int(row[C_MAX_TARGETS]),
        })

    prerequisite_names = {}
    level_to_base = {}
    for key, levels in levels_by_skill.items():
        for level in levels:
            level_to_base[level["id"].casefold()] = key
            prerequisite_names[level["id"].casefold()] = (key, level["level"])

    reverse: dict[str, list[dict]] = {}
    for key, levels in levels_by_skill.items():
        for level in levels:
            for prerequisite in level["prerequisites"]:
                required_base = level_to_base.get(prerequisite.casefold())
                if required_base is None:
                    continue
                reverse.setdefault(required_base, []).append({
                    "skill": key,
                    "level": level["level"],
                    "via_level": prerequisite_names[prerequisite.casefold()][1],
                })

    class_of_job_number = {}
    for number, job_ids in job_number_to_jobs.items():
        for job_id in job_ids:
            prefix = jobs[job_id]["class_line"]
            if prefix in CLASS_BY_PREFIX:
                class_of_job_number.setdefault(number, set()).add(prefix)

    skills = []
    for key, levels in sorted(levels_by_skill.items()):
        base_id = skill_ids[key]
        level_types = {level["type_code"] for level in levels}
        passive = level_types == {1}
        levels_sorted = sorted(levels, key=lambda item: (
            item["level"] if item["level"] is not None else 9999, item["id"]))
        primary = levels_sorted[0]
        job_group = primary["job_group"]
        job_groups = sorted({level["job_group"] for level in levels
                             if level["job_group"]})
        job_numbers = sorted(resolved_groups.get(job_group, set())) if job_group else []
        job_ids = sorted({job_id for number in job_numbers
                          for job_id in job_number_to_jobs.get(number, [])})
        record = localized.get(key, {"names": {}, "notes": {}})
        skills.append({
            "id": base_id,
            "icon": next((level["icon"] for level in levels_sorted if level.get("icon")), ""),
            "names": {
                "indonesian": record["names"].get("indonesian") or "",
                "english": record["names"].get("english") or "",
                "korean": record["names"].get("korean") or "",
                "japanese": record["names"].get("japanese") or "",
                "chinese": record["names"].get("chinese") or "",
            },
            "notes": {
                "indonesian": record["notes"].get("indonesian") or "",
                "english": record["notes"].get("english") or "",
            },
            "passive": passive,
            "admin": base_id.casefold().startswith("sk_gm_"),
            "internal": not any(record["names"].values()),
            "type_codes": sorted(code for code in level_types if code is not None),
            "job_group": job_group,
            "job_groups": job_groups,
            "job_numbers": job_numbers,
            "job_ids": job_ids,
            "class_lines": sorted({jobs[job_id]["class_line"] for job_id in job_ids
                                   if jobs[job_id]["class_line"] in CLASS_BY_PREFIX}),
            "level_count": len(levels_sorted),
            "levels": levels_sorted,
            "unlocks": [
                {"skill": skill_ids[unlock["skill"]],
                 "level": unlock["level"],
                 "via_level": unlock["via_level"]}
                for unlock in sorted(
                    reverse.get(base_id.casefold(), []),
                    key=lambda item: (item["skill"], item["level"] or 0))
            ],
        })

    # Resolve each skill's class assignment: common, class-wide, or the first
    # tier (lowest job number) of its single class line.
    for skill in skills:
        prefixes = set(skill["class_lines"])
        if len(prefixes) >= 4:
            skill["section"] = {"kind": "common", "class": None, "tier": None}
        elif len(prefixes) == 1:
            prefix = next(iter(prefixes))
            # 2차승급 cosmetic job numbers (1xxx) carry no skill rows of their
            # own; keep them out of the class-wide test.
            class_numbers = sorted({jobs[job_id]["job_number"] for job_id in jobs
                                    if jobs[job_id]["class_line"] == prefix
                                    and jobs[job_id]["job_number"] < 1000})
            resolved = set(skill["job_numbers"])
            if resolved and set(class_numbers).issubset(resolved):
                skill["section"] = {"kind": "class", "class": prefix, "tier": None}
            else:
                tiers = [number for number in resolved if number in class_numbers]
                first = min(tiers) if tiers else None
                skill["section"] = {"kind": "tier", "class": prefix, "tier": first}
        else:
            skill["section"] = {"kind": "cross", "class": None, "tier": None}

    sources = {}
    for path in (data_dir / "skill_list.xtb", data_dir / "job_group.xtb",
                 data_dir / "job_list.xtb", localize / "str_skill.xtb",
                 localize / "str_basic.xtb", data_dir / "heva_itemetc.xtb"):
        try:
            key = str(path.relative_to(ROOT.parent))
        except ValueError:
            key = str(path)
        sources[key] = {
            "sha256": sha256(path),
            "bytes": path.stat().st_size,
        }

    # Item scrolls carry a skill id in ``heva_itemetc`` column 16 and a gold
    # shop price in column 8. They are not class skills, but they are the only
    # place gold buys a skill, so list the ones that resolve to skill_list rows.
    base_keys = {skill["id"].casefold() for skill in skills}
    item_skills = []
    item_table = read_xtb(data_dir / "heva_itemetc.xtb")
    for row in item_table["rows"]:
        skill_id = row[16].strip() if len(row) > 16 else ""
        if not skill_id or skill_id.casefold() not in base_keys:
            continue
        item_skills.append({
            "item": row[0].strip(),
            "skill": skill_id,
            "price": to_int(row[8]),
            "req_level": to_int(row[5]),
            "stack": to_int(row[9]),
        })
    item_skills.sort(key=lambda entry: (entry["item"].casefold(), entry["skill"].casefold()))

    return {
        "schema": SCHEMA,
        "sources": sources,
        "languages": list(LANGUAGES),
        "class_lines": [
            {"slug": slug, "prefix": prefix, "title": title}
            for slug, prefix, title in CLASS_LINES
        ],
        "jobs": [jobs[job_id] for job_id in job_order],
        "job_groups": {
            group_id: {
                "job_numbers": sorted(resolved_groups.get(group_id, set())),
                "refs": raw_groups[group_id]["refs"],
            }
            for group_id in sorted(raw_groups)
        },
        "skills": skills,
        "item_skills": item_skills,
    }


def read_job_comments(path: Path) -> dict[str, str]:
    """Return ``JOB_ID -> authored Korean comment`` from job_list.xtb."""
    data = path.read_bytes()
    _, row_count, column_count = struct.unpack_from("<iii", data, 4)
    position = 20 + 2 * column_count + 2
    position += 2 + 2 * (column_count - 1)

    def read_string(decode: str = "euc-kr") -> str:
        nonlocal position
        length, = struct.unpack_from("<h", data, position)
        position += 2
        raw = data[position:position + length]
        position += length
        return raw.decode(decode, "replace")

    for _ in range(column_count):
        read_string()
    skip, = struct.unpack_from("<h", data, position)
    position += 2 + skip
    comments = [read_string() for _ in range(row_count - 2)]
    job_ids = []
    for _ in range(row_count - 2):
        job_ids.append(read_string())
        for _ in range(column_count - 2):
            read_string()
    return {job_id.strip(): comment for job_id, comment in zip(job_ids, comments)
            if job_id.strip()}


def skill_display_name(skill: dict) -> str:
    for language in ("indonesian", "english", "korean"):
        if skill["names"].get(language):
            return skill["names"][language]
    return skill["id"]


def skill_min_level(skill: dict) -> int:
    levels = [level["req_level"] for level in skill["levels"]
              if level["req_level"] is not None]
    return min(levels) if levels else 9999


def job_label(job: dict) -> str:
    name = job["names"].get("indonesian") or job["name_korean"] or job["id"]
    if not job["names"].get("indonesian"):
        # The 2차승급 job rows have no str_basic entry; the authored comment is
        # shaped like "법사3차-2-ArchMage(2차승급)", so keep the Latin name.
        match = re.search(r"-([A-Za-z][A-Za-z0-9 _]*)(?:\(|$)", job["name_korean"])
        if match:
            suffix = " (2차승급)" if "2차승급" in job["name_korean"] else ""
            name = match.group(1).strip() + suffix
    return f"{name} ({job['id']}, job {job['job_number']})"


def render_skill(skill: dict, jobs_by_id: dict[str, dict],
                 skills_by_id: dict[str, dict],
                 level_index: dict[str, tuple[dict, dict]]) -> list[str]:
    name = skill_display_name(skill)
    english = skill["names"].get("english") or ""
    korean = skill["names"].get("korean") or ""
    heading = f"### {name} — `{skill['id']}`"
    lines = [heading, ""]
    if english and english != name:
        lines.append(f"**Nama Inggris:** {english}  ")
    if korean:
        lines.append(f"**Nama Korea:** {korean}  ")
    kind = "Pasif" if skill["passive"] else "Aktif"
    types = ", ".join(str(code) for code in skill["type_codes"])
    lines.append(f"**Tipe:** {kind} (kode {types or '-'})  ")
    group = skill["job_group"] or "-"
    prefixes = {jobs_by_id[job_id]["class_line"] for job_id in skill["job_ids"]
                if job_id in jobs_by_id}
    if len(prefixes) >= len({prefix for _, prefix, _ in CLASS_LINES}):
        applicable = "semua kelas"
    else:
        applicable = ", ".join(
            jobs_by_id[job_id]["names"].get("indonesian")
            or jobs_by_id[job_id]["name_korean"] or job_id
            for job_id in skill["job_ids"]) or "-"
    lines.append(f"**Grup job:** `{group}` — berlaku untuk {applicable}  ")
    job_groups = skill.get("job_groups") or []
    if len(job_groups) > 1:
        ranges = []
        for level in skill["levels"]:
            current = level.get("job_group")
            if ranges and ranges[-1][0] == current:
                ranges[-1][2] = level["level"]
            else:
                ranges.append([current, level["level"], level["level"]])
        summary = ", ".join(
            f"Lv {start}–{end} = `{current}`" if start != end
            else f"Lv {start} = `{current}`"
            for current, start, end in ranges)
        lines.append(f"**Grup per level:** {summary}  ")
    lines.append(f"**Jumlah level:** {skill['level_count']}")
    lines.append("")

    description = skill["notes"].get("indonesian") or skill["notes"].get("english") or ""
    if description:
        lines.append("**Deskripsi (klien Indonesia):**")
        lines.append("")
        for paragraph in re.split(r"\s*\n\s*", description.strip()):
            if paragraph:
                lines.append(f"> {paragraph}")
        lines.append("")

    has_mp = any(level["mp"] is not None for level in skill["levels"])
    has_hp = any(level["hp"] is not None for level in skill["levels"])
    varies = len(job_groups) > 1
    header = ["Lv", "Butuh Lv", "SP"]
    if varies:
        header.append("Grup")
    if has_mp:
        header.append("MP")
    if has_hp:
        header.append("HP")
    header += ["Prasyarat", "Cooldown"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join("---" for _ in header) + "|")
    for level in skill["levels"]:
        prerequisites = []
        for prerequisite in level["prerequisites"]:
            found = level_index.get(prerequisite.casefold())
            if found is not None:
                target, target_level = found
                label = skill_display_name(target)
                prerequisites.append(
                    f"{label} Lv {target_level['level']}")
            else:
                prerequisites.append(prerequisite)
        row = [
            str(level["level"]) if level["level"] is not None else "-",
            str(level["req_level"]) if level["req_level"] is not None else "-",
            str(level["sp"]),
        ]
        if varies:
            row.append((level.get("job_group") or "-").removeprefix("JG_"))
        if has_mp:
            row.append(str(level["mp"]) if level["mp"] is not None else "-")
        if has_hp:
            row.append(str(level["hp"]) if level["hp"] is not None else "-")
        row.append(", ".join(prerequisites) or "-")
        cooldown = level["cooldown_ticks"]
        row.append(f"{cooldown / 10:g} s" if cooldown else "-")
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    if skill["unlocks"]:
        unlocks = []
        for unlock in skill["unlocks"]:
            target = skills_by_id.get(unlock["skill"].casefold())
            label = skill_display_name(target) if target else unlock["skill"]
            unlocks.append(
                f"{label} (Lv {unlock['level']}) setelah Lv {unlock['via_level']}")
        lines.append(f"**Membuka:** {', '.join(unlocks)}")
        lines.append("")
    return lines


def render_wiki(catalog: dict) -> dict[str, str]:
    jobs_by_id = {job["id"]: job for job in catalog["jobs"]}
    skills_by_id = {skill["id"].casefold(): skill for skill in catalog["skills"]}
    level_index = {}
    for skill in catalog["skills"]:
        for level in skill["levels"]:
            level_index[level["id"].casefold()] = (skill, level)
    class_skills = {}
    for skill in catalog["skills"]:
        if skill.get("admin") or skill.get("internal"):
            continue
        section = skill.get("section") or {}
        if section.get("kind") == "common":
            class_skills.setdefault("common", []).append(skill)
        elif section.get("kind") == "class":
            class_skills.setdefault(f"class:{section['class']}", []).append(skill)
        elif section.get("kind") == "tier":
            class_skills.setdefault(
                f"tier:{section['class']}:{section['tier']}", []).append(skill)
        elif section.get("kind") == "cross":
            for prefix in skill["class_lines"]:
                class_skills.setdefault(f"cross:{prefix}", []).append(skill)

    def sort_key(skill: dict) -> tuple:
        return (skill_min_level(skill), skill_display_name(skill).casefold(),
                skill["id"].casefold())

    pages = {}
    index_rows = []
    for slug, prefix, title in CLASS_LINES:
        class_jobs = sorted(
            (job for job in catalog["jobs"] if job["class_line"] == prefix),
            key=lambda job: job["job_number"])
        lines = [f"# Skill — {title}", ""]
        lines.append("Dibuat dari tabel klien Qeon (`skill_list.xtb`, "
                     "`job_group.xtb`, `job_list.xtb`, `str_skill.xtb`). "
                     "Mata uang skill adalah **Skill Point (SP)**, bukan gold; "
                     "lihat `README.md` untuk metode dan batasan.")
        lines.append("")
        lines.append("## Pohon kelas")
        lines.append("")
        for job in class_jobs:
            suffix = (" — varian 2차승급, tanpa baris skill sendiri"
                      if job["job_number"] >= 1000 else "")
            lines.append(f"- {job_label(job)} — SP bonus job: "
                         f"{job['sp_bonus'] if job['sp_bonus'] is not None else '-'}"
                         f"{suffix}")
        lines.append("")

        sections = []
        common = class_skills.get("common", [])
        if common:
            sections.append(("Skill umum (semua kelas)", common))
        own = class_skills.get(f"class:{prefix}", [])
        if own:
            sections.append((f"Skill {title} — semua tingkatan", own))
        cross = class_skills.get(f"cross:{prefix}", [])
        if cross:
            sections.append(("Skill lintas kelas", cross))
        for job in class_jobs:
            tier = class_skills.get(f"tier:{prefix}:{job['job_number']}", [])
            if tier:
                sections.append((f"Terbuka di {job_label(job)}", tier))

        for heading, skills in sections:
            lines.append(f"## {heading}")
            lines.append("")
            inherited = (heading.startswith("Terbuka di")
                         or "semua tingkatan" in heading)
            if inherited:
                lines.append("Skill di bagian ini tetap dapat dipakai pada "
                             "tingkatan berikutnya.")
                lines.append("")
            for skill in sorted(skills, key=sort_key):
                lines.extend(render_skill(skill, jobs_by_id, skills_by_id,
                                          level_index))
        pages[f"{slug}.md"] = "\n".join(lines).rstrip() + "\n"
        index_rows.append((
            title, slug,
            sum(1 for job in class_jobs if job["job_number"] < 1000),
            len(common) + len(own) + len(cross) +
            sum(len(class_skills.get(f"tier:{prefix}:{job['job_number']}", []))
                for job in class_jobs)))

    lines = ["# Wiki Skill Heva Online Qeon", ""]
    lines.append("Katalog skill per kelas yang dibangun **sepenuhnya offline** "
                 "dari tabel klien Qeon yang sudah diekstrak. Tidak ada data "
                 "yang dikarang: setiap angka berasal dari `skill_list.xtb`, "
                 "dan teks dari file lokalisasi Indonesia bawaan klien.")
    lines.append("")
    lines.append("**Versi interaktif:** [`../skills-html/index.html`]"
                 "(../skills-html/index.html) — skill tree dengan ikon asli, "
                 "hover deskripsi, dan panel tabel level.")
    lines.append("")
    lines.append("## Halaman kelas")
    lines.append("")
    lines.append("| Kelas | Halaman | Job | Skill (unik per halaman) |")
    lines.append("|---|---|---:|---:|")
    for title, slug, job_count, skill_count in index_rows:
        lines.append(f"| {title} | [{slug}.md]({slug}.md) | {job_count} | {skill_count} |")
    lines.append("")
    lines.append("## Sumber data")
    lines.append("")
    lines.append("| File | Isi |")
    lines.append("|---|---|")
    lines.append("| `data/skill_list.xtb` | 1 baris per level skill: job group, "
                 "level karakter, SP, prasyarat, MP/HP, cooldown |")
    lines.append("| `data/job_group.xtb` | grup `JG_*` → nomor job + grup bersarang |")
    lines.append("| `data/job_list.xtb` | `JOB_*` → nomor job, nama Korea, bonus SP |")
    lines.append("| `localize/indonesia/str_skill.xtb` | nama + deskripsi skill "
                 "dalam 5 bahasa (sel UTF-16LE) |")
    lines.append("| `localize/indonesia/str_basic.xtb` | nama kelas `JOB_*` |")
    lines.append("")
    lines.append("## Cara membaca")
    lines.append("")
    lines.append("- **Butuh Lv** = level karakter minimum untuk menaikkan skill ke "
                 "level tersebut (`가능 레벨`).")
    lines.append("- **SP** = Skill Point yang dihabiskan (`소모스킬포인트`). "
                 "Ini mata uang skill; tidak ada kolom gold untuk skill kelas.")
    lines.append("- **Prasyarat** = skill yang harus sudah dimiliki sebelum level "
                 "itu bisa diambil (`선행필요스킬1/2`).")
    lines.append("- **Membuka** = kebalikan prasyarat: skill lain yang memakai "
                 "skill ini sebagai syarat.")
    lines.append("- **MP/HP** = biaya pakai; nomor ability 23 = MP dan 21 = HP "
                 "diverifikasi lewat baris potion di `heva_itemetc.xtb`.")
    lines.append("- **Cooldown** = `쿨타임시간` dalam satuan 0,1 detik.")
    lines.append("")
    lines.append("## Catatan dan batasan")
    lines.append("")
    lines.append("- Skill kelas dibeli dengan **SP**, bukan gold. Gold hanya "
                 "relevan untuk skill dari item/scroll (`heva_itemetc` kolom "
                 "`스킬 아이디`), mis. `scroll_sk_HealScroll_S1` seharga 5000; "
                 "item itu bukan bagian pohon skill kelas.")
    lines.append("- Kode tipe skill selain `1 = pasif` belum dipetakan; wiki "
                 "menampilkan kode mentahnya.")
    lines.append("- Skill admin/GM (`sk_GM_*`) tidak ditampilkan di halaman "
                 "kelas; barisnya tetap ada di `qeon/catalog/skill-catalog.json` "
                 "dengan penanda `admin: true`.")
    lines.append("- Skill internal tanpa nama di kelima bahasa (mis. "
                 "`Sk_s_Check_SummonTime_*`) juga disembunyikan; penandanya "
                 "`internal: true` di JSON.")
    lines.append("- Job varian `2차승급` (nomor 1xxx) tidak punya baris skill "
                 "sendiri di `skill_list.xtb`; skill mereka kemungkinan diwarisi "
                 "dari job sebelumnya — belum diuji runtime.")
    lines.append("- Nilai di tabel klien adalah data klien; otoritas server asli "
                 "belum dibuktikan.")
    lines.append("")
    scrolls = [entry for entry in catalog.get("item_skills", [])
               if entry["skill"].casefold().startswith("sk_item_")]
    dances = [entry for entry in catalog.get("item_skills", [])
              if entry["skill"].casefold().startswith("dance_motion_")]
    if scrolls:
        lines.append("## Skill dari item (dibeli dengan gold)")
        lines.append("")
        lines.append("Baris di bawah adalah **skill scroll** dari "
                     "`heva_itemetc.xtb` (kolom `스킬 아이디`), bukan pohon "
                     "skill kelas. Harga di kolom `상점가격` adalah gold.")
        lines.append("")
        lines.append("| Item | Skill ID | Harga gold | Butuh Lv |")
        lines.append("|---|---|---:|---:|")
        for entry in scrolls:
            price = entry["price"] if entry["price"] is not None else "-"
            req = entry["req_level"] if entry["req_level"] is not None else "-"
            lines.append(f"| `{entry['item']}` | `{entry['skill']}` | {price} | {req} |")
        lines.append("")
        if dances:
            lines.append(f"Selain itu ada {len(dances)} buku emote/dance "
                         "(`SB_DANCE_*`, `CHSH_SB_*`) yang juga dibeli dengan "
                         "gold; bukan skill tempur.")
            lines.append("")
    lines.append("## Regenerasi")
    lines.append("")
    lines.append("```sh")
    lines.append("python3 -B qeon/tools/skill_wiki.py")
    lines.append("```")
    lines.append("")
    pages["README.md"] = "\n".join(lines).rstrip() + "\n"
    return pages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", type=Path, default=DEFAULT_TABLES)
    parser.add_argument("--out-json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--out-wiki", type=Path, default=DEFAULT_WIKI)
    parser.add_argument("--check", action="store_true",
                        help="validate sources and print stats without writing")
    args = parser.parse_args()

    required = [args.tables / "data" / name for name in
                ("skill_list.xtb", "job_group.xtb", "job_list.xtb")]
    required += [args.tables / "localize" / "indonesia" / name
                 for name in ("str_skill.xtb", "str_basic.xtb")]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        print("missing tables:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 2

    catalog = build(args.tables)
    with_class = [skill for skill in catalog["skills"] if skill["job_group"]]
    localized_count = sum(1 for skill in catalog["skills"]
                          if skill["names"]["indonesian"])
    stats = {
        "skills": len(catalog["skills"]),
        "skills_with_job_group": len(with_class),
        "skills_with_indonesian_name": localized_count,
        "jobs": len(catalog["jobs"]),
        "job_groups": len(catalog["job_groups"]),
        "levels": sum(skill["level_count"] for skill in catalog["skills"]),
    }
    print(json.dumps(stats, indent=2, sort_keys=True))
    if args.check:
        return 0

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(catalog, indent=2, ensure_ascii=False, sort_keys=False) + "\n",
        encoding="utf-8")
    pages = render_wiki(catalog)
    args.out_wiki.mkdir(parents=True, exist_ok=True)
    for name, text in sorted(pages.items()):
        (args.out_wiki / name).write_text(text, encoding="utf-8")
    print(f"wrote {args.out_json} and {len(pages)} wiki pages in {args.out_wiki}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
