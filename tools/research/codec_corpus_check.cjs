'use strict';

/**
 * Golden-vector gate for the wire codec (Fase 2).
 *
 * Replays every recorded connection-*.c2s.bin under the artifacts root --
 * not just the interactive- runs -- through the live wire_codec decoder and
 * digests every decode result (decoded frame fields, errors, wait/skip
 * steps) into one sha256 per file plus one root digest.
 *
 * The manifest was frozen with the legacy implementation
 * (ts-node + src/main/hevaServer.ts + packetUtils.ts) BEFORE the tables
 * were decoupled; --check must reproduce it bit-for-bit with the pure
 * implementation. It also doubles as the durable regression contract for
 * any future codec change.
 *
 *   node tools/research/codec_corpus_check.cjs --artifacts PATH --freeze
 *   node tools/research/codec_corpus_check.cjs --artifacts PATH            # check
 *
 * The walk is implementation-independent by contract: frame-at-buffer-head,
 * advance whole wire frame on decode, advance one byte keeping the packet
 * index on wait/error, packet index restarting at 0 per connection file.
 */

const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { decodeFrame } = require('../../server/hevalab/common/wire_codec.cjs');

const ROOT = path.resolve(__dirname, '../..');
const MANIFEST = path.join(ROOT, 'data', 'catalog', 'codec-corpus-manifest.json');

function canonical(frame) {
    return JSON.stringify([frame.index, frame.wireBytes, frame.logicalBytes, frame.opcode,
                           frame.wireHex, frame.logicalHex, frame.bodyHex, frame.undecodedTailHex,
                           frame.paddingBytes, frame.headerHex, frame.lookupIndex, frame.shift,
                           frame.checksum]);
}

async function checkFile(relative, buffer) {
    const lines = [`F\t${relative}\n`];
    let view = buffer;
    let index = 0;
    while (view.length > 0) {
        let outcome;
        try {
            const frame = await decodeFrame(view, index);
            outcome = frame === null ? { kind: 'wait' } : { kind: 'ok', frame };
        } catch (error) {
            outcome = { kind: 'err',
                        message: error instanceof Error ? error.message : String(error) };
        }
        if (outcome.kind === 'ok') {
            lines.push(`r\tok\t${canonical(outcome.frame)}\n`);
        } else if (outcome.kind === 'wait') {
            lines.push('r\twait\n');
        } else {
            lines.push(`r\terr\t${outcome.message}\n`);
        }
        if (outcome.kind === 'ok') {
            index += 1;
            view = view.subarray(outcome.frame.wireBytes);
        } else {
            // wait (incomplete) or decode error: advance one byte, keep the
            // packet index; both implementations must fail identically here.
            view = view.subarray(1);
        }
    }
    const digest = crypto.createHash('sha256').update(lines.join('')).digest('hex');
    return { digest, okCount: index };
}

(async () => {
    const freeze = process.argv.includes('--freeze');
    const artifactsFlag = process.argv.indexOf('--artifacts');
    if (artifactsFlag === -1 || artifactsFlag + 1 >= process.argv.length) {
        throw new Error('missing --artifacts PATH');
    }
    const artifacts = path.resolve(process.argv[artifactsFlag + 1]);
    if (!fs.existsSync(artifacts)) {
        throw new Error(`artifacts root does not exist: ${artifacts}`);
    }

    const files = [];
    for (const dir of fs.readdirSync(artifacts).sort()) {
        const dirPath = path.join(artifacts, dir);
        if (!fs.statSync(dirPath).isDirectory()) continue;
        for (const name of fs.readdirSync(dirPath).sort()) {
            if (/^connection-\d+\.c2s\.bin$/.test(name)) {
                files.push([dir, name]);
            }
        }
    }

    const digests = {};
    let frames = 0;
    let bytes = 0;
    for (const [dir, name] of files) {
        const relative = `${dir}/${name}`;
        const buffer = fs.readFileSync(path.join(artifacts, dir, name));
        const outcome = await checkFile(relative, buffer);
        digests[relative] = outcome.digest;
        frames += outcome.okCount;
        bytes += buffer.length;
    }

    const rootMaterial = Object.keys(digests).sort()
        .map(file => `F\t${file}\t${digests[file]}\n`).join('');
    const root = crypto.createHash('sha256').update(rootMaterial).digest('hex');

    if (freeze) {
        fs.writeFileSync(MANIFEST, JSON.stringify({
            files: files.map(([dir, name]) => `${dir}/${name}`),
            root,
            digests,
        }, null, 2));
        console.log(`frozen ${files.length} files, ${frames} decoded frame(s), ${bytes} bytes; root=${root}`);
        return;
    }

    const frozen = JSON.parse(fs.readFileSync(MANIFEST, 'utf8'));
    let mismatches = 0;
    for (const file of Object.keys(digests)) {
        if (!(file in frozen.digests)) {
            mismatches++;
            console.error(`NEW FILE ${file}`);
        } else if (digests[file] !== frozen.digests[file]) {
            mismatches++;
            console.error(`MISMATCH ${file}: frozen=${frozen.digests[file]} current=${digests[file]}`);
        }
    }
    for (const file of Object.keys(frozen.digests)) {
        if (!(file in digests)) {
            mismatches++;
            console.error(`MISSING ${file}`);
        }
    }
    if (root !== frozen.root) {
        mismatches++;
        console.error(`ROOT MISMATCH frozen=${frozen.root} current=${root}`);
    }
    if (mismatches) {
        console.error(`corpus check FAILED: ${mismatches} diff(s) over ${Object.keys(digests).length} files`);
        process.exit(1);
    }
    console.log(`corpus check OK: ${Object.keys(digests).length} files, ${frames} decoded frame(s), ${bytes} bytes; root=${root}`);
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
