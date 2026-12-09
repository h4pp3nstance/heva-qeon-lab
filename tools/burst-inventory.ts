/**
 * Inventaris burst: ringkas isi src/res/*Burst.json supaya diff live-vs-burst
 * di S1 (docs/CHANGELOG.md) cepat: histogram protokol, ukuran body, dan dump
 * paket per protokol.
 *
 * Pemakaian:
 *   npx ts-node -r tsconfig-paths/register --transpile-only tools/burst-inventory.ts
 *   ... --proto 0x51 --hex 8        # dump body protokol tertentu (8 byte pertama)
 *   ... --file townBurst.json
 */
import fs from 'fs';
import path from 'path';

process.chdir(path.resolve(__dirname, '..'));

type BurstPacket = { t?: string; proto: number; body: string };

type Args = { proto?: number; hex: number; file?: string; limit: number };

function parseArgs(argv: string[]): Args
{
    const args: Args = { hex: 16, limit: 400 };
    for (let i = 0; i < argv.length; i++)
    {
        const a = argv[i];
        if (a === '--proto') args.proto = Number.parseInt(argv[++i].replace(/^0x/, ''), 16);
        else if (a === '--hex') args.hex = Number.parseInt(argv[++i], 10);
        else if (a === '--file') args.file = argv[++i];
        else if (a === '--limit') args.limit = Number.parseInt(argv[++i], 10);
        else { console.error('argumen tak dikenal: ' + a); process.exit(2); }
    }
    return args;
}

function files(args: Args): string[]
{
    const dir = path.join(__dirname, '..', 'src', 'res');
    if (args.file) return [path.join(dir, args.file)];
    return fs.readdirSync(dir).filter(f => /Burst\.json$/.test(f)).map(f => path.join(dir, f));
}

const args = parseArgs(process.argv.slice(2));

for (const file of files(args))
{
    const packets = JSON.parse(fs.readFileSync(file, 'utf8')) as BurstPacket[];
    console.log(`\n=== ${path.basename(file)} — ${packets.length} paket`);

    const byProto = new Map<number, { count: number; bytes: number; min: number; max: number }>();
    const order: number[] = [];
    for (const p of packets)
    {
        const len = p.body.length / 2;
        let e = byProto.get(p.proto);
        if (!e) { e = { count: 0, bytes: 0, min: len, max: len }; byProto.set(p.proto, e); order.push(p.proto); }
        e.count++;
        e.bytes += len;
        e.min = Math.min(e.min, len);
        e.max = Math.max(e.max, len);
    }

    console.log('proto   paket  totalB  minB  maxB');
    for (const proto of order.sort((a, b) => byProto.get(b)!.count - byProto.get(a)!.count))
    {
        const e = byProto.get(proto)!;
        console.log(`0x${proto.toString(16).padStart(4, '0')}  ${String(e.count).padStart(5)}  ${String(e.bytes).padStart(6)}  ${String(e.min).padStart(4)}  ${String(e.max).padStart(4)}`);
    }

    if (args.proto !== undefined)
    {
        const hits = packets.filter(p => p.proto === args.proto).slice(0, args.limit);
        console.log(`\ndump proto=0x${args.proto.toString(16)} (${hits.length} paket pertama, ${args.hex} byte):`);
        for (const h of hits) console.log(`  ${h.body.slice(0, args.hex * 2)}`);
    }
}

console.log('\ncatatan: urutan baris dump = urutan rekaman; paket tanpa body (len=0) berarti header saja.');
