'use strict';

const { integer } = require('./util.cjs');
function logicalFrame({ proto, body }) {
    integer(proto, 'proto', 1, 0x3ff);
    if (!Buffer.isBuffer(body) || body.length + 6 > 4095) throw new RangeError('invalid lab body size');
    const frame = Buffer.alloc(body.length + 6);
    frame.writeUInt16LE(frame.length);
    frame.writeUInt16LE(proto, 2);
    body.copy(frame, 6);
    return frame;
}

/**
 * S2C obfuscation + writer from the pure codec module (Fase 2c); no legacy
 * boot. encodePackets stubs Math.random like the fixture generator.
 */
const codec = require('../wire_tables.cjs');

const { ProtocolWriter } = codec;

async function encodePackets(packets) {
    // Invoked by the CLI/tests/worker; same construction as the fixture
    // generator: stubbed randoms, logical validation, obfuscated wire.
    const savedRandom = Math.random;
    try {
        Math.random = () => 0; // Stable fixture random fields, not a live codec policy.
        return Buffer.concat(packets.map(packet => {
            logicalFrame(packet); // Reject oversized/malformed input before encoding.
            const writer = new ProtocolWriter(packet.proto);
            writer.writeBytes([...packet.body]);
            return writer.getBuffer();
        }));
    } finally {
        Math.random = savedRandom;
    }
}

module.exports = { logicalFrame, codec, encodePackets };
