/**
 * npc_stats.ts — dump the creature table facts the tutorial server needs.
 *
 * The recorded server owns the monsters' hit points and the event it raises
 * when one dies; both live in data/heva_npc.xtb (the same table the client
 * ships, so the client can show the HP bar):
 *
 *   column 10  HP
 *   column 35  event raised when the creature dies ("Mon_M1_Kasias_Dead")
 *   column 42  conversation file ("conversation\Tu_Irise.cvt")
 *   column 45  event raised when the player clicks the NPC ("CL_Tu_M1_Irise")
 *   column  4  kind: 0..2 monster, 101+ NPC
 *
 * Usage:
 *   node -r ts-node/register/transpile-only qeon/tools/npc_stats.ts [--out PATH]
 *
 * Read-only against var/work/tables/data.
 */
import fs from 'fs';
import path from 'path';
import { xtbReader } from '../../legacy/ts-server/libs/hevaReader/xtbReader';

const ROOT = path.resolve(__dirname, '..', '..');
const TABLE = path.join(ROOT, 'var', 'work', 'tables', 'data', 'heva_npc.xtb');

const COLUMN = {
  name: 0,
  kind: 4,
  level: 6,
  exp: 7,
  moneyLevel: 9,
  hp: 10,
  mp: 11,
  // Physical attack (물리 공격력): the attacker's Cal_Damage total base
  // (heva_formula.as GetPhysicalMinAtkPOW reads this column for creature
  // objects). Used by the zone driver's bite roll; the tutorial driver
  // keeps its live-fitted per-9869 pacing instead.
  atk: 12,
  // 방어력: the defender's physical defence the open-world damage formula
  // subtracts half of (heva_formula.as Cal_Damage, fit against the 25 Oct
  // live capture; see NOTES.md).
  def: 18,
  // Roaming facts (NATIVE-ROAMING.md): attack range, walk/run speeds, the
  // AI id (list_newai.xtb), the moving-environment flag and the job column
  // (2 = 선공 aggressive).
  range: 25,
  walk: 26,
  run: 27,
  ai: 28,
  envMove: 37,
  job: 46,
  deathEvent: 35,
  deathTarget: 36,
  conversation: 42,
  clickEvent: 45,
};

function main(argv: string[]) {
  let out = path.join(ROOT, 'data', 'catalog', 'npc-stats.json');
  for (let index = 0; index < argv.length; index += 1) {
    if (argv[index] === '--out' && argv[index + 1]) out = argv[++index];
    else throw new Error(`Usage: npc_stats.ts [--out PATH]`);
  }
  const table = xtbReader.readFromPath(TABLE);
  const rows: Record<string, unknown> = {};
  for (const row of table.rows) {
    const data = row.data;
    const kind = Number(data[COLUMN.kind]);
    const deathEvent = String(data[COLUMN.deathEvent] ?? '');
    const conversation = String(data[COLUMN.conversation] ?? '');
    const clickEvent = String(data[COLUMN.clickEvent] ?? '');
    const hp = Number(data[COLUMN.hp]);
    const isMonster = kind >= 0 && kind <= 2;
    if (!isMonster && !deathEvent && !conversation && !clickEvent) continue;
    rows[String(row.id)] = {
      name: String(data[COLUMN.name] ?? ''),
      kind,
      monster: isMonster,
      level: Number(data[COLUMN.level] ?? 0),
      // Reward columns: 7 is 경험치 (the total the client stores from S2C 0x5a
      // on a kill) and 9 the 머니 보상수준 gold tier.
      exp: Number(data[COLUMN.exp] ?? 0),
      moneyLevel: Number(data[COLUMN.moneyLevel] ?? 0),
      hp,
      mp: Number(data[COLUMN.mp] ?? 0),
      atk: Number(data[COLUMN.atk] ?? 0),
      def: Number(data[COLUMN.def] ?? 0),
      range: Number(data[COLUMN.range] ?? 0),
      walk: Number(data[COLUMN.walk] ?? 0),
      run: Number(data[COLUMN.run] ?? 0),
      ai: String(data[COLUMN.ai] ?? ''),
      envMove: Number(data[COLUMN.envMove] ?? 0),
      job: Number(data[COLUMN.job] ?? 0),
      deathEvent,
      deathTarget: String(data[COLUMN.deathTarget] ?? ''),
      conversation,
      clickEvent,
    };
  }
  const payload = {
    source: {
      table: 'data/heva_npc.xtb',
      extracted: 'var/work/tables/data/heva_npc.xtb',
      note: ('Creature table facts the tutorial server needs: hit points (column 10), '
             + 'the event raised on death (column 35), the conversation file (column 42) '
             + 'and the click event (column 45), plus the reward columns 7 (경험치, the '
             + 'total carried by S2C 0x5a on a kill) and 9 (머니 보상수준) and the '
             + 'physical defence column 18 (방어력) the damage formula subtracts. The '
             + 'client ships the same table, so it can draw the HP bar and open the '
             + 'conversation itself.'),
    },
    rows,
  };
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, `${JSON.stringify(payload, null, 1)}\n`);
  console.log(`wrote ${out} (${Object.keys(rows).length} rows)`);
}

main(process.argv.slice(2));
