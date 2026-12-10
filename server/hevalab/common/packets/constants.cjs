'use strict';

const fs = require('node:fs');
const path = require('node:path');
// Content root resolution (Fase 1 atomic move): env HEVALAB_DATA wins,
// else the post-move data/ layout at the repository root found by
// marker walk-up, else the legacy qeon/ layout. Mirrors the resolver
// in wire_tables.cjs so every Node reader agrees on one catalog dir.
function findRepoRoot(start) {
    let cur = start;
    for (;;) {
        if (fs.existsSync(path.join(cur, 'package.json'))
            && (fs.existsSync(path.join(cur, 'data', 'catalog'))
                || fs.existsSync(path.join(cur, 'server', 'hevalab')))) {
            return cur;
        }
        const parent = path.dirname(cur);
        if (parent === cur) return path.resolve(start, '..', '..');
        cur = parent;
    }
}

function contentRoot() {
    if (process.env.HEVALAB_DATA) return path.resolve(process.env.HEVALAB_DATA);
    const repo = process.env.HEVALAB_REPO
        ? path.resolve(process.env.HEVALAB_REPO)
        : findRepoRoot(__dirname);
    const post = path.join(repo, 'data');
    if (fs.existsSync(path.join(post, 'catalog'))) return post;
    return path.join(repo, 'data');
}

const CATALOG_DIR = path.join(contentRoot(), 'catalog');

const FIXTURES_DIR = path.join(contentRoot(), 'fixtures');

function readJsonFile(p) { return JSON.parse(fs.readFileSync(p, 'utf8')); }

// Hand scenes first (first-match resolution in sceneNameForZone/MapId keeps
// their default spawn points); generated scenes (portal_catalog.py) append
// one entry per remaining zone MIF so every [Potal] destination is hostable.
const SCENES = { ...readJsonFile(path.join(CATALOG_DIR, 'scenes.json')),
                 ...readJsonFile(path.join(CATALOG_DIR, 'scenes-generated.json')) };

// Where each 0x33 subtype reads its string out of the body. The handlers
// prepare their destination buffer with that number and the string helper
// then copies the body tail that starts there, so the offset is the number
// each handler stores before its call (0x4ea374, 0x4ea45d, 0x4eae79, ...).
// Subtypes 0x08 and 0x0d are the ones the lab uses; the rest are recorded
// where the disassembly shows them.
const MESSAGE_STRING_OFFSETS = {
    0x00: 9, 0x01: 7, 0x02: 7, 0x03: 9, 0x04: 7, 0x07: 11, 0x08: 11, 0x09: 19,
    0x0a: 7, 0x0b: 7, 0x0c: 7, 0x0d: 13, 0x0e: 13, 0x0f: 9, 0x10: 11,
};

// Subtypes 0x0d and 0x0e read their string with the UTF-16 helper (0x62723c),
// the rest with the byte helper (0x627206).
const MESSAGE_STRING_UTF16 = new Set([0x0d, 0x0e]);

// The frame header is 6 bytes (u16 length, u16 proto, u16 flags), so a
// frame-relative string offset lands inside the body at offset - 6.
const MESSAGE_FRAME_HEADER_BYTES = 6;

const SPAWN_NAME_OFFSET = 0x800; // body: 128 fixed + 0x288 block + 0x4f8 block

const READY_BODY_BYTES = 0x29 + 84 + 124 + 16 - 6;

const DEVICE_SPAWN_BYTES = 15;

const ENTITY_SPAWN_BYTES = 55;

const ENTITY_ID_BASE = 2000;

// Enemy pools ([REGEN Point]) spawn in their own id range so a zone can hold
// both its static NPCs (2000+) and its monsters without clashing.
const MOB_ID_BASE = 2100;

// Native 0x4dcb0a (0x16 subtype 3) reads the wallet as u64 lo/hi at body+1/+5
// before copying 130 x 24-byte item entries from body+9.
const WALLET_OFFSET = 1;

const STORAGE_BODY_BYTES = 9 + 130 * 24;

// AInventory (assert d:\work\heva_src\common_all\AInventory.h) sits at
// [[0x78C334]]+0x122f; the 0xc30 blob lands on its +0xd array: 5 page headers
// (0x4f4f10/0x4f5488) followed by 125 bag slots (accessor 0x4f3b64 =
// object+0x85+idx*0x18), i.e. 5 pages x 25 slots.
const ITEM_ENTRY_BYTES = 24;

const BAG_PAGE_HEADERS = 5;

const BAG_ITEM_SLOTS = 125;

// Entry key (u64 LE at +0) per 0x4f3dd8/0x4f6c8b/0x4f46ef/0x50c410:
// bits 0..5 type, bits 6..19 contentNum (table row), bits 20..51 count.
const ITEM_TYPE_BITS = 6;

const ITEM_CONTENT_BITS = 14;

// Native 0x4dcad6 (0x16 subtype 4) is the cash-container (Spesial) copy: it
// copies exactly 125 x 24-byte entries from body+9 into the 125-slot wrapper at
// [[0x78C334]]+0x283b (the container the C2S 0x50 request names as container 4,
// sender 0x4f06a0 container-4 branch 0x4f0707), then rebuilds the cash window
// (0x4a6d37 on object 0x76ff18) and re-validates the mall list (0x4b872e; safe
// only because 0x16 subtype 0xe2 zeroed manager+0x463 first). Unlike the bag
// block there are no page headers: entry i is cash slot i. No wallet.
const CASH_ITEM_SLOTS = 125;

const CASH_BLOCK_PREFIX_BYTES = 9;

const CASH_STORAGE_BODY_BYTES = CASH_BLOCK_PREFIX_BYTES + CASH_ITEM_SLOTS * ITEM_ENTRY_BYTES;

const STORAGE_SUBTYPE_BAG = 3;

const STORAGE_SUBTYPE_CASH = 4;

const CONTAINER_BAG = 'bag';

const CONTAINER_CASH = 'cash';

// Native 0x4e9905 (opcode 0x54) is the item notification/add packet: subtype
// byte at body+2, u16 slot at body+3, 24-byte entry at body+5; subtype 5 means
// "acquired" (AddItem 0x4f45d7 + UI refresh). 0x4e9b10 is the acquisition
// routing itself: subtype 5 -> tagBaseItem::IsCashItem 0x4f7546 on the entry ->
// cash container [char+0x2836] (AddItem + refresh of the cash window 0x76ff18
// via 0x4b01b4) or AInventory [char+0x122f] (+ refresh of the bag window
// 0x7700a8). The server does not choose the container; the client does, from
// the byte at row+0x16 of its own item table.
const ITEM_PACKET_BODY_BYTES = 5 + ITEM_ENTRY_BYTES;

const ITEM_PACKET_SUBTYPE_ACQUIRED = 5;

// Native S2C 0x44 (opcode index 0x1b -> stub 0x4d1d5b -> handler 0x4d98da)
// creates one ground item through AObjManager::CreateItem 0x48982e. Body 40 B:
//   +0..7   packed position (same 8-byte layout as 0x15/0x42; CreateItem
//           0x489b46 decodes X = lo >> 9, Z = ((lo >> 15) | (hi << 17)) >> 13,
//           Y = (hi >> 15) + 150 through the 0x66c690 64-bit shift helper)
//   +8..31  24-byte AInventory entry (0x43cc00 IsValidItem is asserted)
//   +0x20   u16 object id; CreateItem looks it up and removes an old object
//   +0x22   u32 loot-owner character id (see GROUND_ITEM_SERIAL)
//   +0x26   u16 trailing value, 0 in every capture
// Live capture referensi (src/res/tutorialBurst.json): five real server drops use
// sequential ids 0x09c5..0x09c9 (2501+). The client renders the picker from the
// item table's own row field (stride 0x7c, u16 at +0x44 = file_drop.xtb row:
// 11/12 = Hp/Mp potion meshes), so the lab's earlier "0x44 never renders"
// question was a red herring -- the live user session
// interactive-20261018-143848 shows both dropped potions on the ground. S2C
// 0x45 (body = dense u16 id list) removes them: the capture sends it right
// after the matching 0x44.
const GROUND_ITEM_OPCODE = 0x44;

const GROUND_ITEM_REMOVE_OPCODE = 0x45;

// S2C 0x51 money sync (buildMoneySync): the pickup answer of a money bundle.
const MONEY_SYNC_OPCODE = 0x51;

const MONEY_SYNC_BODY_BYTES = 28;

const MONEY_SYNC_PREFIX = '00010a00';

const GROUND_ITEM_BODY_BYTES = 8 + ITEM_ENTRY_BYTES + 2 + 4 + 2;

const GROUND_ITEM_FLAG = 0x0000;

// u32 at body+0x22: the loot-owner character id. CreateItem 0x489bb6 compares
// it with char+0x66a8 (the client's own character id) and only on a match runs
// its "mine" branch -- the source of the green pickup marker. The pembanding
// capture carried 19 = that session's player id; the lab's player id is 1, so
// the builder default and interactive_server.py both send 1.
const GROUND_ITEM_SERIAL = 1;

// Live capture referensi (src/res/tutorialEntryOrdered.json and
// townTransitionOrdered.json): blob entry 0 = page header for the mandatory
// Traveler's Bag (type 4 = heva_itemetc row 131 bg_ShabbyBag) with the dword at
// +8 = 0x40000; the town capture kept entries 1..4 zero. Mirror it so the bag
// page exists.
const BAG_SYNC_BODY_BYTES = 1474;

// Native 0x4dc5f4..0x4dc96c (0x16 subtype 0 = the dispatcher default branch).
// Body layout recovered by disassembling with Capstone and confirmed by the
// live byte mapping of the capture referensi: its only non-zero byte (0xff at
// body+1001) lands at manager+0x472c (block C offset 0x20) in the run dumps.
// Every variable read uses the bounded cursor helper 0x627279, so a shorter
// body only zero-fills the trailing structures instead of over-reading.
//   body+0    .. +9     subtype byte 0 + 8 unused bytes
//   body+9    .. +489   20 x 24B entries -> manager+0x4785 (per-entry GetItemType
//                       checks, subtype 0x225/0x221 handling)
//   body+489  .. +969   20 x 24B entries -> manager+0x452c (raw copy)
//   body+969  .. +1086  117 bytes        -> manager+0x470c (byte manager+0x472c
//                       gates one UI update: negative skips it)
//   body+1086 .. +1474  388 bytes        -> manager+0x4965
// The next cursor would be 1480 (=body length + 6), so the capture referensi ends
// here and manager+0x4ae9/0x4cb1/0x4f21/0x4f44/0x502e are zero-filled.
const BAG_SYNC_PREFIX_BYTES = 9;

const BAG_SYNC_LIST_ENTRIES = 20;

const BAG_SYNC_LIST0_OFFSET = BAG_SYNC_PREFIX_BYTES;

const BAG_SYNC_LIST1_OFFSET = BAG_SYNC_PREFIX_BYTES + BAG_SYNC_LIST_ENTRIES * ITEM_ENTRY_BYTES;

const BAG_SYNC_BLOCK_C_OFFSET = BAG_SYNC_LIST1_OFFSET + BAG_SYNC_LIST_ENTRIES * ITEM_ENTRY_BYTES;

const BAG_SYNC_BLOCK_C_BYTES = 0x75;

const BAG_SYNC_BLOCK_D_OFFSET = BAG_SYNC_BLOCK_C_OFFSET + BAG_SYNC_BLOCK_C_BYTES;

const BAG_SYNC_BLOCK_D_BYTES = 0x184;

const BAG_HEADER_ENTRY = { type: 4, content: 131, count: 0, value8: 0x40000 };

// Native 0x4dc9d7 (0x16 subtype 0xe2) is the pending mall-item list push: it
// copies 0x5a0 bytes (60 x 24B entries) from body+1 to manager+0x463 and a
// second 0x5a0 block from body+1441 to manager+0xa03 when the logical length is
// 0xb47. The subtype-0 sync then validates both lists (0x51e02c and
// 0x4a6d37 -> 0x4b872e): every non-empty entry that is not a type-7 product is
// passed to tagBaseItem::IsCashItem 0x4f7546, which asserts AItem.cpp:840
// (IsValidItem) for entries whose key is not a valid item. World entry must
// therefore initialize the list; the lab pushes an empty list (mirrors a
// server without pending mall items) before the subtype-0 sync.
const MALL_LIST_SUBTYPE = 0xe2;

const MALL_LIST_ENTRIES = 60;

const MALL_LIST_BLOCK_BYTES = MALL_LIST_ENTRIES * ITEM_ENTRY_BYTES;

const MALL_LIST_BODY_BYTES = 1 + 2 * MALL_LIST_BLOCK_BYTES; // 0xb47 logical length

// system_option.xtb Server_OP_LimitGold, INDONESIA-CS column: the lab client
// clamps SetMoney (0x48f3e5) to exactly this value (globals 0x78c868/0x78c86c).
const LAB_MAX_GOLD = 300000000;

// Native 0x4ebd95 (opcode 0x01) dispatches subtype 0xf0 to the shared cash
// dispatcher 0x4d3623; type 1 (body+1) calls SetCashInfo 0x551241 with the
// cash u32 at body+3, the point u32 at body+7 and a PC-bang u32 at body+0xb.
const CASH_INFO_BODY_BYTES = 15;

const CASH_INFO_SUBTYPE = 0xf0;

const CASH_INFO_TYPE = 1;

// No client-side clamp exists for cash (system_option.xtb only limits gold), so
// the lab pushes the same order of magnitude as the gold cap.
const LAB_MAX_QASH = 300000000;

// Client qash-shop buy request (C2S opcode 0x01, sender 0x4ed3e2): body[0] =
// 0xf0, sub-op at body[1], payload at body+3. Sub-op 6 is "buy": the
// cash_store_id.xtb row (u16) at body+3 and the price the client computed from
// that table (u32) at body+5, in a 9-byte body. Six captured requests match
// cash_store_id rows/prices exactly (interactive-20261017-130902).
const PURCHASE_REQUEST_SUBTYPE = 0xf0;

const PURCHASE_REQUEST_TYPE = 6;

const PURCHASE_REQUEST_BODY_BYTES = 9;

const PURCHASE_ROW_OFFSET = 3;

const PURCHASE_PRICE_OFFSET = 5;

// Client use-item request (C2S opcode 0x50, sender 0x4f06a0, twin 0x4f0095):
// the bag double-click path 0x40607d -> 0x4b21ee -> 0x4b1330 -> 0x4b1973 calls
// 0x4f06a0(action, absSlot, 1, 0, 0) with action 3 = bag container
// ([char+0x12b4]) or 4 = cash container ([char+0x283b]); the sender writes
// body[0] = action and body[1] = slot and only appends arg4/arg5 for "special"
// use-types, so ordinary items (potions) send a 2-byte body. Captured frames:
// 0800500000000300 (bag slot 0) in interactive-20261017-203317 and
// 0800500000000301 (bag slot 1) in interactive-20261017-203456.
const USE_REQUEST_OPCODE = 0x50;

const USE_CONTAINER_BAG = 3;

const USE_CONTAINER_CASH = 4;

const USE_REQUEST_BODY_BYTES = 2;

// S2C opcode 0x50 (handler 0x4e2230) is the "item was used" frame. Real
// capture referensis (src/res/tutorialBurst.json proto 80) use a 31-byte body:
//   [actorId u16][type u8][content u16][container u8][slot u8][entry 24 B]
// 0x47a226/0x47a248 rebuild the 24-byte key from (type, content), the
// container entry at container/slot drives the use-type dispatch (0x4f6cc4)
// and type-4 items reach 0x520051 (stat-effect row). The trailing entry is the
// slot's post-use state: the handler's container vcall (AInventory vtable+0x3c
// = 0x4f562d -> 0x4f453e) copies those 24 bytes into the container slot
// itself, and an all-zero entry removes the slot (src/res/townTransition.json:
// content 92 = town scroll, container 3 slot 2, zero entry). 0x4f453e does not
// check the frame size, so a shorter body copies whatever follows the frame in
// the client buffer into the bag slot; with the lab's old 7-byte body that was
// the next frame's header, and the open bag window then asserted
// tagBaseItem::GetCoolTimeGroup (AItem.cpp:1509) on the invalid key.
const USE_EFFECT_BODY_BYTES = 7 + ITEM_ENTRY_BYTES;

const USE_EFFECT_ENTRY_OFFSET = 7;

// Legacy lab layout (kept only to reproduce the AItem.cpp:1509 assert in
// control runs): the 7-byte body without the post-use entry.
const USE_EFFECT_LEGACY_BODY_BYTES = 7;

// Short form (size 11): content 0xffff makes the client take the "item gone"
// branch 0x4e2a91 (0x47a3a5) instead of the container path.
const USE_EFFECT_SHORT_BODY_BYTES = 5;

const USE_EFFECT_REMOVED_CONTENT = 0xffff;

// Lab world id of the spawned character (buildSpawn writes characterId at
// body+0; the client resolves the 0x50 actor id against the object manager).
const LAB_PLAYER_WORLD_ID = 1;

// The action bar is server data after all: the client keeps two 60-slot
// tables (char+0x463 for the number row, char+0xa03 for the letter row)
// that the 0x16 subtype-0xe2 frame fills, and a skill only shows up when the
// character owns it in the learned list that 0x16 subtype-0xe0 carries.
// A slot is a 24-byte record: d0 = (id << 6) | kind, where kind 7 is a skill
// (id = AListSkill row index, i.e. the skill_list.xtb row) and kind 4 is an
// item (the same packed handle the inventory records use).
const QUICK_SLOT_SKILL_KIND = 7;

// The 0xe2 frame carries two 60-slot pages (native 0x4dc9d7 memcpy per
// block). Empirically on the SE client only the FIRST block draws on
// the default bar page: entries at slots 60+ (letter page) showed
// nowhere in the user run of 9 Des, while slots 0..3 drew on the
// number row in every lab run before. So lab entries stay sequential
// from slot 0 regardless of where another build puts its letter row.
const LEARNED_SKILL_BYTES = 900;      // u16 skill id list

const LEARNED_SKILL_RECORD_BYTES = 30;

// The learned-skill bitmap in the 0x15 body (char+0x33f3+0x2e4 = char+0x36d7,
// body 0x5ec): one bit per wire skill row, index row>>3, bit row&7, mask table
// [0x6fc344] = 01 02 04 08 10 20 40 80. The client's own learn path (the
// 0x517a93 dispatcher subcommand 0) sets it with 0x517a53 only after the
// verify 0x520117 finds the row in the learned records; the spawn parser does
// not set it. Decoded client side reads it as learned state, so a fixture
// that says "learned" for a row has to set the bit too. 0xfff is the client's
// own row bound for set/clear.
const LEARNED_BITMAP_BODY_OFFSET = 0x5ec;

const LEARNED_BITMAP_MAX_ROW = 0xfff;

module.exports = { findRepoRoot, contentRoot, CATALOG_DIR, FIXTURES_DIR, readJsonFile, SCENES, MESSAGE_STRING_OFFSETS, MESSAGE_STRING_UTF16, MESSAGE_FRAME_HEADER_BYTES, SPAWN_NAME_OFFSET, READY_BODY_BYTES, DEVICE_SPAWN_BYTES, ENTITY_SPAWN_BYTES, ENTITY_ID_BASE, MOB_ID_BASE, WALLET_OFFSET, STORAGE_BODY_BYTES, ITEM_ENTRY_BYTES, BAG_PAGE_HEADERS, BAG_ITEM_SLOTS, ITEM_TYPE_BITS, ITEM_CONTENT_BITS, CASH_ITEM_SLOTS, CASH_BLOCK_PREFIX_BYTES, CASH_STORAGE_BODY_BYTES, STORAGE_SUBTYPE_BAG, STORAGE_SUBTYPE_CASH, CONTAINER_BAG, CONTAINER_CASH, ITEM_PACKET_BODY_BYTES, ITEM_PACKET_SUBTYPE_ACQUIRED, GROUND_ITEM_OPCODE, GROUND_ITEM_REMOVE_OPCODE, MONEY_SYNC_OPCODE, MONEY_SYNC_BODY_BYTES, MONEY_SYNC_PREFIX, GROUND_ITEM_BODY_BYTES, GROUND_ITEM_FLAG, GROUND_ITEM_SERIAL, BAG_SYNC_BODY_BYTES, BAG_SYNC_PREFIX_BYTES, BAG_SYNC_LIST_ENTRIES, BAG_SYNC_LIST0_OFFSET, BAG_SYNC_LIST1_OFFSET, BAG_SYNC_BLOCK_C_OFFSET, BAG_SYNC_BLOCK_C_BYTES, BAG_SYNC_BLOCK_D_OFFSET, BAG_SYNC_BLOCK_D_BYTES, BAG_HEADER_ENTRY, MALL_LIST_SUBTYPE, MALL_LIST_ENTRIES, MALL_LIST_BLOCK_BYTES, MALL_LIST_BODY_BYTES, LAB_MAX_GOLD, CASH_INFO_BODY_BYTES, CASH_INFO_SUBTYPE, CASH_INFO_TYPE, LAB_MAX_QASH, PURCHASE_REQUEST_SUBTYPE, PURCHASE_REQUEST_TYPE, PURCHASE_REQUEST_BODY_BYTES, PURCHASE_ROW_OFFSET, PURCHASE_PRICE_OFFSET, USE_REQUEST_OPCODE, USE_CONTAINER_BAG, USE_CONTAINER_CASH, USE_REQUEST_BODY_BYTES, USE_EFFECT_BODY_BYTES, USE_EFFECT_ENTRY_OFFSET, USE_EFFECT_LEGACY_BODY_BYTES, USE_EFFECT_SHORT_BODY_BYTES, USE_EFFECT_REMOVED_CONTENT, LAB_PLAYER_WORLD_ID, QUICK_SLOT_SKILL_KIND, LEARNED_SKILL_BYTES, LEARNED_SKILL_RECORD_BYTES, LEARNED_BITMAP_BODY_OFFSET, LEARNED_BITMAP_MAX_ROW };
