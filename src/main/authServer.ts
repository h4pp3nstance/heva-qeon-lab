import crypto from 'crypto';
import express, { Express } from 'express';
import fs from 'fs';
import path from 'path';
import type { IncomingMessage, Server, ServerResponse } from 'http';

/**
 * Minimal local copy of the live launcher contract (distilled from
 * HevaLogin.ps1 + live /auth/ping + /update/manifest probes, Oct 2026):
 *
 * - GET  /auth/ping   -> { service:'heva-auth', registration, gamePort, site }
 *                        launcher treats body containing 'heva-auth' as online.
 * - POST /auth/login  { username, password } -> { ok, message, gamePort }
 *                        200+ok on success; 401/429 JSON on refusal. Success
 *                        marks the caller IP for AUTH_LOGIN_TTL_S (live: 600s).
 * - GET  /update/manifest -> 404 when the lab has no client update
 *                        (launcher treats 404 as 'none' and goes to Play).
 *
 * Game TCP (NetworkController) consults isAllowed(ip): loopback (owner,
 * mirrors live AUTH_LOCAL_LOGIN) always passes; other IPs need a fresh
 * login. Enforcement is log-only unless AUTH_ENFORCE=true.
 */

type AccountRec = { salt: string; hash: string };
type LoginRec = { user: string; expiresAt: number };

const USER_RE = /^[A-Za-z0-9_]{3,16}$/;

export function normIp(ip: string): string {
    if (!ip) return '';
    if (ip.startsWith('::ffff:')) return ip.slice(7);
    if (ip === '::1') return '127.0.0.1';
    return ip;
}

export function isLoopback(ip: string): boolean {
    const v = normIp(ip);
    return v === '127.0.0.1' || v === '::1' || v === 'localhost';
}

function scryptHash(password: string, salt: string): string {
    return crypto.scryptSync(password, salt, 64).toString('hex');
}

export default class AuthServer {
    static #instance: AuthServer | null = null;
    static isAllowed(ip: string): boolean {
        return AuthServer.#instance?.checkAllowed(ip) ?? true;
    }

    #app: Express;
    #gamePort: number;
    #loginPort: number;
    #httpServer?: Server<typeof IncomingMessage, typeof ServerResponse>;

    #ttlMs: number;
    #registration: boolean;
    #site: string;
    #enforce: boolean;
    #accountsPath: string;
    #accounts: Map<string, AccountRec>;
    #logins: Map<string, LoginRec>;
    #fails: Map<string, { count: number; resetAt: number }>;

    constructor(gamePort: number, loginPort?: number) {
        AuthServer.#instance = this;
        this.#gamePort = gamePort;
        this.#loginPort = loginPort ?? gamePort + 1;

        this.#ttlMs = (process.env.AUTH_LOGIN_TTL_S ? Number.parseInt(process.env.AUTH_LOGIN_TTL_S) : 600) * 1000;
        this.#registration = process.env.AUTH_REGISTRATION !== 'false';
        this.#site = process.env.AUTH_SITE ?? '';
        this.#enforce = process.env.AUTH_ENFORCE === 'true';
        this.#accountsPath = process.env.AUTH_ACCOUNTS_PATH ?? path.join(process.cwd(), 'data', 'accounts.json');
        this.#accounts = new Map();
        this.#logins = new Map();
        this.#fails = new Map();

        this.#app = express();
        this.#app.disable('x-powered-by');
        this.#app.use(express.json({ limit: '100kb' }));
        // Behind no proxy in the lab; trust nothing, use socket IP.
        this.#app.set('trust proxy', false);

        this.#app.get('/auth/ping', (_req, res) => {
            res.status(200).json({
                service: 'heva-auth',
                registration: this.#registration,
                gamePort: this.#gamePort,
                site: this.#site,
            });
        });

        this.#app.post('/auth/login', (req, res) => {
            const ip = normIp(req.ip ?? req.socket.remoteAddress ?? '');
            if (this.#failLimited(ip)) {
                res.status(429).json({ ok: false, message: 'Too many tries. Wait a minute.', gamePort: 0 });
                return;
            }
            const username = typeof req.body?.username === 'string' ? req.body.username.trim() : '';
            const password = typeof req.body?.password === 'string' ? req.body.password : '';
            if (!USER_RE.test(username) || password.length === 0 || password.length > 128) {
                this.#noteFail(ip);
                res.status(401).json({ ok: false, message: 'Wrong username or password.', gamePort: 0 });
                return;
            }
            const rec = this.#accounts.get(username);
            if (!rec) {
                if (!this.#registration) {
                    this.#noteFail(ip);
                    res.status(401).json({ ok: false, message: 'Wrong username or password.', gamePort: 0 });
                    return;
                }
                // Lab convenience: first login registers (live uses its website).
                this.#accounts.set(username, this.#makeAccount(password));
                this.#saveAccounts();
                console.log(`Auth: registered local account '${username}'`);
            } else if (scryptHash(password, rec.salt) !== rec.hash) {
                this.#noteFail(ip);
                res.status(401).json({ ok: false, message: 'Wrong username or password.', gamePort: 0 });
                return;
            }
            this.#fails.delete(ip);
            this.#logins.set(ip, { user: username, expiresAt: Date.now() + this.#ttlMs });
            res.status(200).json({ ok: true, message: `Login OK as ${username}.`, gamePort: this.#gamePort });
        });

        // Lab has no signed client updates; 404 means 'none' to the launcher.
        this.#app.get('/update/manifest', (_req, res) => {
            res.status(404).json({ message: 'no updates on lab server' });
        });
    }

    start(): void {
        this.#loadAccounts();
        this.#httpServer = this.#app.listen(this.#loginPort, '0.0.0.0', () => {
            console.log(`Auth HTTP listening on 0.0.0.0:${this.#loginPort} (game ${this.#gamePort}, ttl ${this.#ttlMs / 1000}s)`);
        });
    }

    checkAllowed(ipRaw: string): boolean {
        const ip = normIp(ipRaw);
        if (isLoopback(ip)) return true; // loopback bypass, mirrors live AUTH_LOCAL_LOGIN
        const rec = this.#logins.get(ip);
        if (!rec) return false;
        if (rec.expiresAt < Date.now()) {
            this.#logins.delete(ip);
            return false;
        }
        return true;
    }

    get enforce(): boolean {
        return this.#enforce;
    }

    #makeAccount(password: string): AccountRec {
        const salt = crypto.randomBytes(16).toString('hex');
        return { salt, hash: scryptHash(password, salt) };
    }

    #loadAccounts(): void {
        try {
            const raw = fs.readFileSync(this.#accountsPath, 'utf8');
            const obj = JSON.parse(raw) as Record<string, AccountRec>;
            for (const [k, v] of Object.entries(obj)) {
                if (typeof v?.salt === 'string' && typeof v?.hash === 'string') this.#accounts.set(k, v);
            }
            console.log(`Auth: loaded ${this.#accounts.size} account(s)`);
        } catch (err) {
            if ((err as NodeJS.ErrnoException)?.code !== 'ENOENT') console.error('Auth: cannot read accounts file', err);
        }
    }

    #saveAccounts(): void {
        try {
            fs.mkdirSync(path.dirname(this.#accountsPath), { recursive: true });
            fs.writeFileSync(this.#accountsPath, JSON.stringify(Object.fromEntries(this.#accounts), null, 2), { mode: 0o600 });
        } catch (err) {
            console.error('Auth: cannot save accounts file', err);
        }
    }

    #failLimited(ip: string): boolean {
        const now = Date.now();
        const rec = this.#fails.get(ip);
        if (!rec) return false;
        if (rec.resetAt < now) {
            this.#fails.delete(ip);
            return false;
        }
        return rec.count >= 10;
    }

    #noteFail(ip: string): void {
        const now = Date.now();
        const rec = this.#fails.get(ip);
        if (!rec || rec.resetAt < now) this.#fails.set(ip, { count: 1, resetAt: now + 60_000 });
        else rec.count += 1;
    }
}
