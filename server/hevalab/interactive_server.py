#!/usr/bin/env python3
"""Interactive Qeon lab server facade; the implementation lives in labserver/app.py.

This module only re-exports the moved labserver modules (import compatibility
for qeon/tools/boot_probe.py and qeon/tests/*) and keeps the ``__main__``
entry point.
"""

from __future__ import annotations

import argparse  # noqa: F401
import datetime  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import signal  # noqa: F401
import socket  # noqa: F401
import subprocess  # noqa: F401
import sys
import threading  # noqa: F401
import time  # noqa: F401
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labserver.common.assets import sha256  # noqa: F401
from labserver.common.codec_peer import DecodedPeer  # noqa: F401
from labserver.common.fixture_peer import FrameLog, load_steps  # noqa: F401
from labserver.common.item_container import BAG, CASH, ItemContainers  # noqa: F401
from labserver.common.lab_startup import apply_startup  # noqa: F401

from labserver.constants import (
    APPEARANCE_OPCODE, BAG_ITEM_SLOTS, BAG_PAGE_HEADERS, BAG_PAGE_HEADER_VALUE8,  # noqa: F401
    BAG_PAGE_ITEM_FAMILY, BAG_PAGE_SLOTS_COLUMN, BAG_SYNC_SUBTYPE, BUFF_PROBE_MODES,  # noqa: F401
    CASH_ITEM_SLOTS, CASH_PREFIX_BYTES, CASH_SUBTYPE, CONNECTION_TICK,  # noqa: F401
    CLONE_CONTAINER_STORAGE, CLONE_CONTAINER_WORN, CLONE_MODE_AUTO,  # noqa: F401
    CLONE_MODE_DEFAULT, CLONE_MODE_PASSIVE, CLONE_MODE_RETURN,  # noqa: F401
    CLONE_MODE_STANDBY, CLONE_WORLD_ID,  # noqa: F401
    CONTAINER_NAMES, COSTUME_PART_BITS, DEFAULT_COSTUME_PART_BIT, DELIVERIES,  # noqa: F401
    DROP_OPERATION_ARG4, DROP_OPERATION_CMD, EMPTY_BAG_PAGE, ENHANCING_SKILL_TYPE,  # noqa: F401
    EVENT_PARENT, FALLBACK_ITEM, GAMBLE_COUNT_COLUMN, GAMBLE_END_COLUMN,  # noqa: F401
    GAMBLE_ID_COLUMN, GAMBLE_REWARD_COLUMN, GAMBLE_START_COLUMN, GAMBLE_TABLE,  # noqa: F401
    GAMBLE_TOTAL_WEIGHT, GAMBLE_WEIGHT_COLUMN, GROUND_DROP_OPERATION_CMD,  # noqa: F401
    GROUND_ITEM_FIRST_ID, GROUND_ITEM_FLAG, GROUND_ITEM_OPCODE,  # noqa: F401
    GROUND_ITEM_OWNER_ID, GROUND_ITEM_REMOVE_OPCODE, HOTBAR_OPERATIONS,  # noqa: F401
    ITEMETC_EFFECT_COLUMN, ITEMETC_ITEM_ID_COLUMN, ITEMETC_TYPE_COLUMN,  # noqa: F401
    ITEMETC_WARP_ZONE_COLUMN, ITEM_ENTRY_BYTES, ITEM_PACKET_BODY_BYTES,  # noqa: F401
    ITEM_PACKET_OPCODE, ITEM_PACKET_SUBTYPE_ACQUIRED, ITEM_TABLES,  # noqa: F401
    LAB_MAX_GOLD, LAB_PLAYER_WORLD_ID, LOOT_RADIUS_UNITS, MALL_LIST_SUBTYPE,  # noqa: F401
    MOVE_OPERATIONS,  # noqa: F401
    NOTABLE_OPCODES, OPERATION_USE_CMDS, PET_NAME_MARKERS,  # noqa: F401
    PORTAL_RADIUS_UNITS, POSITION_OPCODE, POSITION_REPORTS, POSITION_RETRY_DELAY,  # noqa: F401
    POSITION_RETRY_LIMIT, POSITION_SAMPLE_WINDOW, PURCHASE_REQUEST_BYTES,  # noqa: F401
    PURCHASE_SUBTYPE, PURCHASE_TYPE, QUICK_SLOTS_PATH, ROOT, SKILL_CAST_BODY_BYTES,  # noqa: F401
    SKILL_CAST_END_DELAY, SKILL_CAST_OPCODE, SKILL_TARGET_CAST_OPCODE,  # noqa: F401
    SKILL_TICK_DELAY, START_FIXTURES,  # noqa: F401
    STORAGE_SUBTYPE, STORE_NAME_COLUMN, STORE_PRICE_COLUMN, STORE_TABLE, TABLES,  # noqa: F401
    ZONE_ROAM_TICK_SECONDS,  # noqa: F401
    TUTORIAL_ATTACK_RANGE_UNITS, TUTORIAL_BOX_DIMENSIONS, TUTORIAL_CATALOG,  # noqa: F401
    TUTORIAL_COUNTER_DAMAGE, TUTORIAL_COUNTER_FLOOR, TUTORIAL_DRIVER,  # noqa: F401
    TUTORIAL_ENTITY_ID_BASE, TUTORIAL_ENTRY_SCENE_DELAY,  # noqa: F401
    TUTORIAL_ENTRY_SCENE_HANDLER, TUTORIAL_ENTRY_SCENE_NAME,  # noqa: F401
    TUTORIAL_ENTRY_SCENE_OBJECT, TUTORIAL_EVENTS, TUTORIAL_EVENT_DEPTH,  # noqa: F401
    TUTORIAL_EVENT_END_OPCODE, TUTORIAL_GROUND_LOOT, TUTORIAL_HUGE_RADIUS_UNITS, TUTORIAL_LAB_PLAYER_HP,  # noqa: F401
    TUTORIAL_MAP_ID, TUTORIAL_NPC_STATS, TUTORIAL_PAUSE_FLAG, TUTORIAL_PAUSE_MODE,  # noqa: F401
    TUTORIAL_PAUSE_RUN_MODE, TUTORIAL_PLATFORM_OBJECT_ID, TUTORIAL_PLATFORM_STATUS_STATE,  # noqa: F401
    TUTORIAL_PLATFORM_SYNC_FIRST_DELAY, TUTORIAL_PLATFORM_SYNC_INTERVAL,  # noqa: F401
    TUTORIAL_PRACTICE_DUMMY_KEY, TUTORIAL_ROAM_TICK_SECONDS,  # noqa: F401
    TUTORIAL_PRACTICE_DUMMY_OFFSET, TUTORIAL_PRACTICE_DUMMY_ROW,  # noqa: F401
    TUTORIAL_PRACTICE_DUMMY_SEQ, TUTORIAL_REWARD_OPCODE, TUTORIAL_SAMPLE_STEP,  # noqa: F401
    TUTORIAL_SWING_LEGACY_OPCODE, TUTORIAL_SWING_OPCODE, TUTORIAL_TALK_OPCODE,  # noqa: F401
    TUTORIAL_TARGET_OFFSET, TUTORIAL_TARGET_OPCODE, TUTORIAL_VERTICAL_SLACK_UNITS,  # noqa: F401
    TUTORIAL_WALK_RISE, TUTORIAL_WALK_SPAN, TUTORIAL_WALK_SPEED,  # noqa: F401
    TUTORIAL_CANNONS, TUTORIAL_CANNON_RADIUS_UNITS,  # noqa: F401
    TUTORIAL_GATE_DEVICES, TUTORIAL_GATE_SPAWN, TUTORIAL_GATE_WARP,  # noqa: F401
    TUTORIAL_GATE_WARP_RADIUS_UNITS,  # noqa: F401
    TUTORIAL_DEVICE_BREAK_FLAGS, TUTORIAL_DEVICE_BREAK_ROWS,  # noqa: F401
    TUTORIAL_DEVICE_ENTRY_STATES, TUTORIAL_DEVICE_STATUS_OVERRIDES,  # noqa: F401
    TUTORIAL_STONEMAN_GATE_ROWS, TUTORIAL_STONEMAN_GATE_SPAWN_FIELDC,  # noqa: F401
    TUTORIAL_STONEMAN_GATE_STATE_LIVE, TUTORIAL_STONEMAN_GATE_STATE_OPEN,  # noqa: F401
    TUTORIAL_WATER_COOLDOWN_SECONDS, TUTORIAL_WATER_GROUND_BANDS,  # noqa: F401
    TUTORIAL_WATER_OBJECT_ID, TUTORIAL_WATER_RADIUS_UNITS,  # noqa: F401
    TUTORIAL_WATER_STATUS_FLAGS, TUTORIAL_WATER_STATUS_STATE,  # noqa: F401
    TUTORIAL_WATER_TICK_SECONDS, TUTORIAL_WATER_X, TUTORIAL_WATER_Y,  # noqa: F401
    TUTORIAL_WATER_Z, TUTORIAL_BG_LINK_TEMPLATE,  # noqa: F401
    TUTORIAL_FIRE_STATUS_STATE, TUTORIAL_FIRE_CYCLE_SECONDS,  # noqa: F401
    TUTORIAL_FIRE_FIRST_DELAY_SECONDS,  # noqa: F401
    TUTORIAL_GATE_EXCLUDED_ENTITY_IDS,  # noqa: F401
    USE_BURST_WINDOW_SECONDS, USE_CONTAINER_BAG, USE_CONTAINER_CASH,  # noqa: F401
    USE_OPERATION_BYTES, USE_OPERATION_CMD_PET, USE_OPERATION_OPCODE,  # noqa: F401
    USE_REQUEST_BYTES, USE_REQUEST_OPCODE, WARP_ITEM_TYPE, WEAR_OPERATIONS,  # noqa: F401
    WORKER_TIMEOUT, ZONE_ATTACK_MAX_EXCLUSIVE, ZONE_ATTACK_MIN,  # noqa: F401
    ZONE_COMBAT_RANGE_UNITS, ZONE_COUNTER_DAMAGE, ZONE_MOB_ID_BASE,  # noqa: F401
    ZONE_SCENES, ZONE_SPIRAL_ANGLE, ZONE_SPIRAL_MAX_REACH,  # noqa: F401
)
from labserver.fixture_data import (  # noqa: F401
    entry_spawn, load_quick_slots, skill_for_slot,  # noqa: F401
)
from labserver.proto import (
    attack_damage, parse_loot_frame, parse_operation_frame, parse_position_frame,  # noqa: F401
    parse_purchase_frame, parse_skill_cast, parse_use_frame, unpack_position,  # noqa: F401
)
from labserver.tables import decode_item_entry, read_xtb  # noqa: F401
from labserver.session import DeferredReplies, T0, handle, log, write_run_digest  # noqa: F401
from labserver.worker import PurchaseReplyWorker, open_reply_worker  # noqa: F401
from labserver.shop import (  # noqa: F401
    QashShop, ShopCatalog, consume_bag_item, costume_part_bit, make_clone_entry,  # noqa: F401
    initial_shopping_state, move_item, open_shop, portal_state, roll_gamble,  # noqa: F401
    slot_entries,  # noqa: F401
)

from labserver.combat import (  # noqa: F401
    ZoneCombat, buff_probe_mode, buff_sync_hp, buff_sync_mp, damage_roll,  # noqa: F401
    load_level_thresholds, load_zone_mobs, open_zone_combat, SkillResponder,  # noqa: F401
    skill_status_slots,  # noqa: F401
    scene_name_for_map,  # noqa: F401
    zone_damage_roll, zone_mob_position,  # noqa: F401
)
from labserver.formula import attack_total, basic_attack_damage  # noqa: F401
from labserver.tutorial import (  # noqa: F401
    inside_tutorial_box, load_tutorial_boxes, load_tutorial_objects,  # noqa: F401
    open_tutorial, TutorialTriggers,  # noqa: F401
)
from labserver.warps import PortalWarps, open_warps  # noqa: F401
from labserver.quest import QuestHandler, open_quest  # noqa: F401
from labserver.persistence import (  # noqa: F401
    Persistence, build_char_list_body, build_record, open_persistence,
    parse_create_name, parse_select_id, step_opcode,
)
from labserver.peer import PurchasePeer  # noqa: F401
from labserver.console import (  # noqa: F401
    Dispatcher, SessionHandle, SessionRegistry, TerminalContext,
    build_dispatcher, parse_command, start_terminal_console,
)
from labserver.gm import GmConsole, parse_chat  # noqa: F401
from labserver.app import main, run_replay  # noqa: F401


def __getattr__(name: str):
    # Lazy re-export: the portal catalog loads on first access only
    # (constants gained a lazy PORTALS_BY_MAP_ID in Fase 1 step 3).
    if name == "PORTALS_BY_MAP_ID":
        from labserver import constants as _constants

        return _constants.PORTALS_BY_MAP_ID
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":
    sys.exit(main())
