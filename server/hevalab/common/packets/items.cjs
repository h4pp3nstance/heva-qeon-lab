'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { CATALOG_DIR, WALLET_OFFSET, STORAGE_BODY_BYTES, ITEM_ENTRY_BYTES, BAG_PAGE_HEADERS, BAG_ITEM_SLOTS, ITEM_TYPE_BITS, ITEM_CONTENT_BITS, CASH_ITEM_SLOTS, CASH_BLOCK_PREFIX_BYTES, CASH_STORAGE_BODY_BYTES, STORAGE_SUBTYPE_BAG, STORAGE_SUBTYPE_CASH, ITEM_PACKET_BODY_BYTES, ITEM_PACKET_SUBTYPE_ACQUIRED, GROUND_ITEM_OPCODE, GROUND_ITEM_REMOVE_OPCODE, MONEY_SYNC_OPCODE, MONEY_SYNC_BODY_BYTES, MONEY_SYNC_PREFIX, GROUND_ITEM_BODY_BYTES, GROUND_ITEM_FLAG, GROUND_ITEM_SERIAL, BAG_SYNC_BODY_BYTES, BAG_SYNC_BLOCK_D_OFFSET, BAG_SYNC_BLOCK_D_BYTES, BAG_HEADER_ENTRY, MALL_LIST_SUBTYPE, MALL_LIST_ENTRIES, MALL_LIST_BODY_BYTES, CASH_INFO_BODY_BYTES, CASH_INFO_SUBTYPE, CASH_INFO_TYPE, LAB_MAX_QASH, USE_REQUEST_OPCODE, USE_CONTAINER_BAG, USE_CONTAINER_CASH, USE_EFFECT_BODY_BYTES, USE_EFFECT_ENTRY_OFFSET, USE_EFFECT_LEGACY_BODY_BYTES, LAB_PLAYER_WORLD_ID } = require('./constants.cjs');
const { integer } = require('./util.cjs');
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

module.exports = { encodeItemEntry, decodeItemEntry, buildStorageBlock, buildCashBlock, buildItemPacket, buildGroundItem, buildCashInfo, buildUseEffect, buildGroundRemove, buildMoneySync, CONTAINER_SYNC_OPCODE, CONTAINER_SYNC_RECORD_BYTES, CONTAINER_SYNC_MAX_RECORDS, buildContainerSync, CLONE_SPAWN_OPCODE, CLONE_SPAWN_BODY_BYTES, CLONE_SPAWN_MID_HEX, CLONE_SPAWN_TAIL_HEX, buildCloneSpawn, buildMallList, buildBagSync };
