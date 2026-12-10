/**
 * xtb-inspect.ts — dump header kolom + contoh baris untuk file .xtb hasil ekstraksi.
 *
 * Pakai:
 *   node -r ts-node/register/transpile-only qeon/tools/xtb-inspect.ts <file.xtb> [--rows N] [--from N] [--col substr]
 *   node -r ts-node/register/transpile-only qeon/tools/xtb-inspect.ts --scan <dir>   (ringkasan semua .xtb)
 *
 * Read-only terhadap qeon/work/tables/data.
 */
import fs from 'fs';
import path from 'path';
import { xtbReader } from '../../legacy/ts-server/libs/hevaReader/xtbReader';

function fmtRow(r: { id: number; comment: string; data: string[] }, max = 8) {
  return `#${r.id} cmt=${JSON.stringify(r.comment)} data=[${r.data.slice(0, max).join(' | ')}]`;
}

function inspect(file: string, rows: number, colFilter?: string, from = 0) {
  const t = xtbReader.readFromPath(file);
  console.log(`=== ${file}`);
  console.log(`columns(${t.columns.length}) rows(${t.rows.length})`);
  t.columns.forEach((c, i) => {
    const mark = colFilter && c.name.toLowerCase().includes(colFilter.toLowerCase()) ? ' <<<' : '';
    console.log(`  c${i} ${c.name} type=${c.dataType}${mark}`);
  });
  for (const r of t.rows.slice(from, from + rows)) console.log('  ' + fmtRow(r));
  if (from + rows < t.rows.length) console.log(`  ... (+${t.rows.length - from - rows} baris)`);
  return t;
}

function scan(dir: string) {
  const files = fs.readdirSync(dir).filter((f) => f.endsWith('.xtb')).sort();
  const out: any[] = [];
  for (const f of files) {
    const p = path.join(dir, f);
    try {
      const t = xtbReader.readFromPath(p);
      out.push({ file: f, columns: t.columns.map((c) => c.name), rows: t.rows.length });
    } catch (e) {
      out.push({ file: f, error: (e as Error).message });
    }
  }
  for (const o of out) {
    if (o.error) console.log(`${o.file} ERROR ${o.error}`);
    else console.log(`${o.file} rows=${o.rows} cols=[${o.columns.join(', ')}]`);
  }
  console.log(`total files=${out.length}`);
}

const args = process.argv.slice(2);
if (args[0] === '--scan') {
  scan(args[1]);
} else {
  const file = args[0];
  let rows = 3;
  let from = 0;
  let col: string | undefined;
  for (let i = 1; i < args.length; i++) {
    if (args[i] === '--rows') rows = parseInt(args[++i], 10);
    else if (args[i] === '--from') from = parseInt(args[++i], 10);
    else if (args[i] === '--col') col = args[++i];
  }
  inspect(file, rows, col, from);
}
