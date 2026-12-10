'use strict';

const assert = require('node:assert/strict');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const test = require('node:test');
const { decodeFrame } = require('../server/hevalab/common/wire_codec.cjs');

// Captured primary requests: boot-primary-select-01,
// boot-primary-select-channel-01/02, and boot-primary-characters-01.
// Keep these independent of generated fixtures.
const captures = [
    {
        name: 'version19', index: 0,
        hex: '8cf66e291663a9bd5a425268c829565c7457cc',
        logicalHex: '0e000300000007091100e8030000',
        bodyHex: '07091100e8030000', tail: '565c7457cc',
        opcode: 3, checksum: 0x63, headerHex: '13304033ad',
    },
    {
        name: 'select17', index: 1,
        hex: 'ac24af32b474476f7c05879bc181e48e42',
        logicalHex: '0a000400000001000000',
        bodyHex: '01000000', tail: '879bc181e48e42',
        opcode: 4, checksum: 0x74, headerHex: '1140402bf2',
    },
    {
        name: 'select11', index: 1,
        hex: '2c24e032b683d36f8305d2',
        logicalHex: '0a000400000001000000',
        bodyHex: '01000000', tail: 'd2',
        opcode: 4, checksum: 0x83, headerHex: '0b40402b26',
    },
    {
        name: 'server-select15', index: 1,
        hex: '2c25c232b6d48d412f057a8ba562a5',
        logicalHex: '0a000400000001000000',
        bodyHex: '01000000', tail: '7a8ba562a5',
        opcode: 4, checksum: 0xd4, headerHex: '0f40402bae',
    },
    {
        name: 'channel-select14', index: 2,
        hex: '89b33dc32795e32c2d592f549dfb',
        logicalHex: '0b000a0000000100000001',
        bodyHex: '0100000001', tail: '549dfb',
        opcode: 10, checksum: 0x95, headerHex: '0ea040126c',
    },
    {
        name: 'channel-select13', index: 2,
        hex: '49333dc324da1e730851cb44f9',
        logicalHex: '0b000a0000000100000001',
        bodyHex: '0100000001', tail: '44f9',
        opcode: 10, checksum: 0xda, headerHex: '0da040124a',
    },
    {
        name: 'character-list9-bodyless', index: 1,
        hex: 'ae44c132b4e0af8955',
        logicalHex: '060012000000',
        bodyHex: '', tail: 'af8955',
        opcode: 18, checksum: 0xe0, headerHex: '0920412b6a',
    },
    {
        name: 'name-check17', index: 2,
        hex: '4a8252c32520d9e743dd4bb731b13e2771',
        logicalHex: '0c0011000000746573746500',
        bodyHex: '746573746500', tail: '31b13e2771',
        opcode: 17, checksum: 0x20, headerHex: '11104112b0',
    },
    {
        name: 'create-character23', index: 3,
        hex: '03ccd05a8baebbe7370597846de6feef0c8dfcdd25ceab',
        logicalHex: '150013000000000000000000000000746573746500',
        bodyHex: '000000000000000000746573746500', tail: 'ceab',
        opcode: 19, checksum: 0xae, headerHex: '173081604d',
    },
    {
        name: 'select-character15', index: 4,
        hex: 'f35e4f99883c732841e6bb2c55722d',
        logicalHex: '0b00150000000100000000',
        bodyHex: '0100000000', tail: '2c55722d',
        opcode: 21, checksum: 0x3c, headerHex: '0f50817c93',
    },
];

for (const capture of captures) {
    test(`${capture.name}: exact captured logical bytes and checksum`, async () => {
        const input = Buffer.from(capture.hex, 'hex');
        const before = Buffer.from(input);
        const cwd = process.cwd();
        const frame = await decodeFrame(input, capture.index);
        assert.equal(process.cwd(), cwd);
        assert.deepEqual(input, before);
        assert.equal(frame.index, capture.index);
        assert.equal(frame.wireHex, capture.hex);
        assert.equal(frame.wireBytes, input.length);
        assert.equal(frame.logicalBytes, capture.logicalHex.length / 2);
        assert.equal(frame.logicalHex, capture.logicalHex);
        assert.equal(frame.bodyHex, capture.bodyHex);
        assert.equal(frame.opcode, capture.opcode);
        assert.equal(frame.checksum, capture.checksum);
        assert.equal(frame.checksumValid, true);
        assert.equal(frame.headerHex, capture.headerHex);
        assert.equal(frame.undecodedTailHex, capture.tail);
        assert.equal(frame.paddingBytes, capture.tail.length / 2);
        assert.deepEqual(JSON.parse(JSON.stringify(frame)), frame);
    });

    test(`${capture.name}: every truncated prefix waits, including complete logical payload`, async () => {
        const full = Buffer.from(capture.hex, 'hex');
        for (let length = 0; length < full.length; length++) {
            assert.equal(await decodeFrame(full.subarray(0, length), capture.index), null, `prefix ${length}`);
        }
    });

    test(`${capture.name}: checksum and payload mutations are rejected`, async () => {
        for (const offset of [5, ...(capture.bodyHex ? [6] : [])]) {
            const corrupt = Buffer.from(capture.hex, 'hex');
            corrupt[offset] ^= 1;
            await assert.rejects(decodeFrame(corrupt, capture.index), /checksum mismatch/);
        }
    });

    test(`${capture.name}: wrong packet index is rejected`, async () => {
        await assert.rejects(decodeFrame(Buffer.from(capture.hex, 'hex'), capture.index + 1), /invalid packet header/);
    });
}

test('concatenated frames consume only the announced first wire length', async () => {
    const stream = Buffer.from(captures[0].hex + captures[1].hex, 'hex');
    const first = await decodeFrame(stream, 0);
    assert.equal(first.wireBytes, 19);
    assert.equal(first.wireHex, captures[0].hex);
    assert.equal(first.undecodedTailHex, captures[0].tail);
    const second = await decodeFrame(stream.subarray(first.wireBytes), 1);
    assert.equal(second.wireHex, captures[1].hex);
    assert.equal(first.wireBytes + second.wireBytes, stream.length);
});

test('tail bytes are retained as undecoded, not authenticated payload', async () => {
    const input = Buffer.from(captures[1].hex, 'hex');
    input[input.length - 1] ^= 1;
    const frame = await decodeFrame(input, 1);
    assert.equal(frame.bodyHex, '01000000');
    assert.equal(frame.undecodedTailHex, '879bc181e48e43');
});

test('invalid types, indices and oversized input are rejected', async () => {
    const input = Buffer.from(captures[0].hex, 'hex');
    await assert.rejects(decodeFrame('00', 0), /must be a Buffer/);
    for (const index of [-1, 0.5, NaN, Infinity, Number.MAX_SAFE_INTEGER + 1, '0', undefined]) {
        await assert.rejects(decodeFrame(input, index), /non-negative safe integer/);
    }
    await assert.rejects(decodeFrame(Buffer.alloc(65536), 0), /exceeds 65535/);
});

test('CLI emits only JSON lines, recovers per line, and runs outside repository cwd', () => {
    const tool = path.resolve(__dirname, '../server/hevalab/common/wire_codec.cjs');
    const requests = [
        JSON.stringify({ hex: captures[0].hex, index: 0 }),
        JSON.stringify({ hex: 'xyz', index: 1 }),
        JSON.stringify({ hex: captures[1].hex, index: 0 }),
        '{invalid json',
        JSON.stringify({ hex: captures[2].hex, index: 1 }),
        JSON.stringify({ hex: captures[2].hex.slice(0, -2), index: 1 }),
        JSON.stringify({ hex: captures[0].hex, index: 1 }),
        JSON.stringify({ hex: captures[0].hex, index: 0 }),
    ];
    const result = spawnSync(process.execPath, [tool], {
        cwd: path.resolve(__dirname, '..'),
        env: { ...process.env, NODE_DISABLE_COMPILE_CACHE: '1' },
        input: `${requests.join('\n')}\n`,
        encoding: 'utf8',
        timeout: 30000,
    });
    assert.ifError(result.error);
    assert.equal(result.status, 0, result.stderr);
    const responses = result.stdout.trim().split('\n').map(line => JSON.parse(line));
    assert.equal(responses.length, requests.length);
    assert.equal(responses[0].frame.logicalHex, captures[0].logicalHex);
    for (const position of [1, 2, 3, 6]) {
        assert.equal(responses[position].ok, false);
        assert.equal(typeof responses[position].error, 'string');
    }
    assert.equal(responses[4].ok, true);
    assert.equal(responses[4].frame.wireHex, captures[2].hex);
    assert.deepEqual(responses[5], { ok: true, frame: null });
    assert.match(responses[6].error, /invalid packet header/);
    assert.match(result.stderr, /Lookup index mismatch/);
    assert.equal(responses[7].ok, true);
    assert.equal(responses[7].frame.logicalHex, captures[0].logicalHex);
});
