'use strict';

const path = require('node:path');
const { BAG_ITEM_SLOTS, ITEM_TYPE_BITS, CASH_ITEM_SLOTS, STORAGE_SUBTYPE_BAG, CONTAINER_BAG, CONTAINER_CASH, PURCHASE_REQUEST_SUBTYPE, PURCHASE_REQUEST_TYPE, PURCHASE_REQUEST_BODY_BYTES, PURCHASE_ROW_OFFSET, PURCHASE_PRICE_OFFSET, USE_REQUEST_OPCODE, USE_CONTAINER_BAG, USE_CONTAINER_CASH, USE_REQUEST_BODY_BYTES, LAB_PLAYER_WORLD_ID } = require('./constants.cjs');
const { integer } = require('./util.cjs');
const { encodePackets } = require('./wire.cjs');
const { buildReady } = require('./character.cjs');
const { encodeItemEntry, buildStorageBlock, buildCashBlock, buildItemPacket, buildGroundItem, buildCashInfo, buildUseEffect, buildGroundRemove, buildMoneySync, buildBagSync } = require('./items.cjs');
const { buildServerMessage } = require('./world.cjs');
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

module.exports = { parsePurchaseBody, buildPurchaseReply, buildPurchaseReplyWire, parseUseBody, consumeSlot, buildUseReply, buildUseRefusal, buildUseReplyWire, buildMoveReply, buildMoveReplyWire, buildDropReply, buildDropReplyWire, buildDeleteReply, buildDeleteReplyWire, buildLootReply, buildLootReplyWire };
