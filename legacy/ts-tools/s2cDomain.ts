/**
 * Ringkasan domain untuk frame S2C/C2S (capture referensi, sesi
 * summon/possession).
 *
 * Modul ini menafsirkan body yang SUDAH tervalidasi oleh `tools/s2cDecode.ts`
 * — bukan codec baru dan tidak mengubah apa pun di sana. Layout diukur dari
 * capture referensi (offset dan nilai dikomentari per field); field yang
 * belum bisa dipastikan semantiknya sengaja dibiarkan mentah (`fieldN`,
 * `tail_hex`) alih-alih ditebak.
 *
 * Siklus possession/companion yang teramati per aplikasi stance (urut wire):
 *   0x004f (pre-effect, memuat skill id) → 0x0042 (status companion SUM_*) →
 *   0x0033 (bark speaker) → 0x0067 (echo unit) → 0x0065 (status application) →
 *   0x0062 (echo skill milik stance) → 0x0065/0x005c/0x0045 siklus berikutnya.
 * Unit `0x0046` = satu karakter, `0x0018` = karakter lain,
 * `0x000c` = anggota ketiga.
 */
import fs from 'node:fs';
import path from 'node:path';

export type DomainSummary = Record<string, unknown>;
export type SummonSkillEntry = { skill: string; level: number | null; name_en: string | null };

let summonSkills: Map<number, SummonSkillEntry> | null | undefined;

/** Peta wire skill id ke entri katalog summon/possession lokal (lazy, memoized). Katalognya data lokal di luar repo; absen berarti nama skill possession tidak diisi. */
export function loadSummonSkills(): Map<number, SummonSkillEntry> | null
{
    if (summonSkills !== undefined) return summonSkills;
    try
    {
        const file = path.join(__dirname, '..', '..', 'qeon', 'work', 'pembanding-catalog', 'summon-skills.json');
        const raw = JSON.parse(fs.readFileSync(file, 'utf8')) as { skills?: Record<string, SummonSkillEntry> };
        if (!raw.skills) { summonSkills = null; return null; }
        summonSkills = new Map(Object.entries(raw.skills).map(([id, entry]) => [Number(id), entry]));
    }
    catch { summonSkills = null; }
    return summonSkills;
}

const u16 = (b: Buffer, off: number) => b.readUInt16LE(off);
const u32 = (b: Buffer, off: number) => b.readUInt32LE(off) >>> 0;
const hex = (b: Buffer, off: number, len: number) => b.subarray(off, off + len).toString('hex');

/** Wire id → nama singkat (mis. "Possessed_Death_Knight_I"); null bila tak ada. */
function skillName(id: number): string | null
{
    const entry = loadSummonSkills()?.get(id);
    if (!entry?.name_en) return null;
    return entry.name_en.replace(/\s+/g, '_');
}

/** Teks ASCII yang bisa dicetak; sebagian teks mentah dibiarkan lolos apa adanya. */
function printable(buf: Buffer): string
{
    let out = '';
    for (const byte of buf) out += (byte >= 0x20 && byte < 0x7f) ? String.fromCharCode(byte) : ' ';
    return out.trim();
}

function asciiRuns(buf: Buffer, minLen = 4): string[]
{
    const runs: string[] = [];
    let start = -1;
    for (let i = 0; i <= buf.length; i++)
    {
        const ok = i < buf.length && buf[i] >= 0x20 && buf[i] < 0x7f;
        if (ok && start < 0) start = i;
        if (!ok && start >= 0)
        {
            if (i - start >= minLen) runs.push(printable(buf.subarray(start, i)));
            start = -1;
        }
    }
    return runs;
}

/** { skill_id } atau { skill_id, skill } bila katalog mengenali id-nya. */
function skillFields(id: number): DomainSummary
{
    const name = skillName(id);
    return name ? { skill_id: id, skill: name } : { skill_id: id };
}

/** Ringkasan body frame S2C yang sudah tervalidasi; null bila proto tak dikenal. */
export function summarizeS2C(proto: number, body: Buffer): DomainSummary | null
{
    switch (proto)
    {
        case 0x0062: // skill echo: skill u16 | unit u16 | flag u8 (5 B pada semua sampel)
            if (body.length < 5) return { kind: 'skill_echo_short', bytes: body.length };
            return { kind: 'skill_echo', ...skillFields(u16(body, 0)), unit: u16(body, 2), flag: body[4] };

        case 0x0063: // echo dengan ekor lebih panjang (dipakai cast type 7/8)
            if (body.length < 5) return { kind: 'skill_echo_short', bytes: body.length };
            return { kind: 'skill_echo', ...skillFields(u16(body, 0)), unit: u16(body, 2), flag: body[4], tail_hex: hex(body, 5, body.length - 5) };

        case 0x0065: // status application: victim | attacker | skill | 0x0f | m1 | m2 | m3 | m4 (15 B)
            // offset tidak selaras u16 penuh: byte 6 konstan 0x0f, sisanya u16 LE @7/@9/@11/@13
            // (diukur dari 4 sampel capture: flag6 0f, m1 100/55/155/0, m2 155/50/301/0, m3 8/61/173/0)
            if (body.length < 15) return { kind: 'status_application_short', bytes: body.length };
            return { kind: 'status_application', victim: u16(body, 0), attacker: u16(body, 2), ...skillFields(u16(body, 4)), flag6: body[6], m1: u16(body, 7), m2: u16(body, 9), m3: u16(body, 11), m4: u16(body, 13) };

        case 0x0067: // echo unit saja (2 B)
            if (body.length !== 2) return { kind: 'unit_echo_short', bytes: body.length };
            return { kind: 'unit_echo', unit: u16(body, 0) };

        case 0x0042: // status companion SUM_*: prefix | entity(8) | konstanta | hp | entity lagi | state | unit
            if (body.length >= 55)
            {
                return {
                    kind: 'companion_status',
                    prefix: u16(body, 0),
                    entity: hex(body, 2, 8),
                    const12_hex: hex(body, 10, 5), // "0000dc0000" pada semua sampel
                    hp_ref: u16(body, 15),
                    hp_copy: u16(body, 19),
                    marker: body[23], // 0x4b pada semua sampel
                    entity2: hex(body, 41, 8),
                    state: u32(body, 49),
                    unit: u16(body, 53),
                };
            }
            return { kind: 'companion_status_short', bytes: body.length };

        case 0x004f: // pre-effect: unit | 6 B variatif | konstanta 0x0080 @8 | skill id @10 | ekor mentah
            if (body.length >= 12)
                return { kind: 'pre_effect', unit: u16(body, 0), field2_7_hex: hex(body, 2, 6), const8: u16(body, 8), ...skillFields(u16(body, 10)), tail_hex: hex(body, 12, body.length - 12) };
            return { kind: 'pre_effect_short', bytes: body.length };

        case 0x0033: // chat/bark
        {
            if (body.length >= 2 && body[0] === 0x8a)
            {
                const nul1 = body.indexOf(0x00, 1);
                if (nul1 > 1)
                {
                    const nul2 = body.indexOf(0x00, nul1 + 1);
                    const text = printable(body.subarray(1, nul1));
                    const speaker = printable(body.subarray(nul1 + 1, nul2 === -1 ? body.length : nul2));
                    if (text) return { kind: 'bark', speaker: speaker || null, text };
                }
                return { kind: 'bark', text: printable(body) };
            }
            if (body.length >= 4 && body[0] === 0x00 && body[2] === 0x00) // marker 00 | unit u8 | marker 00
            {
                const text = printable(body.subarray(3));
                if (text) return { kind: 'chat', unit: body[1], text };
            }
            const runs = asciiRuns(body, 3);
            const firstRun = runs[0];
            // "<teks>\0<biner panjang>": nama + data biner (mis. whisper BXDollar
            // di capture 192122 t=116.132). Bukan chat biasa — jangan diratakan.
            if (firstRun && body.indexOf(0x00) === firstRun.length)
            {
                const tail = body.subarray(firstRun.length + 1);
                if (tail.length >= 8 && asciiRuns(tail, 4).length === 0)
                    return { kind: 'named_binary', name: firstRun, tail_hex: hex(tail, 0, tail.length) };
            }
            if (firstRun) return { kind: 'chat', text: firstRun };
            return { kind: 'chat', text_hex: hex(body, 0, Math.min(body.length, 16)) };
        }

        case 0x0051: return { kind: 'wallet' }; // 34 B pada capture — layout belum dipetakan; lihat capture 20261114-192122 t=42.380/102.604
        case 0x0056: return body.length >= 2 ? { kind: 'unit_frame', unit: u16(body, 0), tail_hex: hex(body, 2, body.length - 2) } : { kind: 'unit_frame', bytes: body.length };
        case 0x0069: return body.length >= 3 ? { kind: 'unit_value', unit: u16(body, 0), value: body[2] } : { kind: 'unit_value', bytes: body.length };
        case 0x00e1: return { kind: 'keepalive' };

        default: return null;
    }
}

/** C2S: hanya chat 0x0033 yang dikenali (teks ASCII); sisanya null. */
export function summarizeC2S(proto: number, body: Buffer): DomainSummary | null
{
    if (proto !== 0x0033) return null;
    const runs = asciiRuns(body, 4);
    if (runs.length === 0) return null;
    return { kind: 'chat', text: runs[0] };
}

/** Compact satu-token `key=value;...` — dipakai sebagai suffix ` note=` pada baris decode. */
export function noteLine(summary: DomainSummary | null): string | null
{
    if (!summary) return null;
    const parts: string[] = [];
    for (const [key, value] of Object.entries(summary))
    {
        if (key === 'kind') { parts.push(String(value)); continue; }
        const text = typeof value === 'object' && value !== null ? JSON.stringify(value) : String(value);
        if (text.length > 96) continue; // jangan biarkan satu field membanjiri baris
        parts.push(`${key}=${text.replace(/\s+/g, '_')}`);
    }
    return parts.join(';');
}
