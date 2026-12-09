# S->C Packet Decode — Solved

Status 2026-10-16: **the server→client direction now decodes from a capture.**
Implementation: `tools/s2cDecode.ts`, used by `tools/decode-pcap.ts` (both
directions are decoded by default, no flag needed).

Reproduce:

```bash
npx ts-node -r tsconfig-paths/register --transpile-only tools/decode-pcap.ts --calibrate
npx ts-node -r tsconfig-paths/register --transpile-only tools/decode-pcap.ts --roundtrip
```

`--calibrate` asserts that the model reproduces the lab encoder byte for byte
(header + body + checksum) and that the session key really changes the tables.
`--roundtrip` runs the whole pipeline (pcap → reassembly → framing → decode) on
100 packets: 60 synthetic plus **40 packets taken from `src/res/tutorialBurst.json`
and `src/res/townBurst.json`** — the recorded live data committed in this repo.
Current results: `calibrate: OK`, `roundtrip: OK (100/100)`, ~2 ms per packet.

## Why the old helper failed

`deobfuscateServerPacket` (`src/network/packetDebug.ts:56`) returns `0` for
packets produced by the lab's own encoder (`obfuscateServerPacket`,
`src/network/packetUtils.ts:140`). It is unfinished dead code: nothing calls it
except commented-out scratch code in `src/main/server.ts`, and `tsc` reports a
missing import in the same file (`lookupIndexTable` is not exported by
`packetUtils`). Do not use it; use `tools/s2cDecode.ts`.

## What the working decoder does

Three pieces, each verified against the encoder:

1. **Header model** (`predictHeader`) — a faithful transcription of the header
   half of `obfuscateServerPacket` (bit scrambles `complexValue` / `finalComplex`,
   the 5-byte XOR with `lookupTables[i][randomBits << 2]`, and the byte-4 fixups).
   With a deterministic RNG stub (`Math.random() === 0.5` → `randomBits = 256`,
   `randomShifted = 8`) it reproduces the encoder output byte for byte.

2. **Solving (bits, shift, size, proto) from the 5-byte wire header** — the map
   from `(size, proto)` to the wire header is affine for a fixed
   `(randomBits, randomShifted)` **except** for interactions between a few size
   bits (typically bits 1, 2, 3 — an `OR` overlap inside the header scramble when
   `headerValue`'s constant bits are zero, which happens for degenerate
   candidates such as `bits = 0, shift = 0`). The decoder therefore:
   - rejects candidates fast using the ~18 output-header bits that no input bit
     influences (measured: 18.0 on average across the 8192 candidates),
   - searches the size dimension completely (it is the ambiguous one) and, per
     size, reads the protocol bits from output bits that only one input bit
     influences, tries the few leftovers, and adds a bounded hill-climb fallback.

3. **Body + checksum** — the body XOR is symmetric
   (`plain[i] = wire[i] ^ lookupTables[(i + shift) & 0xF][((i + bits) & 0x7FF) << 2]`,
   `i = 6 .. size-1`), and the rolling-XOR checksum byte is validated with the
   chain the encoder uses. Root cause of an earlier modelling gap: the encoder
   **overwrites `tempBuffer` with the transformed header** before starting the
   chain, so the chain seed is
   `[transformedHeader[0..2], transformedHeader[3], headerValue[3]]` — not
   `[0, headerValue[0..3]]`.

Safety property: every candidate is verified by (a) reproducing the full 40-bit
wire header with `predictHeader`, (b) matching the rolling checksum, and (c)
`reencodeMatches()` for full round-trip equality. A model error can therefore
only cause a **missed** packet, never a wrong decode.

## Session keys

Body/header tables come from the `GameBoard` seeded with the session key the
server sends in packet `0x0f` (port, IP, key). The decoder starts with the
lab/default key `0xabcdef12` for the first connection, reads the key out of any
decoded `0x0f`, and rebuilds its candidates for the following connections
(`useSeed()` in `tools/s2cDecode.ts`). Verified that the wrong key fails to
decode.

## Remaining verification

A recording of the recorded server is still needed to confirm end-to-end against
real traffic (the pipeline is proven against the lab encoder and the recorded
burst data, not yet against a live pcap). When one exists:

1. Capture with `tcpdump -i <iface> -w capture.pcap 'tcp port 50000'`
2. `tools/decode-pcap.ts <pcap> --out capture.txt`
3. Compare the decoded 0x16/0x23/0x51/0x3f/0x42 packets with the bodies in
   `src/res/tutorialBurst.json` — they must match for the same action sequence.
