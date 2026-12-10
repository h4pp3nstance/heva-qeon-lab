import Character from "../core/character";

/**
 * Characters created per source IP. The game reconnects with a fresh TCP
 * connection for the play phase (after 0x0f connect-to-game), so per-socket
 * state (HevaClient.#characters) is empty when 0x0b play arrives.
 * Keying by login IP matches the live auth model (IP marked at /auth/login).
 */
const byIp = new Map<string, Character[]>();
let globalLast: Character | undefined;

export function addCharacter(ip: string, c: Character): void {
    const list = byIp.get(ip) ?? [];
    list.push(c);
    byIp.set(ip, list);
    globalLast = c;
}

export function lastCharacter(ip: string): Character | undefined {
    const list = byIp.get(ip);
    // Fall back to the newest character on any connection: the game
    // reconnects for the play phase and the source IP can differ from the
    // login-phase connection (observed 127.0.0.1 vs LAN IP under Wine).
    return list?.[list.length - 1] ?? globalLast;
}

export function listAll(): Character[] {
    const out = new Map<number, Character>();
    for (const list of byIp.values()) for (const c of list) out.set(c.id, c);
    if (globalLast) out.set(globalLast.id, globalLast);
    return [...out.values()];
}
