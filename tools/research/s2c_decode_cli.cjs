#!/usr/bin/env node
/**
 * Decode lab S2C wire captures for the Qeon tooling (TOOLING.md Level A/B).
 *
 * Modes (one JSON result per input, JSONL on stdout):
 *   node qeon/tools/s2c_decode_cli.cjs --hex <hex> [--hex <hex> ...]
 *   node qeon/tools/s2c_decode_cli.cjs --hexfile PATH      (whitespace/comma separated hex)
 *   node qeon/tools/s2c_decode_cli.cjs --binfile PATH      (raw wire bytes, one stream)
 *   node qeon/tools/s2c_decode_cli.cjs --stdin             (JSONL {"id":N,"hex":"..."} or plain hex lines)
 *   node qeon/tools/s2c_decode_cli.cjs --selftest          (decode the version fixture reply)
 *
 * Result shape:
 *   {"id":N|null,"source":"hex|hexfile|binfile|stdin|selftest","bytes":B,
 *    "decoded_bytes":D,"undecodable_at":null|off,"frames":[
 *      {"proto":22,"proto_hex":"0x16","size":3135,"body_hex":"<preview>",
 *       "body_bytes":3129,"truncated":true|null,"summary":{...}|null}]}
 *
 * The decoder is tools/s2cDecode.ts fed by the static tables in qeon/catalog
 * exactly like tools/decode-pcap.ts and qeon/tests/server_replies.test.cjs. The
 * session key defaults to the lab key (useSeed(null)); --seed overrides it.
 *
 * "summary" parses the documented lab layouts for 0x16 subtypes 3/4 (wallet +
 * 24-byte item entries) and 0x50 (effect frame) so run digests can describe
 * replies without agents writing new parsers (catatan riset: kantung cash / pakai item).
 */
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const readline = require('node:readline');
const { parseArgs } = require('node:util');

const REPO = path.resolve(__dirname, '..', '..'); // repository root (tools/research depth)
const ROOT = fs.existsSync(path.join(REPO, 'data', 'catalog'))
  ? path.join(REPO, 'data') // content root post-move
  : path.join(REPO, 'qeon'); // legacy content root pre-move

function fail(message, code = 2) {
  process.stderr.write(`s2c_decode_cli: ${message}\n`);
  process.exit(code);
}

let parsed;
try {
  parsed = parseArgs({
    options: {
      hex: { type: 'string', multiple: true },
      hexfile: { type: 'string' },
      binfile: { type: 'string' },
      stdin: { type: 'boolean', default: false },
      selftest: { type: 'boolean', default: false },
      seed: { type: 'string' },
      'body-max': { type: 'string', default: '64' },
      full: { type: 'boolean', default: false },
    },
    allowPositionals: false,
  });
} catch (error) {
  fail(error.message);
}

// The session decoder (tools/s2cDecode.ts) is TypeScript; the static tables
// it reads live in qeon/catalog via the pure codec module (Fase 2c) — no
// legacy server boot needed.
process.chdir(REPO);
if (!require.extensions['.ts']) {
  require('ts-node').register({ transpileOnly: true, project: path.join(REPO, 'tsconfig.json') });
}
const { useSeed, decodeServerPacket } = require(path.join(REPO, 'legacy', 'ts-tools', 's2cDecode.ts'));

const BODY_CAP = parsed.values.full ? Infinity : Math.max(0, Number(parsed.values['body-max']) || 64);

function bodyView(body) {
  const slice = BODY_CAP === Infinity ? body : body.subarray(0, BODY_CAP);
  return {
    body_hex: slice.toString('hex'),
    body_bytes: body.length,
    truncated: slice.length < body.length,
  };
}

// Domain summary for the pembanding summon/possession frame family lives in
// tools/s2cDomain.ts (shared with tools/decode-pcap.ts) — reused here, not duplicated.
const { summarizeS2C } = require(path.join(REPO, 'legacy', 'ts-tools', 's2cDomain.ts'));

/** Parse the documented lab layouts; null when there is no contract to apply. */
function summarize(proto, body) {
  if (proto === 0x16 && body.length >= 1) {
    const subtype = body[0];
    if (subtype === 3 || subtype === 4) {
      const entries = Math.max(0, Math.floor((body.length - 9) / 24));
      const items = [];
      for (let i = 0; i < Math.min(entries, 130) && items.length < 12; i++) {
        const off = 9 + i * 24;
        if (off + 24 > body.length) break;
        const key = body.readBigUInt64LE(off);
        if (key === 0n) continue;
        items.push({
          slot: i,
          type: Number(key & 0x3fn),
          content: Number((key >> 6n) & 0x3fffn),
          count: Number((key >> 20n) & 0xffffffffn),
          value8_hex: body.readUInt32LE(off + 8).toString(16),
        });
      }
      const summary = { subtype, entries, items };
      if (subtype === 3 && body.length >= 9) summary.wallet = body.readBigUInt64LE(1).toString();
      return summary;
    }
    return { subtype };
  }
  if (proto === 0x50 && body.length >= 7) {
    return {
      actor_id: body.readUInt16LE(0),
      type: body[2],
      content: body.readUInt16LE(3),
      container: body[5],
      slot: body[6],
    };
  }
  return summarizeS2C(proto, body);
}

function decodeWire(wire, id, source, candidates) {
  const frames = [];
  let offset = 0;
  let undecodable = null;
  while (offset < wire.length) {
    const packet = decodeServerPacket(wire, offset, candidates);
    if (!packet) {
      undecodable = offset;
      break;
    }
    frames.push({
      proto: packet.proto,
      proto_hex: `0x${packet.proto.toString(16)}`,
      size: packet.size,
      ...bodyView(packet.body),
      summary: summarize(packet.proto, packet.body),
    });
    offset += packet.size;
  }
  return { id, source, bytes: wire.length, decoded_bytes: offset, undecodable_at: undecodable, frames };
}

function emit(result) {
  process.stdout.write(`${JSON.stringify(result)}\n`);
}

function wireFromHex(text, label) {
  const clean = text.trim();
  if (!clean || clean.length % 2 !== 0 || !/^[0-9a-fA-F]+$/.test(clean)) {
    throw new Error(`invalid hex for ${label}: ${JSON.stringify(clean.slice(0, 40))}`);
  }
  return Buffer.from(clean, 'hex');
}

function wireFromHexOrExit(text, label) {
  try {
    return wireFromHex(text, label);
  } catch (error) {
    fail(error.message);
  }
}

function hexTokens(text) {
  return text.split(/[\s,]+/).filter(Boolean);
}

function selftest(candidates) {
  const fixture = path.join(ROOT, 'fixtures', 'version-handshake.json');
  const raw = JSON.parse(fs.readFileSync(fixture, 'utf8'));
  const steps = Array.isArray(raw) ? raw : [raw];
  const wire = Buffer.from(steps[0].response_hex, 'hex');
  const result = decodeWire(wire, null, 'selftest', candidates);
  emit(result);
  if (result.undecodable_at !== null || result.frames.length === 0 || result.frames[0].proto !== 0x08) {
    fail('selftest failed: version reply did not decode to proto 0x08', 1);
  }
}

async function main() {
  // Tables load synchronously from qeon/catalog (pure codec module); nothing
  // to await here -- initTables was the legacy boot, dropped in Fase 2c.
  let seed = null;
  if (parsed.values.seed !== undefined) {
    seed = Number(parsed.values.seed);
    if (!Number.isFinite(seed)) fail(`invalid --seed: ${parsed.values.seed}`);
  }
  const candidates = useSeed(seed);

  const modes = [
    (parsed.values.hex || []).length > 0,
    parsed.values.hexfile !== undefined,
    parsed.values.binfile !== undefined,
    parsed.values.stdin,
    parsed.values.selftest,
  ].filter(Boolean).length;
  if (modes === 0) fail('no input: use --hex/--hexfile/--binfile/--stdin/--selftest');
  if (modes > 1) fail('choose exactly one input mode'); // --hex may repeat

  if (parsed.values.selftest) {
    selftest(candidates);
    return;
  }

  if (parsed.values.hex) {
    for (const text of parsed.values.hex) {
      emit(decodeWire(wireFromHexOrExit(text, '--hex'), null, 'hex', candidates));
    }
    return;
  }

  if (parsed.values.hexfile !== undefined) {
    const tokens = hexTokens(fs.readFileSync(parsed.values.hexfile, 'utf8'));
    if (tokens.length === 0) fail('--hexfile has no hex tokens');
    for (const [index, text] of tokens.entries()) {
      emit(decodeWire(wireFromHexOrExit(text, `--hexfile[${index}]`), index, 'hexfile', candidates));
    }
    return;
  }

  if (parsed.values.binfile !== undefined) {
    const wire = fs.readFileSync(parsed.values.binfile);
    emit(decodeWire(wire, null, 'binfile', candidates));
    return;
  }

  // --stdin: stay alive as a worker; one result per request line.
  const rl = readline.createInterface({ input: process.stdin, terminal: false });
  let fallbackId = 0;
  for await (const line of rl) {
    const text = line.trim();
    if (!text) continue;
    let id = null;
    let hex = text;
    if (text.startsWith('{')) {
      let request;
      try {
        request = JSON.parse(text);
      } catch (error) {
        emit({ id: null, error: `invalid JSON request: ${error.message}` });
        continue;
      }
      id = request.id === undefined ? null : request.id;
      hex = request.hex;
      if (typeof hex !== 'string') {
        emit({ id, error: 'request requires a hex string' });
        continue;
      }
    } else {
      id = fallbackId++;
    }
    try {
      emit(decodeWire(wireFromHex(hex, `stdin[${id}]`), id, 'stdin', candidates));
    } catch (error) {
      emit({ id, error: error.message });
    }
  }
}

main().catch((error) => fail(error.stack || String(error), 1));
