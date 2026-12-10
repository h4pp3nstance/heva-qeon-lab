'use strict';

const { SCENES, MOB_ID_BASE } = require('./constants.cjs');
const { codec, encodePackets } = require('./wire.cjs');
const { CHAR_TEMPLATE_PATH, QUICK_SLOTS_PATH, charStatsFor, readQuickSlots, sceneNameForZone, sceneNameForMapId } = require('./templates.cjs');
const { buildAppearanceUpdate, buildPlayerStats, buildExpGain, buildLevelUp, buildSpUpdate, buildXpLossMessage, buildLearnSkill } = require('./character.cjs');
const { buildItemPacket, buildGroundItem, buildCashInfo, buildGroundRemove, CONTAINER_SYNC_OPCODE, buildContainerSync, buildCloneSpawn, buildBagSync } = require('./items.cjs');
const { buildQuickSlotBar, buildDamage, buildSkillImpact, buildSkillDamage, buildSkillSettle, buildSkillCastEnd, buildSkillTargetCast } = require('./skill.cjs');
const { buildServerMessage, buildObjectActivate, buildObjectStatus, buildDeviceSpawn, buildEntitySpawn, buildEntityMove, buildDeviceLink, buildClientScriptCall, buildZonePause } = require('./world.cjs');
const { buildPurchaseReplyWire, buildUseReply, buildUseRefusal, buildMoveReplyWire, buildDropReplyWire, buildDeleteReplyWire, buildLootReplyWire } = require('./replies.cjs');
const { buildZoneEntry } = require('./entry.cjs');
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
                // module. Verified end to end in var/artifacts/tutorial-scene-01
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
                                                level: request.level, job: request.job,
                                                hp: request.hp, mp: request.mp, sp: request.sp,
                                                statHead: request.statHead, owned: request.owned,
                                                stats: entryStats,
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

module.exports = { replyWorker };
