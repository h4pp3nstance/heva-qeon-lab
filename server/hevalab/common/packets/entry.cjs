'use strict';

const { SCENES, BAG_PAGE_HEADERS, BAG_ITEM_SLOTS, LAB_MAX_GOLD, LAB_MAX_QASH, USE_REQUEST_OPCODE, USE_CONTAINER_BAG, USE_CONTAINER_CASH, USE_REQUEST_BODY_BYTES } = require('./constants.cjs');
const { integer } = require('./util.cjs');
const { logicalFrame, encodePackets } = require('./wire.cjs');
const { QUICK_SLOTS_PATH, readQuickSlots } = require('./templates.cjs');
const { buildSpawn, buildReady, applyLearnedSkills } = require('./character.cjs');
const { buildStorageBlock, buildCashBlock, buildItemPacket, buildCashInfo, buildMallList, buildBagSync } = require('./items.cjs');
const { quickSlotEntries, buildQuickSlotBar, buildOwnedSkillList } = require('./skill.cjs');
const { buildDeviceSpawn, buildEntitySpawn, labHostileStat, buildSceneNpcSpawns, buildSceneMobSpawns, buildSceneDeviceSpawns } = require('./world.cjs');
const { consumeSlot, buildUseReplyWire } = require('./replies.cjs');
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

function buildEntry(options = {}) {
    return [buildSpawn(options), { proto: 0x16, body: buildStorageBlock(options) }, buildReady(options)];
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

function buildZoneEntry({ scene, sceneName = null, gold = LAB_MAX_GOLD, cash = LAB_MAX_QASH,
                          items = [], headers, devices, npcs, mobs,
                          position = null, level = null, job = null, hp = null, mp = null,
                          sp = null, statHead = null, owned = null,
                          stats = null, quickSlots = null,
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
                                                ...(job != null ? { job } : {}),
                                                ...(hp != null ? { hp } : {}),
                                                ...(mp != null ? { mp } : {}),
                                                ...(name != null ? { name } : {}),
                                                ...(characterId != null ? { characterId } : {}) });
    // Novice egress overrides (Fase 7b): explicit stat-head words at
    // body+48 and SP words at body+58/+60 win over the template head
    // stats:true copied into the spawn. Live novice head at the
    // tutorial exit is [2,2,2,2,2,0,0,4] with SP 0 (capture 378.997).
    if (statHead != null) {
        statHead.forEach((word, i) => spawn.body.writeUInt16LE(integer(word, 'statHead', 0, 0xffff), 48 + i * 2));
    }
    if (sp != null) {
        spawn.body.writeUInt16LE(integer(sp, 'sp', 0, 0xffff), 58);
        spawn.body.writeUInt16LE(integer(sp, 'sp', 0, 0xffff), 60);
    }
    // Mirror the fixture path (createFixture): the learned block and its
    // bitmap ride in the spawn body, the bar entries in the 0xe2 mall
    // list and the owned list in 0xe0, right after storage. Without
    // them a generated entry that recreates the character object
    // comes back with an empty action bar and no castable skills.
    applyLearnedSkills(spawn, owned ?? quickSlots?.learned ?? []);
    const barSpec = (owned != null && quickSlots && typeof quickSlots === 'object')
        ? { ...quickSlots, skills: (quickSlots.skills ?? []).filter(s => owned.includes(s.id)) }
        : quickSlots;
    const mallFrame = buildMallList({
        entries: barSpec ? quickSlotEntries(barSpec) : [],
    });
    const ownedIds = owned ?? (quickSlots ? (quickSlots.owned ?? quickSlots.learned ?? []) : []);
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

module.exports = { appendEntryFrames, buildEntry, buildAbsorbStep, buildUseStep, rewriteTransferPort, createFixture, buildZoneEntry };
