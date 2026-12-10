import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import test from 'node:test';
import zlib from 'node:zlib';
import { extractEntries, parseArgs, readEntries, scanEntries } from './pbz-extract';

const REPO = path.resolve(__dirname, '..', '..');
const SCRIPT = path.join(__dirname, 'pbz-extract.ts');
const REGISTER = require.resolve('ts-node/register/transpile-only');
const MAGIC = Buffer.from('PlayBuster package archive v0.02\x1a\x00', 'latin1');
const HEADER = Buffer.concat([MAGIC, Buffer.alloc(4)]);
const MIB = 1024 * 1024;

type Fixture = { name: string; data: Buffer; wrapped?: boolean; compressed?: Buffer };

function archive(...files: Fixture[]): Buffer
{
    const chunks: Buffer[] = [HEADER];
    for (const file of files)
    {
        const name = Buffer.from(file.name, 'latin1');
        const data = file.compressed ?? (file.wrapped ? zlib.deflateSync(file.data) : zlib.deflateRawSync(file.data));
        const entry = Buffer.alloc(24);
        entry[3] = name.length;
        entry.writeUInt32LE(data.length, 19);
        chunks.push(entry, name, data);
    }
    return Buffer.concat(chunks);
}

/** Setiap test hanya membuat dan membersihkan folder unik miliknya sendiri. */
function workspace(run: (dir: string) => void): void
{
    const parent = path.join(REPO, 'extracted');
    fs.mkdirSync(parent, { recursive: true });
    const dir = fs.mkdtempSync(path.join(parent, 'pbz-test-'));
    try { run(dir); }
    finally { fs.rmSync(dir, { recursive: true, force: true }); }
}

function cli(cwd: string, ...args: string[])
{
    const result = spawnSync(process.execPath, ['-r', REGISTER, SCRIPT, ...args], {
        cwd, encoding: 'utf8', timeout: 20000,
        env: { ...process.env, TS_NODE_PROJECT: path.join(REPO, 'tsconfig.json') },
    });
    assert.ifError(result.error);
    assert.equal(result.signal, null);
    return result;
}

test('membaca header kosong dan entri lengkap tanpa mengubah buffer', () => {
    assert.deepEqual(readEntries(HEADER), []);
    const buf = archive({ name: 'data/job.xtb', data: Buffer.from('job') });
    const original = Buffer.from(buf);
    const entries = readEntries(buf);
    assert.equal(entries.length, 1);
    assert.equal(entries[0].name, 'data/job.xtb');
    assert.equal(entries[0].hash.length, 12);
    assert.deepEqual(buf, original);
});

test('mengekstrak raw deflate, zlib, berkas kosong, dan separator Windows', () => workspace(dir => {
    const buf = archive(
        { name: 'data/job.xtb', data: Buffer.from('job') },
        { name: 'ground\\spawn.txt', data: Buffer.from('spawn'), wrapped: true },
        { name: 'empty.txt', data: Buffer.alloc(0) },
        { name: 'caf\xe9.txt', data: Buffer.from('latin1 filename') },
    );
    const out = path.join(dir, 'out');
    assert.deepEqual(extractEntries(buf, readEntries(buf), out), { count: 4, bytes: 3 + 5 + 15 });
    assert.equal(fs.readFileSync(path.join(out, 'data/job.xtb'), 'utf8'), 'job');
    assert.equal(fs.readFileSync(path.join(out, 'ground/spawn.txt'), 'utf8'), 'spawn');
    assert.equal(fs.statSync(path.join(out, 'empty.txt')).size, 0);
    assert.equal(fs.readFileSync(path.join(out, 'caf\xe9.txt'), 'utf8'), 'latin1 filename');
}));

test('menolak semua bagian arsip yang terpotong, bukan sukses dengan daftar parsial', () => {
    const full = archive({ name: 'ok.txt', data: Buffer.from('test') });
    for (let end = 0; end < full.length; end++)
    {
        if (end === HEADER.length) continue; // arsip tanpa entri tetap sah
        assert.throws(() => readEntries(full.subarray(0, end)), Error, `panjang ${end}`);
    }
    assert.throws(() => readEntries(Buffer.concat([full, Buffer.from([0])])), /header entri terpotong/);
});

test('menolak magic salah, nama kosong, dan data terkompresi kosong', () => {
    const wrong = Buffer.from(HEADER);
    wrong[0] ^= 1;
    assert.throws(() => readEntries(wrong), /magic/);
    assert.throws(() => readEntries(archive({ name: '', data: Buffer.from('x') })), /nama entri kosong/);
    assert.throws(() => readEntries(archive({ name: 'x', data: Buffer.alloc(0), compressed: Buffer.alloc(0) })), /data terkompresi kosong/);
});

test('menolak traversal, path absolut, drive Windows, dan kontrol di nama', () => {
    for (const name of [
        '../escaped.txt', 'data/../../escaped.txt', '..\\escaped.txt', 'data\\..\\escaped.txt',
        '/absolute.txt', '\\absolute.txt', 'C:\\absolute.txt', 'C:relative.txt',
        '\\\\server\\share.txt', 'file:stream', './file.txt', 'data//file.txt',
        'data/./file.txt', 'data/', 'nul\0.txt', 'line\nbreak.txt', 'tab\t.txt', 'del\x7f.txt',
    ])
        assert.throws(() => readEntries(archive({ name, data: Buffer.from('marker') })), /path entri tidak aman/, name);
});

test('menolak nama duplikat setelah separator dinormalisasi', () => {
    for (const second of ['data/file.txt', 'data\\file.txt'])
        assert.throws(() => readEntries(archive(
            { name: 'data/file.txt', data: Buffer.from('first') },
            { name: second, data: Buffer.from('second') },
        )), /nama entri berulang/);
});

test('--allow-duplicates memakai entri pertama dan melaporkan sisanya', () => {
    const buf = archive(
        { name: 'data/file.txt', data: Buffer.from('first') },
        { name: 'data\\file.txt', data: Buffer.from('second') },
        { name: 'other.txt', data: Buffer.from('other') },
    );
    const scan = scanEntries(buf);
    assert.deepEqual(scan.duplicates, ['data\\file.txt']);
    assert.deepEqual(scan.entries.map(e => e.name), ['data/file.txt', 'other.txt']);
    assert.deepEqual(readEntries(buf, true), scan.entries);
    assert.throws(() => readEntries(buf), /nama entri berulang/);
});

test('duplikat dengan data terpotong tetap ditolak walaupun --allow-duplicates', () => {
    // Entri kedua (bernama sama) mendeklarasikan zsize yang melewati akhir buffer;
    // metadata rusak harus ditolak, bukan dilewati diam-diam bersama duplikatnya.
    const name = Buffer.from('data/file.txt', 'latin1');
    const good = zlib.deflateRawSync(Buffer.from('first'));
    const e1 = Buffer.alloc(24); e1[3] = name.length; e1.writeUInt32LE(good.length, 19);
    const e2 = Buffer.alloc(24); e2[3] = name.length; e2.writeUInt32LE(0x7fffffff, 19);
    const buf = Buffer.concat([HEADER, e1, name, good, e2, name]); // e2 tanpa payload
    assert.throws(() => scanEntries(buf), /terpotong/);
});

test('CLI --allow-duplicates mengekstrak dengan exit 0 dan tanpa flag menolak', () => workspace(dir => {
    fs.writeFileSync(path.join(dir, 'input.pbz'), archive(
        { name: 'npc/stone.pbm', data: Buffer.from('model') },
        { name: 'npc/stone.pbm', data: Buffer.from('duplicate') },
    ));
    let result = cli(dir, 'input.pbz', '--out', 'out');
    assert.equal(result.status, 1);
    assert.match(result.stderr, /nama entri berulang/);
    assert.equal(fs.existsSync(path.join(dir, 'out')), false);

    result = cli(dir, 'input.pbz', '--out', 'out2', '--allow-duplicates');
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /1 entri duplikat dilewati/);
    assert.equal(fs.readFileSync(path.join(dir, 'out2/npc/stone.pbm'), 'utf8'), 'model');
}));

test('tidak menimpa berkas lama dan memeriksa semua target sebelum menulis', () => workspace(dir => {
    const out = path.join(dir, 'out');
    fs.mkdirSync(out);
    fs.writeFileSync(path.join(out, 'existing.txt'), 'user work');
    const buf = archive(
        { name: 'new.txt', data: Buffer.from('new') },
        { name: 'existing.txt', data: Buffer.from('overwrite') },
    );
    assert.throws(() => extractEntries(buf, readEntries(buf), out), /berkas sudah ada/);
    assert.equal(fs.readFileSync(path.join(out, 'existing.txt'), 'utf8'), 'user work');
    assert.equal(fs.existsSync(path.join(out, 'new.txt')), false);
}));

test('menolak symlink pada root, induk, subfolder, dan berkas keluaran', () => workspace(dir => {
    const outside = path.join(dir, 'outside');
    const out = path.join(dir, 'out');
    fs.mkdirSync(outside);
    fs.mkdirSync(out);
    const data = archive({ name: 'marker.txt', data: Buffer.from('marker') });
    fs.symlinkSync(outside, path.join(dir, 'root-link'));
    assert.throws(() => extractEntries(data, readEntries(data), path.join(dir, 'root-link')), /symlink ditolak/);
    assert.throws(() => extractEntries(data, readEntries(data), path.join(dir, 'root-link/new')), /symlink ditolak/);

    fs.symlinkSync(outside, path.join(out, 'sub'));
    const sub = archive({ name: 'sub/marker.txt', data: Buffer.from('marker') });
    assert.throws(() => extractEntries(sub, readEntries(sub), out), /symlink ditolak/);

    const preserved = path.join(outside, 'preserved.txt');
    fs.writeFileSync(preserved, 'user work');
    fs.symlinkSync(preserved, path.join(out, 'marker.txt'));
    assert.throws(() => extractEntries(data, readEntries(data), out), /berkas sudah ada/);
    assert.equal(fs.readFileSync(preserved, 'utf8'), 'user work');
    assert.equal(fs.existsSync(path.join(outside, 'marker.txt')), false);
}));

test('menolak data kompresi rusak tanpa membuat berkas keluaran', () => workspace(dir => {
    const out = path.join(dir, 'out');
    const buf = archive({ name: 'bad.txt', data: Buffer.alloc(0), compressed: Buffer.from([255, 255, 255]) });
    assert.throws(() => extractEntries(buf, readEntries(buf), out), /inflate gagal/);
    assert.equal(fs.existsSync(out), false);
}));

test('membatasi hasil dekompresi setiap berkas', () => workspace(dir => {
    const buf = archive({ name: 'large.bin', data: Buffer.alloc(2 * MIB, 65) });
    const out = path.join(dir, 'out');
    assert.throws(() => extractEntries(buf, readEntries(buf), out, MIB), /melebihi batas/);
    assert.equal(fs.existsSync(out), false);
}));

test('membatasi total keluaran dan melaporkan ekstraksi parsial', () => workspace(dir => {
    const buf = archive(
        { name: 'first.bin', data: Buffer.alloc(600000, 65) },
        { name: 'second.bin', data: Buffer.alloc(600000, 66) },
    );
    const out = path.join(dir, 'out');
    assert.throws(() => extractEntries(buf, readEntries(buf), out, MIB, MIB), /setelah 1\/2 berkas/);
    assert.equal(fs.statSync(path.join(out, 'first.bin')).size, 600000);
    assert.equal(fs.existsSync(path.join(out, 'second.bin')), false);
}));

test('mengizinkan berkas kosong saat kuota tepat habis', () => workspace(dir => {
    const buf = archive(
        { name: 'one.bin', data: Buffer.from([1]) },
        { name: 'empty.bin', data: Buffer.alloc(0) },
    );
    assert.deepEqual(extractEntries(buf, readEntries(buf), path.join(dir, 'out'), 1, 1), { count: 2, bytes: 1 });
}));

test('menolak batas tidak valid pada API ekstraksi', () => workspace(dir => {
    for (const n of [0, -1, NaN, Infinity, 0.1])
        assert.throws(() => extractEntries(HEADER, [], path.join(dir, 'out'), n), /bilangan bulat positif/);
}));

test('--match memperlakukan metakarakter regex sebagai teks biasa', () => {
    const pattern = parseArgs(['file.pbz', '--match', 'table[1].xtb']).match!;
    assert.equal(pattern.test('data/table[1].xtb'), true);
    assert.equal(pattern.test('data/table1.xtb'), false);
    assert.equal(parseArgs(['file.pbz', '--match', '*.xtb']).match!.test('data/JOB.XTB'), true);
    assert.equal(parseArgs(['file.pbz', '--match', '[']).match!.test('a[b'), true);
});

test('validasi argumen tidak menerima nilai hilang, pecahan, atau beberapa arsip', () => {
    for (const option of ['--out', '--match', '--limit', '--max-file-mib', '--max-total-mib'])
    {
        assert.throws(() => parseArgs(['file.pbz', option]), /membutuhkan nilai/);
        assert.throws(() => parseArgs(['file.pbz', option, '--list']), /membutuhkan nilai/);
    }
    for (const n of ['-1', 'abc', '1.5', '1x', 'Infinity', '9007199254740992'])
        assert.throws(() => parseArgs(['file.pbz', '--limit', n]));
    assert.throws(() => parseArgs(['file.pbz', '--max-file-mib', '0']));
    assert.throws(() => parseArgs(['file.pbz', '--max-total-mib', '0']));
    assert.throws(() => parseArgs(['first.pbz', 'second.pbz']), /satu arsip/);
    assert.throws(() => parseArgs(['--unknown']), /argumen tak dikenal/);
    assert.equal(parseArgs(['file.pbz', '--limit', '0']).limit, 0);
});

test('CLI --list tetap hanya-baca walaupun --out diberikan', () => workspace(dir => {
    fs.writeFileSync(path.join(dir, 'input.pbz'), archive({ name: 'file.txt', data: Buffer.from('test') }));
    const result = cli(dir, 'input.pbz', '--list', '--out', 'out');
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /file.txt/);
    assert.equal(fs.existsSync(path.join(dir, 'out')), false);
}));

test('CLI tanpa --out hanya menampilkan daftar', () => workspace(dir => {
    fs.writeFileSync(path.join(dir, 'input.pbz'), archive({ name: 'file.txt', data: Buffer.from('test') }));
    const result = cli(dir, 'input.pbz');
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /file.txt/);
    assert.deepEqual(fs.readdirSync(dir), ['input.pbz']);
}));

test('CLI mengekstrak dengan filter dan limit relatif ke direktori pemanggil', () => workspace(dir => {
    fs.writeFileSync(path.join(dir, 'input.pbz'), archive(
        { name: 'data/a.xtb', data: Buffer.from('a') },
        { name: 'data/b.xtb', data: Buffer.from('b') },
        { name: 'readme.txt', data: Buffer.from('readme') },
    ));
    const result = cli(dir, 'input.pbz', '--out', 'out', '--match', '*.xtb', '--limit', '1');
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /diekstrak 1\/1/);
    assert.equal(fs.readFileSync(path.join(dir, 'out/data/a.xtb'), 'utf8'), 'a');
    assert.equal(fs.existsSync(path.join(dir, 'out/data/b.xtb')), false);
    assert.equal(fs.existsSync(path.join(dir, 'out/readme.txt')), false);
}));

test('CLI menolak arsip terpotong dan traversal dengan exit nonzero', () => workspace(dir => {
    const full = archive({ name: 'ok.txt', data: Buffer.from('test') });
    fs.writeFileSync(path.join(dir, 'truncated.pbz'), full.subarray(0, full.length - 1));
    let result = cli(dir, 'truncated.pbz', '--out', 'out');
    assert.equal(result.status, 1);
    assert.match(result.stderr, /terpotong/);
    assert.equal(fs.existsSync(path.join(dir, 'out')), false);

    fs.writeFileSync(path.join(dir, 'escape.pbz'), archive({ name: '../escaped.txt', data: Buffer.from('marker') }));
    result = cli(dir, 'escape.pbz', '--out', 'out');
    assert.equal(result.status, 1);
    assert.match(result.stderr, /path entri tidak aman/);
    assert.equal(fs.existsSync(path.join(dir, 'escaped.txt')), false);
}));

test('filter dan limit tidak menyembunyikan metadata berbahaya di entri lain', () => workspace(dir => {
    fs.writeFileSync(path.join(dir, 'input.pbz'), archive(
        { name: 'safe.xtb', data: Buffer.from('safe') },
        { name: '../escaped.txt', data: Buffer.from('marker') },
    ));
    const result = cli(dir, 'input.pbz', '--out', 'out', '--match', '*.xtb', '--limit', '1');
    assert.equal(result.status, 1);
    assert.match(result.stderr, /path entri tidak aman/);
    assert.equal(fs.existsSync(path.join(dir, 'out')), false);
    assert.equal(fs.existsSync(path.join(dir, 'escaped.txt')), false);
}));

test('CLI melaporkan kegagalan inflate dan kuota dengan exit nonzero', () => workspace(dir => {
    fs.writeFileSync(path.join(dir, 'corrupt.pbz'), archive({ name: 'bad.txt', data: Buffer.alloc(0), compressed: Buffer.from([255]) }));
    let result = cli(dir, 'corrupt.pbz', '--out', 'corrupt-out');
    assert.equal(result.status, 1);
    assert.match(result.stderr, /inflate gagal/);
    assert.doesNotMatch(result.stdout, /diekstrak/);

    fs.writeFileSync(path.join(dir, 'large.pbz'), archive({ name: 'large.bin', data: Buffer.alloc(2 * MIB) }));
    result = cli(dir, 'large.pbz', '--out', 'large-out', '--max-file-mib', '1');
    assert.equal(result.status, 1);
    assert.match(result.stderr, /melebihi batas/);
    assert.equal(fs.existsSync(path.join(dir, 'large-out')), false);
}));

test('CLI menyediakan help dan exit 2 untuk argumen salah', () => workspace(dir => {
    const help = cli(dir, '--help');
    assert.equal(help.status, 0);
    assert.match(help.stdout, /--max-file-mib/);
    assert.equal(cli(dir).status, 2);
    assert.equal(cli(dir, 'input.pbz', '--out').status, 2);
    assert.equal(cli(dir, 'input.pbz', '--limit', 'NaN').status, 2);
    assert.equal(cli(dir, 'missing.pbz', '--list').status, 1);
}));
