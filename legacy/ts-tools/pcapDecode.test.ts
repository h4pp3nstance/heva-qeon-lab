import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import HevaServer from '../ts-server/main/hevaServer';
import HevaProtocolWriter from '../ts-server/network/hevaProtocolWriter';
import { decodeServerStream, parsePcap, reassembleAll, reassemble, tsAt, type Conn, type Segment } from './pcapDecode';
import { useSeed } from './s2cDecode';

function segment(seq: number, text: string | Buffer, ts: number, syn = false): Segment
{
    return { seq, data: typeof text === 'string' ? Buffer.from(text) : text, ts, syn };
}

function connection(segments: Segment[]): Conn
{
    return { id: 1, dir: 'S2C', src: '127.0.0.1:50000', dst: '127.0.0.1:45000', ts: 1, segments };
}

test('TCP reorder tidak membuang prefix yang terlambat tiba', () => {
    const conn = connection([segment(100, '', 1, true), segment(105, 'EFGH', 2), segment(101, 'ABCD', 3)]);
    const [r] = reassembleAll(conn);
    assert.equal(r.data.toString(), 'ABCDEFGH');
    assert.equal(r.gaps, 0);
    assert.equal(r.fresh, true);
    assert.equal(tsAt(r, 0), 2);
    assert.equal(tsAt(r, 4), 2); // byte E belum bisa diserahkan sebelum ABCD tiba
});

test('reorder tanpa SYN tetap mengurutkan seluruh data yang tersedia', () => {
    const conn = connection([segment(105, 'EFGH', 2), segment(101, 'ABCD', 3)]);
    const [r] = reassembleAll(conn);
    assert.equal(r.data.toString(), 'ABCDEFGH');
    assert.equal(r.gaps, 0);
    assert.equal(r.fresh, false);
});

test('SYN memakai satu sequence; SYN retransmisi bukan epoch baru', () => {
    const conn = connection([segment(100, '', 1, true), segment(100, '', 2, true), segment(101, 'AB', 3)]);
    const epochs = reassembleAll(conn);
    assert.equal(epochs.length, 1);
    assert.equal(epochs[0].gaps, 0);
    assert.equal(epochs[0].data.toString(), 'AB');
});

test('quadruple yang dipakai ulang dengan SYN baru tetap dipisah', () => {
    const conn = connection([
        segment(100, '', 1, true), segment(101, 'AB', 2),
        segment(500, '', 3, true), segment(501, 'CD', 4),
    ]);
    const epochs = reassembleAll(conn);
    assert.deepEqual(epochs.map(r => r.data.toString()), ['AB', 'CD']);
    assert.deepEqual(epochs.map(r => r.gaps), [0, 0]);
    assert.deepEqual(epochs.map(r => r.fresh), [true, true]);
});

test('overlap dan retransmisi tidak menduplikasi atau membuang byte baru', () => {
    const conn = connection([
        segment(100, '', 1, true), segment(101, 'ABCD', 2),
        segment(103, 'CDEF', 3), segment(101, 'ABCD', 4), segment(107, 'GH', 5),
    ]);
    const [r] = reassembleAll(conn);
    assert.equal(r.data.toString(), 'ABCDEFGH');
    assert.equal(r.gaps, 0);
});

test('rollover uint32 tidak menukar urutan byte', () => {
    const conn = connection([
        segment(0xfffffff9, '', 1, true), segment(0, 'GHIJ', 2), segment(0xfffffffa, 'ABCDEF', 3),
    ]);
    const [r] = reassembleAll(conn);
    assert.equal(r.data.toString(), 'ABCDEFGHIJ');
    assert.equal(r.gaps, 0);
});

test('celah yang benar-benar tidak terekam tetap dilaporkan', () => {
    const conn = connection([segment(100, '', 1, true), segment(101, 'AB', 2), segment(105, 'EF', 3)]);
    const r = reassemble(conn, conn.segments, true);
    assert.equal(r.gaps, 1);
    assert.equal(r.data.toString(), 'ABEF'); // tidak memalsukan byte yang hilang
});

test('paket spawn multi-segmen pulih setelah reorder dan lolos checksum', async () => {
    await HevaServer.initTables();
    const spawn = new HevaProtocolWriter(0x15);
    const body = Buffer.alloc(3493, 0);
    body.writeUInt16LE(36, 38);
    spawn.writeBytes(Array.from(body));
    const wire = spawn.getBuffer();
    const conn = connection([
        segment(100, '', 1, true), segment(1541, wire.subarray(1440, 2880), 2),
        segment(2981, wire.subarray(2880), 3), segment(101, wire.subarray(0, 1440), 4),
    ]);
    const [r] = reassembleAll(conn);
    const decoded = decodeServerStream(r, useSeed(null));
    assert.equal(r.gaps, 0);
    assert.equal(decoded.skipped, 0);
    assert.equal(decoded.packets.length, 1);
    assert.equal(decoded.packets[0].proto, 0x15);
    assert.deepEqual(decoded.packets[0].body, body);
});

const capture = path.join(__dirname, '../../captures/sesi-referensi.pcap');
test('capture live: 68511 byte game utuh dan dua spawn pulih tanpa resync', {
    skip: !fs.existsSync(capture) && 'capture lokal tidak disertakan di Git',
}, async () => {
    await HevaServer.initTables();
    const conn = parsePcap(capture, 50000).find(c => c.dir === 'S2C' && c.dst.endsWith(':37871'))!;
    assert.ok(conn);
    const epochs = reassembleAll(conn);
    assert.equal(epochs.length, 1);
    const [r] = epochs;
    assert.equal(r.data.length, 68511);
    assert.equal(r.gaps, 0);
    const decoded = decodeServerStream(r, useSeed(null));
    assert.equal(decoded.skipped, 0);
    assert.equal(decoded.packets.length, 367);
    assert.deepEqual(decoded.packets.filter(p => p.proto === 0x15).map(p => p.body.readUInt16LE(38)), [36, 4]);
    const recorded = ['tutorialEntryOrdered.json', 'townTransitionOrdered.json'].flatMap(file =>
        JSON.parse(fs.readFileSync(path.join(__dirname, '../ts-server/res', file), 'utf8')));
    assert.deepEqual(recorded, decoded.packets.map(p => ({ t: 'S', proto: p.proto, body: p.body.toString('hex') })));
});
