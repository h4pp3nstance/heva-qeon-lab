/**
 * CLI/worker coverage for qeon/tools/s2c_decode_cli.cjs (TOOLING Level A/B).
 *
 * The decoder itself is covered by server_replies.test.cjs; this file pins the
 * runner contract the digest relies on: one JSONL result per input, stable ids
 * in stdin mode, per-line errors that do not kill the batch, and the documented
 * 0x16 subtype-3 domain summary (wallet/entries/items).
 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { test } = require('node:test');

const ROOT = path.resolve(__dirname, '..', '..');
const RUNNER = path.join(ROOT, 'qeon', 'tools', 's2c_decode_cli.cjs');
const VERSION_WIRE = 'c1c3086505e425b95ebbb16352c6ab1eb270e95b';
const ACK_WIRE = 'c2c30861199535b85ebbb1';

function runRunner(args, input) {
    return spawnSync('node', [RUNNER, ...args], {
        input, encoding: 'utf8', cwd: ROOT, timeout: 15000,
    });
}

function parseLines(stdout) {
    return stdout.trim().split('\n').filter(Boolean).map(line => JSON.parse(line));
}

test('selftest decodes the version fixture reply to proto 0x08', () => {
    const result = runRunner(['--selftest']);
    assert.equal(result.status, 0, result.stderr);
    const record = JSON.parse(result.stdout.trim());
    assert.equal(record.undecodable_at, null);
    assert.equal(record.decoded_bytes, record.bytes);
    assert.equal(record.frames[0].proto, 8);
});

test('stdin worker batches wires, keeps ids, and survives invalid input', () => {
    const requests = [
        { id: 0, hex: VERSION_WIRE },
        { id: 1, hex: ACK_WIRE },
        { id: 2, hex: 'not-hex' },
        { id: 3, hex: 'abcd' }, // valid hex, too short: must fail per-line, not per-process
    ].map(request => JSON.stringify(request)).join('\n') + '\n';
    const result = runRunner(['--stdin'], requests);
    assert.equal(result.status, 0, result.stderr);
    const lines = parseLines(result.stdout);
    assert.equal(lines.length, 4);
    assert.equal(lines[0].id, 0);
    assert.equal(lines[0].frames[0].proto, 8);
    assert.equal(lines[1].id, 1);
    assert.equal(lines[1].frames[0].proto, 12);
    assert.match(lines[2].error, /invalid hex/);
    assert.equal(lines[3].undecodable_at, 0);
});

test('fixture replies decode with the 0x16 subtype-3 domain summary intact', () => {
    const fixture = JSON.parse(
        fs.readFileSync(path.join(ROOT, 'qeon', 'fixtures', 'world-pirke-npc.json'), 'utf8'));
    const steps = Array.isArray(fixture) ? fixture : [fixture];
    const requests = steps.map((step, index) => JSON.stringify({ id: index, hex: step.response_hex }))
        .join('\n') + '\n';
    const result = runRunner(['--stdin'], requests);
    assert.equal(result.status, 0, result.stderr);
    const frames = parseLines(result.stdout).flatMap(record => record.frames);
    assert.ok(frames.every(frame => frame.proto_hex), 'every frame has a proto');
    assert.equal(frames.filter(frame => frame.proto === 0x42).length, 64);
    const storage = frames.find(frame => frame.proto === 0x16
        && frame.summary && frame.summary.subtype === 3);
    assert.ok(storage, 'fixture must include a 0x16 subtype-3 storage block');
    assert.equal(storage.summary.wallet, '300000000');
    assert.equal(storage.summary.entries, 130);
    // The live bag: the page header plus two potions and the return scroll.
    assert.equal(storage.summary.items.length, 4);
    assert.equal(storage.summary.items[0].type, 4);
});
