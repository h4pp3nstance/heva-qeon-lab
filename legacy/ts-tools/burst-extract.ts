/**
 * Bentuk ulang burst JSON dari capture live.
 *
 * Dipakai untuk S1 (docs/CHANGELOG.md): rekam capture bersih, lalu hasilkan
 * urutan paket yang dikirim server setelah sebuah pemicu (mis. SKIP tutorial
 * = klien kirim 0x50 body ...0302) ke berkas yang sama formatnya dengan
 * src/res/*Burst.json — `[{ "t": "S", "proto": N, "body": "<hex>" }]`.
 *
 * Pemakaian:
 *   npx ts-node -r tsconfig-paths/register --transpile-only tools/burst-extract.ts \
 *       captures/sesi referensi-<stamp>.pcap --after 0x50 --dir S2C \
 *       --gap 3 --limit 400 --out src/res/townTransition.json
 *
 * Opsi:
 *   --after <hex>   protokol dari arah --after-dir (default C2S) yang jadi pemicu
 *   --after-dir     arah pemicu (default C2S)
 *   --after-body    body pemicu persis (hex tanpa header, mis. 0302)
 *   --before        berhenti sebelum protokol ini (default arah C2S)
 *   --before-dir    arah batas akhir (default C2S)
 *   --before-body   body batas akhir persis (hex tanpa header)
 *   --dir           arah yang dikumpulkan (default S2C)
 *   --gap <detik>   berhenti kalau jeda antar paket > gap (default 3)
 *   --limit <N>     maksimum paket (default 500)
 *   --drop <hex,...> protokol yang dibuang dari hasil (mis. 0x4e detak)
 *
 * Kalau --after dipakai, hasil dan --before dibatasi ke koneksi pemicu itu.
 * Paket socket login lain tidak boleh disisipkan ke replay socket game.
 */
import fs from 'fs';
import path from 'path';

process.chdir(path.resolve(__dirname, '..'));

import HevaServer from '../ts-server/main/hevaServer';
import { useSeed, type Candidate } from './s2cDecode';
import { logLine, logError, parsePcap, reassembleAll, decodeClientStream, decodeServerStream, tsAt, setMuted } from './pcapDecode';

type Item = { t: number; flow: string; dir: 'C2S' | 'S2C'; proto: number; body: Buffer };

type Args = {
    file?: string;
    after?: number;
    afterDir: 'C2S' | 'S2C';
    afterBody?: string;
    before?: number;
    beforeDir: 'C2S' | 'S2C';
    beforeBody?: string;
    dir: 'C2S' | 'S2C';
    gap: number;
    limit: number;
    drop: Set<number>;
    out?: string;
    port: number;
};

function parseArgs(argv: string[]): Args
{
    const args: Args = { afterDir: 'C2S', beforeDir: 'C2S', dir: 'S2C', gap: 3, limit: 500, drop: new Set(), port: 50000 };
    for (let i = 0; i < argv.length; i++)
    {
        const a = argv[i];
        const hex = (v: string) => Number.parseInt(v.replace(/^0x/, ''), 16);
        if (a === '--after') args.after = hex(argv[++i]);
        else if (a === '--after-dir') args.afterDir = argv[++i] as 'C2S' | 'S2C';
        else if (a === '--after-body') args.afterBody = argv[++i].toLowerCase();
        else if (a === '--before') args.before = hex(argv[++i]);
        else if (a === '--before-dir') args.beforeDir = argv[++i] as 'C2S' | 'S2C';
        else if (a === '--before-body') args.beforeBody = argv[++i].toLowerCase();
        else if (a === '--dir') args.dir = argv[++i] as 'C2S' | 'S2C';
        else if (a === '--gap') args.gap = Number.parseFloat(argv[++i]);
        else if (a === '--limit') args.limit = Number.parseInt(argv[++i], 10);
        else if (a === '--drop') argv[++i].split(',').forEach(s => args.drop.add(hex(s.trim())));
        else if (a === '--out') args.out = argv[++i];
        else if (a === '--port') args.port = Number.parseInt(argv[++i], 10);
        else if (a.startsWith('-')) { logError('argumen tak dikenal: ' + a); process.exit(2); }
        else args.file = a;
    }
    return args;
}

async function main(): Promise<number>
{
    const args = parseArgs(process.argv.slice(2));
    if (!args.file) { logError('pakai: burst-extract.ts <capture.pcap> --after 0x50 [--out file.json]'); return 2; }
    if (!fs.existsSync(args.file)) { logError('tidak ada: ' + args.file); return 2; }

    setMuted(true);
    await HevaServer.initTables();

    // Kumpulkan semua paket dengan waktu absolut (detik sejak frame pertama).
    const items: Item[] = [];
    const conns = parsePcap(args.file, args.port);
    const t0 = conns.length ? conns[0].ts : 0;
    let pendingKey: number | null = null;

    for (const conn of conns)
    {
        const flow = conn.dir === 'C2S' ? `${conn.src} -> ${conn.dst}` : `${conn.dst} -> ${conn.src}`;
        for (const r of reassembleAll(conn))
        {
            const base = r.conn.ts;
            if (r.gaps > 0)
                throw new Error(`capture memiliki celah TCP pada ${conn.src} -> ${conn.dst}; burst tidak dibuat`);

            if (conn.dir === 'C2S')
            {
                const res = decodeClientStream(r);
                for (const p of res.packets)
                    items.push({ t: base + tsAt(r, p.off) - t0, flow, dir: 'C2S', proto: p.proto, body: p.body.subarray(6) });
            }
            else
            {
                const key = pendingKey ?? 0xabcdef12;
                const serverCandidates: Candidate[] = useSeed(key);
                const sres = decodeServerStream(r, serverCandidates);
                if (sres.skipped > 0)
                    throw new Error(`${sres.skipped} byte S2C tidak ter-decode; burst parsial tidak ditulis`);
                for (const p of sres.packets)
                    items.push({ t: base + tsAt(r, p.off) - t0, flow, dir: 'S2C', proto: p.proto, body: p.body });

                if (sres.nextKey !== null) pendingKey = sres.nextKey;
            }
        }
    }
    setMuted(false);

    items.sort((a, b) => a.t - b.t);
    logLine(`${items.length} paket terbaca (${items.filter(i => i.dir === 'C2S').length} C2S / ${items.filter(i => i.dir === 'S2C').length} S2C)`);

    let startTime = -1;
    let selectedFlow: string | undefined;
    if (args.after !== undefined)
    {
        const trigger = items.find(i => i.dir === args.afterDir && i.proto === args.after &&
            (args.afterBody === undefined || i.body.toString('hex') === args.afterBody));
        if (!trigger) { logError(`pemicu 0x${args.after.toString(16)} tidak ditemukan di arah ${args.afterDir}`); return 1; }
        startTime = trigger.t;
        selectedFlow = trigger.flow;
        logLine(`pemicu 0x${args.after.toString(16)} (${args.afterDir}) pada t+${trigger.t.toFixed(3)}s`);
        logLine(`koneksi: ${selectedFlow}`);
    }

    let endTime = Infinity;
    if (args.before !== undefined)
    {
        const stop = items.find(i => (selectedFlow === undefined || i.flow === selectedFlow) &&
            i.t > startTime && i.dir === args.beforeDir && i.proto === args.before &&
            (args.beforeBody === undefined || i.body.toString('hex') === args.beforeBody));
        if (!stop) { logError(`batas akhir 0x${args.before.toString(16)} tidak ditemukan`); return 1; }
        endTime = stop.t;
        logLine(`batas akhir 0x${args.before.toString(16)} (${args.beforeDir}) pada t+${stop.t.toFixed(3)}s`);
    }

    const picked: Item[] = [];
    let lastT = -1;
    for (const it of items)
    {
        if (selectedFlow !== undefined && it.flow !== selectedFlow) continue;
        if (it.dir !== args.dir) continue;
        if (it.t < startTime) continue;
        if (it.t >= endTime) break;
        if (args.drop.has(it.proto)) continue;
        if (lastT >= 0 && it.t - lastT > args.gap) break; // burst berakhir
        picked.push(it);
        lastT = it.t;
        if (picked.length >= args.limit) break;
    }

    const totalBytes = picked.reduce((s, p) => s + p.body.length, 0);
    const hist = new Map<number, number>();
    for (const p of picked) hist.set(p.proto, (hist.get(p.proto) ?? 0) + 1);
    logLine(`terpilih ${picked.length} paket ${args.dir}, ${totalBytes} byte body`);
    for (const [proto, n] of [...hist.entries()].sort((a, b) => b[1] - a[1]))
        logLine(`  0x${proto.toString(16).padStart(4, '0')} x${n}`);

    const json = picked.map(p => ({ t: p.dir === 'S2C' ? 'S' : 'C', proto: p.proto, body: p.body.toString('hex') }));
    const text = JSON.stringify(json, null, 0) + '\n';

    if (args.out)
    {
        fs.writeFileSync(args.out, text);
        logLine(`ditulis: ${args.out}`);
    }
    else logLine(text.slice(0, 400) + (text.length > 400 ? '…' : ''));

    return 0;
}

main().then(code => process.exit(code)).catch(err => { logError(err); process.exit(1); });
