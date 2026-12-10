'use strict';

/**
 * One-shot extraction of the codec tables the Node decoder needs, from the
 * legacy emulator into static binary files under data/catalog/ (Fase 2).
 *
 * Reads, via ts-node, exactly the same objects wire_codec.cjs used to pull
 * at runtime (HevaServer static getters), validates them for shape and
 * determinism, then dumps:
 *
 *   data/catalog/codec-lookup-tables.bin     16 rows x 8192 bytes (131,072)
 *   data/catalog/codec-validation-table.bin  1024 bytes
 *   data/catalog/codec-crc-table.bin         256 bytes
 *
 * Validation performed before writing:
 *   1. Shapes: 16x8192 lookup rows, 1024-byte validation table, 256-entry
 *      CRC table whose values all fit one byte.
 *   2. Determinism: a second GameBoard built with the same seed
 *      (0xabcdef12, hevaServer.ts) produces byte-identical lookup and
 *      validation tables.
 *   3. CRC provenance: the dumped table equals the values re-parsed from
 *      the legacy text file src/res/table2.txt.
 *   4. Reload: files on disk read back equal to the in-memory objects.
 *
 * Run: node tools/catalog-gen/codec_tables_dump.cjs
 */

const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '../..');
const CATALOG = path.join(ROOT, 'data', 'catalog');
const SEED = 0xabcdef12;

let GameBoard;

const FILES = {
    lookup: 'codec-lookup-tables.bin',
    validation: 'codec-validation-table.bin',
    crc: 'codec-crc-table.bin',
};

function sha256(buffer) {
    return crypto.createHash('sha256').update(buffer).digest('hex');
}

async function legacyTables() {
    const cwd = process.cwd();
    try {
        // Legacy table loading uses a cwd-relative resource path (src/res/...).
        process.chdir(ROOT);
        require('ts-node').register({
            transpileOnly: true,
            project: path.join(ROOT, 'tsconfig.json'),
        });
        const HevaServer = require('../../legacy/ts-server/main/hevaServer').default;
        GameBoard = require('../../legacy/ts-server/controllers/obfuscation/GameBoard').default;
        await HevaServer.initTables();
        return {
            lookupTables: HevaServer.lookupTables.map(row => Buffer.from(row)),
            validationTable: Buffer.from(HevaServer.validationTable),
            crcTable: Buffer.from(HevaServer.crcTable),
        };
    } finally {
        process.chdir(cwd);
    }
}

function readCrcText() {
    const text = fs.readFileSync(path.join(ROOT, 'src', 'res', 'table2.txt'), 'utf8');
    const values = [];
    for (const line of text.split('\n')) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        if (!/^[0-9a-f]+$/i.test(trimmed) || trimmed.length > 2) {
            throw new Error(`table2.txt line is not a hex byte: ${trimmed}`);
        }
        values.push(Number.parseInt(trimmed, 16));
    }
    return Buffer.from(values);
}

(async () => {
    const legacy = await legacyTables();

    // 1. Shapes.
    if (legacy.lookupTables.length !== 16) {
        throw new Error(`expected 16 lookup rows, got ${legacy.lookupTables.length}`);
    }
    for (const row of legacy.lookupTables) {
        if (row.length !== 8192) {
            throw new Error(`lookup row length ${row.length}, expected 8192`);
        }
    }
    if (legacy.validationTable.length !== 1024) {
        throw new Error(`validation table length ${legacy.validationTable.length}, expected 1024`);
    }
    if (legacy.crcTable.length !== 256) {
        throw new Error(`crc table length ${legacy.crcTable.length}, expected 256`);
    }
    if (legacy.crcTable.some(value => value < 0 || value > 255)) {
        throw new Error('crc table values do not fit one byte');
    }

    // 2. Determinism: rebuild the board from the same seed and compare.
    const board = new GameBoard();
    board.initializeGameBoard(SEED);
    const rebuiltLookup = board.getRows();
    for (let index = 0; index < 16; index++) {
        if (Buffer.compare(Buffer.from(rebuiltLookup[index]), legacy.lookupTables[index]) !== 0) {
            throw new Error(`re-built lookup row ${index} differs`);
        }
    }
    if (Buffer.compare(Buffer.from(board.getFinalArray()), legacy.validationTable) !== 0) {
        throw new Error('re-built validation table differs');
    }

    // 3. CRC provenance: static dump equals the legacy text file.
    const crcText = readCrcText();
    if (Buffer.compare(crcText, legacy.crcTable) !== 0) {
        throw new Error('crc table differs from src/res/table2.txt');
    }

    // Dump.
    fs.mkdirSync(CATALOG, { recursive: true });
    fs.writeFileSync(path.join(CATALOG, FILES.lookup), Buffer.concat(legacy.lookupTables));
    fs.writeFileSync(path.join(CATALOG, FILES.validation), legacy.validationTable);
    fs.writeFileSync(path.join(CATALOG, FILES.crc), legacy.crcTable);

    // 4. Reload: read files back and compare with the extracted objects.
    const reloadedLookup = fs.readFileSync(path.join(CATALOG, FILES.lookup));
    if (Buffer.compare(reloadedLookup, Buffer.concat(legacy.lookupTables)) !== 0) {
        throw new Error('lookup dump reload differs');
    }
    if (Buffer.compare(fs.readFileSync(path.join(CATALOG, FILES.validation)),
                       legacy.validationTable) !== 0) {
        throw new Error('validation dump reload differs');
    }
    if (Buffer.compare(fs.readFileSync(path.join(CATALOG, FILES.crc)), legacy.crcTable) !== 0) {
        throw new Error('crc dump reload differs');
    }

    const merged = Buffer.concat([Buffer.concat(legacy.lookupTables),
                                  legacy.validationTable, legacy.crcTable]);
    console.log(`lookup-tables    ${FILES.lookup} ${reloadedLookup.length} bytes sha256=${sha256(reloadedLookup)}`);
    console.log(`validation       ${FILES.validation} ${legacy.validationTable.length} bytes sha256=${sha256(legacy.validationTable)}`);
    console.log(`crc              ${FILES.crc} ${legacy.crcTable.length} bytes sha256=${sha256(legacy.crcTable)}`);
    console.log(`all three in order: sha256=${sha256(merged)}`);
    console.log('determinism rebuilt board: identical; crc text provenance: identical; reload: identical');
})().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
