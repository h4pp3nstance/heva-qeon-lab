'use strict';

const assert = require('node:assert/strict');
const { PassThrough } = require('node:stream');
const { test } = require('node:test');
const { parseCommand, CommandDispatcher, createConsoleCommands,
        attachReadlineConsole } = require('../server/hevalab/common/console_commands.cjs');

test('parseCommand strips one leading prefix and lowercases the name', () => {
    assert.deepEqual(parseCommand('status'), { name: 'status', args: [] });
    assert.deepEqual(parseCommand('.status'), { name: 'status', args: [] });
    assert.deepEqual(parseCommand('/KICK teste alasan dia'),
        { name: 'kick', args: ['teste', 'alasan', 'dia'] });
});

test('parseCommand groups quoted strings', () => {
    assert.deepEqual(parseCommand('announce "halo dunia" sekarang'),
        { name: 'announce', args: ['halo dunia', 'sekarang'] });
    assert.deepEqual(parseCommand("additem teste 'cu HP Potion' 3"),
        { name: 'additem', args: ['teste', 'cu HP Potion', '3'] });
});

test('parseCommand returns null for blank lines and throws on bad quotes', () => {
    assert.equal(parseCommand(''), null);
    assert.equal(parseCommand('   '), null);
    assert.throws(() => parseCommand('announce "tidak ditutup'), /unbalanced quote/);
});

test('dispatcher replies through the callback and never throws on bad input', () => {
    const dispatcher = new CommandDispatcher();
    dispatcher.register('boom', () => { throw new Error('rusak'); });
    const replies = [];
    const reply = msg => replies.push(msg);
    assert.equal(dispatcher.dispatch('', reply), false);
    assert.equal(dispatcher.dispatch('ngawur', reply), true);
    assert.match(replies.at(-1), /tidak dikenal/);
    assert.equal(dispatcher.dispatch('boom', reply), true);
    assert.match(replies.at(-1), /boom: gagal \(rusak\)/);
    dispatcher.dispatch('announce "x', reply);
    assert.match(replies.at(-1), /tidak bisa dibaca/);
});

test('console commands delegate to the injected context', () => {
    const calls = [];
    const context = {
        getStatus: () => ['uptime 00:01 sesi online: 1', '  conn 2 teste map 97'],
        kick: (name, reason) => { calls.push(['kick', name, reason]); return `kick ${name} diputus.`; },
        announce: text => { calls.push(['announce', text]); return `announce terkirim: ${text}`; },
        addItem: args => { calls.push(['additem', args]); return 'additem ok'; },
        warp: args => { calls.push(['warp', args]); return 'warp ok'; },
    };
    const dispatcher = createConsoleCommands(context);
    const replies = [];
    const reply = msg => replies.push(msg);

    dispatcher.dispatch('help', reply);
    assert.match(replies.join('\n'), /additem/);
    dispatcher.dispatch('/online', reply);
    assert.match(replies.at(-1), /conn 2 teste/);
    dispatcher.dispatch('kick teste sudah malam', reply);
    assert.deepEqual(calls.at(-1), ['kick', 'teste', 'sudah malam']);
    dispatcher.dispatch('announce "restart 5 menit"', reply);
    assert.deepEqual(calls.at(-1), ['announce', 'restart 5 menit']);
    dispatcher.dispatch('additem teste cu_HPPotion_Lower 3', reply);
    assert.deepEqual(calls.at(-1), ['additem', ['teste', 'cu_HPPotion_Lower', '3']]);
    dispatcher.dispatch('warp pirke', reply);
    assert.deepEqual(calls.at(-1), ['warp', ['pirke']]);
});

test('missing context hooks report unavailable instead of inventing packets', () => {
    const dispatcher = createConsoleCommands({});
    const replies = [];
    const reply = msg => replies.push(msg);
    for (const line of ['status', 'kick teste', 'announce halo', 'additem x', 'warp pirke']) {
        dispatcher.dispatch(line, reply);
    }
    assert.equal(replies.filter(msg => /tidak tersedia/.test(msg)).length, 5);
});

test('attachReadlineConsole stays off a non-TTY stdin', () => {
    const input = new PassThrough();
    const output = new PassThrough();
    const rl = attachReadlineConsole({ dispatcher: createConsoleCommands({}), input, output });
    assert.equal(rl, null);
});

test('attachReadlineConsole dispatches lines when forced (tests/fake streams)', async () => {
    const input = new PassThrough();
    const output = new PassThrough();
    let text = '';
    output.on('data', chunk => { text += chunk.toString(); });
    const seen = [];
    const dispatcher = createConsoleCommands({
        getStatus: () => { seen.push('status'); return 'uptime ok'; },
    });
    const rl = attachReadlineConsole({ dispatcher, input, output, force: true });
    assert.ok(rl);
    input.write('status\n');
    input.end();
    await new Promise(resolve => rl.once('close', resolve));
    assert.deepEqual(seen, ['status']);
    assert.match(text, /HEVA> /);
    assert.match(text, /uptime ok/);
});
