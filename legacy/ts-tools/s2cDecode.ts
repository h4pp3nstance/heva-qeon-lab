/**
 * Decoder arah server->client (S->C) untuk capture Heva pembanding.
 *
 * Latar: `deobfuscateServerPacket` di src/network/packetDebug.ts bukan invers
 * dari `obfuscateServerPacket` (bukti di docs/research/heva-s2c-decode-notes.md).
 * Modul ini membangun inversnya.
 *
 * Cara kerja:
 *   1. Header 5 byte di wire adalah fungsi dari (size, proto) untuk setiap
 *      pasangan (randomBits, randomShifted) milik encoder. Untuk tiap kandidat
 *      (bits, shift) kita siapkan konstanta + basis 22 bit input.
 *   2. Peta itu affine KECUALI interaksi antar beberapa bit input (umumnya bit
 *      ukuran 1,2,3). Interaksi dideteksi per kandidat, lalu bit-bit itu
 *      dienumerasi; sisanya dibaca langsung dari bit output yang hanya
 *      dipengaruhi satu input.
 *   3. Setiap calon jawaban diverifikasi ulang dengan menjalankan model encoder
 *      (predictHeader) dan rolling-XOR checksum byte 5. Verifikasi ini yang
 *      membuat hasilnya pasti: model yang salah hanya menyebabkan "tidak
 *      ketemu", bukan hasil keliru.
 *
 * Tidak ada kripto yang diduplikasi: tabel diambil dari modul codec murni
 * qeon/tools/wire_tables.cjs (tabel statis hasil codec_tables_dump.cjs,
 * Fase 2). GameBoard tetap dipakai untuk kunci sesi non-default.
 */
import GameBoard from '../ts-server/controllers/obfuscation/GameBoard';

// Static codec tables (pure Node module; no legacy boot, Fase 2c).
const codecTables = require('../../server/hevalab/common/wire_tables.cjs');
const STATIC_CRC_TABLE: number[] = Array.from(codecTables.tables.crc);

export type Candidate = {
    bits: number;
    shift: number;
    hv: number;
    constWord: number;
    constByte: number;
    /** cov[p] = indeks input (0..11 delta size, 12..21 proto) yang mengenai bit output p */
    cov: number[][];
    /** bit output yang tidak dipengaruhi input: pemeriksa cepat */
    checkBits: number[];
};

export type ServerPacket = {
    size: number;
    proto: number;
    bits: number;
    shift: number;
    body: Buffer;
};

/**
 * Tabel aktif. Body/header di-XOR dengan tabel yang diturunkan dari kunci sesi
 * (GameBoard) — kunci itu dikirim server di paket 0x0f — sementara rolling-XOR
 * memakai crcTable tetap dari src/res/table2.txt.
 */
/** Kolam tabel lookup statis (16 baris × 8192 byte) untuk kunci default. */
const STATIC_LOOKUP_TABLES: number[][] =
    Array.from({ length: 16 }, (_, row) =>
        Array.from(codecTables.tables.lookup.subarray(row * 8192, (row + 1) * 8192)));

let activeTables: number[][] = [];
let activeCrc: number[] = [];
let activeSeed: number | null = null;
let candidateCache = new Map<number, Candidate[]>();

function tables(): number[][] { return activeTables.length ? activeTables : (activeTables = STATIC_LOOKUP_TABLES); }
function crc(): number[] { return activeCrc.length ? activeCrc : (activeCrc = STATIC_CRC_TABLE); }

/**
 * Pakai tabel untuk kunci sesi tertentu (null = tabel default server lab).
 * Kandidat dibangun ulang per kunci dan di-cache.
 */
export function useSeed(seed: number | null): Candidate[]
{
    const key = seed === null ? 0xabcdef12 : seed;
    if (activeSeed === key && candidateCache.has(key)) return candidateCache.get(key)!;

    if (seed === null)
    {
        activeTables = STATIC_LOOKUP_TABLES;
    }
    else
    {
        const gb = new GameBoard();
        gb.initializeGameBoard(seed);
        activeTables = gb.getRows();
    }
    activeCrc = STATIC_CRC_TABLE;
    activeSeed = key;

    if (!candidateCache.has(key)) candidateCache.set(key, buildCandidates().candidates);
    return candidateCache.get(key)!;
}

const BASE_SIZE = 6; // paket terkecil = header saja
const MAX_SIZE = 4095; // batas field ukuran 12 bit
const MAX_PROTO = 1023; // batas field proto 10 bit

function bitOf(word: number, byte: number, p: number): number
{
    return p < 32 ? (word >>> p) & 1 : (byte >>> (p - 32)) & 1;
}

function headerValueOf(bits: number, shift: number): number
{
    return (((((shift + bits) & 0xf) << 29) >>> 0) | ((((shift & 0xf) << 11) | (bits & 0x7ff)) << 14)) >>> 0;
}

/**
 * Prediksi 5 byte header wire untuk (bits, shift, size, proto).
 * Salinan setia obfuscateServerPacket (bagian header) dan sudah diverifikasi
 * byte-identik dengan encoder nyata lewat tools/decode-pcap.ts --calibrate.
 */
export function predictHeader(bits: number, shift: number, size: number, proto: number): { word: number; byte: number }
{
    const rows = tables();
    const hv = headerValueOf(bits, shift);

    const th = ((((hv << 8) >>> 0) & 0xFFC00000) | (size & 0xFFF) | ((proto & 0x3FF) << 12)) >>> 0;

    const byte4 = (((th & 7) << 2) | ((hv >>> 27) & 3)) & 0xff;
    const midTerm = ((th & 0x38) | (((th & 0x3C0000) | ((hv >>> 7) & 0x1C00000)) >>> 9)) >>> 3;
    const innerA = ((th & 0x7000) | (((th & 0xFFFFFE00) << 8) >>> 0)) >>> 0;
    const innerB = (32 * innerA) >>> 0;
    const innerC = ((th & 0x1C0) | innerB) >>> 0;
    const innerD = (8 * innerC) >>> 0;
    const innerE = ((th & 0x38000) | innerD) >>> 0;
    const innerF = (4 * innerE) >>> 0;
    const bigTerm = (4 * ((hv & 0x6000000) | innerF)) >>> 0;

    const plainWord = ((size & 0xffff) | ((proto & 0xffff) << 16)) >>> 0;
    let word = (((plainWord & 0xC70038) | midTerm | bigTerm)) >>> 0;
    let byte = byte4;

    const col = bits << 2;
    const hdrXor = ((rows[0][col] | (rows[1][col] << 8) | (rows[2][col] << 16) | (rows[3][col] << 24))) >>> 0;
    word = (word ^ hdrXor) >>> 0;
    byte = (byte ^ rows[4][col]) & 0xff;

    byte = ((byte & 0x1F) | ((hv >>> 17) << 5)) & 0xff;
    const tail = ((hv & 0x1800000) | ((((0x700000 & hv) | ((hv >>> 7) & 0x380)) >>> 3) >>> 1)) >>> 0;
    word = (((word & 0xFF38FFC7) | tail)) >>> 0;

    return { word, byte };
}

function pack(h: { word: number; byte: number }): bigint
{
    return (BigInt(h.word >>> 0) | (BigInt(h.byte) << 32n));
}

function hamming32(a: number, b: number): number
{
    let x = (a ^ b) >>> 0;
    let c = 0;
    while (x) { c += x & 1; x >>>= 1; }
    return c;
}

/** Jarak bit antara header wire dan prediksi model untuk (delta, proto). */
function headerDistance(cand: Candidate, word: number, byte: number, delta: number, proto: number): number
{
    const h = predictHeader(cand.bits, cand.shift, BASE_SIZE + delta, proto);
    return hamming32(h.word, word) + hamming32(h.byte, byte);
}

/** Nilai input (delta, proto) untuk bit tunggal k = 1. */
function inputUnit(k: number): { delta: number; proto: number }
{
    return k < 12 ? { delta: 1 << k, proto: 0 } : { delta: 0, proto: 1 << (k - 12) };
}

/** Rantai checksum encoder sampai sebelum body. */
function checksumSeed(hv: number, size: number, proto: number): number
{
    const crcTableLocal = crc();
    const th = ((((hv << 8) >>> 0) & 0xFFC00000) | (size & 0xFFF) | ((proto & 0x3FF) << 12)) >>> 0;
    const tb = [th & 0xff, (th >>> 8) & 0xff, (th >>> 16) & 0xff, (th >>> 24) & 0xff, (hv >>> 24) & 0xff];

    let rolling = 0;
    for (let i = 0; i < 5; i++) rolling = crcTableLocal[rolling ^ tb[i]];
    return rolling;
}

/** Bangun 8192 kandidat (512 bits x 16 shift) beserta konstanta/basisnya. */
export function buildCandidates(): { candidates: Candidate[]; checkBitsTotal: number }
{
    const candidates: Candidate[] = [];
    let checkBitsTotal = 0;

    for (let bits = 0; bits < 512; bits++)
    {
        for (let shift = 0; shift < 16; shift++)
        {
            const hv = headerValueOf(bits, shift);
            const c0 = predictHeader(bits, shift, BASE_SIZE, 0);

            const basisWord: number[] = [];
            const basisByte: number[] = [];
            for (let k = 0; k < 22; k++)
            {
                const v = inputUnit(k);
                const h = predictHeader(bits, shift, BASE_SIZE + v.delta, v.proto);
                basisWord.push((h.word ^ c0.word) >>> 0);
                basisByte.push(h.byte ^ c0.byte);
            }

            const cov: number[][] = Array.from({ length: 40 }, () => []);
            for (let k = 0; k < 22; k++)
                for (let p = 0; p < 40; p++)
                    if (bitOf(basisWord[k], basisByte[k], p)) cov[p].push(k);

            const checkBits: number[] = [];
            for (let p = 0; p < 40; p++) if (cov[p].length === 0) checkBits.push(p);

            candidates.push({ bits, shift, hv, constWord: c0.word, constByte: c0.byte, cov, checkBits });
            checkBitsTotal += checkBits.length;
        }
    }

    return { candidates, checkBitsTotal };
}

/**
 * Semua (size, proto) yang mereproduksi header wire untuk satu kandidat.
 *
 * Dimensi ukuran dicari lengkap (0..batas data), karena di situlah peta
 * header tidak affine (OR bertumpuk antar bit ukuran). Untuk setiap ukuran,
 * bit proto dibaca dari bit output yang hanya dipengaruhi satu input, sisanya
 * dicoba, lalu semuanya diverifikasi dengan model encoder.
 */
function solveCandidate(cand: Candidate, wire: Buffer, off: number): { size: number; proto: number }[]
{
    const word = wire.readUInt32LE(off);
    const byte = wire[off + 4];

    for (const p of cand.checkBits)
        if (bitOf(word, byte, p) !== bitOf(cand.constWord, cand.constByte, p)) return [];

    const out: { size: number; proto: number }[] = [];
    const maxDelta = Math.min(MAX_SIZE - BASE_SIZE, wire.length - off - 6);

    for (let delta = 0; delta <= maxDelta; delta++)
    {
        const size = BASE_SIZE + delta;
        const c0 = predictHeader(cand.bits, cand.shift, size, 0);
        const constBase = pack(c0);

        // basis 10 bit proto untuk ukuran ini
        const basis: bigint[] = [];
        for (let j = 0; j < 10; j++)
            basis.push(pack(predictHeader(cand.bits, cand.shift, size, 1 << j)) ^ constBase);

        // bit output yang hanya membawa satu bit proto -> baca langsung
        const cover: number[][] = Array.from({ length: 40 }, () => []);
        for (let j = 0; j < 10; j++)
        {
            if (basis[j] === 0n) continue;
            for (let p = 0; p < 40; p++) if ((basis[j] >> BigInt(p)) & 1n) cover[p].push(j);
        }

        let proto = 0;
        const pending: number[] = [];
        for (let p = 0; p < 40; p++)
        {
            if (cover[p].length !== 1) continue;
            const j = cover[p][0];
            if (bitOf(word ^ c0.word, byte ^ c0.byte, p)) proto |= 1 << j;
        }
        for (let j = 0; j < 10; j++)
        {
            if (basis[j] === 0n) continue;
            if (!cover.some(list => list.length === 1 && list[0] === j)) pending.push(j);
        }

        let foundForSize = false;
        const tries = 1 << pending.length;
        for (let m = 0; m < tries; m++)
        {
            let pr = proto;
            for (let idx = 0; idx < pending.length; idx++)
                if ((m >>> idx) & 1) pr |= 1 << pending[idx];

            if (pr > MAX_PROTO) continue;
            const pred = predictHeader(cand.bits, cand.shift, size, pr);
            if (pred.word === word && pred.byte === byte) { out.push({ size, proto: pr }); foundForSize = true; }
        }

        // Cadangan: pendakian bukit atas bit proto dari perkiraan tadi
        if (!foundForSize)
        {
            let pr = proto;
            let cur = headerDistance(cand, word, byte, delta, pr);
            for (let pass = 0; pass < 2 && cur > 0; pass++)
            {
                let improved = false;
                for (let j = 0; j < 10; j++)
                {
                    const p2 = pr ^ (1 << j);
                    if (p2 > MAX_PROTO) continue;
                    const nd = headerDistance(cand, word, byte, delta, p2);
                    if (nd < cur) { pr = p2; cur = nd; improved = true; }
                }
                if (!improved) break;
            }
            if (cur === 0) out.push({ size, proto: pr });
        }
    }

    return out;
}

/** Decode satu paket S->C pada posisi off; checksum + body jadi penyaring akhir. */
export function decodeServerPacket(wire: Buffer, off: number, candidates: Candidate[]): ServerPacket | null
{
    if (off + 6 > wire.length) return null;

    const rows = tables();
    const crcTableLocal = crc();

    for (const cand of candidates)
    {
        for (const solved of solveCandidate(cand, wire, off))
        {
            const { size, proto } = solved;
            if (off + size > wire.length) continue;

            const body = Buffer.alloc(size - 6);
            let rolling = checksumSeed(cand.hv, size, proto);
            for (let cb = 6; cb < size; cb++)
            {
                const plain = wire[off + cb] ^ rows[(cb + cand.shift) & 0xf][((cb + cand.bits) & 0x7ff) << 2];
                body[cb - 6] = plain;
                rolling = crcTableLocal[rolling ^ plain];
            }

            if (rolling !== wire[off + 5]) continue;

            return { size, proto, bits: cand.bits, shift: cand.shift, body };
        }
    }

    return null;
}

/** Verifikasi penuh: encode ulang paket ini dan bandingkan byte-per-byte. */
export function reencodeMatches(wire: Buffer, off: number, pkt: ServerPacket): boolean
{
    const rows = tables();
    const crcTableLocal = crc();

    const pred = predictHeader(pkt.bits, pkt.shift, pkt.size, pkt.proto);
    if (pred.word !== wire.readUInt32LE(off) || pred.byte !== wire[off + 4]) return false;

    let rolling = checksumSeed(headerValueOf(pkt.bits, pkt.shift), pkt.size, pkt.proto);
    for (let cb = 6; cb < pkt.size; cb++)
    {
        const plain = pkt.body[cb - 6];
        rolling = crcTableLocal[rolling ^ plain];
        const enc = plain ^ rows[(cb + pkt.shift) & 0xf][((cb + pkt.bits) & 0x7ff) << 2];
        if (enc !== wire[off + cb]) return false;
    }

    return rolling === wire[off + 5];
}
