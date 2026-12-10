/**
 * Offline decoder: pcap rekaman Heva pembanding -> dump paket yang bisa dibaca.
 *
 * Memakai deobfuscator lab yang sama dengan yang dipakai server (jangan
 * menduplikasi logika kripto):
 *   - C->S (paket klien): deobfuscateClientPacketHeader + deobfuscateClientPacket,
 *     jalur yang sama dengan yang dipakai server saat melayani klien.
 *   - S->C (paket server): tools/s2cDecode.ts — invers obfuscateServerPacket yang
 *     dibangun dari encoder lab (lihat docs/research/heva-s2c-decode-notes.md).
 *     Kunci sesi diambil dari paket 0x0f koneksi sebelumnya, jadi tabel
 *     menyesuaikan diri per koneksi.
 *
 * Pemakaian (dari mana saja):
 *   npx ts-node -r tsconfig-paths/register --transpile-only \
 *       tools/decode-pcap.ts captures/sesi-referensi.pcap
 *   ... --out captures/sesi-referensi.txt
 *   ... --seed 0xabcdef12 --port 50000 --dir both
 *   ... --selftest     # uji parser pcap (tanpa berkas)
 *   ... --calibrate    # uji model S->C terhadap encoder lab
 *   ... --roundtrip    # uji end-to-end: pcap sintetis -> pipeline -> bandingkan
 *
 * Format keluaran (stabil, enak untuk diff):
 *   ### conn 1 192.0.2.11:41234 -> 127.0.0.1:50000 seed=0xabcdef12
 *   t=12.345 C2S proto=0x0003 len=12 wire=12 body=0011aabb...
 *
 * Catatan: panjang di wire bisa lebih panjang dari `len` (+0/+3/+5 pernah
 * terlihat) — kolom `wire` adalah tebakan panjang wire yang dipakai untuk
 * maju ke paket berikutnya; `!` menandai tebakan itu tidak terkonfirmasi.
 */
import fs from 'fs';
import path from 'path';

// Banyak helper membaca berkas dengan path relatif (mis. './src/res/table2.txt'),
// jadi proses harus berjalan dari akar repo.
process.chdir(path.resolve(__dirname, '..'));

import HevaServer from '../ts-server/main/hevaServer';
import HevaProtocolWriter from '../ts-server/network/hevaProtocolWriter';
import { useSeed, decodeServerPacket } from './s2cDecode';
import { looksLikeHttp, httpTranscript } from './httpTranscript';
import { summarizeC2S, summarizeS2C, noteLine } from './s2cDomain';
import {
    DEFAULT_SEED, logError, logLine, parsePcap, reassembleAll,
    decodeClientStream, decodeServerStream, tsAt, setMuted, type Packet,
} from './pcapDecode';

type Args = {
    file?: string;
    out?: string;
    seed: number;
    port: number;
    dir: 'both' | 'C2S' | 'S2C';
    max: number;
    selftest: boolean;
    calibrate: boolean;
    roundtrip: boolean;
};

function parseArgs(argv: string[]): Args
{
    const args: Args = { seed: DEFAULT_SEED, port: 50000, dir: 'both', max: 20000, selftest: false, calibrate: false, roundtrip: false };

    for (let i = 0; i < argv.length; i++)
    {
        const a = argv[i];
        if (a === '--out') args.out = argv[++i];
        else if (a === '--seed') args.seed = Number.parseInt(argv[++i].replace(/^0x/, ''), 16) >>> 0;
        else if (a === '--port') args.port = Number.parseInt(argv[++i], 10);
        else if (a === '--dir') args.dir = (argv[++i] as Args['dir']);
        else if (a === '--max') args.max = Number.parseInt(argv[++i], 10);
        else if (a === '--selftest') args.selftest = true;
        else if (a === '--calibrate') args.calibrate = true;
        else if (a === '--roundtrip') args.roundtrip = true;
        else if (a === '-h' || a === '--help') { console.log(fs.readFileSync(__filename, 'utf8').split('*/')[0].replace(/^\/\*\*?/, '')); process.exit(0); }
        else if (a.startsWith('-')) { console.error('argumen tak dikenal: ' + a); process.exit(2); }
        else args.file = a;
    }

    return args;
}

function buildFrame(payload: Buffer, seq: number, srcPort = 41234, dstPort = 50000, srcIp = [192, 168, 1, 89], dstIp = [103, 235, 75, 30]): Buffer
{
    const tcp = Buffer.alloc(20 + payload.length);
    tcp.writeUInt16BE(srcPort, 0);
    tcp.writeUInt16BE(dstPort, 2);
    tcp.writeUInt32BE(seq >>> 0, 4);
    tcp.writeUInt32BE(1, 8);
    tcp[12] = 5 << 4;
    tcp[13] = 0x18; // PSH|ACK
    payload.copy(tcp, 20);

    const ip = Buffer.alloc(20 + tcp.length);
    ip[0] = 0x45;
    ip[9] = 6;
    ip.writeUInt16BE(20 + tcp.length, 2);
    Buffer.from(srcIp).copy(ip, 12);
    Buffer.from(dstIp).copy(ip, 16);
    tcp.copy(ip, 20);

    const eth = Buffer.alloc(14 + ip.length);
    eth.writeUInt16BE(0x0800, 12);
    ip.copy(eth, 14);
    return eth;
}

/** Bungkus daftar payload TCP menjadi berkas pcap sementara, kembalikan path-nya. */
function writeTempPcap(frames: Buffer[]): string
{
    const chunks: Buffer[] = [];
    const header = Buffer.alloc(24);
    header.writeUInt32LE(0xa1b2c3d4, 0);
    header.writeUInt32LE(2, 4);
    header.writeUInt32LE(0, 8);
    header.writeUInt32LE(65535, 16);
    header.writeUInt32LE(1, 20); // Ethernet
    chunks.push(header);

    let t = 1_700_000_000;
    for (const f of frames)
    {
        const rec = Buffer.alloc(16);
        rec.writeUInt32LE(t++, 0);
        rec.writeUInt32LE(0, 4);
        rec.writeUInt32LE(f.length, 8);
        rec.writeUInt32LE(f.length, 12);
        chunks.push(rec, f);
    }

    const tmp = path.join('/tmp/qeon-lab', `heva-decode-${process.pid}.pcap`);
    fs.mkdirSync(path.dirname(tmp), { recursive: true });
    fs.writeFileSync(tmp, Buffer.concat(chunks));
    return tmp;
}

function selftest(): number
{
    const payloads = [Buffer.from('aabbcc', 'hex'), Buffer.from('00'.repeat(40), 'hex'), Buffer.from('1112', 'hex')];
    let seq = 1000;
    const frames = payloads.map(p => { const f = buildFrame(p, seq); seq += p.length; return f; });

    const tmp = writeTempPcap(frames);
    const conns = parsePcap(tmp, 50000);
    const merged = conns.flatMap(reassembleAll);
    const bytes = merged.length === 1 ? merged[0].data : Buffer.alloc(0);
    const expected = Buffer.concat(payloads);

    const ok = merged.length === 1 && bytes.equals(expected) && merged[0].gaps === 0;
    console.log(`selftest: ${ok ? 'OK' : 'GAGAL'} (koneksi ${conns.length}, ${bytes.length}/${expected.length} byte)`);
    fs.unlinkSync(tmp);
    return ok ? 0 : 1;
}

/**
 * Kalibrasi model S->C terhadap encoder lab.
 *
 * Yang sudah terbukti (16 Okt 2026): model body di bawah mereproduksi byte wire
 * persis, kecuali byte 5 (checksum) — karena rantai checksum encoder dimulai
 * dari tempBuffer = [transformedHeader[0..2], transformedHeader[3], headerValue[3]],
 * bukan dari header plaintext. Jadi model XOR body sudah benar; yang belum
 * selesai adalah membalik penyusunan header untuk mendapat (size, proto,
 * randomBits, randomShifted).
 *
 * Uji ini mengunci pengetahuan itu: kalau hasilnya bukan "body cocok", ada
 * perubahan di encoder/decoder yang membuat catatan riset usang.
 */
function calibrate(): number
{
    const crc = HevaServer.crcTable;
    const tables = HevaServer.lookupTables;

    const cases = [{ proto: 0x0003, n: 4 }, { proto: 0x0042, n: 300 }];
    const realRandom = Math.random;

    let identical = 0;

    for (const c of cases)
    {
        // RNG deterministik: bits = 256, shift = 8.
        (Math as unknown as { random: () => number }).random = () => 0.5;
        const w = new HevaProtocolWriter(c.proto);
        const body = Array.from({ length: c.n }, (_, i) => i & 0xff);
        w.writeBytes(body);
        const wire = w.getBuffer();
        (Math as unknown as { random: () => number }).random = realRandom;

        const bits = 256, shift = 8, size = c.n + 6, secondField = c.proto;
        const hv = (((((shift + bits) & 0xf) << 29) >>> 0) | ((((shift & 0xf) << 11) | (bits & 0x7ff)) << 14)) >>> 0;

        const m = Buffer.concat([Buffer.from([size & 0xff, (size >> 8) & 0xff, secondField & 0xff, (secondField >> 8) & 0xff, 0, 0]), Buffer.from(body)]);
        const tempBuffer = Buffer.alloc(5);
        tempBuffer.writeUInt32LE(hv, 1);
        const transformedHeader = ((tempBuffer.readUInt32LE(0) & 0xFFC00000) | (size & 0xFFF) | ((secondField & 0x3FF) << 12)) >>> 0;
        tempBuffer.writeUInt32LE(transformedHeader, 0);
        // Rantai checksum memakai tempBuffer setelah ditimpa transformedHeader
        // (byte terakhir tetap milik headerValue) — inilah yang dulu meleset.
        const tb = [transformedHeader & 0xff, (transformedHeader >>> 8) & 0xff, (transformedHeader >>> 16) & 0xff, (transformedHeader >>> 24) & 0xff, (hv >>> 24) & 0xff];

        m[4] = (m[4] & 0xE0) | ((transformedHeader & 7) << 2) | ((hv >>> 27) & 3);
        const complexValue = (((m.readUInt32LE(0) & 0xC70038) |
            ((transformedHeader & 0x38 | ((transformedHeader & 0x3C0000 | (hv >>> 7) & 0x1C00000) >>> 9)) >>> 3) |
            (4 * ((hv & 0x6000000) | (4 * (transformedHeader & 0x38000 | (8 * (transformedHeader & 0x1C0 | (32 * (transformedHeader & 0x7000 | ((transformedHeader & 0xFFFFFE00) << 8)))))))))) >>> 0);
        m.writeUInt32LE(complexValue, 0);

        let rolling = 0;
        for (let i = 0; i < 5; i++) { rolling = HevaServer.crcTable[rolling ^ tb[i]]; m[i] ^= HevaServer.lookupTables[i][bits << 2]; }
        for (let cb = 6; cb < size; cb++) { rolling = HevaServer.crcTable[rolling ^ m[cb]]; m[cb] ^= HevaServer.lookupTables[(cb + shift) & 0xf][((cb + bits) & 0x7ff) << 2]; }
        m[4] = (m[4] & 0x1F) | ((hv >>> 17) << 5);
        m.writeUInt32LE(((m.readUInt32LE(0) & 0xFF38FFC7) | (((hv & 0x1800000 | (((0x700000 & hv | (hv >>> 7) & 0x380) >>> 3)) >>> 1)) >>> 0)) >>> 0, 0);
        m[5] = rolling;

        const same = m.equals(wire);
        if (same) identical++;

        logLine(`calibrate proto=0x${c.proto.toString(16).padStart(4, '0')} n=${c.n}: model vs encoder = ${same ? 'identik' : 'BEDA'}`);
    }

    // Kunci sesi harus benar-benar dipakai: paket seed default tidak boleh
    // ter-decode saat tabel memakai kunci lain.
    const probe = new HevaProtocolWriter(0x0003);
    probe.writeBytes([1, 2, 3, 4]);
    const wire = probe.getBuffer();
    const wrongKeyMiss = decodeServerPacket(wire, 0, useSeed(0x12345678)) === null;
    const rightKeyHit = decodeServerPacket(wire, 0, useSeed(null)) !== null;
    logLine(`calibrate: kunci sesi berpengaruh=${wrongKeyMiss && rightKeyHit ? 'ya' : 'TIDAK'}`);

    const ok = identical === cases.length && wrongKeyMiss && rightKeyHit;
    logLine(`calibrate: ${ok ? 'OK (model header+body+checksum identik; decoder menghormati kunci sesi)' : 'BERUBAH — periksa docs/research/heva-s2c-decode-notes.md'}`);
    return ok ? 0 : 1;
}

/**
 * Uji end-to-end: bikin paket dengan encoder lab (RNG acak seperti server),
 * bungkus jadi pcap sintetis, lalu jalankan pipeline penuh (parsePcap ->
 * reassemble -> decodeServerStream) dan bandingkan hasilnya.
 */
function roundtrip(): number
{
    const protos = [0x0003, 0x0042, 0x00e1, 0x0015, 0x0111, 0x006c, 0x003f, 0x0051, 0x0104, 0x0135];
    const frames: Buffer[] = [];
    const expected: { proto: number; body: Buffer }[] = [];
    let seq = 4242;

    for (let i = 0; i < 60; i++)
    {
        const proto = protos[i % protos.length];
        const n = [0, 1, 2, 7, 33, 120, 400][i % 7];
        const body = Buffer.from(Array.from({ length: n }, (_, k) => (k * 5 + i * 31) & 0xff));
        const w = new HevaProtocolWriter(proto);
        if (n > 0) w.writeBytes(Array.from(body));
        const wire = w.getBuffer();
        frames.push(buildFrame(wire, seq, 50000, 41234, [103, 235, 75, 30], [192, 168, 1, 89]));
        seq += wire.length;
        expected.push({ proto, body });
    }

    // Bagian kedua: paket burst asli yang tersimpan di repo (hasil distilasi
    // capture 2026-10-15) harus ter-decode balik persis.
    let burstCases = 0;
    for (const file of ['../ts-server/res/tutorialBurst.json', '../ts-server/res/townBurst.json'])
    {
        const raw = fs.readFileSync(path.join(__dirname, file), 'utf8');
        const packets = (JSON.parse(raw) as { proto: number; body: string }[]).slice(0, 20);
        for (const p of packets)
        {
            const w = new HevaProtocolWriter(p.proto);
            const body = Buffer.from(p.body, 'hex');
            if (body.length > 0) w.writeBytes(Array.from(body));
            const wire = w.getBuffer();
            frames.push(buildFrame(wire, seq, 50000, 41234, [103, 235, 75, 30], [192, 168, 1, 89]));
            seq += wire.length;
            expected.push({ proto: p.proto, body });
            burstCases++;
        }
    }

    const tmp = writeTempPcap(frames);
    const conns = parsePcap(tmp, 50000);
    fs.unlinkSync(tmp);

    if (conns.length !== 1) { logLine(`roundtrip: GAGAL (koneksi ${conns.length})`); return 1; }

    const r = reassembleAll(conns[0])[0];
    const res = decodeServerStream(r, useSeed(null));

    let ok = res.packets.length === expected.length;
    let mismatch = '';
    for (let i = 0; ok && i < expected.length; i++)
    {
        const got = res.packets[i];
        if (got.proto !== expected[i].proto || got.logical !== expected[i].body.length + 6 || !got.body.equals(expected[i].body))
        {
            ok = false;
            mismatch = ` paket ${i}: proto=0x${got.proto.toString(16)} len=${got.logical} (harap 0x${expected[i].proto.toString(16)}/${expected[i].body.length + 6})`;
        }
    }

    logLine(`roundtrip: ${ok ? 'OK' : 'GAGAL'} (${res.packets.length}/${expected.length} paket: ${expected.length - burstCases} sintetis + ${burstCases} burst repo, ${res.skipped} byte resync)${mismatch}`);
    return ok ? 0 : 1;
}

// ----------------------------------------------------------------------- main

async function main(): Promise<number>
{
    const args = parseArgs(process.argv.slice(2));

    // Tabel C->S memakai seed koneksi awal (0xabcdef12) seperti server lab;
    // dibangun di sini supaya semua mode (termasuk uji) memakai tabel yang sama.
    setMuted(true);
    await HevaServer.initTables();
    setMuted(false);

    if (args.selftest) return selftest();
    if (args.calibrate) return calibrate();
    if (args.roundtrip) return roundtrip();
    if (!args.file) { console.error('pakai: decode-pcap.ts <berkas.pcap> [--out file] [--seed hex] [--dir both|C2S|S2C]'); return 2; }
    if (!fs.existsSync(args.file)) { console.error('tidak ada: ' + args.file); return 2; }

    const lines: string[] = [];
    const emit = (s: string) => { lines.push(s); if (lines.length > args.max) throw new Error(`batas ${args.max} baris tercapai (naikkan --max)`); };

    emit(`# ${args.file}`);
    emit(`# port ${args.port} seed-awal 0x${args.seed.toString(16)} dibuat ${new Date().toISOString()}`);

    const conns = parsePcap(args.file, args.port);
    emit(`# ${conns.length} koneksi TCP ke port ${args.port}`);

    let pendingKey: number | null = null;
    let totalC2S = 0;
    let totalS2C = 0;
    let epochNo = 0;

    for (const conn of conns)
    {
        const epochs = reassembleAll(conn);
        if (epochs.length > 1)
            emit(`### (port ${conn.src.split(':')[1]} dipakai ulang: ${epochs.length} koneksi dalam satu quadruple)`);

        for (const r of epochs)
        {
            epochNo++;
            if (process.env.HEVA_DUMP_STREAM === '1')
            {
                const dir = conn.src.includes(':5000') && conn.src.split(':')[1].startsWith('5000') ? 's2c' : 'c2s';
                fs.writeFileSync(`/tmp/qeon-lab/stream-${epochNo}-${dir}.bin`, r.data);
                logLine(`STREAM ${epochNo} ${dir} len=${r.data.length} -> /tmp/qeon-lab/stream-${epochNo}-${dir}.bin`);
            }
            emit('');
            emit(`### conn ${epochNo}${r.fresh ? ' (baru)' : ''} ${conn.src} -> ${conn.dst}${r.gaps ? ` (lubang reassembly: ${r.gaps})` : ''} ${new Date(r.conn.ts * 1000).toISOString().slice(11, 19)}Z+${Math.round((r.conn.ts - conns[0].ts))}s`);
            if (looksLikeHttp(r.data))
            {
                // Kanal auth/login (HTTP/1.1 polos, mis. port 50001): tampilkan
                // transkrip; menyuapnya ke decoder game menghasilkan paket palsu.
                emit(`## ${conn.dir} (HTTP polos — ditranskripsikan, bukan protokol game)`);
                for (const line of httpTranscript(r.data, o => tsAt(r, o))) emit(line);
                continue;
            }

            if (args.dir !== 'S2C' && conn.dir === 'C2S')
            {
                setMuted(true); // kegagalan kandidat indeks bukan error capture
                const res = decodeClientStream(r);
                setMuted(false);
                totalC2S += res.packets.length;
                emit(`## C2S: ${res.packets.length} paket, ${res.skipped} byte tanpa sinkronisasi (${r.data.length} byte stream)`);
                for (const p of res.packets)
                {
                    const t = tsAt(r, p.off).toFixed(3).padStart(9);
                    const note = noteLine(summarizeC2S(p.proto, p.body));
                    emit(`t=${t} C2S proto=0x${p.proto.toString(16).padStart(4, '0')} len=${p.logical} wire=${p.wire}${p.exact ? '' : '!'} idx=${p.index} body=${p.body.toString('hex')}${note ? ' note=' + note : ''}`);
                }
            }

            if (args.dir !== 'C2S' && conn.dir === 'S2C')
            {
                const key = pendingKey ?? args.seed;
                const candidates = useSeed(key);
                const res = decodeServerStream(r, candidates);
                totalS2C += res.packets.length;
                emit(`## S2C: ${res.packets.length} paket, ${res.skipped} byte tanpa sinkronisasi, seed=0x${key.toString(16)}`);
                for (const p of res.packets)
                {
                    const t = tsAt(r, p.off).toFixed(3).padStart(9);
                    const note = noteLine(summarizeS2C(p.proto, p.body));
                    emit(`t=${t} S2C proto=0x${p.proto.toString(16).padStart(4, '0')} len=${p.logical} wire=${p.wire} body=${p.body.toString('hex')}${note ? ' note=' + note : ''}`);
                }
                if (res.nextKey !== null)
                {
                    pendingKey = res.nextKey;
                    emit(`## 0x0f: kunci untuk koneksi berikutnya = 0x${res.nextKey.toString(16)}`);
                }
                else if (res.packets.length === 0)
                {
                    emit(`## peringatan: tidak ada paket S2C yang tervalidasi pada koneksi ini`);
                }
            }
        }
    }

    emit('');
    emit(`# total: C2S ${totalC2S} paket, S2C ${totalS2C} paket`);

    const text = lines.join('\n') + '\n';
    if (args.out) { fs.writeFileSync(args.out, text); logLine(`ditulis: ${args.out} (${lines.length} baris)`); }
    else logLine(text);

    return 0;
}

main().then(code => process.exit(code)).catch(err => { logError(err); process.exit(1); });
