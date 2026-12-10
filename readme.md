# Heva Reborn — Qeon Restoration Lab

![TypeScript](https://img.shields.io/badge/TypeScript-007ACC?style=for-the-badge&logo=typescript&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)

A server emulator research project for **Heva Online**, an MMO shut down in the
mid-2010s. The active goal is restoring the **Qeon Indonesia** client against a
local server: boot, login, character select, tutorial, open world, combat, and
persistence.

This repository is a fork of [victti/Heva-Reborn](https://github.com/victti/Heva-Reborn).
The emulator base, the original packet work, and the first world-entry
experiments come from that project. The Qeon restoration work builds on top of
it and keeps the same research direction: read the client, reconstruct the
protocol, and verify every claim against a reproducible artifact.

## Status

| Area | State |
|---|---|
| Asset index (PBZ/DB1) and table extraction | Working, byte-exact for the first 45,031 records |
| Client boot and handshake | Working on the Qeon build |
| Character list, create, select | Working |
| Tutorial terrain and Pirke world entry | Working |
| Static NPCs, movement input, wallet and qash | Working |
| Combat, EXP, level-up, skills | Partial, covered by unit tests and replays |
| Persistence across sessions | Implemented in the lab; partial client evidence |
| Quest chain and multiplayer | Not started |

Anything not marked working is documented as unverified, including the exact
evidence and the open question.

## Layout

| Path | Contents |
|---|---|
| `src/`, `tools/` | Emulator base and shared capture/decode tooling from upstream |
| `qeon/` | Qeon restoration: decoders, lab server, fixtures, tests, catalogs |
| `docs/research/heva-qeon/` | Native analysis, protocol contracts, and research notes |
| `docs/referensi.md` | Reference list: emulator projects, methodology, formats |
| `docs/research/*.md` | Top-level notes on decoding, world entry, and PBZ safety |
| `docs/CHANGELOG.md` | Development timeline |

Start with [`docs/research/heva-qeon/NOTES.md`](docs/research/heva-qeon/NOTES.md)
for method and scope, then `CLIENT-BUILDS.md` before using any address or
offset.

## Play without a terminal (recommended)

You need: your own Heva Online client copy, Python 3, and Wine if you are on
Linux. The repository already contains the local server and its data fixtures.

1. Put the game client in `qeon/work/client`. The folder must contain
   `HevaID.exe` (or `Hevaid-Dual.exe`, the same client with multi-window support)
   together with its `data` folder.
2. Start the game with one double-click:
   - **Windows:** double-click `Play.bat`.
   - **Linux:** double-click `play.sh` (or choose "Run in terminal" if your file
     manager offers it).
3. A log window opens first. The game window opens a few seconds later.
4. In the game, click **HEVA → Hubungkan → CH-01 → Hubungkan**, then create a
   character or pick the one you already made. Close the tutorial tip with the
   X and walk with the arrow keys.

To stop, close the game window. The launcher shuts the local server down with it.

If a step fails, the launcher prints a plain-language message (wrong folder,
missing Wine, missing Python) instead of a stack trace. The checks below are for
developers who prefer the terminal.

<details>
<summary>Manual start (developers)</summary>

Windows, native Direct3D9:

```
python qeon\tools\windows\lab_server_win.py --start pirke --port 50000 --client-exe qeon\work\client\HevaID.exe
qeon\work\client\HevaID.exe 127.0.0.1 50000
```

Linux, Wine on your display:

```
QEON_WINE=/path/to/wine python3 -B server/hevalab/labserver/app.py --executable HevaID.exe
```

</details>

## Running the checks

The lab server and its fixtures are included. The game client is not; bring your
own local copy and set the path yourself.

```sh
# Python dependencies (canonical in pyproject.toml; the requirements
# files are thin shims that install this project editable)
python3 -m pip install -r requirements-dev.txt

# Node dependencies (windivert is optional and Windows-only)
npm install

# Python tests (pytest uses the Windows shims; unittest also works on Linux)
python3 -m pytest tests -q
# or: python3 -B -m unittest discover -s tests -v

# Wire codec tests
npm run test:qeon

# Lint
ruff check --no-cache server/hevalab tools/research tools/catalog-gen apps tests

# Lab server (needs a local client and extracted tables)
python3 -B server/hevalab/interactive_server.py
```

The lab server needs client data tables extracted from your own copy of the
game. Set `QEON_TABLES` to the extraction directory; see
[`qeon/README.md`](qeon/README.md) for the layout.

## Research

Research notes under `docs/` are written in Indonesian; this README and the
changelog are in English.

- [`docs/research/heva-qeon/NOTES.md`](docs/research/heva-qeon/NOTES.md) — scope,
  method, and confidence levels.
- [`docs/research/heva-qeon/CLIENT-BUILDS.md`](docs/research/heva-qeon/CLIENT-BUILDS.md)
  — Qeon vs pembanding builds and where each address comes from.
- [`docs/research/heva-qeon/TOOLING.md`](docs/research/heva-qeon/TOOLING.md) —
  digest, image query, catalog, and test tooling.

## What is not in this repository

Game client binaries, raw game archives, artwork, music, packet captures, and
memory dumps are intentionally excluded. They are large, machine-specific, and
in the case of game content not ours to redistribute.

The repository does keep small protocol fixtures and derived catalogs that the
tests and lab server need. See [NOTICE.md](NOTICE.md) for the exact scope and
for the rights statement on game content.

## Credits

- [victti/Heva-Reborn](https://github.com/victti/Heva-Reborn) — emulator base,
  packet format, PBZ/DB1 readers, and the original pembanding research.
- The Heva community, for wiki data, screenshots, and corrections.

## License

ISC, matching the upstream project. See [LICENSE](LICENSE). Game names,
trademarks, and assets remain the property of their respective owners. This
project is not affiliated with or endorsed by any publisher.
