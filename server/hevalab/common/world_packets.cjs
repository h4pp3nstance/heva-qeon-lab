'use strict';

/** Primary-Qeon packet layouts, recovered from the loaded image.
 * Spawn: 0x4df197; selection ID gate: 0x5bf3ee; ready/HP: 0x4e8984.
 * Device spawn: 0x4d9a63 -> 0x4896ad -> 0x508df0 (u16 device-table row from
 * the 0x78C364 manager plus packed position; 15-byte body).
 * Entity spawn: 0x4ddda4 -> 0x48819e -> 0x4fd426 (u16 world id, packed
 * position, heva_NPC row at body+0x31; 55-byte body; referensi pembanding 0x42).
 * This is a minimal local lab state, not authoritative original game rules.
 */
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
            && (fs.existsSync(path.join(cur, 'qeon', 'catalog'))
                || fs.existsSync(path.join(cur, 'data', 'catalog'))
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
    return path.join(repo, 'qeon');
}

const CATALOG_DIR = path.join(contentRoot(), 'catalog');
const FIXTURES_DIR = path.join(contentRoot(), 'fixtures');
function readJsonFile(p) { return JSON.parse(fs.readFileSync(p, 'utf8')); }

// Hand scenes first (first-match resolution in sceneNameForZone/MapId keeps
// their default spawn points); generated scenes (portal_catalog.py) append
// one entry per remaining zone MIF so every [Potal] destination is hostable.
const SCENES = { ...readJsonFile(path.join(CATALOG_DIR, 'scenes.json')),
                 ...readJsonFile(path.join(CATALOG_DIR, 'scenes-generated.json')) };
// The live character's own head values (level 70, job 122, 9869 HP), frozen by
// tools/catalog-gen/char_template.py. Every generated fixture uses them unless the
// caller says otherwise, because a lab character invented as level 1 opens
// the client with Skill Point 0 and an empty hotbar.
const CHAR_TEMPLATE_PATH = path.join(CATALOG_DIR, 'char-info-template.json');
const QUICK_SLOTS_PATH = path.join(CATALOG_DIR, 'quick-slots.json');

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

function integer(value, name, minimum, maximum) {
    if (!Number.isSafeInteger(value) || value < minimum || value > maximum) {
        throw new RangeError(`${name} must be an integer in ${minimum}..${maximum}`);
    }
    return value;
}

function packPosition({ x, y, z, heading = 0 }) {
    // Native 0x4df585..0x4df5f9: signed X19 / Y17 / Z19, heading9.
    const sx = BigInt(integer(x, 'x', -262144, 262143)) & 0x7ffffn;
    const sy = BigInt(integer(y, 'y', -65536, 65535)) & 0x1ffffn;
    const sz = BigInt(integer(z, 'z', -262144, 262143)) & 0x7ffffn;
    const rotation = BigInt(integer(heading, 'heading', 0, 511));
    const result = Buffer.alloc(8);
    result.writeBigUInt64LE(rotation | (sx << 9n) | (sz << 28n) | (sy << 47n));
    return result;
}

function unpackPosition(bytes) {
    if (!Buffer.isBuffer(bytes) || bytes.length !== 8) throw new TypeError('position must be 8 bytes');
    const packed = bytes.readBigUInt64LE();
    return {
        x: Number(BigInt.asIntN(19, packed >> 9n)),
        y: Number(BigInt.asIntN(17, packed >> 47n)),
        z: Number(BigInt.asIntN(19, packed >> 28n)),
        heading: Number(packed & 511n),
    };
}

function buildSpawn({ characterId = 1, name = 'teste', level, job, hp, mp,
                      scene = SCENES.tutorial, template = null, stats = null,
                      position = null } = {}) {
    // `stats` copies the live character's head values (level, job, hit points)
    // into the lab's own body; `template` clones the live body itself. The
    // clone crashed the client in run beach-skill-02, so the values-only path
    // is the safe default and the clone stays for whoever bisects it.
    const own = template?.fields ?? stats ?? {};
    if (typeof name !== 'string' || !/^[a-z]{1,16}$/.test(name)) {
        throw new TypeError('lab name must be 1..16 lowercase ASCII letters');
    }
    // A template is the live character's own 0x15 body (qeon/catalog/
    // char-info-template.json, qeon/tools/char_template.py): it carries what
    // the lab used to invent away -- job 122 and the learned-skill records the
    // client fills its hotbar from. Only the fields a lab run owns are
    // patched, everything else stays byte-identical.
    let body = template
        ? Buffer.from(String(template.hex), 'hex')
        : Buffer.alloc(SPAWN_NAME_OFFSET + Buffer.byteLength(name) + 1);
    body.writeUInt32LE(integer(characterId, 'characterId', 1, 0xffffffff), 0);
    body.writeUInt32LE(integer(hp ?? own.hp ?? 80, 'hp', 1, 0xffffffff), 13);
    body.writeUInt32LE(integer(mp ?? own.mp ?? 60, 'mp', 0, 0xffffffff), 17);
    body.writeUInt16LE(integer(level ?? own.level ?? 1, 'level', 1, 0xffff), 21);
    body.writeUInt16LE(integer(job ?? own.job ?? 1, 'job', 1, 0xffff), 23);
    body.writeUInt16LE(integer(scene.mapId, 'mapId', 1, 0xffff), 38);
    packPosition(position ?? scene.position).copy(body, 40);
    // Record tables (the 0x170 skill-like table, the 0x620 equipment list) can
    // be copied from the live body one range at a time; --char-tables asks for
    // them, a plain --char-stats run keeps them empty.
    for (const patch of stats?.patches ?? []) {
        const bytes = Buffer.from(patch.hex, 'hex');
        if (patch.offset < 0 || patch.offset + bytes.length > body.length) {
            throw new RangeError(`char patch at ${patch.offset} does not fit the body`);
        }
        bytes.copy(body, patch.offset);
    }
    for (const block of stats?.blocks ?? []) {
        const patch = Buffer.from(block.hex, 'hex');
        if (block.offset < 0 || block.offset + patch.length > body.length) {
            throw new RangeError(`char template block at ${block.offset} does not fit the body`);
        }
        patch.copy(body, block.offset);
    }
    // Default appearance, no foreign items, empty variable blocks and skill list.
    const nameOffset = template ? template.nameOffset : SPAWN_NAME_OFFSET;
    const encoded = Buffer.from(name + '\0', 'ascii');
    if (nameOffset + encoded.length > body.length) {
        const grown = Buffer.alloc(nameOffset + encoded.length);
        body.copy(grown);
        body = grown;
    }
    encoded.copy(body, nameOffset);
    return { proto: 0x15, body };
}

function readCharTemplate(file) {
    // qeon/catalog/char-info-template.json -> {hex, nameOffset}, ready to hand
    // to buildSpawn(). Kept as a free function so both the CLI and the tests
    // can load a template without the fixture machinery.
    const record = JSON.parse(fs.readFileSync(file, 'utf8'));
    if (typeof record.bodyHex !== 'string' || typeof record.nameOffset !== 'number') {
        throw new TypeError('char template needs bodyHex and nameOffset');
    }
    return { hex: record.bodyHex, nameOffset: record.nameOffset,
             fields: record.fields ?? {}, blocks: record.blocks ?? [] };
}

function charStatsFor(file, ranges) {
    // --char-stats copies the live head values; --char-tables additionally
    // copies the record tables (0x170 skill-like, 0x620 equipment) so a lab run
    // can bisect which block the client needs for its skill window. An optional
    // list of "start-end" ranges narrows the copy to one table.
    const template = readCharTemplate(file);
    // The head tail (0x30..0x40) carries the character's skill points: the live
    // body has 399 at 0x36 and 0x38, and copying just those bytes turns the
    // skill window's "Skill Point 0" into 399. It is a character field like
    // level or hit points, so every stats run carries it.
    const head = template.blocks.filter((block) => block.offset >= 0x30 && block.offset < 0x40);
    if (!ranges) return { ...template.fields, blocks: head };
    const blocks = (ranges === true ? template.blocks
        : template.blocks.filter((block) => ranges.some(([start, end]) =>
            block.offset < end && block.offset + block.bytes > start)));
    for (const block of head) {
        if (!blocks.includes(block)) blocks.push(block);
    }
    return { ...template.fields, blocks };
}

function readEntryFrames(file) {
    // qeon/catalog/live-entry-frames.json carries S2C bodies recorded right
    // after the live character spawn (skill/state blocks). They are returned as
    // logical packets and encoded by the lab writer below: the client only
    // decodes wire frames, so a raw (logical) replay never reaches a handler.
    const record = JSON.parse(fs.readFileSync(file, 'utf8'));
    const frames = record.frames ?? record;
    return frames.map((frame) => ({
        proto: frame.opcode ?? 0,
        body: Buffer.from(typeof frame === 'string' ? frame : frame.hex, 'hex'),
    }));
}

async function appendEntryFrames(fixture, packets) {
    // The entry step is the one that spawns the character. The live blocks are
    // re-encoded with the lab writer and appended to response_hex, the only
    // path the client actually decodes; replayed_hex was sent verbatim and the
    // client dropped every frame in it.
    const step = fixture.find((entry) => (entry.response_logical_frames ?? [])
        .some((hex) => Buffer.from(hex, 'hex').readUInt16LE(2) === 0x15));
    if (!step) throw new Error('fixture has no character-spawn step');
    const encoded = await encodePackets(packets);
    step.response_hex = (step.response_hex ?? '') + encoded.toString('hex');
    step.response_logical_frames = [
        ...(step.response_logical_frames ?? []),
        ...packets.map((packet) => logicalFrame(packet).toString('hex')),
    ];
    return packets.length;
}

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
// Historical offset: body 0x308 is where the spawn handler copies the
// QUEST slot table from (Blok2 -> char+0x33f3), not a skill list — see
// applyLearnedSkills. Kept exported for the test-compat readback only.
const LEARNED_SKILL_RECORDS = 20;
const LEARNED_SKILL_RECORD_BYTES = 30;
const LEARNED_SKILL_BODY_OFFSET = 0x308;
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

function readQuickSlots(file) {
    const spec = JSON.parse(fs.readFileSync(file, 'utf8'));
    if (!spec || !Array.isArray(spec.skills) || !Array.isArray(spec.items)) {
        throw new TypeError('quick slot catalog needs skills[] and items[] arrays');
    }
    const skills = spec.skills.map((skill) => {
        if (!Number.isInteger(skill.id) || skill.id < 0 || skill.id > 0x3ffe) {
            throw new Error(`quick slot skill id must be 0..16382 (got ${skill.id})`);
        }
        return { id: skill.id, name: skill.name ?? null };
    });
    const extraSkills = (spec.extraSkills ?? []).map((skill) => {
        if (!Number.isInteger(skill.id) || skill.id < 0 || skill.id > 0x3ffe) {
            throw new Error(`quick slot skill id must be 0..16382 (got ${skill.id})`);
        }
        return { id: skill.id, name: skill.name ?? null };
    });
    const items = spec.items.map((item) => {
        if (!Number.isInteger(item.kind) || !Number.isInteger(item.index)) {
            throw new Error('quick slot item needs kind and index');
        }
        return { kind: item.kind, index: item.index, count: item.count ?? 0,
                 name: item.name ?? null, heal: item.heal ?? 0,
                 effect: item.effect ?? null, bag: item.bag ?? null };
    });
    const learned = (spec.learned ?? spec.skills.map((skill) => skill.id)).map((id) => {
        if (!Number.isInteger(id) || id < 0 || id > 0xffff) {
            throw new Error(`learned skill id must be 0..65535 (got ${id})`);
        }
        return id;
    });
    // The owned-skill list (0x16 subtype-0xe0) is what the client draws the
    // hotbar from and what its cast frame (C2S 0x62) indexes into. The
    // spawn body's earlier "learned records at 0x308" write was a mistake
    // (that offset is the quest slot table source; skill ids there showed
    // up as phantom quests — 10 Des). `learned` now only sets the learned
    // bitmap in applyLearnedSkills; `owned` decides castability.
    const owned = (spec.owned ?? spec.learned ?? spec.skills.map((skill) => skill.id)).map((id) => {
        if (!Number.isInteger(id) || id < 0 || id > 0xffff) {
            throw new Error(`owned skill id must be 0..65535 (got ${id})`);
        }
        return id;
    });
    if (skills.length + items.length + extraSkills.length > MALL_LIST_ENTRIES) {
        throw new RangeError(`quick slots hold ${MALL_LIST_ENTRIES} entries`);
    }
    return { skills, items, extraSkills, learned, owned };
}

function quickSlotEntries(spec) {
    // The bar entries ride in the 0x16 subtype-0xe2 list the lab already
    // pushes: a type-7 entry is a skill, every other kind is an item handle.
    return [
        ...spec.skills.map((skill) => ({ type: QUICK_SLOT_SKILL_KIND, content: skill.id })),
        ...spec.items.map((item) => ({ type: item.kind, content: item.index, count: item.count,
                                      value8: (item.count ?? 0) << 16 })),
        // Extra skills ride after the potions so adding them never
        // shifts the A/S/D/F arrangement the tutorial tips point at.
        ...(spec.extraSkills ?? []).map((skill) => ({ type: QUICK_SLOT_SKILL_KIND, content: skill.id })),
    ];
}

function buildQuickSlotBar(spec, counts = {}) {
    // The 0x16 subtype-0xe2 frame with the two 60-slot bar pages. `counts` maps
    // a bar entry (kind, index) to the stack count the bar should show, so a
    // reply can push the bar after an item use without the client keeping a
    // stale number on the icon.
    const entries = quickSlotEntries(spec);
    let slot = 0;
    for (const item of spec.items) {
        const key = `${item.kind}:${item.index}`;
        if (Object.hasOwn(counts, key)) {
            const count = integer(counts[key], 'count', 0, 0xffffffff);
            entries[spec.skills.length + slot] = { type: item.kind, content: item.index,
                                                   count, value8: (count & 0xffff) << 16 };
        }
        slot += 1;
    }
    return buildMallList({ entries });
}

function buildOwnedSkillList(ids = []) {
    // Native 0x4dca37 (0x16 subtype 0xe0): two 0x384-byte blocks, the first a
    // u16 list of owned skill ids -> char+0x5046, the second -> char+0x53ca.
    // The bar only draws a skill the character owns (0x4f588c), and an id the
    // AListSkill table does not know asserts the client, so the list and the
    // bar entries have to agree.
    const body = Buffer.alloc(1 + 2 * LEARNED_SKILL_BYTES);
    body[0] = 0xe0;
    const list = Buffer.alloc(LEARNED_SKILL_BYTES);
    ids.forEach((id, index) => list.writeUInt16LE(id, index * 2));
    list.copy(body, 1);
    list.copy(body, 1 + LEARNED_SKILL_BYTES);
    return { proto: 0x16, body };
}

function buildLearnedSkills(ids = []) {
    // 20 records of 30 bytes with the AListSkill id at +0 (and the
    // skill's own value at +2). NOTE: do not write these into the spawn
    // body at 0x308 — that offset is the quest slot table source
    // (Blok2 -> char+0x33f3); doing so rendered skill ids as phantom
    // quests that crashed the quest window on click (10 Des). The
    // learned list travels in the 0x16 owned-skill block instead;
    // this builder survives only for format reference/tests.
    const block = Buffer.alloc(LEARNED_SKILL_RECORDS * LEARNED_SKILL_RECORD_BYTES);
    ids.slice(0, LEARNED_SKILL_RECORDS).forEach((id, index) => {
        block.writeUInt16LE(id, index * LEARNED_SKILL_RECORD_BYTES);
    });
    return block;
}

function parseRanges(text) {
    return String(text).split(',').map((part) => {
        const [start, end] = part.split('-');
        const from = Number(start);
        const to = end === undefined ? from + 4 : Number(end);
        if (!Number.isFinite(from) || !Number.isFinite(to) || to <= from) {
            throw new Error(`--char-tables range ${part} is not start-end`);
        }
        return [from, to];
    });
}

// Appearance/worn-costume byte. The char-info packet (opcode 0x15 and 0x10)
// handler 0x4df197 reads byte body[4] (message+0xa at 0x4df2a9) and calls the
// appearance setter (char+0x5f60 vtable+0x64 = 0x47af28), which stores it at
// char+0x5f60+0x45c (absolute char+0x63bc) and refreshes the costume UI. The
// client's costume accessors read the low nibble (0x47cd9d), bits 4..6
// (0x47cdab) and bit 7 (0x47ceeb). The lab clones the fixture's own 0x15 body
// and only patches body[4], so every other field stays idempotent.
const APPEARANCE_OPCODE = 0x10;
const APPEARANCE_BYTE_OFFSET = 4;

function buildAppearanceUpdate({ appearance = 0, spawnBody = null, characterId = 1,
                                 name = 'teste', scene = SCENES.tutorial } = {}) {
    let body;
    if (spawnBody) {
        const hex = String(spawnBody);
        if (!/^[0-9a-f]*$/i.test(hex) || hex.length % 2 !== 0) {
            throw new TypeError('spawnBody must be an even-length hex string');
        }
        body = Buffer.from(hex, 'hex');
        if (body.length <= APPEARANCE_BYTE_OFFSET) {
            throw new RangeError('spawnBody is too short to carry the appearance byte');
        }
    } else {
        body = buildSpawn({ characterId, name, scene }).body;
    }
    body.writeUInt8(integer(appearance, 'appearance', 0, 0xff), APPEARANCE_BYTE_OFFSET);
    return { proto: APPEARANCE_OPCODE, body };
}

function buildReady({ objectHandle = 1, hp = 80, mp = 60 } = {}) {
    // Never send bodyless 0x23: native code reads HP/MP and three fixed-size
    // blocks without checking length (0x4e8987, 0x4e8f0b..0x4e8f65).
    const body = Buffer.alloc(READY_BODY_BYTES);
    body.writeUInt16LE(integer(objectHandle, 'objectHandle', 0, 0xffff), 0);
    body.writeUInt32LE(integer(hp, 'hp', 1, 0xffffffff), 2);
    body.writeUInt32LE(integer(mp, 'mp', 0, 0xffffffff), 6);
    return { proto: 0x23, body };
}

function encodeItemEntry({ type, content, count = 1, value8 = 0, unique = 0, payload = 0, keyHex = null }) {
    // 0x4f3dd8 unpacks type (bits 0..5) and contentNum (bits 6..19); 0x4f8e7f
    // returns the 32-bit count at bits 20..51 only for stackable items, else 1.
    // 0x4f4755 treats a non-zero +0xc dword as a non-mergeable unique instance.
    // The live capture referensi also fills the dword at +8 (e.g. page-header 0x40000
    // for bg_ShabbyBag, count<<16 for potions), so the lab mirrors that too.
    // Clone instances (type 5) carry a 64-bit unique id above bit 20 that does
    // not fit the 32-bit count field (capture hi ~= 0x1fdffc0001); callers that
    // own such an entry pass its exact key bytes as keyHex (16 hex chars, the
    // u64 in wire order) and the type/content/count packing is skipped.
    const entry = Buffer.alloc(ITEM_ENTRY_BYTES);
    if (keyHex !== null && keyHex !== undefined) {
        const key = Buffer.from(String(keyHex), 'hex');
        if (key.length !== 8) throw new RangeError('keyHex must be 8 bytes (16 hex chars)');
        key.copy(entry, 0);
    } else {
        const key = BigInt(integer(type, 'type', 0, (1 << ITEM_TYPE_BITS) - 1))
            | (BigInt(integer(content, 'content', 0, (1 << ITEM_CONTENT_BITS) - 1)) << BigInt(ITEM_TYPE_BITS))
            | (BigInt(integer(count, 'count', 0, 0xffffffff)) << 20n);
        entry.writeBigUInt64LE(key, 0);
    }
    entry.writeUInt32LE(integer(value8, 'value8', 0, 0xffffffff), 8);
    entry.writeUInt32LE(integer(unique, 'unique', 0, 0xffffffff), 0xc);
    entry.writeUInt32LE(integer(payload, 'payload', 0, 0xffffffff), 0x10);
    return entry;
}

function decodeItemEntry(entry) {
    if (!Buffer.isBuffer(entry) || entry.length !== ITEM_ENTRY_BYTES) {
        throw new TypeError('item entry must be 24 bytes');
    }
    const key = entry.readBigUInt64LE();
    return {
        type: Number(key & 0x3fn),
        content: Number((key >> 6n) & 0x3fffn),
        count: Number((key >> 20n) & 0xffffffffn),
        value8: entry.readUInt32LE(8),
        unique: entry.readUInt32LE(0xc),
        payload: entry.readUInt32LE(0x10),
    };
}

function buildStorageBlock({ gold = 0, items = [], headers } = {}) {
    if (typeof gold !== 'bigint' && !Number.isSafeInteger(gold)) {
        throw new TypeError('gold must be a safe integer or BigInt');
    }
    const amount = BigInt(gold);
    if (amount < 0n || amount > 0xFFFFFFFFFFFFFFFFn) {
        throw new RangeError('gold must fit an unsigned 64-bit wallet');
    }
    if (!Array.isArray(items) || items.length > BAG_ITEM_SLOTS) {
        throw new RangeError(`items must be an array of at most ${BAG_ITEM_SLOTS} entries`);
    }
    // Blob entry 0 must be the mandatory Traveler's Bag page header: with items
    // but no header, clicking the bag icon opens/refreshes nothing and the grid
    // stays empty (run bag-click-02), while header + items + no 0x16-subtype-0
    // sync renders both potions (run bag-click-01, 17 Oct 2026). Item rooms
    // therefore default to that safe combination; an explicit headers value
    // (including []) still wins.
    const pageHeaders = headers === undefined
        ? (items.length > 0 ? [BAG_HEADER_ENTRY] : [])
        : headers;
    if (!Array.isArray(pageHeaders) || pageHeaders.length > BAG_PAGE_HEADERS) {
        throw new RangeError(`headers must be an array of at most ${BAG_PAGE_HEADERS} entries`);
    }
    const storage = Buffer.alloc(STORAGE_BODY_BYTES);
    storage[0] = STORAGE_SUBTYPE_BAG; // Native 0x4dcb0a copies exactly 130 entries of 24 bytes.
    storage.writeBigUInt64LE(amount, WALLET_OFFSET);
    pageHeaders.forEach((header, index) => {
        encodeItemEntry(header).copy(storage, 9 + index * ITEM_ENTRY_BYTES);
    });
    items.forEach((item, index) => {
        // An item may carry an explicit `slot` (the lab keeps a sparse slot map,
        // so a dense array would shift entries after a use empties a slot).
        const slot = item.slot === undefined ? index : integer(item.slot, 'slot', 0, BAG_ITEM_SLOTS - 1);
        encodeItemEntry(item).copy(storage, 9 + (BAG_PAGE_HEADERS + slot) * ITEM_ENTRY_BYTES);
    });
    return storage;
}

function buildCashBlock({ items = [] } = {}) {
    // 0x16 subtype 4 body: 125 cash-container entries from body+9; explicit
    // `slot` wins over the dense index for the same reason as buildStorageBlock.
    if (!Array.isArray(items) || items.length > CASH_ITEM_SLOTS) {
        throw new RangeError(`items must be an array of at most ${CASH_ITEM_SLOTS} entries`);
    }
    const body = Buffer.alloc(CASH_STORAGE_BODY_BYTES);
    body[0] = STORAGE_SUBTYPE_CASH;
    items.forEach((item, index) => {
        const slot = item.slot === undefined ? index : integer(item.slot, 'slot', 0, CASH_ITEM_SLOTS - 1);
        encodeItemEntry(item).copy(body, CASH_BLOCK_PREFIX_BYTES + slot * ITEM_ENTRY_BYTES);
    });
    return body;
}

function buildItemPacket({ slot, type, content, count = 1, value8 = 0, unique = 0, payload = 0,
                           subtype = ITEM_PACKET_SUBTYPE_ACQUIRED, groundId = 0 } = {}) {
    // Native 0x4e9905 (opcode 0x54): subtype byte at body+2, u16 slot at body+3,
    // 24-byte entry at body+5. Subtype 5 adds the entry through AddItem 0x4f45d7
    // (container [[0x78C334]]+0x122f or +0x2836) and shows the acquired message;
    // subtypes 1..4 only show failure/disappear messages. The u16 at body+0 is
    // the ground-object id the acquisition came from: every real capture frame
    // (src/res/tutorialBurst.json frame 189 "c7 09 00 ff ff c4 05 10 00 ...")
    // carries the picker id there and 0 for server-side grants (purchases).
    const body = Buffer.alloc(ITEM_PACKET_BODY_BYTES);
    body.writeUInt16LE(integer(groundId, 'groundId', 0, 0xffff), 0);
    body.writeUInt8(integer(subtype, 'subtype', 0, 5), 2);
    body.writeUInt16LE(integer(slot, 'slot', 0, 0xffff), 3);
    encodeItemEntry({ type, content, count, value8, unique, payload }).copy(body, 5);
    return { proto: 0x54, body };
}

function buildGroundItem({ position, item, objectId, serial = GROUND_ITEM_SERIAL,
                           flag = GROUND_ITEM_FLAG } = {}) {
    // One S2C 0x44 ground-item frame. `position` is the 8-byte packed value
    // reported by the client in C2S 0x4e; `item` is the same 24-byte entry the
    // lab removed from its container. The id is the object registry key the
    // client uses for lookup/removal.
    const packed = Buffer.from(String(position ?? ''), 'hex');
    if (packed.length !== 8) throw new RangeError('ground item needs an 8-byte packed position');
    if (item === null || typeof item !== 'object') throw new TypeError('ground item needs an item');
    const body = Buffer.alloc(GROUND_ITEM_BODY_BYTES);
    packed.copy(body, 0);
    encodeItemEntry(item).copy(body, 8);
    body.writeUInt16LE(integer(objectId, 'objectId', 0, 0xffff), 0x20);
    body.writeUInt32LE(integer(serial, 'serial', 0, 0xffffffff), 0x22);
    body.writeUInt16LE(integer(flag, 'flag', 0, 0xffff), 0x26);
    return { proto: GROUND_ITEM_OPCODE, body };
}

function buildEntry(options = {}) {
    return [buildSpawn(options), { proto: 0x16, body: buildStorageBlock(options) }, buildReady(options)];
}

function buildCashInfo({ cash = LAB_MAX_QASH, point = 0, pcbang = 0 } = {}) {
    // Native 0x4ebd95 subtype 0xf0 -> 0x4d3623 (type byte at body+1): type 1
    // reads the status byte at body+2, cash u32 at body+3, point u32 at body+7
    // (0x4d3296 -> SetCashInfo 0x551241 stores +0x28/+0x2c/+0x30/+0x34 on the
    // manager at 0x7ada58) and a PC-bang u32 at body+0xb (0x4a7791).
    const body = Buffer.alloc(CASH_INFO_BODY_BYTES);
    body[0] = CASH_INFO_SUBTYPE;
    body[1] = CASH_INFO_TYPE;
    body[2] = 1; // Status byte: 1 marks the manager entry valid (shop "connected").
    body.writeUInt32LE(integer(cash, 'cash', 0, 0xffffffff), 3);
    body.writeUInt32LE(integer(point, 'point', 0, 0xffffffff), 7);
    body.writeUInt32LE(integer(pcbang, 'pcbang', 0, 0xffffffff), 11);
    return { proto: 0x01, body };
}

function parsePurchaseBody(body) {
    // C2S qash-shop buy request: "f0 06 00 <row u16> <price u32>". Returns null
    // for every other opcode-0x01 body so callers can fall through to their own
    // handling instead of guessing.
    if (!Buffer.isBuffer(body) || body.length !== PURCHASE_REQUEST_BODY_BYTES) return null;
    if (body[0] !== PURCHASE_REQUEST_SUBTYPE || body[1] !== PURCHASE_REQUEST_TYPE) return null;
    return { row: body.readUInt16LE(PURCHASE_ROW_OFFSET),
             price: body.readUInt32LE(PURCHASE_PRICE_OFFSET) };
}

function buildPurchaseReply({ cash, price, row = 0, item = null, items = [], gold = 0,
                              headers, point = 0, pcbang = 0, slot,
                              container = CONTAINER_BAG, cashItems = [] } = {}) {
    // Lab answer for a qash-shop buy, mirroring the two verified frame kinds:
    // (a) 0x01 subtype 0xf0 type 1 pushes the new balance (SetCashInfo 0x551241)
    // and (b) a container block with the bought item placed in the lab's free
    // slot: 0x16 subtype 3 (bag, with the page-0 header; gold wallet preserved)
    // or 0x16 subtype 4 (cash/Spesial wrapper, no wallet, no headers) when the
    // resolved item is a cash item. `slot` places the entry explicitly (the lab
    // keeps a sparse slot map); without it the item is appended densely as
    // before. Deliberately without the 0x16 subtype-0 sync that asserts
    // (AItem.cpp:840; see catatan riset section 7).
    // Insufficient balance clamps the new balance to zero, grants no item and
    // reports granted=false so the caller can log the rejection; the function
    // never throws for a too-large price.
    const balance = integer(cash, 'cash', 0, 0xffffffff);
    const cost = integer(price, 'price', 0, 0xffffffff);
    const storeRow = integer(row, 'row', 0, 0xffff);
    if (!Array.isArray(items)) throw new TypeError('items must be an array');
    if (!Array.isArray(cashItems)) throw new TypeError('cashItems must be an array');
    if (container !== CONTAINER_BAG && container !== CONTAINER_CASH) {
        throw new RangeError(`container must be "${CONTAINER_BAG}" or "${CONTAINER_CASH}"`);
    }
    const granted = cost <= balance;
    if (granted && (!item || typeof item !== 'object')) {
        throw new TypeError('item is required for a granted purchase');
    }
    const nextCash = granted ? balance - cost : 0;
    // Stack count mirrors createFixture: the capture referensi keeps the stack in
    // the dword at +8 (value8 = count << 16) next to the key count.
    const bought = granted ? { type: item.type, content: item.content, count: item.count ?? 1,
                               value8: (item.count ?? 1) << 16, ...item } : null;
    if (bought && slot !== undefined) bought.slot = integer(slot, 'slot', 0, CASH_ITEM_SLOTS - 1);
    let block;
    if (container === CONTAINER_CASH) {
        block = { proto: 0x16, body: buildCashBlock({ items: bought ? [...cashItems, bought] : cashItems }) };
    } else {
        block = { proto: 0x16, body: buildStorageBlock({ gold, items: bought ? [...items, bought] : items, headers }) };
    }
    const frames = [buildCashInfo({ cash: nextCash, point, pcbang }), block];
    return { frames, cash: nextCash, granted, price: cost, row: storeRow, container, slot: bought?.slot ?? null };
}

async function buildPurchaseReplyWire(options) {
    // One wire buffer holding both reply frames; used by the CLI worker so the
    // Python lab server never re-implements the S2C encoding.
    const reply = buildPurchaseReply(options);
    const wire = await encodePackets(reply.frames);
    return { wire, reply };
}

function parseUseBody(body) {
    // C2S use-item request: body[0] = container (3 bag / 4 cash), body[1] =
    // slot. Special use-types append arg4/arg5, so any longer body with a known
    // container byte is accepted; everything else returns null so callers fall
    // through to their own handling.
    if (!Buffer.isBuffer(body) || body.length < USE_REQUEST_BODY_BYTES) return null;
    if (body[0] !== USE_CONTAINER_BAG && body[0] !== USE_CONTAINER_CASH) return null;
    return { container: body[0], slot: body[1] };
}

function consumeSlot(items, slot, amount = 1) {
    // Pure lab-state helper over the dense item array buildStorageBlock writes
    // (index i = blob entry BAG_PAGE_HEADERS + i). Decrement 1 at the slot and
    // drop the entry at zero, following the value8 = count << 16 stack
    // convention of createFixture. Empty/unknown slots and amounts above the
    // stack are rejected instead of guessed, so the caller can answer nothing
    // and the client keeps its item.
    if (!Array.isArray(items)) throw new TypeError('items must be an array');
    integer(slot, 'slot', 0, BAG_ITEM_SLOTS - 1);
    integer(amount, 'amount', 1, 0xffffffff);
    if (slot >= items.length || !items[slot]) {
        return { items: [...items], slot, rejected: 'empty slot' };
    }
    const entry = { ...items[slot] };
    const countBefore = entry.count ?? 0;
    if (countBefore < amount) {
        return { items: [...items], slot, rejected: 'count below amount',
                 countBefore, consumed: entry };
    }
    const countAfter = countBefore - amount;
    const next = [...items];
    let slotEntry = null;
    if (countAfter === 0) next.splice(slot, 1);
    else {
        slotEntry = { ...entry, count: countAfter, value8: countAfter << 16 };
        next[slot] = slotEntry;
    }
    return { items: next, slot, removed: countAfter === 0, countBefore, countAfter,
             consumed: entry, entry: slotEntry };
}

function buildUseEffect({ actorId = LAB_PLAYER_WORLD_ID, type, content,
                          container = USE_CONTAINER_BAG, slot, entry = null, legacy = false }) {
    // Layout of the real 31-byte capture frame: actor id at +0, item type at
    // +2, content u16 at +3, container/slot bytes at +5/+6 and the post-use
    // 24-byte entry at +7 (zero-filled when the use emptied the slot). The
    // legacy 7-byte variant exists only for control runs (AItem.cpp:1509).
    const body = Buffer.alloc(legacy ? USE_EFFECT_LEGACY_BODY_BYTES : USE_EFFECT_BODY_BYTES);
    body.writeUInt16LE(integer(actorId, 'actorId', 0, 0xffff), 0);
    body.writeUInt8(integer(type, 'type', 0, (1 << ITEM_TYPE_BITS) - 1), 2);
    body.writeUInt16LE(integer(content, 'content', 0, (1 << ITEM_CONTENT_BITS) - 1), 3);
    body.writeUInt8(integer(container, 'container', USE_CONTAINER_BAG, USE_CONTAINER_CASH), 5);
    body.writeUInt8(integer(slot, 'slot', 0, 0xff), 6);
    if (!legacy && entry !== null && entry !== undefined) {
        encodeItemEntry(entry).copy(body, USE_EFFECT_ENTRY_OFFSET);
    }
    return { proto: USE_REQUEST_OPCODE, body };
}

function buildUseReply({ actorId = LAB_PLAYER_WORLD_ID, container = USE_CONTAINER_BAG, slot,
                         item = null, items = [], gold = 0, headers, entry, legacy = false,
                         cashItems = null, preCashItems = null, rewards = [],
                         barBody = null, syncBody = null, ready = null } = {}) {
    // Lab answer for a use-item request. The client's 0x50 handler (0x4e2230)
    // dispatches on the container entry at (container, slot): container 3 ->
    // AInventory [char+0x12b4], container 4 -> cash wrapper [char+0x283b]
    // (0x4e22c5). The trailing 24-byte entry is copied back into that same
    // container slot by the handler (0x4f453e). Frames therefore are:
    //   0x50 effect (container/slot + post-use entry)
    //   + 0x16 subtype 3 (bag state) unless `items` is null
    //   + 0x16 subtype 4 (cash state) for container-4 uses
    // The empty bag blob is still meaningful: it clears the client's bag slot
    // after the effect frame wrote the post-use entry into the cash container.
    // `preCashItems` emits a subtype-4 block *before* the effect so a cash slot
    // the client named but the lab had not mirrored yet holds a valid entry when
    // the handler reads its use-type (self-heal path). `legacy: true` emits the
    // old 7-byte effect body (control runs only). `rewards` appends native 0x54
    // subtype-5 acquisition frames after the blobs (random-box rolls).
    if (!Array.isArray(items) && items !== null) throw new TypeError('items must be an array or null');
    if (item === null || typeof item !== 'object') throw new TypeError('item is required for a use reply');
    if (entry === undefined) {
        // Derive the post-use state from `item` when the caller does not pass
        // it: count-1 stays in the slot, a single stack empties it (zero entry).
        const remaining = (item.count ?? 1) - 1;
        entry = remaining > 0
            ? { type: item.type, content: item.content, count: remaining, value8: remaining << 16 }
            : null;
    }
    if (entry !== null) encodeItemEntry(entry); // validate shape early
    const slotIndex = integer(slot, 'slot', 0, BAG_ITEM_SLOTS - 1);
    const cash = container === USE_CONTAINER_CASH;
    const frames = [];
    if (cash && preCashItems !== null) {
        if (!Array.isArray(preCashItems)) throw new TypeError('preCashItems must be an array');
        frames.push({ proto: 0x16, body: buildCashBlock({ items: preCashItems }) });
    }
    frames.push(buildUseEffect({ actorId, type: item.type, content: item.content, container, slot: slotIndex,
                                 entry, legacy }));
    if (cash) {
        if (cashItems === null) throw new TypeError('cashItems are required for a container-4 use reply');
        if (!Array.isArray(cashItems)) throw new TypeError('cashItems must be an array');
        frames.push({ proto: 0x16, body: buildCashBlock({ items: cashItems }) });
    }
    if (!cash || items !== null) {
        frames.push({ proto: 0x16, body: buildStorageBlock({ gold, items: items ?? [], headers }) });
    }
    // Random-box rewards (C2S use of an item whose heva_itemetc row names a
    // 겜블ID range): the native acquisition frame 0x54 subtype 5, exactly like a
    // live qash purchase -- the client routes the entry itself through its own
    // IsCashItem byte, notifies and refreshes that window. The lab mirror of the
    // reward lives at the same slot index (grant placement).
    if (!Array.isArray(rewards)) throw new TypeError('rewards must be an array');
    for (const reward of rewards) {
        if (reward === null || typeof reward !== 'object') throw new TypeError('reward must be an object');
        encodeItemEntry(reward); // validate shape early (type/content/count)
        frames.push(buildItemPacket({ slot: integer(reward.slot, 'reward.slot', 0, 0xffff),
                                      type: reward.type, content: reward.content,
                                      count: reward.count ?? 1,
                                      value8: (reward.count ?? 1) << 16 }));
    }
    // The action bar is a server-side copy of the stack counts, so a reply that
    // consumed an item has to push it again: the 0x16 subtype-0xe2 frame
    // carries the two bar pages and the subtype-0 sync is what makes the client
    // redraw the bar (0x4b904e). The ready frame (0x23) carries the new HP/MP.
    if (barBody !== null) {
        if (typeof barBody !== 'string' || !/^([0-9a-f]{2})+$/i.test(barBody)) {
            throw new TypeError('barBody must be a hex string');
        }
        frames.push({ proto: 0x16, body: Buffer.from(barBody, 'hex') });
    }
    if (syncBody !== null) {
        if (typeof syncBody !== 'string' || !/^([0-9a-f]{2})+$/i.test(syncBody)) {
            throw new TypeError('syncBody must be a hex string');
        }
        frames.push({ proto: 0x16, body: Buffer.from(syncBody, 'hex') });
    }
    if (ready !== null) {
        if (typeof ready !== 'object') throw new TypeError('ready must be an object');
        frames.push(buildReady({ hp: ready.hp, mp: ready.mp }));
    }
    return { frames, actorId, container, slot: slotIndex, type: item.type, content: item.content, entry,
             rewards };
}

function buildUseRefusal({ actorId = LAB_PLAYER_WORLD_ID, type = 0, text = '' } = {}) {
    // The recorded server refuses a use whose effect cannot apply (the pool is
    // already full) with a short 0x50 frame -- actor id, item type and
    // content 0xffff -- plus a 0x33 message the client shows as text. The
    // container slot stays untouched, so the item is not consumed.
    const body = Buffer.alloc(5);
    body.writeUInt16LE(integer(actorId, 'actorId', 0, 0xffff), 0);
    body.writeUInt8(integer(type, 'type', 0, (1 << ITEM_TYPE_BITS) - 1), 2);
    body.writeUInt16LE(0xffff, 3);
    const frames = [{ proto: USE_REQUEST_OPCODE, body }];
    if (text) frames.push(buildServerMessage({ subtype: 0x07, objectId: 3000, name: text }));
    return { frames, actorId, type, refused: true };
}

async function buildUseReplyWire(options) {
    const reply = buildUseReply(options);
    const wire = await encodePackets(reply.frames);
    return { wire, reply };
}

function buildMoveReply({ container = USE_CONTAINER_BAG, items = null, gold = 0, headers,
                          cashItems = null, sync = false } = {}) {
    // Answer to a click-to-move inside one container (C2S 0x51 cmd 3 for the
    // bag, cmd 4 for the Spesial/cash wrapper): the client relocates the entry
    // itself, so no 0x50 effect frame is emitted -- the lab only re-asserts its
    // own container state. Container 3 (bag) -> 0x16 subtype 3; container 4
    // (Spesial) -> 0x16 subtype 4, whose handler (0x4dcad6) also rebuilds that
    // window. The bag grid is *not* rebuilt by subtype 3 (it only copies the
    // blob), so `sync` appends the 0x16 subtype-0 frame that drives the same
    // rebuild the bag-page path uses; both blobs are emitted in the order the
    // move needs (state first, rebuild second).
    const frames = [];
    const cash = container === USE_CONTAINER_CASH;
    if (cash) {
        if (!Array.isArray(cashItems)) throw new TypeError('cashItems are required for a cash move reply');
        frames.push({ proto: 0x16, body: buildCashBlock({ items: cashItems }) });
        if (Array.isArray(items)) {
            frames.push({ proto: 0x16, body: buildStorageBlock({ gold, items, headers }) });
        }
    } else {
        if (!Array.isArray(items)) throw new TypeError('items are required for a bag move reply');
        frames.push({ proto: 0x16, body: buildStorageBlock({ gold, items, headers }) });
        if (Array.isArray(cashItems)) {
            frames.push({ proto: 0x16, body: buildCashBlock({ items: cashItems }) });
        }
    }
    if (sync && frames.some(frame => frame.body[0] === STORAGE_SUBTYPE_BAG)) frames.push(buildBagSync());
    return { frames, container };
}

async function buildMoveReplyWire(options) {
    const reply = buildMoveReply(options);
    const wire = await encodePackets(reply.frames);
    return { wire, reply };
}

function buildDropReply({ container = USE_CONTAINER_BAG, items = [], cashItems = [],
                          gold = 0, headers, sync = false, ground = null } = {}) {
    // Drop-to-ground answer (C2S 0x51 cmd 0xff / arg4 0xff): the client already
    // cleared its own slot, so this is the authoritative post-drop state for the
    // named container, plus the optional S2C 0x44 ground-item spawn. Only the
    // named container's blob is emitted; the other tab is never copied.
    const cash = container === USE_CONTAINER_CASH;
    const frames = [];
    if (cash) {
        if (!Array.isArray(cashItems)) throw new TypeError('cashItems are required for a cash drop reply');
        frames.push({ proto: 0x16, body: buildCashBlock({ items: cashItems }) });
    } else {
        if (!Array.isArray(items)) throw new TypeError('items are required for a bag drop reply');
        frames.push({ proto: 0x16, body: buildStorageBlock({ gold, items, headers }) });
    }
    if (sync && !cash) frames.push(buildBagSync());
    if (ground !== null) {
        if (ground === undefined || typeof ground !== 'object') throw new TypeError('ground must be an object');
        frames.push(buildGroundItem(ground));
    }
    return { frames, container, ground };
}

async function buildDropReplyWire(options) {
    const reply = buildDropReply(options);
    const wire = await encodePackets(reply.frames);
    return { wire, reply };
}

function buildGroundRemove({ objectIds = [] } = {}) {
    // S2C 0x45 removes ground objects: the handler 0x4d9b8d walks body as a
    // dense u16 list (frame length / 2 ids), looks each id up through
    // 0x4120a0 and deletes the object when its type is 6/7 (the item picker).
    // Real capture: "0x45 c509" right after the matching "0x44 c509".
    if (!Array.isArray(objectIds) || objectIds.length === 0) {
        throw new RangeError('ground removal needs at least one object id');
    }
    const body = Buffer.alloc(objectIds.length * 2);
    objectIds.forEach((id, index) => {
        body.writeUInt16LE(integer(id, 'objectId', 0, 0xffff), index * 2);
    });
    return { proto: GROUND_ITEM_REMOVE_OPCODE, body };
}

function buildDeleteReply({ container = USE_CONTAINER_BAG, items = null, cashItems = null,
                            gold = 0, headers, sync = false } = {}) {
    // Trash-bin delete (C2S 0x51 cmd 5, interactive-20261018-131105 t=23.964):
    // the client already dropped its own slot, so the lab only re-asserts the
    // container state it now holds -- the same frames as a click-to-move
    // re-assertion (container blob + optional subtype-0 bag sync). Deleted
    // items never spawn a ground item, so there is no 0x44 here.
    const reply = buildMoveReply({ container, items, cashItems, gold, headers, sync });
    return { ...reply, kind: 'delete' };
}

async function buildDeleteReplyWire(options) {
    const reply = buildDeleteReply(options);
    const wire = await encodePackets(reply.frames);
    return { wire, reply };
}

function buildMoneySync({ gold = 0 } = {}) {
    // S2C 0x51 money sync, byte-exact live (sesi-referensi
    // t=18.940..): 28-byte body, prefix "0001 0a00", absolute u32 gold, zeros.
    // Its handler S2C 0x51 (real handler 0x4db8c2) is the compact form of the
    // 0x16 subtype-3 SetMoney wallet path (docs/research/heva-qeon/
    // NATIVE-WORLD.md) -- live picked the tutorial's 4-gold bundle with it and
    // re-asserted the value every ~60 s; the re-entry 0x16 subtype-3 block then
    // carried gold 16, the same number, so the field is an absolute total.
    const amount = BigInt(integer(gold, 'gold', 0, 0xffffffff));
    const body = Buffer.from(MONEY_SYNC_PREFIX, 'hex');
    const frame = Buffer.alloc(MONEY_SYNC_BODY_BYTES, 0);
    body.copy(frame, 0);
    frame.writeUInt32LE(Number(amount), 4);
    return { proto: MONEY_SYNC_OPCODE, body: frame };
}

const CONTAINER_SYNC_OPCODE = 0x51;
const CONTAINER_SYNC_RECORD_BYTES = 2 + ITEM_ENTRY_BYTES;
const CONTAINER_SYNC_MAX_RECORDS = 0x7f;

function buildContainerSync({ records = [] } = {}) {
    // S2C 0x51 multi-record container sync (handler 0x4dfbaa): body is
    // [0x00][count u8 & 0x7f] then count records of 26 bytes
    // [container u8][slot u8][24-byte entry]. The count byte caps a frame at
    // 127 records, so longer lists split into consecutive frames. Live sends
    // full-container bundles this way at world entry (captures
    // sesi 2026-10-25: containers 2, 3, 4, 11 worn clone, 0x0d
    // clone storage, 10 wallet) and single records as equip/move answers.
    // A record may carry a plain item ({type, content, count, ...}) or a
    // verbatim 24-byte `entryHex` (48 hex chars) for clone instances whose
    // key does not fit the packed form.
    if (!Array.isArray(records)) throw new TypeError('records must be an array');
    const frames = [];
    for (let start = 0; start < records.length; start += CONTAINER_SYNC_MAX_RECORDS) {
        const chunk = records.slice(start, start + CONTAINER_SYNC_MAX_RECORDS);
        const body = Buffer.alloc(2 + chunk.length * CONTAINER_SYNC_RECORD_BYTES);
        body[0] = 0;
        body[1] = chunk.length;
        chunk.forEach((record, index) => {
            const offset = 2 + index * CONTAINER_SYNC_RECORD_BYTES;
            body.writeUInt8(integer(record.container, 'container', 0, 0xff), offset);
            body.writeUInt8(integer(record.slot, 'slot', 0, 0xff), offset + 1);
            if (record.entryHex !== undefined && record.entryHex !== null) {
                const entry = Buffer.from(String(record.entryHex), 'hex');
                if (entry.length !== ITEM_ENTRY_BYTES) {
                    throw new RangeError('record entryHex must be 24 bytes (48 hex chars)');
                }
                entry.copy(body, offset + 2);
            } else if (record.entry) {
                encodeItemEntry(record.entry).copy(body, offset + 2);
            } else {
                // No entry: an all-zero slot (unequip/deleted).
                if (record.entry !== null && record.entry !== undefined) {
                    throw new TypeError('container record needs an entry or entryHex');
                }
            }
        });
        frames.push({ proto: CONTAINER_SYNC_OPCODE, body });
    }
    return frames;
}

const CLONE_SPAWN_OPCODE = 0x7a;
const CLONE_SPAWN_BODY_BYTES = 82;
// Template bytes between the packed position and the second position copy,
// from capture sesi 2026-10-25 t=2.619 (clone spawn id 2400):
// offset +10..+39 and the tail word at +49..+54. The handler (0x4de0c2)
// reads the world id at body+0, the packed position at body+2, a second
// packed position at body+41, the owner id at body+0x37 and the clone
// entry (24 B) at body+0x39; everything else is carried verbatim.
const CLONE_SPAWN_MID_HEX = '0000dc0000a7180000a71800001600000000000000000000000000000000';
const CLONE_SPAWN_TAIL_HEX = '1a0000000000';

function buildCloneSpawn({ cloneId, ownerId, position, entry = null, entryHex = null } = {}) {
    // S2C 0x7a: spawn one clone creature into the zone (see NATIVE-CLONE.md
    // section 4). `position` is the 8-byte packed hex the client reports;
    // `entry` is the worn-slot entry object (type 5) or `entryHex` its
    // verbatim 24 bytes -- the same entry the container-11 sync carried.
    const packed = Buffer.from(String(position ?? ''), 'hex');
    if (packed.length !== 8) throw new RangeError('clone spawn needs an 8-byte packed position');
    let entryBytes;
    if (entryHex !== null && entryHex !== undefined) {
        entryBytes = Buffer.from(String(entryHex), 'hex');
        if (entryBytes.length !== ITEM_ENTRY_BYTES) {
            throw new RangeError('clone entryHex must be 24 bytes (48 hex chars)');
        }
    } else if (entry) {
        entryBytes = encodeItemEntry(entry);
    } else {
        throw new TypeError('clone spawn needs an entry or entryHex');
    }
    const body = Buffer.alloc(CLONE_SPAWN_BODY_BYTES);
    body.writeUInt16LE(integer(cloneId, 'cloneId', 0, 0xffff), 0);
    packed.copy(body, 2);
    Buffer.from(CLONE_SPAWN_MID_HEX, 'hex').copy(body, 10);
    packed.copy(body, 41);
    Buffer.from(CLONE_SPAWN_TAIL_HEX, 'hex').copy(body, 49);
    body.writeUInt16LE(integer(ownerId, 'ownerId', 0, 0xffff), 0x37);
    entryBytes.copy(body, 0x39);
    return { proto: CLONE_SPAWN_OPCODE, body };
}

function buildLootReply({ objectIds = [], additems = [], items = null, cashItems = null,
                          gold = 0, headers, money = null } = {}) {
    // Pick up from the ground: 0x45 despawns the named picker objects and one
    // native 0x54 subtype-5 AddItem frame per looted item (its ground id in the
    // frame prefix, exactly like the captured pickup) puts the entry back into
    // the container the client's own IsCashItem byte names. The container blob
    // that follows re-asserts the lab's authoritative state (the AddItem
    // handler already refreshed that window client-side, so subtype 0 -- the
    // assert-prone bag sync -- is deliberately not appended).
    const frames = [buildGroundRemove({ objectIds })];
    if (!Array.isArray(additems)) throw new TypeError('additems must be an array');
    if (money !== null) {
        // A money bundle: the whole pickup is the gold sync, no AddItem and no
        // container blob (live t=18.940: "0x45 c509" + 0x51 28 B). `gold` is
        // the resulting wallet total, `money` only selects this path.
        frames.push(buildMoneySync({ gold }));
        return { frames, objectIds };
    }
    for (const entry of additems) {
        if (entry === null || typeof entry !== 'object') throw new TypeError('additem must be an object');
        frames.push(buildItemPacket({ groundId: entry.groundId, slot: entry.slot,
                                      type: entry.type, content: entry.content,
                                      count: entry.count ?? 1,
                                      value8: (entry.count ?? 1) << 16 }));
    }
    if (cashItems !== null) {
        frames.push({ proto: 0x16, body: buildCashBlock({ items: cashItems }) });
    }
    if (items !== null) {
        frames.push({ proto: 0x16, body: buildStorageBlock({ gold, items, headers }) });
    }
    return { frames, objectIds };
}

async function buildLootReplyWire(options) {
    const reply = buildLootReply(options);
    const wire = await encodePackets(reply.frames);
    return { wire, reply };
}

function buildAbsorbStep(logicalHex) {
    // The decoded client keeps talking after world entry (0x4e position report
    // and the 0x23 ack). A transcript step that answers nothing absorbs those
    // exact frames so the use step still lines up.
    const frame = Buffer.from(String(logicalHex), 'hex');
    if (frame.length < 6) throw new RangeError('absorb step needs a logical frame');
    return {
        connection: 2,
        request_logical_hex: frame.toString('hex'),
        response_hex: '',
        response_logical_frames: [],
        description: 'Absorbed client frame (no reply); keeps the use step aligned.',
        limitations: 'Exact logical bytes of the client\'s natural post-entry frames.',
    };
}

async function buildUseStep({ container = USE_CONTAINER_BAG, slot, items = [], cashItems = [],
                              gold = 0, headers, legacy = false, barCounts = null, bar = false,
                              ready = null } = {}) {
    // Decoded-transcript step for a client use request: the request bytes are
    // the captured C2S frame (size 8, opcode 0x50, body [container][slot]) and
    // the response is the generated use reply for the same slot. The scenario
    // must produce exactly this request (double-click the matching cell).
    const slotIndex = integer(slot, 'slot', 0, BAG_ITEM_SLOTS - 1);
    const cash = container === USE_CONTAINER_CASH;
    const source = cash ? cashItems : items;
    const current = source[slotIndex];
    if (!current) {
        throw new RangeError(`use step needs a ${cash ? 'cash' : 'bag'} item at slot ${slotIndex}`);
    }
    const outcome = consumeSlot(source, slotIndex);
    const options = {
        container, slot: slotIndex, item: current, gold, headers, entry: outcome.entry, legacy,
        items: cash ? items : outcome.items,
        ...(cash ? { cashItems: outcome.items } : {}),
    };
    if (barCounts || bar) {
        // The action bar keeps its own copy of the stack count, so the reply
        // pushes the bar again (0x16 subtype 0xe2) and the subtype-0 sync
        // that makes the client redraw it.
        const spec = readQuickSlots(QUICK_SLOTS_PATH);
        const counts = barCounts ?? {};
        if (bar) {
            const mirror = spec.items.find((item) => item.bag
                && item.bag.type === current.type && item.bag.content === current.content);
            if (mirror) counts[`${mirror.kind}:${mirror.index}`] = outcome.countAfter ?? 0;
        }
        if (Object.keys(counts).length > 0) {
            options.barBody = buildQuickSlotBar(spec, counts).body.toString('hex');
            options.syncBody = buildBagSync().body.toString('hex');
        }
    }
    if (ready) options.ready = ready;
    const { wire, reply } = await buildUseReplyWire(options);
    const request = Buffer.alloc(6 + USE_REQUEST_BODY_BYTES);
    request.writeUInt16LE(request.length, 0);
    request.writeUInt16LE(USE_REQUEST_OPCODE, 2);
    request.writeUInt8(container, 6);
    request.writeUInt8(slotIndex, 7);
    return {
        connection: 2,
        request_logical_hex: request.toString('hex'),
        response_hex: wire.toString('hex'),
        response_logical_frames: reply.frames.map(packet => logicalFrame(packet).toString('hex')),
        description: `Use reply for ${cash ? 'cash' : 'bag'} slot ${slotIndex}: 0x50 effect with the`
            + ` post-use entry${legacy ? ' (legacy 7-byte body)' : ''} plus the 0x16 container blob`
            + `${barCounts ? ', the refreshed action bar and the subtype-0 sync' : ''}`
            + `${ready ? ' and the 0x23 hit-point frame' : ''}.`,
        limitations: 'Lab item identity and count come from the fixture --items/--cash-items list; the frame'
            + ' mirrors the captured 31-byte layout but keeps the lab value8 = count << 16 convention.',
    };
}

function buildMallList({ entries = [] } = {}) {
    // Native 0x4dc9d7 (0x16 subtype 0xe2): memcpy(manager+0x463, body+1, 0x5a0)
    // always, then memcpy(manager+0xa03, body+1441, 0x5a0) only for the exact
    // two-block logical length 0xb47 (otherwise 0x4f381f clears the second
    // list). Entries 0..59 fill the first block, 60..119 the second; the default
    // is an empty list so the subtype-0 sync finds nothing to validate.
    if (!Array.isArray(entries) || entries.length > MALL_LIST_ENTRIES * 2) {
        throw new RangeError(`entries must be an array of at most ${MALL_LIST_ENTRIES * 2} entries`);
    }
    const body = Buffer.alloc(MALL_LIST_BODY_BYTES);
    body[0] = MALL_LIST_SUBTYPE;
    entries.forEach((entry, index) => {
        encodeItemEntry(entry).copy(body, 1 + index * ITEM_ENTRY_BYTES);
    });
    return { proto: 0x16, body };
}

function buildBagSync({ body: override } = {}) {
    // The sync frame drives the same bag-window rebuild the bag-icon click uses
    // (0x4b02ec clear + 0x4b0934(0x7700a8, 0, 1) refresh). The default is the
    // live capture referensi, whose layout matches the disassembly above; callers
    // can override the body (--bag-sync-body) for experiments.
    const body = override === undefined
        ? Buffer.from(fs.readFileSync(path.join(CATALOG_DIR, 'bag-sync-body.hex'),
                                      'utf8').trim(), 'hex')
        : override;
    if (!Buffer.isBuffer(body) || body.length === 0 || body[0] !== 0) {
        throw new Error('bag sync body must be a non-empty buffer starting with subtype 0');
    }
    if (body.length + 6 > 4095) throw new RangeError('bag sync body exceeds the logical frame limit');
    if (override === undefined
        && (body.length !== BAG_SYNC_BODY_BYTES
            || BAG_SYNC_BLOCK_D_OFFSET + BAG_SYNC_BLOCK_D_BYTES !== BAG_SYNC_BODY_BYTES)) {
        throw new Error('bag sync body asset must be the captured 0x16 subtype-0 body');
    }
    return { proto: 0x16, body };
}

function parseItemList(spec) {
    // "type:content:count[:subtype]" items, e.g. "4:1:40,4:131:1" (4 = category
    // "etc"; subtype defaults to 5 = acquired notification).
    return spec.split(',').filter(Boolean).map(part => {
        const fields = part.split(':');
        if (fields.length !== 3 && fields.length !== 4) {
            throw new Error(`item spec must be type:content:count[:subtype], got "${part}"`);
        }
        const item = { type: Number(fields[0]), content: Number(fields[1]), count: Number(fields[2]) };
        if (fields.length === 4) item.subtype = Number(fields[3]);
        return item;
    });
}

function parseSpawn(spec) {
    // "x,y,z[,heading]" packed spawn position override (native scale 0.01).
    // Lab runs use it to start next to a trigger, e.g. the tutorial stairs:
    // --spawn 8080,5360,2900 parks the character just south of SCEBox1.
    const fields = String(spec).split(',').map(Number);
    if (fields.length < 3 || fields.length > 4 || fields.some(Number.isNaN)) {
        throw new Error(`spawn must be x,y,z[,heading] (numbers), got "${spec}"`);
    }
    const [x, y, z, heading = 0] = fields;
    return { x, y, z, heading };
}

function parseBagHeader(spec) {
    // "type:content:count[:value8]" single page/bag header, e.g. "4:131:25:25";
    // unlike items the +8 dword is not inferred from the count.
    const fields = spec.split(':');
    if (fields.length !== 3 && fields.length !== 4) {
        throw new Error(`bag header must be type:content:count[:value8], got "${spec}"`);
    }
    const header = { type: Number(fields[0]), content: Number(fields[1]), count: Number(fields[2]) };
    if (fields.length === 4) header.value8 = Number(fields[3]);
    return header;
}

function sceneNameForZone(zone) {
    // Zone-table name (heva_zone_new.xtb ZONE ID, e.g. Chico_Beach03) to the
    // lab scene that loads it. The warp-item path knows only the zone a
    // return-scroll row names (heva_itemetc 워프할 존 ID), so the entry request
    // can carry either form.
    if (typeof zone !== 'string' || zone === '') return null;
    return Object.keys(SCENES).find(name => SCENES[name].zone === zone) ?? null;
}

function sceneNameForMapId(mapId) {
    // Persistence stores the map id, not the scene name; resolve it back for
    // the resume entry. Unknown maps return null and the caller keeps the
    // recorded entry only.
    if (!Number.isSafeInteger(mapId)) return null;
    return Object.keys(SCENES).find(name => SCENES[name].mapId === mapId) ?? null;
}

function buildServerMessage({ subtype = 0, name = '', objectId = 0, value = 0 } = {}) {
    // S2C 0x33 (handler 0x4ea305) is the server message dispatcher. The
    // handler receives the frame (6-byte header, so the body starts at +6) and
    // reads the subtype byte at frame+6 = body+0; a jump table at 0x4ebb19 maps
    // the subtypes 0x00..0x10 to their handlers.
    //
    // The string of a subtype is read with the helper at 0x627206 (bytes) or
    // 0x62723c (UTF-16). The helper takes the frame, uses the frame length at
    // frame+0 as the bound and starts reading at the offset the handler seeds
    // its cursor with, so those offsets are frame-relative: 7, 9, 11, 13 or 19.
    //
    // Subtype 0x08 shows a tutorial tip: the handler reads the ASCII string and
    // looks it up in the tip table's name map (0x4bdc1c -> 0x507a3c), so the
    // string is the tip id, e.g. TIP_Tutorial001. Subtype 0x0d changes the game
    // start point: a d32 at frame+9 and the zone name in UTF-16.
    const frameOffset = MESSAGE_STRING_OFFSETS[subtype] ?? 11;
    const offset = frameOffset - MESSAGE_FRAME_HEADER_BYTES;
    const wide = MESSAGE_STRING_UTF16.has(subtype);
    if (typeof name !== 'string') throw new TypeError('name must be a string');
    const text = wide ? Buffer.from(name, 'utf16le') : Buffer.from(name, 'ascii');
    const body = Buffer.alloc(offset + text.length + (wide ? 2 : 1));
    body.writeUInt8(subtype & 0x7f, 0);
    body.writeUInt16LE(integer(objectId, 'objectId', 0, 0xffff), 1);
    if (wide) {
        body.writeUInt32LE(integer(value, 'value', 0, 0xffffffff), 3);
    }
    text.copy(body, offset);
    return { proto: 0x33, body };
}

function buildObjectActivate({ objectId = 0, state = 1 } = {}) {
    // SetObjectActivate: S2C 0x6a turns an object on, S2C 0x68 turns it off.
    // Both handlers (0x4dae42 and 0x4dae26) read a u16 object id at body+0,
    // look it up in the world manager (0x41db53) and call the same activation
    // on the object: 0x6a calls 0x481412 with 1, which clears the 0x300000
    // render flags, while 0x68 calls 0x48125c, which sets them.
    // The handler reads the frame, so its offset 6 is the body's first byte.
    const body = Buffer.alloc(2);
    body.writeUInt16LE(integer(objectId, 'objectId', 0, 0xffff), 0);
    return { proto: state ? 0x6a : 0x68, body };
}

function buildObjectStatus({ objectId, state = 3, flags = 0 } = {}) {
    // S2C 0x3d object status. Handler 0x4da965 reads a u16 id at body+0,
    // resolves it in the world manager (0x4120a0), bails unless the object's
    // vtable+4 type is 3 (devices), then calls 0x486015(obj, u8 @body+10,
    // u16 @body+11). Live proof: the TU_Step up/down platform (id 3502)
    // receives (3, 0) 79 times in captures/sesi-referensi
    // (t=6.245, then every ~4.7 s) and no other packet names it; without
    // this frame the spawned platform never starts its MOVE_300_UP_DOWN
    // motion (list_object row 588 motionOn).
    const body = Buffer.alloc(13);
    body.writeUInt16LE(integer(objectId, 'objectId', 1, 0xffff), 0);
    body.writeUInt8(integer(state, 'state', 0, 0xff), 10);
    body.writeUInt16LE(integer(flags, 'flags', 0, 0xffff), 11);
    return { proto: 0x3d, body };
}

const DAMAGE_OPCODE = 0x4e;
const DAMAGE_BODY_BYTES = 8;
const DAMAGE_FLAG_KILL = 0x01;
const DAMAGE_FLAG_CRITICAL = 0x02;

function buildDamage({ attackerId = LAB_PLAYER_WORLD_ID, targetId, flags = 0, damage } = {}) {
    // S2C 0x4e: the combat hit. Handler 0x4dcbd0 reads the attacker at body+0,
    // the target at body+2, a flag byte at body+4 and the damage u16 at body+5
    // (0x47f0a1 reads the whole dword at body+4 and shifts it down by 8). Bit 0
    // of the flag marks the killing blow (the same function stores the target id
    // for the death path), bit 1 a critical hit and bit 3 tells the client to
    // skip the hit reaction.
    //
    // Neither combatant's hit points travel on the wire: a live tutorial capture
    // sent full-HP once at zone entry (0x15/0x23) and never again, while the
    // damage of every 0x4e summed exactly to the target's own data/heva_npc.xtb
    // HP (1828 for the three Statue of Despair rows, 8834 for Kasias, 57 for the
    // crystals) with the last hit flagged kill. The client therefore owns the
    // current HP and moves the bar from these frames, so a swing is only visible
    // when the server answers it with one.
    const body = Buffer.alloc(DAMAGE_BODY_BYTES);
    body.writeUInt16LE(integer(attackerId, 'attackerId', 0, 0xffff), 0);
    body.writeUInt16LE(integer(targetId, 'targetId', 0, 0xffff), 2);
    body.writeUInt8(integer(flags, 'flags', 0, 0xff), 4);
    body.writeUInt16LE(integer(damage, 'damage', 1, 0xffff), 5);
    return { proto: DAMAGE_OPCODE, body };
}

const SKILL_IMPACT_OPCODE = 0x62;
const SKILL_IMPACT_BODY_BYTES = 5;
const SKILL_DAMAGE_OPCODE = 0x66;
const SKILL_DAMAGE_BODY_BYTES = 11;
// The extended hit frame live sends for effect hits (`41 ec ff` tail): the
// handler's extended branch (body[10] & 0x40) is the only one that reaches the
// status application. Live declares len=25 for that 20-byte body (body + 5,
// not the usual + 6): the client asserts
// `m_nSize == sizeof(fsv_DAMAGE_OF_SKILL_1)` (AClientNetRecv.cpp:8901) and
// blocks the handler otherwise. The lab's encoder always writes body + 6, so
// the body is 19 bytes to land on the size the client expects; the missing
// byte is a zero pad past the payload pointer (record count stays 0).
const SKILL_DAMAGE_EXTENDED_BODY_BYTES = 19;

function buildSkillImpact({ skillId, actorId = LAB_PLAYER_WORLD_ID,
                            flags = 0 } = {}) {
    // S2C 0x62: the cast swing replays on the caster. The handler (0x4dabf5)
    // resolves the entity at body+2 (0x41db53), then for types other than
    // 6/7/9 calls vtable+0x78(entity, body+0) and 0x48125c(entity): the
    // *actor* plays the action named by body+0. Live captures/sesi referensi-
    // 20261020-061441.txt answered every cast (`C2S 0x62` at t=56.542) with
    // `1e09 2000 00` one millisecond later = skill 2334 replayed by the live
    // character 32 (0x20; 0x24 = 36 in the 20261021 capture), not the target.
    // The earlier lab shape [target]["effect" 0x20] asked the *target* to play
    // its own creature id as an action id — no animation (the whirl seen in
    // the dummy runs was the client's own cast animation, hidden while the
    // character moves).
    if (!Number.isInteger(skillId) || skillId < 0 || skillId > 0xffff) {
        throw new RangeError(`skillId must be an integer 0..65535 (got ${skillId})`);
    }
    const body = Buffer.alloc(SKILL_IMPACT_BODY_BYTES);
    body.writeUInt16LE(skillId, 0);
    body.writeUInt16LE(integer(actorId, 'actorId', 0, 0xffff), 2);
    body.writeUInt8(integer(flags, 'flags', 0, 0xff), 4);
    return { proto: SKILL_IMPACT_OPCODE, body };
}

function buildSkillDamage({ attackerId = LAB_PLAYER_WORLD_ID, targetId,
                            skillId, damage = 0,
                            flags = 0, statusMask = 0,
                            extended = false, mirrorMask = false } = {}) {
    // S2C 0x66: the hit of a skill. Live capture ground truth (15 frames in
    // captures/sesi-referensi.txt, e.g. `c70f 2400 1e09 03 2407
    // 0000` = victim 4039, attacker 36, skill 2334, hit index 3, damage 1828;
    // `2400 ca0f 3f0c 00 a500 0000` = the player taking 165 from a tutorial
    // entity's skill 3135): **[u16 victim][u16 attacker][u16 skill id]
    // [u8 hit index][u16 damage][u16 0]**.
    //
    // The handler (0x4dcc7f) resolves the victim at body+0 (0x41db53) and the
    // attacker at body+2 (0x4120a0), then uses body+4 as an AListSkill id:
    // four IsValidSkill checks (assert AListSkill.h lines 391/398/402/441)
    // guard the skill row reads (+0x84, +0x48, +0x40 == 4, +0x16). The earlier
    // lab layout [attacker]["effect" 0x20][victim] put a creature id in the
    // skill slot; that only survived when the creature id happened to name a
    // valid skill row (2048 did, 2037 does not) — creature 2037 fired the
    // AListSkill.h:391 dialog in interactive-20261022-132443 (the documented
    // "0x20 effect" is in fact the live session's character world id).
    if (!Number.isInteger(skillId) || skillId < 0 || skillId > 0xffff) {
        throw new RangeError(`skillId must be an integer 0..65535 (got ${skillId})`);
    }
    const body = Buffer.alloc(extended ? SKILL_DAMAGE_EXTENDED_BODY_BYTES
                                      : SKILL_DAMAGE_BODY_BYTES);
    body.writeUInt16LE(integer(targetId, 'targetId', 0, 0xffff), 0);
    body.writeUInt16LE(integer(attackerId, 'attackerId', 0, 0xffff), 2);
    body.writeUInt16LE(skillId, 4);
    body.writeUInt8(integer(flags, 'flags', 0, 0xff), 6);
    body.writeUInt16LE(integer(damage, 'damage', 0, 0xffff), 7);
    // mirrorMask also drops the extended flag + mask at body[9]: the probe
    // needs it to rule out an off-by-one in the body offset.
    body.writeUInt8(mirrorMask
        ? (integer(statusMask, 'statusMask', 0, 0x3f) | (extended ? 0x40 : 0))
        : 0, 9);
    // body[10] is the status mask: the handler (0x4dcc7f) reads [esi+0x10]
    // (= body[10]), keeps the low six bits as the mask and hands it to
    // 0x483b2a as arg2, where bit i selects status slot i of the skill row
    // (+0x78 + i*2). Bit 0x40 switches the handler to the extended branch
    // (0x4dcd06) — the only branch that reaches the status application
    // (0x483fd7); the short branch (0x4dce39) never does. Live's 20-byte hit
    // frames carry `41 ec ff` there (0x40 | mask 1) with a zero payload; the
    // short 10-byte frames carry 0 and take the damage-only branch.
    body.writeUInt8(integer(statusMask, 'statusMask', 0, 0x3f)
                    | (extended ? 0x40 : 0), 10);
    if (extended) {
        const tail = Buffer.from('ecff000000000000', 'hex');
        tail.copy(body, 11);
    }
    return { proto: SKILL_DAMAGE_OPCODE, body };
}

const SKILL_SETTLE_OPCODE = 0x67;
const SKILL_SETTLE_BODY_BYTES = 2;

function buildSkillSettle({ actorId = LAB_PLAYER_WORLD_ID } = {}) {
    // S2C 0x67: end the entity's current skill action and reset it to idle
    // (action id 8 via 0x46700a). The handler (0x4e2c48) resolves the entity
    // at body+0, toggles its skill marker with 0x481412(entity,
    // word[esi+0x21e] == 0) and validates the still-held skill id
    // (IsValidSkill, assert AListSkill.h 398) before resetting the action.
    // Live captures/sesi-referensi.txt answered the empty cast at
    // t=96.039 (C2S 0x62, no victim) with the impact `1e09 2000 00` and one
    // ms later `2000` = the live character 32 settling back to idle: the
    // stopping half of the swing the impact frame starts (the impact alone
    // never releases the swing — interactive-20261022-142618).
    const body = Buffer.alloc(SKILL_SETTLE_BODY_BYTES);
    body.writeUInt16LE(integer(actorId, 'actorId', 0, 0xffff), 0);
    return { proto: SKILL_SETTLE_OPCODE, body };
}

const SKILL_CAST_END_OPCODE = 0x6a;
const SKILL_CAST_END_BODY_BYTES = 2;

function buildSkillCastEnd({ actorId = LAB_PLAYER_WORLD_ID } = {}) {
    // S2C 0x6a (body [u16 id]): conclude the entity's current action. The
    // handler (0x4dae42) resolves the entity and calls 0x481412(entity, 1) —
    // the argument-1 branch, which clears the full cast lock mask
    // (0xffcfffff at [entity+0x1b0]) instead of the partial clear (single bit
    // 0x200000) the 0x67 settle takes. Live ground truth
    // (captures/sesi-referensi): every one of the 9 windspin casts
    // was answered by `0x6a 2000` (the live character 32) ~2.5-2.9 s after the
    // impact — matching skill row 발동후 유지 시간 (post-activate hold) = 2500 ms
    // of skill_list.xtb row 2334 — while with-tick casts never carried a 0x67.
    // Without this frame the client's whirl effect keeps looping
    // (interactive-20261022-150446: impact+settle alone did not stop it).
    const body = Buffer.alloc(SKILL_CAST_END_BODY_BYTES);
    body.writeUInt16LE(integer(actorId, 'actorId', 0, 0xffff), 0);
    return { proto: SKILL_CAST_END_OPCODE, body };
}

const SKILL_TARGET_CAST_OPCODE = 0x63;
const SKILL_TARGET_CAST_BODY_BYTES = 17;

function buildSkillTargetCast({ skillId, actorId = LAB_PLAYER_WORLD_ID,
                                targetId, hit = 0 } = {}) {
    // S2C 0x63 (body 17 bytes): the recorded server's answer opening a
    // targeted cast — [u16 skill][u16 actor][u16 target][10 zero bytes]
    // [u8 hit]. Live ground truth (captures/sesi-referensi-20261020):
    // t=28.762 `1b09 2000 c90f 00...00` (skill 2331, actor 32, target
    // 4041, hit 0) immediately followed by `0x68 [actor]` and the 0x66
    // hit; the t=30.324 answer for skill 2332 carries hit 1 in the last
    // byte, echoing the C2S 0x63 request byte. The client sends that
    // request ([u8 owned index][u16 target][u8 hit]) only for skills its
    // row marks as needing a current target; without one it prints the
    // need-a-target string and sends nothing.
    if (!Number.isInteger(skillId) || skillId < 0 || skillId > 0xffff) {
        throw new RangeError(`skillId must be an integer 0..65535 (got ${skillId})`);
    }
    const body = Buffer.alloc(SKILL_TARGET_CAST_BODY_BYTES);
    body.writeUInt16LE(skillId, 0);
    body.writeUInt16LE(integer(actorId, 'actorId', 0, 0xffff), 2);
    body.writeUInt16LE(integer(targetId, 'targetId', 0, 0xffff), 4);
    body.writeUInt8(integer(hit, 'hit', 0, 0xff), 16);
    return { proto: SKILL_TARGET_CAST_OPCODE, body };
}

const PLAYER_STATS_OPCODE = 0x56;
const PLAYER_STATS_BODY_BYTES = 6;

function buildPlayerStats({ actorId = LAB_PLAYER_WORLD_ID, hp = 0,
                            mp = 0 } = {}) {
    // S2C 0x56 (body [u16 id][u16 hp][u16 mp]): the server's own stat sync.
    // Live ground truth (captures/sesi-referensi): the tutorial
    // jar's Enhancing self-cast (skill 3141, type 7, st_c_health_inc) was
    // answered WITHOUT any status frame — impact `0x62`, then this plain
    // `0x56 [jar][hp][mp]` carrying the post-effect stat, then the settle
    // `0x67`. The lab mirrors that shape for buff casts (QC_BUFF_PROBE
    // heal-sync): the stat values ride the wire, the status itself stays
    // client-table own.
    const body = Buffer.alloc(PLAYER_STATS_BODY_BYTES);
    body.writeUInt16LE(integer(actorId, 'actorId', 0, 0xffff), 0);
    body.writeUInt16LE(integer(hp, 'hp', 0, 0xffff), 2);
    body.writeUInt16LE(integer(mp, 'mp', 0, 0xffff), 4);
    return { proto: PLAYER_STATS_OPCODE, body };
}

const EXP_OPCODE = 0x5a;
const EXP_BODY_BYTES = 14;

function buildExpGain({ total } = {}) {
    // S2C 0x5a: the character's new total experience. Handler 0x4da334 takes
    // the no-entity branch (body+4 == 0) and calls 0x4906da(body+0), which
    // stores it at [character+0x5760] and derives the delta the client prints
    // ("EXP 575 Banned."). A live tutorial capture carried 575, 1150, 1725 for
    // three identical Statue of Despair kills -- a running total, not a delta.
    const body = Buffer.alloc(EXP_BODY_BYTES);
    body.writeUInt32LE(integer(total, 'total', 0, 0xffffffff), 0);
    return { proto: EXP_OPCODE, body };
}

const LEVELUP_OPCODE = 0x5b;
const LEVELUP_BODY_BYTES = 17;

function buildLevelUp({ characterId = 1, level = 1, exp = 0, tail = Buffer.alloc(9) } = {}) {
    // S2C 0x5b (handler 0x4e1722): [u16 id][u16 level baru][u32 exp][9 B tail].
    // Captured Lv23->24: "11001800c31600000a00000000000a00" -> tail
    // 0a00000000000a00. The tail is a SP/stat-point candidate, not proven, so
    // the caller decides it instead of this builder inventing a value.
    const body = Buffer.alloc(LEVELUP_BODY_BYTES);
    body.writeUInt16LE(integer(characterId, 'characterId', 1, 0xffff), 0);
    body.writeUInt16LE(integer(level, 'level', 1, 0xffff), 2);
    body.writeUInt32LE(integer(exp, 'exp', 0, 0xffffffff), 4);
    const extra = Buffer.from(tail);
    if (extra.length !== 9) throw new RangeError('level-up tail must be 9 bytes');
    extra.copy(body, 8);
    return { proto: LEVELUP_OPCODE, body };
}

const LEARN_SKILL_OPCODE = 0x61;
const LEARN_SKILL_BODY_BYTES = 14;
const SP_UPDATE_SUBTYPE = 0xe0;
const SP_UPDATE_BODY_BYTES = 6;

function buildSpUpdate({ sp = 0 } = {}) {
    // S2C 0x61 subtype 0xe0: [0xe0][3 bytes 0][u16 current SP]. Two captures
    // match the 0x15 body's u16@0x3a exactly (030756: 20 vs 20; 190213: 5 vs
    // 5), and after the Lv24 level-up the same frame carried 10 (+5 SP from
    // the client's own level table). It is the client's SP display update.
    const body = Buffer.alloc(SP_UPDATE_BODY_BYTES);
    body[0] = SP_UPDATE_SUBTYPE;
    body.writeUInt16LE(integer(sp, 'sp', 0, 0xffff), 4);
    return { proto: LEARN_SKILL_OPCODE, body };
}

function buildXpLossMessage({ amount = 0, sender = 'System' } = {}) {
    // S2C 0x33 subtype 0x8a: "You lost <n> XP." followed by the sender name,
    // both NUL-terminated. Capture 190213 t=436.324:
    // 8a + "You lost 31385 XP.\0" + "System\0".
    const text = `You lost ${integer(amount, 'amount', 0, 0xffffffff)} XP.`;
    return { proto: 0x33, body: Buffer.concat([
        Buffer.from([0x8a]), Buffer.from(text, 'ascii'), Buffer.from([0]),
        Buffer.from(sender, 'ascii'), Buffer.from([0])]) };
}

function buildLearnSkill({ level = 1, row = 1, sp = 0, fee = 0 } = {}) {
    // S2C 0x61 learn reply: 01 <level u8> <row u16> <sisa SP u32> <u16 0>
    // <fee u32>. Four captured exchanges pin the offsets: (Lv10,row1558,SP12,
    // fee3000), (Lv11,1538,10,3000), (Lv12,1948,8,3000), (Lv13,1581,17,4320).
    const body = Buffer.alloc(LEARN_SKILL_BODY_BYTES);
    body[0] = 1;
    body[1] = integer(level, 'level', 1, 0xff);
    body.writeUInt16LE(integer(row, 'row', 1, 0xffff), 2);
    body.writeUInt32LE(integer(sp, 'sp', 0, 0xffffffff), 4);
    body.writeUInt32LE(integer(fee, 'fee', 0, 0xffffffff), 10);
    return { proto: LEARN_SKILL_OPCODE, body };
}

function loadNpcCatalog(sceneName) {
    const scene = SCENES[sceneName];
    if (!scene) return null;
    // spawnCatalog is the per-zone spawn list (npcs + devices); npcCatalog is
    // the older npcs-only file the first Pirke fixtures were built from.
    const file = scene.spawnCatalog ?? scene.npcCatalog;
    if (!file) return null;
    return JSON.parse(fs.readFileSync(path.join(CATALOG_DIR, file), 'utf8'));
}

// The recorded zone script (script/zone/tutorial_map.gm InitZone) calls
// SetObjectActivate(key, 0) for 52 tutorial objects before the player loads the
// zone. The recorded server (captures/sesi-referensi, t=1.289) mirrors
// that with the spawn packet itself: its map-36 entry burst carries 38 of the
// 48 [NPC/MOB] rows and 75 of the 118 [DEVICE Info] rows -- exactly the catalog
// minus the InitZone-off set (10 mob-key rows incl. 'Boss' spelled as 'BOSS' in
// the MIF, 43 devices; the .evt-only '@Tutorial_W_D2@' and the two None_Key BG
// rows are not in the same counting). The scene handlers later spawn the
// missing creatures on demand (Kasias x3 at Z36_Event003 t=44.826, PotPalor at
// t=25.643, BOSS/BloodKnight at EF_Scene07 t=241.074).
let tutorialInitOff;
function loadTutorialInitOff() {
    if (tutorialInitOff !== undefined) return tutorialInitOff;
    try {
        const driver = JSON.parse(fs.readFileSync(path.join(CATALOG_DIR, 'tutorial-driver.json'), 'utf8'));
        tutorialInitOff = new Set(driver.initOff.map(key => key.toLowerCase()));
    } catch {
        tutorialInitOff = null; // driver spec missing -> no filter (lab pre-tutorial behavior)
    }
    return tutorialInitOff;
}

let npcStats;
function loadNpcStats() {
    // The heva_npc rows of the lab's own catalog (level, hit points). The live
    // spawn frame carries the creature's level and maximum hit points, so the
    // client knows what it is looking at.
    if (npcStats === undefined) {
        try {
            npcStats = JSON.parse(fs.readFileSync(
                path.join(CATALOG_DIR, 'npc-stats.json'), 'utf8')).rows ?? {};
        } catch (error) {
            npcStats = {};
        }
    }
    return npcStats;
}

function headingDegreesToRaw(degrees) {
    if (!Number.isFinite(degrees)) throw new TypeError('heading must be a finite number');
    // Live-verbatim (sesi-referensi t379): the original server
    // writes the MIF heading number into the packed 9-bit field unchanged --
    // Chico cannon 195.00 -> raw 195, arrow 264.00 -> 264, Tar 284.00 -> 284,
    // cannon 25.50 -> 26. The old degrees/360*512 scaling rotated every
    // spawn (195 became 277), which is why cannons faced the wrong way.
    const normalized = ((degrees % 360) + 360) % 360;
    return Math.round(normalized) % 512;
}

function buildDeviceSpawn({ templateIndex, entityId, position, fieldC = templateIndex, tail = 0 }) {
    // Native 0x4d9a63 reads a 15-byte body: u16 @+0 aux/echo, 8-byte packed
    // position, u16 world object id @+0xa, u16 @+0xc, u8 @+0xe. The handler's
    // direct factory call (0x4d9aef, arg4=2, arg5=1) passes u16 @+0xc as the
    // factory ROW (0x508df0 arg2) and u16 @+0 as arg1 (echo): a zero row makes
    // 0x508df0 bail at `cmp ax,si`, which is why the earlier fieldC=0 spawns
    // never reached the world registry (NATIVE-WORLD.md §8.5/§8.6). Both fields
    // therefore default to the device-table row; callers pass fieldC
    // explicitly only for the u16 experiments.
    const body = Buffer.alloc(DEVICE_SPAWN_BYTES);
    body.writeUInt16LE(integer(templateIndex, 'templateIndex', 1, 0xffff), 0);
    packPosition(position).copy(body, 2);
    body.writeUInt16LE(integer(entityId, 'entityId', 1, 0xffff), 10);
    // fieldC 0 is the live tutorial value (cannons/water/step spawns):
    // those fixture frames render and launch in the client, so the range
    // starts at 0; the default above still mirrors the row for generated
    // zones whose catalogs carry no fieldC.
    body.writeUInt16LE(integer(fieldC, 'fieldC', 0, 0xffff), 12);
    body.writeUInt8(integer(tail, 'tail', 0, 0xff), 14);
    return { proto: 0x3f, body };
}

function buildEntitySpawn({ entityId, templateIndex, position, level, hitPoints, stat }) {
    // Native 0x4ddda4 reads a 55-byte body: u16 world id, packed position,
    // interaction fields, a second packed position at +0x29 and the heva_NPC
    // row (u16) at +0x31. 0x48819e creates the entity when the id is free and
    // 0x4fd426 resolves the row through the 0x78C33C creature table.
    //
    // The live frame also carries the creature's own statistics. The lab used
    // to write the "no statistics" placeholder 100000/100000 with 1 hit point
    // and no level, so the client drew an empty hit point bar and printed
    // "Lv0" for every creature the lab spawned -- a level 0 passive thing the
    // character does not treat as a monster, which is why every skill answered
    // "you need a target" even with the creature standing next to it.
    //
    // Measured byte-for-byte against the live captures: Devil Stone Statue
    // (captures/sesi-referensi.txt t=44.826, row c001=448) packs
    // current and maximum hit point as u32 at body+0x0f and body+0x13 (equal
    // 8834 at spawn), the creature's level u8 at body+0x17 (58 for row 448,
    // 0xff for the priest-row a00f whose level 499 clamps) and the constant
    // i32 -2 at body+0x18 for monsters (the priest body keeps 0), then zeros
    // through the duplicated packed position at +0x29. Non-monster rows carry
    // the constant 100000 hit points on the wire (live Irise row 2004 sends
    // 100000 though the heva_npc column holds 759019). The earlier lab layout
    // wrote those same values one byte later (u16 at +0x10/+0x14 behind a
    // placeholder hitByte, level echoed shifted left by eight at +0x16), so
    // the client decoded each hit point pool 256x too large and held the
    // target hit-point bar full for the whole fight no matter how often the
    // 0x66 damage frames subtracted from it.
    const stats = loadNpcStats()[String(templateIndex)] ?? {};
    // Templates absent from the heva_npc stats (BG scenery rows such as
    // the wyvern pair 3004/3005) carry the live level byte 0xff on the
    // wire (live 4005/4006 bodies: 100000 hp, level 255, flag 0); the lab
    // used to send 0 there, one of the remaining bytes where lab BG
    // spawns differed from live.
    const creatureLevel = Math.min(255, level ?? stats.level
        ?? (Object.keys(stats).length === 0 ? 255 : 0));
    const points = hitPoints !== undefined
        ? Math.min(0xffffff, hitPoints)
        : (stats.monster ? Math.min(0xffffff, stats.hp ?? 100000) : 100000);
    const body = Buffer.alloc(ENTITY_SPAWN_BYTES);
    body.writeUInt16LE(integer(entityId, 'entityId', 1, 0xffff), 0);
    packPosition(position).copy(body, 2);
    body.writeUInt16LE(0, 0xa);
    body.writeUInt16LE(220, 0xc); // referensi pembanding constant (town 0x42 bodies)
    body.writeUInt8(0, 0xe);
    body.writeUInt32LE(points, 0xf);             // current hit points
    body.writeUInt32LE(points, 0x13);            // maximum hit points
    body.writeUInt8(creatureLevel, 0x17);        // level u8
    // Monsters carry the constant -2 here; NPC/non-creature rows keep 0
    // (live statue/Kasias bodies fe ff ff ff vs the priest body 00 00 00 00).
    // Callers may override with `stat`: on the Qeon client -2 spawns are
    // NOT lockable with Z (user-verified on tutorial wyverns 449/450,
    // 9-10 Des) while -1 spawns are (Kasias lazy spawns, practice dummy),
    // so the lab scene builders pass -1 for monster rows. Builds differ;
    // -1 is the verified-hostile relation for this client.
    body.writeInt32LE(stat !== undefined ? stat : (stats.monster ? -2 : 0), 0x18);
    packPosition(position).copy(body, 0x29);
    body.writeUInt16LE(integer(templateIndex, 'templateIndex', 1, 0xffff), 0x31);
    return { proto: 0x42, body };
}

function buildEntityMove({ entityId, proto = 0x19, position }) {
    // S2C 0x19 (handler 0x4e4063) places one entity at a packed position:
    // body+0 is the world id, body+2 the packed position (unpacked by
    // 0x4d9463), then 0x482230 snaps the height through the terrain function
    // and moves the object. Unlike 0x46/0x48/0x49, which bail out on type 9
    // (the local player class 0x6e9464), 0x19 explicitly handles type 9, so it
    // is the one the lab can use for same-zone launches (Avalon cannons, Marimo
    // tornado gates). A second 0x15 zone entry inside a loaded zone trips
    // AObjManager.cpp:415 (m_listObject.IsEmpty()), so the destination has to
    // be delivered as a position update instead of a zone reload.
    const body = Buffer.alloc(10);
    body.writeUInt16LE(integer(entityId, 'entityId', 1, 0xffff), 0);
    packPosition(position).copy(body, 2);
    return { proto, body };
}

function buildDeviceLink({ characterId, deviceId, start, end }) {
    // S2C 0x5e (handler 0x4dbbda, AClientNetRecv.cpp) -- LINK_TO_DEVICE.
    // The native handler asserts a 26-byte logical frame
    // (m_kRecv.m_kHeader.m_nSize == sizeof(tNetPos) + sizeof(fsv_LINK_TO_DEVICE)),
    // so the body is 20 bytes: u16 character id, u16 device id, packed start
    // position, packed end position. It resolves both ids in the world manager
    // (0x41db53 / 0x4120a0), reads the device row's impact type (row+2) and
    // jump power (row+4), then 0x48263e starts the client-side jump arc between
    // the two positions. This is the authentic cannon/trampoline mechanism;
    // 0x19 only snaps a position and cannot animate the launch.
    const body = Buffer.alloc(20);
    body.writeUInt16LE(integer(characterId, 'characterId', 1, 0xffff), 0);
    body.writeUInt16LE(integer(deviceId, 'deviceId', 1, 0xffff), 2);
    packPosition(start).copy(body, 4);
    packPosition(end).copy(body, 12);
    return { proto: 0x5e, body };
}

function buildClientScriptCall({ name, position, objectId = 0xffff }) {
    // S2C 0x6c (handler 0x4dbdb3 via stub 0x4d1f77, AClientNetRecv.cpp) --
    // RUN_CLIENT_SCRIPT, the packet the server zone script's
    // RunClientScript(hZone, "<mif key>", "Z36_EventNNN") produces. The native
    // handler reads a u16 object id at body+0 (resolved through the world
    // manager, 0x4120a0), falls back to the packed position at body+5 when the
    // id is unknown, reads the NUL-terminated function name at body+0xd via the
    // message cursor (0x627206) and calls it in the "scenario" script module
    // (0x4cfc01): scenario.<name>(hObj, fX, fY, fZ, fRotY). Only names starting
    // with "CVC_V" hit the extra tutorial-zone gate, so Z36_* call freely.
    // Layout verified at runtime 19 Oct 2026 (run qeon/artifacts/tutorial-scene-01):
    // objectId 0xffff, position of Key_Eff_M1_DemonGate, name "Z36_Event002"
    // plays the full letterboxed cutscene (event camera + the
    // conversation\DUNGEON\tutorial\turorial_scn02_text0N.cvt dialogue); the
    // byte-for-byte frame is pinned in qeon/fixtures/world-tutorial-0x6c.json.
    if (typeof name !== 'string' || name.length === 0) {
        throw new TypeError('client script name must be a non-empty string');
    }
    if (name.includes('\0') || Buffer.byteLength(name, 'latin1') > 0x40) {
        throw new RangeError('client script name must be <= 64 bytes without NUL');
    }
    const body = Buffer.alloc(13 + name.length + 1);
    body.writeUInt16LE(integer(objectId, 'objectId', 1, 0xffff), 0);
    packPosition(position).copy(body, 5);
    body.write(name, 13, 'latin1');
    return { proto: 0x6c, body };
}

function buildZonePause(mode, flag = 0xff) {
    // S2C 0x22 (byte[0x4d22f6+0x22] -> stub 0x4d1f83 -> handler 0x4d95b0):
    // RUN_ZONE_PAUSE / SetPause(hZone, ...) in the recorded zone script. The
    // handler is four instructions -- it reads a u32 at body+0 and a u8 at
    // body+4 and forwards both to the zone manager ([0x78c338] -> 0x4963db).
    // Live capture captures/sesi-referensi shows both values:
    // t=2.939 `04000000ff` right after the 0x6c scene call (EF_Scene02 does
    // RunClientScript + SetPause(hZone, 1)) and t=6.708 `00000000ff` right
    // after the client's own C2S 0x01 at the scene end, which is the .gm's
    // On_EventEnd -> SetPause(hZone, 0). So mode 4 = paused/cutscene, 0 = run.
    const body = Buffer.alloc(5);
    body.writeUInt32LE(integer(mode, 'mode', 0, 0xffffffff), 0);
    body.writeUInt8(integer(flag, 'flag', 0, 0xff), 4);
    return { proto: 0x22, body };
}

// Lab scene spawns override the monster stat to -1: on the Qeon client
// the live-parity -2 is not Z-lockable (user-verified on tutorial
// wyverns), while -1 is (Kasias lazy spawns). Non-monster rows keep the
// builder default via undefined.
function labHostileStat(templateIndex) {
    return loadNpcStats()[String(templateIndex)]?.monster ? -1 : undefined;
}

function buildSceneNpcSpawns(sceneName) {
    const catalog = loadNpcCatalog(sceneName);
    if (!catalog) return [];
    const initOff = loadTutorialInitOff();
    // The filter is tutorial-scoped: the driver spec's InitZone list only names
    // tutorial-map objects, so other zones must not lose catalog rows whose key
    // happens to collide (none do, but the scoping keeps the rule explicit).
    const scoped = sceneName === 'tutorial' && initOff;
    return catalog.npcs
        // Live entry/re-entry bursts (sesi-referensi) ship 38 of
        // the 48 MIF rows: the 8 initOff mobs plus the BG wyvern pair
        // seq8/9 at (13824,10274), which live never spawns at either entry.
        // Sending that pair put a second fire-breathing wyvern in the
        // Wyvern King arena (user report 9 Des). The BG LINK templates
        // (3004) that live also spawns render as a second wyvern model in
        // the lab client, so they stay out of the lab bursts entirely.
        // The 3005 partners stay out too: the scene06 client script
        // places its own copies at the same spots, so a server spawn per
        // point doubled every arena wyvern visible from the foot route
        // (run 114727: server sent exactly one 3005 per point, client
        // still drew two at two of the three points). The gate-warp
        // burst (explicit npc list) still sends them; after that
        // re-entry the script copies from before the warp are gone.
        .filter(npc => (!scoped || !(npc.key && initOff.has(String(npc.key).toLowerCase())))
            && !(scoped && (npc.seq === 8 || npc.seq === 9))
            && !(scoped && npc.templateIndex === 3004)
            && !(scoped && npc.templateIndex === 3005))
        .map(npc => buildEntitySpawn({
        entityId: ENTITY_ID_BASE + npc.seq,
        templateIndex: npc.templateIndex,
        stat: labHostileStat(npc.templateIndex),
        position: { x: Math.round(npc.x), y: Math.round(npc.height), z: Math.round(npc.z),
                    heading: headingDegreesToRaw(npc.headingDegrees) },
    }));
}

function buildSceneMobSpawns(sceneName) {
    // Roaming enemies live in the MIF's [REGEN Point] pools, not in [NPC/MOB]
    // (that list is static NPCs, gather nodes and boxes). Each pool entry is
    // one spawn placed near its pool position; ids stay in the 2100+ range.
    // The MIF only gives the pool centre + radius (the original server
    // scattered the entries inside it), so the lab spreads them on a
    // deterministic golden-angle spiral: same bytes on every run, and a
    // stacked pool (all entries on the centre, i.e. inside the player) becomes
    // visible around the arrival point.
    const catalog = loadNpcCatalog(sceneName);
    if (!catalog || !Array.isArray(catalog.mobs)) return [];
    return catalog.mobs.map(mob => {
        const angle = ((mob.poolIndex ?? 0) + 1) * 2.399963229728653;
        const reach = Math.min((mob.radius || 400) * 0.35, 240);
        const distance = reach * Math.sqrt((((mob.poolIndex ?? 0) % 4) + 1) / 4);
        return buildEntitySpawn({
            entityId: MOB_ID_BASE + mob.seq,
            templateIndex: mob.row,
            stat: labHostileStat(mob.row),
            position: { x: Math.round(mob.x + distance * Math.cos(angle)),
                        y: Math.round(mob.height),
                        z: Math.round(mob.z + distance * Math.sin(angle)),
                        heading: 0 },
        });
    });
}

function buildSceneDeviceSpawns(sceneName) {
    // The zone's own [DEVICE Info] placements (MIF): gates, cannons, tornado
    // gates, BG_PLAN props. The original server re-created these on every zone
    // load, so a [Potal] warp must carry them again.
    const catalog = loadNpcCatalog(sceneName);
    if (!catalog || !Array.isArray(catalog.devices)) return [];
    const initOff2 = loadTutorialInitOff();
    const scopedDevices = sceneName === 'tutorial' && initOff2;
    return catalog.devices
        .filter(device => !scopedDevices || !(device.key && initOff2.has(String(device.key).toLowerCase())))
        .map(device => buildDeviceSpawn({
        templateIndex: device.row,
        entityId: device.worldId,
        position: { x: Math.round(device.x), y: Math.round(device.y), z: Math.round(device.z),
                    heading: headingDegreesToRaw(device.headingDegrees) },
    }));
}

function logicalFrame({ proto, body }) {
    integer(proto, 'proto', 1, 0x3ff);
    if (!Buffer.isBuffer(body) || body.length + 6 > 4095) throw new RangeError('invalid lab body size');
    const frame = Buffer.alloc(body.length + 6);
    frame.writeUInt16LE(frame.length);
    frame.writeUInt16LE(proto, 2);
    body.copy(frame, 6);
    return frame;
}

/**
 * S2C obfuscation + writer from the pure codec module (Fase 2c); no legacy
 * boot. encodePackets stubs Math.random like the fixture generator.
 */
const codec = require('./wire_tables.cjs');

const { ProtocolWriter } = codec;

async function encodePackets(packets) {
    // Invoked by the CLI/tests/worker; same construction as the fixture
    // generator: stubbed randoms, logical validation, obfuscated wire.
    const savedRandom = Math.random;
    try {
        Math.random = () => 0; // Stable fixture random fields, not a live codec policy.
        return Buffer.concat(packets.map(packet => {
            logicalFrame(packet); // Reject oversized/malformed input before encoding.
            const writer = new ProtocolWriter(packet.proto);
            writer.writeBytes([...packet.body]);
            return writer.getBuffer();
        }));
    } finally {
        Math.random = savedRandom;
    }
}

async function replyWorker() {
    // Persistent JSON-lines worker for qeon/tools/interactive_server.py: each
    // stdin line is one generated-reply request, each stdout line one encoded
    // reply over the response_hex field. Kinds:
    //   "use"      -> item-use answer (0x50 effect + the container 0x16 blobs)
    //   "purchase" -> qash-shop buy (0x01 balance push + the container blob)
    //   "additem"  -> native acquisition (0x01 balance push + 0x54 subtype 5)
    //   "entry"    -> [Potal] warp: destination zone entry core for the
    //                 interactive server (0x15 spawn .. 0x01 cash push)
    // "additem" mirrors the client's own routing: 0x4e9b10 decides between the
    // cash wrapper and AInventory from the client's item-table IsCashItem byte,
    // then notifies and refreshes that window.
    const readline = require('node:readline');
    const rl = readline.createInterface({ input: process.stdin, terminal: false });
    const respond = result => process.stdout.write(`${JSON.stringify(result)}\n`);
    for await (const line of rl) {
        if (!line.trim()) continue;
        try {
            const request = JSON.parse(line);
            if (request.warmup) {
                codec.tables; // Static tables load on require; keep the reply warm.
                respond({ ok: true, warmup: true });
                continue;
            }
            if (request.kind === 'encode') {
                // Generic S2C encoder for bodies built outside this file
                // (the lab persistence builds the 0x12 character list in
                // Python so the record layout has one owner).
                if (!Array.isArray(request.frames) || request.frames.length === 0) {
                    throw new Error('encode requires a non-empty frames array');
                }
                const packets = request.frames.map(frame => ({
                    proto: frame.proto, body: Buffer.from(frame.body_hex, 'hex') }));
                const wire = await encodePackets(packets);
                respond({ ok: true, kind: 'encode', frames: packets.length,
                          response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'use' || request.kind === 'equip') {
                // "equip" (costume/pet) answers like "use" but keeps the item:
                // the caller passes the slot's *current* entry, so the 0x50
                // effect frame writes that same entry back into the container.
                // A costume also carries `appearance`, which appends the 0x10
                // char-info frame that drives the client's worn-costume state.
                const options = { ...request };
                // The action bar is server state too: a use that consumed an
                // item pushes the bar again (0x16 subtype 0xe2) and the
                // subtype-0 sync so the client redraws the new stack count.
                if (request.barCounts) {
                    const spec = readQuickSlots(QUICK_SLOTS_PATH);
                    options.barBody = buildQuickSlotBar(spec, request.barCounts).body.toString('hex');
                    if (!request.sync && request.barSync !== false) {
                        options.syncBody = buildBagSync().body.toString('hex');
                    }
                }
                const reply = buildUseReply(options);
                const frames = reply.frames.slice();
                if (request.appearance !== undefined) {
                    frames.push(buildAppearanceUpdate({ appearance: request.appearance,
                                                        spawnBody: request.spawnBodyHex }));
                }
                // A bag-page use changes which pages exist, and subtype 3 only
                // copies the blob: the sync frame rebuilds the bag grid so the
                // new page renders without an extra bag-icon click.
                if (request.sync) frames.push(buildBagSync());
                const wire = await encodePackets(frames);
                respond({ ok: true, kind: request.kind, frames: frames.length,
                          response_hex: wire.toString('hex'),
                          actor_id: reply.actorId, type: reply.type, content: reply.content,
                          container: reply.container, slot: reply.slot,
                          appearance: request.appearance });
                continue;
            }
            if (request.kind === 'refuse') {
                // A use whose effect cannot apply: the short 0x50 frame plus
                // the message the client prints. The item stays in the bag.
                const refusal = buildUseRefusal(request);
                const wire = await encodePackets(refusal.frames);
                respond({ ok: true, kind: 'refuse', frames: refusal.frames.length,
                          response_hex: wire.toString('hex'), type: refusal.type });
                continue;
            }
            if (request.kind === 'move') {
                // Click-to-move inside one container: no effect frame, only the
                // container blob(s) (+ the bag sync when the caller asks for it).
                const { wire, reply } = await buildMoveReplyWire(request);
                respond({ ok: true, kind: 'move', frames: reply.frames.length,
                          response_hex: wire.toString('hex'), container: reply.container });
                continue;
            }
            if (request.kind === 'drop') {
                // Drop-to-ground: post-drop blob for the named container plus
                // the optional S2C 0x44 ground-item spawn.
                const { wire, reply } = await buildDropReplyWire(request);
                respond({ ok: true, kind: 'drop', frames: reply.frames.length,
                          response_hex: wire.toString('hex'), container: reply.container,
                          ground: reply.ground !== null });
                continue;
            }
            if (request.kind === 'delete') {
                // Trash-bin delete (C2S 0x51 cmd 5): container re-assert only.
                const { wire, reply } = await buildDeleteReplyWire(request);
                respond({ ok: true, kind: 'delete', frames: reply.frames.length,
                          response_hex: wire.toString('hex'), container: reply.container });
                continue;
            }
            if (request.kind === 'loot') {
                // Ground pickup: 0x45 despawn for the picker ids plus either
                // the money sync (0x51 28 B, tutorial gold bundles) or one
                // native 0x54 subtype-5 AddItem per looted item.
                const { wire, reply } = await buildLootReplyWire(request);
                respond({ ok: true, kind: 'loot', frames: reply.frames.length,
                          response_hex: wire.toString('hex'), removed: reply.objectIds });
                continue;
            }
            if (request.kind === 'additem') {
                const item = request.item ?? {};
                const nextCash = Math.max((request.cash ?? 0) - (request.price ?? 0), 0);
                const frames = [buildCashInfo({ cash: nextCash, point: request.point, pcbang: request.pcbang }),
                                buildItemPacket({ slot: request.slot,
                                                  value8: (item.count ?? 1) << 16, ...item })];
                const wire = await encodePackets(frames);
                respond({ ok: true, kind: 'additem', response_hex: wire.toString('hex'),
                          cash: nextCash, granted: (request.cash ?? 0) >= (request.price ?? 0) });
                continue;
            }
            if (request.kind === 'device-link') {
                // Native launcher: hand both positions to the client so it runs
                // the scripted jump arc instead of snapping the player.
                // The native handler 0x4dbbda sets the input-lock bits
                // 0x30000 on the character ([char+0x1b0]); the landing code
                // clears only 0x10000, so 0x20000 would keep every action gate
                // (`test [char+0x1b0], 0x30000`) closed. Opcode 0x46 (stub
                // 0x4d1cad -> handler 0x4d9d0c) clears 0x20000 and also skips
                // the position write while the character state is 9 (jump), so
                // the original server echoes the landing with 0x46 right after
                // 0x5e: the lock clears and the arc keeps playing.
                const characterId = request.characterId ?? 1;
                const frames = [buildDeviceLink({ characterId,
                                                  deviceId: request.deviceId,
                                                  start: request.start, end: request.end })];
                if (request.followMove !== false) {
                    frames.push(buildEntityMove({ entityId: characterId, proto: 0x46,
                                                  position: request.end }));
                }
                const wire = await encodePackets(frames);
                respond({ ok: true, kind: 'device-link', proto: frames[0].proto,
                          frames: frames.length, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'entity-move') {
                // Same-zone position update (C2S-style 0x48/0x46 body) used by
                // the lab launchers: cannons and Marimo tornado gates move the
                // player inside the loaded zone instead of reloading it.
                const frame = buildEntityMove({ entityId: request.entityId ?? 1,
                                                 proto: request.proto ?? 0x19,
                                                 position: request.position });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'entity-move', proto: frame.proto,
                          response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'client-script') {
                // Tutorial driver: the recorded server zone script's
                // RunClientScript(hZone, "<object>", "<name>") is delivered as
                // S2C 0x6c (handler 0x4dbdb3): the client looks the object id up
                // in its world manager (falling back to the packed position) and
                // calls scenario.<name>(hObj, x, y, z, rotY) in its own script
                // module. Verified end to end in qeon/artifacts/tutorial-scene-01
                // (Z36_Event002 played the full SCN02 cutscene).
                const frame = buildClientScriptCall({ name: request.name,
                                                      position: request.position,
                                                      objectId: request.objectId ?? 0xffff });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'client-script', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'zone-pause') {
                // The 0x22 half of a recorded scene handler: 0x6c starts the
                // client script, 0x22 tells the zone to hold (mode 4) or run
                // again (mode 0) -- see buildZonePause for the capture evidence.
                const frame = buildZonePause(request.mode ?? 4, request.flag ?? 0xff);
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'zone-pause', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'message') {
                // S2C 0x33: the server message dispatcher. Subtype 0x08 shows a
                // tutorial tip by its id (the handler reads the ASCII string and
                // looks it up in the tip table's name map).
                const frame = buildServerMessage({ subtype: request.subtype ?? 0,
                                                   name: request.name ?? '',
                                                   objectId: request.objectId ?? 0,
                                                   value: request.value ?? 0 });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'message', proto: frame.proto, frames: 1,
                          subtype: frame.body[6], bytes: frame.body.length,
                          response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'object-activate') {
                // SetObjectActivate: the recorded zone script turns boxes,
                // arrows, gates and monsters on and off by their MIF key, and
                // the client needs the object's world id to switch it.
                const frame = buildObjectActivate({ objectId: request.objectId,
                                                    state: request.state ?? 1 });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'object-activate', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'object-status') {
                // S2C 0x3d: periodic object-status sync (TU_Step platform).
                const frame = buildObjectStatus({ objectId: request.objectId,
                                                  state: request.state ?? 3,
                                                  flags: request.flags ?? 0 });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'object-status', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'ground-item') {
                // S2C 0x44: one ground item, either a bag drop or a tutorial
                // kill's ground loot (position passed as the packed 8-byte hex
                // the body wants, item as the AInventory key triple).
                const frame = buildGroundItem({ position: request.position,
                                                item: request.item,
                                                objectId: request.objectId,
                                                serial: request.serial,
                                                flag: request.flag });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'ground-item', proto: frame.proto,
                          frames: 1, objectId: request.objectId,
                          response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'object-remove') {
                // S2C 0x45: a dense u16 id list the client deletes from the
                // object registry (ground pickers hidden by pickup, and the
                // baked sibling NPC a scene is about to replace -- live
                // 76.717 removed crystal 4016 right before the crystal 0x42).
                const frame = buildGroundRemove({ objectIds: request.objectIds });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'object-remove', proto: frame.proto,
                          frames: 1, removed: (request.objectIds ?? []).length,
                          response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'container-sync') {
                // S2C 0x51 records: [container][slot][entry] -- the clone
                // worn (11) / storage (0x0d) sync and equip answers (see
                // buildContainerSync). Records may be plain items or
                // verbatim entryHex for clone unique instances.
                const frames = buildContainerSync({ records: request.records ?? [] });
                const wire = await encodePackets(frames);
                respond({ ok: true, kind: 'container-sync', proto: CONTAINER_SYNC_OPCODE,
                          frames: frames.length, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'clone-spawn') {
                // S2C 0x7a: one clone creature placed in the zone (see
                // buildCloneSpawn). Position is the packed 8-byte hex the
                // client reports; the entry is the worn slot-0 entry.
                const frame = buildCloneSpawn({ cloneId: request.cloneId,
                                                ownerId: request.ownerId,
                                                position: request.position,
                                                entry: request.entry ?? null,
                                                entryHex: request.entryHex ?? null });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'clone-spawn', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'exp') {
                // Kill reward: 0x5a carries the character's new total EXP.
                const frame = buildExpGain({ total: request.total });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'exp', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'levelup') {
                const frame = buildLevelUp(request);
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'levelup', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'learn-skill') {
                const frame = buildLearnSkill(request);
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'learn-skill', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'sp') {
                const frame = buildSpUpdate(request);
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'sp', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'xp-loss') {
                const frame = buildXpLossMessage(request);
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'xp-loss', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'damage') {
                // One combat hit (S2C 0x4e). The client subtracts the damage
                // from the target's own HP and draws the floating number, so the
                // caller clamps the value to the remaining HP and flags the
                // killing blow.
                const frame = buildDamage({ attackerId: request.attackerId,
                                            targetId: request.targetId,
                                            flags: request.flags ?? 0,
                                            damage: request.damage });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'damage', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'skill-impact') {
                // S2C 0x62: the cast swing replays on the caster (live layout
                // [skill id][actor][flag] — see buildSkillImpact).
                const frame = buildSkillImpact({ skillId: request.skillId,
                                                 actorId: request.actorId,
                                                 flags: request.flags });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'skill-impact', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'skill-target-cast') {
                // S2C 0x63: the opening frame of a targeted cast (see
                // buildSkillTargetCast); the 0x68 [actor] flag and the
                // 0x66 hit follow it in the same batch.
                const frame = buildSkillTargetCast({ skillId: request.skillId,
                                                     actorId: request.actorId,
                                                     targetId: request.targetId,
                                                     hit: request.hit ?? 0 });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'skill-target-cast', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'skill-cast-end') {
                // S2C 0x6a: conclude the caster's action (~2.5 s after the
                // impact in live; see buildSkillCastEnd).
                const frame = buildSkillCastEnd({ actorId: request.actorId });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'skill-cast-end', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'skill-damage') {
                // S2C 0x66: the hit of a skill (victim, attacker, skill id,
                // hit index, damage). The client validates body+4 as the
                // attacker's own AListSkill id (see buildSkillDamage).
                const frame = buildSkillDamage({ attackerId: request.attackerId,
                                                 targetId: request.targetId,
                                                 skillId: request.skillId,
                                                 damage: request.damage,
                                                 flags: request.flags ?? 0,
                                                 statusMask: request.statusMask ?? 0,
                                                 extended: request.extended ?? false,
                                                 mirrorMask: request.mirrorMask ?? false });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'skill-damage', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'player-stats') {
                // S2C 0x56: the caster's own hp/mp sync (see buildPlayerStats).
                const frame = buildPlayerStats({ actorId: request.actorId,
                                                 hp: request.hp,
                                                 mp: request.mp });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'player-stats', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'skill-settle') {
                // S2C 0x67: reset the actor's skill action to idle (see
                // buildSkillSettle).
                const frame = buildSkillSettle({ actorId: request.actorId });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'skill-settle', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'entity-spawn') {
                // S2C 0x42: one entity placed in the loaded zone. The lab uses
                // it for the practice dummy the tutorial map has no close
                // monster for; the client resolves the heva_NPC row itself.
                const frame = buildEntitySpawn({ entityId: request.entityId,
                                                 templateIndex: request.templateIndex,
                                                 position: request.position,
                                                 stat: request.stat });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'entity-spawn', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'device-spawn') {
                // S2C 0x3f: one [DEVICE Info] object placed in the loaded zone.
                // The tutorial driver uses it when an InitZone-off visual
                // device (portal, arrow, gate) switches on for the first time
                // and the lab entry burst never carried it, so the following
                // 0x6a activation finds a client object to turn on.
                const frame = buildDeviceSpawn({ templateIndex: request.templateIndex,
                                                 entityId: request.entityId,
                                                 position: request.position,
                                                 fieldC: request.fieldC,
                                                 tail: request.tail });
                const wire = await encodePackets([frame]);
                respond({ ok: true, kind: 'device-spawn', proto: frame.proto,
                          frames: 1, response_hex: wire.toString('hex') });
                continue;
            }
            if (request.kind === 'entry') {
                // Server-driven zone change for the interactive [Potal] warp and
                // the warp-item (tutorial skip) use: destination entry core (0x15
                // spawn -> containers -> 0x23 ready -> 0x01 cash) plus the zone
                // catalog's devices and NPC/mob spawns, with the caller's live
                // wallet. The destination may be named by scene key or by its
                // zone-table name (heva_itemetc 워프할 존 ID). npcs/devices may be
                // passed explicitly to override the catalog.
                const sceneName = request.scene ?? (request.mapId !== undefined
                    ? sceneNameForMapId(request.mapId) : sceneNameForZone(request.zone));
                const scene = sceneName ? SCENES[sceneName] : null;
                if (!scene) throw new Error(`unknown scene ${request.scene ?? request.zone ?? request.mapId}`);
                // stats:true opts into the live character head values from
                // the char template (level/job/hp/mp plus the head block),
                // so a generated entry that makes the client rebuild its
                // character object does not reset it to the level-1
                // defaults (user report 9 Des: Lv1 novice after Ignore).
                // Head-only on purpose: copying the full template record
                // blocks (Blok1 0x170.. / Blok2 0x620..) crashes the Qeon
                // client at render after resume (REA: SetPart attaches
                // type7 parts 2331-2334 from Blok1 fragments; the lab
                // archive build itself crashed resolving skill 2334).
                // Worn-gear/slot tables need a per-entry bisect via
                // --char-tables, not a bulk clone (NATIVE-ROAMING.md).
                const entryStats = request.stats === true
                    ? { ...charStatsFor(CHAR_TEMPLATE_PATH), patches: [] }
                    : (request.stats && typeof request.stats === 'object'
                        ? request.stats : null);
                const entryQuickSlots = request.quickSlots === true
                    ? readQuickSlots(QUICK_SLOTS_PATH)
                    : (request.quickSlots && typeof request.quickSlots === 'object'
                        ? request.quickSlots : null);
                const frames = buildZoneEntry({ scene, sceneName,
                                                gold: request.gold, cash: request.cash,
                                                items: request.items ?? [], headers: request.headers,
                                                devices: request.devices, npcs: request.npcs,
                                                mobs: request.mobs, position: request.position,
                                                level: request.level, stats: entryStats,
                                                quickSlots: entryQuickSlots, name: request.name,
                                                characterId: request.characterId });
                const wire = await encodePackets(frames);
                const entityFrames = frames.filter(frame => frame.proto === 0x42);
                const mobCount = entityFrames.filter(frame => frame.body.readUInt16LE(0)
                    >= MOB_ID_BASE).length;
                respond({ ok: true, kind: 'entry', scene: sceneName, mapId: scene.mapId,
                          frames: frames.length,
                          devices: frames.filter(frame => frame.proto === 0x3f).length,
                          npcs: entityFrames.length - mobCount,
                          mobs: mobCount,
                          response_hex: wire.toString('hex') });
                continue;
            }
            const { wire, reply } = await buildPurchaseReplyWire(request);
            respond({ ok: true, response_hex: wire.toString('hex'),
                      cash: reply.cash, granted: reply.granted, container: reply.container });
        } catch (error) {
            respond({ ok: false, error: error.message });
        }
    }
}

async function rewriteTransferPort(fixture, port) {
    // The base transfer response (opcode 0x0f) carries the follow-up world
    // port as a u16 at body+0 (0xc350 = 50000) followed by the lab transfer
    // value, seed and NUL-terminated loopback host. The client dials that port
    // instead of the launcher argument, so a probe on another port must rewrite
    // it before the fixture is used. Re-encode the patched logical frame with
    // the same wire writer so response_hex stays valid.
    let patched = 0;
    for (const step of fixture) {
        const logical = step.response_logical_hex;
        if (typeof logical !== 'string') continue;
        const frame = Buffer.from(logical, 'hex');
        if (frame.length < 6 + 2 || frame.readUInt16LE(2) !== 0x0f) continue;
        const body = frame.subarray(6);
        body.writeUInt16LE(integer(port, 'transferPort', 1024, 0xffff), 0);
        const wire = await encodePackets([{ proto: 0x0f, body }]);
        step.response_hex = wire.toString('hex');
        step.response_logical_hex = logicalFrame({ proto: 0x0f, body }).toString('hex');
        step.description = `Native primary game transfer: port ${port}, lab transfer value 1, `
            + 'seed abcdef12, NUL-terminated loopback host';
        patched += 1;
    }
    return patched;
}

async function createFixture(base, sceneName = 'tutorial', options = {}) {
    const scene = SCENES[sceneName];
    if (!Object.hasOwn(SCENES, sceneName)) throw new RangeError('scene must be tutorial or pirke');
    const selection = Buffer.from(base.at(-1).request_logical_hex, 'hex');
    if (selection.length !== 11 || selection.readUInt16LE(2) !== 0x15 || selection.readUInt32LE(6) !== 1) {
        throw new Error('fixture must select the same characterId=1 as the world spawn');
    }
    const gold = options.gold === undefined ? LAB_MAX_GOLD : options.gold;
    const cash = options.cash === undefined ? LAB_MAX_QASH : options.cash;
    const items = options.items === undefined ? [] : options.items;
    // Page/bag headers follow buildStorageBlock: item rooms default to the
    // mandatory Traveler's Bag header for page 0; --bag-header / options.headers
    // override it, and [] keeps the block header-free for control runs.
    const headers = options.headers;
    // capture referensi keeps the stack count in the dword at +10 (value8 = count<<16)
    // next to the key count; mirror it unless the caller overrides value8.
    const bagItems = items.map(item => ({ value8: (item.count ?? 1) << 16, ...item }));
    const cashItems = (options.cashItems ?? []).map(item => ({ value8: (item.count ?? 1) << 16, ...item }));
    // World entry (0x15 -> 0x16 sub3 -> 0x23) first, then the socket cash push
    // that feeds the Item Shop balance and the HUD/inventory cash labels.
    // options.position overrides only the packed spawn position, so a run can
    // start next to a specific trigger instead of the zone's marker.
    const spawnScene = options.position ? { ...scene, position: options.position } : scene;
    // The live character's own head values (level, job, hit points) travel in
    // both the spawn and the ready frame; letting 0x23 keep the 80/60 defaults
    // made the client draw a bar that disagreed with the character it got.
    const own = options.template?.fields ?? options.stats ?? {};
    const quickSlots = options.quickSlots ?? null;
    const [spawn, storage, ready] = buildEntry({ scene: spawnScene, gold, items: bagItems, headers,
                                                 template: options.template ?? null,
                                                 stats: options.stats ?? null,
                                                 hp: own.hp, mp: own.mp });
    // The character's own skill list travels in the 0x15 body block 0x308: the
    // client builds its command objects from those rows when the skill window
    // opens, and a hotbar key needs that command before it sends anything.
    applyLearnedSkills(spawn, quickSlots?.learned ?? []);
    // The 0x16 subtype-0 sync drives the same bag-window build/refresh
    // (0x4b02ec + 0x4b0934), but it also validates the pending mall-item lists
    // at manager+0x463/+0xa03 through tagBaseItem::IsCashItem (AItem.cpp:840
    // assert on invalid keys). Those lists are only initialized by the 0x16
    // subtype-0xe2 push, so an item fixture pairs the sync with an empty mall
    // list (no pending products/items) to keep the refresh assert-free. Item
    // fixtures without the sync keep --no-bag-sync (runs bag-click-01/02); the
    // bag-icon click remains the manual fallback. See catatan riset.
    const sync = options.bagSync === false ? [] : [buildBagSync({ body: options.bagSyncBody })];
    // The 0x16 subtype-0xe2 list is the action bar: 60 slots per page, the
    // first page the number row and the second the letter row. The lab pushes
    // the quick slots there and the owned-skill list (0x16 subtype-0xe0)
    // right after, so the subtype-0 sync draws a bar the character owns.
    const mall = options.bagSync === false ? [] : [buildMallList({
        entries: quickSlots ? quickSlotEntries(quickSlots) : [],
    })];
    const ownedIds = quickSlots ? (quickSlots.owned ?? quickSlots.learned ?? []) : [];
    const owned = options.bagSync === false || ownedIds.length === 0
        ? [] : [buildOwnedSkillList(ownedIds)];
    // The cash (Spesial) container copy only goes out when the fixture places
    // cash entries; it must follow the 0xe2 mall list because its handler
    // re-validates that list (0x4b872e).
    const cashBlock = cashItems.length > 0 ? [{ proto: 0x16, body: buildCashBlock({ items: cashItems }) }] : [];
    // Native acquisition (0x54 subtype 5, AddItem) frames: the client routes
    // each entry itself through tagBaseItem::IsCashItem (cash wrapper vs bag)
    // and refreshes that window, exactly like a live qash purchase. This is the
    // only way to reproduce a live "bought item" fixture: a plain subtype-4 blob
    // copy renders the icon but was observed to leave the client's click
    // handler inert for some item types (probe run cash-use-3).
    const cashAddPackets = (options.cashAddItems ?? []).map((item, seq) =>
        buildItemPacket({ slot: (options.cashAddBase ?? 0) + seq,
                          value8: (item.count ?? 1) << 16, ...item }));
    const packets = [spawn, storage, ...mall, ...owned, ...cashBlock, ...cashAddPackets, ...sync, ready,
                     buildCashInfo({ cash, point: options.point, pcbang: options.pcbang })];
    // Optional per-item 0x54 notifications (AddItem + UI refresh); the default
    // pembanding-faithful path carries items inside the 0x16 blob instead.
    const itemPackets = options.itemPackets === true
        ? bagItems.map((item, slot) => buildItemPacket({ slot, ...item })) : [];
    const npcSpawns = options.npcs === false ? [] : buildSceneNpcSpawns(sceneName);
    const mobSpawns = options.mobs === false ? [] : buildSceneMobSpawns(sceneName);
    const deviceSpawns = (options.devices ?? []).map(device => buildDeviceSpawn({
        templateIndex: device.templateIndex,
        entityId: device.entityId,
        position: device.position,
        fieldC: device.fieldC ?? device.templateIndex,
        tail: device.tail,
    }));
    const allPackets = [...packets, ...itemPackets, ...npcSpawns, ...mobSpawns, ...deviceSpawns];
    const wire = await encodePackets(allPackets);
    const useSteps = options.useStep === undefined
        ? []
        : [...(options.useStep.absorb ?? []).map(buildAbsorbStep),
           await buildUseStep({ ...options.useStep, items: bagItems, cashItems, gold, headers })];
    const npcNote = npcSpawns.length === 0 ? 'No entity spawns (catalog absent or disabled).'
        : `${npcSpawns.length} entity spawns (0x42) replayed from the ${scene.zone} MIF catalog.`;
    const mobNote = mobSpawns.length === 0 ? ''
        : ` ${mobSpawns.length} enemy spawns from its [REGEN Point] pools.`;
    const itemNote = items.length === 0 ? 'No bag items.'
        : `${items.length} bag item(s) starting at blob entry ${BAG_PAGE_HEADERS}.`;
    const cashNote = cashItems.length === 0 ? ''
        : ` ${cashItems.length} cash-container item(s) via 0x16 subtype 4.`;
    const cashAddNote = cashAddPackets.length === 0 ? ''
        : ` ${cashAddPackets.length} item(s) delivered by the native 0x54 subtype-5 AddItem`
          + ` starting at cash slot ${options.cashAddBase ?? 0}.`;
    const syncNote = options.bagSync === false
        ? 'No 0x16 subtype-0 sync and no 0xe2 mall list (bag-icon click required).'
        : '0x16 subtype-0 sync after an empty 0x16 subtype-0xe2 mall list.';
    const quickSlotNote = !quickSlots
        ? ''
        : ` Action bar: ${quickSlots.skills.length} skill(s) and ${quickSlots.items.length} item(s)`
          + ' in the 0x16 subtype-0xe2 list, with the owned-skill list in 0x16 subtype-0xe0.';
    const useNote = options.useStep === undefined ? ''
        : ` Use step for bag slot ${options.useStep.slot}`
          + `${options.useStep.legacy ? ' (legacy 7-byte effect body; asserts AItem.cpp:1509)' : ''}.`;
    const deviceNote = deviceSpawns.length === 0 ? ''
        : ` ${deviceSpawns.length} device spawns (0x3f, device-table rows) for portal investigation.`;
    return [...structuredClone(base), {
        connection: 2,
        request_logical_hex: '2a000b000000010000000000000000000000000000000000000000000000000000000000000000000000',
        response_hex: wire.toString('hex'),
        response_logical_frames: allPackets.map(packet => logicalFrame(packet).toString('hex')),
        description: `Primary Qeon minimal ${scene.zone}: matching id=1, native name offset, subtype-3 block with wallet (gold ${gold}), bag items and a socket cash push (qash ${cash}). ${itemNote}${cashNote}${cashAddNote} ${syncNote}${quickSlotNote} ${npcNote}${mobNote}${useNote}${deviceNote}`,
        limitations: 'Golden path teste/default appearance; lab HP80/MP60 and lab wallet/cash amounts. Bag entries use the native AInventory key layout (type/content/count) with zero payload; item rooms default blob entry 0 to the mandatory Traveler\'s Bag page header unless overridden. Cash entries use the 125-slot wrapper layout (entry i = cash slot i, no headers). Entity rows reuse the shipped MIF heva_NPC indexes verbatim; world ids, interaction constants and heading scaling are lab choices. Device spawns use device-table rows at lab-chosen world ids. Not authoritative balance, NPC simulation, or persistence.',
    }, ...useSteps];
}

function applyLearnedSkills(spawn, learnedIds) {
    if (!learnedIds || learnedIds.length === 0) return;
    // NOTE (10 Des): the 30-byte learned records were written at
    // LEARNED_SKILL_BODY_OFFSET (0x308), but that offset is the quest
    // slot table the 0x15 handler copies from Blok2 to char+0x33f3 —
    // skill ids there rendered as phantom quests and crashed the
    // quest window on click (user-verified). The live spawn body
    // carries no learned records anywhere (ids absent); the learned
    // list travels in the 0x16 owned-skill block instead. Only the
    // learned bitmap (body 0x5ec, Blok2 rel740) is written here.
    for (const row of learnedIds) {
        if (row > LEARNED_BITMAP_MAX_ROW) continue;
        const at = LEARNED_BITMAP_BODY_OFFSET + (row >> 3);
        if (at >= spawn.body.length) break;
        spawn.body[at] |= 1 << (row & 7);
    }
}

function buildZoneEntry({ scene, sceneName = null, gold = LAB_MAX_GOLD, cash = LAB_MAX_QASH,
                          items = [], headers, devices, npcs, mobs,
                          position = null, level = null, stats = null, quickSlots = null,
                          name = null, characterId = null }) {
    // Server-driven zone change (interactive [Potal] warp): the world-entry core
    // (0x15 spawn -> 0x16 subtype-3 storage -> 0x16 subtype-0xe2 mall list ->
    // 0x16 subtype-0 sync -> 0x23 ready -> 0x01 cash push). The client destroys
    // the previous zone's objects when it loads a map, so the warp must also
    // re-create the destination's own spawns: the zone catalog's devices
    // (0x3f: gates, cannons, tornado gates) and NPCs/mobs (0x42). Both default
    // to the catalog of the target scene; pass an explicit array to override or
    // [] to skip. Gold/cash come from the caller's live lab state so the warp
    // re-asserts the player's own wallet instead of the fixture defaults; the
    // bag items/headers are the caller's copy of the container the entry blob
    // carried. The client owns the map load: the 0x15 body's mapId selects the
    // destination zone and its packed position is the arrival point.
    const zone = sceneName ?? Object.keys(SCENES).find(name => SCENES[name] === scene) ?? null;
    const bagItems = items.map(item => ({ value8: (item.count ?? 1) << 16, ...item }));
    const [spawn, storage, ready] = buildEntry({ scene, gold, items: bagItems, headers,
                                                position, level, stats,
                                                ...(name != null ? { name } : {}),
                                                ...(characterId != null ? { characterId } : {}) });
    // Mirror the fixture path (createFixture): the learned block and its
    // bitmap ride in the spawn body, the bar entries in the 0xe2 mall
    // list and the owned list in 0xe0, right after storage. Without
    // them a generated entry that recreates the character object
    // comes back with an empty action bar and no castable skills.
    applyLearnedSkills(spawn, quickSlots?.learned ?? []);
    const mallFrame = buildMallList({
        entries: quickSlots ? quickSlotEntries(quickSlots) : [],
    });
    const ownedIds = quickSlots ? (quickSlots.owned ?? quickSlots.learned ?? []) : [];
    const ownedFrames = ownedIds.length > 0 ? [buildOwnedSkillList(ownedIds)] : [];
    const deviceSpawns = devices === undefined
        ? buildSceneDeviceSpawns(zone)
        : devices.map(device => buildDeviceSpawn({
            templateIndex: device.row,
            entityId: device.id,
            fieldC: device.fieldC,
            tail: device.tail,
            position: { x: device.x, y: device.y, z: device.z,
                        heading: device.heading },
        }));
    const npcSpawns = npcs === undefined
        ? buildSceneNpcSpawns(zone)
        : npcs.map(npc => buildEntitySpawn({
            entityId: npc.id,
            templateIndex: npc.templateIndex,
            stat: labHostileStat(npc.templateIndex),
            position: npc.position,
        }));
    const mobSpawns = mobs === undefined
        ? buildSceneMobSpawns(zone)
        : mobs.map(mob => buildEntitySpawn({
            entityId: mob.id,
            templateIndex: mob.templateIndex,
            stat: labHostileStat(mob.templateIndex),
            position: mob.position,
        }));
    return [spawn, storage, mallFrame, ...ownedFrames, buildBagSync(), ready,
            buildCashInfo({ cash }),
            ...deviceSpawns, ...npcSpawns, ...mobSpawns];
}

async function main(argv) {
    if (argv[0] === '--reply-worker') return replyWorker();
    let out;
    let scene = 'tutorial';
    let npcs = true;
    let mobs = true;
    let gold = LAB_MAX_GOLD;
    let cash = LAB_MAX_QASH;
    let items = [];
    let cashItems = [];
    let cashAddItems = [];
    let cashAddBase = 0;
    let transferPort = null;
    let headers;
    let bagSync = true;
    let bagSyncBody;
    let useStep;
    let legacy = false;
    let force = false;
    let spawn;
    let charTemplate;
    let charStats = fs.existsSync(CHAR_TEMPLATE_PATH) ? CHAR_TEMPLATE_PATH : null;
    let useLiveCharStats = true;
    let charTables = null;
    let entryFrames = null;
    let quickSlots = fs.existsSync(QUICK_SLOTS_PATH) ? QUICK_SLOTS_PATH : null;
    let useQuickSlots = true;
    const charPatches = [];
    const devices = [];
    for (let index = 0; index < argv.length; index++) {
        const option = argv[index];
        if (option === '--out' && argv[index + 1]) out = argv[++index];
        else if (option === '--scene' && argv[index + 1]) scene = argv[++index];
        else if (option === '--spawn' && argv[index + 1]) spawn = parseSpawn(argv[++index]);
        else if (option === '--no-npcs') npcs = false;
        else if (option === '--no-mobs') mobs = false;
        else if (option === '--gold' && argv[index + 1]) gold = Number(argv[++index]);
        else if (option === '--cash' && argv[index + 1]) cash = Number(argv[++index]);
        else if (option === '--items' && argv[index + 1]) items = parseItemList(argv[++index]);
        else if (option === '--cash-items' && argv[index + 1]) cashItems = parseItemList(argv[++index]);
        else if (option === '--cash-additem' && argv[index + 1]) cashAddItems = parseItemList(argv[++index]);
        else if (option === '--cash-additem-slot' && argv[index + 1]) cashAddBase = Number(argv[++index]);
        else if (option === '--transfer-port' && argv[index + 1]) transferPort = Number(argv[++index]);
        else if (option === '--device-spawn' && argv[index + 1]) {
            const parts = String(argv[++index]).split(':').map(Number);
            const [templateIndex, entityId, x, y, z, fieldC = templateIndex, tail = 0] = parts;
            if ([templateIndex, entityId, x, y, z, fieldC, tail].some(Number.isNaN)
                || parts.length < 5) {
                throw new Error('--device-spawn expects row:id:x:y:z[:fieldC[:tail]] (numbers)');
            }
            devices.push({ templateIndex, entityId, fieldC, tail, position: { x, y, z } });
        }
        else if (option === '--bag-header' && argv[index + 1]) headers = [parseBagHeader(argv[++index])];
        else if (option === '--char-template' && argv[index + 1]) charTemplate = argv[++index];
        else if (option === '--char-stats' && argv[index + 1]) charStats = argv[++index];
        else if (option === '--no-char-stats') useLiveCharStats = false;
        else if (option === '--entry-frames' && argv[index + 1]) entryFrames = argv[++index];
        else if (option === '--quick-slots' && argv[index + 1]) quickSlots = argv[++index];
        else if (option === '--no-quick-slots') useQuickSlots = false;
        else if (option === '--char-patch' && argv[index + 1]) {
            const [at, hex] = argv[++index].split(':');
            if (!/^0x[0-9a-f]+$/i.test(at) || !/^[0-9a-f]+$/i.test(hex ?? '') || hex.length % 2) {
                throw new Error('--char-patch expects 0xOFFSET:hexbytes');
            }
            charPatches.push({ offset: Number(at), hex });
        }
        else if (option === '--char-tables') {
            charTables = argv[index + 1] && /^0x[0-9a-f]+(-0x[0-9a-f]+)?(,0x[0-9a-f]+(-0x[0-9a-f]+)?)*$/i.test(argv[index + 1])
                ? parseRanges(argv[++index]) : true;
        }
        else if (option === '--bag-sync-body' && argv[index + 1]) {
            bagSyncBody = Buffer.from(fs.readFileSync(argv[++index], 'utf8').trim(), 'hex');
        } else if (option === '--no-bag-sync') bagSync = false;
        else if (option === '--use-bar') {
            if (!useStep) throw new Error('--use-bar requires --use-step first');
            useStep.bar = true;
        }
        else if (option === '--use-step' && argv[index + 1]) {
            const [container, slot] = argv[++index].split(':').map(Number);
            useStep = { container, slot };
        } else if (option === '--use-legacy') legacy = true;
        else if (option === '--use-absorb' && argv[index + 1]) {
            if (!useStep) throw new Error('--use-absorb requires --use-step first');
            useStep.absorb = [...(useStep.absorb ?? []), argv[++index]];
        } else if (option === '--force') force = true;
        else throw new Error('Usage: world_packets.cjs --out new.json [--scene tutorial|pirke|pirke-portal|pirke-east] [--spawn x,y,z[,heading]] [--no-npcs] [--no-mobs] '
            + '[--gold N] [--cash N] [--items type:content:count,...] [--cash-items type:content:count,...] '
            + '[--cash-additem type:content:count,...] [--cash-additem-slot N] '
            + '[--transfer-port N] [--device-spawn row:id:x:y:z]... [--bag-header type:content:count[:value8]] '
            + '[--bag-sync-body file.hex] [--no-bag-sync] [--use-step container:slot] [--use-bar] [--use-absorb hex] '
            + '[--use-legacy] [--char-template char-info-template.json] [--char-stats char-info-template.json] '
            + '[--no-char-stats] [--char-tables [0x170-0x210,...]] [--char-patch 0x170:hex] '
            + '[--entry-frames bundle.json] [--quick-slots quick-slots.json] [--no-quick-slots] [--force] '
            + '(item rooms default the Traveler\'s Bag page header; sync fixtures push an empty 0x16 subtype-0xe2 '
            + 'mall list first; --cash-items adds an 0x16 subtype-4 cash block; --cash-additem appends native '
            + '0x54 subtype-5 AddItem frames like a live purchase; --use-step appends the generated '
            + 'use reply for that bag/cash slot; --device-spawn appends 0x3f device-table-row spawns)');
    }
    if (!out) throw new Error('Choose a new --out fixture path');
    const base = JSON.parse(fs.readFileSync(path.join(FIXTURES_DIR, 'game-transfer.json'), 'utf8'));
    if (useStep && legacy) useStep.legacy = true;
    if (legacy && !useStep) throw new Error('--use-legacy requires --use-step');
    const fixture = await createFixture(base, scene, { npcs, mobs, gold, cash, items, cashItems, headers, bagSync,
                                                       bagSyncBody, useStep, devices,
                                                       cashAddItems, cashAddBase, position: spawn,
                                                       template: charTemplate
                                                           ? readCharTemplate(charTemplate) : null,
                                                       stats: useLiveCharStats && charStats
                                                           ? { ...charStatsFor(charStats, charTables),
                                                               patches: charPatches }
                                                           : null,
                                                       quickSlots: useQuickSlots && quickSlots
                                                           ? readQuickSlots(quickSlots) : null });
    if (entryFrames) {
        await appendEntryFrames(fixture, readEntryFrames(entryFrames));
    }
    if (transferPort !== null) {
        const patched = await rewriteTransferPort(fixture, transferPort);
        if (patched === 0) throw new Error('no 0x0f transfer step to rewrite');
    }
    fs.writeFileSync(out, JSON.stringify(fixture, null, 2) + '\n', { flag: force ? 'w' : 'wx' });
    console.log(`Wrote ${scene} fixture: ${out} (devices=${devices.length}, mobs=${mobs ? 'catalog' : 'off'}, port=${transferPort ?? 'default'})`);
}

module.exports = { SCENES, SPAWN_NAME_OFFSET, READY_BODY_BYTES, DEVICE_SPAWN_BYTES, ENTITY_SPAWN_BYTES,
                   ENTITY_ID_BASE, MOB_ID_BASE, WALLET_OFFSET, STORAGE_BODY_BYTES, LAB_MAX_GOLD,
                   ITEM_ENTRY_BYTES, BAG_PAGE_HEADERS, BAG_ITEM_SLOTS,
                   ITEM_PACKET_BODY_BYTES, ITEM_PACKET_SUBTYPE_ACQUIRED, BAG_SYNC_BODY_BYTES,
                   BAG_SYNC_PREFIX_BYTES, BAG_SYNC_LIST_ENTRIES, BAG_SYNC_LIST0_OFFSET,
                   BAG_SYNC_LIST1_OFFSET, BAG_SYNC_BLOCK_C_OFFSET, BAG_SYNC_BLOCK_C_BYTES,
                   BAG_SYNC_BLOCK_D_OFFSET, BAG_SYNC_BLOCK_D_BYTES,
                   MALL_LIST_SUBTYPE, MALL_LIST_ENTRIES, MALL_LIST_BLOCK_BYTES, MALL_LIST_BODY_BYTES,
                   QUICK_SLOT_SKILL_KIND, LEARNED_SKILL_BYTES,
                   BAG_HEADER_ENTRY,
                   CASH_INFO_BODY_BYTES, CASH_INFO_SUBTYPE, CASH_INFO_TYPE, LAB_MAX_QASH, packPosition,
                   PURCHASE_REQUEST_SUBTYPE, PURCHASE_REQUEST_TYPE, PURCHASE_REQUEST_BODY_BYTES,
                   PURCHASE_ROW_OFFSET, PURCHASE_PRICE_OFFSET,
                   USE_REQUEST_OPCODE, USE_CONTAINER_BAG, USE_CONTAINER_CASH,
                   USE_REQUEST_BODY_BYTES, USE_EFFECT_BODY_BYTES, USE_EFFECT_ENTRY_OFFSET,
                   USE_EFFECT_LEGACY_BODY_BYTES, USE_EFFECT_SHORT_BODY_BYTES,
                   USE_EFFECT_REMOVED_CONTENT, LAB_PLAYER_WORLD_ID,
                   CASH_ITEM_SLOTS, CASH_BLOCK_PREFIX_BYTES, CASH_STORAGE_BODY_BYTES,
                   STORAGE_SUBTYPE_BAG, STORAGE_SUBTYPE_CASH, CONTAINER_BAG, CONTAINER_CASH,
                   readCharTemplate,
                   unpackPosition, headingDegreesToRaw, loadNpcCatalog, sceneNameForZone,
                   sceneNameForMapId,
                   buildSpawn, buildReady,
                   buildAppearanceUpdate, APPEARANCE_OPCODE, APPEARANCE_BYTE_OFFSET,
                   buildStorageBlock, buildCashBlock, encodeItemEntry, decodeItemEntry, parseItemList,
                   parseBagHeader,
                   buildCashInfo, parsePurchaseBody, buildPurchaseReply, buildPurchaseReplyWire,
                   parseUseBody, consumeSlot, buildUseEffect, buildUseReply, buildUseReplyWire,
                   buildMoveReply, buildMoveReplyWire,
                   buildGroundItem, buildDropReply, buildDropReplyWire,
                   buildGroundRemove, buildDeleteReply, buildDeleteReplyWire,
                   buildLootReply, buildLootReplyWire, buildMoneySync,
                   MONEY_SYNC_OPCODE, MONEY_SYNC_BODY_BYTES,
                   buildContainerSync, CONTAINER_SYNC_OPCODE, CONTAINER_SYNC_RECORD_BYTES,
                   CONTAINER_SYNC_MAX_RECORDS, buildCloneSpawn, CLONE_SPAWN_OPCODE,
                   CLONE_SPAWN_BODY_BYTES,
                   GROUND_ITEM_OPCODE, GROUND_ITEM_REMOVE_OPCODE, GROUND_ITEM_BODY_BYTES,
                   GROUND_ITEM_FLAG, GROUND_ITEM_SERIAL,
                   buildUseStep, buildAbsorbStep, rewriteTransferPort, buildUseRefusal,
                   buildItemPacket, buildBagSync, buildMallList, buildEntry, buildDeviceSpawn,
                   buildZoneEntry,
                   readQuickSlots, quickSlotEntries, buildLearnedSkills, buildOwnedSkillList,
                   buildQuickSlotBar,
                   LEARNED_SKILL_RECORDS, LEARNED_SKILL_RECORD_BYTES, LEARNED_SKILL_BODY_OFFSET,
                   LEARNED_BITMAP_BODY_OFFSET,
                   buildEntitySpawn, buildEntityMove, buildDeviceLink,
                   buildSkillImpact, buildSkillDamage, buildSkillSettle, buildSkillCastEnd,
                   buildSkillTargetCast, SKILL_TARGET_CAST_OPCODE, SKILL_TARGET_CAST_BODY_BYTES,
                   SKILL_IMPACT_OPCODE, SKILL_IMPACT_BODY_BYTES,
                   SKILL_DAMAGE_OPCODE, SKILL_DAMAGE_BODY_BYTES,
                   SKILL_SETTLE_OPCODE, SKILL_SETTLE_BODY_BYTES,
                   SKILL_CAST_END_OPCODE, SKILL_CAST_END_BODY_BYTES,
                   buildClientScriptCall, buildZonePause, parseSpawn, buildObjectActivate,
                   buildObjectStatus,
                   buildDamage, DAMAGE_OPCODE, DAMAGE_BODY_BYTES,
                   DAMAGE_FLAG_KILL, DAMAGE_FLAG_CRITICAL,
                   buildExpGain, EXP_OPCODE, EXP_BODY_BYTES,
                   buildLevelUp, LEVELUP_OPCODE, LEVELUP_BODY_BYTES,
                   buildLearnSkill, LEARN_SKILL_OPCODE, LEARN_SKILL_BODY_BYTES,
                   buildSpUpdate, SP_UPDATE_SUBTYPE, SP_UPDATE_BODY_BYTES,
                   buildXpLossMessage,
                   buildServerMessage, MESSAGE_STRING_OFFSETS,
                   buildSceneNpcSpawns, buildSceneMobSpawns,
                   buildSceneDeviceSpawns,
                   logicalFrame, encodePackets,
                   replyWorker, createFixture };
if (require.main === module) main(process.argv.slice(2)).catch(error => {
    console.error(error.message);
    process.exitCode = 1;
});
