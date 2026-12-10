"""Module-level lab-server constants (moved verbatim)."""

import json
import re

from .paths import resolve_paths as _resolve_paths

_PATHS = _resolve_paths()
# Content root (qeon/ before the Fase 1 move, data/ after it). Kept under
# the historical name ROOT for import compatibility during the transition;
# new code should call labserver.paths.resolve_paths() instead.
ROOT = _PATHS.data
REPO_ROOT = _PATHS.repo
# Client data tables. They are game content and are not shipped with the public
# tree; extract them from your own client into the tables directory under the
# content root or point QEON_TABLES at the extraction directory.
# QOEN_TABLES is kept as an alias.
TABLES = _PATHS.tables
# The action-bar catalog (quick-slots.json under the content catalog): the
# same file the fixture builder fills the 0x16 subtype-0xe2 bar list from.
QUICK_SLOTS_PATH = _PATHS.catalog / "quick-slots.json"
STORE_TABLE = "cash_store_id.xtb"
STORE_NAME_COLUMN = "아이템 ID"
STORE_PRICE_COLUMN = "가격"
# Client item category -> extracted table (same revision counts as the live
# client: weapon 2401, armor 2273, accessory 1163, costume 1901 rows; type 4
# heva_itemetc is 3311 here while the client reports 5051 rows, so a type-4
# content index is a best-effort mapping - see NATIVE-WORLD).
ITEM_TABLES = ((0, "heva_weapon_new.xtb"), (1, "heva_armor_new.xtb"),
               (2, "heva_accessory.xtb"), (3, "heva_costume_id.xtb"),
               (4, "heva_itemetc.xtb"), (5, "clone_list.xtb"))
BAG_PAGE_HEADERS = 5
BAG_ITEM_SLOTS = 125
ITEM_ENTRY_BYTES = 24
STORAGE_SUBTYPE = 3
# 0x16 subtype 4 (0x4dcad6) copies 125 entries from body+9 into the cash/Spesial
# wrapper [[0x78C334]]+0x283b, then rebuilds the cash window (0x4a6d37 on
# 0x76ff18) and re-validates the mall list (0x4b872e; only safe after the empty
# 0xe2 push). No wallet and no page headers: entry i = cash slot i.
CASH_SUBTYPE = 4
CASH_ITEM_SLOTS = 125
CASH_PREFIX_BYTES = 9
# 0x16 subtype 0xe2 (0x4dc9d7) initializes the pending mall-item lists; only a
# session whose fixture carried it may receive the subtype-0 bag sync later
# (AItem.cpp:840 assert otherwise -- see NATIVE-WORLD.md).
MALL_LIST_SUBTYPE = 0xE2
BAG_SYNC_SUBTYPE = 0
DELIVERIES = ("additem", "blob")
# Start modes (--start): the two worlds a new character can enter. "pirke" is
# the default exploration/probe world (map 97, Santiago Village); "tutorial" is
# the recorded new-character map (heva_zone_new row 36, marker Tutorial_s, its
# own MIF catalog and the region-ID init set including tp_Chico_Beach03).
START_FIXTURES = {
    "tutorial": "world-tutorial-npc.json",
    "pirke": "world-pirke-npc.json",
}
# Umum vs Spesial is decided by the client itself: tagBaseItem::IsCashItem
# (0x4f7546) reads byte row+0x16 of the parsed item table and 0x4b13d5 routes
# cash items to container 4 with the clicked slot index. item_container.py holds
# the authoritative classification (live dump + heva_itemetc 아이템타입 rule).
ITEMETC_TYPE_COLUMN = "아이템타입"
PURCHASE_SUBTYPE = 0xF0
PURCHASE_TYPE = 6
PURCHASE_REQUEST_BYTES = 9
# Native acquisition frame the fixture can carry (0x54 subtype 5 = AddItem):
# the client routes the entry itself; the lab places it in that one container.
ITEM_PACKET_OPCODE = 0x54
ITEM_PACKET_SUBTYPE_ACQUIRED = 5
ITEM_PACKET_BODY_BYTES = 5 + ITEM_ENTRY_BYTES
# Client use-item request (C2S opcode 0x50, sender 0x4f06a0): the bag
# double-click path 0x40607d -> 0x4b21ee -> 0x4b1330 -> 0x4b1973 sends
# body[0] = container (3 = bag [char+0x12b4], 4 = cash container [char+0x283b])
# and body[1] = slot. Captured frames in interactive-20261017-203317/203456:
# "0800500000000300" (bag slot 0) and "0800500000000301" (bag slot 1). The
# container-4 route is 0x4b13d5 -> 0x4a7900 -> 0x4f06a0(4, slot, 1, 0, 0):
# 0x4b1330 checks tagBaseItem::IsCashItem 0x4f7546 on the clicked entry and
# sends container 4 with the slot index the clicked Spesial window used. The
# item exists only in that container (no same-index bag copy).
USE_REQUEST_OPCODE = 0x50
# Second, newer request the client sends for items that live in the cash
# "Spesial" wrapper: C2S 0x51 body [container u8][cmd u8][slot u8][arg4 u8]
# [arg5 u32] (sender 0x4f0f76, 0x4f1200; the writer's final frame build is at
# 0x4f1200 and reads its five arguments as container, slot, cmd, arg4, arg5).
# The (container, cmd) pair is what tells a move from a use — proven from the
# primary dump (VA = 0x400000 + image.bin offset), not guessed:
#   (3, 3)  move inside the bag. 0x499d75 move(from,to) -> 0x4b04c4 ->
#           0x4f0f76(3, 3, from, to, 0); live frame interactive-20261018-014149
#           t=?: "0303010200000000" (from slot 1 to slot 2) which the old lab
#           consumed as a use (MP potion 40 -> 39, twice).
#   (4, 4)  move inside the Spesial/cash wrapper. The drag-drop dispatcher
#           0x49dc3a case source 2/dest 2 -> 0x49a2e3 -> 0x4a905b (cash window
#           0x76ff18) converts window slots (12+storage) and sends
#           0x4f0f76(4, 4, from-12, to-12, 0); live frame
#           interactive-20261018-003211: "0404020100000000".
#   (4, 1)  put an avatar from the cash storage on a worn slot (0x4a905b from
#           >= 12, to < 12); the writer's container-4/cmd-1 branch only lets
#           type-3 costume rows through, so this is an equip, never a consume.
#   (3, 7)  quick-slot assign: writer 0x4f118e copies the bag entry at `slot`
#           into the shortcut container (char+0x38eb/+0x38f8, 130 entries) and
#           never removes it from the bag; the bag click handler 0x4b2463 is
#           the caller. Nothing to consume, the bag state is untouched.
#   (2, _)  bag-page item use: one frame per still-empty page with arg4 = page
#           (0x4a7e97 for the cash copy, 0x4b1ca5/0x4b1cfe for the bag copy).
#   (0xe,_) pet registration (0x4a8821); (4, 0xfe) and (0xf2, 0xf2) are other
#           windows' ops that never address the two lab containers.
# Only cmd 2 (bag page) and the pet/equip path consume or equip at all: the
# lab must never consume a frame it has not proven to be a use.
USE_OPERATION_OPCODE = 0x51
USE_CONTAINER_BAG = 3
USE_CONTAINER_CASH = 4
USE_REQUEST_BYTES = 2
USE_OPERATION_BYTES = 5
CONTAINER_NAMES = {USE_CONTAINER_BAG: "bag", USE_CONTAINER_CASH: "cash"}
# (container, cmd) -> click-to-move of one entry inside that container.
MOVE_OPERATIONS = {(USE_CONTAINER_BAG, 3), (USE_CONTAINER_CASH, 4)}
# (container, cmd) -> storage-to-worn avatar move: an equip, never a consume.
WEAR_OPERATIONS = {(USE_CONTAINER_CASH, 1)}
# (container, cmd) -> copy the bag entry into the shortcut/quick-slot container
# (the client keeps the bag copy; this is the hotbar assign).
HOTBAR_OPERATIONS = {(USE_CONTAINER_BAG, 7)}
# 0x51 cmds the lab answers through the use path: bag-page items (2) and the
# pet/equip path (0xe, routed to answer_equip by the catalog classification).
OPERATION_USE_CMDS = (2, 0x0E)
# Clone combat (type-5 clone_list items) -- see NATIVE-CLONE.md. The clone
# window is its own pair of S2C 0x51 containers: 11 = worn slots
# (0 creature type 600, 1 pendant 611, 2 ring 612, 3 bead 613; required-type
# table [0x7726f4] in the client) and 0x0d = owned-clone storage.
# Client requests (sender 0x4f0f76, static + capture 20261025-190213):
#   equip bag/cash -> worn: [3|4][0x0b][bagSlot][dest+4][0], dest 0..3 (the
#     auto-dest UI path sends dest 0..3 instead; the lab accepts both);
#   unequip worn -> bag:    [11][0x03][wornSlot][bagSlot][0];
#   storage -> worn:        [11][0x0b][storageSlot+4][dest+4][0]
#     (0x570299; semantics are the best-supported hypothesis, not captured).
# Spawn/despawn ride S2C 0x7a / 0x45; movement corrections ride 0x47.
CLONE_CONTAINER_WORN = 11
CLONE_CONTAINER_STORAGE = 0x0D
CLONE_SLOT_BY_ITEMTYPE = {600: 0, 611: 1, 612: 2, 613: 3}
CLONE_ITEMTYPE_BY_SLOT = {slot: itemtype for itemtype, slot in CLONE_SLOT_BY_ITEMTYPE.items()}
CLONE_EQUIP_CMD = 0x0B
CLONE_UNEQUIP_CMD = 0x03
# World id of the lab's clone creature. Live captures use 2400 for the
# owner's clone and 0x9c4c+ for other players'; 40000 stays clear of every
# lab allocation (tutorial/NPC spawns start at 2000, zone mobs stay below).
CLONE_WORLD_ID = 40000
CLONE_CAST_COOLDOWN_SECONDS = 1.5
# Clone order modes (C2S 0x87, sender 0x4f151e; HUD buttons btnPet*State and
# F1-F4 share it): body [mode byte][word]. Bits: 1 passive (attack the
# owner's target), 2 return (momentary recall), 4 auto-attack toggle,
# 8 standby toggle. The toggle-off form of 4/8 is mode 0. Default stance
# at spawn is passive (1), matching the live entry bundle (S2C 0x87
# stance byte) and the clone following/casting without any order frame.
CLONE_ORDER_OPCODE = 0x87
CLONE_MODE_PASSIVE = 0x01
CLONE_MODE_RETURN = 0x02
CLONE_MODE_AUTO = 0x04
CLONE_MODE_STANDBY = 0x08
CLONE_MODE_DEFAULT = CLONE_MODE_PASSIVE
CLONE_STATE_OPCODE = 0x87
CLONE_STATE_KIND = 0x81
# Drop-to-ground request (18 Oct 2026, static finding). Two client functions
# send the exact same operation before zeroing their local slot:
#   * bag window 0x4b06e4: tagBaseItem at [char+0x12b4 + slot*0x18], then
#     0x4f0f76(container 3, cmd 0xff, slot, arg4 0xff, 0); it then requires
#     IsEnableDrop (use-type 0x20a or 0x20e, 0x4f7ac2) before clearing the
#     entry and refreshing the grid.
#   * cash wrapper 0x4a68a9: entry [char+0x283b + slot*0x18], same
#     0x4f0f76(4, 0xff, slot, 0xff, 0), then IsEnableDrop (0x20a only).
# Live evidence: interactive-20261018-065332 t=136.986 sent
# "03 ff 34 ff 00 00 00 00" (bag slot 52) after the user dragged an item out;
# the old lab logged operation_ignored. cmd 0xff with arg4 != 0xff is left
# alone (other windows use 0xff for unrelated actions).
DROP_OPERATION_CMD = 0xFF
DROP_OPERATION_ARG4 = 0xFF
# User-verified inversion (18 Oct 2026, live runs 131105 + 143848): the
# trash-bin drag and the drag-out drop are swapped from the earlier static
# guess. Run 143848 shows both trash throws as cmd 0xff (slots 5 and 2, whole
# 40 stacks, arg4 0xff) and every drag-out drop as cmd 5 with arg5 = the
# cursor count ("03 05 00 00 01 00 00 00" x3 there; the whole stack in run
# 131105 as "03 05 00 00 28 00 00 00"). The two rendered ground objects of
# run 143848 (two potions on the ground in the user's screenshot) came
# from the cmd 0xff trash frames. Wire semantics now: cmd 0xff + arg4 0xff
# = trash-bin delete, permanent, never a 0x44; cmd 5 = drop arg5 items to
# the ground as a lootable object. cmd 0xff with arg4 != 0xff stays alone.
GROUND_DROP_OPERATION_CMD = 5
# S2C 0x45 removes ground objects: body = dense u16 list of object ids
# (handler 0x4d9b8d walks len/2 entries, 0x4120a0 lookup, type 6/7 = picker).
# Real capture: "0x45 c509" after "0x44 c509".
GROUND_ITEM_REMOVE_OPCODE = 0x45
# Ground loot is server-driven in the captures: the tutorial coin/item spawns
# (0x44), the player walks onto it and the real server answers with the reward
# frame (0x5a, a currency/point delta) plus "0x45 <id>" ~1 s later -- no C2S
# pickup request appears anywhere in the verified senders. The lab mirrors that
# with a proximity rule over the client's own position reports.
LOOT_RADIUS_UNITS = 150  # packed position is 1/100 unit -> 1.5 world units
# C2S frames that carry the client's packed position: 0x4e (entry report),
# 0x46 (movement report, 8 B body), 0x48 (move with a trailing u16, 10 B) and
# the 0x49/0x4b reports the walk emits between 0x48s (8 B each, same packing).
POSITION_REPORTS = {0x4E: 8, 0x46: 8, 0x48: 10, 0x49: 8, 0x4B: 8}
# [Potal] type-0 gates: qeon/catalog/portals.json is the full graph extracted
# from every zone MIF by qeon/tools/portal_catalog.py (gate coords are the
# MIF's packet units in cm; destinations are the arrival markers in the
# target zone MIFs, or the gate's inline dest fields when the marker name is
# absent there). The warp bundle is built from the target scene's spawn
# catalog (qeon/catalog/<zone>-spawns.json), which re-creates that zone's
# devices (gates, tornado gates, cannons) and NPCs/mobs. Every resolved zone
# has a scene: hand scenes in scenes.json first (first match wins, so their
# default spawn points are unchanged), then scenes-generated.json. Portals
# fire on the rising edge (outside -> inside the radius), so a launcher can
# be reused and a gate does not re-fire while the player stands in it. The
# radius covers the gate/device box (2x2 m) around the portal centre.
PORTAL_RADIUS_UNITS = 250

# Lab names kept for the gates the hand table used to carry, plus the scene
# its arrival marker used to land on. Everything else keeps its MIF gate name.
PORTAL_ALIASES = {
    (97, "PirkeTown_G_to_Sarronea"): "east-marimo",
    (97, "PirkeTown_G_to_gaul_nor"): "west-avalon",
    (75, "Sarron_east_P_01"): "sarron-return",
    (75, "Sarron_east_W_D01@"): "sarron-tornado-north",
    (75, "Sarron_east_W_D02@"): "sarron-tornado-plaza",
    (65, "gaul_north_P_02"): "gaul-return",
}
PORTAL_SCENE_OVERRIDES = {
    (75, "Sarron_east_P_01"): "pirke-d02",
    (65, "gaul_north_P_02"): "pirke-d1",
}

# Native launchers live in [DEVICE Info], not [Potal]: cannon pairings stay
# hand-kept here. Avalon cannons (client object row 799: impact type 3, jump
# power 1500, collision BBox_200_200). Native mechanism = S2C 0x5e
# LINK_TO_DEVICE (handler 0x4dbbda, 26-byte frame): the client resolves the
# character + device, reads the device row's impact type/jump power and runs
# its own jump arc between the two packed positions. 0x19 only snaps a
# position and cannot animate the cannon. Each cannon's landing is the device
# linked in [DEVICE Info] (the 4-number block after each row; the client draws
# the same pair as a dotted minimap line): cannon 1->seq 6, 2->9, 3->5, 4->7,
# 5->12, 6->14. The linked rows are TG_hand target markers (row 833, no
# collision mesh), so landing there cannot chain. A second 0x15 entry inside
# a loaded zone trips AObjManager.cpp:415, so no zone reload is used.
# Chico_Beach03 human cannons (client object row 790 BG_cannon_F, same
# LINK_TO_DEVICE mechanism as Avalon). Pairings from the MIF [DEVICE Info]
# link blocks: cannon seq 3 lists {1} -> TG_hand seq 1 (6686.5, 1424.85,
# 20015); cannon seq 4 lists {2} -> TG_hand seq 2 (3838, 1059, 13093).
# worldIds are the lab spawn ids (base 101 + seq). Without this table the
# map had no portals at all, so walking into a Chico cannon never fired
# it (user report 9 Des).
PORTAL_SPECIALS_BY_MAP_ID = {
    65: (
        {"name": "cannon-1", "gate": "BG_cannon_F_silver #1",
         "x": 7372, "y": 1072, "z": 6508, "scene": "gaul-cannon-1", "mode": "link",
         "deviceId": 103,
         "dest": {"zone": "Ah_gaul_north", "map_id": 65, "marker": "TG_hand seq 6",
                  "x": 3918, "y": 1674, "z": 10894}},
        {"name": "cannon-2", "gate": "BG_cannon_F_silver #2",
         "x": 2953, "y": 1729, "z": 10452, "scene": "gaul-cannon-2", "mode": "link",
         "deviceId": 104,
         "dest": {"zone": "Ah_gaul_north", "map_id": 65, "marker": "TG_hand seq 9",
                  "x": 7368, "y": 1008, "z": 5808}},
        {"name": "cannon-3", "gate": "BG_cannon_F_silver #3",
         "x": 5626, "y": 3331, "z": 18174, "scene": "gaul-cannon-3", "mode": "link",
         "deviceId": 105,
         "dest": {"zone": "Ah_gaul_north", "map_id": 65, "marker": "TG_hand seq 5",
                  "x": 10812, "y": 1556, "z": 7931}},
        {"name": "cannon-4", "gate": "BG_cannon_F_silver #4",
         "x": 10366, "y": 1601, "z": 8557, "scene": "gaul-cannon-4", "mode": "link",
         "deviceId": 109,
         "dest": {"zone": "Ah_gaul_north", "map_id": 65, "marker": "TG_hand seq 7",
                  "x": 7566, "y": 3380, "z": 15534}},
        {"name": "cannon-5", "gate": "BG_cannon_F_silver #5",
         "x": 1778, "y": 1097, "z": 6891, "scene": "gaul-cannon-5", "mode": "link",
         "deviceId": 112,
         "dest": {"zone": "Ah_gaul_north", "map_id": 65, "marker": "TG_hand seq 12",
                  "x": 14991, "y": 875, "z": 3068}},
        {"name": "cannon-6", "gate": "BG_cannon_F_silver #6",
         "x": 15795, "y": 934, "z": 3151, "scene": "gaul-cannon-6", "mode": "link",
         "deviceId": 114,
         "dest": {"zone": "Ah_gaul_north", "map_id": 65, "marker": "TG_hand seq 14",
                  "x": 2598, "y": 1107, "z": 7114}},
    ),
    4: (
        {"name": "chico-cannon-1", "gate": "BG_cannon_F #1",
         "x": 4559, "y": 1217, "z": 13398, "scene": "chico-cannon-1", "mode": "link",
         "deviceId": 104,
         "dest": {"zone": "Chico_Beach03", "map_id": 4, "marker": "TG_hand seq 1",
                  "x": 6687, "y": 1425, "z": 20015}},
        {"name": "chico-cannon-2", "gate": "BG_cannon_F #2",
         "x": 6512, "y": 1670, "z": 18582, "scene": "chico-cannon-2", "mode": "link",
         "deviceId": 105,
         "dest": {"zone": "Chico_Beach03", "map_id": 4, "marker": "TG_hand seq 2",
                  "x": 3838, "y": 1059, "z": 13093}},
    ),
}


def _load_portals_by_map_id() -> dict[int, tuple[dict, ...]]:
    """Generated [Potal] gates + hand cannon specials, keyed by mapId."""
    merged: dict[int, list[dict]] = {
        map_id: list(entries)
        for map_id, entries in PORTAL_SPECIALS_BY_MAP_ID.items()
    }
    try:
        catalog = json.loads((ROOT / "catalog" / "portals.json").read_text())
        scenes: dict[str, dict] = {}
        for name in ("scenes.json", "scenes-generated.json"):
            scenes.update(json.loads((ROOT / "catalog" / name).read_text()))
    except (OSError, ValueError) as exc:
        # Fail loud (Fase 1 step 3): a wrong content path must surface at
        # server build, not degrade to hand specials only.
        raise FileNotFoundError(
            f"portal catalog unreadable under resolved content root {ROOT} "
            f"(portals.json/scenes at {ROOT / 'catalog'}): {exc}") from exc
    # First scene per mapId (hand scenes first, so defaults are unchanged).
    scene_by_map_id: dict[int, str] = {}
    for scene_name, scene in scenes.items():
        scene_by_map_id.setdefault(scene["mapId"], scene_name)
    for row_text, gates in catalog["portals"].items():
        src_row = int(row_text)
        if src_row == 36:  # tutorial_map: gates are disabled by its zone script
            continue
        for gate in gates:
            dest = gate["dest"]
            key = (src_row, gate["gate"])
            merged.setdefault(src_row, []).append({
                "name": PORTAL_ALIASES.get(key, gate["gate"]),
                "gate": gate["gate"],
                "x": gate["x"], "y": gate["y"], "z": gate["z"],
                "scene": PORTAL_SCENE_OVERRIDES.get(
                    key, scene_by_map_id[gate["destRow"]]),
                "mode": gate["mode"],
                "dest": {"zone": gate["destZone"], "map_id": gate["destRow"],
                         "marker": gate["destMarker"],
                         "x": dest["x"], "y": dest["y"], "z": dest["z"]},
            })
    return {map_id: tuple(entries) for map_id, entries in merged.items()}


_PORTALS_BY_MAP_ID_CACHE: dict[int, tuple[dict, ...]] | None = None


def _portals_by_map_id() -> dict[int, tuple[dict, ...]]:
    global _PORTALS_BY_MAP_ID_CACHE
    if _PORTALS_BY_MAP_ID_CACHE is None:
        _PORTALS_BY_MAP_ID_CACHE = _load_portals_by_map_id()
    return _PORTALS_BY_MAP_ID_CACHE


def __getattr__(name: str):
    # Lazy portal catalog (PEP 562): importing constants no longer reads
    # catalog files at import time. First attribute access loads once.
    if name == "PORTALS_BY_MAP_ID":
        return _portals_by_map_id()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

# Tutorial mechanism (map 36, the new-character start). The recorded server
# zone script script/zone/tutorial_map.gm drives the whole tutorial: InitZone
# turns the boxes/gates/arrows/mobs off, SetEventFunction binds each MIF
# collision box to an EF_* handler, and the handlers call RunClientScript
# (delivered as S2C 0x6c, verified in var/artifacts/tutorial-scene-01),
# DoUserEventTrigger (tip/message triggers), SetObjectActivate, LinkToDevice and
# AddTimeEventFuncion timers. qeon/catalog/tutorial-driver.json is the
# machine-readable form of that script (qeon/tools/tutorial_driver_spec.py,
# regenerated by qeon/tests/test_tutorial_driver_spec.py) and the box geometry
# comes from the map's own spawn catalog (qeon/catalog/tutorial-spawns.json,
# MIF Key column).
TUTORIAL_MAP_ID = 36
TUTORIAL_DRIVER = ROOT / "catalog" / "tutorial-driver.json"
TUTORIAL_CATALOG = ROOT / "catalog" / "tutorial-spawns.json"
# The zone event table (Event/Dungeon/Tutoral.evt) resolved for the triggers
# the recorded zone script raises: DoUserEventTrigger(hZone, "WarpTown") ends
# the tutorial by moving the start point to Chico_Beach03.
TUTORIAL_EVENTS = ROOT / "catalog" / "tutorial-events.json"
# Creature table facts the tutorial server needs: hit points and the event a
# creature raises when it dies (data/heva_npc.xtb columns 10 and 35).
TUTORIAL_NPC_STATS = ROOT / "catalog" / "npc-stats.json"
# A trigger without actions of its own delegates to its numbered siblings
# (Mon_M1_Kasias_Dead -> Mon_M1_Kasias_Dead_1).
EVENT_PARENT = re.compile(r"^(.*?)[-_]\d+$")
# How deep the event table may chain triggers.
TUTORIAL_EVENT_DEPTH = 4
# C2S 0x52 is the quest/RPS opcode (NATIVE-QUEST.md): body is
# [subtype u8][entity id u16][group entry u16][arg4][arg5] -- subtype 0
# accepts, 1 completes. The entity at body+1 doubles as the client's
# selected creature for skill casts, and a fight session with 50 swings
# carried zero 0x52 frames, so a selection must never take hit points
# off anything. C2S 0x53 is the talk request (kind u8 + entity u16).
TUTORIAL_TARGET_OPCODE = 0x52
TUTORIAL_TALK_OPCODE = 0x53
# C2S 0x3d is the client using a world device: body is the device world
# id u16 (live t=162.998: lever 5645, answered 1 ms later by S2C 0x3d
# status state 1 for the same id). Distinct carrier from S2C 0x3d
# status pushes, same opcode number in the other direction.
TUTORIAL_DEVICE_USE_OPCODE = 0x3D
# Ground truth talk staging (captures/sesi-referensi): the player
# talks to Iris (C2S 0x53, entity 4000) exactly once in map 36, at t=44.824,
# and that talk runs the On_Scene03 chain (Z36_Event003 + pause + the Kasias
# creatures) -- not the crystal page. The frozen clickEvent (CL_Tu_M1_Irise) is
# the crystal page (.evt 0x1700), which the recorded server reached on its own once
# the Kasias trio fell (crystal 4045 + Z36_Event004 at t=76.718, crystal tip at
# 76.72), so a talk walks the pages listed here in order; a clickEvent not in
# the table talks to its .evt row directly.
TUTORIAL_TALK_PAGES = {
    "CL_Tu_M1_Irise": (
        "CL_Tu_M1_Irise-1",
        # The crystal page (the original clickEvent) is not talkable: the live
        # run reached it through the Kasias kill chain only (Z36_Event004 +
        # crystal 4045 at t=76.718), and a talk that reached it before a Kasias
        # fell would double the cutscene and the crystal spawn
        # (interactive-20261026-071655 rows 67..95 fired Z36_Event004 twice).
    )
}
# What the death row of a completed kill group chains into (same ground truth:
# the Kasias trio fell by t=65.3 with every individual kill silent,
# Mon_M1_Kasias_Dead then delivered TIP_Tutorial023 at 74.345 and the Iris
# conversation advanced; friend's server also delivered the crystal tip
# TIP_Tutorial012 at 76.72 behind the Z36_Event004 pause, so the lab hands that
# to its deferred-tip pass).
TUTORIAL_KILL_COMPLETION_LINKS = {"Mon_M1_Kasias_Dead": ("CL_Tu_M1_Irise", "TIP_CRYSTAL")}
# A talk page that also waits for a kill group to have fallen entirely (the
# statues' base creature-row name). Live order: the talk that ran the Kasias
# cutscene came at t=44.8, after the statue trio (15.1..30) and PotPalor were
# down; talking earlier would sandbox Kasias into the statue phase
# (interactive-20261026-071655 row 24: the talk at t=24.6 while statues stood).
TUTORIAL_TALK_KILLS = {"CL_Tu_M1_Irise-1": "MON_Tu_Pot_N_Desperate"}
# What hands the next phase over when a scene's cutscene pause releases (the
# client's own On_EventEnd, C2S 0x01). Ground truth (sesi-referensi):
# the statue combat page CL_Tu_M1_Irise-2 -- PotDesperate x3 + the combat
# arrows + TIP_ATTACK -- lit at t=15.117, after cutscene Z36_Event002's pause
# (EF_Scene02 / SCEBox1) released at t=12.789; the player never talked first.
# Keyed by the zone script handler that set the pause (upper case).
TUTORIAL_SCENE_RELEASE_PAGES = {"EF_SCENE02": "CL_Tu_M1_Irise-2"}
# A conversation page that waits for an earlier page to have run (live order:
# the statue page at t=15.1, Iris's talk -> Z36_Event003 at t=44.8, the crystal
# page on the Kasias kill chain at t=76.7). A talk that reaches a gated page
# before its prerequisite ran does nothing: the Kasias cutscene cannot be
# talked into existence while the statue phase still stands.
TUTORIAL_TALK_PREREQS = {"CL_Tu_M1_Irise-1": ("CL_Tu_M1_Irise-2",)}
# The swing itself: the live client reports every attack as C2S 0x4d --
# [u8 combo][8-byte packed position][u16 attack id][u16 target id]. A 137 s
# tutorial capture carried exactly 50 of them against 50 player-on-monster
# S2C 0x4e hits, each answered ~6 ms later, so this is the frame a swing sends.
# C2S 0x4c exists too (3 frames across two captures) but carries no target, so
# it stays as a proximity fallback for a client that reports that way.
TUTORIAL_SWING_OPCODE = 0x4D
TUTORIAL_SWING_LEGACY_OPCODE = 0x4C
# The creature answers the first hit it takes with one small hit on the player
# so the player's own bar moves as well (the live statues hit back for 32..59
# against a 9869 HP character; the lab character has 80 HP, so one 8-point
# counter per creature keeps the bar visibly alive without risking a death).
# Kill reward: the recorded server answers a kill with S2C 0x5a carrying the
# character's new total experience (575, 1150, 1725 for three identical
# statues), which the client prints as "EXP n". The lab sends the creature's
# own column-7 value; the retail server visibly scales it by the level gap
# (575/3199 ~ 0.18 for a lv70 versus lv60), which the lab does not reproduce.
TUTORIAL_REWARD_OPCODE = 0x5A
TUTORIAL_COUNTER_DAMAGE = 8
# Hit points the lab's own spawn frame carries (world_packets buildSpawn default,
# body+13 of S2C 0x15): the estimate the counter floor works from.
TUTORIAL_LAB_PLAYER_HP = 80
# The counter stops below this player HP so a long fight through every tutorial
# creature can never push the character into a death state. The lab sends 80 HP
# in the 0x15 spawn (world_packets buildSpawn default); the client may own a
# larger pool, so the floor only has to be conservative.
TUTORIAL_COUNTER_FLOOR = 24
TUTORIAL_TARGET_OFFSET = 1
# The client's own skill cast: C2S 0x62 body [u8 slot][8-byte packed
# position][u8 heading]. The slot byte is the index into the character's
# owned-skill list (char+0x5046, the 0x16 subtype-0xe0 frame), and the
# position is where the character stood when it cast. The recorded server answers
# such a cast with the impact (S2C 0x62) and the hit (S2C 0x66); without
# them the client keeps its cast lock and the character cannot move.
SKILL_CAST_OPCODE = 0x62
SKILL_CAST_BODY_BYTES = 10
# The client's own targeted-skill request: C2S 0x63 body [u8 owned index]
# [u16 target world id][u8 hit index]. Skills the client classifies as
# needing a current target (live 20261020: 2331 at t=28.758, then 2332/
# 2333) leave through this frame instead of 0x62; the recorded server
# answers S2C 0x63 [skill][actor][target][... hit][zeros], 0x68 [actor],
# then the 0x66 hit. Without a current target the client never sends it
# and prints the need-a-target string instead (user report 9 Des).
SKILL_TARGET_CAST_OPCODE = 0x63
# Live pacing of a cast round: the second 0x66 tick lands about 1.07 s after
# the cast (captures/sesi-referensi.txt 56.544 -> 57.612, the
# tooltip's own «x 2(times)» sub-hits) and the cast ends ~2.5-2.9 s after the
# impact — every one of the nine live casts was closed by `0x6a [caster]`,
# matching Wind Spin's 발동후 유지 시간 (post-activate hold) of 2500 ms
# (skill_list.xtb row 2334). The 0x6a handler (0x4dae42) runs
# 0x481412(entity, 1): the full cast-lock clear; the 0x67 settle only clears
# one lock bit, so a settle without the cast end leaves the whirl looping.
SKILL_TICK_DELAY = 1.0
SKILL_CAST_END_DELAY = 2.6
# The client reports its position only when a move starts or stops, so a tick
# due between two reports is resolved by interpolating the player's position
# at the tick's own timestamp. When the tick falls after the newest report the
# builder retries briefly to catch the report that closes the move.
POSITION_RETRY_DELAY = 0.15
POSITION_RETRY_LIMIT = 3
POSITION_SAMPLE_WINDOW = 10.0
# skill_list.xtb column 9 (스킬타입): 7 = Enhancing. This is NOT the
# self/enemy split — column 19 (target type) is: type-7 rows come in both
# flavours (49 Quick Move target 1 = self buff; 547 Sword Crash / 534
# Earthquake target 2 = enemy attacks carrying st_c_stun). The skill
# responder branches on targetType; this constant only names column 9 for
# readers of the row layout (and the re-export in interactive_server).
ENHANCING_SKILL_TYPE = 7
# The wire shape that activates an Enhancing skill's status is not in any
# live capture (no player buff cast exists in 20/21 Oct), so the reply is a
# controlled probe: QC_BUFF_PROBE picks the candidate below ("off" keeps the
# pre-buff damage behavior as the control).
BUFF_PROBE_MODES = ("off", "impact", "impact-flag1", "selftick",
                    "selftick-status", "extended-status", "extended-dummy",
                    "extended-badskill", "selftick-settle", "selftick-dmg",
                    "heal-sync")
# The practice creature the tutorial lab places next to the character: the
# recorded map keeps every monster more than two thousand units away, so a
# cast skill never has a target in range there. It reuses the tutorial's own
# Kasias row (heva_npc row 448) -- a creature the client can select (the
# Statue of Despair rows are props for the client, and a click on them never
# becomes a target) -- and a world id of its own.
TUTORIAL_PRACTICE_DUMMY_ROW = 448
TUTORIAL_PRACTICE_DUMMY_SEQ = 48
TUTORIAL_PRACTICE_DUMMY_KEY = "LAB_PracticeDummy"
TUTORIAL_PRACTICE_DUMMY_OFFSET = 150

# Live static melee hits measure at most 250 units centre-to-centre
# (captures 20261020/21); 300 covers moving-target interpolation lag.
TUTORIAL_ATTACK_RANGE_UNITS = 300.0
# Sight gate for the tutorial chase tick (NATIVE-ROAMING.md): movers spawned
# by the entry burst sit in later rooms and must not rush the player across
# the map. 15 m, the guard leash pattern from list_newai.xtb.
TUTORIAL_ROAM_SIGHT_UNITS = 1500.0
# Tutorial chase streams S2C 0x49 position steps at this cadence (the
# 0x47 MoveTo leg is rejected by the client's nav validation for these
# spawns and crashed boot probes; 0x49 snap+walk-anim is the broadcast
# shape other players use in captures). See NATIVE-ROAMING.md.
TUTORIAL_ROAM_TICK_SECONDS = 0.05
# Kasias bite cadence from the live tutorial capture
# (20261021-131634): each Kasias lands a 59-damage hit every
# ~2.70 s while engaged (statues: 32 every ~2.73 s).
TUTORIAL_ROAM_ATTACK_COOLDOWN_SECONDS = 2.7
# Leash radius from a mover's anchor (its spawn placement): beyond this
# the chase drops, the creature respawns at the anchor at full HP
# (user report 10 Des: Kasias followed forever with no aggro break).
TUTORIAL_ROAM_LEASH_UNITS = 2500.0
# World id base of the entity spawns (world_packets.cjs ENTITY_ID_BASE): the
# tutorial's NPC/MOB rows are entities 2000 + seq.
TUTORIAL_ENTITY_ID_BASE = 2000
# Scene-managed creatures the InitZone turns off (Kasias x3, PotDesperate,
# PotPalor, BOSS/BloodKnight) and the event-table crystal spawns
# (MON_Tu_Crystal_N_1/2/4) have no free id in the 2000+seq catalog range, since
# the 48-seq list is fully assigned at zone load. The recorded server ids them by
# count order (4038..4048 in captures/sesi-referensi), so the lab
# hands lazy spawns the same tail: 2000 + 96 + n (lab choice, documented).
TUTORIAL_LAZY_ENTITY_SEQ = 96

# Combat outside the tutorial. Every scene in qeon/catalog/scenes.json names a
# spawn catalog, and each of them carries the zone's [REGEN Point] monster
# pools (Chico_Beach03 alone has 217 entries), so a swing after the tutorial
# can resolve against the zone's own rows instead of falling silent.
ZONE_SCENES = ROOT / "catalog" / "scenes.json"
# world_packets.cjs MOB_ID_BASE: roaming enemies are 2100 + seq, a different
# range from the tutorial's 2000 + seq entity list.
ZONE_MOB_ID_BASE = 2100
# Same live-measured envelope as the tutorial melee gate (300).
ZONE_COMBAT_RANGE_UNITS = 300.0
# The MIF stores one centre and radius per pool; the encoder spreads its
# entries on a golden-angle spiral so every run sends identical bytes.
ZONE_SPIRAL_ANGLE = 2.399963229728653
ZONE_SPIRAL_MAX_REACH = 240.0
# A zone creature answers its first hit so the player's own bar moves in a
# fight, like the live statues that hit back for 32..59. The lab character's
# attack frame carries 80 HP, so the counter stays well inside that estimate
# and the same floor the tutorial uses stops it long before a death state.
ZONE_COUNTER_DAMAGE = 24
# Roaming/aggro tick (9 Des 2026; proof in NATIVE-ROAMING.md). The client has
# no idle NPC AI of its own: S2C 0x47 (handler 0x4d9f1f) hands a creature
# (type 6/7) a destination through AObjNPC vfunc+0x3c, which pathfinds and
# walks there at the row speeds (heva_npc c26/c27); the packed heading bits
# read 0 = walk, 1 = run, and the trailing word is 0 in every live capture.
# The recorded server sends one 0x47 per destination leg (town NPC legs
# 5-9 s apart in captures/20261025-190213.txt) and run corrections
# ~0.45 s apart while a creature chases (20261021-131634.txt). Sight/leash
# numbers are lab choices: the .aip server scripts are not in the client
# data, only the guard pattern in list_newai.xtb (sight 10 m, leash 15 m).
ZONE_ROAM_TICK_SECONDS = 0.05
# Stream range: only creatures within this distance of the player get
# position steps. Streaming all 217 beach mobs at 20 Hz crashed the
# client within seconds (roam-probe-06..16 family); the recorded
# server likewise only updates the player's area.
ZONE_ROAM_STREAM_RANGE_UNITS = 3000.0
# Grace after the first player position report before streaming
# starts: the resume entry bundle (322 frames) loads assets async,
# and position steps landing on not-yet-loaded models crashed the
# client on the first legs (manual session 052742).
ZONE_ROAM_ENTER_GRACE_SECONDS = 5.0
# Cap on movement legs per tick: two legs in one flush crashed the
# client inside MoveTo's ground snap while single legs survived
# (roam-probe-06/07/08/09/10/11 vs 12). One per 0.5 s tick still gives
# every creature a fresh destination every few seconds.
ZONE_ROAM_MAX_LEGS_PER_TICK = 1
ZONE_ROAM_CHASE_CORRECT_SECONDS = 0.45
ZONE_ROAM_SIGHT_UNITS = 1000.0
# Lab deviation (10 Des 2026, user decision): Defense-AI creatures aggro at
# this short sight instead of never. Retail Defense ids are 비선공
# (list_newai.xtb) and beach pools are all Defense, so without this no zone
# mob ever visibly fights the player first. 400 units = 4 m: contact range,
# well inside the hostile sight above.
ZONE_ROAM_DEFENSE_SIGHT_UNITS = 400.0
# Wander legs go to a ring point inside the pool (radius * 0.75, capped
# here) instead of the old home<->spiral ping-pong (<=240 units), which
# read as standing still in manual sessions.
ZONE_ROAM_WANDER_MAX_UNITS = 900.0
ZONE_ROAM_LEASH_UNITS = 2500.0
ZONE_ROAM_ATTACK_COOLDOWN_SECONDS = 2.0
ZONE_ROAM_IDLE_MIN_SECONDS = 1.0
ZONE_ROAM_IDLE_MAX_SECONDS = 4.0
ZONE_ROAM_WALK_FALLBACK = 200.0
ZONE_ROAM_RUN_FALLBACK = 350.0
# A creature starts biting once the player is inside its row attack range
# (heva_npc c25) plus this body allowance, in packed units (1/100 m).
ZONE_ROAM_BODY_ALLOWANCE_UNITS = 150.0
# The open-world attacker, fitted from the live C4 dataset (25 Okt run: the
# level-24 character's basic swings). Implied attack totals across both beach
# rows span [189..205], and the script's roll is RANDOM(iMax - iMin) on top of
# a minimum, so the profile is min 189 / max 206 (exclusive). The lab carries
# no weapon sheet yet, so every open-world attacker borrows this span until
# M4 models attacker stats from the character's equipment.
ZONE_ATTACK_MIN = 189
ZONE_ATTACK_MAX_EXCLUSIVE = 206
# Device rows carry their collision size in the row name ("BBox_2500*150*900");
# the four BBox_HUGE rows share one weather PBM and carry no size in the name,
# so they fall back to a radius. That radius is measured, not assumed: the
# placement lines in tutorial_map.mif carry explicit bounds
# (-10000..10000 on both horizontal axes, 0..20000 vertical), matching the
# BG_ground_weather.PBM vertex bounds exactly (20,000 cube) -- a circle of
# the half-extent covers every in-area position the tutorial uses. Whether
# the MIF y is a box base or its centre is not pinned by the evidence and
# the tutorial floors sit ~300 units apart (4789/5166/5494), so the vertical
# band adds slack instead of assuming either reading.
TUTORIAL_BOX_DIMENSIONS = re.compile(r"BBox_(\d+)\*(\d+)\*(\d+)")
TUTORIAL_HUGE_RADIUS_UNITS = 10000
TUTORIAL_VERTICAL_SLACK_UNITS = 150

# The recorded zone script never starts scene 1: on the recorded server the
# new-character flow does. Live capture captures/sesi-referensi:
# the 0x15 entry (map 36) lands at t=1.105 and S2C 0x6c arrives at t=2.938 with
# body e015 0000 | 00c03e805081a60a | "Z36_Event001\0" -- object id 0x15e0 (the
# DemonGate the client already had) and a packed position of (8032, 5453, 5384),
# one unit off the gate's MIF row. The lab therefore plays the same intro
# cutscene 1.8 s after the driver arms (measured delay), anchored at
# Key_Eff_M1_DemonGate like the recorded EF_Scene02 call for scene 2.
TUTORIAL_ENTRY_SCENE_NAME = "Z36_Event001"
TUTORIAL_ENTRY_SCENE_OBJECT = "Key_Eff_M1_DemonGate"
TUTORIAL_ENTRY_SCENE_DELAY = 1.8
# Synthetic handler name for that lab-side entry scene (the .gm has no handler
# for it, so it must not appear in tutorial-driver.json).
TUTORIAL_ENTRY_SCENE_HANDLER = "__entry_scene01"

# TU_Step, the tutorial's up/down moving platform (list_object row 588,
# motionOn MOVE_300_UP_DOWN). Its S2C 0x3f spawn (world id 3502, fieldC 3)
# arrived byte-exact from the live capture, yet the platform stood still in
# the lab: capture sesi-referensi also carries S2C 0x3d
# (handler 0x4da965: u16 id @body+0, object must be type 3, then
# 0x486015(obj, u8 @body+10, u16 @body+11)) for id 3502 with state (3, 0) --
# first at t=6.245, then every ~4.5 s, 79 times in the whole capture
# (measured median interval 4.512 s over those frames, 9 Des),
# and no other packet ever names 3502. The lab never sent 0x3d at all.
TUTORIAL_PLATFORM_OBJECT_ID = 3502
TUTORIAL_PLATFORM_STATUS_STATE = 3
TUTORIAL_PLATFORM_SYNC_FIRST_DELAY = 5.0
TUTORIAL_PLATFORM_SYNC_INTERVAL = 4.5

# TU_water_up, the tutorial fountain (list_object rows 808/809, MIF
# Key_Dev_R2_Water3 / Key_Dev_R2_Water1): a BBox_200_500 collision box with
# actionType 1, impactType 2, jumpPower 300 and motionOn BG_water_up. Live
# entry (captures/sesi-referensi t=1.289) spawns the ground base
# as row 809 id 3501 and the column as row 808 id 3503 (fieldC 0, tail 0x40)
# either side of TU_Step id 3502; the tutorial fixture now carries both
# byte-exact. The bounce itself is server-driven like the cannons: when the
# recorded server sees the player grounded in the pit it answers the
# position report with S2C 0x5e LINK_TO_DEVICE (character, device 3503,
# start == end == the reported packed position; t=139.751/141.809/144.442,
# 2.1-2.6 s apart) immediately followed by S2C 0x3d object-status
# (state 0, flags 0x4000 -- the 0x40 byte at body+12) for 3503, and the
# client runs the vertical jump from
# the device row's impact type / jump power.
TUTORIAL_WATER_OBJECT_ID = 3503
TUTORIAL_WATER_X = 14115
TUTORIAL_WATER_Y = 5229
TUTORIAL_WATER_Z = 14838
TUTORIAL_WATER_RADIUS_UNITS = 250
# Grounded bands only: pit floor reports sit at y 5161..5165 and the rim
# steps at y 5231..5242 (live trigger reports and lab run 102825). Firing
# mid-fall cancels the downward momentum and the bounce comes up short --
# user report 9 Des: the lab bounce felt low and did not repeat on
# landing. The band between the steps (5175..5220) is falling/airborne
# space and stays unfired.
TUTORIAL_WATER_GROUND_BANDS = ((5150, 5175), (5220, 5250))
# Live gaps were 2.1-2.6 s with an actively walking player generating
# reports; the lab also re-checks on a 0.5 s scheduler tick against the
# last reported position (cooldown 1.0 s), so a player who lands and
# stands in the pit bounces again without needing a fresh move report --
# the client only reports position at move start/stop. The tick keeps the
# bounce cadence at roughly the live one while removing the idle stall.
TUTORIAL_WATER_COOLDOWN_SECONDS = 1.0
TUTORIAL_WATER_TICK_SECONDS = 0.5
TUTORIAL_WATER_STATUS_STATE = 0
TUTORIAL_WATER_STATUS_FLAGS = 0x4000

# The tutorial's two human cannons (BG_cannon_F_silver row 799 id 2200,
# BG_cannon_R_silver row 798 id 2201; live entry t=1.289 spawns both
# byte-exact -- now in the fixture like TU_Step/water). Each is linked in
# [DEVICE Info] to a TG_hand marker: cannon_F (1900,6320,7840) -> seq 31
# (5712,5486,4666), cannon_R (12371,5863,16904) -> seq 109
# (8943,6434,18115). Live launch (t=150.942 cannon_R, t=235.993 cannon_F):
# the position report inside the cannon box is answered with S2C 0x3d
# status (1, 0) then S2C 0x5e LINK_TO_DEVICE (start == the report, end ==
# the TG_hand marker), and the client runs the arc from the row's impact
# type 3 / jumpPower 1500; the follow-up S2C 0x46 lands seconds later in
# live, which the lab's proven launcher pattern sends immediately instead
# (worker device-link default, see PortalWarps). The trigger region is the
# same 250-unit 3D sphere the open-zone cannons use; firing is
# edge-triggered so standing in the box does not relaunch.
TUTORIAL_CANNON_RADIUS_UNITS = 250
TUTORIAL_CANNONS = (
    {"object_id": 2200, "x": 1900, "y": 6320, "z": 7840,
     "dest": {"x": 5712, "y": 5486, "z": 4666}},
    {"object_id": 2201, "x": 12371, "y": 5863, "z": 16904,
     "dest": {"x": 8943, "y": 6434, "z": 18115}},
)

# BG_gate_ff_01 warp gate (seq 108, live id 5708) at the Stone Barriers
# landing: live t=159.625 report (7241,18116,6452) is ~68 units from the
# gate centre (7207,6440,18058) and 8 ms after the last report at
# (7238,18117,6452) the server answers with a full map-36 re-entry
# (0x15 spawn (3221,16291,6271) at t=159.653, then the whole entry spawn
# burst). The previous report at (7377,18171) is ~204 units out and drew
# no warp, so the trigger radius sits between: 120 units, 3D like the
# cannons. Firing is one-way (the tutorial never returns here).
TUTORIAL_GATE_WARP_RADIUS_UNITS = 120
TUTORIAL_GATE_WARP = {"x": 7207, "y": 6440, "z": 18058}
TUTORIAL_GATE_SPAWN = {"x": 3221, "y": 6271, "z": 16291, "heading": 0}
# TU_STONEMAN_GATE / _BOX pairs (rows 585/586, Key_Dev_M{1,2,4}_Gate and
# _ColBox1): live spawns every pair in the entry burst with fieldC 2
# (ids 5601/5614 at t=1.282) so the statue and its collision box stand
# from the start, and answers each crystal death with S2C 0x3d status
# (state 3 for the pair's own gate, state 1 when Mon_Crystal4_Dead
# re-activates the M1 pair: t=80.687/131.101/227.993 clusters). The lab
# used to spawn+0x6a the gate at crystal death instead, which put the
# statue up exactly when the live run breaks it open (user report,
# 9 Des: path east open before the marble, closed after).
TUTORIAL_STONEMAN_GATE_ROWS = (585, 586)
TUTORIAL_STONEMAN_GATE_SPAWN_FIELDC = 2
TUTORIAL_STONEMAN_GATE_STATE_OPEN = 3
TUTORIAL_STONEMAN_GATE_STATE_LIVE = 1
# Visual devices live carries in its entry burst (t=1.282/1.289) with a
# per-device initial state: key -> (fieldC, tail). Decompile proof
# (9 Des, Ghidra 12.2 on the runtime dump): spawn wrapper 0x4896ad ->
# 0x508a60 applies the same status logic as the 0x3d handler 0x486015
# at spawn time; the fieldC low byte is the initial state (its value
# mod 3 selects the device action table) and the following word is
# flags (0x8000/0x4000 bits). The stone-man gate pairs are handled
# separately above and are not repeated here.
TUTORIAL_DEVICE_ENTRY_STATES = {
    "Key_Dev_M1_ColBox4": (2, 0),
    "Key_Dev_M1_ColBox7": (2, 0),
    "Key_Dev_M2_ColBox5": (2, 0),
    "Key_Dev_M3_ColBox4": (2, 0),
    "Key_Dev_M3_Lever": (0, 0),
    "Key_Dev_M4_ColBox2": (2, 0),
    "Key_Eff_M1_DemonGate": (0, 0),
    "Key_Eff_M1_DemonGateLeft": (0, 0),
    "Key_Eff_M1_DemonGateRight": (0, 0),
    "Key_Eff_M1_DemonGateTop": (0, 0),
    "Key_Eff_M1_Portal": (2, 128),
    "Key_Eff_M1_Arrow1": (2, 0),
    "Key_Eff_M1_Arrow2": (2, 0),
    "Key_Eff_M1_Arrow3": (2, 0),
    "Key_Eff_M1_Arrow4": (2, 0),
    "Key_Eff_M1_Arrow5": (2, 0),
    "Key_Eff_M1_Arrow6": (2, 0),
    "Key_Eff_M1_Arrow7": (2, 0),
    "Key_Eff_M1_Arrow8": (2, 0),
    "Key_Eff_M1_Arrow9": (2, 0),
    "Key_Eff_M1_Arrow10": (2, 0),
    "Key_Eff_M1_Arrow11": (0, 0),
    "Key_Eff_M1_Arrow12": (0, 0),
    "Key_Eff_M1_Arrow13": (0, 0),
    "Key_Eff_M1_Arrow14": (0, 0),
    "Key_Eff_M1_Arrow15": (2, 0),
    "Key_Eff_M1_Arrow16": (2, 0),
    "Key_Eff_M2_Arrow1": (2, 0),
    "Key_Eff_M2_Arrow2": (2, 0),
    "Key_Eff_M2_Arrow3": (2, 0),
    "Key_Eff_M2_Arrow4": (2, 0),
    "Key_Eff_M3_Arrow4": (2, 0),
    "Key_Eff_M3_Arrow6": (2, 0),
    "Key_Eff_M3_Arrow7": (0, 0),
    "Key_Eff_M3_Arrow8": (0, 0),
    "Key_Eff_M3_Warp": (2, 128),
    "Key_Eff_M4_Arrow1": (2, 0),
    "Key_Eff_M4_Arrow2": (0, 0),
    "Key_Eff_M4_Arrow3": (0, 0),
    "Key_Eff_M4_Arrow4": (0, 0),
    "Key_Eff_M4_Arrow5": (0, 0),
}
# Demon-gate rows whose live activation is a one-shot break effect:
# 0x3d state 1 with flags 0x8000 at every crystal death cluster
# (t=80.687 Left, t=131.101 Right, t=156.007 Top, t=227.996 gate).
TUTORIAL_DEVICE_BREAK_ROWS = (584, 611, 612, 613)
TUTORIAL_DEVICE_BREAK_FLAGS = 0x8000
# (trigger, device key) -> (state, flags) where the zone event record's
# plain Key_ action is an OFF in the live run (state 1 frames at the
# cluster times), overriding the default on=3/off=1 rule.
TUTORIAL_DEVICE_STATUS_OVERRIDES = {
    ("CL_Tu_M1_Irise-2", "Key_Eff_M1_Arrow1"): (1, 0),
    ("CL_Tu_M1_Irise-1", "Key_Eff_M1_Arrow1"): (1, 0),
    ("CL_Tu_M1_Irise", "Key_Eff_M1_Arrow1"): (1, 0),
    ("Mon_M1_StateDesperate2_Dead", "Key_Eff_M1_Arrow4"): (1, 0),
    ("Mon_M1_StateDesperate1_Dead", "Key_Eff_M1_Arrow5"): (1, 0),
    ("Mon_M1_StateDesperate3_Dead", "Key_Eff_M1_Arrow6"): (1, 0),
    ("Mon_M1_StateDesperate3_Dead-0", "Key_Eff_M1_Arrow4"): (1, 0),
    ("Mon_M1_StateDesperate3_Dead-0", "Key_Eff_M1_Arrow5"): (1, 0),
    ("Mon_M1_StateDesperate3_Dead-0", "Key_Eff_M1_Arrow6"): (1, 0),
    ("Mon_M1_StateDesperate3_Dead-0", "Key_Eff_M1_Arrow8"): (1, 0),
    ("Mon_M1_StatePalor_Dead", "Key_Eff_M1_Arrow6"): (1, 0),
    ("Mon_Crystal1_Dead", "Key_Eff_M1_Arrow9"): (1, 0),
    ("Mon_Crystal2_Dead", "Key_Eff_M2_Arrow2"): (1, 0),
    ("Mon_Crystal4_Dead", "Key_Eff_M4_Arrow1"): (1, 0),
}
# Devices the live re-entry burst re-spawns at t=159.678, restricted to
# the ones the lab fixture also carries plus the M4-route arrows/bridges:
# both cannons (live ids), the fountain pair, TU_Step, the two bridge
# boxes on the walk to cannon_F and the arrow-down markers above the
# cannons and at the M4 spawn. Rows/fieldC/tail/headings are the live
# 0x3f bodies byte for byte.
# Entity ids the live re-entry burst also omits (the BG wyvern pair
# seq8/9 at (13824,10274): base 2000 + seq). The lab fixture entry carries
# the same live set, so the gate-warp entity list excludes them too --
# sending the pair put a second fire-breathing wyvern in the arena. The
# BG LINK template (3004) is excluded with them: live spawns it beside
# its 3005 partner, but in the lab client it renders as a second wyvern
# (doubled heads in the Wyvern King arena, user report 9 Des).
TUTORIAL_GATE_EXCLUDED_ENTITY_IDS = (2008, 2009)
TUTORIAL_BG_LINK_TEMPLATE = 3004
# Floor-fire columns (TR_FIRE_UP_2, row 527, ids 5602-5613 in
# TUTORIAL_GATE_DEVICES below): spawned byte-exact in both entries, the
# lab client shows only their smoke base -- the TR_FIRE_UP motion never
# starts (user report 9 Des, run 111139). Live sends no status for them
# (the pembanding client plays the motion from spawn alone), so the lab
# mirrors the TU_Step activation, but periodic: the trap cycle is
# ambient -- erupt, short pause, erupt again -- not stepped on once
# (user correction 9 Des: a one-shot status on approach erupted once
# and never again). The lab therefore re-sends S2C 0x3d (3, 0) for every
# column on the TU_Step cadence (first tick 5.0 s after arming, then
# every 4.5 s; the only measured motion-loop cadence in this codebase,
# tune TUTORIAL_FIRE_CYCLE_SECONDS from client feel if the erupt/pause
# ratio is off). The gate warp needs no reset: the tick simply keeps
# applying to the respawned devices.
TUTORIAL_FIRE_STATUS_STATE = 3
TUTORIAL_FIRE_FIRST_DELAY_SECONDS = 5.0
TUTORIAL_FIRE_CYCLE_SECONDS = 4.5
TUTORIAL_GATE_DEVICES = (
    {"row": 527, "id": 5602, "fieldC": 0, "tail": 0,
     "x": 12779, "y": 6155, "z": 6500, "heading": 315},
    {"row": 527, "id": 5603, "fieldC": 0, "tail": 0,
     "x": 12917, "y": 6155, "z": 6356, "heading": 315},
    {"row": 527, "id": 5604, "fieldC": 0, "tail": 0,
     "x": 13050, "y": 6155, "z": 6219, "heading": 315},
    {"row": 527, "id": 5605, "fieldC": 0, "tail": 0,
     "x": 13192, "y": 6154, "z": 6078, "heading": 315},
    {"row": 527, "id": 5606, "fieldC": 0, "tail": 0,
     "x": 13418, "y": 6155, "z": 7208, "heading": 305},
    {"row": 527, "id": 5607, "fieldC": 0, "tail": 0,
     "x": 13580, "y": 6155, "z": 7087, "heading": 305},
    {"row": 527, "id": 5608, "fieldC": 0, "tail": 0,
     "x": 13746, "y": 6154, "z": 6975, "heading": 305},
    {"row": 527, "id": 5609, "fieldC": 0, "tail": 0,
     "x": 13901, "y": 6154, "z": 6862, "heading": 305},
    {"row": 527, "id": 5610, "fieldC": 0, "tail": 0,
     "x": 13907, "y": 6153, "z": 7947, "heading": 30},
    {"row": 527, "id": 5611, "fieldC": 0, "tail": 0,
     "x": 14077, "y": 6153, "z": 7844, "heading": 300},
    {"row": 527, "id": 5612, "fieldC": 0, "tail": 0,
     "x": 14239, "y": 6152, "z": 7747, "heading": 300},
    {"row": 527, "id": 5613, "fieldC": 0, "tail": 0,
     "x": 14413, "y": 6152, "z": 7650, "heading": 300},
    {"row": 799, "id": 2200, "fieldC": 0, "tail": 0,
     "x": 1900, "y": 6320, "z": 7840, "heading": 335},
    {"row": 798, "id": 2201, "fieldC": 0, "tail": 0,
     "x": 12371, "y": 5863, "z": 16904, "heading": 180},
    {"row": 809, "id": 3501, "fieldC": 0, "tail": 0,
     "x": 14115, "y": 5229, "z": 14841, "heading": 334},
    {"row": 588, "id": 3502, "fieldC": 3, "tail": 0,
     "x": 11069, "y": 5904, "z": 4907, "heading": 245},
    {"row": 808, "id": 3503, "fieldC": 0, "tail": 0x40,
     "x": 14115, "y": 5229, "z": 14838, "heading": 333},
    {"row": 591, "id": 3504, "fieldC": 0, "tail": 0,
     "x": 2284, "y": 6855, "z": 11721, "heading": 280},
    {"row": 591, "id": 3505, "fieldC": 0, "tail": 0,
     "x": 2292, "y": 6828, "z": 10746, "heading": 100},
    {"row": 867, "id": 3533, "fieldC": 0, "tail": 0,
     "x": 1887, "y": 6508, "z": 7845, "heading": 335},
    {"row": 867, "id": 3534, "fieldC": 0, "tail": 0,
     "x": 2802, "y": 6250, "z": 17066, "heading": 355},
    {"row": 863, "id": 3536, "fieldC": 0, "tail": 0,
     "x": 13405, "y": 5805, "z": 15949, "heading": 50},
    {"row": 867, "id": 3537, "fieldC": 0, "tail": 0,
     "x": 12351, "y": 6073, "z": 16896, "heading": 30},
)

# SetPause(hZone, level) travels as S2C 0x22 (stub 0x4d1f83 -> handler
# 0x4d95b0: u32 @body+0 + u8 @body+4 into the zone manager at [0x78c338]).
# The live capture shows both values of that u32: 4 while a scene holds the
# zone (EF_Scene02 = RunClientScript + SetPause(1)) and 0 when the client's own
# C2S 0x01 end-of-scene notification fires On_EventEnd -> SetPause(0).
TUTORIAL_PAUSE_MODE = 4
TUTORIAL_PAUSE_RUN_MODE = 0
TUTORIAL_PAUSE_FLAG = 0xFF
TUTORIAL_EVENT_END_OPCODE = 0x01

# The client only reports a position when a move starts or stops (0x48/0x46),
# so a straight walk can cross a whole box between two reports -- the recorded
# M1_Portal box is only 500 units deep and run tutorial-warp-01 walked through
# it unseen (reports at z=5371 then z=6644). The recorded server's movement system
# tracks the character continuously, so the driver sweeps the reported segment
# instead: sample every TUTORIAL_SAMPLE_STEP units, but only when the segment
# looks like a walk (bounded span and rise) so a real teleport cannot sweep the
# map. TUTORIAL_WALK_SPAN is the span always accepted (the client's reports are
# at most a few seconds apart); longer spans are accepted only if the elapsed
# clock time keeps the implied speed below TUTORIAL_WALK_SPEED.
# Walk speed measured from the live capture's position reports
# (296 reports, 92 moving segments): sustained samples cluster at
# 590-593 units/s with a hard ceiling of 598.5, i.e. a true walk
# speed of 600 diluted by move start/stop reporting (9 Des).
TUTORIAL_SAMPLE_STEP = 100.0
TUTORIAL_WALK_SPAN = 1500.0
TUTORIAL_WALK_SPEED = 600.0
TUTORIAL_WALK_RISE = 500.0

# S2C 0x44 creates one ground item (opcode index 0x1b -> stub 0x4d1d5b ->
# handler 0x4d98da -> AObjManager::CreateItem 0x48982e). Body 40 B:
#   +0..7  packed position (same 8-byte format as 0x15/0x42; CreateItem
#          0x489b46 decodes it with the 0x66c690 64-bit shift helper: X =
#          lo >> 9, Z = ((lo >> 15) | (hi << 17)) >> 13, Y = (hi >> 15) + 150)
#   +8..31 24-byte AInventory entry (IsValidItem 0x43cc00 asserted)
#   +0x20  u16 ground-object id (arg3: an existing id is unregistered first)
#   +0x22  u32 stored at obj+0xfc
#   +0x26  u16 stored at obj+0x100 (both mirrored from the capture)
# The picker model is the item table's own row field (stride 0x7c, u16 at
# +0x44): the live dump maps potion rows to 11/12 = file_drop.xtb Hp/Mp_potion
# (0x489a84 -> 0x78c0e4 type table -> row+0x44; 0 = "not droppable", the
# factory is skipped and CreateItem logs CreateItem3). The factory list itself
# is loaded at game start from data/file_drop.xtb (0x478765), so a nonzero
# index < 107 always resolves.
# Live capture referensi (src/res/tutorialBurst.json, real server) shows five
# frames: ids 0x09c5..0x09c9 (2501+ sequential), u32 = 0x13, trailing u16 = 0.
# The u32 at +0x22 is the loot-owner character id: CreateItem 0x489bb6 compares
# it with char+0x66a8 (the client's own character id -- 1 in the lab dumps,
# 19 in the pembanding session) and only on a match runs its "mine" branch, which
# is what the user's green pickup marker comes from. The lab therefore sends
# its own player id, not the capture's 19.
# S2C 0x4e is the batch variant (handler 0x4dcbd0): 8-byte prefix then N
# 0x26-byte records; not used by the lab.
GROUND_ITEM_OPCODE = 0x44
GROUND_ITEM_FLAG = 0x0000
GROUND_ITEM_FIRST_ID = 2501
# S2C 0x51 money sync: the pickup answer of a money ground item (tutorial
# statue/PotPalor loot, live t=18.940/22.922/26.722/33.062). 28-byte body =
# prefix "0001 0a00", u32 gold total, zeros. Live sent it right after the 0x45
# picker removal instead of any AddItem/blob, and re-asserted the last value
# every ~60 s; the re-entry 0x16 subtype-3 block carried gold 16 -- the same
# number -- so the u32 is the absolute wallet total, not a delta.
MONEY_SYNC_OPCODE = 0x51
MONEY_SYNC_BODY_BYTES = 28
MONEY_SYNC_PREFIX = "00010a00"
# Wallet cap the client clamps SetMoney to (system_option.xtb row
# Server_OP_LimitGold, 0x78c868 = 300000000; world_packets.cjs LAB_MAX_GOLD).
LAB_MAX_GOLD = 300000000
# The ground loot a tutorial kill leaves behind, by creature key (live
# captures/sesi-referensi: 0x44 ids 2501..2504 right after each
# death bundle at t=17.828/21.875/25.643/30.328, body = 8-byte packed position
# + AInventory key type 4 / content 0 / count 4 + ground id + owner id + 0
# flag). The captured packed positions sit about +40 x / +30..40 z units from
# the creature, where its last hit landed, so the lab keeps the captured bytes
# instead of re-deriving them; the serial field takes the lab's own player id
# (GROUND_ITEM_OWNER_ID) exactly the way its bag drops do, so the client draws
# its green pickup marker.
TUTORIAL_GROUND_LOOT = {
    "Key_Mon_M1_PotDesperate1": {"objectId": 2501, "position": "b4f03f10fe00bd0a"},
    "Key_Mon_M1_PotDesperate2": {"objectId": 2502, "position": "b4fc3b401301be0a"},
    "Key_Mon_M1_PotDesperate3": {"objectId": 2503, "position": "b3fa39d0fe00c00a"},
    "Key_Mon_M1_PotPalor": {"objectId": 2504, "position": "b4de3c902481be0a"},
}
# The loot body's own item identity: one 4-stack of the type-4 / content-0
# potion the live session dropped (decoded from the 24-byte entry right after
# each live 0x44 position).
TUTORIAL_GROUND_LOOT_ITEM = {"type": 4, "content": 0, "count": 4}
# C2S 0x4e is the client's own position report: 8-byte packed position (the
# digest of interactive-20261018-065332 shows "00a27f903a02c90a" =
# 16337,9129,5522,heading 0, already documented in NATIVE-WORLD). Tracking it
# lets a dropped item land where the player stands instead of the spawn point.
POSITION_OPCODE = 0x4E
# Lab world id of the spawned character; the S2C 0x50 handler resolves the
# actor id (body+0) through the object manager before applying the effect.
LAB_PLAYER_WORLD_ID = 1
# u32 at 0x44 body+0x22: the character id that owns the ground item.
GROUND_ITEM_OWNER_ID = LAB_PLAYER_WORLD_ID
# Frames echoed to the console during a manual session: the shop request, the
# bag item-use request and the Spesial/cash item operation. Every decoded frame
# still lands in frames-<conn>.jsonl; these are printed because they answer "did
# my click reach the lab?" while the user is still in the game (movement frames
# would flood the terminal).
NOTABLE_OPCODES = (0x01, USE_REQUEST_OPCODE, USE_OPERATION_OPCODE)
# 4:1 is CU_HPPotion_Small, the one item identity proven to render in the bag.
FALLBACK_ITEM = {"type": 4, "content": 1, "count": 1}
WORKER_TIMEOUT = 10
# How long the connection loop may block waiting for client traffic before it
# flushes deferred replies (the second 0x66 tick / the 0x67 settle of a cast).
# 0.05 s since the tutorial roam stream (0x49 position steps) needs a finer
# flush cadence to avoid visible teleport steps at run speed.
CONNECTION_TICK = 0.05
# Bag-page items (Kai Bag / bg_*): the bag grid is 5 page headers + 125 slots,
# and page i only exists while header entry i carries an item key (0x4b0934
# treats a zero key as an empty page). All 11 heva_itemetc rows whose 아이템타입
# is in the 521 family (521 = bg_*, 1521 = CASH_Bag*/bg_EventTw01) fill the
# 가방 슬롯 갯수 column with the number of squares that page unlocks
# (bg_ShabbyBag 25, CASH_Bag1/2/3 = 15/20/25). Using one therefore has to add
# (or replace) a page header; the client derives the capacity itself from the
# header's item row (0x4f8518 -> item-table vfunc vtable+0x7c, called per header
# by the bag window 0x4b0934 and the free-slot scan 0x4f4f10). The use path
# 0x4a7e97 scans the 5 headers at char+0x123c and emits one C2S 0x51 cmd 2 per
# *empty* page with arg4 = the 0-based page index.
BAG_PAGE_ITEM_FAMILY = 521
BAG_PAGE_SLOTS_COLUMN = "가방 슬롯 갯수"
# Warp items (heva_itemetc 아이템타입 514, the return-scroll family) name their
# destination zone in 워프할 존 ID. The Qeon tutorial skip scroll is row 92
# tp_Chico_Beach03 -> Chico_Beach03; the recorded live session
# captures/sesi-referensi shows the SKIP click (C2S 0x50 container 3
# slot 2, t=10.037) answered with the S2C 0x50 effect (t=10.038) and a fresh S2C
# 0x15 entry for mapId 4 (t=10.052) whose packed position lands on the
# Chico_Beach03_S marker. The KR row 90 tp_T_Chico -> T_Chico is not part of
# this client's init set and is never used.
WARP_ITEM_TYPE = 514
ITEMETC_WARP_ZONE_COLUMN = "워프할 존 ID"
ITEMETC_ITEM_ID_COLUMN = "ITEM_ID"
ITEMETC_EFFECT_COLUMN = "사용시 효과 이펙트 ID"
# Random boxes (heva_itemetc 겜블ID시작/겜블ID끝) point at an inclusive row range
# of heva_gamble_id.xtb; every checked block's 구간확률값 weights sum to exactly
# 100000, so one uniform roll picks the reward row (the *_End row is part of the
# block: excluding it left RandomBox_Hair at 99200). 결과 아이템 ID names a row of
# an item table, 결과갯수 its count.
GAMBLE_TABLE = "heva_gamble_id.xtb"
GAMBLE_START_COLUMN = "겜블ID시작"
GAMBLE_END_COLUMN = "겜블ID끝"
GAMBLE_ID_COLUMN = "겜블 ID"
GAMBLE_REWARD_COLUMN = "결과 아이템 ID"
GAMBLE_COUNT_COLUMN = "결과갯수"
GAMBLE_WEIGHT_COLUMN = "구간확률값(최대10만)"
GAMBLE_TOTAL_WEIGHT = 100000
# dword at header entry +8 in the live capture referensi (page 0, bg_ShabbyBag).
# Only the entry key (type/content) feeds the capacity getter, so the lab
# mirrors the captured value instead of inventing one.
BAG_PAGE_HEADER_VALUE8 = 0x40000
EMPTY_BAG_PAGE = {"type": 0, "content": 0, "count": 0, "value8": 0, "unique": 0, "payload": 0}
# One double-click on a bag page item sends a burst of C2S 0x51 frames that
# share (container, cmd, slot, arg5) and differ only in arg4 (one per empty
# page). Only the first frame may consume; later frames inside this window are
# answered with the first reply instead (interactive-20261018-014149 t=90.98
# sent 4 frames -- a stackable identity would otherwise lose 4 items).
USE_BURST_WINDOW_SECONDS = 0.5
# Costume/pet uses are EQUIPS, not consumables (bug fixed 18 Oct 2026, run
# interactive-20261018-014149: the lab consumed Avatar_helmet_Diver_T2 and
# ETC_Event_ItemAutoPet_Kai02_r, so the paid item vanished without being worn or
# summoned). Client facts behind the fix:
#   * 0x51 cmd 0x0e is the pet registration request from the cash window
#     (0x4a87c4..0x4a8821 sends one 0x51 per empty pet slot, use-type 0x226).
#   * The S2C 0x50 long effect frame's use-type tail (0x4e27a2) handles 0x226 by
#     calling 0x47a3a5 -> 0x4fdbca, which creates the pet object at
#     actor+0x65c; the frame's trailing 24-byte entry is copied back into the
#     named container slot, so echoing the *same* entry keeps the item.
#   * Costume rows (heva_costume_id, type 3) carry use types 0x19b..0x1a0
#     (helmet/top/pant/hand/shoes/back) and a part word at row+0x20
#     (2/3/5/6/0xb) that matches the worn-costume groups the character UI reads.
#   * The only client path that writes the worn-costume state is the char-info
#     packet (0x15/0x10, handler 0x4df197): byte body[4] (0x4df2a9) goes to the
#     appearance setter 0x47af28, stored at char+0x63bc; accessors read the low
#     nibble (0x47cd9d), bits 4..6 (0x47cdab) and bit 7 (0x47ceeb). The lab
#     therefore appends a 0x10 frame cloned from the fixture's own 0x15 body
#     with body[4] = the accumulated part mask (--no-equip-appearance disables).
USE_OPERATION_CMD_PET = 0x0E
APPEARANCE_OPCODE = 0x10
# heva_itemetc rows for pets are named *AUTOPET* (CASH_ITEMAUTOPET_*,
# ETC_EVENT_ITEMAUTOPET_*, CASH_AUTOPET_*). Name markers are used because the
# resolved catalog keeps names but not the raw row+0x18 use-type column.
PET_NAME_MARKERS = ("AUTOPET",)
# Costume name keyword -> appearance bit. Bits follow the part word at row+0x20
# (helmet 2, top 3, pant 4, hand 5, shoes 6, back 0xb) mapped to the mask the
# client tests: low nibble = parts 0..3, bits 4..6 = parts 4..6, bit 7 = back.
COSTUME_PART_BITS = (("HELMET", 1 << 2), ("CAP", 1 << 2), ("HAT", 1 << 2),
                     ("BODY", 1 << 3), ("TOP", 1 << 3), ("SHIRT", 1 << 3),
                     ("PANT", 1 << 4),
                     ("HAND", 1 << 5), ("GLOVE", 1 << 5),
                     ("SHOES", 1 << 6), ("FOOT", 1 << 6), ("BOOT", 1 << 6),
                     ("BACK", 1 << 7), ("WING", 1 << 7), ("CAPE", 1 << 7))
DEFAULT_COSTUME_PART_BIT = 1 << 2
