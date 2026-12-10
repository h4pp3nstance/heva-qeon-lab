"""SQLite profile backend (Fase 7a shadow mode).

Implements the same load/save whole-state contract as the JSON store
(``ProfileStore`` protocol) so Persistence, handlers, and golden stay
untouched while the backend is shadowed behind
``HEVALAB_PROFILE_BACKEND=sqlite`` (default remains json).

Schema v1 is the lossless-normalised design from the plan review:
presence flags preserve the JSON absent-vs-present-empty distinction
that entry patching depends on, ``gold``/``cash``/``sp`` are nullable
(NULL = absent), header/items/position stay opaque blobs, and worn
entries fold into ``character_items`` container ``'worn'`` with a
kind column plus a separate appearance mask on the world row.

Writes are whole-state replacements in one ``BEGIN IMMEDIATE``
transaction for this shadow phase. Per-action narrow transactions
are Fase 7b, once the transactional semantics decision lands on top
of the Wallet/Inventory services. ``cutover_marker`` in db_meta flips
to 1 on the first save after migration and defines the rollback
boundary (before it: just restore the JSON file; after it: export).
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from .profile_store import JsonProfileStore, load_state

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS db_meta (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  schema_version INTEGER NOT NULL,
  source_state_version INTEGER NOT NULL,
  migrated_from_sha256 TEXT,
  cutover_marker INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS characters (
  id INTEGER PRIMARY KEY CHECK (id BETWEEN 0 AND 4294967295),
  list_order INTEGER NOT NULL UNIQUE,
  name TEXT NOT NULL UNIQUE,
  level INTEGER NOT NULL CHECK (level BETWEEN 0 AND 65535),
  header BLOB NOT NULL CHECK (length(header) = 16),
  items  BLOB NOT NULL CHECK (length(items) = 108)
);
CREATE TABLE IF NOT EXISTS character_worlds (
  character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
  gold INTEGER CHECK (gold >= 0),
  cash INTEGER CHECK (cash BETWEEN 0 AND 4294967295),
  exp  INTEGER NOT NULL DEFAULT 0 CHECK (exp >= 0),
  sp   INTEGER CHECK (sp >= 0),
  map_id INTEGER,
  position BLOB CHECK (position IS NULL OR length(position) = 8),
  appearance INTEGER NOT NULL DEFAULT 0,
  has_bag INTEGER NOT NULL DEFAULT 0 CHECK (has_bag IN (0,1)),
  has_cash INTEGER NOT NULL DEFAULT 0 CHECK (has_cash IN (0,1)),
  has_headers INTEGER NOT NULL DEFAULT 0 CHECK (has_headers IN (0,1)),
  has_clone_worn INTEGER NOT NULL DEFAULT 0 CHECK (has_clone_worn IN (0,1)),
  has_clone_storage INTEGER NOT NULL DEFAULT 0 CHECK (has_clone_storage IN (0,1)),
  has_owned_skills INTEGER NOT NULL DEFAULT 0 CHECK (has_owned_skills IN (0,1))
);
CREATE TABLE IF NOT EXISTS character_items (
  character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
  container TEXT NOT NULL CHECK (container IN
    ('bag','cash','clone_worn','clone_storage','bag_header','worn','worn_bag','worn_cash')),
  slot INTEGER NOT NULL CHECK (slot >= 0),
  item_type INTEGER NOT NULL CHECK (item_type BETWEEN 0 AND 63),
  content INTEGER NOT NULL CHECK (content BETWEEN 0 AND 16383),
  count INTEGER NOT NULL CHECK (count BETWEEN 0 AND 4294967295),
  value8 INTEGER NOT NULL CHECK (value8 BETWEEN 0 AND 4294967295),
  unique_ INTEGER NOT NULL CHECK (unique_ BETWEEN 0 AND 4294967295),
  payload INTEGER NOT NULL CHECK (payload BETWEEN 0 AND 4294967295),
  kind TEXT CHECK (kind IS NULL OR kind IN ('costume','pet')),
  PRIMARY KEY (character_id, container, slot)
);
CREATE TABLE IF NOT EXISTS character_skills (
  character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL,
  skill_row INTEGER NOT NULL CHECK (skill_row BETWEEN 0 AND 65535),
  PRIMARY KEY (character_id, seq),
  UNIQUE (character_id, skill_row)
);
CREATE TABLE IF NOT EXISTS character_quests_active (
  character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
  slot INTEGER NOT NULL CHECK (slot BETWEEN 0 AND 19),
  quest_row INTEGER NOT NULL,
  ready INTEGER NOT NULL DEFAULT 0 CHECK (ready IN (0,1)),
  PRIMARY KEY (character_id, slot)
);
CREATE TABLE IF NOT EXISTS character_vitals (
  character_id INTEGER PRIMARY KEY REFERENCES characters(id) ON DELETE CASCADE,
  hp INTEGER NOT NULL, mp INTEGER NOT NULL,
  max_hp INTEGER NOT NULL, max_mp INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS character_quests_completed (
  character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
  quest_row INTEGER NOT NULL,
  PRIMARY KEY (character_id, quest_row)
);
"""

_WORLD_KEYS = {
    "vitals",
    "gold", "cash", "exp", "sp", "map_id", "position", "appearance",
    "headers", "slots", "cash_slots", "clone_worn", "clone_storage",
    "owned_skills", "quests", "worn",
}
_CHARACTER_KEYS = {"id", "name", "level", "header", "items", "world"}
_CONTAINER_OF = {
    "slots": "bag", "cash_slots": "cash", "clone_worn": "clone_worn",
    "clone_storage": "clone_storage",
}
_ENTRY_REQUIRED = ("type", "content", "count")
_ENTRY_DEFAULTS = {"value8": 0, "unique": 0, "payload": 0}
_ZERO_ENTRY = {"type": 0, "content": 0, "count": 0,
               "value8": 0, "unique": 0, "payload": 0}


def validate_state_for_import(state: dict) -> None:
    """Strict importer validation on top of the tolerant JSON loader.

    The JSON loader accepts out-of-range ints (masked at encode time)
    and preserves unknown keys; the DB cannot. Fail loudly with the
    offending path instead of clamping or dropping silently.
    """
    if state.get("version") != 3:
        raise ValueError(f"importer expects state v3, got {state.get('version')!r}")
    names = set()
    for ci, character in enumerate(state["characters"]):
        where = f"characters[{ci}]"
        unknown = set(character) - _CHARACTER_KEYS
        if unknown:
            raise ValueError(f"{where}: unknown keys {sorted(unknown)}")
        if character["name"] in names:
            raise ValueError(f"{where}: duplicate character name {character['name']!r}")
        names.add(character["name"])
        if not 0 <= int(character["id"]) <= 0xFFFFFFFF:
            raise ValueError(f"{where}: id out of u32 range")
        if not 0 <= int(character["level"]) <= 0xFFFF:
            raise ValueError(f"{where}: level out of u16 range")
        world = character.get("world")
        if world is None:
            continue
        unknown = set(world) - _WORLD_KEYS
        if unknown:
            raise ValueError(f"{where}.world: unknown keys {sorted(unknown)}")
        for key, container in _CONTAINER_OF.items():
            for slot, entry in (world.get(key) or {}).items():
                _validate_entry(entry, f"{where}.world.{key}[{slot}]")
        for idx, entry in enumerate(world.get("headers") or []):
            _validate_entry(entry, f"{where}.world.headers[{idx}]")
        for slot, entry in (world.get("worn") or {}).items() \
                if isinstance(world.get("worn"), dict) else ():
            _validate_entry(entry, f"{where}.world.worn[{slot}]")
        vitals = world.get("vitals")
        if vitals is not None:
            if not isinstance(vitals, dict) or set(vitals) - {"hp", "mp", "max_hp", "max_mp"}:
                raise ValueError(f"{where}.world.vitals: unknown or malformed vitals")
            for vk, vv in vitals.items():
                if not isinstance(vv, int) or not 0 <= vv <= 0xFFFFFFFF:
                    raise ValueError(f"{where}.world.vitals.{vk}: out of u32 range")
            for required in ("hp", "mp", "max_hp", "max_mp"):
                if required not in vitals:
                    raise ValueError(f"{where}.world.vitals: misses {required!r}")
        skills = world.get("owned_skills") or []
        if len(set(skills)) != len(skills):
            raise ValueError(f"{where}.world.owned_skills: duplicate skill rows")
        quests = world.get("quests") or {}
        if set(quests) - {"active", "completed"}:
            raise ValueError(f"{where}.world.quests: unknown keys {sorted(set(quests) - {'active', 'completed'})}")


def _validate_entry(entry, where: str) -> None:
    if not isinstance(entry, dict):
        raise ValueError(f"{where}: entry must be an object")
    for key in _ENTRY_REQUIRED:
        if key not in entry:
            raise ValueError(f"{where}: entry misses {key!r}")
    ranges = {"type": (0, 63), "content": (0, 16383)}
    for key, val in entry.items():
        if key in ranges:
            lo, hi = ranges[key]
            if not isinstance(val, int) or not lo <= val <= hi:
                raise ValueError(f"{where}.{key}: out of codec range {lo}..{hi}")
        elif key in ("count", *_ENTRY_DEFAULTS):
            if not isinstance(val, int) or not 0 <= val <= 0xFFFFFFFF:
                raise ValueError(f"{where}.{key}: out of u32 range")


class SqliteProfileStore:
    """SQLite backend behind the ProfileStore load/save dict contract."""

    def __init__(self, db_path: Path, json_path: Path | None = None):
        self.db_path = Path(db_path)
        self.json_path = Path(json_path) if json_path is not None else self.db_path.with_name("state.json")
        self._conn: sqlite3.Connection | None = None

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False,
                                   isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.executescript(_SCHEMA)
            self._conn = conn
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    # -- load -------------------------------------------------------------

    def load(self) -> dict:
        conn = self._connect()
        meta = conn.execute(
            "SELECT schema_version FROM db_meta WHERE id = 1").fetchone()
        if meta is not None and meta[0] > SCHEMA_VERSION:
            raise ValueError(
                f"unsupported profile schema_version {meta[0]} "
                f"(code supports {SCHEMA_VERSION}); export via JSON or upgrade the lab")
        count = conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
        if count == 0 and meta is None and self.json_path.is_file():
            state = load_state(self.json_path)
            sha = hashlib.sha256(self.json_path.read_bytes()).hexdigest()
            self._save(state, migrated_sha=sha)
            return state
        if count == 0 and meta is None:
            return {"version": 3, "characters": []}
        return self._assemble(conn)

    def _assemble(self, conn) -> dict:
        characters = []
        for cid, _order, name, level, header, items in conn.execute(
                "SELECT id, list_order, name, level, header, items "
                "FROM characters ORDER BY list_order"):
            # Mirror build_record: header bytes 0-4 (id) and byte 5
            # (level) are owned by the columns, never the stored blob.
            blob = bytearray(header)
            blob[0:4] = int(cid).to_bytes(4, "little")
            blob[5] = int(level) & 0xFF
            characters.append({
                "id": cid, "name": name, "level": level,
                "header": bytes(blob).hex(), "items": bytes(items).hex(),
                "world": self._assemble_world(conn, cid),
            })
        return {"version": 3, "characters": characters}

    def _assemble_world(self, conn, cid) -> dict | None:
        row = conn.execute(
            "SELECT gold, cash, exp, sp, map_id, position, appearance,"
            " has_bag, has_cash, has_headers, has_clone_worn,"
            " has_clone_storage, has_owned_skills"
            " FROM character_worlds WHERE character_id = ?", (cid,)).fetchone()
        if row is None:
            return None
        (gold, cash, exp, sp, map_id, position, appearance, has_bag, has_cash,
         has_headers, has_clone_worn, has_clone_storage,
         has_owned_skills) = row
        world: dict = {}
        if gold is not None:
            world["gold"] = gold
        if cash is not None:
            world["cash"] = cash
        if exp:
            world["exp"] = exp
        if sp is not None:
            world["sp"] = sp
        if map_id is not None:
            world["map_id"] = map_id
        if position is not None:
            world["position"] = bytes(position).hex()
        if appearance:
            world["appearance"] = appearance
        by_container: dict[str, list] = {}
        for cont, slot, t, c, n, v8, uq, pl, kind in conn.execute(
                "SELECT container, slot, item_type, content, count,"
                " value8, unique_, payload, kind FROM character_items"
                " WHERE character_id = ? ORDER BY container, slot", (cid,)):
            by_container.setdefault(cont, []).append(
                (slot, {"type": t, "content": c, "count": n, "value8": v8,
                        "unique": uq, "payload": pl}, kind))
        flag_of = {"bag": has_bag, "cash": has_cash,
                   "clone_worn": has_clone_worn,
                   "clone_storage": has_clone_storage}
        key_of = {"bag": "slots", "cash": "cash_slots",
                  "clone_worn": "clone_worn", "clone_storage": "clone_storage"}
        for cont, key in key_of.items():
            if flag_of[cont]:
                world[key] = {str(slot): entry
                              for slot, entry, _k in by_container.get(cont, [])}
        if has_headers:
            headers = []
            slots = sorted(by_container.get("bag_header", []))
            if slots:
                by_slot = {slot: entry for slot, entry, _k in slots}
                headers = [by_slot.get(i, dict(_ZERO_ENTRY))
                           for i in range(max(by_slot) + 1)]
            world["headers"] = headers
        worn_rows = [(3, s, e, k) for s, e, k in by_container.get("worn_bag", [])]
        worn_rows += [(4, s, e, k) for s, e, k in by_container.get("worn_cash", [])]
        worn_rows += [(3, s, e, k) for s, e, k in by_container.get("worn", [])]
        if worn_rows:
            world["worn"] = {
                f"{cont}:{slot}": {**entry, "kind": kind}
                for cont, slot, entry, kind in worn_rows}
        vitals_row = conn.execute(
            "SELECT hp, mp, max_hp, max_mp FROM character_vitals"
            " WHERE character_id = ?", (cid,)).fetchone()
        if vitals_row is not None:
            world["vitals"] = {"hp": vitals_row[0], "mp": vitals_row[1],
                               "max_hp": vitals_row[2], "max_mp": vitals_row[3]}
        if has_owned_skills:
            world["owned_skills"] = [r[0] for r in conn.execute(
                "SELECT skill_row FROM character_skills"
                " WHERE character_id = ? ORDER BY seq", (cid,))]
        active = [{"slot": s, "row": r, "ready": bool(rd)} for s, r, rd in
                  conn.execute("SELECT slot, quest_row, ready FROM"
                               " character_quests_active WHERE character_id = ?"
                               " ORDER BY slot", (cid,))]
        completed = [r[0] for r in conn.execute(
            "SELECT quest_row FROM character_quests_completed"
            " WHERE character_id = ? ORDER BY quest_row", (cid,))]
        if active or completed:
            world["quests"] = {"active": active, "completed": completed}
        return world

    # -- save -------------------------------------------------------------

    def save(self, state: dict) -> None:
        self._save(state, migrated_sha=None)

    def _save(self, state: dict, migrated_sha: str | None) -> None:
        validate_state_for_import(state)
        conn = self._connect()
        conn.execute("BEGIN IMMEDIATE")
        try:
            existing = conn.execute(
                "SELECT migrated_from_sha256 FROM db_meta WHERE id = 1").fetchone()
            sha = migrated_sha if migrated_sha is not None else (
                existing[0] if existing else None)
            conn.execute("DELETE FROM characters")
            conn.execute(
                "INSERT OR REPLACE INTO db_meta"
                " (id, schema_version, source_state_version,"
                " migrated_from_sha256, cutover_marker)"
                " VALUES (1, ?, 3, ?, 1)", (SCHEMA_VERSION, sha))
            for order, character in enumerate(state["characters"]):
                conn.execute(
                    "INSERT INTO characters"
                    " (id, list_order, name, level, header, items)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (character["id"], order, character["name"],
                     character["level"],
                     bytes.fromhex(character["header"]),
                     bytes.fromhex(character["items"])))
                self._insert_world(conn, character)
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise

    def _insert_world(self, conn, character) -> None:
        world = character.get("world")
        if world is None:
            return
        cid = character["id"]
        conn.execute(
            "INSERT INTO character_worlds"
            " (character_id, gold, cash, exp, sp, map_id, position, appearance,"
            " has_bag, has_cash, has_headers, has_clone_worn,"
            " has_clone_storage, has_owned_skills)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (cid, world.get("gold"), world.get("cash"),
             int(world.get("exp", 0)), world.get("sp"), world.get("map_id"),
             bytes.fromhex(world["position"]) if world.get("position") else None,
             int(world.get("appearance", 0)),
             int("slots" in world), int("cash_slots" in world),
             int("headers" in world), int("clone_worn" in world),
             int("clone_storage" in world), int("owned_skills" in world)))
        for key, container in _CONTAINER_OF.items():
            for slot, entry in (world.get(key) or {}).items():
                self._insert_item(conn, cid, container, int(slot), entry)
        for idx, entry in enumerate(world.get("headers") or []):
            self._insert_item(conn, cid, "bag_header", idx, entry)
        for key, entry in (world.get("worn") or {}).items():
            cont_s, _, slot_s = str(key).partition(":")
            if not slot_s:  # bare slot key defaults to the bag container
                cont_s, slot_s = "3", cont_s
            container_db = "worn_bag" if cont_s == "3" else "worn_cash"
            self._insert_item(conn, cid, container_db, int(slot_s), entry,
                              kind=entry.get("kind"))
        vitals = world.get("vitals")
        if vitals is not None:
            conn.execute(
                "INSERT INTO character_vitals"
                " (character_id, hp, mp, max_hp, max_mp) VALUES (?, ?, ?, ?, ?)",
                (cid, int(vitals["hp"]), int(vitals["mp"]),
                 int(vitals["max_hp"]), int(vitals["max_mp"])))
        for seq, skill_row in enumerate(world.get("owned_skills") or []):
            conn.execute(
                "INSERT INTO character_skills (character_id, seq, skill_row)"
                " VALUES (?, ?, ?)", (cid, seq, int(skill_row)))
        quests = world.get("quests") or {}
        for item in quests.get("active", []):
            conn.execute(
                "INSERT INTO character_quests_active"
                " (character_id, slot, quest_row, ready) VALUES (?, ?, ?, ?)",
                (cid, int(item["slot"]), int(item["row"]),
                 int(bool(item.get("ready", False)))))
        for row in quests.get("completed", []):
            conn.execute(
                "INSERT INTO character_quests_completed (character_id, quest_row)"
                " VALUES (?, ?)", (cid, int(row)))

    @staticmethod
    def _insert_item(conn, cid, container, slot, entry, kind=None) -> None:
        conn.execute(
            "INSERT INTO character_items"
            " (character_id, container, slot, item_type, content, count,"
            " value8, unique_, payload, kind)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (cid, container, slot, int(entry["type"]), int(entry["content"]),
             int(entry["count"]), int(entry.get("value8", 0)),
             int(entry.get("unique", 0)), int(entry.get("payload", 0)), kind))

    # -- export -----------------------------------------------------------

    def export_json(self, dest: Path) -> None:
        """Write the assembled state back out as JSON (permanent hatch)."""
        JsonProfileStore(Path(dest)).save(self.load())
