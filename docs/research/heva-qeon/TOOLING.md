# Tooling riset

Tool di folder ini dibuat agar pertanyaan yang sama tidak dijawab dengan parser
baru setiap kali. Semua tool membaca artefak yang sudah ada dan menulis output
ke stdout atau file run.

## 1. Ringkasan tool

| Tool | Fungsi | Input |
|---|---|---|
| `tools/research/session_digest.py` | Ringkasan satu sesi: koneksi, opcode, anomali, timeline | Folder run |
| `tools/research/image_query.py` | Query dump primary: disasm, xref, call site, jump table | `image.bin` + `image-maps.txt` |
| `tools/catalog-gen/catalog_query.py` | Query katalog item, skill, NPC, dan tabel | `data/catalog/` |
| `server/hevalab/labserver/common/assets.py` | Inventaris dan verifikasi arsip PBZ/DB1 | Folder client |
| `tools/catalog-gen/catalog_build.py` | Bangun katalog dari tabel hasil ekstraksi | Tabel client |
| `tools/catalog-gen/catalog_validate.py` | Validasi katalog terhadap tabel | Tabel client |
| `tools/catalog-gen/cash_shop_dump.py` | Dump baris cash shop dari tabel | Tabel client |
| `tools/research/golden_baseline.py` | Gate regresi byte-level untuk fixture | `qeon/artifacts/` |
| `apps/boot-primary.sh` | Boot client terisolasi (bwrap + Xvfb) | Client lokal |
| `server/hevalab/interactive_server.py` | Server lab untuk uji manual | Fixture + tabel |
| `server/hevalab/labserver/` | Paket server: sesi, combat, shop, tutorial | Fixture + tabel |

Tool lama atau script sekali pakai tidak disimpan. Kalau sebuah pertanyaan
berulang, tambahkan subcommand ke tool yang ada.

## 2. Digest sesi

Setiap run uji menulis `digest.md` dan `digest.json`. Isinya:

- daftar koneksi dan port,
- opcode C2S/S2C beserta jumlah frame,
- frame yang tidak dijawab,
- anomali ukuran, CRC, atau urutan,
- timeline kejadian penting.

Baca digest sebelum membuka file mentah. Filter yang sering dipakai:

```sh
python3 -B tools/research/session_digest.py <run-dir> --opcode 0x51
python3 -B tools/research/session_digest.py <run-dir> --conn 1
```

## 3. Query image

`image_query.py` bekerja pada dump yang sama dengan yang dipakai dokumen
`NATIVE-*.md`. Perintah yang didukung:

```sh
python3 -B tools/research/image_query.py disasm 0x4f0f76
python3 -B tools/research/image_query.py refs 0x4d2166
python3 -B tools/research/image_query.py callsites 0x4f0f76
python3 -B tools/research/image_query.py jumptable 0x4d1f00
```

Alamat hanya valid untuk build yang hash-nya tercatat di
[CLIENT-BUILDS.md](CLIENT-BUILDS.md).

## 4. Test dan baseline

- `tests/` berisi unit test Python dan test Node untuk wire codec.
- `data/fixtures/` berisi rekaman frame yang dipakai sebagai kontrak.
- `tests/golden_baseline.json` mengunci jawaban server untuk urutan
  fixture tertentu. Perubahan baseline harus disertai alasan dan bukti.

Perintah verifikasi memakai tier gate. Definisi kanonis dan tabel
durasi ada di AGENT-TOOLING §15.2 (di lab lokal: `docs/tooling/`).
Ringkasan perintahnya:

```sh
timeout 60 npm run test:fast       # per edit, Python tanpa spawn + Node fast
timeout 150 npm test               # sebelum commit perilaku (= test:relevant)
npm run lint
npm run test:full                  # khusus milestone, termasuk server_replies 554 test
```

## 5. Aturan artefak

- Jangan commit capture mentah, dump memori, atau binary client.
- Jangan menaruh path absolut mesin pribadi di dokumen atau kode.
- Artefak besar disimpan lokal; repo hanya memuat fixture kecil yang stabil.
- Setiap angka di dokumen harus bisa ditelusuri ke test, fixture, atau hash.
