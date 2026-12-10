'use strict';

function integer(value, name, minimum, maximum) {
    if (!Number.isSafeInteger(value) || value < minimum || value > maximum) {
        throw new RangeError(`${name} must be an integer in ${minimum}..${maximum}`);
    }
    return value;
}

function packPosition({ x, y, z, heading = 0 }) {
    // Native 0x4df585..0x4df5f9: signed X19 / Y17 / Z19, heading9.
    const sx = BigInt(integer(x, 'x', -262144, 262143)) & 0x7ffffn;
    const sy = BigInt(integer(y, 'y', -65536, 65535)) & 0x1ffffn;
    const sz = BigInt(integer(z, 'z', -262144, 262143)) & 0x7ffffn;
    const rotation = BigInt(integer(heading, 'heading', 0, 511));
    const result = Buffer.alloc(8);
    result.writeBigUInt64LE(rotation | (sx << 9n) | (sz << 28n) | (sy << 47n));
    return result;
}

function unpackPosition(bytes) {
    if (!Buffer.isBuffer(bytes) || bytes.length !== 8) throw new TypeError('position must be 8 bytes');
    const packed = bytes.readBigUInt64LE();
    return {
        x: Number(BigInt.asIntN(19, packed >> 9n)),
        y: Number(BigInt.asIntN(17, packed >> 47n)),
        z: Number(BigInt.asIntN(19, packed >> 28n)),
        heading: Number(packed & 511n),
    };
}

function headingDegreesToRaw(degrees) {
    if (!Number.isFinite(degrees)) throw new TypeError('heading must be a finite number');
    // Live-verbatim (sesi-referensi t379): the original server
    // writes the MIF heading number into the packed 9-bit field unchanged --
    // Chico cannon 195.00 -> raw 195, arrow 264.00 -> 264, Tar 284.00 -> 284,
    // cannon 25.50 -> 26. The old degrees/360*512 scaling rotated every
    // spawn (195 became 277), which is why cannons faced the wrong way.
    const normalized = ((degrees % 360) + 360) % 360;
    return Math.round(normalized) % 512;
}

module.exports = { integer, packPosition, unpackPosition, headingDegreesToRaw };
