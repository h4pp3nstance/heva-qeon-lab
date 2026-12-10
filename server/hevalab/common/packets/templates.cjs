'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { CATALOG_DIR, SCENES, MALL_LIST_ENTRIES } = require('./constants.cjs');
// The live character's own head values (level 70, job 122, 9869 HP), frozen by
// tools/catalog-gen/char_template.py. Every generated fixture uses them unless the
// caller says otherwise, because a lab character invented as level 1 opens
// the client with Skill Point 0 and an empty hotbar.
const CHAR_TEMPLATE_PATH = path.join(CATALOG_DIR, 'char-info-template.json');

const QUICK_SLOTS_PATH = path.join(CATALOG_DIR, 'quick-slots.json');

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

module.exports = { CHAR_TEMPLATE_PATH, QUICK_SLOTS_PATH, readCharTemplate, charStatsFor, readEntryFrames, readQuickSlots, sceneNameForZone, sceneNameForMapId, loadNpcCatalog, tutorialInitOff, loadTutorialInitOff, npcStats, loadNpcStats };
