'use strict';

/**
 * Static codec tables + the pure deobfuscation routines (Fase 2).
 *
 * Replaces the legacy path (ts-node + src/main/hevaServer.ts +
 * src/network/packetUtils.ts) that wire_codec.cjs used to boot at runtime
 * just for HevaServer's static tables. The three tables are frozen binaries
 * under qeon/catalog/ (see codec_tables_dump.cjs for the extraction and its
 * validation), and the two routines below are byte-faithful ports of
 * packetUtils.deobfuscateClientPacketHeader / deobfuscateClientPacket --
 * quirks included:
 *
 *   - the header routine's `packetIndex` is masked to 9 bits and consumed
 *     incremented, mirroring the TS exactly;
 *   - the packet routine's header loop declares its own `xorByte`, so the
 *     outer one stays 0 for a six-byte logical packet;
 *   - the payload loop's `cursor` never advances, so the table offset is
 *     `currentByte + ((shift & 0xf) - lookupTableIndex)`.
 *
 * Validation is external: qeon/tools/codec_corpus_check.cjs replays every
 * recorded connection-*.c2s.bin through both implementations and requires
 * identical results.
 */

const fs = require('node:fs');
const path = require('node:path');

function findRepoRoot(start) {
    let cur = start;
    for (;;) {
        if (fs.existsSync(path.join(cur, 'package.json'))
            && (fs.existsSync(path.join(cur, 'qeon', 'catalog'))
                || fs.existsSync(path.join(cur, 'data', 'catalog'))
                || fs.existsSync(path.join(cur, 'server', 'hevalab')))) {
            return cur;
        }
        const parent = path.dirname(cur);
        if (parent === cur) return path.resolve(start, '..');
        cur = parent;
    }
}

function catalogDir() {
    if (process.env.HEVALAB_DATA) {
        return path.join(path.resolve(process.env.HEVALAB_DATA), 'catalog');
    }
    const repo = process.env.HEVALAB_REPO
        ? path.resolve(process.env.HEVALAB_REPO)
        : findRepoRoot(__dirname);
    const postMove = path.join(repo, 'data', 'catalog');
    if (fs.existsSync(path.join(postMove, 'codec-lookup-tables.bin'))) {
        return postMove;
    }
    return path.resolve(__dirname, '../catalog');
}

const CATALOG = catalogDir();
const LOOKUP_ROWS = 16;
const LOOKUP_ROW_BYTES = 8192;
const VALIDATION_BYTES = 1024;
const CRC_BYTES = 256;

const lookup = fs.readFileSync(path.join(CATALOG, 'codec-lookup-tables.bin'));
const validation = fs.readFileSync(path.join(CATALOG, 'codec-validation-table.bin'));
const crc = fs.readFileSync(path.join(CATALOG, 'codec-crc-table.bin'));

if (lookup.length !== LOOKUP_ROWS * LOOKUP_ROW_BYTES) {
    throw new Error(`codec-lookup-tables.bin is ${lookup.length} bytes, expected ${LOOKUP_ROWS * LOOKUP_ROW_BYTES}`);
}
if (validation.length !== VALIDATION_BYTES) {
    throw new Error(`codec-validation-table.bin is ${validation.length} bytes, expected ${VALIDATION_BYTES}`);
}
if (crc.length !== CRC_BYTES) {
    throw new Error(`codec-crc-table.bin is ${crc.length} bytes, expected ${CRC_BYTES}`);
}

function lookupByte(row, offset) {
    return lookup[row * LOOKUP_ROW_BYTES + offset];
}

/**
 * Port of packetUtils.obfuscateServerPacket. Obfuscates a plain logical S2C
 * frame (namespace header: 2-byte length, 2-byte proto, 2 zero bytes) in
 * place, exactly like the legacy routine: header bit shuffling, crc-table
 * rolling XOR, and lookup-table XOR phases, including its quirks (the
 * header phase XORs tempBuffer's byte0 twice; complex-value masks are
 * preserved as-is). Reads Math.random once per call for the two keyed
 * values -- the callers (fixtures/tests) stub it to 0 for determinism;
 * this is not a live codec policy. Returns 0 when the logical sizes are
 * out of range, like the legacy function.
 */
function obfuscateServerPacket(packetData) {
    const randomBits = Math.floor(Math.random() * 512);
    const randomShifted = Math.floor(Math.random() * 16);

    const packetSize = packetData.readUInt16LE(0);
    const secondField = packetData.readUInt16LE(2);

    if (secondField > 0x3FF || packetSize > 4095) {
        return 0;
    }

    const tempBuffer = Buffer.alloc(5);
    tempBuffer.writeUInt32LE(0, 0);

    const lookupOffset = ((randomShifted & 0xF) << 11 | randomBits & 0x7FF) << 14;
    const headerChecksum = ((randomShifted + randomBits) & 0xF) << 29;
    const headerValue = (tempBuffer.readUInt32LE(1) & 0x3FFF) | headerChecksum | lookupOffset;
    tempBuffer.writeUInt32LE(headerValue >>> 0, 1);

    const transformedHeader = (tempBuffer.readUInt32LE(0) & 0xFFC00000) | (packetSize & 0xFFF) | ((secondField & 0x3FF) << 12);

    tempBuffer.writeUInt32LE(transformedHeader >>> 0, 0);

    packetData[4] = (packetData[4] & 0xE0) | ((transformedHeader & 7) << 2) | ((headerValue >> 27) & 3);

    const complexValue = (packetData.readUInt32LE(0) & 0xC70038) |
                         ((transformedHeader & 0x38 |
                          ((transformedHeader & 0x3C0000 | (headerValue >> 7) & 0x1C00000) >> 9)) >> 3) |
                         (4 * ((headerValue & 0x6000000) |
                          (4 * (transformedHeader & 0x38000 |
                           (8 * (transformedHeader & 0x1C0 |
                            (32 * (transformedHeader & 0x7000 |
                             ((transformedHeader & 0xFFFFFE00) << 8)))))))));
    packetData.writeUInt32LE(complexValue >>> 0, 0);

    // First phase: the five header bytes.
    let rollingXor = 0;
    for (let i = 0; i < 5; i++) {
        rollingXor = crc[rollingXor ^ tempBuffer[i]];
        packetData[i] ^= lookupByte(i, randomBits << 2);
    }

    // Second phase: the remaining logical bytes.
    if (packetSize > 6) {
        let remainingBytes = packetSize - 6 & 0xffff;
        let currentByte = 6;

        do {
            rollingXor = crc[rollingXor ^ packetData[currentByte]];

            const lookupIndex = (currentByte + (randomBits - 0) + (randomShifted & 0x8000000f) - randomBits) & 0xF;
            const offsetIndex = (currentByte + (randomBits - 0)) & 0x7FF;

            packetData[currentByte] ^= lookupByte(lookupIndex, offsetIndex << 2);

            currentByte++;
            remainingBytes--;
        } while (remainingBytes != 0);
    }

    packetData[4] = (packetData[4] & 0x1F) | ((headerValue >> 17) << 5);

    const finalComplexValue = (packetData.readUInt32LE(0) & 0xFF38FFC7) |
                             ((headerValue & 0x1800000 |
                              (((0x700000) & headerValue |
                               (headerValue >> 7) & 0x380) >> 3)) >> 1);
    packetData.writeUInt32LE(finalComplexValue >>> 0, 0);
    packetData[5] = rollingXor;

    return packetData;
}

/**
 * Minimal port of the BufferWriter + HevaProtocolWriter pair the reply
 * builder needs: logical header (length 0 placeholder, proto id, two zero
 * bytes) plus byte payloads, then getBuffer() writes the real length into
 * the first two bytes and obfuscates the frame. Only the writer methods the
 * builder uses are kept (writeUInt16, writeBytes, writeByte, buffer).
 */
class ProtocolWriter {
    constructor(protocolID) {
        this.chunks = [];
        this.writeUInt16(0);
        this.writeUInt16(protocolID);
        this.writeUInt16(0);
    }

    get buffer() {
        return Buffer.concat(this.chunks);
    }

    writeByte(value) {
        const buffer = Buffer.alloc(1);
        buffer.writeUInt8(value);
        this.chunks.push(buffer);
    }

    writeBytes(values) {
        const buffer = Buffer.alloc(values.length);

        for (let i = 0; i < values.length; i++) {
            buffer.writeUInt8(values[i], i);
        }
        this.chunks.push(buffer);
    }

    writeUInt16(value) {
        const buffer = Buffer.alloc(2);
        buffer.writeUInt16LE(value);
        this.chunks.push(buffer);
    }

    writeUInt32(value) {
        const buffer = Buffer.alloc(4);
        buffer.writeUInt32LE(value);
        this.chunks.push(buffer);
    }

    getBuffer() {
        const buffer = Buffer.from(this.buffer);
        const length = buffer.length;
        buffer[0] = length & 0xFF;
        buffer[1] = (length >> 8) & 0xFF;
        const obfuscated = obfuscateServerPacket(buffer);
        return typeof obfuscated === "number" ? buffer : obfuscated;
    }
}

/**
 * Port of packetUtils.deobfuscateClientPacketHeader. Deobfuscates the first
 * 5 bytes in place from the validation table (connection index) plus the
 * first five lookup rows. Returns the mutated packetData, or undefined when
 * the header does not validate (the legacy console.error chatter is not
 * reproduced; callers only branch on truthiness either way).
 */
function deobfuscateClientPacketHeader(packetData, packetIndex) {
    let packetHeader = packetData.readUInt32LE(0);
    let xorByte = packetData.readUint8(4);

    packetIndex &= 0x1FF;

    let transformedBits = ((packetHeader & 0x38) << 2 | xorByte & 0x1C) * 2;
    let maskedBits = (packetHeader >> 3) & 0x1800000;

    const extractedBits = Buffer.alloc(4);
    extractedBits.writeUIntLE((((transformedBits | (packetHeader & 0xE00)) << 11) & 0xFFFFFF)
                              | (maskedBits & 0xFFFFFF), 1, 3);
    let headerChecksum = maskedBits >> 24;

    let lookupIndex = validation.readUInt16LE(packetIndex * 2) & 0x7FF;

    packetIndex += 1;

    if (lookupIndex != (((transformedBits | packetHeader & 0xe00) << 0xb | maskedBits) >> 0xe)) {
        // Diagnostic chatter kept from the legacy decoder; the CLI test
        // asserts this text reaches stderr for a wrong packet index.
        console.error("Lookup index mismatch", packetIndex, lookupIndex,
                      ((transformedBits | packetHeader & 0xe00) << 0xb | maskedBits) >> 0xe);
        return undefined;
    }

    for (let i = 0; i < 5; i++) {
        packetData[i] ^= lookupByte(i, lookupIndex << 2);
    }

    packetHeader = packetData.readUInt32LE(0);
    packetHeader = (packetHeader >> 2 & 0xe00000 | packetHeader & 0x1c0000) >> 9 | packetHeader & 0x1c0;
    maskedBits = packetData.readUint8(4) << 4;
    transformedBits = packetHeader >> 6;

    extractedBits.writeUIntLE(((packetHeader >> 0xe) & 0xFFFFFF)
                              | ((maskedBits >> 8) & 0xFFFFFF) & 0xfffffe
                              | extractedBits.readUIntLE(1, 3), 1, 3);

    packetHeader = packetData.readUInt32LE(0);
    lookupIndex = (((packetData[4] & 3) << 0xb | packetHeader & 0xffff8000) << 8
                   | packetHeader & 0x600000) << 6;
    headerChecksum = ((lookupIndex >> 24) & 0xFF) | headerChecksum;

    maskedBits = transformedBits | maskedBits & 0xe00;
    extractedBits.writeUIntLE(transformedBits, 0, 1);

    if ((((maskedBits < 0x1001) && (5 < maskedBits - (lookupIndex >>> 29)))
         && (((packetIndex + (lookupIndex >>> 29) ^ lookupIndex >>> 25) & 0xF) == 0))) {
        packetData.writeUInt32LE(((packetHeader >> 10 & 0x3C0000) | ((packetHeader & 7) << 15)
                                  | extractedBits.readUInt32LE(0) | (packetHeader & 0x7000)) >>> 0, 0);
        packetData.writeUInt8(headerChecksum, 4);
        return packetData;
    }

    return undefined;
}

/**
 * Port of packetUtils.deobfuscateClientPacket. Deobfuscates the payload
 * body (6..logicalBytes) from the lookup rows and the rolling crc table.
 * Returns a fresh buffer, or undefined on checksum mismatch.
 */
function deobfuscateClientPacket(packetData) {
    const deobfuscatedPacket = Buffer.alloc(packetData.length);

    let packetHeader = packetData.readUInt32LE(0);
    let maskedHeader = packetData.readUInt32LE(1);
    const packetSize = (packetData.readUInt16LE(0) & 0xFFF);
    const extractedValue = packetSize - (maskedHeader >>> 29);

    let xorByte = 0;
    let rollingXor = 0;

    const lookupTableIndex = maskedHeader >> 14 & 0x7FF;

    for (let i = 0; i < 5; i++) {
        // The TS shadows its outer xorByte here; the outer one stays 0 for
        // a six-byte logical packet.
        const headerXor = crc[packetData[i] ^ rollingXor];
        rollingXor = headerXor;
    }

    if (extractedValue > 6) {
        let remainingBytes = (extractedValue & 0xffff) - 6 & 0xffff;
        let currentByte = 6;

        let cursor = 0;
        do {
            const offset = currentByte + (lookupTableIndex - cursor)
                + ((maskedHeader >> 25 & 0xf) - lookupTableIndex);

            const lookupIndex = ((currentByte + (lookupTableIndex - cursor)) & 0x7ff) * 4;
            const tablePos = offset & 0xf;

            deobfuscatedPacket[currentByte] = packetData[currentByte] ^ lookupByte(tablePos, lookupIndex);

            xorByte = crc[deobfuscatedPacket[currentByte] ^ rollingXor];
            rollingXor = xorByte;

            currentByte++;
            remainingBytes--;
        } while (remainingBytes != 0);
    }

    if (xorByte == packetData[5]) {
        deobfuscatedPacket.writeUInt16LE(((packetHeader >> 0xc) & 0xFFFF) & 0x3ff, 2);
        deobfuscatedPacket.writeInt16LE(extractedValue, 0);

        return deobfuscatedPacket;
    }

    return undefined;
}

module.exports = {
    tables: { lookup, validation, crc },
    LOOKUP_ROWS,
    LOOKUP_ROW_BYTES,
    deobfuscateClientPacketHeader,
    deobfuscateClientPacket,
    obfuscateServerPacket,
    ProtocolWriter,
    crcValue: byte => crc[byte],
};
