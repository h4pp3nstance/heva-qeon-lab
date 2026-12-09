/**
 * live-table-count.ts — baca objek tabel item hidup dari dump memori client
 * (artifact lama: image.bin + image.json dengan base 0x400000). OFFLINE: hanya
 * membaca berkas, tidak menjalankan client.
 *
 * Layout (lihat docs/research/heva-qeon/NATIVE-WORLD.md):
 *   root            : 0x78C0E4 + type*4  -> pointer objek tabel
 *   objek tabel +0x04 : jumlah baris "terpakai/bernama" (dicek: cocok dengan
 *                       jumlah baris bernama pada 5 dari 6 tabel)
 *   objek tabel +0x10 : u32 count (dipakai qeon/tools/world_state.py)
 *   objek tabel +0x14 : u32 pointer array baris
 *
 * Pakai:
 *   node -r ts-node/register/transpile-only qeon/tools/live-table-count.ts \
 *     qeon/artifacts/bag-sync-01 [artifacts...]
 */
import fs from 'fs';
import path from 'path';

const BASE = 0x400000;
const ROOT = 0x78c0e4;
const TYPES = [0, 1, 2, 3, 4, 5];
const EXPECTED_ROWS: Record<number, number> = {
  0: 2401, 1: 2273, 2: 1163, 3: 1901, 4: 3311, 5: 851,
};

function main() {
  for (const dir of process.argv.slice(2)) {
    const imagePath = path.join(dir, 'image.bin');
    if (!fs.existsSync(imagePath)) { console.log(`${dir}: tidak ada image.bin`); continue; }
    const image = fs.readFileSync(imagePath);
    const read = (addr: number, size: number) => {
      const offset = addr - BASE;
      if (offset < 0 || offset + size > image.length)
        throw new Error(`alamat ${addr.toString(16)} di luar dump (akhir ${(BASE + image.length).toString(16)})`);
      return image.subarray(offset, offset + size);
    };
    console.log(`== ${dir} (dump ${(image.length / 1048576).toFixed(1)} MiB, sampai ${(BASE + image.length).toString(16)})`);
    for (const type of TYPES) {
      try {
        const table = read(ROOT + type * 4, 4).readUInt32LE(0);
        const used = read(table + 0x04, 4).readUInt32LE(0);
        const count = read(table + 0x10, 4).readUInt32LE(0);
        const records = read(table + 0x14, 4).readUInt32LE(0);
        const flag = count === EXPECTED_ROWS[type] ? 'cocok xtb hasil ekstraksi' :
          `BEDA dari ${EXPECTED_ROWS[type]} baris (xtb hasil ekstraksi)`;
        console.log(`  type${type}: table=${table.toString(16).padStart(8, '0')} ` +
          `used(+0x04)=${used} count(+0x10)=${count} records=${records.toString(16)}  ${flag}`);
      } catch (error) {
        console.log(`  type${type}: gagal baca (${(error as Error).message})`);
      }
    }
  }
}

main();
