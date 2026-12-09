import fs from 'fs';
import path from 'path';
import HevaClient from '../network/hevaClient';
import HevaProtocolWriter from '../network/hevaProtocolWriter';

type BurstPacket = { t: string; proto: number; body: string };

/**
 * Burst = urutan paket yang direkam dari server rekaman dan diputar ulang oleh
 * lab. Semua berkas di src/res/*.json memakai format yang sama:
 *   [{ "t": "S", "proto": number, "body": "<hex>" }]
 *
 * Cara membuat/memperbarui berkasnya dari capture bersih:
 *   tools/burst-extract.ts captures/<capture>.pcap --after 0x50 --gap 3 \
 *       --out src/res/townTransition.json
 */
const cache = new Map<string, BurstPacket[]>();

function loadBurst(file: string): BurstPacket[] | null
{
    const full = path.join(__dirname, '../res', file);
    if (!fs.existsSync(full)) return null;

    let packets = cache.get(full);
    if (!packets)
    {
        packets = JSON.parse(fs.readFileSync(full, 'utf8')) as BurstPacket[];
        cache.set(full, packets);
    }

    return packets;
}

/**
 * Ganti nama pemain di ekor body paket 0x15 (spawn): bidang terakhir paket itu
 * adalah string ber-NUL. Dipakai karena burst direkam memakai nama karakter
 * lain (mis. "Dudu").
 */
function patchTrailingName(body: Buffer, name: string): Buffer
{
    let end = body.length - 1;
    while (end >= 0 && body[end] === 0) end--;
    if (end < 0) return body;

    let start = end;
    while (start >= 0 && body[start] >= 0x20 && body[start] <= 0x7e) start--;
    start++;

    if (end - start + 1 > 32) return body; // bukan nama, jangan diubah
    return Buffer.concat([body.subarray(0, start), Buffer.from(name, 'utf8'), body.subarray(end + 1)]);
}

function sendBurst(client: HevaClient, packets: BurstPacket[], name?: string): number
{
    for (const p of packets)
    {
        let body = Buffer.from(p.body, 'hex');
        if (name !== undefined && p.proto === 0x15)
            body = patchTrailingName(body, name);

        const writer = new HevaProtocolWriter(p.proto);
        writer.writeBytes(Array.from(body));
        client.sendPacket(writer);
    }

    return packets.length;
}

/**
 * Masuk tutorial sebagai satu snapshot konsisten: spawn 0x15 diikuti paket
 * inisialisasi dari koneksi live yang sama. Tidak menafsirkan posisi packed
 * sebagai tiga uint16 dan tidak mengisi stat/equipment dengan byte dummy.
 * Ini masih replay (id/stat template), bukan state karakter persisten.
 */
export function playTutorialEntry(client: HevaClient, name: string)
{
    const packets = loadBurst('tutorialEntryOrdered.json');
    if (!packets || packets[0]?.proto !== 0x15)
        throw new Error('tutorialEntryOrdered.json harus diawali paket spawn 0x15');

    console.log(`Played recorded tutorial entry for ${name}: ${sendBurst(client, packets, name)} packets (live map 36)`);
}

/**
 * Burst tutorial: 298 paket hasil distilasi capture live (0x16/0x23/0x51
 * bundle, 0x3f spawn objek, 0x42 sync, 0x6c trigger "Z36_Event031", detak).
 * Tanpa burst ini klien berhenti di keadaan pra-dunia: dunia ter-render, nama
 * tampil, tapi input gerak tidak jalan.
 */
export function playTutorialBurst(client: HevaClient)
{
    const packets = loadBurst('tutorialBurst.json');
    if (!packets) { console.warn('playTutorialBurst: tutorialBurst.json tidak ada'); return; }
    console.log(`Played tutorial burst: ${sendBurst(client, packets)} packets`);
}

/**
 * Transisi ke town, dipicu client 0x50 body 0302 (tombol SKIP).
 *
 * Cara utama memakai townTransitionOrdered.json, dibaca ulang dalam urutan
 * sequence TCP dari socket game capture 16 Okt 2026 (232 paket). townTransition.json
 * yang lama dipertahankan sebagai pembanding. Kalau keduanya tidak ada, dipakai cara lama
 * (0xe1 x3 + townSpawn + townBurst) supaya perilaku lama tetap bisa dibandingkan.
 */
export function playTownBurst(client: HevaClient, name: string)
{
    const transition = loadBurst('townTransitionOrdered.json') ?? loadBurst('townTransition.json');
    if (transition)
    {
        console.log(`Played town transition burst for ${name}: ${sendBurst(client, transition, name)} packets`);
        return;
    }

    console.warn('playTownBurst: townTransition.json tidak ada — memakai cara lama');

    for (const body of ['0600', '0900', '0900'])
    {
        const e1 = new HevaProtocolWriter(0xe1);
        e1.writeBytes(Array.from(Buffer.from(body, 'hex')));
        client.sendPacket(e1);
    }

    // townSpawn.json berbentuk objek { body: "<hex>" } (rekaman satu paket).
    const spawnPath = path.join(__dirname, '../res/townSpawn.json');
    if (fs.existsSync(spawnPath))
    {
        const raw = JSON.parse(fs.readFileSync(spawnPath, 'utf8')) as { body: string } | BurstPacket[];
        const hex = Array.isArray(raw) ? raw[0]?.body : raw.body;
        if (hex)
        {
            const body = patchTrailingName(Buffer.from(hex, 'hex'), name);
            const writer = new HevaProtocolWriter(0x15);
            writer.writeBytes(Array.from(body));
            client.sendPacket(writer);
        }
    }

    const town = loadBurst('townBurst.json');
    console.log(`Played town burst for ${name}: ${town ? sendBurst(client, town) : 0} packets`);
}
