'use strict';

const { MESSAGE_STRING_OFFSETS, MESSAGE_STRING_UTF16, MESSAGE_FRAME_HEADER_BYTES, DEVICE_SPAWN_BYTES, ENTITY_SPAWN_BYTES, ENTITY_ID_BASE, MOB_ID_BASE } = require('./constants.cjs');
const { integer, packPosition, headingDegreesToRaw } = require('./util.cjs');
const { loadNpcCatalog, loadTutorialInitOff, loadNpcStats } = require('./templates.cjs');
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
    // Layout verified at runtime 19 Oct 2026 (run var/artifacts/tutorial-scene-01):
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

module.exports = { buildServerMessage, buildObjectActivate, buildObjectStatus, buildDeviceSpawn, buildEntitySpawn, buildEntityMove, buildDeviceLink, buildClientScriptCall, buildZonePause, labHostileStat, buildSceneNpcSpawns, buildSceneMobSpawns, buildSceneDeviceSpawns };
