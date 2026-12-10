'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');

/**
 * The round-trip decoder lives in tools/s2cDecode.ts (legacy tooling). Each
 * test that loads it registers ts-node explicitly -- no hidden dependency on
 * the world_packets module internals.
 */
function requireDecoder() {
    if (!require.extensions['.ts']) {
        require('ts-node').register({
            transpileOnly: true,
            project: path.resolve(__dirname, '..', 'tsconfig.json'),
        });
    }
    return require('../legacy/ts-tools/s2cDecode.ts');
}
const { SCENES, SPAWN_NAME_OFFSET, DEVICE_SPAWN_BYTES, ENTITY_SPAWN_BYTES, ENTITY_ID_BASE,
        MOB_ID_BASE, WALLET_OFFSET, STORAGE_BODY_BYTES, LAB_MAX_GOLD,
        ITEM_ENTRY_BYTES, BAG_PAGE_HEADERS, BAG_ITEM_SLOTS,
        ITEM_PACKET_BODY_BYTES, ITEM_PACKET_SUBTYPE_ACQUIRED, BAG_HEADER_ENTRY,
        BAG_SYNC_BODY_BYTES, BAG_SYNC_LIST0_OFFSET, BAG_SYNC_LIST1_OFFSET, BAG_SYNC_BLOCK_C_OFFSET,
        BAG_SYNC_BLOCK_D_OFFSET, BAG_SYNC_BLOCK_D_BYTES,
        MALL_LIST_SUBTYPE, MALL_LIST_ENTRIES, MALL_LIST_BODY_BYTES,
        QUICK_SLOT_SKILL_KIND, LEARNED_SKILL_BYTES,
        CASH_INFO_BODY_BYTES, CASH_INFO_SUBTYPE, CASH_INFO_TYPE, LAB_MAX_QASH,
        PURCHASE_REQUEST_BODY_BYTES,
        packPosition, unpackPosition, headingDegreesToRaw, loadNpcCatalog, sceneNameForZone,
        sceneNameForMapId,
        buildSpawn, buildReady,
        buildAppearanceUpdate, APPEARANCE_OPCODE,
        buildStorageBlock, buildCashBlock, encodeItemEntry, decodeItemEntry, parseItemList,
        parseBagHeader, CASH_ITEM_SLOTS, CASH_BLOCK_PREFIX_BYTES, CASH_STORAGE_BODY_BYTES,
        STORAGE_SUBTYPE_CASH, CONTAINER_CASH,
        buildCashInfo, parsePurchaseBody, buildPurchaseReply, buildPurchaseReplyWire,
        parseUseBody, consumeSlot, buildUseEffect, buildUseReply, buildUseReplyWire, buildUseStep,
        buildMoveReply, buildMoveReplyWire,
        buildGroundItem, buildDropReply, buildDropReplyWire, rewriteTransferPort,
        buildGroundRemove, buildDeleteReply, buildDeleteReplyWire,
        buildLootReply, buildLootReplyWire, buildMoneySync, GROUND_ITEM_SERIAL,
        buildContainerSync, buildCloneSpawn, CLONE_SPAWN_OPCODE, CLONE_SPAWN_BODY_BYTES,
        GROUND_ITEM_OPCODE, GROUND_ITEM_REMOVE_OPCODE, GROUND_ITEM_BODY_BYTES, GROUND_ITEM_FLAG,
        MONEY_SYNC_OPCODE, MONEY_SYNC_BODY_BYTES,
        STORAGE_SUBTYPE_BAG,
        USE_REQUEST_OPCODE, USE_CONTAINER_BAG, USE_CONTAINER_CASH,
        USE_REQUEST_BODY_BYTES, USE_EFFECT_BODY_BYTES, USE_EFFECT_ENTRY_OFFSET,
        USE_EFFECT_LEGACY_BODY_BYTES, LAB_PLAYER_WORLD_ID,
        buildItemPacket, buildEntry, buildBagSync, buildMallList, buildDeviceSpawn, buildEntitySpawn,
        buildEntityMove, buildDeviceLink, buildClientScriptCall, buildZonePause,
        readQuickSlots, quickSlotEntries, buildLearnedSkills, buildOwnedSkillList,
        buildQuickSlotBar, LEARNED_SKILL_BODY_OFFSET, LEARNED_SKILL_RECORD_BYTES,
        LEARNED_BITMAP_BODY_OFFSET,
        parseSpawn, buildObjectActivate, buildObjectStatus, buildServerMessage, buildDamage,
        DAMAGE_BODY_BYTES, DAMAGE_FLAG_KILL, buildExpGain, EXP_BODY_BYTES,
        buildLevelUp, LEVELUP_BODY_BYTES, buildLearnSkill, LEARN_SKILL_BODY_BYTES,
        buildSpUpdate, SP_UPDATE_BODY_BYTES, buildXpLossMessage,
        buildSkillDamage, SKILL_DAMAGE_BODY_BYTES,
        buildSkillImpact, SKILL_IMPACT_BODY_BYTES,
        buildSkillSettle, SKILL_SETTLE_BODY_BYTES,
        buildSkillCastEnd, SKILL_CAST_END_BODY_BYTES,
        buildSkillTargetCast, SKILL_TARGET_CAST_OPCODE, SKILL_TARGET_CAST_BODY_BYTES,
        buildSceneNpcSpawns, buildSceneMobSpawns, buildZoneEntry,
        logicalFrame, encodePackets, createFixture } = require('../server/hevalab/common/world_packets.cjs');

test('packed native fields match captured tutorial/start and title positions', () => {
    const samples = [
        ['00fc3e9050805a09', { x: 8062, y: 4789, z: 1289, heading: 0 }],
        ['0008212096002800', { x: 4228, y: 80, z: 2402, heading: 0 }],
        ['00563a8055066603', { x: 7467, y: 1740, z: 25944, heading: 0 }],
    ];
    for (const [hex, position] of samples) {
        assert.deepEqual(unpackPosition(Buffer.from(hex, 'hex')), position);
        assert.equal(packPosition(position).toString('hex'), hex);
    }
});

test('signed coordinate boundaries roundtrip without truncation', () => {
    for (const position of [
        { x: -262144, y: -65536, z: -262144, heading: 511 },
        { x: 262143, y: 65535, z: 262143, heading: 1 },
        { x: -1, y: -1, z: -1, heading: 0 },
    ]) assert.deepEqual(unpackPosition(packPosition(position)), position);
});

test('position encoder rejects non-integers and out-of-range values', () => {
    for (const bad of [{ x: 262144 }, { y: 65536 }, { z: -262145 }, { heading: 512 },
                       { x: NaN }, { y: 1.25 }, { heading: -1 }]) {
        assert.throws(() => packPosition({ x: 0, y: 0, z: 0, ...bad }), RangeError);
    }
    assert.throws(() => unpackPosition(Buffer.alloc(7)), TypeError);
});

test('native spawn identity/name offsets do not replay the foreign id=22/layout', () => {
    for (const name of ['teste', 'a', 'abcdefghijklmnop']) {
        const { body } = buildSpawn({ name });
        assert.equal(body.readUInt32LE(0), 1);
        assert.equal(body.readUInt16LE(21), 1);
        assert.equal(body.readUInt16LE(23), 1);
        assert.equal(body.readUInt16LE(38), 36);
        assert.equal(body.length, SPAWN_NAME_OFFSET + name.length + 1);
        assert.equal(body.subarray(SPAWN_NAME_OFFSET).toString(), name + '\0');
        assert.deepEqual(body.subarray(128, SPAWN_NAME_OFFSET), Buffer.alloc(0x288 + 0x4f8));
    }
    for (const bad of ['', 'Dudu', 'a\0b', 'é', 'a'.repeat(17)]) {
        assert.throws(() => buildSpawn({ name: bad }), TypeError);
    }
    assert.throws(() => buildSpawn({ characterId: 0 }), RangeError);
});

test('world ready contains HP/MP and every native memcpy source byte', () => {
    const { body } = buildReady();
    assert.equal(body.length + 6, 0x29 + 84 + 124 + 16);
    assert.equal(body.readUInt32LE(2), 80);
    assert.equal(body.readUInt32LE(6), 60);
    assert.deepEqual(body.subarray(0x29 - 6), Buffer.alloc(84 + 124 + 16));
});

test('appearance update clones the spawn body and only patches body[4]', async () => {
    // Ops 0x15 and 0x10 share the char-info handler 0x4df197: byte body[4]
    // (0x4df2a9) feeds the appearance setter 0x47af28 -> char+0x63bc, the only
    // client path that marks a costume as worn. The clone keeps every other byte
    // of the fixture's own spawn frame so re-sending is idempotent.
    const spawn = buildSpawn({ name: 'teste', scene: SCENES.pirke });
    const { proto, body } = buildAppearanceUpdate({ appearance: 4, spawnBody: spawn.body.toString('hex') });
    assert.equal(proto, APPEARANCE_OPCODE);
    assert.equal(body[4], 4);
    const expected = Buffer.from(spawn.body);
    expected[4] = 4;
    assert.deepEqual(body, expected);
    assert.equal(buildAppearanceUpdate({ appearance: 0x80, spawnBody: spawn.body.toString('hex') }).body[4], 0x80);
    // Without a spawn body the frame falls back to the default spawn layout.
    const fallback = buildAppearanceUpdate({ appearance: 0x40, name: 'teste' });
    assert.equal(fallback.proto, APPEARANCE_OPCODE);
    assert.equal(fallback.body[4], 0x40);
    assert.equal(fallback.body.readUInt32LE(0), 1);
    assert.throws(() => buildAppearanceUpdate({ appearance: 0x100 }), RangeError);
    assert.throws(() => buildAppearanceUpdate({ spawnBody: 'zz' }), TypeError);
    assert.throws(() => buildAppearanceUpdate({ spawnBody: '00' }), RangeError);
    const packets = [spawn, buildAppearanceUpdate({ appearance: 2, spawnBody: spawn.body.toString('hex') })];
    const wire = await encodePackets(packets);
    const { useSeed, decodeServerPacket } = requireDecoder();
    const candidates = useSeed(null);
    let offset = 0;
    for (const expectedPacket of packets) {
        const packet = decodeServerPacket(wire, offset, candidates);
        assert.ok(packet);
        assert.equal(packet.proto, expectedPacket.proto);
        assert.deepEqual(packet.body, expectedPacket.body);
        offset += packet.size;
    }
});

test('Pirke uses Qeon row97, never the pembanding map4 comparison', () => {
    const packets = buildEntry({ scene: SCENES.pirke });
    assert.equal(packets[0].body.readUInt16LE(38), 97);
    assert.deepEqual(unpackPosition(packets[0].body.subarray(40, 48)), SCENES.pirke.position);
    assert.deepEqual(packets.map(packet => packet.proto), [0x15, 0x16, 0x23]);
    assert.equal(packets[1].body.length, 3129);
    assert.equal(packets[1].body[0], 3);
});

test('portal destination scenes mirror the source zone [Potal] rows', () => {
    // Row 97 [Potal]: PirkeTown_G_to_Sarronea -> 75/Sarron_east_D_01 and
    // PirkeTown_G_to_gaul_nor -> 65/gaul_north_D_02. The catalog keeps the
    // rounded arrival marker; these are lab warp spawns, not native rules.
    const east = SCENES['sarron-east'];
    assert.equal(east.mapId, 75);
    assert.equal(east.source.row, 75);
    assert.equal(east.source.marker, 'Sarron_east_D_01');
    assert.deepEqual(east.source.markerPosition, [1459.81, 3642.38, 4497.61]);
    assert.deepEqual(east.position, { x: 1460, y: 3642, z: 4498, heading: 0 });
    const west = SCENES['gaul-north'];
    assert.equal(west.mapId, 65);
    assert.equal(west.source.row, 65);
    assert.equal(west.source.marker, 'gaul_north_D_02');
    assert.deepEqual(west.source.markerPosition, [13225.79, 2112.5, 12286.29]);
    assert.deepEqual(west.position, { x: 13226, y: 2113, z: 12286, heading: 0 });
});

test('zone-entry warp core keeps the entry order and target scene fields', () => {
    const frames = buildZoneEntry({ scene: SCENES['sarron-east'], gold: 1234, cash: 5678,
                                    devices: [], npcs: [], mobs: [] });
    assert.deepEqual(frames.map(frame => frame.proto), [0x15, 0x16, 0x16, 0x16, 0x23, 0x01]);
    assert.equal(frames[0].body.readUInt16LE(38), 75);
    assert.deepEqual(unpackPosition(frames[0].body.subarray(40, 48)), SCENES['sarron-east'].position);
    assert.equal(frames[1].body[0], STORAGE_SUBTYPE_BAG);
    assert.equal(frames[1].body.readBigUInt64LE(WALLET_OFFSET), 1234n);
    assert.equal(frames[2].body[0], MALL_LIST_SUBTYPE);
    assert.equal(frames[3].body[0], 0);
    assert.equal(frames[5].body[2], 1);
    assert.equal(frames[5].body.readUInt32LE(3), 5678);
    // Defaults keep the fixture lab scale so a warp without caller state is
    // still a valid entry core.
    const bare = buildZoneEntry({ scene: SCENES.pirke, devices: [], npcs: [], mobs: [] });
    assert.equal(bare[1].body.readBigUInt64LE(WALLET_OFFSET), BigInt(LAB_MAX_GOLD));
    assert.equal(bare[5].body.readUInt32LE(3), LAB_MAX_QASH);
    assert.throws(() => buildZoneEntry({ scene: null }), TypeError);
});

test('zone-entry warp re-creates the destination zone spawns from its catalog', () => {
    // The client destroys the previous zone's objects on a map load, so the
    // warp must carry the destination's own devices and NPC/mob spawns again.
    const marimo = buildZoneEntry({ scene: SCENES['sarron-east'], sceneName: 'sarron-east' });
    assert.equal(marimo.filter(frame => frame.proto === 0x3f).length, 16);
    const marimoEntities = marimo.filter(frame => frame.proto === 0x42);
    assert.equal(marimoEntities.length, 38 + 111); // [NPC/MOB] + [REGEN Point] pools
    assert.equal(marimoEntities.filter(frame => frame.body.readUInt16LE(0) >= MOB_ID_BASE).length, 111);
    for (const row of [160, 161, 162, 164]) {
        assert.ok(marimoEntities.some(frame => frame.body.readUInt16LE(0x31) === row),
                  `Marimo enemy row ${row} must be spawned`);
    }
    const tornado = marimo.find(frame => frame.proto === 0x3f
        && frame.body.readUInt16LE(0) === 844);
    assert.ok(tornado, 'the Marimo tornado gate (row 844) must be spawned');
    assert.equal(tornado.body.readUInt16LE(10), 103);
    assert.equal(tornado.body.readUInt16LE(12), 844); // factory row = the tornado row
    assert.deepEqual(unpackPosition(tornado.body.subarray(2, 10)),
                     { x: 4169, y: 3471, z: 8039, heading: headingDegreesToRaw(350) });
    const cannon = buildZoneEntry({ scene: SCENES['gaul-north'], sceneName: 'gaul-north' })
        .find(frame => frame.proto === 0x3f && frame.body.readUInt16LE(0) === 799);
    assert.ok(cannon, 'the Avalon cannon (row 799) must be spawned');
    assert.equal(cannon.body.readUInt16LE(12), 799);
    // Returning to Pirke restores its 64 NPCs and both gates.
    const back = buildZoneEntry({ scene: SCENES['pirke-d02'], sceneName: 'pirke-d02' });
    assert.equal(back.filter(frame => frame.proto === 0x42).length, 64);
    assert.equal(back.filter(frame => frame.proto === 0x3f).length, 2);
});

test('the 0x33 message frame carries its subtype and string', () => {
    // Handler 0x4ea305 reads the subtype at frame+6 (= body+0) and the string
    // at the frame-relative offset the subtype seeds its cursor with: 11 for
    // the tip subtype 0x08, 13 for the start-point subtype 0x0d (UTF-16).
    const tip = buildServerMessage({ subtype: 0x08, name: 'TIP_Tutorial001' });
    assert.equal(tip.proto, 0x33);
    assert.equal(tip.body[0], 0x08);
    assert.equal(tip.body.subarray(5).toString('ascii'), 'TIP_Tutorial001\0');
    const point = buildServerMessage({ subtype: 0x0d, name: 'Chico_Beach03' });
    assert.equal(point.body[0], 0x0d);
    assert.equal(point.body.subarray(7).toString('utf16le'), 'Chico_Beach03\0');
    assert.throws(() => buildServerMessage({ subtype: 0x08, name: 5 }), TypeError);
});

test('object activation carries the world id and the on/off opcode', () => {
    // S2C 0x6a (handler 0x4dae42) reads a u16 at body+6, looks that object up
    // and calls its activation with 1; S2C 0x68 (handler 0x4dae26) names the
    // same object and calls the method that sets its 0x300000 render flags.
    // Together they are the recorded script's SetObjectActivate(key, 1|0).
    const on = buildObjectActivate({ objectId: 2000 });
    assert.equal(on.proto, 0x6a);
    assert.equal(on.body.length, 2);
    assert.equal(on.body.readUInt16LE(0), 2000);
    const off = buildObjectActivate({ objectId: 153, state: 0 });
    assert.equal(off.proto, 0x68);
    assert.equal(off.body.readUInt16LE(0), 153);
    assert.equal(buildObjectActivate({ objectId: 7, state: 1 }).proto, 0x6a);
    assert.throws(() => buildObjectActivate({ objectId: 70000 }), RangeError);
});

test('object status 0x3d matches the live TU_Step platform sync byte for byte', () => {
    // Handler 0x4da965 resolves the u16 id at body+0 (type-3 objects only)
    // and calls 0x486015(obj, u8 @body+10, u16 @body+11). The live capture
    // (sesi-referensi) sends this exact body for the TU_Step
    // platform id 3502 at t=6.245 and then every ~4.5 s, 79 times total.
    const frame = buildObjectStatus({ objectId: 3502, state: 3, flags: 0 });
    assert.equal(frame.proto, 0x3d);
    assert.equal(frame.body.toString('hex'), 'ae0d0000000000000000030000');
    assert.throws(() => buildObjectStatus({ objectId: 0 }), RangeError);
    assert.throws(() => buildObjectStatus({ objectId: 3502, state: 256 }), RangeError);
});

test('zone entry device overrides keep live fieldC, tail and heading', () => {
    // The tutorial gate re-entry passes explicit devices: cannon_F must
    // reproduce its live 0x3f body byte for byte (row 799, id 2200,
    // fieldC 0, heading 335; live t=1.289) and the 0x15 spawn must pack
    // the M4 arrival (3221,16291,6271) from live t=159.653.
    const frames = buildZoneEntry({ scene: SCENES.tutorial, sceneName: 'tutorial',
        gold: 16, cash: 0,
        position: { x: 3221, y: 6271, z: 16291, heading: 0 },
        devices: [{ row: 799, id: 2200, fieldC: 0, tail: 0,
                    x: 1900, y: 6320, z: 7840, heading: 335 }],
        npcs: [], mobs: [] });
    const spawn = frames.find(frame => frame.proto === 0x15);
    assert.deepEqual(unpackPosition(spawn.body.subarray(40, 48)),
                     { x: 3221, y: 6271, z: 16291, heading: 0 });
    const device = frames.find(frame => frame.proto === 0x3f);
    assert.equal(device.body.toString('hex'), '1f034fd90e00ea01580c9808000000');
});

test('zone entry novice overrides win over template stats (tutorial egress)', () => {
    // Live egress spawn (061441 t=378.997): Lv1, job 1, hp 160, mp 50,
    // stat head [2,2,2,2,2,0,0,4], no owned-skill frames. stats:true
    // alone copies the Lv70 template head (job 122, 9869 HP, SP 399).
    const frames = buildZoneEntry({ scene: SCENES['chico-beach03'], sceneName: 'chico-beach03',
        gold: 12, cash: 0, level: 1, job: 1, hp: 160, mp: 50,
        owned: [], statHead: [2, 2, 2, 2, 2, 0, 0, 4], stats: true,
        quickSlots: readQuickSlots(path.join(__dirname, '../data/catalog/quick-slots.json')),
        npcs: [], mobs: [], devices: [] });
    const spawn = frames.find(frame => frame.proto === 0x15);
    assert.equal(spawn.body.readUInt32LE(13), 160);
    assert.equal(spawn.body.readUInt32LE(17), 50);
    assert.equal(spawn.body.readUInt16LE(21), 1);
    assert.equal(spawn.body.readUInt16LE(23), 1);
    const words = [0, 1, 2, 3, 4, 5, 6, 7].map(i => spawn.body.readUInt16LE(48 + i * 2));
    assert.deepEqual(words, [2, 2, 2, 2, 2, 0, 0, 4]);
    const ready = frames.find(frame => frame.proto === 0x23);
    assert.equal(ready.body.readUInt32LE(2), 160);
    assert.equal(ready.body.readUInt32LE(6), 50);
    const ownedFrame = frames.find(frame => frame.proto === 0x16 && frame.body[0] === 0xe0);
    assert.equal(ownedFrame, undefined);
});

test('water fountain 0x5e/0x3d pair matches the live TU_water_up bounce', () => {
    // Live (sesi-referensi t=139.751): the server answers the
    // grounded pit report at packed (14179, 14848, 5161) heading 276 with
    // 0x5e LINK_TO_DEVICE (char 32 live, device 3503, start == end == that
    // packed position) then 0x3d status (0, 0x4000) for 3503.
    const position = { x: 14179, y: 5161, z: 14848, heading: 276 };
    const link = buildDeviceLink({ characterId: 1, deviceId: 3503,
                                   start: position, end: position });
    assert.equal(link.proto, 0x5e);
    assert.equal(link.body.toString('hex'),
        '0100af0d14c76e00a083140a14c76e00a083140a');
    const status = buildObjectStatus({ objectId: 3503, state: 0, flags: 0x4000 });
    assert.equal(status.proto, 0x3d);
    assert.equal(status.body.toString('hex'), 'af0d0000000000000000000040');
});

test('tutorial fixture carries the live water_up device spawns byte-exact', () => {
    // Entry step 7 of world-tutorial-npc.json: TR_FIRE_UP_2 floor-fire
    // columns (row 527, ids 5602-5613), BG_cannon_F_silver (row 799,
    // id 2200), BG_cannon_R_silver (row 798, id 2201), TU_water_up_ground
    // (row 809, id 3501), TU_Step (row 588, id 3502) and TU_water_up
    // (row 808, id 3503, tail 0x40) precede the 0x42 burst (live t=1.289).
    // Without the 3503 spawn the client's 0x5e handler cannot resolve the
    // fountain; without the cannon spawns the final platform is empty.
    const fixture = JSON.parse(fs.readFileSync(
        path.join(__dirname, '../data/fixtures/world-tutorial-npc.json'), 'utf8'));
    const frames = fixture[7].response_logical_frames
        .map(frame => Buffer.from(frame, 'hex'));
    const bodies = frames.filter(frame => frame.readUInt16LE(2) === 0x3f)
        .map(frame => frame.subarray(6).toString('hex'));
    assert.deepEqual(bodies, [
        '0f023bd763409681050ce215000000',
        '0f023beb64408d81050ce315000000',
        '0f023bf565b08481050ce415000000',
        '0f023b1167e07b01050ce515000000',
        '0f0231d56880c281050ce615000000',
        '0f0231196af0ba81050ce715000000',
        '0f0231656bf0b301050ce815000000',
        '0f02319b6ce0ac01050ce915000000',
        '0f021ea66cb0f081040cea15000000',
        '0f022cfb6d40ea81040ceb15000000',
        '0f022c3f6f30e401040cec15000000',
        '0f022c9b7020de01040ced15000000',
        '1f034fd90e00ea01580c9808000000',
        '1e03b4a660802084730b9908000000',
        '29034e476e909f83360aad0d000000',
        '4c02f57a56b03201880bae0d030000',
        '28034d476e609f83360aaf0d000040',
    ]);
    // The entity burst is the live 38-row set minus the BG wyvern rows
    // (seq8/9 pair plus LINK 3004 and model 3005 spawns): the scene06
    // client script places its own wyverns at those spots, so server
    // spawns doubled every arena wyvern on the foot route.
    const entityIds = frames.filter(frame => frame.readUInt16LE(2) === 0x42)
        .map(frame => frame.readUInt16LE(6));
    assert.equal(entityIds.length, 32);
    assert.ok(!entityIds.includes(2008));
    assert.ok(!entityIds.includes(2009));
    const entityTemplates = frames.filter(frame => frame.readUInt16LE(2) === 0x42)
        .map(frame => frame.readUInt16LE(6 + 0x31));
    assert.ok(!entityTemplates.includes(3004));
    assert.ok(!entityTemplates.includes(3005));
    // Cannon_R launch pair (live t=150.942): status (1, 0) then link from
    // the trigger report to TG_hand seq 109 (charId lab 1, live 32).
    const status = buildObjectStatus({ objectId: 2201, state: 1, flags: 0 });
    assert.equal(status.body.toString('hex'), '99080000000000000000010000');
    const link = buildDeviceLink({ characterId: 1, deviceId: 2201,
        start: { x: 12401, y: 5930, z: 16835, heading: 335 },
        end: { x: 8943, y: 6434, z: 18115, heading: 335 } });
    assert.equal(link.body.toString('hex'),
        '010099084fe360301c04950b4fdf45306c04910c');
});

test('the combat hit frame carries attacker, target, flag and damage', () => {
    // S2C 0x4e, handler 0x4dcbd0: body+0 attacker, body+2 target, body+4 flag
    // byte, body+5 damage u16. A live capture answered 50 swings with 72 such
    // frames, e.g. "2100 c80f 00 650300" = 33 -> 4040, 869 damage.
    const live = Buffer.from('2100c80f00650300', 'hex');
    assert.equal(live.readUInt16LE(0), 33);
    assert.equal(live.readUInt16LE(2), 4040);
    assert.equal(live.readUInt8(4), 0);
    assert.equal(live.readUInt16LE(5), 869);

    const hit = buildDamage({ attackerId: 33, targetId: 4040, damage: 869 });
    assert.equal(hit.proto, 0x4e);
    assert.equal(hit.body.length, DAMAGE_BODY_BYTES);
    assert.equal(hit.body.toString('hex'), live.toString('hex'));

    const kill = buildDamage({ attackerId: 33, targetId: 4040, damage: 80,
                               flags: DAMAGE_FLAG_KILL });
    assert.equal(kill.body.readUInt8(4), 1);
    assert.equal(kill.body.readUInt16LE(5), 80);
    assert.equal(buildDamage({ attackerId: 4040, targetId: 33, damage: 32 })
        .body.toString('hex'), 'c80f210000200000');
    assert.throws(() => buildDamage({ targetId: 2000, damage: 0 }), RangeError);
    assert.throws(() => buildDamage({ targetId: 70000, damage: 1 }), RangeError);
});

test('skill impact 0x62 replays the cast swing on the caster: skill id, actor, flag', () => {
    // S2C 0x62, handler 0x4dabf5: body+0 replayed action id, body+2 the actor
    // entity resolving the action (0x41db53 -> vtable+0x78 + 0x48125c). Live
    // captures/sesi-referensi.txt answered the cast at t=56.542 one
    // ms later with `1e09 2000 00`: skill 2334 replayed by character 32.
    const live = Buffer.from('1e09200000', 'hex');
    assert.equal(live.readUInt16LE(0), 2334);
    assert.equal(live.readUInt16LE(2), 32);
    assert.equal(live.readUInt8(4), 0);

    const replay = buildSkillImpact({ skillId: 2334, actorId: 32 });
    assert.equal(replay.proto, 0x62);
    assert.equal(replay.body.length, SKILL_IMPACT_BODY_BYTES);
    assert.equal(replay.body.toString('hex'), live.toString('hex'));

    // The lab's own answer: the lab player id, zero flag.
    const lab = buildSkillImpact({ skillId: 2334, actorId: 1 });
    assert.equal(lab.body.toString('hex'), '1e09010000');
    assert.throws(() => buildSkillImpact({ actorId: 1 }), /skillId/);
});

test('skill hit 0x66 follows the live layout: victim, attacker, skill id, hit index, damage', () => {
    // S2C 0x66, handler 0x4dcc7f: body+0 victim (0x41db53), body+2 attacker
    // (0x4120a0), body+4 AListSkill id validated by four IsValidSkill checks
    // (assert AListSkill.h lines 391/398/402/441), body+6 hit index, body+7
    // damage, body+9 zero. Live captures/sesi-referensi.txt windspin
    // hits: "c70f 2400 1e09 03 2407 0000" = 2334 hit entity 4039 by 36 for 1828.
    const live = Buffer.from('c70f24001e090324070000', 'hex');
    assert.equal(live.readUInt16LE(0), 4039);
    assert.equal(live.readUInt16LE(2), 36);
    assert.equal(live.readUInt16LE(4), 2334);
    assert.equal(live.readUInt8(6), 3);
    assert.equal(live.readUInt16LE(7), 1828);
    assert.equal(live.readUInt16LE(9), 0);

    const hit = buildSkillDamage({ attackerId: 36, targetId: 4039, skillId: 2334,
                                   damage: 1828, flags: 3 });
    assert.equal(hit.proto, 0x66);
    assert.equal(hit.body.length, SKILL_DAMAGE_BODY_BYTES);
    assert.equal(hit.body.toString('hex'), live.toString('hex'));

    // The player's own cast in the lab: the crash run's reply rebuilt with the
    // skill id in the skill slot instead of the creature id (which carried row
    // 2037 into IsValidSkill — the AListSkill.h:391 dialog).
    const cast = buildSkillDamage({ attackerId: 1, targetId: 2037, skillId: 2334,
                                    damage: 610 });
    assert.equal(cast.body.toString('hex'), 'f50701001e090062020000');
    // A skill kill signals on the flag byte, damage stays intact.
    assert.equal(buildSkillDamage({ targetId: 2000, skillId: 2334, damage: 80,
                                    flags: 1 }).body.readUInt8(6), 1);
    // body[10] is the status mask the 0x66 handler (0x4dcc7f) hands to
    // 0x483b2a: bit i applies status slot i of the skill row (+0x78 + i*2).
    // The short frame keeps it 0 (damage-only branch); the buff answer sets
    // the bit and the extended flag, which is the only branch that reaches
    // the status application (0x483fd7).
    const buff = buildSkillDamage({ targetId: 1, attackerId: 1, skillId: 49,
                                    damage: 0, statusMask: 1 });
    assert.equal(buff.body.readUInt8(9), 0);
    assert.equal(buff.body.readUInt8(10), 1);
    assert.equal(buff.body.toString('hex'), '0100010031000000000001');
    assert.throws(() => buildSkillDamage({ targetId: 1, skillId: 49,
                                           statusMask: 0x40 }), /statusMask/);
    // Extended hit frame: live's 20-byte effect shape (`41 ec ff` tail).
    const effect = buildSkillDamage({ targetId: 1, attackerId: 1, skillId: 49,
                                      damage: 0, statusMask: 1,
                                      statusValues: [-20, 0, 0, 0],
                                      extended: true });
    // 19 bytes: the encoder adds the 6-byte header, so the declared size is
    // 25 — sizeof(fsv_DAMAGE_OF_SKILL_1), the value live sends and the client
    // asserts (AClientNetRecv.cpp:8901).
    assert.equal(effect.body.length, 19);
    assert.equal(effect.body.readUInt8(10), 0x41);
    assert.equal(effect.body.toString('hex'),
                 '0100010031000000000041ecff000000000000');
    assert.throws(() => buildSkillDamage({ targetId: 2048, damage: 10 }),
                  /skillId/);
});

test('targeted cast confirm 0x63 follows the live layout byte for byte', () => {
    // S2C 0x63 answers a C2S 0x63 targeted-skill request ([owned index]
    // [target][hit]): [skill][actor][target][zeros...][hit at byte 16].
    // Live 20261020 t=28.762 (2331 on 4041, hit 0) and t=30.324 (2332 on
    // 4041, hit 1) — the lab builder must reproduce both exactly.
    const live0 = buildSkillTargetCast({ skillId: 2331, actorId: 32,
                                         targetId: 4041, hit: 0 });
    assert.equal(live0.proto, SKILL_TARGET_CAST_OPCODE);
    assert.equal(live0.body.length, SKILL_TARGET_CAST_BODY_BYTES);
    assert.equal(live0.body.toString('hex'),
                 '1b092000c90f0000000000000000000000');
    const live1 = buildSkillTargetCast({ skillId: 2332, actorId: 32,
                                         targetId: 4041, hit: 1 });
    assert.equal(live1.body.toString('hex'),
                 '1c092000c90f0000000000000000000001');
    assert.throws(() => buildSkillTargetCast({ actorId: 1, targetId: 1 }),
                  /skillId/);
    assert.throws(() => buildSkillTargetCast({ skillId: 2331, targetId: 1,
                                                hit: 0x100 }), /hit/);
});

test('skill settle 0x67 ends the swing: the caster resets to idle', () => {
    // S2C 0x67, handler 0x4e2c48: body+0 is the actor whose current skill
    // action is reset to idle (0x46700a, action id 8) after 0x481412 toggles
    // its skill marker. Live captures/sesi-referensi.txt answered
    // the empty cast at t=96.039 with the impact at 96.085 and `2000` at
    // 96.086 = the live character 32.
    const live = Buffer.from('2000', 'hex');
    assert.equal(live.readUInt16LE(0), 32);

    const settle = buildSkillSettle({ actorId: 32 });
    assert.equal(settle.proto, 0x67);
    assert.equal(settle.body.length, SKILL_SETTLE_BODY_BYTES);
    assert.equal(settle.body.toString('hex'), live.toString('hex'));

    // The lab player settles the same way.
    assert.equal(buildSkillSettle().body.toString('hex'), '0100');
});

test('skill cast end 0x6a clears the cast lock: the whirl stops', () => {
    // S2C 0x6a, handler 0x4dae42: body+0 is the actor whose action concludes
    // via 0x481412(entity, 1) — the argument-1 branch that clears the full
    // cast-lock mask (0xffcfffff), unlike the 0x67 settle's single-bit clear.
    // Live captures/sesi-referensi.txt sent `0x6a 2000` ~2.5-2.9 s
    // after EVERY one of the nine windspin casts (impact to cast end deltas
    // 2.873/2.585/2.596/2.523/2.772/2.920/2.534/2.928/2.948 s, matching skill
    // row 2334's 발동후 유지 시간 = 2500 ms hold). The lab run that replayed
    // only impact+settle left the whirl looping (interactive-20261022-150446).
    const live = Buffer.from('2000', 'hex');
    assert.equal(live.readUInt16LE(0), 32);

    const castEnd = buildSkillCastEnd({ actorId: 32 });
    assert.equal(castEnd.proto, 0x6a);
    assert.equal(castEnd.body.length, SKILL_CAST_END_BODY_BYTES);
    assert.equal(castEnd.body.toString('hex'), live.toString('hex'));

    // The lab player's own cast end.
    assert.equal(buildSkillCastEnd().body.toString('hex'), '0100');
});

test('the kill reward frame carries the new total experience', () => {
    // S2C 0x5a, handler 0x4da334 -> 0x4906da: body+0 is the new total, stored
    // at [character+0x5760]; the client prints the delta. Live bodies were
    // "3f02000000000000000000000000" (575) and "7e040000..." (1150).
    const live = Buffer.from('3f02000000000000000000000000', 'hex');
    assert.equal(live.length, 14);
    const frame = buildExpGain({ total: 575 });
    assert.equal(frame.proto, 0x5a);
    assert.equal(frame.body.length, EXP_BODY_BYTES);
    assert.equal(frame.body.toString('hex'), live.toString('hex'));
    assert.equal(buildExpGain({ total: 1150 }).body.readUInt32LE(0), 1150);
    assert.throws(() => buildExpGain({ total: -1 }), RangeError);
});

test('the level-up frame reproduces the captured 0x5b body', () => {
    // captures/sesi-referensi.txt t=261.481: Lv23 -> 24, bar reset
    // to 5.827; the 9-byte tail is a SP/stat-point candidate (not proven).
    const live = Buffer.from('11001800c31600000a0000000000000a00', 'hex');
    assert.equal(live.length, 17);
    const frame = buildLevelUp({ characterId: 17, level: 24, exp: 0x16c3,
                                 tail: Buffer.from('0a0000000000000a00', 'hex') });
    assert.equal(frame.proto, 0x5b);
    assert.equal(frame.body.length, LEVELUP_BODY_BYTES);
    assert.equal(frame.body.toString('hex'), live.toString('hex'));
    assert.throws(() => buildLevelUp({ tail: Buffer.alloc(8) }), RangeError);
});

test('the learn-skill reply reproduces all four captured 0x61 bodies', () => {
    // captures/sesi-referensi{023712,023914,024428,031222}.s2c.txt:
    // level, row, remaining SP and the 30*level^2 gold fee.
    const samples = [
        [{ level: 10, row: 1558, sp: 12, fee: 3000 }, '010a16060c0000000000b80b0000'],
        [{ level: 11, row: 1538, sp: 10, fee: 3000 }, '010b02060a0000000000b80b0000'],
        [{ level: 12, row: 1948, sp: 8, fee: 3000 }, '010c9c07080000000000b80b0000'],
        [{ level: 13, row: 1581, sp: 17, fee: 4320 }, '010d2d06110000000000e0100000'],
    ];
    for (const [options, live] of samples) {
        const frame = buildLearnSkill(options);
        assert.equal(frame.proto, 0x61);
        assert.equal(frame.body.length, LEARN_SKILL_BODY_BYTES);
        assert.equal(frame.body.toString('hex'), live);
    }
    assert.throws(() => buildLearnSkill({ row: 0 }), RangeError);
});

test('the SP update frame reproduces the captured 0x61 subtype-e0 bodies', () => {
    // captures 190213 (entry SP 5, post-level-up 10) and 030756 (SP 20);
    // each equals the same 0x15 body's u16@0x3a.
    for (const [sp, live] of [[5, 'e00000000500'], [10, 'e00000000a00'],
                              [20, 'e00000001400']]) {
        const frame = buildSpUpdate({ sp });
        assert.equal(frame.proto, 0x61);
        assert.equal(frame.body.length, SP_UPDATE_BODY_BYTES);
        assert.equal(frame.body.toString('hex'), live);
    }
});

test('the XP-loss message reproduces the captured 0x33 subtype-8a body', () => {
    // captures/sesi-referensi.txt t=436.324 after the townstone
    // respawn: subtype 8a, the text, then the sender name.
    const live = Buffer.from(
        '8a596f75206c6f73742033313338352058502e0053797374656d00', 'hex');
    const frame = buildXpLossMessage({ amount: 31385 });
    assert.equal(frame.proto, 0x33);
    assert.equal(frame.body.toString('hex'), live.toString('hex'));
});

test('the tutorial skip zone entry lands on the captured Chico_Beach03 marker', () => {
    // heva_itemetc row 92 (tp_Chico_Beach03) names zone Chico_Beach03; the live
    // session captures/sesi-referensi answered the SKIP use with a
    // mapId 4 entry whose packed position (body+40) decodes to the zone's _S
    // marker, so the warp-item path must resolve the zone and reuse that marker.
    assert.equal(sceneNameForZone('Chico_Beach03'), 'chico-beach03');
    assert.equal(sceneNameForZone('T_Chico'), 't-chico'); // generated scene (row 2 has a MIF)
    assert.equal(sceneNameForZone(''), null);
    assert.equal(sceneNameForZone(undefined), null);
    const scene = SCENES['chico-beach03'];
    assert.equal(scene.mapId, 4);
    assert.equal(scene.zone, 'Chico_Beach03');
    assert.deepEqual(scene.position, { x: 7467, y: 1740, z: 25944, heading: 0 });
    const frames = buildZoneEntry({ scene, sceneName: 'chico-beach03' });
    assert.equal(frames[0].body.readUInt16LE(38), 4);
    assert.deepEqual(unpackPosition(frames[0].body.subarray(40, 48)), scene.position);
    assert.equal(frames.filter(frame => frame.proto === 0x3f).length, 7);
    const entities = frames.filter(frame => frame.proto === 0x42);
    assert.equal(entities.length, 92 + 217);
    assert.ok(entities.some(frame => frame.body.readUInt16LE(0x31) === 2047),
              'the beach warp NPC NPC_HA_KAI_N_BEACH must be spawned');
});

test('map id resolves back to a scene and an explicit position patches the spawn', () => {
    // Persistence stores only the map id, so the resume entry must resolve it.
    assert.equal(sceneNameForMapId(4), 'chico-beach03');
    assert.equal(sceneNameForMapId(99999), null);
    assert.equal(sceneNameForMapId('4'), null);

    const position = { x: 111, y: 222, z: 333, heading: 4 };
    const frames = buildZoneEntry({ scene: SCENES['chico-beach03'],
                                    sceneName: 'chico-beach03', position });
    const spawn = frames.find(frame => frame.proto === 0x15);
    assert.equal(spawn.body.readUInt16LE(38), 4);
    assert.deepEqual(spawn.body.subarray(40, 48), packPosition(position));
});

test('zone-entry warp core appends destination gate devices', () => {
    // Sarron_east MIF [DEVICE Info] places BG_gate_ff_01 (row 818) at
    // (881, 3663, 4653) next to its Sarron_east_P_01 return portal.
    const frames = buildZoneEntry({ scene: SCENES['sarron-east'], npcs: [], mobs: [],
                                    devices: [{ row: 818, id: 201, x: 881, y: 3663, z: 4653 }] });
    assert.deepEqual(frames.map(frame => frame.proto), [0x15, 0x16, 0x16, 0x16, 0x23, 0x01, 0x3f]);
    const device = frames[6];
    assert.equal(device.body.length, DEVICE_SPAWN_BYTES);
    assert.equal(device.body.readUInt16LE(0), 818);
    assert.equal(device.body.readUInt16LE(10), 201);
    assert.equal(device.body.readUInt16LE(12), 818); // factory row (arg2) must be non-zero
    assert.deepEqual(unpackPosition(device.body.subarray(2, 10)),
                     { x: 881, y: 3663, z: 4653, heading: 0 });
});

test('subtype-3 wallet writes the u64 gold field ahead of the item block', () => {
    // Native 0x4dcb0a: SetMoney reads u64 lo/hi at body+1/+5, then copies
    // exactly 130 x 24-byte entries from body+9 (0xc30 bytes).
    const [spawn, storage, ready] = buildEntry({ scene: SCENES.pirke, gold: LAB_MAX_GOLD });
    assert.deepEqual([spawn.proto, storage.proto, ready.proto], [0x15, 0x16, 0x23]);
    assert.equal(storage.body.readUInt8(0), 3);
    assert.equal(storage.body.readBigUInt64LE(WALLET_OFFSET), BigInt(LAB_MAX_GOLD));
    assert.equal(storage.body.length, STORAGE_BODY_BYTES);
    // Page headers stay zero until a caller supplies one (--bag-header).
    assert.deepEqual(storage.body.subarray(9), Buffer.alloc(STORAGE_BODY_BYTES - 9));
    assert.equal(buildEntry({ scene: SCENES.pirke })[1].body.readBigUInt64LE(WALLET_OFFSET), 0n);
});

test('wallet accepts the full u64 range and rejects invalid amounts', () => {
    assert.equal(buildStorageBlock({ gold: 0xFFFFFFFFFFFFFFFFn }).readBigUInt64LE(WALLET_OFFSET),
                 0xFFFFFFFFFFFFFFFFn);
    assert.throws(() => buildStorageBlock({ gold: -1 }), RangeError);
    assert.throws(() => buildStorageBlock({ gold: 2n ** 64n }), RangeError);
    assert.throws(() => buildStorageBlock({ gold: 1.5 }), TypeError);
});

test('bag item entries use the native AInventory key layout', () => {
    // 0x4f3dd8 unpacks type at bits 0..5 and contentNum at bits 6..19;
    // 0x4f8e7f returns the count at bits 20..51. 0x4df585-style stride is 24B.
    const entry = encodeItemEntry({ type: 4, content: 1, count: 40 });
    assert.equal(entry.length, ITEM_ENTRY_BYTES);
    assert.deepEqual([...entry.subarray(0, 8)], [0x44, 0x00, 0x80, 0x02, 0, 0, 0, 0]);
    assert.deepEqual(decodeItemEntry(entry),
                     { type: 4, content: 1, count: 40, value8: 0, unique: 0, payload: 0 });
    const wide = decodeItemEntry(encodeItemEntry({ type: 3, content: 0x3fff, count: 0xffffffff }));
    assert.deepEqual(wide, { type: 3, content: 0x3fff, count: 0xffffffff, value8: 0, unique: 0, payload: 0 });
    assert.equal(decodeItemEntry(encodeItemEntry({ type: 4, content: 131, count: 0, value8: 0x40000 })).value8,
                 0x40000);
    for (const bad of [{ type: 64 }, { type: -1 }, { content: 0x4000 }, { content: -1 },
                       { count: -1 }, { count: 0x100000000 }]) {
        assert.throws(() => encodeItemEntry({ ...bad }), RangeError);
    }
    assert.throws(() => encodeItemEntry({ type: 4, content: 1, count: 1.5 }), RangeError);
    assert.throws(() => decodeItemEntry(Buffer.alloc(23)), TypeError);
});

test('storage block puts bag items after the page headers', () => {
    const items = [{ type: 4, content: 1, count: 40 }, { type: 4, content: 21, count: 40 }];
    const storage = buildStorageBlock({ gold: LAB_MAX_GOLD, items });
    assert.equal(storage.length, STORAGE_BODY_BYTES);
    assert.equal(storage.readUInt8(0), 3);
    assert.equal(storage.readBigUInt64LE(WALLET_OFFSET), BigInt(LAB_MAX_GOLD));
    // Item rooms carry the mandatory Traveler's Bag page header in entry 0: the
    // bag-icon refresh path needs it to open page 0 (runs bag-click-01/02);
    // entries 1..4 stay zero unless a caller supplies their own headers.
    assert.deepEqual(decodeItemEntry(storage.subarray(9, 9 + ITEM_ENTRY_BYTES)),
                     { ...BAG_HEADER_ENTRY, unique: 0, payload: 0 });
    assert.deepEqual(storage.subarray(9 + ITEM_ENTRY_BYTES, 9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES),
                     Buffer.alloc((BAG_PAGE_HEADERS - 1) * ITEM_ENTRY_BYTES));
    const explicitEmpty = buildStorageBlock({ items, headers: [] });
    assert.deepEqual(explicitEmpty.subarray(9, 9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES),
                     Buffer.alloc(BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES));
    const offset = 9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES;
    const first = decodeItemEntry(storage.subarray(offset, offset + 24));
    const second = decodeItemEntry(storage.subarray(offset + 24, offset + 48));
    assert.deepEqual([first.type, first.content, first.count], [4, 1, 40]);
    assert.deepEqual([second.type, second.content, second.count], [4, 21, 40]);
    assert.throws(() => buildStorageBlock({ gold: -1 }), RangeError);
    assert.throws(() => buildStorageBlock({ items: new Array(BAG_ITEM_SLOTS + 1).fill({}) }), RangeError);
    assert.throws(() => buildStorageBlock({ items: 'nope' }), RangeError);
    assert.throws(() => buildStorageBlock({ headers: new Array(BAG_PAGE_HEADERS + 1).fill({}) }), RangeError);
});

test('item packet 0x54 carries subtype, slot and the 24-byte entry', () => {
    // Native 0x4e9905: subtype at body+2, slot u16 at body+3, entry at body+5;
    // subtype 5 routes through AddItem 0x4f45d7 which notifies the bag UI.
    const packet = buildItemPacket({ slot: 3, type: 4, content: 1, count: 40 });
    assert.equal(packet.proto, 0x54);
    assert.equal(packet.body.length, ITEM_PACKET_BODY_BYTES);
    assert.equal(packet.body[2], ITEM_PACKET_SUBTYPE_ACQUIRED);
    assert.equal(packet.body.readUInt16LE(3), 3);
    assert.deepEqual([...packet.body.subarray(5, 13)], [0x44, 0x00, 0x80, 0x02, 0, 0, 0, 0]);
    assert.deepEqual(decodeItemEntry(packet.body.subarray(5, 29)),
                     { type: 4, content: 1, count: 40, value8: 0, unique: 0, payload: 0 });
    assert.throws(() => buildItemPacket({ slot: 0x10000, type: 4, content: 1 }), RangeError);
    assert.throws(() => buildItemPacket({ slot: 1, type: 4, content: 1, subtype: 6 }), RangeError);
});

test('fixture carries the bag header and items in the 0x16 blob', async () => {
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const items = [{ type: 4, content: 1, count: 40 }, { type: 4, content: 21, count: 40 }];
    assert.deepEqual(parseBagHeader('4:131:1:262144'), { type: 4, content: 131, count: 1, value8: 262144 });
    assert.deepEqual(parseBagHeader('4:131:25'), { type: 4, content: 131, count: 25 });
    assert.throws(() => parseBagHeader('4:131'), /type:content:count/);
    const fixture = await createFixture(base, 'pirke', { npcs: false, items });
    const step = fixture.at(-1);
    assert.equal(step.response_logical_frames.length, 6);
    const protos = step.response_logical_frames.map(frame => Buffer.from(frame, 'hex').readUInt16LE(2));
    assert.deepEqual(protos, [0x15, 0x16, 0x16, 0x16, 0x23, 0x01]);
    const body = Buffer.from(step.response_logical_frames[1], 'hex').subarray(6);
    // Item rooms default blob entry 0 to the mandatory Traveler's Bag header;
    // explicit headers: [] keeps it zero for control fixtures (bag-click-02).
    assert.deepEqual(decodeItemEntry(body.subarray(9, 33)),
                     { ...BAG_HEADER_ENTRY, unique: 0, payload: 0 });
    assert.equal(body.readUInt32LE(9 + 5 * 24 + 8), 40 << 16);
    const withoutHeader = await createFixture(base, 'pirke', { npcs: false, items, headers: [] });
    const plainBody = Buffer.from(withoutHeader.at(-1).response_logical_frames[1], 'hex').subarray(6);
    assert.deepEqual(plainBody.subarray(9, 33), Buffer.alloc(24));
    const withHeader = await createFixture(base, 'pirke', { npcs: false, items,
                                                            headers: [parseBagHeader('4:131:1:262144')] });
    const headerBody = Buffer.from(withHeader.at(-1).response_logical_frames[1], 'hex').subarray(6);
    assert.deepEqual(decodeItemEntry(headerBody.subarray(9, 33)),
                     { type: 4, content: 131, count: 1, value8: 262144, unique: 0, payload: 0 });
    assert.deepEqual(decodeItemEntry(headerBody.subarray(9 + 5 * 24, 9 + 6 * 24)),
                     { type: 4, content: 1, count: 40, value8: 40 << 16, unique: 0, payload: 0 });
    await assert.rejects(createFixture(base, 'pirke', { headers: new Array(BAG_PAGE_HEADERS + 1).fill({}) }),
                         RangeError);
    const withPackets = await createFixture(base, 'pirke', { npcs: false, items, itemPackets: true });
    assert.deepEqual(withPackets.at(-1).response_logical_frames.length, 8);
    const noSync = await createFixture(base, 'pirke', { npcs: false, items, bagSync: false });
    assert.deepEqual(noSync.at(-1).response_logical_frames.map(frame => Buffer.from(frame, 'hex').readUInt16LE(2)),
                     [0x15, 0x16, 0x23, 0x01]);
    assert.match(step.description, /2 bag item\(s\)/);
});

test('subtype-0 sync layout and the subtype-0xe2 mall list match the native readers', async () => {
    // 0x4dc5f4 default branch: 9-byte prefix, two 20x24B lists, then the 117B
    // and 388B blocks; the capture referensi is exactly 1474 bytes and its lone
    // 0xff lands at manager+0x472c (block C offset 0x20) in the live dumps.
    const sync = buildBagSync();
    assert.equal(sync.proto, 0x16);
    assert.equal(sync.body.length, BAG_SYNC_BODY_BYTES);
    assert.equal(BAG_SYNC_LIST0_OFFSET, 9);
    assert.equal(BAG_SYNC_LIST1_OFFSET, 489);
    assert.equal(BAG_SYNC_BLOCK_C_OFFSET, 969);
    assert.equal(BAG_SYNC_BLOCK_D_OFFSET, 1086);
    assert.equal(BAG_SYNC_BLOCK_D_OFFSET + BAG_SYNC_BLOCK_D_BYTES, BAG_SYNC_BODY_BYTES);
    assert.deepEqual([...sync.body.subarray(0, BAG_SYNC_LIST0_OFFSET)], Array(BAG_SYNC_LIST0_OFFSET).fill(0));
    assert.equal(sync.body[BAG_SYNC_BLOCK_C_OFFSET + 0x20], 0xff); // manager+0x472c gate
    const zeroed = buildBagSync({ body: Buffer.alloc(BAG_SYNC_BODY_BYTES) });
    assert.deepEqual(zeroed.body, Buffer.alloc(BAG_SYNC_BODY_BYTES));
    assert.throws(() => buildBagSync({ body: Buffer.alloc(0) }), /subtype 0/);
    assert.throws(() => buildBagSync({ body: Buffer.from([1, 0]) }), /subtype 0/);
    assert.throws(() => buildBagSync({ body: Buffer.alloc(4096) }), /logical frame/);
    // 0x4dc9d7: memcpy(manager+0x463, body+1, 0x5a0) plus a second 0x5a0 block
    // for the exact two-block logical length 0xb47.
    const mall = buildMallList();
    assert.equal(mall.proto, 0x16);
    assert.equal(mall.body[0], MALL_LIST_SUBTYPE);
    assert.equal(mall.body.length, MALL_LIST_BODY_BYTES);
    assert.equal(mall.body.length + 6, 0xb47);
    assert.deepEqual(mall.body.subarray(1), Buffer.alloc(MALL_LIST_BODY_BYTES - 1));
    const filled = buildMallList({ entries: [{ type: 7, content: 3, count: 1 },
                                             { type: 4, content: 1, count: 2 }] });
    assert.equal(filled.body[1], 0xc7); // key low byte: type 7 | content 3 << 6
    assert.deepEqual(decodeItemEntry(filled.body.subarray(1, 25)),
                     { type: 7, content: 3, count: 1, value8: 0, unique: 0, payload: 0 });
    assert.deepEqual(decodeItemEntry(filled.body.subarray(1 + 24, 1 + 48)),
                     { type: 4, content: 1, count: 2, value8: 0, unique: 0, payload: 0 });
    assert.equal(filled.body[1 + MALL_LIST_ENTRIES * 24], 0); // second block stays empty
    assert.throws(() => buildMallList({ entries: new Array(MALL_LIST_ENTRIES * 2 + 1).fill({ type: 0 }) }),
                  RangeError);
    // The fixture orders the mall list before the sync: the sync path validates
    // the list (AItem.cpp:840), so world entry must initialize it first.
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const fixture = await createFixture(base, 'pirke', { npcs: false });
    const frames = fixture.at(-1).response_logical_frames.map(frame => Buffer.from(frame, 'hex'));
    assert.equal(frames[2][6], MALL_LIST_SUBTYPE);
    assert.equal(frames[2].length, MALL_LIST_BODY_BYTES + 6);
    assert.equal(frames[3][6], 0);
    assert.equal(frames[3].length, BAG_SYNC_BODY_BYTES + 6);
    assert.match(fixture.at(-1).description, /0x16 subtype-0 sync after an empty 0x16 subtype-0xe2 mall list/);
});

test('quick slots fill the 0xe2 bar list and the 0xe0 owned-skill list', async () => {
    // The action bar is server data: 0x16 subtype-0xe2 carries two 60 x 24B
    // pages (char+0x463 number row, char+0xa03 letter row) and 0x16
    // subtype-0xe0 carries the u16 list of skills the character owns
    // (char+0x5046), which the bar filters on. The learned list (the 0x15 body
    // block 0x308) is a different list: the client builds its skill-window
    // command objects from those records, and it crashes on a skill id its own
    // table does not know (skill 2334), so the two lists are separate.
    const spec = { skills: [{ id: 201, name: 'SK_c_act_PowerStamp_01' },
                            { id: 246, name: 'SK_c_act_HeavyStamp_03' }],
                   items: [{ kind: 4, index: 8, count: 30, name: 'CU_HPPOTION_DELUXE' }],
                   learned: [201, 244, 246], owned: [201, 246] };
    const entries = quickSlotEntries(spec);
    assert.deepEqual(entries.map(entry => [entry.type, entry.content]),
                     [[QUICK_SLOT_SKILL_KIND, 201], [QUICK_SLOT_SKILL_KIND, 246], [4, 8]]);
    assert.equal(entries[2].value8, 30 << 16);
    const owned = buildOwnedSkillList(spec.owned);
    assert.equal(owned.proto, 0x16);
    assert.equal(owned.body[0], 0xe0);
    assert.equal(owned.body.length, 1 + 2 * LEARNED_SKILL_BYTES);
    assert.equal(owned.body.length + 6, 0x70f);
    assert.deepEqual([...owned.body.subarray(1, 5)], [201, 0, 246, 0]);
    assert.deepEqual(owned.body.subarray(1, 1 + LEARNED_SKILL_BYTES),
                     owned.body.subarray(1 + LEARNED_SKILL_BYTES));

    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const fixture = await createFixture(base, 'pirke', { npcs: false, quickSlots: spec });
    const frames = fixture.at(-1).response_logical_frames.map(frame => Buffer.from(frame, 'hex'));
    assert.equal(frames[2][6], MALL_LIST_SUBTYPE);           // the bar list
    assert.equal(frames[3][6], 0xe0);                        // the owned skills
    assert.equal(frames[4][6], 0);                          // the subtype-0 sync
    assert.deepEqual(decodeItemEntry(frames[2].subarray(7, 31)),
                     { type: QUICK_SLOT_SKILL_KIND, content: 201, count: 1, value8: 0, unique: 0, payload: 0 });
    assert.deepEqual(decodeItemEntry(frames[2].subarray(7 + 48, 7 + 72)),
                     { type: 4, content: 8, count: 30, value8: 30 << 16, unique: 0, payload: 0 });
    assert.match(fixture.at(-1).description, /Action bar: 2 skill\(s\) and 1 item\(s\)/);

    // The 0x15 body must NOT carry learned records at the old 0x308
    // offset: that region is the quest slot table source (Blok2), and
    // skill ids written there rendered as phantom quests that crashed
    // the quest window on click (10 Des). Learned state rides the
    // bitmap at 0x5ec instead; the slot table stays zero.
    const spawn = frames[0].subarray(6);
    const slotWords = [];
    for (let index = 0; index < 6; index += 1) {
        slotWords.push(spawn.readUInt16LE(LEARNED_SKILL_BODY_OFFSET + index * LEARNED_SKILL_RECORD_BYTES));
    }
    assert.deepEqual(slotWords, [0, 0, 0, 0, 0, 0]);
    for (const id of [201, 244, 246]) {
        const at = LEARNED_BITMAP_BODY_OFFSET + (id >> 3);
        assert.equal((spawn[at] >> (id & 7)) & 1, 1, `learned bitmap bit for ${id}`);
    }

    // The shipped catalog is the default bar of the lab fixtures.
    const catalog = readQuickSlots(path.join(__dirname, '../data/catalog/quick-slots.json'));
    assert.ok(catalog.skills.length > 0);
    assert.ok(catalog.items.length > 0);
    assert.ok(catalog.owned.length > 0);
    // The client only draws a bar entry it owns (0x4f588c); the reverse is
    // not required -- an unlocked skill may be owned without a bar slot.
    const ownedIds = new Set(catalog.owned);
    assert.ok(catalog.skills.every((skill) => ownedIds.has(skill.id)));
    assert.ok(catalog.extraSkills.every((skill) => ownedIds.has(skill.id)));
    assert.throws(() => readQuickSlots(path.join(__dirname, '../data/fixtures/game-transfer.json')), /quick slot/);

    // A use reply that consumed an item pushes the bar again (0x16 subtype
    // 0xe2) and the subtype-0 sync that makes the client redraw it.
    const used = buildUseReply({ container: 3, slot: 0, items: [], gold: 0,
                                 item: { type: 4, content: 8, count: 29 },
                                 entry: { type: 4, content: 8, count: 28, value8: 28 << 16 },
                                 barBody: buildQuickSlotBar(catalog, { '4:8': 28 }).body.toString('hex'),
                                 syncBody: buildBagSync().body.toString('hex') });
    const barFrame = used.frames.find(frame => frame.proto === 0x16 && frame.body[0] === 0xe2);
    assert.ok(barFrame, 'the use reply carries the refreshed bar');
    assert.equal(barFrame.body.length, MALL_LIST_BODY_BYTES);
    // The bar entry of the used item sits right after the skill entries.
    const itemSlot = catalog.skills.length;
    assert.deepEqual(decodeItemEntry(barFrame.body.subarray(1 + itemSlot * 24, 1 + (itemSlot + 1) * 24)),
                     { type: 4, content: 8, count: 28, value8: 28 << 16, unique: 0, payload: 0 });
    assert.ok(used.frames.some(frame => frame.proto === 0x16 && frame.body[0] === 0),
              'the use reply carries the subtype-0 sync that redraws the bar');

});

test('fixture item notes and CLI spec parsing stay explicit', async () => {
    assert.deepEqual(parseItemList('4:1:40,4:21:40'), [{ type: 4, content: 1, count: 40 },
                                                      { type: 4, content: 21, count: 40 }]);
    assert.deepEqual(parseItemList(''), []);
    assert.throws(() => parseItemList('4:1'), /type:content:count/);
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const fixture = await createFixture(base, 'pirke', { npcs: false,
                                                         items: [{ type: 4, content: 1, count: 40 }] });
    assert.match(fixture.at(-1).description, /1 bag item\(s\) starting at blob entry 5/);
    assert.match(fixture.at(-1).description, /No entity spawns|entity spawns/);
});

test('cash info packet matches the native 0x01 subtype-0xf0 type-1 layout', () => {
    // Native 0x4ebd95 subtype 0xf0 -> 0x4d3623 reads the type byte at body+1;
    // type 1 (0x4d37ca) forwards body+3/body+7/body+0xb to SetCashInfo 0x551241.
    const { proto, body } = buildCashInfo({ cash: LAB_MAX_QASH, point: 0, pcbang: 0 });
    assert.equal(proto, 0x01);
    assert.equal(body.length, CASH_INFO_BODY_BYTES);
    assert.equal(body[0], CASH_INFO_SUBTYPE);
    assert.equal(body[1], CASH_INFO_TYPE);
    assert.equal(body[2], 1);
    assert.equal(body.readUInt32LE(3), LAB_MAX_QASH);
    assert.equal(body.readUInt32LE(7), 0);
    assert.equal(body.readUInt32LE(11), 0);
    assert.equal(buildCashInfo({ cash: 0, point: 7, pcbang: 0xffffffff }).body.readUInt32LE(11), 0xffffffff);
    for (const bad of [{ cash: -1 }, { cash: 0x100000000 }, { point: -1 }, { point: 0x100000000 },
                       { pcbang: -1 }, { pcbang: 0x100000000 }]) {
        assert.throws(() => buildCashInfo(bad), RangeError);
    }
});

test('native packets encode/decode byte-identically with complete lengths', async () => {
    const packets = buildEntry();
    const wire = await encodePackets(packets);
    const { useSeed, decodeServerPacket } = requireDecoder();
    const candidates = useSeed(null);
    let offset = 0;
    for (const expected of packets) {
        const packet = decodeServerPacket(wire, offset, candidates);
        assert.ok(packet);
        assert.equal(packet.size, logicalFrame(expected).length);
        assert.equal(packet.proto, expected.proto);
        assert.deepEqual(packet.body, expected.body);
        offset += packet.size;
    }
    assert.equal(offset, wire.length);
});

test('fixture generation preserves handshake and binds selected character id', async () => {
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const before = structuredClone(base);
    // Entities are covered by the per-zone catalog tests; keep this one on the
    // handshake + world-entry core (6 frames).
    const fixture = await createFixture(base, 'tutorial', { npcs: false, mobs: false });
    assert.deepEqual(base, before);
    assert.deepEqual(fixture.slice(0, -1), base);
    assert.equal(fixture.at(-1).connection, 2);
    assert.equal(fixture.at(-1).response_logical_frames.length, 6);
    const frames = fixture.at(-1).response_logical_frames.map(frame => Buffer.from(frame, 'hex'));
    assert.equal(frames[2].readUInt16LE(2), 0x16); // subtype-0xe2 empty mall list
    assert.equal(frames[2][6], MALL_LIST_SUBTYPE);
    assert.equal(frames[3].readUInt16LE(2), 0x16); // subtype-0 bag sync
    assert.equal(frames[3][6], 0);
    assert.equal(frames[5].readUInt16LE(2), 0x01);
    assert.equal(frames[5][6], CASH_INFO_SUBTYPE);
    assert.equal(frames[5][7], CASH_INFO_TYPE);
    assert.equal(frames[5].readUInt32LE(9), LAB_MAX_QASH);
    const changed = structuredClone(base);
    const request = Buffer.from(changed.at(-1).request_logical_hex, 'hex');
    request.writeUInt32LE(22, 6);
    changed.at(-1).request_logical_hex = request.toString('hex');
    await assert.rejects(createFixture(changed), /same characterId=1/);
    await assert.rejects(createFixture(base, 'unknown'), /scene/);
});

test('device spawn body matches the native 0x4d9a63 reader layout', () => {
    const position = { x: 17150, y: 5566, z: 10926, heading: 181 };
    const { proto, body } = buildDeviceSpawn({ templateIndex: 2253, entityId: 2001, position });
    assert.equal(proto, 0x3f);
    assert.equal(body.length, DEVICE_SPAWN_BYTES);
    assert.equal(body.readUInt16LE(0), 2253);
    assert.deepEqual(unpackPosition(body.subarray(2, 10)), position);
    assert.equal(body.readUInt16LE(10), 2001);
    // u16 @+0xc defaults to the aux row field. (The live tutorial spawns
    // carry fieldC 0 there and render/launch in the client -- fixture
    // cannon 2201 launched in run interactive-20261209-104531 -- so 0 is
    // a legal explicit value, pinned by the zone-entry override test.)
    assert.equal(body.readUInt16LE(12), 2253);
    assert.equal(body[14], 0);
    // Non-zero u16 @+0xc survives (factory 0x508df0 bail guard, §8.5).
    const filled = buildDeviceSpawn({ templateIndex: 818, entityId: 100, position,
                                      fieldC: 818, tail: 0x7f });
    assert.equal(filled.body.readUInt16LE(12), 818);
    assert.equal(filled.body[14], 0x7f);
    for (const bad of [{ templateIndex: 0 }, { templateIndex: 0x10000 }, { entityId: 0 },
                       { entityId: 0x10000 }, { position: { x: 1 << 20 } },
                       { fieldC: 0x10000 }, { tail: 0x100 }]) {
        assert.throws(() => buildDeviceSpawn({ templateIndex: 1, entityId: 1, position, ...bad }),
                      RangeError);
    }
});

test('entity spawn body matches the native 0x4ddda4 reader layout', () => {
    const position = { x: 17150, y: 5566, z: 10926, heading: 181 };
    const { proto, body } = buildEntitySpawn({ entityId: 2000, templateIndex: 2253, position });
    assert.equal(proto, 0x42);
    assert.equal(body.length, ENTITY_SPAWN_BYTES);
    assert.equal(body.readUInt16LE(0), 2000);
    assert.deepEqual(unpackPosition(body.subarray(2, 10)), position);
    assert.equal(body.readUInt16LE(0xa), 0);
    assert.equal(body.readUInt16LE(0xc), 220);
    assert.equal(body[0xe], 0);
    // The statistics the recorded server sends, at the offsets the live 0x42
    // bodies use: current/max hit points as u32 at body+0x0f / body+0x13 and
    // the creature's level u8 at body+0x17. The lab used to write the "no
    // statistics" placeholder as u16 one byte later, and the client then
    // decoded a 256x-scaled pool, so the hit-point bar never moved.
    assert.equal(body.readUInt32LE(0xf), 100000);   // non-monster rows send the constant
    assert.equal(body.readUInt32LE(0x13), 100000);
    assert.equal(body[0x17], 255);                  // level 499 clamps to one byte
    assert.equal(body.readInt32LE(0x18), 0);        // non-creature row keeps 0
    assert.deepEqual(body.subarray(0x1c, 0x29), Buffer.alloc(0xd));
    assert.deepEqual(unpackPosition(body.subarray(0x29, 0x31)), position);
    assert.equal(body.readUInt16LE(0x31), 2253);
    assert.equal(body.readUInt16LE(0x33), 0);
    assert.equal(body.readUInt16LE(0x35), 0);
    // A monster row keeps its own level and hit points and carries the
    // constant i32 -2 the live monster bodies hold at body+0x18.
    const monster = buildEntitySpawn({ entityId: 2048, templateIndex: 448, position });
    assert.equal(monster.body[0x17], 58);
    assert.equal(monster.body.readUInt32LE(0xf), 8834);
    assert.equal(monster.body.readUInt32LE(0x13), 8834);
    assert.equal(monster.body.readInt32LE(0x18), -2);
    // Callers may override the stat word (lab tutorial monsters spawn with
    // -1 so the client relation check reads them hostile; see tutorial.py).
    const hostile = buildEntitySpawn({ entityId: 2048, templateIndex: 448, position, stat: -1 });
    assert.equal(hostile.body.readInt32LE(0x18), -1);
    // BG scenery templates (3005) have no heva_npc stats row; live sends
    // them with the 0xff level byte (4005 body: 100000 hp, level 255,
    // flag 0), not the lab's old 0 fallback.
    const bgWyvern = buildEntitySpawn({ entityId: 2010, templateIndex: 3005, position });
    assert.equal(bgWyvern.body[0x17], 255);
    assert.equal(bgWyvern.body.readUInt32LE(0xf), 100000);
    assert.equal(bgWyvern.body.readInt32LE(0x18), 0);
    // Byte-identity against the live 0x42 bodies (captures/sesi referensi-
    // 20261020-061441.txt): the Devil Stone Statue pair at t=44.826 uses row
    // 448 (8834/8834, level 58) and the t=1.289 Wivern body uses row 449
    // (9634/9634, level 58); every byte of the 55-byte body must match.
    const statueA = 'ca0fb4bc3ec03501bd0a0000dc000082220000822200003afeffffff'
        + '00000000000000000000000000b4bc3ec03501bd0ac00100000000';
    const statueB = 'cb0f996239602c81b90a0000dc000082220000822200003afeffffff'
        + '00000000000000000000000000996239602c81b90ac00100000000';
    const statueC = 'cc0fd28844c02d81b90a0000dc000082220000822200003afeffffff'
        + '00000000000000000000000000d28844c02d81b90ac00100000000';
    const statueAPos = unpackPosition(Buffer.from(statueA.slice(4, 20), 'hex'));
    const statueBPos = unpackPosition(Buffer.from(statueB.slice(4, 20), 'hex'));
    const statueCPos = unpackPosition(Buffer.from(statueC.slice(4, 20), 'hex'));
    assert.equal(buildEntitySpawn({ entityId: 4042, templateIndex: 448, position: statueAPos })
        .body.toString('hex'), statueA);
    assert.equal(buildEntitySpawn({ entityId: 4043, templateIndex: 448, position: statueBPos })
        .body.toString('hex'), statueB);
    assert.equal(buildEntitySpawn({ entityId: 4044, templateIndex: 448, position: statueCPos })
        .body.toString('hex'), statueC);
    const wivern = 'a10fb43860c06101310c0000dc0000a2250000a22500003afeffffff'
        + '00000000000000000000000000b43860c06101310cc10100000000';
    const wivernPos = unpackPosition(Buffer.from(wivern.slice(4, 20), 'hex'));
    assert.equal(buildEntitySpawn({ entityId: 4001, templateIndex: 449, position: wivernPos })
        .body.toString('hex'), wivern);
    for (const bad of [{ templateIndex: 0 }, { templateIndex: 0x10000 }, { entityId: 0 },
                       { entityId: 0x10000 }, { position: { y: 1 << 20 } }]) {
        assert.throws(() => buildEntitySpawn({ entityId: 1, templateIndex: 1, position, ...bad }),
                      RangeError);
    }
});

test('same-zone entity move uses S2C 0x19 id + packed position', () => {
    // Cannons and Marimo tornado gates must not send a second 0x15 entry inside
    // a loaded zone (AObjManager.cpp:415), so the launcher sends 0x19 instead:
    // handler 0x4e4063 reads u16 world id at body+0 and the packed position at
    // body+2, and unlike 0x46/0x48/0x49 it handles type 9 (the local player).
    const position = { x: 7885, y: 1072, z: 5098, heading: 0 };
    const { proto, body } = buildEntityMove({ entityId: 1, position });
    assert.equal(proto, 0x19);
    assert.equal(body.length, 10);
    assert.equal(body.readUInt16LE(0), 1);
    assert.deepEqual(unpackPosition(body.subarray(2, 10)), position);
    assert.equal(buildEntityMove({ entityId: 7, proto: 0x48, position }).proto, 0x48);
    assert.throws(() => buildEntityMove({ entityId: 0, position }), RangeError);
});

test('device link uses S2C 0x5e char + device ids and both packed positions', () => {
    // Native handler 0x4dbbda (AClientNetRecv.cpp) asserts a 26-byte frame
    // (sizeof(tNetPos) + sizeof(fsv_LINK_TO_DEVICE)): 6-byte logical header and
    // a 20-byte body. It resolves both WorldManager ids, reads the device row's
    // impact type (row+2) and jump power (row+4), and 0x48263e starts the
    // client-side jump arc from body+4 to body+12.
    const start = { x: 7372, y: 1072, z: 6508, heading: 0 };
    const end = { x: 2953, y: 1729, z: 10452, heading: 0 };
    const { proto, body } = buildDeviceLink({ characterId: 1, deviceId: 103, start, end });
    assert.equal(proto, 0x5e);
    assert.equal(body.length, 20);
    assert.equal(body.readUInt16LE(0), 1);
    assert.equal(body.readUInt16LE(2), 103);
    assert.deepEqual(unpackPosition(body.subarray(4, 12)), start);
    assert.deepEqual(unpackPosition(body.subarray(12, 20)), end);
    assert.throws(() => buildDeviceLink({ characterId: 0, deviceId: 103, start, end }), RangeError);
    assert.throws(() => buildDeviceLink({ characterId: 1, deviceId: 0, start, end }), RangeError);
});

test('client script call uses the verified S2C 0x6c cutscene body', () => {
    // Native handler 0x4dbdb3 (stub 0x4d1f77): u16 object id at body+0 (world
    // manager lookup), packed position at body+5 when the id is unknown, NUL
    // function name at body+0xd, then scenario.<name>(hObj, x, y, z, rotY)
    // through 0x4cfc01. This exact frame was injected into
    // fixtures/world-tutorial-0x6c.json and played the TUTORIAL_SCN02 cutscene
    // in run tutorial-scene-01, so the byte layout is pinned here.
    const position = { x: 8032, y: 5453, z: 5383, heading: 0 };
    const { proto, body } = buildClientScriptCall({ name: 'Z36_Event002', position });
    assert.equal(proto, 0x6c);
    assert.equal(body.length, 26);
    assert.equal(body.readUInt16LE(0), 0xffff);
    assert.equal(body.subarray(2, 5).toString('hex'), '000000');
    assert.deepEqual(unpackPosition(body.subarray(5, 13)), position);
    assert.equal(body.subarray(13).toString('latin1'), 'Z36_Event002\0');
    assert.equal(body.toString('hex'),
        'ffff00000000c03e705081a60a5a33365f4576656e7430303200');
    assert.throws(() => buildClientScriptCall({ name: '', position }), TypeError);
    assert.throws(() => buildClientScriptCall({ name: 'a\0b', position }), RangeError);
    assert.throws(() => buildClientScriptCall({ name: 'a'.repeat(65), position }), RangeError);
    assert.throws(() => buildClientScriptCall({ name: 'Z36_Event002', position, objectId: 0 }),
                  RangeError);
});

test('zone pause uses the two S2C 0x22 values the recorded server sent', () => {
    // Handler 0x4d95b0 (stub 0x4d1f83) reads u32 @body+0 and u8 @body+4 and
    // forwards both to the zone manager. Live capture
    // captures/sesi-referensi sends exactly these two frames: the
    // scene's pause (04000000ff, 1 ms after the 0x6c scene call) and the
    // On_EventEnd release (00000000ff, right after the client's C2S 0x01).
    const pause = buildZonePause(4);
    assert.equal(pause.proto, 0x22);
    assert.equal(pause.body.length, 5);
    assert.equal(pause.body.toString('hex'), '04000000ff');
    const release = buildZonePause(0);
    assert.equal(release.body.toString('hex'), '00000000ff');
    assert.equal(buildZonePause(4, 0x7f).body.toString('hex'), '040000007f');
    assert.throws(() => buildZonePause(-1), RangeError);
    assert.throws(() => buildZonePause(4, 0x100), RangeError);
});

test('fixture spawn override lands in the 0x15 entry position', async () => {
    // --spawn exists so a lab run can start next to a trigger instead of the
    // zone marker (the tutorial staircase needed this: scene 2 runs ~135 s,
    // longer than one 178 s run, so the character must reach SCEBox1 early).
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    assert.deepEqual(parseSpawn('8080,5360,2900'), { x: 8080, y: 5360, z: 2900, heading: 0 });
    assert.deepEqual(parseSpawn('8080,5360,2900,90'), { x: 8080, y: 5360, z: 2900, heading: 90 });
    assert.throws(() => parseSpawn('1,2'), /x,y,z/);
    assert.throws(() => parseSpawn('a,b,c'), /x,y,z/);
    const scene = require('../data/catalog/scenes.json').tutorial;
    const moved = await createFixture(base, 'tutorial', { npcs: false, mobs: false,
        position: parseSpawn('8080,5360,2900') });
    const body = Buffer.from(moved.at(-1).response_logical_frames[0], 'hex').subarray(6);
    assert.equal(body.readUInt16LE(38), scene.mapId);
    assert.deepEqual(unpackPosition(body.subarray(40, 48)),
                     { x: 8080, y: 5360, z: 2900, heading: 0 });
    const plain = await createFixture(base, 'tutorial', { npcs: false, mobs: false });
    const plainBody = Buffer.from(plain.at(-1).response_logical_frames[0], 'hex').subarray(6);
    assert.deepEqual(unpackPosition(plainBody.subarray(40, 48)), scene.position);
});

test('heading conversion only accepts finite degrees and wraps into 9 bits', () => {
    // Live-verbatim: sesi-referensi t379 packed headings equal the
    // MIF numbers (cannon 195.00 -> 195, Tar 284.00 -> 284, cannon 25.50 -> 26).
    assert.equal(headingDegreesToRaw(0), 0);
    assert.equal(headingDegreesToRaw(90), 90);
    assert.equal(headingDegreesToRaw(180), 180);
    assert.equal(headingDegreesToRaw(270), 270);
    assert.equal(headingDegreesToRaw(360), 0);
    assert.equal(headingDegreesToRaw(-90), 270);
    assert.equal(headingDegreesToRaw(127), 127);
    assert.equal(headingDegreesToRaw(195), 195);
    assert.equal(headingDegreesToRaw(25.5), 26);
    for (const bad of [NaN, Infinity, '90', null]) assert.throws(() => headingDegreesToRaw(bad), TypeError);
});

test('Tutorial catalog replays the shipped MIF rows verbatim', () => {
    // New-character zone (heva_zone_new row 36): 48 static [NPC/MOB] rows and
    // 118 [DEVICE Info] placements, and no [REGEN Point] pools at all.
    const catalog = loadNpcCatalog('tutorial');
    assert.equal(catalog.source.zoneRow, 36);
    assert.equal(catalog.source.mif, 'ground/pirke/tutorial_map/tutorial_map.mif');
    assert.equal(catalog.source.mifSha256, SCENES.tutorial.source.mifSha256);
    assert.equal(catalog.npcs.length, 48);
    assert.equal(catalog.mobs.length, 0);
    assert.equal(catalog.devices.length, 118);
    const iris = catalog.npcs.find(npc => npc.name === 'NPC_TU_IRISE_N_N');
    assert.deepEqual(iris, {
        seq: 3, templateIndex: 2004, name: 'NPC_TU_IRISE_N_N', key: 'Key_Npc_M1_IRISE',
        x: 8538, height: 5491.35, z: 4171, headingDegrees: 209, unusedField: 29,
    });
    const jewel = catalog.npcs.find(npc => npc.name === 'NPC_TU_CRYSTAL_N_1');
    assert.deepEqual(jewel, {
        seq: 22, templateIndex: 2007, name: 'NPC_TU_CRYSTAL_N_1', key: 'Key_Mon_M1_Crystal',
        x: 8038, height: 5522.93, z: 4425, headingDegrees: 180, unusedField: 29,
    });
    // The recorded zone script addresses objects by MIF key, so the box rows
    // the driver has to match keep their first MIF field here.
    const sceBox = catalog.devices.find(device => device.key === 'Key_Dev_M1_SCEBox1');
    assert.equal(sceBox.name, 'BBox_2500*150*900');
    assert.equal(sceBox.row, 930);
    assert.equal(sceBox.collisionMesh,
                 'ground\\Trip\\Device\\BBox\\B_box_2500x150x900.PBM');
    // Live capture sesi-referensi: the zone entry only ships 38 of
    // the 48 MIF rows. The 8 initOff mobs (Kasias 1..3, Blood Knight, Pot x4)
    // come later as lazy 0x42 frames when tutorial_map.gm fires their scenes,
    // and the BG wyvern pair seq8/9 at (13824,10274) is never spawned at
    // entry or re-entry, so buildSceneNpcSpawns must exclude all ten. The
    // three BG LINK rows (template 3004) go out with live too but render
    // as second wyverns in the lab client, so the lab burst drops them
    // (32 spawns: the 3005 models stay out too -- the scene06 client
    // script places its own copies at those spots in the lab client).
    const spawns = buildSceneNpcSpawns('tutorial');
    assert.equal(spawns.length, 32);
    assert.deepEqual(spawns.map(spawn => spawn.proto), Array(32).fill(0x42));
    const ids = spawns.map(spawn => spawn.body.readUInt16LE(0));
    assert.equal(new Set(ids).size, 32);
    assert.ok(!ids.includes(ENTITY_ID_BASE + 8));
    assert.ok(!ids.includes(ENTITY_ID_BASE + 9));
    // Seq 0..2 are the initOff Kasias trio, so the first entry row is Iris (seq 3).
    assert.deepEqual(ids.slice(0, 3),
                     [ENTITY_ID_BASE + 3, ENTITY_ID_BASE + 4, ENTITY_ID_BASE + 5]);
    assert.deepEqual(unpackPosition(spawns[0].body.subarray(2, 10)),
                     { x: 8538, y: 5491, z: 4171, heading: 209 });
    assert.equal(spawns[0].body.readUInt16LE(0x31), 2004);
    assert.deepEqual(buildSceneMobSpawns('tutorial'), []);
});

test('Tutorial fixture appends entry-visible catalog entities after the ready packet', async () => {
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const fixture = await createFixture(base, 'tutorial');
    const step = fixture.at(-1);
    // 32 of 48 MIF NPC rows go out at entry (live set minus BG rows);
    // the 8 initOff mobs (Kasias x3, Blood Knight, Pot x4) are
    // lazy-spawned later by the tutorial driver, and the BG wyvern pair
    // seq8/9 never spawns.
    assert.equal(step.response_logical_frames.length, 6 + 32);
    assert.match(step.description, /32 entity spawns \(0x42\)/);
    const protos = step.response_logical_frames.map(frame => Buffer.from(frame, 'hex').readUInt16LE(2));
    assert.deepEqual(protos.slice(0, 6), [0x15, 0x16, 0x16, 0x16, 0x23, 0x01]);
    assert.deepEqual(protos.slice(6), Array(32).fill(0x42));
    const entry = Buffer.from(step.response_logical_frames[0], 'hex').subarray(6);
    assert.equal(entry.readUInt16LE(38), SCENES.tutorial.mapId);
    assert.deepEqual(unpackPosition(entry.subarray(40, 48)), SCENES.tutorial.position);
    const plain = await createFixture(base, 'tutorial', { npcs: false });
    assert.equal(plain.at(-1).response_logical_frames.length, 6);
});

test('Pirke NPC catalog replays the shipped MIF rows verbatim', () => {
    const catalog = loadNpcCatalog('pirke');
    assert.equal(catalog.source.zoneRow, 97);
    assert.equal(catalog.source.mifSha256, SCENES.pirke.source.mifSha256);
    assert.equal(catalog.npcs.length, 64);
    assert.deepEqual(catalog.npcs[0], {
        seq: 0, templateIndex: 2253, name: 'NPC_PI_EIKAR_N_N', key: 'None_Key',
        x: 17150, height: 5566.27, z: 10926, headingDegrees: 127, unusedField: 229,
    });
    for (const npc of catalog.npcs) {
        assert.ok(npc.templateIndex >= 1 && npc.templateIndex <= 0xffff, npc.name);
        assert.ok(-262144 <= npc.x && npc.x <= 262143, npc.name);
        assert.ok(-65536 <= npc.height && npc.height <= 65535, npc.name);
        assert.ok(-262144 <= npc.z && npc.z <= 262143, npc.name);
        assert.ok(npc.headingDegrees >= 0 && npc.headingDegrees < 360, npc.name);
    }
    const spawns = buildSceneNpcSpawns('pirke');
    assert.equal(spawns.length, 64);
    assert.deepEqual(spawns.map(spawn => spawn.proto), Array(64).fill(0x42));
    const ids = spawns.map(spawn => spawn.body.readUInt16LE(0));
    assert.equal(new Set(ids).size, 64);
    assert.deepEqual(ids.slice(0, 3), [ENTITY_ID_BASE, ENTITY_ID_BASE + 1, ENTITY_ID_BASE + 2]);
    assert.deepEqual(unpackPosition(spawns[0].body.subarray(2, 10)),
                     { x: 17150, y: 5566, z: 10926, heading: 127 });
    assert.equal(spawns[0].body.readUInt16LE(0x31), 2253);
});

test('Pirke fixture appends every catalog entity after the ready packet', async () => {
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const fixture = await createFixture(base, 'pirke');
    const step = fixture.at(-1);
    assert.equal(step.response_logical_frames.length, 6 + 64);
    assert.match(step.description, /64 entity spawns \(0x42\)/);
    const protos = step.response_logical_frames.map(frame => Buffer.from(frame, 'hex').readUInt16LE(2));
    assert.deepEqual(protos.slice(0, 6), [0x15, 0x16, 0x16, 0x16, 0x23, 0x01]);
    assert.deepEqual(protos.slice(6), Array(64).fill(0x42));
    const plain = await createFixture(base, 'pirke', { npcs: false });
    assert.equal(plain.at(-1).response_logical_frames.length, 6);
});

test('Pirke entity batch encodes and decodes byte-identically on the wire', async () => {
    const base = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/fixtures/game-transfer.json'), 'utf8'));
    const fixture = await createFixture(base, 'pirke');
    const step = fixture.at(-1);
    const wire = Buffer.from(step.response_hex, 'hex');
    const { useSeed, decodeServerPacket } = requireDecoder();
    const candidates = useSeed(null);
    let offset = 0;
    for (const frame of step.response_logical_frames) {
        const packet = decodeServerPacket(wire, offset, candidates);
        assert.ok(packet, `frame at ${offset} must decode`);
        assert.equal(packet.proto, Buffer.from(frame, 'hex').readUInt16LE(2));
        assert.deepEqual(packet.body, Buffer.from(frame, 'hex').subarray(6));
        offset += packet.size;
    }
    assert.equal(offset, wire.length);
});

test('qash purchase request parsing matches the captured client bodies', () => {
    // Bodies captured in var/artifacts/interactive-20261017-130902: row is the
    // cash_store_id.xtb index and price the table's own price column.
    const samples = [
        ['f00600c600f41a0000', { row: 198, price: 6900 }],
        ['f006005c00b0040000', { row: 92, price: 1200 }],
        ['f006007c01b5180000', { row: 380, price: 6325 }],
        ['f00600b500a4060000', { row: 181, price: 1700 }],
        ['f00600d601f41a0000', { row: 470, price: 6900 }],
    ];
    for (const [hex, expected] of samples) {
        assert.deepEqual(parsePurchaseBody(Buffer.from(hex, 'hex')), expected);
    }
    for (const bad of ['f00100', 'f00500c600f41a0000', 'f00600c600f41a0000ff', 'f006', '']) {
        assert.equal(parsePurchaseBody(Buffer.from(bad, 'hex')), null);
    }
    assert.equal(parsePurchaseBody('f00600c600f41a0000'), null);
    assert.equal(PURCHASE_REQUEST_BODY_BYTES, 9);
});

test('qash purchase reply carries the new balance and the bought item', () => {
    const reply = buildPurchaseReply({ cash: LAB_MAX_QASH, price: 6900, row: 470,
                                       item: { type: 3, content: 1268, count: 1 },
                                       gold: LAB_MAX_GOLD });
    assert.equal(reply.granted, true);
    assert.equal(reply.cash, LAB_MAX_QASH - 6900);
    assert.equal(reply.row, 470);
    assert.equal(reply.price, 6900);
    assert.deepEqual(reply.frames.map(frame => frame.proto), [0x01, 0x16]);
    const cashBody = reply.frames[0].body;
    assert.equal(cashBody.length, CASH_INFO_BODY_BYTES);
    assert.equal(cashBody[0], CASH_INFO_SUBTYPE);
    assert.equal(cashBody[1], CASH_INFO_TYPE);
    assert.equal(cashBody[2], 1);
    assert.equal(cashBody.readUInt32LE(3), LAB_MAX_QASH - 6900);
    const storage = reply.frames[1].body;
    assert.equal(storage.length, STORAGE_BODY_BYTES);
    assert.equal(storage[0], 3);
    assert.equal(storage.readBigUInt64LE(WALLET_OFFSET), BigInt(LAB_MAX_GOLD));
    // The default entry 0 stays the mandatory Traveler's Bag page header; the
    // bought item lands in blob entry 5 (bag slot 0) when the bag was empty.
    assert.deepEqual(decodeItemEntry(storage.subarray(9, 9 + ITEM_ENTRY_BYTES)),
                     { ...BAG_HEADER_ENTRY, unique: 0, payload: 0 });
    assert.deepEqual(decodeItemEntry(storage.subarray(9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES,
                                                      9 + (BAG_PAGE_HEADERS + 1) * ITEM_ENTRY_BYTES)),
                     { type: 3, content: 1268, count: 1, value8: 1 << 16, unique: 0, payload: 0 });
});

test('qash purchase reply appends after existing bag items and honours headers', () => {
    const items = [{ type: 4, content: 1, count: 40, value8: 40 << 16 }];
    const reply = buildPurchaseReply({ cash: 100000, price: 6325, row: 380, items,
                                       item: { type: 3, content: 1451, count: 1 } });
    assert.equal(reply.cash, 100000 - 6325);
    const storage = reply.frames[1].body;
    assert.deepEqual(decodeItemEntry(storage.subarray(9 + 5 * ITEM_ENTRY_BYTES, 9 + 6 * ITEM_ENTRY_BYTES)),
                     { type: 4, content: 1, count: 40, value8: 40 << 16, unique: 0, payload: 0 });
    assert.deepEqual(decodeItemEntry(storage.subarray(9 + 6 * ITEM_ENTRY_BYTES, 9 + 7 * ITEM_ENTRY_BYTES)),
                     { type: 3, content: 1451, count: 1, value8: 1 << 16, unique: 0, payload: 0 });
    // An explicit empty header list still wins (control runs for bag-click-02).
    const bare = buildPurchaseReply({ cash: 100000, price: 6325, row: 380, headers: [],
                                      item: { type: 3, content: 1451, count: 1 } });
    assert.deepEqual(bare.frames[1].body.subarray(9, 9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES),
                     Buffer.alloc(BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES));
    assert.throws(() => buildPurchaseReply({ cash: 1, price: 1, row: 0 }), TypeError);
    assert.throws(() => buildPurchaseReply({ cash: 1, price: 1, row: 0, item: {}, items: 'no' }), TypeError);
    assert.throws(() => buildPurchaseReply({ cash: -1, price: 0, row: 0, item: {} }), RangeError);
    assert.throws(() => buildPurchaseReply({ cash: 1, price: -1, row: 0, item: {} }), RangeError);
    assert.throws(() => buildPurchaseReply({ cash: 1, price: 0, row: 0x10000, item: {} }), RangeError);
});

test('qash purchase beyond the balance clamps to zero without granting', () => {
    const reply = buildPurchaseReply({ cash: 100, price: 6900, row: 470,
                                       item: { type: 3, content: 1268, count: 1 } });
    assert.equal(reply.granted, false);
    assert.equal(reply.cash, 0);
    assert.equal(reply.frames[0].body.readUInt32LE(3), 0);
    const storage = reply.frames[1].body;
    // Nothing is granted, so every bag slot stays empty (headers default to []
    // for an empty bag).
    assert.deepEqual(storage.subarray(9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES,
                                      9 + (BAG_PAGE_HEADERS + 1) * ITEM_ENTRY_BYTES), Buffer.alloc(24));
    assert.equal(storage.readBigUInt64LE(WALLET_OFFSET), 0n);
});

test('generated purchase reply encodes and decodes byte-identically on the wire', async () => {
    const { wire, reply } = await buildPurchaseReplyWire({
        cash: 100000, price: 6325, row: 380, gold: 7,
        item: { type: 3, content: 1451, count: 1 },
    });
    assert.equal(reply.granted, true);
    const { useSeed, decodeServerPacket } = requireDecoder();
    const candidates = useSeed(null);
    let offset = 0;
    for (const expected of reply.frames) {
        const packet = decodeServerPacket(wire, offset, candidates);
        assert.ok(packet);
        assert.equal(packet.proto, expected.proto);
        assert.deepEqual(packet.body, expected.body);
        offset += packet.size;
    }
    assert.equal(offset, wire.length);
});

test('reply worker answers the JSON protocol used by the interactive server', async () => {
    const readline = require('node:readline');
    const { spawn } = require('node:child_process');
    const child = spawn(process.execPath,
                        [path.join(__dirname, '..', 'server', 'hevalab', 'common', 'world_packets.cjs'), '--reply-worker'],
                        { cwd: path.join(__dirname, '..'), stdio: ['pipe', 'pipe', 'pipe'] });
    const queue = [];
    const waiters = [];
    let stderrTail = '';
    let workerFailure = null;
    const failWaiters = error => {
        workerFailure = error;
        while (waiters.length > 0) {
            const waiter = waiters.shift();
            clearTimeout(waiter.timer);
            waiter.reject(error);
        }
    };
    child.stderr.on('data', chunk => { stderrTail = (stderrTail + chunk).slice(-2000); });
    child.on('error', error => failWaiters(new Error(`reply worker spawn failed: ${error.message}`)));
    child.on('exit', (code, signal) => failWaiters(new Error(
        `reply worker exited (code=${code}, signal=${signal}): ${stderrTail.trim()}`)));
    readline.createInterface({ input: child.stdout }).on('line', line => {
        const waiter = waiters.shift();
        if (waiter) {
            clearTimeout(waiter.timer);
            waiter.resolve(line);
        } else queue.push(line);
    });
    const nextLine = () => new Promise((resolve, reject) => {
        if (workerFailure) return reject(workerFailure);
        if (queue.length > 0) return resolve(queue.shift());
        const waiter = { resolve, reject, timer: null };
        waiter.timer = setTimeout(() => {
            const index = waiters.indexOf(waiter);
            if (index >= 0) waiters.splice(index, 1);
            reject(new Error('reply worker timeout after 10000 ms'));
        }, 10000);
        waiters.push(waiter);
    });
    try {
        child.stdin.write(`${JSON.stringify({ warmup: true })}\n`);
        assert.deepEqual(JSON.parse(await nextLine()), { ok: true, warmup: true });
        child.stdin.write(`${JSON.stringify({ cash: 100000, price: 6325, row: 380, gold: 7,
                                              item: { type: 3, content: 1451, count: 1 } })}\n`);
        const granted = JSON.parse(await nextLine());
        assert.equal(granted.ok, true);
        assert.equal(granted.granted, true);
        assert.equal(granted.cash, 93675);
        assert.ok(granted.response_hex.length > 0);
        child.stdin.write(`${JSON.stringify({ cash: 10, price: 6325, row: 380 })}\n`);
        const rejected = JSON.parse(await nextLine());
        assert.equal(rejected.granted, false);
        assert.equal(rejected.cash, 0);
        child.stdin.write(`${JSON.stringify({ cash: 10, price: 6325, row: -5 })}\n`);
        assert.equal(JSON.parse(await nextLine()).ok, false);
        child.stdin.write(`${JSON.stringify({ kind: 'use', actorId: 1, container: 3, slot: 0,
                                              item: { type: 4, content: 1, count: 40 },
                                              gold: 7,
                                              items: [{ type: 4, content: 1, count: 39, value8: 39 << 16 }],
                                              headers: [BAG_HEADER_ENTRY] })}\n`);
        const used = JSON.parse(await nextLine());
        assert.equal(used.ok, true);
        assert.equal(used.kind, 'use');
        assert.equal(used.type, 4);
        assert.equal(used.content, 1);
        assert.ok(used.response_hex.length > 0);
        child.stdin.write(`${JSON.stringify({ kind: 'additem', cash: 299980450, slot: 2,
                                              item: { type: 3, content: 1131, count: 1 } })}\n`);
        const acquired = JSON.parse(await nextLine());
        assert.equal(acquired.ok, true);
        assert.equal(acquired.kind, 'additem');
        assert.equal(acquired.cash, 299980450);
        const addWire = Buffer.from(acquired.response_hex, 'hex');
        const { useSeed, decodeServerPacket } = requireDecoder();
        const addCandidates = useSeed(null);
        const balance = decodeServerPacket(addWire, 0, addCandidates);
        assert.equal(balance.proto, 0x01);
        assert.equal(balance.body.readUInt32LE(3), 299980450);
        const packet = decodeServerPacket(addWire, balance.size, addCandidates);
        assert.equal(packet.proto, 0x54);
        assert.equal(packet.body.readUInt8(2), ITEM_PACKET_SUBTYPE_ACQUIRED);
        assert.equal(packet.body.readUInt16LE(3), 2);
        assert.deepEqual(decodeItemEntry(packet.body.subarray(5)),
                         { type: 3, content: 1131, count: 1, value8: 1 << 16, unique: 0, payload: 0 });
        assert.equal(balance.size + packet.size, addWire.length);
        child.stdin.write(`${JSON.stringify({ kind: 'device-link', characterId: 1,
                                              deviceId: 103,
                                              start: { x: 7372, y: 1072, z: 6508, heading: 0 },
                                              end: { x: 3918, y: 1674, z: 10894, heading: 0 } })}\n`);
        const link = JSON.parse(await nextLine());
        assert.equal(link.ok, true);
        assert.equal(link.kind, 'device-link');
        assert.equal(link.frames, 2);
        const linkWire = Buffer.from(link.response_hex, 'hex');
        const linkCandidates = useSeed(null);
        const jump = decodeServerPacket(linkWire, 0, linkCandidates);
        assert.equal(jump.proto, 0x5e);
        assert.equal(jump.body.length, 20);
        assert.equal(jump.body.readUInt16LE(0), 1);
        assert.equal(jump.body.readUInt16LE(2), 103);
        assert.deepEqual(unpackPosition(jump.body.subarray(4, 12)),
                         { x: 7372, y: 1072, z: 6508, heading: 0 });
        // 0x46 (handler 0x4d9d0c) clears the 0x20000 input-lock bit that
        // 0x4dbbda sets; it skips the write while state == 9, so the arc plays.
        const unlock = decodeServerPacket(linkWire, jump.size, linkCandidates);
        assert.equal(unlock.proto, 0x46);
        assert.equal(unlock.body.readUInt16LE(0), 1);
        assert.deepEqual(unpackPosition(unlock.body.subarray(2, 10)),
                         { x: 3918, y: 1674, z: 10894, heading: 0 });
        assert.equal(jump.size + unlock.size, linkWire.length);
        // One 0x3f device spawn: the tutorial driver places the Stone
        // Barriers portal (BG_gate_ff_01 row 818) when its crystal event
        // switches Key_Eff_M3_Warp on for the first time.
        child.stdin.write(`${JSON.stringify({ kind: 'device-spawn', entityId: 209,
                                              templateIndex: 818,
                                              position: { x: 7207, y: 6440, z: 18058,
                                                          heading: 0 } })}\n`);
        const deviceSpawn = JSON.parse(await nextLine());
        assert.equal(deviceSpawn.ok, true);
        assert.equal(deviceSpawn.kind, 'device-spawn');
        assert.equal(deviceSpawn.proto, 0x3f);
        assert.equal(deviceSpawn.frames, 1);
        const spawnWire = Buffer.from(deviceSpawn.response_hex, 'hex');
        const spawn = decodeServerPacket(spawnWire, 0, useSeed(null));
        assert.equal(spawn.proto, 0x3f);
        assert.equal(spawn.body.length, 15);
        assert.equal(spawn.body.readUInt16LE(0), 818);
        assert.deepEqual(unpackPosition(spawn.body.subarray(2, 10)),
                         { x: 7207, y: 6440, z: 18058, heading: 0 });
        assert.equal(spawn.body.readUInt16LE(10), 209);
        assert.equal(spawn.body.readUInt16LE(12), 818);
        assert.equal(spawn.body.readUInt8(14), 0);
        assert.equal(spawn.size, spawnWire.length);
        // The tutorial driver's own kind: the recorded zone script's
        // RunClientScript reaches the client as S2C 0x6c, whose body is the
        // object id, a packed position and the scenario function name.
        child.stdin.write(`${JSON.stringify({ kind: 'client-script', name: 'Z36_Event002',
                                              position: { x: 8032, y: 5453, z: 5383,
                                                          heading: 0 } })}\n`);
        const script = JSON.parse(await nextLine());
        assert.equal(script.ok, true);
        assert.equal(script.kind, 'client-script');
        assert.equal(script.proto, 0x6c);
        const scriptWire = Buffer.from(script.response_hex, 'hex');
        const scriptCandidates = useSeed(null);
        const call = decodeServerPacket(scriptWire, 0, scriptCandidates);
        assert.equal(call.proto, 0x6c);
        assert.equal(call.body.toString('hex'),
                     'ffff00000000c03e705081a60a5a33365f4576656e7430303200');
        assert.equal(call.size, scriptWire.length);
        child.stdin.write(`${JSON.stringify({ kind: 'entry', scene: 'gaul-north',
                                              gold: 42, cash: 99,
                                              headers: [BAG_HEADER_ENTRY] })}\n`);
        const warp = JSON.parse(await nextLine());
        assert.equal(warp.ok, true);
        assert.equal(warp.kind, 'entry');
        assert.equal(warp.mapId, 65);
        assert.equal(warp.devices, 15); // [DEVICE Info]: gates, 6 cannons, TG_hand props
        assert.equal(warp.npcs, 48);    // [NPC/MOB]: quest NPCs, gather nodes, boxes
        assert.equal(warp.mobs, 95);    // [REGEN Point]: Draco/Priest/DarkGuardian pools
        assert.equal(warp.frames, 6 + warp.devices + warp.npcs + warp.mobs);
        const warpWire = Buffer.from(warp.response_hex, 'hex');
        const warpCandidates = useSeed(null);
        const expected = SCENES['gaul-north'];
        let warpOffset = 0;
        const warpProtos = [];
        for (let index = 0; index < warp.frames; index++) {
            const decoded = decodeServerPacket(warpWire, warpOffset, warpCandidates);
            assert.ok(decoded, `frame ${index} must decode`);
            warpProtos.push(decoded.proto);
            if (index === 0) {
                assert.equal(decoded.body.readUInt16LE(38), 65);
                assert.deepEqual(unpackPosition(decoded.body.subarray(40, 48)), expected.position);
            }
            if (index === 1) assert.equal(decoded.body.readBigUInt64LE(WALLET_OFFSET), 42n);
            if (index === 5) assert.equal(decoded.body.readUInt32LE(3), 99);
            if (index >= 6 && index < 6 + warp.devices) assert.equal(decoded.proto, 0x3f);
            if (index >= 6 + warp.devices) assert.equal(decoded.proto, 0x42);
            warpOffset += decoded.size;
        }
        assert.deepEqual(warpProtos.slice(0, 6), [0x15, 0x16, 0x16, 0x16, 0x23, 0x01]);
        assert.equal(warpOffset, warpWire.length);
        // An explicit override still wins over the zone catalog.
        child.stdin.write(`${JSON.stringify({ kind: 'entry', scene: 'gaul-north', devices: [],
                                              npcs: [], mobs: [] })}\n`);
        const bare = JSON.parse(await nextLine());
        assert.equal(bare.frames, 6);
        assert.equal(bare.devices, 0);
        assert.equal(bare.npcs, 0);
        assert.equal(bare.mobs, 0);
        // The warp-item path names the destination by its zone-table name
        // (heva_itemetc 워프할 존 ID), not by the lab scene key.
        child.stdin.write(`${JSON.stringify({ kind: 'entry', zone: 'Chico_Beach03',
                                              gold: 7, cash: 9 })}\n`);
        const zoneEntry = JSON.parse(await nextLine());
        assert.equal(zoneEntry.ok, true);
        assert.equal(zoneEntry.scene, 'chico-beach03');
        assert.equal(zoneEntry.mapId, 4);
        assert.equal(zoneEntry.devices, 7);
        assert.equal(zoneEntry.npcs, 92);
        assert.equal(zoneEntry.mobs, 217);
        const zoneWire = Buffer.from(zoneEntry.response_hex, 'hex');
        const zoneCandidates = useSeed(null);
        const zoneSpawn = decodeServerPacket(zoneWire, 0, zoneCandidates);
        assert.equal(zoneSpawn.proto, 0x15);
        assert.equal(zoneSpawn.body.readUInt16LE(38), 4);
        assert.deepEqual(unpackPosition(zoneSpawn.body.subarray(40, 48)),
                         SCENES['chico-beach03'].position);
        // stats:true opts into the live character template head values
        // (level/job/hp + head block only — the full record blocks
        // crash this client at render after resume, 10 Des), so a
        // generated entry that makes the client rebuild its character
        // object keeps level/job/hp instead of the level-1 defaults
        // (user report 9 Des: Lv1 after warp).
        child.stdin.write(`${JSON.stringify({ kind: 'entry', scene: 'tutorial',
                                              stats: true, quickSlots: true, characterId: 32,
                                              devices: [], npcs: [], mobs: [] })}\n`);
        const statsEntry = JSON.parse(await nextLine());
        assert.equal(statsEntry.ok, true);
        const statsWire = Buffer.from(statsEntry.response_hex, 'hex');
        const statsCandidates = useSeed(null);
        const statsSpawn = decodeServerPacket(statsWire, 0, statsCandidates);
        assert.equal(statsSpawn.proto, 0x15);
        assert.equal(statsSpawn.body.readUInt32LE(0), 32);
        assert.equal(statsSpawn.body.readUInt32LE(13), 9869);
        assert.equal(statsSpawn.body.readUInt16LE(21), 70);
        assert.equal(statsSpawn.body.readUInt16LE(23), 122);
        // The learned bitmap rides in the spawn body (bit for 201 at
        // 0x5ec); records at 0x308 would land in the quest slot table
        // (Blok2 -> char+0x33f3) and crash the quest window, so that
        // area stays zero. The owned list frame (0x16 subtype 0xe0)
        // follows the bar frame.
        assert.equal(statsSpawn.body.readUInt16LE(0x308), 0);
        assert.ok(statsSpawn.body[0x5ec + (201 >> 3)] & (1 << (201 & 7)));
        const statsProtos = [];
        let statsOffset = statsSpawn.size;
        let ownedBody = null;
        let barBody = null;
        for (let index = 1; index < statsEntry.frames; index++) {
            const decoded = decodeServerPacket(statsWire, statsOffset, statsCandidates);
            assert.ok(decoded, `stats frame ${index} must decode`);
            statsProtos.push(decoded.proto);
            if (decoded.proto === 0x16 && decoded.body[0] === 0xe0) ownedBody = decoded.body;
            if (decoded.proto === 0x16 && decoded.body[0] === 0xe2) barBody = decoded.body;
            statsOffset += decoded.size;
        }
        // The bar entries run sequentially from slot 0 on the first
        // block (the page the SE client draws by default): skills,
        // potions, then the extra skills granted on request.
        assert.ok(barBody, 'generated entry must carry the action bar frame');
        const barKind = (slot) => barBody.readUInt32LE(1 + slot * 24) & 0x3f;
        const barContent = (slot) => (barBody.readUInt32LE(1 + slot * 24) >> 6) & 0x3fff;
        assert.deepEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((s) => [barKind(s), barContent(s)]),
                         [[7, 2334], [7, 49], [4, 8], [4, 28],
                          [7, 547], [7, 521], [7, 534], [7, 267],
                          [7, 2331], [7, 2332], [7, 2333]]);
        assert.equal(barKind(60), 0);
        assert.ok(ownedBody, 'generated entry must carry the owned-skill list');
        assert.deepEqual(
            [0, 1, 2].map((i) => ownedBody.readUInt16LE(1 + i * 2)),
            [2334, 49, 13]);
        child.stdin.write(`${JSON.stringify({ kind: 'entry', zone: 'No_Such_Zone' })}\n`);
        const unknown = JSON.parse(await nextLine());
        assert.equal(unknown.ok, false);
        assert.match(unknown.error, /unknown scene No_Such_Zone/);
    } finally {
        child.stdin.end();
        child.kill();
    }
});

test('use-item request parsing covers the captured frames only', () => {
    // Bodies of the captured logical frames: 0800500000000300 (bag slot 0,
    // interactive-20261017-203317) and 0800500000000301 (bag slot 1,
    // interactive-20261017-203456), plus one cash-container request.
    assert.deepEqual(parseUseBody(Buffer.from('0300', 'hex')), { container: 3, slot: 0 });
    assert.deepEqual(parseUseBody(Buffer.from('0301', 'hex')), { container: 3, slot: 1 });
    assert.deepEqual(parseUseBody(Buffer.from('0403', 'hex')), { container: 4, slot: 3 });
    // Special use-types append arg4/arg5 after the container/slot bytes.
    assert.deepEqual(parseUseBody(Buffer.from('0300000000', 'hex')), { container: 3, slot: 0 });
    for (const body of [Buffer.alloc(0), Buffer.from('03', 'hex'), Buffer.from('0200', 'hex'),
                        Buffer.from('0500', 'hex'), Buffer.from('f0060019000c170000', 'hex')]) {
        assert.equal(parseUseBody(body), null, body.toString('hex'));
    }
    assert.equal(parseUseBody('0300'), null);
    assert.equal(USE_REQUEST_OPCODE, 0x50);
    assert.equal(USE_REQUEST_BODY_BYTES, 2);
});

test('consumeSlot decrements, removes at zero and rejects safely', () => {
    const entry = count => ({ type: 4, content: 1, count, value8: count << 16 });
    const decremented = consumeSlot([entry(40), entry(1)], 0);
    assert.equal(decremented.countBefore, 40);
    assert.equal(decremented.countAfter, 39);
    assert.equal(decremented.removed, false);
    assert.equal(decremented.items[0].count, 39);
    assert.equal(decremented.items[0].value8, 39 << 16);

    const removed = consumeSlot([entry(1)], 0);
    assert.equal(removed.removed, true);
    assert.deepEqual(removed.items, []);
    assert.equal(removed.countAfter, 0);

    const emptySlot = consumeSlot([entry(40), entry(40)], 2);
    assert.equal(emptySlot.rejected, 'empty slot');
    assert.deepEqual(emptySlot.items, [entry(40), entry(40)]);

    const below = consumeSlot([entry(1)], 0, 2);
    assert.equal(below.rejected, 'count below amount');
    assert.equal(below.items[0].count, 1);

    assert.throws(() => consumeSlot([entry(1)], 0, 0), RangeError);
    assert.throws(() => consumeSlot([entry(1)], BAG_ITEM_SLOTS), RangeError);
    assert.throws(() => consumeSlot('nope', 0), TypeError);
});

test('use reply frames carry the effect, the post-use entry and the decremented blob', () => {
    const items = [{ type: 4, content: 21, count: 39, value8: 39 << 16 }];
    const reply = buildUseReply({ actorId: LAB_PLAYER_WORLD_ID, container: USE_CONTAINER_BAG,
                                  slot: 1, item: { type: 4, content: 21, count: 40 },
                                  items, gold: 7, headers: [BAG_HEADER_ENTRY],
                                  entry: { type: 4, content: 21, count: 39, value8: 39 << 16 } });
    const [effect, storage] = reply.frames;
    assert.equal(effect.proto, 0x50);
    assert.equal(effect.body.length, USE_EFFECT_BODY_BYTES);
    assert.equal(effect.body.length, 7 + ITEM_ENTRY_BYTES);
    assert.equal(effect.body.readUInt16LE(0), 1);
    assert.equal(effect.body.readUInt8(2), 4);
    assert.equal(effect.body.readUInt16LE(3), 21);
    assert.equal(effect.body.readUInt8(5), USE_CONTAINER_BAG);
    assert.equal(effect.body.readUInt8(6), 1);
    assert.deepEqual(decodeItemEntry(effect.body.subarray(USE_EFFECT_ENTRY_OFFSET)),
                     { type: 4, content: 21, count: 39, value8: 39 << 16, unique: 0, payload: 0 });
    assert.equal(storage.proto, 0x16);
    assert.equal(storage.body[0], 3); // 0x16 subtype 3 = full 130-entry copy
    assert.equal(storage.body.length, STORAGE_BODY_BYTES);
    assert.equal(storage.body.readBigUInt64LE(WALLET_OFFSET), 7n);
    const slotEntry = decodeItemEntry(storage.body.subarray(
        9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES, 9 + (BAG_PAGE_HEADERS + 1) * ITEM_ENTRY_BYTES));
    assert.deepEqual(slotEntry, { type: 4, content: 21, count: 39, value8: 39 << 16,
                                  unique: 0, payload: 0 });

    // A use that empties the stack sends a zero entry: the client's container
    // vcall (0x4f453e) then clears the slot instead of copying a stale key.
    const removed = buildUseReply({ slot: 0, item: { type: 4, content: 1, count: 1 },
                                    items: [], headers: [BAG_HEADER_ENTRY], entry: null });
    assert.deepEqual(removed.frames[0].body.subarray(USE_EFFECT_ENTRY_OFFSET),
                     Buffer.alloc(ITEM_ENTRY_BYTES));
    assert.equal(removed.entry, null);
    const cleared = removed.frames[1].body.subarray(9 + BAG_PAGE_HEADERS * ITEM_ENTRY_BYTES,
                                                    9 + (BAG_PAGE_HEADERS + 1) * ITEM_ENTRY_BYTES);
    assert.deepEqual(cleared, Buffer.alloc(ITEM_ENTRY_BYTES));

    assert.throws(() => buildUseReply({ slot: 0, item: null, items: [] }), TypeError);
    assert.throws(() => buildUseReply({ slot: 0, item: { type: 4, content: 1 }, items: 'no' }), TypeError);
    assert.throws(() => buildUseReply({ slot: BAG_ITEM_SLOTS, item: { type: 4, content: 1 }, items: [] }),
                  RangeError);
    assert.throws(() => buildUseReply({ slot: 0, item: { type: 4, content: 1 }, items: [],
                                        entry: { type: 4, content: 1, count: 1, value8: 0x1_0000_0000 } }),
                  RangeError);
    assert.throws(() => buildUseEffect({ type: 4, content: 1, container: 2, slot: 0 }), RangeError);
    assert.throws(() => buildUseEffect({ type: 64, content: 1, slot: 0 }), RangeError);
    assert.throws(() => buildUseEffect({ type: 4, content: 1 << 14, slot: 0 }), RangeError);
    assert.throws(() => buildUseEffect({ type: 4, content: 1, slot: 256 }), RangeError);
});

test('captured 0x50 bodies are reproduced by the effect builder byte-for-byte', () => {
    // src/res/tutorialBurst.json: teaching potion use, content 8 x3 with the
    // running count in the trailing entry (29 -> 28 -> 27).
    const captured = [
        '130004080003000402d0010000000000007400000000000000000000000000',
        '130004080003000402c0010000000000007000000000000000000000000000',
        '130004080003000402b0010000000000006c00000000000000000000000000',
    ];
    captured.forEach((hex, index) => {
        const count = 29 - index;
        const { body } = buildUseEffect({ actorId: 19, type: 4, content: 8, container: 3, slot: 0,
                                          entry: { type: 4, content: 8, count,
                                                   value8: count * 0x40000 } });
        assert.equal(body.toString('hex'), hex);
        assert.equal(body.length, USE_EFFECT_BODY_BYTES);
    });
    // src/res/townTransition.json: town scroll (content 92) used up in bag slot
    // 2 -> the entry is zeroed, so the client clears that slot.
    const town = buildUseEffect({ actorId: 22, type: 4, content: 92, container: 3, slot: 2 });
    assert.equal(town.body.toString('hex'),
                 '1600045c000302000000000000000000000000000000000000000000000000');
    // Legacy 7-byte control layout: no trailing entry (asserts AItem.cpp:1509).
    const legacy = buildUseEffect({ type: 4, content: 21, container: 3, slot: 1, legacy: true });
    assert.equal(legacy.body.length, USE_EFFECT_LEGACY_BODY_BYTES);
    assert.equal(legacy.body.toString('hex'), '01000415000301');
});

test('use fixture step pairs the captured request with the generated reply', async () => {
    const step = await buildUseStep({ container: USE_CONTAINER_BAG, slot: 1,
                                      items: [{ type: 4, content: 1, count: 40, value8: 40 << 16 },
                                              { type: 4, content: 21, count: 40, value8: 40 << 16 }],
                                      gold: LAB_MAX_GOLD, headers: [BAG_HEADER_ENTRY] });
    assert.equal(step.connection, 2);
    // Captured C2S frame for bag slot 1 (interactive-20261017-203456).
    assert.equal(step.request_logical_hex, '0800500000000301');
    const frames = step.response_logical_frames.map(frame => Buffer.from(frame, 'hex'));
    assert.equal(frames.length, 2);
    assert.equal(frames[0].readUInt16LE(2), 0x50);
    assert.equal(frames[0].length, 6 + USE_EFFECT_BODY_BYTES);
    assert.deepEqual(decodeItemEntry(frames[0].subarray(6 + USE_EFFECT_ENTRY_OFFSET)),
                     { type: 4, content: 21, count: 39, value8: 39 << 16, unique: 0, payload: 0 });
    assert.equal(frames[1].readUInt16LE(2), 0x16);
    assert.deepEqual(frames[1].subarray(6 + 9 + (BAG_PAGE_HEADERS) * ITEM_ENTRY_BYTES,
                                        6 + 9 + (BAG_PAGE_HEADERS + 1) * ITEM_ENTRY_BYTES),
                     encodeItemEntry({ type: 4, content: 1, count: 40, value8: 40 << 16 }));
    await assert.rejects(() => buildUseStep({ slot: 3, items: [] }), RangeError);
    const legacy = await buildUseStep({ container: USE_CONTAINER_BAG, slot: 0,
                                        items: [{ type: 4, content: 1, count: 40, value8: 40 << 16 }],
                                        gold: 0, headers: [], legacy: true });
    assert.equal(legacy.request_logical_hex, '0800500000000300');
    const legacyFrames = legacy.response_logical_frames.map(frame => Buffer.from(frame, 'hex'));
    assert.equal(legacyFrames[0].length, 6 + USE_EFFECT_LEGACY_BODY_BYTES);
});

test('generated use reply encodes and decodes byte-identically on the wire', async () => {
    const { wire, reply } = await buildUseReplyWire({
        actorId: LAB_PLAYER_WORLD_ID, container: USE_CONTAINER_BAG, slot: 1, gold: 7,
        item: { type: 4, content: 21, count: 40 },
        items: [{ type: 4, content: 21, count: 39, value8: 39 << 16 }],
        headers: [BAG_HEADER_ENTRY],
    });
    const { useSeed, decodeServerPacket } = requireDecoder();
    const candidates = useSeed(null);
    let offset = 0;
    for (const expected of reply.frames) {
        const packet = decodeServerPacket(wire, offset, candidates);
        assert.ok(packet);
        assert.equal(packet.proto, expected.proto);
        assert.deepEqual(packet.body, expected.body);
        offset += packet.size;
    }
    assert.equal(offset, wire.length);
});

test('move reply carries the container blob, the bag sync and no effect frame', async () => {
    // Click-to-move inside one container: the client relocated the entry itself,
    // so the answer is only the lab's own state -- bag blob (+ the subtype-0
    // sync that rebuilds the grid), and for a cash move the subtype-4 block
    // whose handler already rebuilds the Spesial window.
    const bag = buildMoveReply({ container: USE_CONTAINER_BAG, gold: 7, sync: true,
                                 headers: [BAG_HEADER_ENTRY],
                                 items: [{ slot: 2, type: 4, content: 21, count: 40, value8: 40 << 16 }],
                                 cashItems: [{ slot: 2, type: 4, content: 21, count: 40, value8: 40 << 16 }] });
    assert.deepEqual(bag.frames.map(frame => frame.proto), [0x16, 0x16, 0x16]);
    assert.equal(bag.frames[0].body[0], 3);
    assert.deepEqual(decodeItemEntry(bag.frames[0].body.subarray(
        9 + (BAG_PAGE_HEADERS + 2) * ITEM_ENTRY_BYTES,
        9 + (BAG_PAGE_HEADERS + 3) * ITEM_ENTRY_BYTES)),
        { type: 4, content: 21, count: 40, value8: 40 << 16, unique: 0, payload: 0 });
    assert.equal(bag.frames[1].body[0], STORAGE_SUBTYPE_CASH);
    assert.equal(bag.frames[2].body[0], 0);
    assert.equal(bag.frames[2].body.length, BAG_SYNC_BODY_BYTES);
    // No sync requested (fixture without the 0xe2 mall list) -> blob only.
    const bare = buildMoveReply({ container: USE_CONTAINER_BAG, items: [], sync: false });
    assert.deepEqual(bare.frames.map(frame => frame.proto), [0x16]);
    const cash = buildMoveReply({ container: USE_CONTAINER_CASH, cashItems: [],
                                  items: [{ slot: 1, type: 3, content: 1131, count: 1, value8: 1 << 16 }] });
    assert.deepEqual(cash.frames.map(frame => frame.body[0]), [STORAGE_SUBTYPE_CASH, 3]);
    await assert.rejects(() => buildMoveReplyWire({ container: USE_CONTAINER_CASH, cashItems: null }), TypeError);
    const { wire, reply } = await buildMoveReplyWire({ container: USE_CONTAINER_BAG, items: [],
                                                        headers: [] });
    const { useSeed, decodeServerPacket } = requireDecoder();
    const packet = decodeServerPacket(wire, 0, useSeed(null));
    assert.ok(packet);
    assert.deepEqual(packet.body, reply.frames[0].body);
});

test('fixture transfer port is rewritten and re-encoded', async () => {
    // The 0x0f transfer body starts with the follow-up port (u16 LE) before the
    // transfer value, seed and NUL-terminated loopback host.
    const steps = [{ response_hex: '',
                     response_logical_hex: '1a000f00000050c30100000012efcdab3132372e302e302e3100' }];
    assert.equal(await rewriteTransferPort(steps, 50100), 1);
    const logical = Buffer.from(steps[0].response_logical_hex, 'hex');
    assert.equal(logical.readUInt16LE(2), 0x0f);
    assert.equal(logical.readUInt16LE(6), 50100);
    assert.match(steps[0].response_hex, /^[0-9a-f]+$/);
    assert.match(steps[0].description, /port 50100/);
    assert.equal(await rewriteTransferPort([{ response_logical_hex: '060003000000' }], 50100), 0);
});

test('ground item 0x44 body follows the AObjManager::CreateItem reader', () => {
    // Handler 0x4d98da passes: record start (position) at body+0, entry at
    // body+8, u16 id at +0x20, u32 at +0x22, u16 flag at +0x26.
    const position = '00a27f903a02c90a';
    const packet = buildGroundItem({ position, objectId: 30000, serial: 30000,
                                     item: { type: 4, content: 619, count: 1, value8: 1 << 16 } });
    assert.equal(packet.proto, GROUND_ITEM_OPCODE);
    assert.equal(packet.body.length, GROUND_ITEM_BODY_BYTES);
    assert.equal(GROUND_ITEM_BODY_BYTES, 40);
    assert.equal(packet.body.subarray(0, 8).toString('hex'), position);
    assert.deepEqual(decodeItemEntry(packet.body.subarray(8, 8 + ITEM_ENTRY_BYTES)),
                     { type: 4, content: 619, count: 1, value8: 1 << 16,
                       unique: 0, payload: 0 });
    assert.equal(packet.body.readUInt16LE(0x20), 30000);
    assert.equal(packet.body.readUInt32LE(0x22), 30000);
    assert.equal(packet.body.readUInt16LE(0x26), GROUND_ITEM_FLAG);
    assert.throws(() => buildGroundItem({ position: '00', objectId: 1, item: {} }), RangeError);
    assert.throws(() => buildGroundItem({ position, objectId: 1 }), TypeError);
});

test('tutorial statue loot 0x44 tunnels the live capture byte-exactly', () => {
    // captures/sesi-referensi t=17.828: the first Statue of Despair
    // fall left one ground item the Z-tip called "take the item" for.
    const packet = buildGroundItem({ position: 'b4f03f10fe00bd0a',
                                     objectId: 2501, serial: 32,
                                     item: { type: 4, content: 0, count: 4 } });
    assert.equal(packet.body.toString('hex'),
                 'b4f03f10fe00bd0a040040000000000000000000000000000000000000000000'
                 + 'c509200000000000');
});

test('ground removal 0x45 carries a dense u16 id list', () => {
    // Handler 0x4d9b8d walks len/2 u16 ids and deletes each picker (type 6/7).
    const packet = buildGroundRemove({ objectIds: [2501, 2502] });
    assert.equal(packet.proto, GROUND_ITEM_REMOVE_OPCODE);
    assert.equal(packet.body.length, 4);
    assert.deepEqual([packet.body.readUInt16LE(0), packet.body.readUInt16LE(2)], [2501, 2502]);
    assert.throws(() => buildGroundRemove({ objectIds: [] }), RangeError);
    assert.throws(() => buildGroundRemove({ objectIds: [0x10000] }), RangeError);
});

test('trash-bin delete re-asserts the container and never spawns 0x44', () => {
    // Live frame interactive-20261018-143848 t=19.747 "03 05 00 00 01 00 00 00":
    // bag slot 0, one item deleted. The reply is the post-delete container state.
    const deleted = buildDeleteReply({ container: USE_CONTAINER_BAG, items: [], gold: 7,
                                       headers: [BAG_HEADER_ENTRY], sync: true });
    assert.equal(deleted.kind, 'delete');
    assert.deepEqual(deleted.frames.map(frame => frame.proto), [0x16, 0x16]);
    assert.equal(deleted.frames[0].body[0], STORAGE_SUBTYPE_BAG);
    assert.equal(deleted.frames[1].body[0], 0);           // bag sync
    const cash = buildDeleteReply({ container: USE_CONTAINER_CASH, cashItems: [] });
    assert.equal(cash.frames.length, 1);
    assert.equal(cash.frames[0].body[0], STORAGE_SUBTYPE_CASH);
    assert.ok(!cash.frames.some(frame => frame.proto === GROUND_ITEM_OPCODE));
});

test('loot reply despawns the picker and hands the entry back natively', async () => {
    // C2S 0x54 loot (id 2501) -> S2C 0x45 remove + 0x54 subtype-5 AddItem with
    // the ground id in the frame prefix + the container blob.
    const reply = buildLootReply({ objectIds: [2501],
                                   additems: [{ groundId: 2501, slot: 3, type: 4,
                                                content: 1, count: 40 }],
                                   items: [{ slot: 3, type: 4, content: 1, count: 40,
                                             value8: 40 << 16 }],
                                   gold: 7 });
    assert.deepEqual(reply.frames.map(frame => frame.proto),
                     [GROUND_ITEM_REMOVE_OPCODE, 0x54, 0x16]);
    assert.equal(reply.frames[0].body.readUInt16LE(0), 2501);
    const additem = reply.frames[1].body;
    assert.equal(additem.readUInt16LE(0), 2501);          // ground id prefix
    assert.equal(additem[2], ITEM_PACKET_SUBTYPE_ACQUIRED);
    assert.equal(additem.readUInt16LE(3), 3);
    assert.deepEqual(decodeItemEntry(additem.subarray(5, 5 + ITEM_ENTRY_BYTES)),
                     { type: 4, content: 1, count: 40, value8: 40 << 16,
                       unique: 0, payload: 0 });
    assert.equal(reply.frames[2].body[0], STORAGE_SUBTYPE_BAG);
    const cash = buildLootReply({ objectIds: [2502],
                                  additems: [{ groundId: 2502, slot: 0, type: 4,
                                               content: 619, count: 1 }],
                                  cashItems: [{ slot: 0, type: 4, content: 619, count: 1,
                                                value8: 1 << 16 }] });
    assert.deepEqual(cash.frames.map(frame => frame.proto),
                     [GROUND_ITEM_REMOVE_OPCODE, 0x54, 0x16]);
    assert.equal(cash.frames[2].body[0], STORAGE_SUBTYPE_CASH);
    // Server-side grants keep a zero prefix (purchases stay byte-identical).
    const grant = buildItemPacket({ slot: 1, type: 4, content: 1, count: 1 });
    assert.equal(grant.body.readUInt16LE(0), 0);
    const { wire, reply: wired } = await buildLootReplyWire({ objectIds: [2503],
                                                              additems: [], items: [] });
    assert.equal(wired.frames.length, 2);
    assert.ok(wire.length > 0);
    assert.throws(() => buildLootReply({ objectIds: [], additems: [] }), RangeError);
});

test('a money loot replies like live: 0x45 plus the 28-byte gold sync', () => {
    // sesi-referensi t=18.940: the statue bundle answered the
    // picker removal and "00010a00 04000000 00…" -- no AddItem, no blob.
    const reply = buildLootReply({ objectIds: [2501], additems: [], money: 4, gold: 16 });
    assert.deepEqual(reply.frames.map(frame => frame.proto),
                     [GROUND_ITEM_REMOVE_OPCODE, MONEY_SYNC_OPCODE]);
    assert.equal(reply.frames[1].body.length, MONEY_SYNC_BODY_BYTES);
    assert.equal(reply.frames[1].body.toString('hex'),
                 '00010a0010000000' + '0'.repeat(40));
    // The live frames only ever carried 4/8/12/16 in that u32 field.
    assert.equal(buildMoneySync({ gold: 4 }).body.toString('hex'),
                 '00010a0004000000' + '0'.repeat(40));
});

test('clone spawn body is byte-exact against the live 0x7a frame', () => {
    // capture sesi 2026-10-25 t=2.619: clone id 2400, owner 17,
    // worn slot-0 entry for content 26 (P_CI_bird_02_01).
    const frame = buildCloneSpawn({
        cloneId: 2400, ownerId: 17, position: '0411518009836804',
        entryHex: '850660e1c5fffd055b000000000000000000000000000000',
    });
    assert.equal(frame.proto, CLONE_SPAWN_OPCODE);
    assert.equal(frame.body.length, CLONE_SPAWN_BODY_BYTES);
    assert.equal(frame.body.toString('hex'),
        '600904115180098368040000dc0000a7180000a718000016000000000000000000000000000000000004115180098368041a00000000001100850660e1c5fffd055b00000000000000000000000000000000');
    assert.throws(() => buildCloneSpawn({ cloneId: 2400, ownerId: 17,
                                          position: '00', entryHex: '00' }), RangeError);
});

test('container sync writes 26-byte records and splits at 127', () => {
    // The live cont11 sync frame (capture sesi 2026-10-25):
    // body [00][count] then [container][slot][entry] records.
    const frames = buildContainerSync({ records: [
        { container: 11, slot: 1, entryHex: '458d1000c0fffd0100000000000000000000000000000000' },
        { container: 11, slot: 0, entry: null },
    ] });
    assert.equal(frames.length, 1);
    assert.equal(frames[0].proto, 0x51);
    assert.equal(frames[0].body.toString('hex'),
        '0002'
        + '0b01' + '458d1000c0fffd0100000000000000000000000000000000'
        + '0b00' + '0'.repeat(48));
    const packed = encodeItemEntry({ type: 5, content: 26, count: 1 });
    const keyed = encodeItemEntry({ type: 5, content: 1, keyHex: '45001000c0fffd01' });
    assert.equal(decodeItemEntry(packed).content, 26);
    assert.equal(keyed.toString('hex'), '45001000c0fffd01' + '0'.repeat(32));
    const many = buildContainerSync({ records: Array.from({ length: 130 },
        (_, i) => ({ container: 3, slot: i, entry: null })) });
    assert.deepEqual(many.map(frame => frame.body[1]), [127, 3]);
});

test('ground item owner id mirrors the lab player id', () => {
    // CreateItem 0x489bb6 compares body+0x22 with char+0x66a8 (the client's own
    // character id). ground-01's character dump has 1 there, so the default is
    // the lab player id, not the pembanding session's 19.
    assert.equal(GROUND_ITEM_SERIAL, 1);
    const packet = buildGroundItem({ position: '00a27f903a02c90a', objectId: 2501,
                                     item: { type: 4, content: 1, count: 40 } });
    assert.equal(packet.body.readUInt32LE(0x22), GROUND_ITEM_SERIAL);
});

test('drop reply carries only the named container and the ground spawn', async () => {
    const position = '00a27f903a02c90a';
    const item = { type: 0, content: 1, count: 1, value8: 1 << 16 };
    const bag = buildDropReply({ container: USE_CONTAINER_BAG, gold: 7, sync: true,
                                 headers: [BAG_HEADER_ENTRY], items: [],
                                 ground: { position, objectId: 30001, serial: 30001, item } });
    assert.deepEqual(bag.frames.map(frame => frame.proto), [0x16, 0x16, GROUND_ITEM_OPCODE]);
    assert.equal(bag.frames[1].body[0], 0);              // bag sync
    const cash = buildDropReply({ container: USE_CONTAINER_CASH, cashItems: [],
                                  items: [{ slot: 1, type: 4, content: 1 }],
                                  ground: { position, objectId: 30002, serial: 30002, item } });
    assert.deepEqual(cash.frames.map(frame => frame.proto), [0x16, GROUND_ITEM_OPCODE]);
    assert.equal(cash.frames[0].body[0], STORAGE_SUBTYPE_CASH);
    const bare = buildDropReply({ container: USE_CONTAINER_BAG, items: [], sync: false });
    assert.deepEqual(bare.frames.map(frame => frame.proto), [0x16]);
    await assert.rejects(() => buildDropReplyWire({ container: USE_CONTAINER_CASH, cashItems: null }),
                         TypeError);
    const { wire, reply } = await buildDropReplyWire({ container: USE_CONTAINER_BAG, items: [],
                                                        headers: [], ground: null });
    const { useSeed, decodeServerPacket } = requireDecoder();
    const packet = decodeServerPacket(wire, 0, useSeed(null));
    assert.ok(packet);
    assert.deepEqual(packet.body, reply.frames[0].body);
});

test('cash container block mirrors the native 0x16 subtype-4 reader', () => {
    // 0x4dcad6: 125 entries from body+9 into [char+0x283b], no wallet and no
    // page headers (entry i = cash slot i), unlike the bag block.
    const block = buildCashBlock({ items: [{ slot: 2, type: 3, content: 1131, count: 1, value8: 1 << 16 }] });
    assert.equal(block.length, CASH_STORAGE_BODY_BYTES);
    assert.equal(block.length, CASH_BLOCK_PREFIX_BYTES + CASH_ITEM_SLOTS * ITEM_ENTRY_BYTES);
    assert.equal(block[0], STORAGE_SUBTYPE_CASH);
    assert.deepEqual(decodeItemEntry(block.subarray(CASH_BLOCK_PREFIX_BYTES + 2 * ITEM_ENTRY_BYTES,
                                                    CASH_BLOCK_PREFIX_BYTES + 3 * ITEM_ENTRY_BYTES)),
                     { type: 3, content: 1131, count: 1, value8: 1 << 16, unique: 0, payload: 0 });
    // Every other entry stays zero (the client copies the whole block).
    assert.deepEqual(block.subarray(CASH_BLOCK_PREFIX_BYTES, CASH_BLOCK_PREFIX_BYTES + 2 * ITEM_ENTRY_BYTES),
                     Buffer.alloc(2 * ITEM_ENTRY_BYTES));
    assert.throws(() => buildCashBlock({ items: new Array(CASH_ITEM_SLOTS + 1).fill({ type: 4, content: 1 }) }),
                  RangeError);
    assert.throws(() => buildCashBlock({ items: [{ slot: CASH_ITEM_SLOTS, type: 4, content: 1 }] }), RangeError);
});

test('cash purchase reply pushes the balance and the subtype-4 cash block', () => {
    // The bought item must land at the lab's allocated cash slot even when a
    // lower slot is free (sparse slot maps match the client-visible index).
    const reply = buildPurchaseReply({ cash: 300000000, price: 19550, row: 268, gold: 7,
                                       container: CONTAINER_CASH, slot: 2,
                                       item: { type: 3, content: 1131, count: 1 },
                                       cashItems: [] });
    assert.equal(reply.granted, true);
    assert.equal(reply.container, CONTAINER_CASH);
    assert.equal(reply.slot, 2);
    const [balance, block] = reply.frames;
    assert.equal(balance.proto, 0x01);
    assert.equal(balance.body.readUInt32LE(3), 300000000 - 19550);
    assert.equal(block.proto, 0x16);
    assert.equal(block.body[0], STORAGE_SUBTYPE_CASH);
    assert.deepEqual(decodeItemEntry(block.body.subarray(CASH_BLOCK_PREFIX_BYTES + 2 * ITEM_ENTRY_BYTES,
                                                         CASH_BLOCK_PREFIX_BYTES + 3 * ITEM_ENTRY_BYTES)),
                     { type: 3, content: 1131, count: 1, value8: 1 << 16, unique: 0, payload: 0 });
    assert.deepEqual(block.body.subarray(CASH_BLOCK_PREFIX_BYTES, CASH_BLOCK_PREFIX_BYTES + ITEM_ENTRY_BYTES),
                     Buffer.alloc(ITEM_ENTRY_BYTES));
    assert.throws(() => buildPurchaseReply({ cash: 1, price: 1, row: 0, item: {}, container: 'wallet' }),
                  RangeError);
});

test('container-4 use reply orders the pre-state, effect and both blobs', () => {
    // Self-heal path: subtype 4 (pre-use, entry present for the client's
    // use-type lookup) -> 0x50 effect (container 4) -> subtype 4 post -> subtype 3.
    const before = [{ slot: 2, type: 3, content: 1131, count: 1, value8: 1 << 16 }];
    const reply = buildUseReply({ container: USE_CONTAINER_CASH, slot: 2,
                                  item: { type: 3, content: 1131, count: 1 },
                                  entry: null, gold: 7, headers: [BAG_HEADER_ENTRY],
                                  preCashItems: before, cashItems: [], items: [] });
    assert.equal(reply.frames.length, 4);
    assert.equal(reply.frames[0].proto, 0x16);
    assert.equal(reply.frames[0].body[0], STORAGE_SUBTYPE_CASH);
    assert.deepEqual(decodeItemEntry(reply.frames[0].body.subarray(CASH_BLOCK_PREFIX_BYTES + 2 * ITEM_ENTRY_BYTES,
                                                                    CASH_BLOCK_PREFIX_BYTES + 3 * ITEM_ENTRY_BYTES)),
                     { type: 3, content: 1131, count: 1, value8: 1 << 16, unique: 0, payload: 0 });
    assert.equal(reply.frames[1].proto, 0x50);
    assert.equal(reply.frames[1].body.readUInt8(5), USE_CONTAINER_CASH);
    assert.equal(reply.frames[1].body.readUInt8(6), 2);
    assert.deepEqual(reply.frames[1].body.subarray(USE_EFFECT_ENTRY_OFFSET), Buffer.alloc(ITEM_ENTRY_BYTES));
    assert.equal(reply.frames[2].body[0], STORAGE_SUBTYPE_CASH);
    assert.deepEqual(reply.frames[2].body.subarray(CASH_BLOCK_PREFIX_BYTES + 2 * ITEM_ENTRY_BYTES,
                                                    CASH_BLOCK_PREFIX_BYTES + 3 * ITEM_ENTRY_BYTES),
                     Buffer.alloc(ITEM_ENTRY_BYTES));
    assert.equal(reply.frames[3].body[0], 3);
    assert.equal(reply.frames[3].body.readBigUInt64LE(WALLET_OFFSET), 7n);
    // Without a pre-state the mirror already exists: effect + cash blob + bag blob.
    const plain = buildUseReply({ container: USE_CONTAINER_CASH, slot: 2,
                                  item: { type: 3, content: 1131, count: 1 }, entry: null,
                                  cashItems: [], items: [] });
    assert.deepEqual(plain.frames.map(frame => frame.proto), [0x50, 0x16, 0x16]);
    assert.equal(plain.frames[1].body[0], STORAGE_SUBTYPE_CASH);
    assert.equal(plain.frames[2].body[0], 3);
    assert.throws(() => buildUseReply({ container: USE_CONTAINER_CASH, slot: 2,
                                        item: { type: 4, content: 1, count: 1 } }), TypeError);
});


test("facade exports exactly the pinned 178 names (Fase 6)", () => {
    const facade = require("../server/hevalab/common/world_packets.cjs");
    const EXPORT_NAMES_PIN = ["APPEARANCE_BYTE_OFFSET", "APPEARANCE_OPCODE", "BAG_HEADER_ENTRY", "BAG_ITEM_SLOTS", "BAG_PAGE_HEADERS", "BAG_SYNC_BLOCK_C_BYTES", "BAG_SYNC_BLOCK_C_OFFSET", "BAG_SYNC_BLOCK_D_BYTES", "BAG_SYNC_BLOCK_D_OFFSET", "BAG_SYNC_BODY_BYTES", "BAG_SYNC_LIST0_OFFSET", "BAG_SYNC_LIST1_OFFSET", "BAG_SYNC_LIST_ENTRIES", "BAG_SYNC_PREFIX_BYTES", "CASH_BLOCK_PREFIX_BYTES", "CASH_INFO_BODY_BYTES", "CASH_INFO_SUBTYPE", "CASH_INFO_TYPE", "CASH_ITEM_SLOTS", "CASH_STORAGE_BODY_BYTES", "CLONE_SPAWN_BODY_BYTES", "CLONE_SPAWN_OPCODE", "CONTAINER_BAG", "CONTAINER_CASH", "CONTAINER_SYNC_MAX_RECORDS", "CONTAINER_SYNC_OPCODE", "CONTAINER_SYNC_RECORD_BYTES", "DAMAGE_BODY_BYTES", "DAMAGE_FLAG_CRITICAL", "DAMAGE_FLAG_KILL", "DAMAGE_OPCODE", "DEVICE_SPAWN_BYTES", "ENTITY_ID_BASE", "ENTITY_SPAWN_BYTES", "EXP_BODY_BYTES", "EXP_OPCODE", "GROUND_ITEM_BODY_BYTES", "GROUND_ITEM_FLAG", "GROUND_ITEM_OPCODE", "GROUND_ITEM_REMOVE_OPCODE", "GROUND_ITEM_SERIAL", "ITEM_ENTRY_BYTES", "ITEM_PACKET_BODY_BYTES", "ITEM_PACKET_SUBTYPE_ACQUIRED", "LAB_MAX_GOLD", "LAB_MAX_QASH", "LAB_PLAYER_WORLD_ID", "LEARNED_BITMAP_BODY_OFFSET", "LEARNED_SKILL_BODY_OFFSET", "LEARNED_SKILL_BYTES", "LEARNED_SKILL_RECORDS", "LEARNED_SKILL_RECORD_BYTES", "LEARN_SKILL_BODY_BYTES", "LEARN_SKILL_OPCODE", "LEVELUP_BODY_BYTES", "LEVELUP_OPCODE", "MALL_LIST_BLOCK_BYTES", "MALL_LIST_BODY_BYTES", "MALL_LIST_ENTRIES", "MALL_LIST_SUBTYPE", "MESSAGE_STRING_OFFSETS", "MOB_ID_BASE", "MONEY_SYNC_BODY_BYTES", "MONEY_SYNC_OPCODE", "PURCHASE_PRICE_OFFSET", "PURCHASE_REQUEST_BODY_BYTES", "PURCHASE_REQUEST_SUBTYPE", "PURCHASE_REQUEST_TYPE", "PURCHASE_ROW_OFFSET", "QUICK_SLOT_SKILL_KIND", "READY_BODY_BYTES", "SCENES", "SKILL_CAST_END_BODY_BYTES", "SKILL_CAST_END_OPCODE", "SKILL_DAMAGE_BODY_BYTES", "SKILL_DAMAGE_OPCODE", "SKILL_IMPACT_BODY_BYTES", "SKILL_IMPACT_OPCODE", "SKILL_SETTLE_BODY_BYTES", "SKILL_SETTLE_OPCODE", "SKILL_TARGET_CAST_BODY_BYTES", "SKILL_TARGET_CAST_OPCODE", "SPAWN_NAME_OFFSET", "SP_UPDATE_BODY_BYTES", "SP_UPDATE_SUBTYPE", "STORAGE_BODY_BYTES", "STORAGE_SUBTYPE_BAG", "STORAGE_SUBTYPE_CASH", "USE_CONTAINER_BAG", "USE_CONTAINER_CASH", "USE_EFFECT_BODY_BYTES", "USE_EFFECT_ENTRY_OFFSET", "USE_EFFECT_LEGACY_BODY_BYTES", "USE_EFFECT_REMOVED_CONTENT", "USE_EFFECT_SHORT_BODY_BYTES", "USE_REQUEST_BODY_BYTES", "USE_REQUEST_OPCODE", "WALLET_OFFSET", "buildAbsorbStep", "buildAppearanceUpdate", "buildBagSync", "buildCashBlock", "buildCashInfo", "buildClientScriptCall", "buildCloneSpawn", "buildContainerSync", "buildDamage", "buildDeleteReply", "buildDeleteReplyWire", "buildDeviceLink", "buildDeviceSpawn", "buildDropReply", "buildDropReplyWire", "buildEntityMove", "buildEntitySpawn", "buildEntry", "buildExpGain", "buildGroundItem", "buildGroundRemove", "buildItemPacket", "buildLearnSkill", "buildLearnedSkills", "buildLevelUp", "buildLootReply", "buildLootReplyWire", "buildMallList", "buildMoneySync", "buildMoveReply", "buildMoveReplyWire", "buildObjectActivate", "buildObjectStatus", "buildOwnedSkillList", "buildPurchaseReply", "buildPurchaseReplyWire", "buildQuickSlotBar", "buildReady", "buildSceneDeviceSpawns", "buildSceneMobSpawns", "buildSceneNpcSpawns", "buildServerMessage", "buildSkillCastEnd", "buildSkillDamage", "buildSkillImpact", "buildSkillSettle", "buildSkillTargetCast", "buildSpUpdate", "buildSpawn", "buildStorageBlock", "buildUseEffect", "buildUseRefusal", "buildUseReply", "buildUseReplyWire", "buildUseStep", "buildXpLossMessage", "buildZoneEntry", "buildZonePause", "consumeSlot", "createFixture", "decodeItemEntry", "encodeItemEntry", "encodePackets", "headingDegreesToRaw", "loadNpcCatalog", "logicalFrame", "packPosition", "parseBagHeader", "parseItemList", "parsePurchaseBody", "parseSpawn", "parseUseBody", "quickSlotEntries", "readCharTemplate", "readQuickSlots", "replyWorker", "rewriteTransferPort", "sceneNameForMapId", "sceneNameForZone", "unpackPosition"];
    assert.deepEqual(Object.keys(facade).sort(), EXPORT_NAMES_PIN);
});
