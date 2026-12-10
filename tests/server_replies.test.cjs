/** Every checked-in lab reply must decode and re-encode byte-identically. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { before, test } = require('node:test');
// This file is also run as plain `node --test qeon/tests/*.test.cjs` (no -r),
// so register the TS loader here before the legacy modules are required. Node's
// own .ts handling would resolve the extension-less imports as ESM and fail.
if (!require.extensions['.ts']) {
    const root = path.resolve(__dirname, '..');
    require('ts-node').register({ transpileOnly: true, project: path.join(root, 'tsconfig.json') });
}
const { useSeed, decodeServerPacket, reencodeMatches } = require('../legacy/ts-tools/s2cDecode.ts');

let candidates;
before(() => {
    // Tables load synchronously from the pure codec module (Fase 2c);
    // initTables was the legacy HevaServer boot, no longer needed here.
    candidates = useSeed(null);
});

const fixtures = path.resolve(__dirname, '../data/fixtures');
for (const filename of fs.readdirSync(fixtures).filter(name => name.endsWith('.json'))) {
    const raw = JSON.parse(fs.readFileSync(path.join(fixtures, filename), 'utf8'));
    const steps = Array.isArray(raw) ? raw : [raw];
    for (const [index, step] of steps.entries()) {
        test(`${filename} step ${index + 1}: reply checksum, size, and re-encode`, () => {
            const wire = Buffer.from(step.response_hex, 'hex');
            let offset = 0;
            const logicalFrames = [];
            while (offset < wire.length) {
                const packet = decodeServerPacket(wire, offset, candidates);
                assert.ok(packet, `Undecodable reply at ${offset}`);
                assert.ok(reencodeMatches(wire, offset, packet));
                const logical = Buffer.alloc(packet.size);
                logical.writeUInt16LE(packet.size);
                logical.writeUInt16LE(packet.proto, 2);
                packet.body.copy(logical, 6);
                logicalFrames.push(logical.toString('hex'));
                offset += packet.size;
            }
            assert.equal(offset, wire.length);
            if (step.response_logical_hex) {
                assert.deepEqual(logicalFrames, [step.response_logical_hex]);
            }
            if (step.response_logical_frames) {
                assert.deepEqual(logicalFrames, step.response_logical_frames);
            }
        });
    }
}
