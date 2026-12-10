"""Quest accept/progress/complete answering (NATIVE-QUEST.md).

Wire (client Qeon, handler 0x4e7668): C2S 0x52 subtype 0 accepts a
quest from an NPC window (entity + group entry index), subtype 1
completes it, subtype 2 gives up (inferred). The lab answers accept
with S2C subtype 1 (slot, quest row), complete with subtype 7 plus
the separate 0x5a EXP frame. Quest state lives in the profile world
(active slots + completed rows) so a relog can resend the slots.

Objective tracking is v1-minimal: talking (C2S 0x53) to an NPC whose
quest group contains an active quest marks it ready, and the lab
answers with the S2C subtype 15 grant frame where a key was captured
live for that exact NPC row (Townstone row 2048, key 0xb1332f1e). The
client refreshes its quest window on that grant; without it the
tracker stays on the old objective and Complete cannot be used
(manual session 9 Dec: save point stored, quest never finished).
NPC rows without a captured key (Tar row 2052, Kai row 2047) get NO
grant frame: the client handler resolves the key in its item table
keyed by the full dword, fabricating another NPC's key risks an
unknown-item lookup in the client (unverified), and the sub15 key
generation algorithm is unmapped (NATIVE-QUEST.md section 5). The
quest still marks ready and completes manually from the NPC window,
as with the Townstone. Completing straight on talk was tried and
rejected by the user (9 Dec). An earlier lab build reused the
Townstone key for Tar as a refresh trigger; that stopped 10 Dec
(run 20261210-070304 showed the fabricated grant in flight).
Kill/objective logic from the per-quest .evt tables is not
interpreted yet.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Callable

from .progression import LEVELUP_TAIL, load_level_thresholds, step_level
from .constants import (LAB_MAX_GOLD, LAB_PLAYER_WORLD_ID, TABLES,
                        USE_CONTAINER_CASH)
from .fixture_data import entry_spawn
from .session import log
from .tables import read_xtb

QUEST_OPCODE = 0x52
TALK_OPCODE = 0x53
WORLD_ENTRY_OPCODE = 0x0B
MONEY_SYNC_OPCODE = 0x51
MAX_QUEST_SLOTS = 20

# Subtype 15 grant key (internal item-table id, NATIVE-QUEST.md section 5)
# captured live at the talk that registered the Townstone save point:
# sesi-referensi t403.344, body 0f0100081e2f33b1 (Townstone
# row 2048). Rows without a captured key get no grant frame instead of
# a fabricated one; the client then simply does not refresh.
GRANT_KEYS: dict[int, int] = {2048: 0xB1332F1E}

# Talk NPCs whose own sub15 grant key was never captured live get NO
# grant frame (10 Des, run 20261210-070304): the client resolves the
# key dword in its item table, so another NPC's captured key is an
# unverified fabrication, and no live Tar/Kai sub15 frame exists in
# any capture to copy from (33 sub15 frames in 061441, none for row
# 2052). Add the real key here when one is captured.


def _int(text: object, default: int = 0) -> int:
    try:
        return int(str(text).strip() or default)
    except (TypeError, ValueError):
        return default


def _column(columns: list[str], name: str, fallback: int) -> int:
    return columns.index(name) if name in columns else fallback


def _item_pairs(row: list[str], first: int, count: int) -> list[tuple[str, int]]:
    pairs = []
    for index in range(count):
        name_at, count_at = first + index * 2, first + index * 2 + 1
        if name_at >= len(row):
            break
        name = row[name_at].strip()
        if name:
            pairs.append((name, _int(row[count_at] if count_at < len(row) else "1", 1) or 1))
    return pairs


def load_quest_tables(tables_dir: Path = TABLES) -> dict:
    """Quest rows/groups/NPC links from the extracted client tables."""
    quests_table = read_xtb(tables_dir / "quest_ep2_id.xtb")
    columns = quests_table["columns"]
    col = {
        "id": _column(columns, "QuestID", 0),
        "level": _column(columns, "시작 레벨", 2),
        "prereq": _column(columns, "선행퀘스트", 8),
        "next": _column(columns, "완료시 자동 수행될 퀘스트", 9),
        "repeat": _column(columns, "반복가능(==1)", 10),
        "time": _column(columns, "수행제한 시간(분 단위)", 11),
        "exp": _column(columns, "완료 경험치", 12),
        "money": _column(columns, "보상금액", 13),
    }

    def at(row: list[str], key: str) -> str:
        index = col[key]
        return row[index].strip() if index < len(row) else ""
    rows: list[dict] = []
    by_id: dict[str, int] = {}
    for index, raw in enumerate(quests_table["rows"]):
        quest_id = at(raw, "id")
        if not quest_id:
            continue
        by_id[quest_id] = index
        rows.append({
            "row": index, "id": quest_id,
            "level": _int(at(raw, "level"), 1),
            "prereq": at(raw, "prereq"), "next": at(raw, "next"),
            "repeat": at(raw, "repeat") == "1",
            "time_limit_min": _int(at(raw, "time")),
            "exp": _int(at(raw, "exp")), "money": _int(at(raw, "money")),
            "rewards": _item_pairs(raw, 14, 4),
            "choices": _item_pairs(raw, 22, 8),
        })
    by_row = {quest["row"]: quest for quest in rows}

    group_table = read_xtb(tables_dir / "quest_group.xtb")
    groups: dict[str, list[tuple[str, int]]] = {}
    for raw in group_table["rows"]:
        if not raw or not raw[0].strip():
            continue
        entries = []
        for index in range(1, min(len(raw) - 1, 30), 2):
            quest_id = raw[index].strip()
            if quest_id:
                entries.append((quest_id, _int(raw[index + 1]) if index + 1 < len(raw) else 0))
        if entries:
            groups[raw[0].strip()] = entries

    npc_table = read_xtb(tables_dir / "heva_npc.xtb")
    group_at = _column(npc_table["columns"], "퀘스트그룹 ID", 44)
    npc_group: dict[int, str] = {}
    for index, raw in enumerate(npc_table["rows"]):
        if group_at < len(raw) and raw[group_at].strip():
            npc_group[index] = raw[group_at].strip()
    return {"rows": rows, "by_row": by_row, "by_id": by_id,
            "groups": groups, "npc_group": npc_group}


class QuestHandler:
    """Answer C2S 0x52 quest frames for one game connection."""

    def __init__(self, worker, connection: int, log_path: Path | None,
                 log_event: Callable[[dict], None], persistence=None, shop=None,
                 map_state: dict | None = None, tables: dict | None = None,
                 scenes_path: Path | None = None,
                 entity_rows: dict[int, int] | None = None):
        self.worker = worker
        self.connection = connection
        self.persistence = persistence
        self.shop = shop
        self.map_state = map_state
        self.tables = tables or {"rows": [], "by_row": {}, "by_id": {},
                                 "groups": {}, "npc_group": {}}
        self.scenes_path = scenes_path
        self.entity_rows_override = entity_rows
        self._registry_cache: dict[int | None, dict[int, int]] = {}
        self.log_event = log_event
        self.log_file = log_path.open("a", encoding="utf-8") if log_path else None
        self.active: dict[int, dict] = {}
        self.completed: set[int] = set()
        self._grant_sent: set[int] = set()
        self._state_loaded = False
        self.level = 1
        self.exp_level = 0
        self.exp_total = 0
        self._thresholds: list[int] | None = None

    def record(self, event: dict) -> None:
        if self.log_file is not None:
            self.log_file.write(json.dumps(event, ensure_ascii=False) + "\n")
            self.log_file.flush()
        self.log_event(event)

    def close(self) -> None:
        if self.log_file is not None:
            self.log_file.close()
            self.log_file = None

    # -- profile state ----------------------------------------------------

    def _ensure_state(self) -> None:
        if self._state_loaded:
            return
        self._state_loaded = True
        if self.persistence is not None:
            self.level = self.persistence.character_level()
            self.exp_level = self.persistence.world_exp()
            active, completed = self.persistence.world_quests()
            for item in active:
                slot = int(item.get("slot", -1))
                row = int(item.get("row", -1))
                if 0 <= slot < MAX_QUEST_SLOTS and row in self.tables["by_row"]:
                    self.active[slot] = {"slot": slot, "row": row,
                                         "ready": bool(item.get("ready"))}
            self.completed = {row for row in completed
                              if row in self.tables["by_row"]}
        self.exp_total = self.exp_level

    def _save(self) -> None:
        if self.persistence is not None:
            self.persistence.record_quests(
                [dict(self.active[slot]) for slot in sorted(self.active)],
                sorted(self.completed))

    def _thresholds_now(self) -> list[int]:
        if self._thresholds is None:
            try:
                self._thresholds = load_level_thresholds()
            except (OSError, ValueError):
                self._thresholds = []
        return self._thresholds

    # -- entity -> NPC row registry ---------------------------------------

    def _current_map(self) -> int | None:
        if self.map_state is not None and self.map_state.get("map_id") is not None:
            return int(self.map_state["map_id"])
        world = (self.persistence.world or {}) if self.persistence else {}
        return int(world["map_id"]) if world.get("map_id") is not None else None

    def _registry(self, map_id: int | None) -> dict[int, int]:
        if self.entity_rows_override is not None:
            return self.entity_rows_override
        if map_id in self._registry_cache:
            return self._registry_cache[map_id]
        registry: dict[int, int] = {}
        if map_id is not None and self.scenes_path is not None:
            try:
                scenes = json.loads(self.scenes_path.read_text(encoding="utf-8"))
                scene = next((record for record in scenes.values()
                              if record.get("mapId") == map_id), None)
                if scene and scene.get("spawnCatalog"):
                    catalog = json.loads(
                        (self.scenes_path.parent / scene["spawnCatalog"])
                        .read_text(encoding="utf-8"))
                    for entry in catalog.get("npcs", []):
                        registry[2000 + int(entry["seq"])] = int(entry["templateIndex"])
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.record({"kind": "quest_registry_failed", "map_id": map_id,
                             "error": str(error)})
        self._registry_cache[map_id] = registry
        return registry

    def _resolve(self, entity: int, entry_index: int, map_id: int | None):
        """(quest row, flag, reason) for an NPC window selection."""
        npc_row = self._registry(map_id).get(entity)
        if npc_row is None:
            return None, None, "unknown_entity"
        group_id = self.tables["npc_group"].get(npc_row)
        entries = self.tables["groups"].get(group_id or "")
        if not entries:
            return None, None, "npc_without_quest_group"
        if not 0 <= entry_index < len(entries):
            return None, None, "entry_out_of_range"
        quest_id, flag = entries[entry_index]
        row = self.tables["by_id"].get(quest_id)
        if row is None:
            return None, None, "quest_not_in_table"
        return row, flag, None

    # -- wire helpers -------------------------------------------------------

    def _encode(self, frames: list[tuple[int, bytes]], step: str):
        try:
            reply = self.worker.build({"kind": "encode", "frames": [
                {"proto": proto, "body_hex": body.hex()} for proto, body in frames]})
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "quest_encode_failed", "step": step,
                         "error": str(error)})
            return None
        return (step, reply["wire"])

    @staticmethod
    def _accept_frame(entry: dict) -> tuple[int, bytes]:
        return (QUEST_OPCODE,
                bytes([1, entry["slot"]]) + struct.pack("<HH", entry["row"], 0))

    @staticmethod
    def _complete_frame(row: int) -> tuple[int, bytes]:
        return (QUEST_OPCODE, bytes([7, 0xFF]) + struct.pack("<IH", row, 1))

    # -- frame entry points -------------------------------------------------

    def answer(self, frame: dict) -> list[tuple[str, bytes]]:
        opcode = frame.get("opcode")
        if opcode == WORLD_ENTRY_OPCODE:
            return self._on_entry()
        if opcode == QUEST_OPCODE:
            return self._on_quest(frame)
        if opcode == TALK_OPCODE:
            return self._on_talk(frame)
        return []

    def _on_entry(self) -> list[tuple[str, bytes]]:
        # Reload per world entry (live-caught 10 Des): this handler is
        # process-long, so the one-time _ensure_state cache leaked the
        # previous character's active quests across delete/create/select
        # into the next character's entry (jagur's row 2193 restored
        # into yanto's tutorial). Mutations already persist immediately,
        # so reloading loses nothing.
        self.active.clear()
        self.completed.clear()
        self._grant_sent.clear()
        self._state_loaded = False
        self._ensure_state()
        self._registry(self._current_map())
        if not self.active:
            return []
        reply = self._encode([self._accept_frame(self.active[slot])
                              for slot in sorted(self.active)], "quest:restore")
        self.record({"kind": "quest_entry_restore", "count": len(self.active)})
        return [reply] if reply else []

    def _send_grant(self, npc_row: int, row: int, key: int,
                    key_source: str) -> tuple[str, bytes] | None:
        """One subtype 15 grant/refresh frame per quest per connection."""
        if row in self._grant_sent:
            return None
        self._grant_sent.add(row)
        body15 = bytes([15, 1]) + struct.pack("<HI", npc_row, key)
        reply = self._encode([(QUEST_OPCODE, body15)],
                             f"quest:grant:{row}@{npc_row}")
        self.record({"kind": "quest_grant",
                     "quest": self.tables["by_row"][row]["id"],
                     "row": row, "npc_row": npc_row,
                     "key": f"{key:08x}", "key_source": key_source})
        return reply

    def _on_talk(self, frame: dict) -> list[tuple[str, bytes]]:
        self._ensure_state()
        try:
            body = bytes.fromhex(frame.get("bodyHex") or "")
        except ValueError:
            return []
        if len(body) < 3:
            return []
        entity = struct.unpack_from("<H", body, 1)[0]
        npc_row = self._registry(self._current_map()).get(entity)
        group_id = self.tables["npc_group"].get(npc_row or -1)
        if not group_id:
            return []
        group_quests = {self.tables["by_id"][quest_id]
                        for quest_id, _flag in self.tables["groups"].get(group_id, [])
                        if quest_id in self.tables["by_id"]}
        matched = [entry for entry in self.active.values()
                   if entry["row"] in group_quests]
        newly_ready = []
        for entry in matched:
            if not entry["ready"]:
                entry["ready"] = True
                newly_ready.append(entry)
                self.record({"kind": "quest_ready", "quest": self._quest(entry)["id"],
                             "row": entry["row"], "via": "talk", "entity": entity})
        if newly_ready:
            self._save()
        # Live answered this talk with one subtype 15 grant frame; that
        # is what refreshes the client quest window after the save point
        # popup. Send it once per quest per connection only where a key
        # was captured live for this exact NPC row (GRANT_KEYS): a quest
        # restored as already ready (relog after a session that ended at
        # the save point) still needs the refresh when the player talks
        # to the NPC again. NPC rows without a captured key get no frame
        # (see the module docstring). Completion itself stays manual
        # (Complete in the quest window).
        key = GRANT_KEYS.get(npc_row or -1)
        if key is None:
            return []
        key_source = "captured"
        replies = []
        for entry in matched:
            reply = self._send_grant(npc_row, entry["row"], key, key_source)
            if reply:
                replies.append(reply)
        return replies

    def _quest(self, entry: dict) -> dict:
        return self.tables["by_row"][entry["row"]]

    def _on_quest(self, frame: dict) -> list[tuple[str, bytes]]:
        self._ensure_state()
        try:
            body = bytes.fromhex(frame.get("bodyHex") or "")
        except ValueError:
            body = b""
        if len(body) < 7:
            self.record({"kind": "quest_frame_malformed", "body_hex": body.hex()})
            return []
        subtype = body[0]
        arg2 = struct.unpack_from("<H", body, 1)[0]
        arg3 = struct.unpack_from("<H", body, 3)[0]
        if subtype == 0:
            return self._accept(arg2, arg3)
        if subtype == 1:
            return self._complete_from_npc(arg2, arg3)
        if subtype == 2:
            return self._give_up(arg2, arg3)
        if subtype == 4:
            return self._item_used(arg2, arg3)
        if subtype == 7:
            return self._complete_by_slot(arg3)
        self.record({"kind": "quest_subtype_unhandled", "subtype": subtype,
                     "arg2": arg2, "arg3": arg3, "arg4": body[5], "arg5": body[6]})
        return []

    # -- accept -------------------------------------------------------------

    def _active_slot(self, row: int) -> int | None:
        for slot, entry in self.active.items():
            if entry["row"] == row:
                return slot
        return None

    def _try_accept(self, row: int) -> tuple[int | None, str | None]:
        """(slot, reason): validate and slot a quest row."""
        quest = self.tables["by_row"].get(row)
        if quest is None:
            return None, "quest_not_in_table"
        existing = self._active_slot(row)
        if existing is not None:
            return existing, "already_active"
        if row in self.completed and not quest["repeat"]:
            return None, "already_completed"
        if self.level < quest["level"]:
            return None, "level_too_low"
        if quest["prereq"]:
            prereq = self.tables["by_id"].get(quest["prereq"])
            if prereq is None or prereq not in self.completed:
                return None, "prereq_missing"
        slot = next((index for index in range(MAX_QUEST_SLOTS)
                     if index not in self.active), None)
        if slot is None:
            return None, "quest_slots_full"
        self.active[slot] = {"slot": slot, "row": row, "ready": False}
        return slot, None

    def _accept(self, entity: int, entry_index: int) -> list[tuple[str, bytes]]:
        row, _flag, reason = self._resolve(entity, entry_index, self._current_map())
        if row is None:
            self.record({"kind": "quest_accept_rejected", "entity": entity,
                         "entry": entry_index, "reason": reason})
            return []
        slot, reason = self._try_accept(row)
        quest = self.tables["by_row"][row]
        if slot is None:
            self.record({"kind": "quest_accept_rejected", "quest": quest["id"],
                         "row": row, "entity": entity, "entry": entry_index,
                         "reason": reason})
            if reason == "already_completed":
                # Completed quests stay listed in the client-local NPC
                # window (run 042219: Accept clicked 13x, every click
                # silently rejected). Answer with the subtype 15
                # refresh so the window rebuilds instead of the click
                # dying quietly — only where a key was captured live
                # for this NPC row; rows without one (Kai 2047) get no
                # frame rather than a fabricated key (10 Des). The
                # quest itself is NOT re-accepted. Repeat/request
                # quests never reach this branch.
                npc_row = self._registry(self._current_map()).get(entity)
                if npc_row is not None:
                    key = GRANT_KEYS.get(npc_row)
                    if key is not None:
                        reply = self._send_grant(npc_row, row, key, "captured")
                        return [reply] if reply else []
            return []
        self._save()
        self.record({"kind": "quest_accept", "quest": quest["id"], "row": row,
                     "slot": slot, "entity": entity, "entry": entry_index,
                     "duplicate": reason == "already_active"})
        reply = self._encode([self._accept_frame(self.active[slot])],
                             f"quest:accept:{row}@{slot}")
        return [reply] if reply else []

    # -- complete -------------------------------------------------------------

    def _complete_from_npc(self, entity: int, entry_index: int) -> list[tuple[str, bytes]]:
        row, _flag, reason = self._resolve(entity, entry_index, self._current_map())
        if row is None:
            self.record({"kind": "quest_complete_rejected", "entity": entity,
                         "entry": entry_index, "reason": reason})
            return []
        slot = self._active_slot(row)
        if slot is None:
            self.record({"kind": "quest_complete_rejected", "row": row,
                         "entity": entity, "entry": entry_index,
                         "reason": "not_active"})
            return []
        return self._complete(slot)

    def _complete_by_slot(self, slot: int) -> list[tuple[str, bytes]]:
        entry = self.active.get(slot)
        if entry is None or not entry.get("ready"):
            self.record({"kind": "quest_complete_rejected", "slot": slot,
                         "reason": "not_ready" if entry else "not_active"})
            return []
        return self._complete(slot)

    def _complete(self, slot: int) -> list[tuple[str, bytes]]:
        entry = self.active[slot]
        row = entry["row"]
        quest = self.tables["by_row"][row]
        self.completed.add(row)
        # Allocate the follow-up quest slot before freeing this one: the
        # live complete assigned slot 1 to the next quest, not slot 0.
        auto = None
        auto_reply = None
        if quest["next"] and quest["next"] in self.tables["by_id"]:
            next_row = self.tables["by_id"][quest["next"]]
            if next_row != row:
                next_slot, reason = self._try_accept(next_row)
                if next_slot is not None:
                    auto = self.tables["by_row"][next_row]["id"]
                    auto_reply = self._encode(
                        [self._accept_frame(self.active[next_slot])],
                        f"quest:autoaccept:{next_row}@{next_slot}")
                else:
                    self.record({"kind": "quest_autoaccept_rejected",
                                 "quest": quest["next"], "row": next_row,
                                 "reason": reason})
        del self.active[slot]
        replies: list[tuple[str, bytes]] = []
        reply = self._encode([self._complete_frame(row)], f"quest:complete:{row}")
        if reply:
            replies.append(reply)
        replies.extend(self._exp_frames(quest))
        replies.extend(self._gold_frame(quest))
        self._grant_rewards(quest, slot)
        if auto_reply:
            replies.append(auto_reply)
        self._save()
        self.record({"kind": "quest_complete", "quest": quest["id"], "row": row,
                     "slot": slot, "exp": quest["exp"], "money": quest["money"],
                     "auto_accepted": auto})
        return replies

    def _exp_frames(self, quest: dict) -> list[tuple[str, bytes]]:
        gain = quest["exp"]
        if gain <= 0:
            return []
        self.exp_total += gain
        self.exp_level += gain
        replies: list[tuple[str, bytes]] = []
        try:
            frame = self.worker.build({"kind": "exp", "total": self.exp_total})
            replies.append((f"quest:exp:{self.exp_total}", frame["wire"]))
        except (OSError, RuntimeError, ValueError) as error:
            self.record({"kind": "quest_exp_failed", "error": str(error)})
            return replies
        thresholds = self._thresholds_now()
        leveled = False
        while (stepped := step_level(self.level, self.exp_level, thresholds,
                                     positive_only=True)) is not None:
            self.level, self.exp_level = stepped
            leveled = True
            try:
                frame = self.worker.build({
                    "kind": "levelup", "characterId": LAB_PLAYER_WORLD_ID,
                    "level": self.level, "exp": self.exp_level,
                    "tail": list(LEVELUP_TAIL)})
                replies.append((f"quest:levelup:{self.level}", frame["wire"]))
            except (OSError, RuntimeError, ValueError) as error:
                self.record({"kind": "quest_levelup_failed", "error": str(error)})
                break
            self.record({"kind": "quest_levelup", "level": self.level,
                         "exp": self.exp_level})
            if self.persistence is not None:
                new_sp = self.persistence.record_level_up(self.level, self.exp_level)
                if isinstance(new_sp, int):
                    try:
                        frame = self.worker.build({"kind": "sp", "sp": new_sp})
                        replies.append((f"quest:sp:{new_sp}", frame["wire"]))
                    except (OSError, RuntimeError, ValueError) as error:
                        self.record({"kind": "quest_sp_failed", "error": str(error)})
        if not leveled and self.persistence is not None:
            self.persistence.record_exp(self.exp_level)
        return replies

    def _gold_frame(self, quest: dict) -> list[tuple[str, bytes]]:
        money = quest["money"]
        if money <= 0:
            return []
        if self.shop is None:
            self.record({"kind": "quest_gold_skipped", "quest": quest["id"],
                         "money": money, "reason": "no shop"})
            return []
        credit = getattr(self.shop, "credit_gold", None)
        if callable(credit):
            ledger = credit(money)
        else:  # shop stubs in tests may only carry raw fields
            ledger = min(int(getattr(self.shop, "money_ledger", self.shop.gold)) + money,
                         LAB_MAX_GOLD)
            self.shop.money_ledger = ledger
            self.shop.gold = ledger
        body = bytes.fromhex("00010a00") + struct.pack("<I", ledger) + bytes(20)
        reply = self._encode([(MONEY_SYNC_OPCODE, body)], f"quest:gold:{ledger}")
        self.record({"kind": "quest_gold", "quest": quest["id"], "money": money,
                     "gold": ledger})
        return [reply] if reply else []

    def _grant_rewards(self, quest: dict, slot: int) -> None:
        """Place fixed rewards (and the first choice) in the lab bag state.

        The reward item display on complete is granted client-side from
        the quest table (subtype 7 tail); this keeps the persisted bag
        in step. Choice rewards grant only the first option (v1).
        """
        granted = [(name, count, "fixed") for name, count in quest["rewards"]]
        if quest["choices"]:
            name, count = quest["choices"][0]
            granted.append((name, count, "choice_first"))
        for name, count, kind in granted:
            if self.shop is None or getattr(self.shop, "resolve_name", None) is None:
                self.record({"kind": "quest_reward_skipped", "quest": quest["id"],
                             "item": name, "reward_kind": kind, "reason": "no shop"})
                continue
            identity = self.shop.resolve_name(name)
            if identity is None:
                self.record({"kind": "quest_reward_unresolved", "quest": quest["id"],
                             "item": name, "reward_kind": kind})
                continue
            item = {"type": identity[0], "content": identity[1], "count": count}
            cash_item = False
            classify = getattr(self.shop, "classify", None)
            if callable(classify):
                container, _rule = classify(identity[0], identity[1], name, False)
                cash_item = container == USE_CONTAINER_CASH
            placement = self.shop.grant_item(item, cash_item, count)
            self.record({"kind": "quest_reward_item", "quest": quest["id"],
                         "item": name, "count": count, "reward_kind": kind,
                         "ok": placement.get("ok") if placement else False})
        if quest["choices"]:
            self.record({"kind": "quest_choice_first_only", "quest": quest["id"],
                         "slot": slot, "options": len(quest["choices"])})

    # -- give up / item use ---------------------------------------------------

    def _give_up(self, arg2: int, arg3: int) -> list[tuple[str, bytes]]:
        slot = self._active_slot(arg2)
        if slot is None and arg3 in self.active:
            slot = arg3
        if slot is None:
            self.record({"kind": "quest_giveup_rejected", "arg2": arg2, "arg3": arg3})
            return []
        entry = self.active.pop(slot)
        self._save()
        self.record({"kind": "quest_giveup", "quest": self._quest(entry)["id"],
                     "row": entry["row"], "slot": slot})
        return []

    def _item_used(self, arg2: int, arg3: int) -> list[tuple[str, bytes]]:
        entry = self.active.get(arg3)
        if entry is None:
            self.record({"kind": "quest_item_used_unknown", "arg2": arg2, "slot": arg3})
            return []
        if not entry.get("ready"):
            entry["ready"] = True
            self._save()
        self.record({"kind": "quest_ready", "quest": self._quest(entry)["id"],
                     "row": entry["row"], "via": "quest_item", "slot": arg3})
        return []


def open_quest(fixture, worker, out: Path, events: list, lock, persistence=None,
               shop=None, map_state: dict | None = None,
               entity_rows: dict[int, int] | None = None):
    """Arm quest answering for a profile session (fixture entry spawn)."""
    if worker is None:
        log(events, lock, {"kind": "quest_idle", "reason": "no reply worker"})
        return None
    spawn = entry_spawn(fixture) if fixture else None
    connection = spawn[0] if spawn else 2
    try:
        tables = load_quest_tables()
    except (OSError, ValueError) as error:
        log(events, lock, {"kind": "quest_idle", "error": str(error)})
        return None
    from .paths import resolve_paths

    scenes_path = resolve_paths().catalog / "scenes.json"
    handler = QuestHandler(worker, connection, out / "quest.jsonl",
                           lambda event: log(events, lock, event),
                           persistence=persistence, shop=shop,
                           map_state=map_state, tables=tables,
                           scenes_path=scenes_path, entity_rows=entity_rows)
    log(events, lock, {"kind": "quest_ready", "connection": connection,
                       "quests": len(tables["rows"]), "groups": len(tables["groups"])})
    return handler
