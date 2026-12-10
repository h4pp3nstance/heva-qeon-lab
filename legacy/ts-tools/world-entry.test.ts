import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { playTutorialEntry, playTownBurst } from '../ts-server/game/worldBurst';
import HevaServer from '../ts-server/main/hevaServer';
import HevaClient from '../ts-server/network/hevaClient';
import HevaProtocolReader from '../ts-server/network/hevaProtocolReader';
import HevaProtocolWriter from '../ts-server/network/hevaProtocolWriter';
import ProtocolHandler from '../ts-server/network/protocolHandler';
import CharacterCreationProtocol from '../ts-server/network/protocols/characterCreationProtocol';
import { decodeServerPacket, useSeed } from './s2cDecode';

type Recorded = { t: string; proto: number; body: string };

function recording(file: string): Recorded[]
{
    return JSON.parse(fs.readFileSync(path.join(__dirname, '../ts-server/res', file), 'utf8'));
}

function receiver()
{
    const sent: HevaProtocolWriter[] = [];
    const client = {
        remoteAddress: '127.0.0.1',
        sendPacket(writer: HevaProtocolWriter) { sent.push(writer); },
    } as unknown as HevaClient;
    return { client, sent };
}

function body(writer: HevaProtocolWriter): Buffer { return writer.buffer.subarray(6); }
function proto(writer: HevaProtocolWriter): number { return writer.buffer.readUInt16LE(2); }

function request(protocol: number, bytes = Buffer.alloc(0)): HevaProtocolReader
{
    const packet = Buffer.alloc(6 + bytes.length);
    packet.writeUInt16LE(packet.length, 0);
    packet.writeUInt16LE(protocol, 2);
    bytes.copy(packet, 6);
    return new HevaProtocolReader(packet);
}

test('tutorial dimulai dengan spawn live utuh, bukan body dummy 2216 byte', () => {
    const { client, sent } = receiver();
    CharacterCreationProtocol.sendPlay(client, 'yeet');
    assert.equal(sent.length, 135);
    assert.equal(proto(sent[0]), 0x15);
    const spawn = body(sent[0]);
    assert.equal(spawn.length, 3493);
    assert.equal(spawn.readUInt16LE(38), 36);
    assert.equal(spawn.readUInt16LE(21), 70); // hero tutorial seperti capture live
    assert.equal(spawn.subarray(40, 48).toString('hex'), '00fc3e9050805a09');
    assert.equal(spawn.subarray(-5).toString(), 'yeet\0');
});

test('hanya field nama berubah; urutan dan body lain sama dengan recording', () => {
    const expected = recording('tutorialEntryOrdered.json');
    for (const name of ['a', 'longname9'])
    {
        const { client, sent } = receiver();
        playTutorialEntry(client, name);
        assert.deepEqual(sent.map(proto), expected.map(p => p.proto));
        expected.forEach((packet, i) => {
            const raw = Buffer.from(packet.body, 'hex');
            if (packet.proto === 0x15)
            {
                assert.deepEqual(body(sent[i]), Buffer.concat([raw.subarray(0, raw.length - 5), Buffer.from(name + '\0')]));
            }
            else assert.deepEqual(body(sent[i]), raw);
        });
    }
});

test('handler play tidak menambahkan replay tutorial lama kedua kali', async () => {
    const { client, sent } = receiver();
    await ProtocolHandler.handleData(client, request(0x0b));
    assert.equal(sent.length, 135);
    assert.equal(sent.filter(p => proto(p) === 0x15).length, 1);
    assert.equal(body(sent[0]).subarray(-6).toString(), 'teste\0');
});

test('SKIP 0302 mengirim town map 4 dari recording ordered', async () => {
    const expected = recording('townTransitionOrdered.json');
    const { client, sent } = receiver();
    await ProtocolHandler.handleData(client, request(0x50, Buffer.from('0302', 'hex')));
    assert.equal(sent.length, 232);
    assert.deepEqual(sent.map(proto), expected.map(p => p.proto));
    assert.equal(sent.some(p => [0xe1, 0xe3].includes(proto(p))), false); // notifikasi socket login bukan paket game
    const spawn = body(sent.find(p => proto(p) === 0x15)!);
    assert.equal(spawn.readUInt16LE(38), 4);
    assert.equal(spawn.readUInt16LE(21), 1);
    assert.equal(spawn.subarray(-6).toString(), 'teste\0');
});

test('ping UI selain SKIP tidak memulai transisi town', async () => {
    const { client, sent } = receiver();
    await ProtocolHandler.handleData(client, request(0x50, Buffer.from('0300', 'hex')));
    assert.equal(sent.length, 0);
});

test('seluruh paket entry dan town masih lolos encode/decode wire', async () => {
    await HevaServer.initTables();
    const candidates = useSeed(null);
    const { client, sent } = receiver();
    playTutorialEntry(client, 'yeet');
    playTownBurst(client, 'yeet');
    assert.equal(sent.length, 367);
    for (const writer of sent)
    {
        const wire = writer.getBuffer();
        const decoded = decodeServerPacket(wire, 0, candidates);
        assert.ok(decoded, `decode proto 0x${proto(writer).toString(16)}`);
        assert.equal(decoded.proto, proto(writer));
        assert.deepEqual(decoded.body, body(writer));
    }
});
