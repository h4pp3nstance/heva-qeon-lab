/**
 * Pipeline decode capture Heva yang bisa dipakai ulang: baca pcap, pisahkan
 * koneksi (termasuk port yang dipakai ulang antar-koneksi), lalu decode kedua
 * arah. Dipakai oleh tools/decode-pcap.ts (dump teks) dan tools/burst-extract.ts
 * (bentuk ulang burst JSON dari capture).
 */
import fs from 'fs';
import HevaServer from '../ts-server/main/hevaServer';
import { deobfuscateClientPacket, deobfuscateClientPacketHeader } from '../ts-server/network/packetUtils';
import { useSeed, decodeServerPacket, type Candidate } from './s2cDecode';

export const DEFAULT_SEED = 0xabcdef12;

/**
 * Protokol yang sudah pernah terlihat (burst repo, protocolHandler, capture
 * live 16 Okt). Dipakai hanya untuk memutuskan paket "tanpa konfirmasi"
 * (paket terakhir sebelum resync) — bukan untuk menyaring paket terkonfirmasi.
 */
export const KNOWN_PROTOCOLS = new Set<number>([
    0x001, 0x003, 0x004, 0x008, 0x00a, 0x00b, 0x00f, 0x011, 0x012, 0x013, 0x014, 0x015, 0x016, 0x018, 0x01c,
    0x022, 0x023, 0x033, 0x034, 0x035, 0x03d, 0x03f, 0x042, 0x044, 0x045, 0x046, 0x047, 0x048, 0x049,
    0x04b, 0x04c, 0x04d, 0x04e, 0x050, 0x051, 0x052, 0x053, 0x054, 0x056, 0x05a, 0x05c, 0x061, 0x062, 0x063,
    0x066, 0x068, 0x069, 0x06a, 0x06c, 0x071, 0x076, 0x078, 0x080, 0x081, 0x082, 0x084, 0x086, 0x087,
    0x090, 0x092, 0x097, 0x098, 0x099, 0x0e1, 0x0e3, 0x102, 0x104, 0x106, 0x108, 0x135,
]);

let muted = false;
const realError = console.error;
const realLog = console.log;
console.error = (...a: unknown[]) => { if (!muted) realError(...a); };
console.log = (...a: unknown[]) => { if (!muted) realLog(...a); };

/** Matikan sementara log bawaan deobfuscator (dipakai saat memindai kandidat). */
export function setMuted(value: boolean) { muted = value; }
export function logLine(text: string) { realLog(text); }
export function logError(...a: unknown[]) { realError(...a); }

// ---------------------------------------------------------------- pcap parsing

export type Segment = { ts: number; seq: number; syn: boolean; data: Buffer };
export type Conn = { id: number; dir: string; ts: number; src: string; dst: string; segments: Segment[] };

function ipv4(buf: Buffer): string
{
    return `${buf[0]}.${buf[1]}.${buf[2]}.${buf[3]}`;
}

/** Baca satu berkas pcap (linktype Ethernet/raw/SLL) dan kelompokkan per koneksi TCP. */
export function parsePcap(file: string, port: number): Conn[]
{
    const raw = fs.readFileSync(file);
    if (raw.length < 24) throw new Error('berkas terlalu kecil untuk pcap');

    const magic = raw.readUInt32LE(0);
    let endian: 'LE' | 'BE';
    if (magic === 0xa1b2c3d4 || magic === 0xa1b23c4d) endian = 'LE';
    else if (magic === 0xd4c3b2a1 || magic === 0x4d3cb2a1) endian = 'BE';
    else throw new Error('format pcap tak dikenal (butuh pcap klasik dari tcpdump/dumpcap)');

    const tsRes = (endian === 'LE' ? magic : raw.readUInt32BE(0)) === 0xa1b23c4d ? 1e9 : 1e6;
    const linktype = endian === 'LE' ? raw.readUInt32LE(20) : raw.readUInt32BE(20);

    const conns = new Map<string, Conn>();
    let off = 24;
    const u32 = (b: Buffer, o: number) => endian === 'LE' ? b.readUInt32LE(o) : b.readUInt32BE(o);
    const u16 = (b: Buffer, o: number) => endian === 'LE' ? b.readUInt16LE(o) : b.readUInt16BE(o);

    while (off + 16 <= raw.length)
    {
        const tsS = u32(raw, off);
        const tsSub = u32(raw, off + 4);
        const incl = u32(raw, off + 8);
        off += 16;
        if (off + incl > raw.length) break;
        const frame = raw.subarray(off, off + incl);
        off += incl;

        let l3: Buffer | undefined;
        let proto = -1;

        if (linktype === 1) // Ethernet
        {
            if (frame.length < 34 || frame.readUInt16BE(12) !== 0x0800) continue;
            l3 = frame.subarray(14);
        }
        else if (linktype === 101) { l3 = frame; } // raw IP
        else if (linktype === 113 || linktype === 276) // Linux cooked (v1/v2)
        {
            const hdr = linktype === 113 ? 16 : 20;
            if (frame.length < hdr + 20 || frame.readUInt16BE(hdr - (linktype === 276 ? 20 : 16) + (linktype === 276 ? 0 : 14)) !== 0x0800) { /* fallthrough */ }
            l3 = frame.subarray(hdr);
        }
        else throw new Error(`linktype ${linktype} belum didukung (pakai -i <iface>, bukan -i any)`);

        if (!l3 || l3.length < 20) continue;
        if ((l3[0] >> 4) !== 4) continue;
        const ihl = (l3[0] & 0x0f) * 4;
        proto = l3[9];
        if (proto !== 6) continue; // TCP saja
        const totalLen = l3.readUInt16BE(2);
        const srcIp = ipv4(l3.subarray(12, 16));
        const dstIp = ipv4(l3.subarray(16, 20));

        const tcp = l3.subarray(ihl);
        if (tcp.length < 20) continue;
        const sport = tcp.readUInt16BE(0);
        const dport = tcp.readUInt16BE(2);
        const seq = tcp.readUInt32BE(4);
        const syn = (tcp[13] & 0x02) !== 0;
        const dataOff = (tcp[12] >> 4) * 4;
        const payload = tcp.subarray(dataOff, Math.min(tcp.length, totalLen - ihl));
        // Segmen tanpa payload hanya berguna sebagai penanda batas koneksi
        // (SYN) — port klien dipakai ulang, jadi batas ini wajib dicatat.
        if (payload.length === 0 && !syn) continue;

        let direction: 'C2S' | 'S2C';
        if (dport === port) direction = 'C2S';
        else if (sport === port) direction = 'S2C';
        else continue;

        const key = `${srcIp}:${sport}-${dstIp}:${dport}`;
        let conn = conns.get(key);
        if (!conn)
        {
            conn = { id: conns.size + 1, dir: direction, ts: tsS + tsSub / tsRes, src: `${srcIp}:${sport}`, dst: `${dstIp}:${dport}`, segments: [] };
            conns.set(key, conn);
        }
        conn.segments.push({ ts: tsS + tsSub / tsRes, seq, syn, data: Buffer.from(payload) });
    }

    return [...conns.values()].sort((a, b) => a.ts - b.ts);
}

export type Reassembled = {
    conn: Conn;
    data: Buffer;
    /** stempel waktu untuk setiap awal segmen (offset -> ts), urut naik */
    marks: { off: number; ts: number }[];
    gaps: number;
    /** true kalau epoch ini dimulai oleh SYN (koneksi baru, bukan lanjutan) */
    fresh: boolean;
};

/**
 * Gabungkan segmen satu arah menjadi rentang byte.
 *
 * SYN dengan sequence baru memisahkan koneksi yang memakai ulang quadruple.
 * SYN retransmisi dengan sequence sama bukan koneksi baru. Segmen payload
 * yang datang tidak berurutan tetap bagian dari epoch yang sama.
 */
export function reassembleAll(conn: Conn): Reassembled[]
{
    const epochs: Reassembled[] = [];
    let current: Segment[] = [];

    for (const seg of conn.segments)
    {
        if (seg.syn && current.length > 0 && (!current[0].syn || current[0].seq !== seg.seq))
        {
            epochs.push(reassemble(conn, current, current[0].syn));
            current = [];
        }
        current.push(seg);
    }
    if (current.length > 0) epochs.push(reassemble(conn, current, current[0].syn));

    return epochs;
}

/**
 * Gabungkan dalam urutan sequence TCP, bukan urutan kedatangan capture.
 * Perbandingan signed terhadap satu anchor menangani rollover uint32 untuk
 * stream yang rentangnya < 2 GiB. SYN memakan satu nomor sequence.
 */
export function reassemble(conn: Conn, segments: Segment[], fresh: boolean): Reassembled
{
    const parts: Buffer[] = [];
    const marks: { off: number; ts: number }[] = [];
    const syn = segments.find(s => s.syn);
    const anchor = syn ? (syn.seq + 1) >>> 0 : segments[0]?.seq ?? 0;
    const ordered = segments.filter(s => s.data.length > 0).map(s => ({
        seg: s,
        rel: (((s.seq + Number(s.syn)) >>> 0) - anchor) | 0,
    })).sort((a, b) => a.rel - b.rel || a.seg.ts - b.seg.ts);
    let next = syn ? 0 : ordered[0]?.rel ?? 0;
    let gaps = 0;
    let total = 0;
    let readyAt = conn.ts;

    for (const item of ordered)
    {
        const seg = item.seg;
        let rel = item.rel;
        let data = seg.data;

        if (rel + data.length <= next) continue; // retransmisi penuh
        if (rel < next) { data = data.subarray(next - rel); rel = next; } // tumpang tindih
        if (rel > next) gaps++; // ada lubang di stream

        parts.push(data);
        // TCP belum dapat menyerahkan byte berikutnya sebelum celah akibat
        // reorder tertutup. Timestamp delivery tidak boleh berjalan mundur.
        readyAt = Math.max(readyAt, seg.ts);
        marks.push({ off: total, ts: readyAt });
        total += data.length;
        next = rel + data.length;
    }

    return { conn, data: Buffer.concat(parts), marks, gaps, fresh };
}

export function tsAt(r: Reassembled, off: number): number
{
    let ts = r.conn.ts;
    for (const m of r.marks) { if (m.off <= off) ts = m.ts; else break; }
    return ts - r.conn.ts;
}

// ------------------------------------------------------------------ decoding

export type Packet = { dir: 'C2S' | 'S2C'; off: number; wire: number; exact: boolean; index: number; logical: number; proto: number; body: Buffer };

function tryDecodeClient(buf: Buffer, off: number, baseIndex: number): { index: number; logical: number; proto: number; body: Buffer } | null
{
    if (buf.length - off < 6) return null;

    for (let ni = baseIndex; ni < baseIndex + 33; ni++)
    {
        const probe = Buffer.from(buf.subarray(off, off + 5));
        let headerOk: Buffer | undefined;
        try { headerOk = deobfuscateClientPacketHeader(probe, ni); } catch { continue; }
        if (!headerOk) continue;

        const masked = probe.readUInt32LE(1);
        const logical = (probe.readUInt16LE(0) & 0xFFF) - (masked >>> 29);
        if (logical < 6 || logical > 4095) continue;

        const slice = Buffer.from(buf.subarray(off, Math.min(buf.length, off + logical + 16)));
        try { deobfuscateClientPacketHeader(slice, ni); } catch { continue; }
        const dec = deobfuscateClientPacket(slice);
        if (!dec || dec.readUInt16LE(0) !== logical) continue;

        return { index: ni, logical, proto: dec.readUInt16LE(2), body: dec.subarray(0, logical) };
    }

    return null;
}

/**
 * Decode arah klien.
 *
 * Klien menulis satu paket per segmen TCP, jadi kalau sebuah paket gagal
 * di-decode kita langsung lompat ke awal segmen berikutnya (bukan geser satu
 * byte): satu byte hilang di capture atau satu paket terpecah tidak boleh
 * membunuh sisa stream. Batas segmen datang dari `r.marks`.
 */
export function decodeClientStream(r: Reassembled): { packets: Packet[]; skipped: number }
{
    const out: Packet[] = [];
    const buf = r.data;
    const boundaries = [...new Set(r.marks.map(m => m.off).filter(o => o > 0))].sort((a, b) => a - b);
    let off = 0;
    let index = 0;
    let skipped = 0;

    const nextBoundary = (from: number) => boundaries.find(b => b > from);

    /* Capture bisa dimulai di tengah sesi: indeks frame klien (0..511, dipakai
       header obfuscation) tidak lagi 0, sehingga tryDecodeClient dari indeks 0
       gagal dan seluruh stream C2S dibuang. Cari (offset, indeks) awal sekali
       di depan, lalu jalan seperti biasa. */
    if (!tryDecodeClient(buf, 0, 0))
    {
        const starts = [0, ...boundaries.filter(b => b <= 600)];
        let found = false;
        for (const startOff of starts)
        {
            for (let ni = 0; ni < 512 && !found; ni += 32)
            {
                const head = tryDecodeClient(buf, startOff, ni);
                if (!head) continue;
                off = startOff;
                index = head.index;
                skipped = startOff;
                found = true;
            }
            if (found) break;
        }
        if (!found) return { packets: [], skipped: buf.length };
    }

    while (buf.length - off >= 6)
    {
        if (skipped > 8000) break;

        const head = tryDecodeClient(buf, off, index);
        if (!head)
        {
            // lompat ke awal segmen berikutnya; kalau tidak ada, geser 1 byte
            const b = nextBoundary(off);
            const target = b !== undefined && b - off <= 600 ? b : off + 1;
            skipped += target - off;
            off = target;
            continue;
        }

        // Panjang wire tidak selalu sama dengan panjang logis (+0/+3/+5):
        // cari offset terkecil di mana paket berikutnya ikut tervalidasi.
        let nextOff = -1;
        let nextIndex = 0;
        const limit = Math.min(buf.length - 6, off + head.logical + 16);
        outer:
        for (let w = off + 6; w <= limit; w++)
        {
            for (let ni = head.index + 1; ni < head.index + 33; ni++)
            {
                const cand = tryDecodeClient(buf, w, ni);
                if (cand) { nextOff = w; nextIndex = cand.index; break outer; }
            }
        }

        const wire = nextOff > 0 ? nextOff - off : head.logical;

        // Paket terkonfirmasi (ada paket berikutnya): cukup panjang wire wajar.
        // Paket tanpa konfirmasi hanya diterima kalau protokolnya dikenal.
        const sane = nextOff > 0
            ? wire <= head.logical + 8
            : KNOWN_PROTOCOLS.has(head.proto);
        if (sane)
            out.push({ dir: 'C2S', off, wire, exact: nextOff > 0, index: head.index, logical: head.logical, proto: head.proto, body: head.body });

        if (nextOff > 0)
        {
            off = nextOff;
            index = nextIndex;
            continue;
        }

        // Tidak ada paket berikutnya: paket ini paket terakhir yang terbaca —
        // kalau tidak masuk akal, lompat ke awal segmen berikutnya.
        if (!sane)
        {
            const b = nextBoundary(off);
            if (b === undefined) break;
            skipped += b - off;
            off = b;
            continue;
        }

        const after = off + wire;
        const b = nextBoundary(after - 1);
        if (b === undefined) break;
        skipped += b - after;
        off = b;
        index = head.index + 2;
    }

    return { packets: out, skipped };
}

export function decodeServerStream(r: Reassembled, candidates: Candidate[]): { packets: Packet[]; skipped: number; nextKey: number | null }
{
    const out: Packet[] = [];
    const buf = r.data;
    const boundaries = [...new Set(r.marks.map(m => m.off).filter(o => o > 0))].sort((a, b) => a - b);
    let off = 0;
    let skipped = 0;
    let nextKey: number | null = null;

    const nextBoundary = (from: number) => boundaries.find(b => b > from);

    while (buf.length - off >= 6)
    {
        if (skipped > 8000) break;

        const pkt = decodeServerPacket(buf, off, candidates);
        if (!pkt)
        {
            // geser satu byte: lebih halus daripada melompat ke batas segmen
            // (batas segmen tetap dipakai sebagai kandidat panjang wire di bawah)
            skipped++;
            off++;
            continue;
        }

        if (pkt.proto <= 0 || pkt.proto > 0x200) { skipped++; off++; continue; }

        // Panjang wire: kandidat terdekat yang ikut ter-decode, termasuk awal
        // segmen berikutnya (server kadang menulis paket per segmen).
        let wire = pkt.size;
        const candidatesNext = [off + pkt.size, off + pkt.size + 3, off + pkt.size + 5, nextBoundary(off + pkt.size - 1) ?? -1];
        for (const cand of candidatesNext)
        {
            if (cand <= off || cand + 6 > buf.length) continue;
            if (decodeServerPacket(buf, cand, candidates)) { wire = cand - off; break; }
        }

        out.push({ dir: 'S2C', off, wire, exact: true, index: out.length, logical: pkt.size, proto: pkt.proto, body: pkt.body });

        // 0x0f = connect-to-game: port, IP, lalu kunci sesi koneksi berikutnya.
        if (pkt.proto === 0x0f && pkt.size >= 10) nextKey = pkt.body.readUInt32LE(6) >>> 0;

        off += wire;
    }

    return { packets: out, skipped, nextKey };
}
