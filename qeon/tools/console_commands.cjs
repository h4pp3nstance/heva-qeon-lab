'use strict';

// Lean terminal command console for a long-lived Node host process:
// readline prompt ("HEVA> "), a command map, and handlers that reply
// through a reply(msg) callback instead of writing to stdout directly.
//
// NOT wired into world_packets.cjs --reply-worker: that process's stdin is
// the JSON-lines protocol owned by labserver/worker.py, so attaching a
// prompt there would corrupt packet building. The live lab server is the
// Python process in labserver/app.py, which runs the twin implementation
// in labserver/console.py against its session/shop/warp objects. This
// module is the reusable Node core (same command shapes) for any future
// Node host, and is unit-tested with fake streams.

const readline = require('node:readline');

const PROMPT = 'HEVA> ';
const PREFIXES = new Set(['.', '/', '!']);

// Shell-like tokenizing: whitespace separates, "..." and '...' group, and
// a backslash escapes the next character inside double quotes.
function tokenize(line) {
    const tokens = [];
    let current = '';
    let quote = null;
    let escaped = false;
    let started = false;
    for (const ch of line) {
        if (escaped) {
            current += ch;
            escaped = false;
            started = true;
        } else if (ch === '\\' && quote === '"') {
            escaped = true;
        } else if (quote) {
            if (ch === quote) quote = null;
            else current += ch;
            started = true;
        } else if (ch === '"' || ch === "'") {
            quote = ch;
            started = true;
        } else if (/\s/.test(ch)) {
            if (started) tokens.push(current);
            current = '';
            started = false;
        } else {
            current += ch;
            started = true;
        }
    }
    if (escaped) current += '\\';
    if (quote) throw new Error('unbalanced quote');
    if (started) tokens.push(current);
    return tokens;
}

// "status" / ".status" / "/status x" -> { name: 'status', args: [...] }.
function parseCommand(line) {
    const text = String(line ?? '').trim();
    if (!text) return null;
    const stripped = PREFIXES.has(text[0]) && text.length > 1 && !/\s/.test(text[1])
        ? text.slice(1) : text;
    const tokens = tokenize(stripped);
    if (!tokens.length) return null;
    return { name: tokens[0].toLowerCase(), args: tokens.slice(1) };
}

class CommandDispatcher {
    constructor() {
        this.commands = new Map();
        this.byName = new Map();
    }

    register(name, handler, { usage = '', description = '', aliases = [] } = {}) {
        const canonical = String(name).toLowerCase();
        const command = { name: canonical, handler, usage, description,
                          aliases: aliases.map(a => String(a).toLowerCase()) };
        this.commands.set(canonical, command);
        this.byName.set(canonical, command);
        for (const alias of command.aliases) this.byName.set(alias, command);
        return command;
    }

    find(name) {
        let key = String(name ?? '').toLowerCase();
        if (PREFIXES.has(key[0] ?? '')) key = key.slice(1);
        return this.byName.get(key) ?? null;
    }

    list() {
        return [...this.commands.values()].sort((a, b) => a.name.localeCompare(b.name));
    }

    // Returns false only for a blank line. Handler errors are reported, never thrown.
    dispatch(line, reply = () => {}) {
        let parsed;
        try {
            parsed = parseCommand(line);
        } catch (error) {
            reply(`tidak bisa dibaca: ${error.message}`);
            return true;
        }
        if (!parsed) return false;
        const command = this.find(parsed.name);
        if (!command) {
            reply(`perintah tidak dikenal: ${parsed.name}. ketik 'help'.`);
            return true;
        }
        try {
            command.handler(parsed.args, reply);
        } catch (error) {
            reply(`${command.name}: gagal (${error.message})`);
        }
        return true;
    }
}

// Commands delegate every game action to the injected context; a missing
// hook means the packet/state helper does not exist in this host yet.
function createConsoleCommands(context = {}) {
    const dispatcher = new CommandDispatcher();
    const unavailable = (name, reply) => reply(`${name}: tidak tersedia di host ini.`);

    dispatcher.register('help', (args, reply) => {
        if (args.length) {
            const command = dispatcher.find(args[0]);
            if (!command) { reply(`help ${args[0]}: perintah tidak dikenal.`); return; }
            reply(`${command.name} ${command.usage}`.trim());
            if (command.description) reply(`  ${command.description}`);
            return;
        }
        reply('perintah:');
        for (const command of dispatcher.list()) {
            const aliases = command.aliases.length ? ` (${command.aliases.join(', ')})` : '';
            reply(`  ${command.name}${aliases} ${command.usage}`.trim()
                + (command.description ? ` - ${command.description}` : ''));
        }
    }, { usage: '[command]', description: 'daftar perintah, atau detail satu perintah' });

    const status = (_args, reply) => {
        if (typeof context.getStatus !== 'function') { unavailable('status', reply); return; }
        const text = context.getStatus();
        if (Array.isArray(text)) text.forEach(line => reply(line));
        else if (text) reply(String(text));
    };
    dispatcher.register('status', status,
        { description: 'uptime server dan sesi yang sedang online', aliases: ['online'] });

    dispatcher.register('kick', (args, reply) => {
        if (!args.length) { reply('pakai: kick <charName> [alasan]'); return; }
        if (typeof context.kick !== 'function') { unavailable('kick', reply); return; }
        const result = context.kick(args[0], args.slice(1).join(' '));
        if (typeof result === 'string') reply(result);
        else reply(result ? `kick ${args[0]} diputus.` : `kick ${args[0]}: tidak ada sesi online.`);
    }, { usage: '<charName> [alasan]', description: 'putus sesi pemain yang online' });

    dispatcher.register('announce', (args, reply) => {
        const text = args.join(' ').trim();
        if (!text) { reply('pakai: announce <pesan>'); return; }
        if (typeof context.announce !== 'function') { unavailable('announce', reply); return; }
        const result = context.announce(text);
        reply(typeof result === 'string' ? result : `announce terkirim: ${text}`);
    }, { usage: '<pesan>', description: 'pesan notice ke semua sesi online' });

    dispatcher.register('additem', (args, reply) => {
        if (typeof context.addItem !== 'function') { unavailable('additem', reply); return; }
        const result = context.addItem(args);
        if (typeof result === 'string') reply(result);
    }, { usage: '[charName] <itemId|namaItem> [qty]',
         description: 'beri item lewat jalur AddItem yang sudah terverifikasi' });

    dispatcher.register('warp', (args, reply) => {
        if (typeof context.warp !== 'function') { unavailable('warp', reply); return; }
        const result = context.warp(args);
        if (typeof result === 'string') reply(result);
    }, { usage: '[charName] <mapId|scene|portal>',
         description: 'muat map atau tembak portal map saat ini' });

    return dispatcher;
}

// Attach the prompt unless the input is not a TTY. Tests pass fake streams
// with { force: true }. Returns the readline interface, or null when off.
function attachReadlineConsole({ dispatcher, input = process.stdin,
                                 output = process.stdout, prompt = PROMPT,
                                 force = false } = {}) {
    if (!dispatcher) return null;
    if (!force && !(input && input.isTTY)) return null;
    const rl = readline.createInterface({ input, output, prompt, terminal: Boolean(input && input.isTTY) });
    const writeLine = message => {
        if (input && input.isTTY && typeof output.cursorTo === 'function') {
            try {
                readline.cursorTo(output, 0);
                readline.clearLine(output, 0);
            } catch { /* best effort: plain newline below still works */ }
        }
        output.write(`${message}\n`);
    };
    rl.on('line', line => {
        dispatcher.dispatch(line, writeLine);
        rl.prompt();
    });
    rl.on('SIGINT', () => rl.prompt()); // Ctrl-C re-prompts; the host owns shutdown
    rl.prompt();
    return rl;
}

module.exports = { PROMPT, parseCommand, tokenize, CommandDispatcher,
                   createConsoleCommands, attachReadlineConsole };
