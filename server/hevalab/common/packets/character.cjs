'use strict';

const { SCENES, SPAWN_NAME_OFFSET, READY_BODY_BYTES, LAB_PLAYER_WORLD_ID, LEARNED_BITMAP_BODY_OFFSET, LEARNED_BITMAP_MAX_ROW } = require('./constants.cjs');
const { integer, packPosition } = require('./util.cjs');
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

module.exports = { buildSpawn, APPEARANCE_OPCODE, APPEARANCE_BYTE_OFFSET, buildAppearanceUpdate, buildReady, PLAYER_STATS_OPCODE, PLAYER_STATS_BODY_BYTES, buildPlayerStats, EXP_OPCODE, EXP_BODY_BYTES, buildExpGain, LEVELUP_OPCODE, LEVELUP_BODY_BYTES, buildLevelUp, LEARN_SKILL_OPCODE, LEARN_SKILL_BODY_BYTES, SP_UPDATE_SUBTYPE, SP_UPDATE_BODY_BYTES, buildSpUpdate, buildXpLossMessage, buildLearnSkill, applyLearnedSkills };
