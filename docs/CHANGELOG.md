# Changelog

Milestones from the Qeon restoration lab, in reverse chronological order.
Dates are ISO. Only work that was verified by a test, a replay, or a client run
is listed.

## Upstream base

This repository is a fork of
[victti/Heva-Reborn](https://github.com/victti/Heva-Reborn). The emulator base,
the packet framing, the PBZ/DB1 readers, and the first world-entry experiments
come from that project. Upstream commits remain credited in the repository
history and in the LICENSE file.

## 2026-12

- Per-character world state: position, wallet, bag, owned skills, and map are
  stored per character instead of one shared world.
- Character management: creating a second character and returning to select no
  longer hang; deleting a character is still unimplemented.
- Level-up from `list_level.xtb`, SP updates in the UI, and skill learning via
  `0x61`.
- Death and revive in open zones, following the recorded `0x3b` contract.
- Leaving the world closes the game session while the character connection
  stays alive.

## 2026-11

- Craft protocol `0x86` (`0x0d`/`0x0e`): multi-craft, measured fee per recipe,
  and the 2:1 material rule verified across a large recorded dataset.
- Mail and title flows mapped end to end, including attachment and ownership
  checks.
- Pet food and level-gated potion behavior.
- Disassemble/trash protocol documented as a server-side hardening case:
  operations are validated and ordered, not replayed blindly.
- referensi pembanding build pinned; offsets separated from the Qeon build after a
  cross-build regression.

## 2026-10

- Asset baseline: DB1 index and PBZ archive pairing verified for 45,031 records;
  190 tables and scripts decompressed and checked against stored CRC32.
- Qeon client boots under Wine; the 19-byte handshake is answered and the
  server/channel list renders.
- Character list, create, name check, and select.
- Tutorial terrain and Pirke world entry; 64 static NPCs from the MIF catalog
  with models and nameplates.
- Movement input, wallet (`0x16` subtype 3), and qash balance (`0x01` subtype
  `0xf0`).
- Lab server split into packages; deterministic golden baseline and a legacy
  isolation guard.
