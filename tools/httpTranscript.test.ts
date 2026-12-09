import assert from 'node:assert/strict';
import test from 'node:test';
import { looksLikeHttp, httpTranscript } from './httpTranscript';

const identity = (off: number) => off / 1000;

test('looksLikeHttp mengenali request dan response; menolak protokol game', () => {
    assert.equal(looksLikeHttp(Buffer.from('GET /client/title-extras?v=x HTTP/1.1\r\n\r\n', 'latin1')), true);
    assert.equal(looksLikeHttp(Buffer.from('HTTP/1.1 200 OK\r\n\r\n', 'latin1')), true);
    assert.equal(looksLikeHttp(Buffer.from('1000620000001db40c3ce0b400460100', 'hex')), false);
    assert.equal(looksLikeHttp(Buffer.alloc(0)), false);
});

test('transkrip request: method, path, content-length, satu baris preview', () => {
    const body = '{"kind":"clock","tick":1.0}';
    const wire = Buffer.from(
        'POST /client/report HTTP/1.1\r\n' +
        'Host: 127.0.0.1:50001\r\n' +
        'Content-Length: ' + body.length + '\r\n' +
        '\r\n' + body +
        'GET /client/title-extras?v=1 HTTP/1.1\r\n' +
        'Host: x\r\n' +
        '\r\n', 'latin1');
    const lines = httpTranscript(wire, identity);
    assert.equal(lines[0], 't=    0.000 HTTP→ POST /client/report (27 B)');
    assert.match(lines[1], /^t=    0\.000 HTTP· /);
    assert.match(lines[1], /"kind":"clock"/);
    const get = lines.find(l => l.includes('GET /client/title-extras'));
    assert.ok(get, 'request kedua terparse');
    assert.match(get!, /\(0 B\)$/);
});

test('transkrip response: status line + body JSON', () => {
    const body = '{"same":true}';
    const wire = Buffer.from(
        'HTTP/1.1 200 OK\r\n' +
        'Content-Type: application/json; charset=utf-8\r\n' +
        'Content-Length: ' + body.length + '\r\n' +
        '\r\n' + body, 'latin1');
    const lines = httpTranscript(wire, identity);
    assert.equal(lines[0], 't=    0.000 HTTP← HTTP/1.1 200 OK (13 B)');
    assert.match(lines[1], /\{"same":true\}/);
});

test('header tak lengkap → berhenti dengan catatan, bukan melempar', () => {
    const lines = httpTranscript(Buffer.from('POST /x HTTP/1.1\r\nHost: y', 'latin1'), identity);
    assert.equal(lines.length, 1);
    assert.match(lines[0], /# HTTP: header tidak lengkap/);
});

test('body besar dipotong preview, bukan dicetak semua', () => {
    const body = 'x'.repeat(5000);
    const wire = Buffer.from(
        'HTTP/1.1 200 OK\r\nContent-Length: ' + body.length + '\r\n\r\n' + body, 'latin1');
    const lines = httpTranscript(wire, identity);
    const preview = lines.find(l => l.includes(' HTTP· '));
    assert.ok(preview!.length < 220, 'preview dibatasi');
    assert.match(preview!, /\+4840B\)$/);
});
