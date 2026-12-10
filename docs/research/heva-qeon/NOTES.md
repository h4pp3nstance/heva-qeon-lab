# Catatan riset Qeon

Dokumen ini merangkum metode kerja, konvensi, dan batas keyakinan proyek.
Rincian per topik ada di dokumen `NATIVE-*.md` dan dokumen mekanik di folder ini.
Riwayat milestone ada di [CHANGELOG](../../CHANGELOG.md).

## 1. Target dan ruang lingkup

Target proyek: menjalankan client Heva Online Qeon Indonesia terhadap server
lokal, cukup untuk satu sesi bermain end-to-end tanpa server eksternal.

Yang termasuk ruang lingkup:

1. Boot client dari arsip lokal dan melewati handshake awal.
2. Login, daftar karakter, buat, pilih, dan masuk dunia.
3. Tutorial, terrain, NPC statis, gerak karakter, dan satu zona terbuka.
4. Combat dasar, EXP, level-up, skill, dan ekonomi sederhana.
5. Persistensi karakter antar sesi.

Di luar ruang lingkup repo publik ini: tool otomasi, capture jaringan, dan
artefak yang terkait server pihak ketiga. Artefak tersebut disimpan lokal dan
tidak termasuk sumber yang dipublikasikan.

## 2. Dua build client

Sebelum memakai VA atau offset apa pun, baca [CLIENT-BUILDS.md](CLIENT-BUILDS.md).
Ada dua build yang tidak saling menggantikan:

| Build | Executable | Sumber alamat | Dipakai untuk |
|---|---|---|---|
| Qeon | `HevaID.exe` / `Hevaid-Dual.exe` | `NATIVE-*.md`, `tools/research/image_query.py` | Target restorasi |
| pembanding | `HevaID.exe` | `CLIENT-BUILDS.md` | Pembanding alamat dan layout objek |

Offset Qeon tidak berlaku di pembanding, dan sebaliknya. Kesalahan mencampur
keduanya pernah menghasilkan bug `v25-seed` (client diam di awal).

## 3. Metode

Siklus kerja yang dipakai konsisten:

1. Rumuskan satu pertanyaan yang bisa dijawab oleh artefak.
2. Kumpulkan bukti statis (disassembly, tabel, hash) atau runtime (capture,
   memori, log) tanpa mengubah perilaku client.
3. Ubah bukti menjadi kontrak: opcode, field, urutan, dan invariant.
4. Implementasikan di server lab, lalu jalankan unit test dan replay fixture.
5. Verifikasi di client. Tanpa langkah ini, statusnya tetap "belum diuji client".
6. Catat hasil, termasuk yang gagal, beserta run id dan hash artefak.

Aturan penting:

- Jangan menulis parser baru untuk artefak run; pakai tool yang sudah ada
  (lihat [TOOLING.md](TOOLING.md)).
- Jangan mengklaim hasil client tanpa screenshot, log, atau replay yang bisa
  diulang.
- Perbedaan kecil pada byte framing dianggap bug, bukan "kira-kira benar".
- Setiap offset disertai build dan hash image tempat ia diverifikasi.

## 4. Reproduksi

Pemeriksaan tanpa menjalankan game:

```sh
python3 -B -m unittest discover -s tests -v
ruff check --no-cache server/hevalab tools/research tools/catalog-gen apps tests
node -r ts-node/register/transpile-only --test tests/*.test.cjs
```

Menjalankan server lab:

```sh
python3 -B server/hevalab/interactive_server.py
```

Server lab memakai fixture dan tabel yang ikut di repo. Client game, prefix
Wine, dan arsip asli tidak disertakan; pengguna menyiapkannya sendiri.

## 5. Batas keyakinan

| Pertanyaan | Status |
|---|---|
| Format DB1/PBZ dan pemilihan revisi | Terverifikasi untuk 45.031 record kelompok pertama |
| Boot dan handshake awal | Terverifikasi di Qeon |
| Daftar/buat/pilih karakter | Terverifikasi di Qeon |
| Masuk dunia, terrain, NPC statis | Terverifikasi di Qeon |
| Combat, EXP, level-up, skill | Sebagian, unit test dan replay |
| Persistensi antar sesi | Terverifikasi di lab, belum di client |
| Quest chain penuh | Belum |
| Multiplayer | Belum |

Klaim di dokumen lain mengikuti tabel ini. Bila bertentangan, tabel ini dan
bukti terbaru yang menang.

## 6. Konvensi penulisan

- Opcode ditulis heksadesimal (`0x51`), field mengikuti urutan wire.
- Arah paket: C2S (client ke server) dan S2C (server ke client).
- Nama tabel game ditulis apa adanya (`heva_npc.xtb`, `skill_list.xtb`).
- Run id memakai format `YYYYMMDD-HHMMSS` dan tidak dipublikasikan.
- Hash ditulis 8–16 karakter pertama, cukup untuk membedakan artefak.
- Placeholder di contoh perintah: `$REPO` = root checkout, `$CLIENT` = folder
  instalasi client, `$OUT` = folder kerja sementara. Jangan menulis path absolut
  mesin pribadi.

## 7. Artefak lokal dan tooling yang tidak dipublikasikan

Beberapa path yang disebut di dokumen adalah artefak lokal dan tidak ada di
repo publik. Path tersebut valid hanya di checkout kerja pemilik proyek:

| Path | Isi | Alasan tidak dipublikasikan |
|---|---|---|
| `captures/` | pcap, decode, dan laporan live | besar dan memuat data sesi |
| `qeon/work/` | ekstraksi tabel dan prefix uji | dihasilkan ulang dari client |
| `qeon/artifacts/` | dump dan output run | besar dan machine-specific |
| `data/catalog/tables/` | tabel mentah client | konten game pihak ketiga |
| `extracted/` | hasil ekstraksi PBZ | konten game pihak ketiga |

Dokumen yang menyebut path di atas tetap menyimpan angka dan kesimpulannya,
sehingga hasil riset bisa dibaca tanpa file mentah. Untuk mereproduksi angka
tersebut, siapkan capture dan client sendiri lalu jalankan tool yang ada di
[TOOLING.md](TOOLING.md).

