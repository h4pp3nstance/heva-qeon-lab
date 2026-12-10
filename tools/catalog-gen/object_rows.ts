/**
 * object_rows.ts — dump `data/list_object.xtb` (tabel objek/device klien, 1066
 * baris) ke JSON katalog lab.
 *
 * Alasan: baris `[DEVICE Info]` di MIF zona ditulis terhadap versi daftar objek
 * yang lebih lama; `ah_gaul_north.mif` menyebut row 813 untuk gate (`BG_gate_ff_01`)
 * padahal row 813 di build klien ini adalah `BG_BRIDGE2` (batu pijakan) — nama
 * yang benar ada di row 818. Tool ini membuat peta `nama -> row` supaya
 * `mif_spawns.py` bisa meresolusi baris lewat NAME_ID, bukan lewat angka MIF.
 *
 * Kolom yang diambil: NAME_ID, komentar Korea (deskripsi objek), mesh/kolisi,
 * motion, suara, tipe aksi (`동작 형태`), tipe dampak, jump power, effect id.
 *
 * Pakai:
 *   node -r ts-node/register/transpile-only qeon/tools/object_rows.ts \
 *     [--table qeon/work/tables/data/list_object.xtb] \
 *     [--out qeon/catalog/list-object-rows.json]
 */
import crypto from 'crypto';
import fs from 'fs';
import path from 'path';
import { xtbReader } from '../../legacy/ts-server/libs/hevaReader/xtbReader';

const ROOT = path.resolve(__dirname, '..', '..');
const args = process.argv.slice(2);
function option(name: string, fallback: string): string {
    const index = args.indexOf(name);
    return index >= 0 && args[index + 1] ? args[index + 1] : fallback;
}

const table = path.resolve(ROOT, option('--table', 'qeon/work/tables/data/list_object.xtb'));
const out = path.resolve(ROOT, option('--out', 'data/catalog/list-object-rows.json'));

const numbers = (value: string | undefined): number | null => {
    if (value === undefined) return null;
    const parsed = Number(value.trim());
    return Number.isFinite(parsed) && value.trim() !== '' ? parsed : null;
};

const xtb = xtbReader.readFromPath(table);
const rows = xtb.rows.map((row) => ({
    row: row.id,
    name: (row.data[0] ?? '').trim(),
    comment: (row.comment ?? '').trim(),
    mainFile: (row.data[1] ?? '').trim(),
    collisionMesh: (row.data[6] ?? '').trim(),
    delay: numbers(row.data[7]),
    motionOn: (row.data[8] ?? '').trim(),
    motionOff: (row.data[9] ?? '').trim(),
    soundId: (row.data[10] ?? '').trim(),
    actionType: numbers(row.data[11]),
    impactType: numbers(row.data[12]),
    heightCheck: numbers(row.data[13]),
    jumpPower: numbers(row.data[15]),
    effectId: (row.data[16] ?? '').trim(),
    swOnEvent: (row.data[18] ?? '').trim(),
    swOffEvent: (row.data[19] ?? '').trim(),
}));

const payload = {
    source: {
        table: 'data/list_object.xtb',
        tableSha256: crypto.createHash('sha256').update(fs.readFileSync(table)).digest('hex'),
        rowCount: rows.length,
        columns: xtb.columns.map((column) => column.name),
        interpretation:
            'Client object/device list (the 0x78C364 manager rows the 0x3f body '
            + 'resolves). [DEVICE Info] rows of the zone MIFs are matched by '
            + 'NAME_ID because the numeric rows drifted between builds (e.g. '
            + 'ah_gaul_north row 813 = BG_BRIDGE2 here, while the gate '
            + 'BG_gate_ff_01 is row 818). actionType = 동작 형태, jumpPower = '
            + '점프력 (1500 for human cannons), effectId = 이펙트ID.',
    },
    rows,
};
fs.writeFileSync(out, `${JSON.stringify(payload, null, 2)}\n`);
const named = rows.filter((row) => row.name).length;
console.log(`Wrote ${out}: ${rows.length} rows (${named} named)`);
