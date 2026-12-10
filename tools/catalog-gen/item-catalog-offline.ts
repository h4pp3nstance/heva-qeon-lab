/**
 * item-catalog-offline.ts — analisis OFFLINE (tanpa client) untuk klasifikasi
 * item Heva Qeon ke kontainer Umum (tas, container 3) atau Spesial (kantung
 * cash, container 4).
 *
 * Latar: client memutuskan kontainer dari byte `row+0x16` tabel item hidup
 * (`tagBaseItem::IsCashItem 0x4f7546`), dan byte itu tidak ada di file .xtb
 * hasil ekstraksi. Skrip ini memetakan sinyal offline yang tersedia di tabel
 * (nama, ikon, 아이템타입, komentar baris) menjadi aturan + tingkat keyakinan.
 *
 * Pakai:
 *   node -r ts-node/register/transpile-only qeon/tools/item-catalog-offline.ts \
 *     [--tables] [--scan] [--out qeon/catalog/cash-shop-offline.json]
 *     [--schema-out qeon/catalog/item-tables-offline.json]
 *
 * Default (tanpa flag): --tables --scan --out --schema-out.
 * Read-only terhadap qeon/work/tables/data; hanya menulis ke path --out.
 */
import fs from 'fs';
import path from 'path';
import crypto from 'crypto';
import { xtbReader } from '../../legacy/ts-server/libs/hevaReader/xtbReader';

const TABLES_DIR = path.join(__dirname, '..', '..', 'qeon', 'work', 'tables', 'data');
const STORE_FILE = 'cash_store_id.xtb';
/** type -> file tabel (indeks = `type` pada key 24 B entri inventory). */
const ITEM_TABLES: Record<number, string> = {
  0: 'heva_weapon_new.xtb',
  1: 'heva_armor_new.xtb',
  2: 'heva_accessory.xtb',
  3: 'heva_costume_id.xtb',
  4: 'heva_itemetc.xtb',
  5: 'clone_list.xtb',
};
/** Kolom ikon per tabel (candidate penanda cash: path `...\CASH\...`). */
const ICON_COLUMNS: Record<number, number[]> = { 0: [2], 1: [2], 2: [1], 3: [3, 4], 4: [1], 5: [2] };
/** Kolom `아이템타입` (itemetc): nilai >= 1000 berkorelasi kuat dengan item cash. */
const ITEM_TYPE_COLUMN: Record<number, number> = { 4: 3 };
const CASH_WORD = /cash/i;
const CASH_COMMENT = /캐시|cash/i;
const ICON_DIR_CASH = /icon[\\/](avatar[\\/])?cash[\\/]/i;

type Args = { tables: boolean; scan: boolean; out?: string; schemaOut?: string; live?: string };

function parseArgs(argv: string[]): Args {
  const args: Args = { tables: false, scan: false };
  let explicit = false;
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--tables') { args.tables = true; explicit = true; }
    else if (a === '--scan') { args.scan = true; explicit = true; }
    else if (a === '--out') { args.out = argv[++i]; explicit = true; }
    else if (a === '--schema-out') { args.schemaOut = argv[++i]; explicit = true; }
    else if (a === '--live') { args.live = argv[++i]; explicit = true; }
    else throw new Error(`argumen tidak dikenal: ${a}`);
  }
  const defaultLive = 'data/catalog/item-catalog.json';
  if (!explicit) {
    args.tables = true; args.scan = true;
    args.out = 'data/catalog/cash-shop-offline.json';
    args.schemaOut = 'data/catalog/item-tables-offline.json';
    if (fs.existsSync(defaultLive)) args.live = defaultLive;
  }
  return args;
}

/** Dump tabel hidup (dibuat sesi analisis client): { types: { "4": [{c, id, cash}] } } */
function readLiveCatalog(file: string) {
  const raw = JSON.parse(fs.readFileSync(file, 'utf8')) as { types: Record<string, { c: number; id: string; cash: number }[]> };
  const byTypeRow = new Map<string, { id: string; cash: boolean }>();
  for (const [type, rows] of Object.entries(raw.types))
    for (const r of rows) byTypeRow.set(`${type}:${r.c}`, { id: r.id, cash: Boolean(r.cash) });
  return { raw, byTypeRow };
}

const tablePath = (file: string) => path.join(TABLES_DIR, file);
const sha256 = (buf: Buffer) => crypto.createHash('sha256').update(buf).digest('hex');
const readTable = (file: string) => xtbReader.readFromPath(tablePath(file));
const price = (text: string) => (/^\d+$/.test(text) ? parseInt(text, 10) : null);

type RowSignals = {
  name: string; cashName: boolean; cashCmt: boolean; iconDirCash: boolean;
  itemType: number | null; typeGe1000: boolean;
};

function rowSignals(type: number | null, file: string, data: string[], comment: string): RowSignals {
  const name = (data[0] ?? '').trim();
  const icon = (ICON_COLUMNS[type ?? -1] ?? []).map((c) => data[c] ?? '').join(' ');
  const itemType = type !== null && ITEM_TYPE_COLUMN[type] !== undefined
    ? parseInt((data[ITEM_TYPE_COLUMN[type]] ?? '') || '0', 10) : null;
  return {
    name, cashName: CASH_WORD.test(name), cashCmt: CASH_COMMENT.test(comment),
    iconDirCash: ICON_DIR_CASH.test(icon), itemType, typeGe1000: itemType !== null && itemType >= 1000,
  };
}

/** Bangun indeks nama item -> lokasi baris di tabel item (first occurrence). */
function buildNameIndex() {
  const index = new Map<string, { type: number; table: string; row: number; sig: RowSignals }>();
  for (const [typeText, file] of Object.entries(ITEM_TABLES)) {
    const type = parseInt(typeText, 10);
    const table = readTable(file);
    table.rows.forEach((r, i) => {
      const sig = rowSignals(type, file, r.data, r.comment);
      if (sig.name && !index.has(sig.name)) index.set(sig.name, { type, table: file, row: i, sig });
    });
  }
  return index;
}

/** Langkah 1: skema + kandidat kolom penanda cash untuk tabel item utama. */
function describeItemTables() {
  const out: any[] = [];
  for (const [typeText, file] of Object.entries(ITEM_TABLES)) {
    const type = parseInt(typeText, 10);
    const table = readTable(file);
    const rows = table.rows.map((r) => rowSignals(type, file, r.data, r.comment));
    const named = rows.filter((r) => r.name);
    const cashColumns = table.columns
      .map((c, i) => ({ index: i, name: c.name, cashNamed: CASH_WORD.test(c.name) }))
      .filter((c) => c.cashNamed);
    const entry = {
      type, file, rows: table.rows.length, namedRows: named.length,
      columns: table.columns.map((c, i) => ({ index: i, name: c.name })),
      cashColumnNames: cashColumns.map((c) => `${c.index}:${c.name}`),
      signals: {
        nameContainsCash: named.filter((r) => r.cashName).length,
        nameStartsWithCASH_: named.filter((r) => /^CASH_/i.test(r.name)).length,
        commentContainsCash: named.filter((r) => r.cashCmt).length,
        iconDirCash: named.filter((r) => r.iconDirCash).length,
        itemTypeGe1000: named.filter((r) => r.typeGe1000).length,
      },
    };
    out.push(entry);
    console.log(`type${type} ${file}: rows=${entry.rows} named=${entry.namedRows} ` +
      `kolomCash=${JSON.stringify(entry.cashColumnNames)} sinyal=${JSON.stringify(entry.signals)}`);
  }
  return out;
}

/** Langkah 2: sapu SELURUH tabel untuk kolom/sel yang menyebut cash. */
function scanAllTables() {
  const files = fs.readdirSync(TABLES_DIR).filter((f) => f.endsWith('.xtb')).sort();
  const hits: any[] = [];
  for (const file of files) {
    let table;
    try { table = readTable(file); } catch { continue; }
    const columnHits = table.columns
      .map((c, i) => ({ index: i, name: c.name }))
      .filter((c) => CASH_WORD.test(c.name) || /캐시/.test(c.name));
    const cellHits: Record<string, { count: number; samples: string[] }> = {};
    for (const row of table.rows) {
      for (let i = 0; i < row.data.length; i++) {
        const value = row.data[i] ?? '';
        if (!CASH_WORD.test(value)) continue;
        const key = `${i}:${table.columns[i]?.name ?? '?'}`;
        const bucket = (cellHits[key] = cellHits[key] ?? { count: 0, samples: [] });
        bucket.count++;
        if (bucket.samples.length < 3 && value.length < 60) bucket.samples.push(value);
      }
    }
    const commentCash = table.rows.filter((r) => CASH_COMMENT.test(r.comment)).length;
    if (columnHits.length || Object.keys(cellHits).length || commentCash) {
      hits.push({ file, rows: table.rows.length, columnHits, cellHits, commentCash });
    }
  }
  console.log(`\n-- sapu ${files.length} tabel: ${hits.length} berkas menyebut cash --`);
  for (const h of hits) {
    console.log(`${h.file} rows=${h.rows} kolomCash=${JSON.stringify(h.columnHits.map((c: any) => c.name))} ` +
      `selCash=${JSON.stringify(Object.fromEntries(Object.entries(h.cellHits).map(([k, v]: any) => [k, v.count])))} komentarCash=${h.commentCash}`);
  }
  return hits;
}

/**
 * Langkah 5: peta 471 baris cash_store_id.xtb -> (id, kandidat kontainer).
 * Aturan berurutan; yang pertama cocok dipakai.
 */
/**
 * Bukti verifikasi terhadap dump tabel hidup (qeon/catalog/item-catalog.json,
 * run item-catalog-01, 17 Okt): type3 = seluruh 1249 baris bernama cash=1;
 * type4 = flag cash persis sama dengan `아이템타입 >= 1000` pada 1942/1942
 * baris bernama (termasuk 690 baris kosong + 1050 baris quest_item, semua 0);
 * type 0/1/2/5 = 0 baris cash (125 nama ber-"Cash" di weapon_new pun cash=0).
 * Karena itu aturan berbasis tabel didahulukan; aturan nama hanya fallback.
 */
const RULES = [
  { id: 'tabel-itemetc-아이템타입>=1000', container: 'spesial', confidence: 0.98,
    note: 'item resolve ke heva_itemetc.xtb dgn kolom 아이템타입 >= 1000 (terverifikasi 100% pada 1942 baris bernama dump hidup)' },
  { id: 'tabel-itemetc-아이템타입<1000', container: 'umum', confidence: 0.98,
    note: 'item resolve ke heva_itemetc.xtb dgn kolom 아이템타입 < 1000: tas biasa (mis. cu_HPPotion_Small tipe 511)' },
  { id: 'tabel-costume-selalu-spesial', container: 'spesial', confidence: 0.98,
    note: 'item resolve ke heva_costume_id.xtb: seluruh 1249 baris bernama bertanda cash di dump hidup (avatar = kantung cash), termasuk yang namanya tidak berawalan CASH_' },
  { id: 'tabel-senjata/zirah/aksesori/clone', container: 'umum', confidence: 0.95,
    note: 'item resolve ke heva_weapon_new/armor_new/accessory/clone_list: tidak ada baris cash di dump hidup (125 nama ber-"Cash" di weapon_new pun cash=0)' },
  { id: 'nama-prefix-CASH_', container: 'spesial', confidence: 0.7,
    note: 'fallback utk item yang tidak ada di tabel ekstraksi: nama diawali "CASH_" (konvensi item qash)' },
  { id: 'nama-prefix-Avatar_-mall', container: 'spesial', confidence: 0.6,
    note: 'fallback utk item mall-only (mis. Avatar_*_T2): nama diawali "Avatar_", berasal dari mall list server; kontainer belum bisa dipastikan offline' },
  { id: 'lain-lain', container: 'umum', confidence: 0.5,
    note: 'tidak ada penanda apa pun: diasumsikan tas biasa' },
];

function classifyStore(index: ReturnType<typeof buildNameIndex>, live?: ReturnType<typeof readLiveCatalog>) {
  const store = readTable(STORE_FILE);
  const rows = store.rows.map((r, i) => ({ i, r })).filter(({ r }) => (r.data[2] ?? '').trim() !== '');
  const entries: any[] = [];
  for (const { i, r } of rows) {
    const [id, used, name, qty, mainTab, unit, days, priceText, itemTypeCol, gameMoney] = r.data;
    const hit = index.get(name.trim());
    const sig = hit?.sig;
    let rule: (typeof RULES)[number];
    if (hit && hit.type === 4) rule = sig!.typeGe1000 ? RULES[0] : RULES[1];
    else if (hit && hit.type === 3) rule = RULES[2];
    else if (hit) rule = RULES[3];
    else if (/^CASH_/i.test(name)) rule = RULES[4];
    else if (/^Avatar_/i.test(name)) rule = RULES[5];
    else rule = RULES[6];
    const liveRow = hit ? live?.byTypeRow.get(`${hit.type}:${hit.row}`) : undefined;
    entries.push({
      row: i, price: price(priceText), id,
      item: name,
      container_guess: rule.container,
      rule: rule.id,
      confidence: rule.confidence,
      evidence: {
        store_used_flag: used, store_main_tab: mainTab, store_unit: unit, store_days: days,
        store_item_type: itemTypeCol, store_qty: qty, store_game_money: gameMoney,
        store_comment: r.comment || null,
        item_type: hit?.type ?? null,
        item_table: hit?.table ?? null,
        item_row: hit?.row ?? null,
        table_icon_dir_cash: sig?.iconDirCash ?? null,
        table_item_type: sig?.itemType ?? null,
        table_comment_cash: sig?.cashCmt ?? null,
        resolved: Boolean(hit),
        live_item_name: liveRow?.id ?? null,
        live_container: liveRow ? (liveRow.cash ? 'spesial' : 'umum') : null,
        live_agrees: liveRow ? (liveRow.cash ? rule.container === 'spesial' : rule.container === 'umum') : null,
      },
    });
  }
  return { store, entries };
}

/** Verifikasi sinyal offline terhadap byte `cash` dump tabel hidup. */
function verifySignals(live: ReturnType<typeof readLiveCatalog>) {
  const result: Record<string, any> = {};
  for (const [typeText, file] of Object.entries(ITEM_TABLES)) {
    const type = parseInt(typeText, 10);
    const table = readTable(file);
    const liveRows = live.raw.types[typeText] ?? [];
    const cashByContent = new Map<number, boolean>(liveRows.map((r) => [r.c, Boolean(r.cash)]));
    let named = 0, cash = 0, agreeName = 0, agreeCmt = 0, agreeIcon = 0, agreeType = 0, unseen = 0;
    table.rows.forEach((r, i) => {
      const isCash = cashByContent.get(i);
      if (isCash === undefined) { unseen++; return; }
      if (!(r.data[0] ?? '').trim()) return;
      named++;
      if (isCash) cash++;
      const sig = rowSignals(type, file, r.data, r.comment);
      if (/^CASH_/i.test(sig.name) === isCash) agreeName++;
      if (sig.cashCmt === isCash) agreeCmt++;
      if (sig.iconDirCash === isCash) agreeIcon++;
      if (sig.typeGe1000 === isCash) agreeType++;
    });
    result[type] = {
      file, named_rows: named, live_cash_rows: cash,
      accuracy: {
        name_starts_CASH_: named ? +(agreeName / named).toFixed(4) : null,
        comment_contains_cash: named ? +(agreeCmt / named).toFixed(4) : null,
        icon_dir_CASH: named ? +(agreeIcon / named).toFixed(4) : null,
        ...(type === 4 ? { itemetc_item_type_ge_1000: +(agreeType / named).toFixed(4) } : {}),
      },
      live_rows_absent_from_xtb: unseen,
    };
  }
  const tail = (live.raw.types['4'] ?? []).filter((r) => r.c >= 3311);
  result.tail_block_type4 = {
    note: 'blok di luar heva_itemetc.xtb (3311 baris) pada tabel hidup type 4',
    named_rows_ge_3311: tail.length,
    cash_rows_ge_3311: tail.filter((r) => r.cash).length,
    first_contents: tail.slice(0, 3).map((r) => `${r.c}:${r.id}`),
    expected_quest_block: 'quest_item.xtb baris 1..1050 di content 4001..5050 (diverifikasi 790/790 nama cocok dgn offset +1)',
  };
  console.log('\n-- verifikasi sinyal vs dump tabel hidup --');
  for (const [type, r] of Object.entries(result)) {
    if (typeof r !== 'object' || r === null || !('accuracy' in r)) continue;
    console.log(`type${type}: bernama=${r.named_rows} cash=${r.live_cash_rows} akurasi=${JSON.stringify(r.accuracy)}`);
  }
  console.log(`tail type4: ${result.tail_block_type4.named_rows_ge_3311} baris bernama >= 3311, ` +
    `${result.tail_block_type4.cash_rows_ge_3311} cash, contoh=${result.tail_block_type4.first_contents.join(', ')}`);
  return result;
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  const schema = args.tables ? describeItemTables() : null;
  const scan = args.scan ? scanAllTables() : null;
  const live = args.live ? readLiveCatalog(args.live) : undefined;
  const signalVerification = live ? verifySignals(live) : null;

  if (args.out) {
    const index = buildNameIndex();
    const { store, entries } = classifyStore(index, live);
    const byRule: Record<string, number> = {};
    const byContainer: Record<string, number> = {};
    for (const e of entries) {
      byRule[e.rule] = (byRule[e.rule] ?? 0) + 1;
      byContainer[e.container_guess] = (byContainer[e.container_guess] ?? 0) + 1;
    }
    const checked = entries.filter((e) => e.evidence.live_agrees !== null);
    const liveCheck = live ? {
      source: args.live,
      rows_checked: checked.length,
      rows_agree: checked.filter((e) => e.evidence.live_agrees).length,
      rows_disagree: checked.filter((e) => !e.evidence.live_agrees).map((e) => ({ row: e.row, item: e.item, guess: e.container_guess, live: e.evidence.live_container })),
      rows_unchecked: entries.length - checked.length,
    } : null;
    const payload = {
      generated_by: 'tools/catalog-gen/item-catalog-offline.ts',
      generated_at: new Date().toISOString(),
      purpose: 'Peta baris toko qash -> kandidat kontainer Umum (tas/container 3) atau Spesial (kantung cash/container 4) dari tabel ekstraksi offline + verifikasi opsional terhadap dump tabel hidup.',
      caveats: [
        'Kebenaran kontainer di client = byte row+0x16 tabel item hidup (tagBaseItem::IsCashItem 0x4f7546); byte itu tidak ada di .xtb hasil ekstraksi.',
        'Aturan berbasis tabel (itemetc 아이템타입 >= 1000, costume selalu cash, senjata/zirah/aksesori/clone bukan cash) sudah diverifikasi 100% terhadap qeon/catalog/item-catalog.json; lihat verification di bawah.',
        'Aturan nama (CASH_/Avatar_) hanya fallback untuk item yang tidak ada di tabel ekstraksi; keyakinan lebih rendah.',
        'Tabel tipe 4 client berisi 5051 baris (2732 bernama) = heva_itemetc 3311 (1942 bernama) + 690 baris kosong + quest_item baris 1..1050 di content 4001..5050 (lihat docs/research/heva-qeon/ITEM-CATALOG.md).',
      ],
      source: {
        store_table: `qeon/work/tables/data/${STORE_FILE}`,
        store_sha256: sha256(fs.readFileSync(tablePath(STORE_FILE))),
        store_rows_total: store.rows.length,
        store_rows_with_item_name: entries.length,
        store_columns: store.columns.map((c, i) => ({ index: i, name: c.name })),
        item_tables: ITEM_TABLES,
        row_semantics: 'row = indeks baris 0-based cash_store_id.xtb; sama dengan u16 pada C2S 0x01 subtype 0xf0 (bukti purchases.jsonl: row 25 -> CASH_Bag2_etc, row 268 -> CASH_Avatar_body_panda_T2)',
      },
      rules: RULES,
      verification: liveCheck,
      signal_verification: signalVerification,
      summary: {
        total: entries.length,
        by_container: byContainer,
        by_rule: byRule,
        confidence_ge_0_95: entries.filter((e) => e.confidence >= 0.95).length,
        confidence_lt_0_95: entries.filter((e) => e.confidence < 0.95).map((e) => ({ row: e.row, item: e.item, rule: e.rule, confidence: e.confidence })),
        unresolved_names: entries.filter((e) => !e.evidence.resolved).map((e) => ({ row: e.row, item: e.item })),
        distinct_items: new Set(entries.map((e) => e.item)).size,
      },
      rows: entries,
    };
    fs.mkdirSync(path.dirname(args.out), { recursive: true });
    fs.writeFileSync(args.out, JSON.stringify(payload, null, 2) + '\n');
    console.log(`\n-- ${entries.length} baris toko dipetakan -> ${args.out}`);
    console.log(`   kontainer: ${JSON.stringify(byContainer)}`);
    console.log(`   aturan   : ${JSON.stringify(byRule)}`);
    if (liveCheck) console.log(`   verifikasi dump hidup: ${liveCheck.rows_agree}/${liveCheck.rows_checked} setuju, ` +
      `${liveCheck.rows_disagree.length} beda, ${liveCheck.rows_unchecked} tak terperiksa`);
    const weak = entries.filter((e) => e.confidence < 0.95);
    console.log(`   keyakinan < 0.95: ${weak.length} baris (contoh: ` +
      weak.slice(0, 6).map((e) => `${e.row}:${e.item}->${e.rule}`).join(', ') + ')');
    if (args.schemaOut && schema) {
      fs.mkdirSync(path.dirname(args.schemaOut), { recursive: true });
      fs.writeFileSync(args.schemaOut, JSON.stringify({
        generated_by: 'tools/catalog-gen/item-catalog-offline.ts',
        generated_at: new Date().toISOString(),
        note: 'Skema tabel item + kandidat penanda cash (offline). Client memakai byte row+0x16; tidak ada kolom cash eksplisit di .xtb.',
        tables: schema,
        scan_hits: scan,
      }, null, 2) + '\n');
      console.log(`-- skema + hasil sapu -> ${args.schemaOut}`);
    }
  }
}

main();
