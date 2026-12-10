'use strict';

/**
 * Facade for the packet builder modules (Fase 6 split).
 *
 * The split into packets/*.cjs is behaviour-neutral: this file keeps
 * the historical module path, the explicit 178-name export allowlist
 * (pinned by tests/world_packets.test.cjs), the CLI entry point, and
 * the --reply-worker dispatch via packets/worker.cjs. Submodules
 * export their internals to each other; only allowlisted names are
 * re-exported here.
 */
const fs = require('node:fs');
const path = require('node:path');

const { APPEARANCE_BYTE_OFFSET, APPEARANCE_OPCODE, EXP_BODY_BYTES, EXP_OPCODE, LEARN_SKILL_BODY_BYTES, LEARN_SKILL_OPCODE, LEVELUP_BODY_BYTES, LEVELUP_OPCODE, SP_UPDATE_BODY_BYTES, SP_UPDATE_SUBTYPE, buildAppearanceUpdate, buildExpGain, buildLearnSkill, buildLevelUp, buildReady, buildSpUpdate, buildSpawn, buildXpLossMessage } = require('./packets/character.cjs');
const { BAG_HEADER_ENTRY, BAG_ITEM_SLOTS, BAG_PAGE_HEADERS, BAG_SYNC_BLOCK_C_BYTES, BAG_SYNC_BLOCK_C_OFFSET, BAG_SYNC_BLOCK_D_BYTES, BAG_SYNC_BLOCK_D_OFFSET, BAG_SYNC_BODY_BYTES, BAG_SYNC_LIST0_OFFSET, BAG_SYNC_LIST1_OFFSET, BAG_SYNC_LIST_ENTRIES, BAG_SYNC_PREFIX_BYTES, CASH_BLOCK_PREFIX_BYTES, CASH_INFO_BODY_BYTES, CASH_INFO_SUBTYPE, CASH_INFO_TYPE, CASH_ITEM_SLOTS, CASH_STORAGE_BODY_BYTES, CONTAINER_BAG, CONTAINER_CASH, DEVICE_SPAWN_BYTES, ENTITY_ID_BASE, ENTITY_SPAWN_BYTES, GROUND_ITEM_BODY_BYTES, GROUND_ITEM_FLAG, GROUND_ITEM_OPCODE, GROUND_ITEM_REMOVE_OPCODE, GROUND_ITEM_SERIAL, ITEM_ENTRY_BYTES, ITEM_PACKET_BODY_BYTES, ITEM_PACKET_SUBTYPE_ACQUIRED, LAB_MAX_GOLD, LAB_MAX_QASH, LAB_PLAYER_WORLD_ID, LEARNED_BITMAP_BODY_OFFSET, LEARNED_SKILL_BYTES, LEARNED_SKILL_RECORD_BYTES, MALL_LIST_BLOCK_BYTES, MALL_LIST_BODY_BYTES, MALL_LIST_ENTRIES, MALL_LIST_SUBTYPE, MESSAGE_STRING_OFFSETS, MOB_ID_BASE, MONEY_SYNC_BODY_BYTES, MONEY_SYNC_OPCODE, PURCHASE_PRICE_OFFSET, PURCHASE_REQUEST_BODY_BYTES, PURCHASE_REQUEST_SUBTYPE, PURCHASE_REQUEST_TYPE, PURCHASE_ROW_OFFSET, QUICK_SLOT_SKILL_KIND, READY_BODY_BYTES, SCENES, SPAWN_NAME_OFFSET, STORAGE_BODY_BYTES, STORAGE_SUBTYPE_BAG, STORAGE_SUBTYPE_CASH, USE_CONTAINER_BAG, USE_CONTAINER_CASH, USE_EFFECT_BODY_BYTES, USE_EFFECT_ENTRY_OFFSET, USE_EFFECT_LEGACY_BODY_BYTES, USE_EFFECT_REMOVED_CONTENT, USE_EFFECT_SHORT_BODY_BYTES, USE_REQUEST_BODY_BYTES, USE_REQUEST_OPCODE, WALLET_OFFSET } = require('./packets/constants.cjs');
const { CLONE_SPAWN_BODY_BYTES, CLONE_SPAWN_OPCODE, CONTAINER_SYNC_MAX_RECORDS, CONTAINER_SYNC_OPCODE, CONTAINER_SYNC_RECORD_BYTES, buildBagSync, buildCashBlock, buildCashInfo, buildCloneSpawn, buildContainerSync, buildGroundItem, buildGroundRemove, buildItemPacket, buildMallList, buildMoneySync, buildStorageBlock, buildUseEffect, decodeItemEntry, encodeItemEntry } = require('./packets/items.cjs');
const { DAMAGE_BODY_BYTES, DAMAGE_FLAG_CRITICAL, DAMAGE_FLAG_KILL, DAMAGE_OPCODE, LEARNED_SKILL_BODY_OFFSET, LEARNED_SKILL_RECORDS, SKILL_CAST_END_BODY_BYTES, SKILL_CAST_END_OPCODE, SKILL_DAMAGE_BODY_BYTES, SKILL_DAMAGE_OPCODE, SKILL_IMPACT_BODY_BYTES, SKILL_IMPACT_OPCODE, SKILL_SETTLE_BODY_BYTES, SKILL_SETTLE_OPCODE, SKILL_TARGET_CAST_BODY_BYTES, SKILL_TARGET_CAST_OPCODE, buildDamage, buildLearnedSkills, buildOwnedSkillList, buildQuickSlotBar, buildSkillCastEnd, buildSkillDamage, buildSkillImpact, buildSkillSettle, buildSkillTargetCast, quickSlotEntries } = require('./packets/skill.cjs');
const { buildAbsorbStep, buildEntry, buildUseStep, buildZoneEntry, createFixture, rewriteTransferPort } = require('./packets/entry.cjs');
const { buildClientScriptCall, buildDeviceLink, buildDeviceSpawn, buildEntityMove, buildEntitySpawn, buildObjectActivate, buildObjectStatus, buildSceneDeviceSpawns, buildSceneMobSpawns, buildSceneNpcSpawns, buildServerMessage, buildZonePause } = require('./packets/world.cjs');
const { buildDeleteReply, buildDeleteReplyWire, buildDropReply, buildDropReplyWire, buildLootReply, buildLootReplyWire, buildMoveReply, buildMoveReplyWire, buildPurchaseReply, buildPurchaseReplyWire, buildUseRefusal, buildUseReply, buildUseReplyWire, consumeSlot, parsePurchaseBody, parseUseBody } = require('./packets/replies.cjs');
const { encodePackets, logicalFrame } = require('./packets/wire.cjs');
const { headingDegreesToRaw, packPosition, unpackPosition } = require('./packets/util.cjs');
const { loadNpcCatalog, readCharTemplate, readQuickSlots, sceneNameForMapId, sceneNameForZone } = require('./packets/templates.cjs');
const { replyWorker } = require('./packets/worker.cjs');
const { FIXTURES_DIR } = require('./packets/constants.cjs');
const { charStatsFor, readEntryFrames } = require('./packets/templates.cjs');
const { appendEntryFrames } = require('./packets/entry.cjs');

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



module.exports = { APPEARANCE_BYTE_OFFSET, APPEARANCE_OPCODE, BAG_HEADER_ENTRY, BAG_ITEM_SLOTS, BAG_PAGE_HEADERS, BAG_SYNC_BLOCK_C_BYTES, BAG_SYNC_BLOCK_C_OFFSET, BAG_SYNC_BLOCK_D_BYTES, BAG_SYNC_BLOCK_D_OFFSET, BAG_SYNC_BODY_BYTES, BAG_SYNC_LIST0_OFFSET, BAG_SYNC_LIST1_OFFSET, BAG_SYNC_LIST_ENTRIES, BAG_SYNC_PREFIX_BYTES, CASH_BLOCK_PREFIX_BYTES, CASH_INFO_BODY_BYTES, CASH_INFO_SUBTYPE, CASH_INFO_TYPE, CASH_ITEM_SLOTS, CASH_STORAGE_BODY_BYTES, CLONE_SPAWN_BODY_BYTES, CLONE_SPAWN_OPCODE, CONTAINER_BAG, CONTAINER_CASH, CONTAINER_SYNC_MAX_RECORDS, CONTAINER_SYNC_OPCODE, CONTAINER_SYNC_RECORD_BYTES, DAMAGE_BODY_BYTES, DAMAGE_FLAG_CRITICAL, DAMAGE_FLAG_KILL, DAMAGE_OPCODE, DEVICE_SPAWN_BYTES, ENTITY_ID_BASE, ENTITY_SPAWN_BYTES, EXP_BODY_BYTES, EXP_OPCODE, GROUND_ITEM_BODY_BYTES, GROUND_ITEM_FLAG, GROUND_ITEM_OPCODE, GROUND_ITEM_REMOVE_OPCODE, GROUND_ITEM_SERIAL, ITEM_ENTRY_BYTES, ITEM_PACKET_BODY_BYTES, ITEM_PACKET_SUBTYPE_ACQUIRED, LAB_MAX_GOLD, LAB_MAX_QASH, LAB_PLAYER_WORLD_ID, LEARNED_BITMAP_BODY_OFFSET, LEARNED_SKILL_BODY_OFFSET, LEARNED_SKILL_BYTES, LEARNED_SKILL_RECORDS, LEARNED_SKILL_RECORD_BYTES, LEARN_SKILL_BODY_BYTES, LEARN_SKILL_OPCODE, LEVELUP_BODY_BYTES, LEVELUP_OPCODE, MALL_LIST_BLOCK_BYTES, MALL_LIST_BODY_BYTES, MALL_LIST_ENTRIES, MALL_LIST_SUBTYPE, MESSAGE_STRING_OFFSETS, MOB_ID_BASE, MONEY_SYNC_BODY_BYTES, MONEY_SYNC_OPCODE, PURCHASE_PRICE_OFFSET, PURCHASE_REQUEST_BODY_BYTES, PURCHASE_REQUEST_SUBTYPE, PURCHASE_REQUEST_TYPE, PURCHASE_ROW_OFFSET, QUICK_SLOT_SKILL_KIND, READY_BODY_BYTES, SCENES, SKILL_CAST_END_BODY_BYTES, SKILL_CAST_END_OPCODE, SKILL_DAMAGE_BODY_BYTES, SKILL_DAMAGE_OPCODE, SKILL_IMPACT_BODY_BYTES, SKILL_IMPACT_OPCODE, SKILL_SETTLE_BODY_BYTES, SKILL_SETTLE_OPCODE, SKILL_TARGET_CAST_BODY_BYTES, SKILL_TARGET_CAST_OPCODE, SPAWN_NAME_OFFSET, SP_UPDATE_BODY_BYTES, SP_UPDATE_SUBTYPE, STORAGE_BODY_BYTES, STORAGE_SUBTYPE_BAG, STORAGE_SUBTYPE_CASH, USE_CONTAINER_BAG, USE_CONTAINER_CASH, USE_EFFECT_BODY_BYTES, USE_EFFECT_ENTRY_OFFSET, USE_EFFECT_LEGACY_BODY_BYTES, USE_EFFECT_REMOVED_CONTENT, USE_EFFECT_SHORT_BODY_BYTES, USE_REQUEST_BODY_BYTES, USE_REQUEST_OPCODE, WALLET_OFFSET, buildAbsorbStep, buildAppearanceUpdate, buildBagSync, buildCashBlock, buildCashInfo, buildClientScriptCall, buildCloneSpawn, buildContainerSync, buildDamage, buildDeleteReply, buildDeleteReplyWire, buildDeviceLink, buildDeviceSpawn, buildDropReply, buildDropReplyWire, buildEntityMove, buildEntitySpawn, buildEntry, buildExpGain, buildGroundItem, buildGroundRemove, buildItemPacket, buildLearnSkill, buildLearnedSkills, buildLevelUp, buildLootReply, buildLootReplyWire, buildMallList, buildMoneySync, buildMoveReply, buildMoveReplyWire, buildObjectActivate, buildObjectStatus, buildOwnedSkillList, buildPurchaseReply, buildPurchaseReplyWire, buildQuickSlotBar, buildReady, buildSceneDeviceSpawns, buildSceneMobSpawns, buildSceneNpcSpawns, buildServerMessage, buildSkillCastEnd, buildSkillDamage, buildSkillImpact, buildSkillSettle, buildSkillTargetCast, buildSpUpdate, buildSpawn, buildStorageBlock, buildUseEffect, buildUseRefusal, buildUseReply, buildUseReplyWire, buildUseStep, buildXpLossMessage, buildZoneEntry, buildZonePause, consumeSlot, createFixture, decodeItemEntry, encodeItemEntry, encodePackets, headingDegreesToRaw, loadNpcCatalog, logicalFrame, packPosition, parseBagHeader, parseItemList, parsePurchaseBody, parseSpawn, parseUseBody, quickSlotEntries, readCharTemplate, readQuickSlots, replyWorker, rewriteTransferPort, sceneNameForMapId, sceneNameForZone, unpackPosition };

if (require.main === module) main(process.argv.slice(2)).catch(error => {
    console.error(error);
    process.exit(1);
});
