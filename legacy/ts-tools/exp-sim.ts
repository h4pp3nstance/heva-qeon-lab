// Simulasi grant EXP server: base monster x multiplier.
// Jalankan: npx ts-node -r tsconfig-paths/register --transpile-only tools/exp-sim.ts
import { grantExp, bracketOf, eventRate } from "../ts-server/game/rates";

const level = 6; // bracket 5~9, seperti karakter lab (syarat 7700)
for (const base of [100, 136, 500]) {
    const { granted, rate } = grantExp(base, level);
    console.log(`base=${base} level=${level} (bracket ${bracketOf(level)}) event=${eventRate()}% -> rate x${rate} -> granted=${granted}`);
}
