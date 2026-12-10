'use strict';

const { LAB_PLAYER_WORLD_ID, QUICK_SLOT_SKILL_KIND, LEARNED_SKILL_BYTES, LEARNED_SKILL_RECORD_BYTES } = require('./constants.cjs');
const { integer } = require('./util.cjs');
const { buildMallList } = require('./items.cjs');
// Historical offset: body 0x308 is where the spawn handler copies the
// QUEST slot table from (Blok2 -> char+0x33f3), not a skill list — see
// applyLearnedSkills. Kept exported for the test-compat readback only.
const LEARNED_SKILL_RECORDS = 20;

const LEARNED_SKILL_BODY_OFFSET = 0x308;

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
                            flags = 0, statusMask = 0, statusValues,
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
        // Per-slot signed status payload words (live-caught 10 Des):
        // the tail used to hardcode -20 (Shadow Strike's value), which
        // slowed the player on Quick Move. Callers now pass the row's
        // computed values; absent values stay zero (live parity for
        // slots the row does not fill).
        const values = statusValues ?? [];
        const tail = Buffer.alloc(8);
        for (let i = 0; i < 4; i++) {
            tail.writeInt16LE(integer(values[i] ?? 0, 'statusValue', -0x8000, 0x7fff), i * 2);
        }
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

module.exports = { LEARNED_SKILL_RECORDS, LEARNED_SKILL_BODY_OFFSET, quickSlotEntries, buildQuickSlotBar, buildOwnedSkillList, buildLearnedSkills, DAMAGE_OPCODE, DAMAGE_BODY_BYTES, DAMAGE_FLAG_KILL, DAMAGE_FLAG_CRITICAL, buildDamage, SKILL_IMPACT_OPCODE, SKILL_IMPACT_BODY_BYTES, SKILL_DAMAGE_OPCODE, SKILL_DAMAGE_BODY_BYTES, SKILL_DAMAGE_EXTENDED_BODY_BYTES, buildSkillImpact, buildSkillDamage, SKILL_SETTLE_OPCODE, SKILL_SETTLE_BODY_BYTES, buildSkillSettle, SKILL_CAST_END_OPCODE, SKILL_CAST_END_BODY_BYTES, buildSkillCastEnd, SKILL_TARGET_CAST_OPCODE, SKILL_TARGET_CAST_BODY_BYTES, buildSkillTargetCast };
