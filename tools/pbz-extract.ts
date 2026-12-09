/**
 * Ekstraktor arsip PlayBuster (.pbz) — pengganti QuickBMS untuk lab ini.
 *
 * Format (dari skrip QuickBMS di readme upstream, diverifikasi di sini):
 *   header  : "PlayBuster package archive v0.02\x1A\x00" + 4 byte
 *   per entri (24 byte tetap, lalu nama, lalu data terkompresi):
 *     3 byte dummy | 1 byte panjang nama | 3 byte dummy | 12 byte hash
 *     4 byte ukuran terkompresi (ZSIZE) | 1 byte terminator | nama (NSIZE) | data
 *   data di-inflate (deflate mentah / "unzip_dynamic", atau pembungkus zlib).
 *
 * Pemakaian:
 *   npx ts-node -r tsconfig-paths/register --transpile-only tools/pbz-extract.ts <arsip.pbz> --list
 *   ... --list --match ".xtb"
 *   ... --out extracted/core
 *   ... --out extracted/maps --match "tutorial"
 *   ... --out out --match "collection_stone" --allow-duplicates
 *
 * Arsip dengan entri bernama ganda ditolak kecuali --allow-duplicates diberikan;
 * dalam mode itu entri pertama dipakai dan yang ganda dilewati (validasi
 * metadata lain tetap berlaku).
 *
 * Tanpa --out hanya menampilkan daftar. --list tidak pernah menulis berkas.
 * Path relatif mengikuti direktori pemanggil. Gunakan folder keluaran baru:
 * berkas lama dan symlink ditolak, bukan ditimpa atau diikuti.
 */
import fs from 'fs';
import path from 'path';
import zlib from 'zlib';

const MAGIC = Buffer.from('PlayBuster package archive v0.02\x1a\x00', 'latin1');
const MIB = 1024 * 1024;

export type Entry = { name: string; offset: number; zsize: number; hash: Buffer };

type Args = {
    file?: string;
    list: boolean;
    out?: string;
    match?: RegExp;
    limit: number;
    verbose: boolean;
    help: boolean;
    maxFileBytes: number;
    maxTotalBytes: number;
    allowDuplicates: boolean;
};

function message(err: unknown): string
{
    return err instanceof Error ? err.message : String(err);
}

/** Pola substring dengan '*' sebagai wildcard; karakter regex lain literal. */
function matchPattern(value: string): RegExp
{
    return new RegExp(value.split('*').map(part => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('.*'), 'i');
}

export function parseArgs(argv: string[]): Args
{
    const args: Args = {
        list: false, limit: 0, verbose: false, help: false,
        maxFileBytes: 64 * MIB, maxTotalBytes: 512 * MIB, allowDuplicates: false,
    };

    for (let i = 0; i < argv.length; i++)
    {
        const a = argv[i];
        const value = (): string => {
            const next = argv[++i];
            if (!next || next.startsWith('-')) throw new Error(`${a} membutuhkan nilai`);
            return next;
        };
        const integer = (min: number, multiplier = 1): number => {
            const text = value();
            const n = Number(text);
            if (!/^\d+$/.test(text) || !Number.isSafeInteger(n * multiplier) || n < min)
                throw new Error(`${a} harus bilangan bulat >= ${min}`);
            return n * multiplier;
        };

        if (a === '--list') args.list = true;
        else if (a === '--allow-duplicates') args.allowDuplicates = true;
        else if (a === '--out') args.out = value();
        else if (a === '--match') args.match = matchPattern(value());
        else if (a === '--limit') args.limit = integer(0);
        else if (a === '--max-file-mib') args.maxFileBytes = integer(1, MIB);
        else if (a === '--max-total-mib') args.maxTotalBytes = integer(1, MIB);
        else if (a === '-v' || a === '--verbose') args.verbose = true;
        else if (a === '-h' || a === '--help') args.help = true;
        else if (a.startsWith('-')) throw new Error('argumen tak dikenal: ' + a);
        else if (args.file) throw new Error('pilih satu arsip per perintah');
        else args.file = a;
    }

    return args;
}

/** Tolak traversal POSIX/Windows, path absolut, kontrol, dan komponen ambigu. */
function relativeName(name: string): string
{
    const portable = name.replace(/\\/g, '/');
    const parts = portable.split('/');
    if (!name || /[\x00-\x1f\x7f:]/.test(name) || path.posix.isAbsolute(portable) ||
        path.win32.isAbsolute(name) || parts.some(p => p === '' || p === '.' || p === '..'))
        throw new Error(`path entri tidak aman: ${JSON.stringify(name)}`);
    return parts.join(path.sep);
}

/** Hasil pemindaian arsip: entri yang dipakai (yang pertama) + nama duplikat yang dilewati. */
export type ScanResult = { entries: Entry[]; duplicates: string[] };

/**
 * Jalan penuh atas metadata arsip. Tidak pernah melempar untuk nama duplikat —
 * daftarnya dilaporkan lewat `duplicates`; validasi lain (magic, potongan,
 * path berbahaya, batas data) tetap dilempar seperti readEntries.
 */
export function scanEntries(buf: Buffer): ScanResult
{
    if (!buf.subarray(0, MAGIC.length).equals(MAGIC))
        throw new Error('bukan arsip PlayBuster (magic tidak cocok)');
    if (buf.length < MAGIC.length + 4) throw new Error('header arsip terpotong');

    const entries: Entry[] = [];
    const duplicates: string[] = [];
    const names = new Set<string>();
    let off = MAGIC.length + 4; // header + 4 byte dummy

    while (off < buf.length)
    {
        const start = off;
        if (buf.length - start < 24) throw new Error(`header entri terpotong di 0x${start.toString(16)}`);
        const nsize = buf[start + 3];
        const hash = buf.subarray(start + 7, start + 19);
        const zsize = buf.readUInt32LE(start + 19);
        const nameOff = start + 24;
        if (nsize === 0) throw new Error(`nama entri kosong di 0x${start.toString(16)}`);
        if (nsize > buf.length - nameOff) throw new Error(`nama entri terpotong di 0x${start.toString(16)}`);

        const name = buf.subarray(nameOff, nameOff + nsize).toString('latin1');
        const relative = relativeName(name);

        const dataOff = nameOff + nsize;
        if (zsize === 0) throw new Error(`data terkompresi kosong: ${JSON.stringify(name)}`);
        if (zsize > buf.length - dataOff) throw new Error(`data entri terpotong: ${JSON.stringify(name)}`);
        off = dataOff + zsize;

        if (names.has(relative)) { duplicates.push(name); continue; }
        names.add(relative);
        entries.push({ name, offset: dataOff, zsize, hash });
    }

    return { entries, duplicates };
}

/**
 * Baca entri arsip. Secara default menolak nama duplikat (aman); dengan
 * `allowDuplicates` entri pertama dipakai dan sisanya dilaporkan
 * lewat `duplicates` bila dipanggil lewat scanEntries.
 */
export function readEntries(buf: Buffer, allowDuplicates = false): Entry[]
{
    const scan = scanEntries(buf);
    if (!allowDuplicates && scan.duplicates.length > 0)
        throw new Error(`nama entri berulang: ${JSON.stringify(scan.duplicates[0])}`);
    return scan.entries;
}

function inflate(data: Buffer, maxBytes: number): Buffer
{
    const options = { maxOutputLength: Math.max(1, maxBytes) };
    let output: Buffer | undefined;
    try { output = zlib.inflateRawSync(data, options); }
    catch { /* lanjut ke zlib penuh */ }
    if (output === undefined)
    {
        try { output = zlib.inflateSync(data, options); }
        catch { throw new Error(`inflate gagal atau keluaran melebihi batas ${maxBytes} byte`); }
    }
    if (output.length > maxBytes) throw new Error(`keluaran melebihi batas ${maxBytes} byte`);
    return output;
}

function lstat(file: string): fs.Stats | undefined
{
    try { return fs.lstatSync(file); }
    catch (err)
    {
        if ((err as NodeJS.ErrnoException).code === 'ENOENT') return undefined;
        throw err;
    }
}

/** Periksa setiap komponen, termasuk symlink di atas folder keluaran. */
function directory(dir: string, create: boolean): void
{
    const root = path.parse(dir).root;
    let current = root;
    for (const part of dir.slice(root.length).split(path.sep).filter(Boolean))
    {
        current = path.join(current, part);
        let stat = lstat(current);
        if (!stat && create)
        {
            fs.mkdirSync(current, { mode: 0o700 });
            stat = fs.lstatSync(current);
        }
        if (stat && (!stat.isDirectory() || stat.isSymbolicLink()))
            throw new Error(`folder keluaran bukan direktori biasa (symlink ditolak): ${current}`);
    }
}

export function extractEntries(
    buf: Buffer, entries: Entry[], out: string,
    maxFileBytes = 64 * MIB, maxTotalBytes = 512 * MIB, verbose = false,
): { count: number; bytes: number }
{
    if (!Number.isSafeInteger(maxFileBytes) || maxFileBytes < 1 ||
        !Number.isSafeInteger(maxTotalBytes) || maxTotalBytes < 1)
        throw new Error('batas keluaran harus bilangan bulat positif');

    const root = path.resolve(out);
    directory(root, false);
    const targets = entries.map(entry => {
        const target = path.resolve(root, relativeName(entry.name));
        const relative = path.relative(root, target);
        if (!relative || relative.startsWith('..' + path.sep) || path.isAbsolute(relative))
            throw new Error(`path keluar dari folder tujuan: ${JSON.stringify(entry.name)}`);
        directory(path.dirname(target), false);
        if (lstat(target)) throw new Error(`berkas sudah ada; gunakan folder keluaran baru: ${target}`);
        return target;
    });

    let bytes = 0;
    for (let i = 0; i < entries.length; i++)
    {
        const entry = entries[i];
        try
        {
            const data = inflate(buf.subarray(entry.offset, entry.offset + entry.zsize), Math.min(maxFileBytes, maxTotalBytes - bytes));
            directory(path.dirname(targets[i]), true);
            // 'wx' menolak berkas maupun symlink yang sudah ada, termasuk yang
            // muncul setelah pemeriksaan awal. Tidak ada mode overwrite.
            fs.writeFileSync(targets[i], data, { flag: 'wx', mode: 0o600 });
            bytes += data.length;
            if (verbose) console.log(`  diekstrak ${JSON.stringify(entry.name)} (${data.length} byte)`);
        }
        catch (err)
        {
            throw new Error(`gagal pada ${JSON.stringify(entry.name)} setelah ${i}/${entries.length} berkas: ${message(err)}`);
        }
    }

    return { count: entries.length, bytes };
}

export function main(argv: string[]): number
{
    let args: Args;
    try { args = parseArgs(argv); }
    catch (err) { console.error(message(err)); return 2; }

    const usage = 'pakai: pbz-extract.ts <arsip.pbz> [--list] [--out dir] [--match pola] [--limit N]\n' +
        '  --max-file-mib N   batas tiap berkas (default 64 MiB)\n' +
        '  --max-total-mib N  batas seluruh keluaran (default 512 MiB)\n' +
        '  --allow-duplicates entri bernama ganda dilewati (entri pertama dipakai)\n' +
        '  --list tidak menulis berkas; --out menolak berkas lama dan symlink.';
    if (args.help) { console.log(usage); return 0; }
    if (!args.file) { console.error(usage); return 2; }

    try
    {
        const buf = fs.readFileSync(args.file);
        // Validasi seluruh metadata sebelum menyaring atau menulis apa pun.
        const scan = scanEntries(buf);
        if (!args.allowDuplicates && scan.duplicates.length > 0)
            throw new Error(`nama entri berulang: ${JSON.stringify(scan.duplicates[0])}`);
        const entries = scan.entries;
        console.log(`${path.basename(args.file)}: ${entries.length} entri (${(buf.length / MIB).toFixed(1)} MB)`);
        if (scan.duplicates.length > 0)
        {
            console.log(`catatan: ${scan.duplicates.length} entri duplikat dilewati (yang pertama dipakai):` +
                (args.verbose ? '' : ' (dengan -v untuk daftar)'));
            if (args.verbose) for (const name of scan.duplicates) console.log(`  duplikat ${JSON.stringify(name)}`);
        }
        const chosen = entries.filter(e => !args.match || args.match.test(e.name));
        if (args.match) console.log(`cocok pola: ${chosen.length} entri`);
        const limited = args.limit > 0 ? chosen.slice(0, args.limit) : chosen;

        if (args.list || !args.out)
            for (const entry of limited) console.log(`  ${String(entry.zsize).padStart(9)}  ${entry.name}`);
        else
        {
            const result = extractEntries(buf, limited, args.out, args.maxFileBytes, args.maxTotalBytes, args.verbose);
            console.log(`diekstrak ${result.count}/${limited.length} ke ${args.out} (${result.bytes} byte)`);
        }
        return 0;
    }
    catch (err) { console.error(message(err)); return 1; }
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));
