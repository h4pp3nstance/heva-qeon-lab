// EXP multiplier sisi server (lab). Cermin struktur data/lv_exp_up.xtb:
// nilai per bracket level dalam persen (100 = x1, 300 = x3, 500 = x5).
// Baris default: 100 di semua bracket (tanpa event).
// EXP_EVENT_RATE menaikkan semua bracket, mis. 200 = event 2x rata.
const BRACKETS = 20;

function defaultRow(): number[] {
    return new Array(BRACKETS).fill(100);
}

export function bracketOf(level: number): number {
    return Math.min(19, Math.max(0, Math.floor(level / 5)));
}

export function eventRate(): number {
    const v = Number.parseInt(process.env.EXP_EVENT_RATE ?? "100", 10);
    return Number.isFinite(v) && v > 0 ? v : 100;
}

/** EXP final = base monster x bracket% x event% (semua di server). */
export function grantExp(baseExp: number, level: number, row: number[] = defaultRow()): { granted: number; rate: number } {
    const rate = (row[bracketOf(level)] / 100) * (eventRate() / 100);
    return { granted: Math.floor(baseExp * rate), rate };
}
