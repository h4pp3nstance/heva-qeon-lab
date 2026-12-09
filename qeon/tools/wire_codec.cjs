'use strict';

const path = require('node:path');
const readline = require('node:readline');

// Static tables + pure deobfuscation (Fase 2); see wire_tables.cjs.
const codec = require('./wire_tables.cjs');

const MAX_WIRE_BYTES = 65535;
/**
 * Decode only the first C2S frame; the caller owns buffering and packet indices.
 * Returns Promise<null> for an incomplete frame and rejects invalid input.
 * The 12-bit size before subtracting the 3-bit tail count is treated as wire
 * length. This matches the captured 19-, 17-, and 11-byte Qeon requests; it is
 * not yet a proven framing contract for every opcode/client state.
 * Input is capped at 65535 bytes, including any following buffered frames.
 */
async function decodeFrame(buffer, index) {
    if (!Buffer.isBuffer(buffer)) throw new TypeError('buffer must be a Buffer');
    if (!Number.isSafeInteger(index) || index < 0) {
        throw new TypeError('index must be a non-negative safe integer');
    }
    if (buffer.length > MAX_WIRE_BYTES) throw new RangeError('input exceeds 65535 bytes');
    if (buffer.length < 5) return null;

    const header = Buffer.from(buffer.subarray(0, 5));
    if (!codec.deobfuscateClientPacketHeader(header, index)) {
        throw new Error(`invalid packet header for index ${index}`);
    }
    const masked = header.readUInt32LE(1);
    const wireBytes = header.readUInt16LE(0) & 0xfff;
    const paddingBytes = masked >>> 29;
    const logicalBytes = wireBytes - paddingBytes;
    if (wireBytes < 6 || wireBytes > MAX_WIRE_BYTES || logicalBytes < 6 || logicalBytes > wireBytes) {
        throw new RangeError(`invalid frame sizes: wire=${wireBytes}, logical=${logicalBytes}`);
    }
    // The legacy decoder accepts some truncated zero-valued payloads. Do not
    // invoke it until the complete announced wire frame (including tail) exists.
    if (buffer.length < wireBytes) return null;

    const wire = buffer.subarray(0, wireBytes);
    const transformed = Buffer.from(wire);
    header.copy(transformed);
    // The legacy routine compares a payload-loop temporary instead of the
    // rolling header checksum when logical size is exactly six. Reconstruct
    // this bodyless case here, then validate the same CRC below.
    const decoded = logicalBytes === 6 ? Buffer.alloc(6) :
        codec.deobfuscateClientPacket(transformed);
    if (logicalBytes === 6) {
        decoded.writeUInt16LE(6);
        decoded.writeUInt16LE((header.readUInt32LE(0) >>> 12) & 0x3ff, 2);
    }
    if (!decoded) throw new Error('packet checksum mismatch');
    if (decoded.length < logicalBytes || decoded.readUInt16LE(0) !== logicalBytes) {
        throw new Error('packet logical length mismatch');
    }

    let checksum = 0;
    for (const byte of header) checksum = codec.tables.crc[checksum ^ byte];
    for (const byte of decoded.subarray(6, logicalBytes)) {
        checksum = codec.tables.crc[checksum ^ byte];
    }
    if (checksum !== wire[5]) throw new Error('packet checksum mismatch');

    return {
        index,
        wireBytes,
        logicalBytes,
        opcode: decoded.readUInt16LE(2),
        wireHex: wire.toString('hex'),
        logicalHex: decoded.subarray(0, logicalBytes).toString('hex'),
        bodyHex: decoded.subarray(6, logicalBytes).toString('hex'),
        undecodedTailHex: wire.subarray(logicalBytes).toString('hex'),
        paddingBytes,
        headerHex: header.toString('hex'),
        lookupIndex: (masked >>> 14) & 0x7ff,
        shift: (masked >>> 25) & 0xf,
        checksum,
        checksumValid: true,
    };
}

async function main() {
    const lines = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
    for await (const line of lines) {
        let result;
        try {
            const request = JSON.parse(line);
            if (!request || typeof request !== 'object' || Array.isArray(request)) {
                throw new TypeError('request must be an object with hex and index');
            }
            if (typeof request.hex !== 'string' || request.hex.length % 2 !== 0 || !/^[0-9a-f]*$/i.test(request.hex)) {
                throw new TypeError('hex must be an even-length hexadecimal string');
            }
            if (request.hex.length > MAX_WIRE_BYTES * 2) throw new RangeError('input exceeds 65535 bytes');
            const frame = await decodeFrame(Buffer.from(request.hex, 'hex'), request.index);
            result = { ok: true, frame };
        } catch (error) {
            result = { ok: false, error: error instanceof Error ? error.message : String(error) };
        }
        process.stdout.write(`${JSON.stringify(result)}\n`);
    }
}

module.exports = { decodeFrame };

if (require.main === module) {
    main().catch(error => {
        console.error(error);
        process.exitCode = 1;
    });
}
