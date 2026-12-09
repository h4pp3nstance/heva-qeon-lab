# Pengamanan Ekstraktor PBZ

Status: 16 Oktober 2026. Pekerjaan ini terpisah dari transisi town yang masih
menunggu tes klien (lihat [qeon/README.md](../../qeon/README.md)).

Asumsi pekerjaan unattended: lanjutkan tool offline yang tidak memerlukan aksi
pemain. Tidak mengubah alur game, akun, layanan sistem, atau konfigurasi global.

## Temuan Dan Perbaikan

Dua masalah direproduksi dengan arsip sintetis di folder sementara milik test
di dalam proyek, tanpa menyentuh data pengguna:

- Nama `../escaped.txt` pada versi lama menulis berkas di luar folder keluaran.
- Arsip yang kehilangan satu byte terakhir dilaporkan sebagai `0 entri` dengan
  exit code `0`.

`tools/pbz-extract.ts` sekarang:

- Memvalidasi header, nama, ukuran data, dan seluruh metadata sebelum menulis.
  Metadata berbahaya tetap ditolak walaupun entri tersaring oleh `--match` atau
  `--limit`.
- Menolak path absolut, drive Windows, `..`, karakter kontrol, serta nama
  duplikat. Separator Windows `\` yang aman dinormalisasi menjadi subfolder.
- Memeriksa komponen direktori keluaran dan menolak symlink. Berkas lama,
  termasuk symlink pada nama tujuan, tidak ditimpa; penulisan memakai `wx`.
- Membatasi keluaran inflate (default 64 MiB per berkas, 512 MiB total).
- Menghasilkan exit code `1` untuk kegagalan arsip/ekstraksi, `2` untuk argumen
  yang salah, dan `0` hanya bila operasi yang diminta selesai.
- Menjadikan `--list` selalu hanya-baca, termasuk jika ada `--out`.
- Memperlakukan `--match` sebagai substring dengan wildcard `*`; karakter
  regex lain dianggap literal. Path relatif mengikuti direktori pemanggil,
  tanpa mengubah working directory proses.

## Pemakaian

```bash
cd $REPO
CLIENT="$CLIENT/drive_c/users/steamuser/AppData/Local/HevapembandingClient"

# Daftar saja; tidak mengekstrak atau menimpa apa pun.
npx ts-node --transpile-only tools/pbz-extract.ts "$CLIENT/core.pbz" --list --limit 3

# Ekstraksi ke folder baru. Keluaran lama tidak ditimpa.
OUT="extracted/core-$(date +%Y%m%d-%H%M%S)"
npx ts-node --transpile-only tools/pbz-extract.ts "$CLIENT/core.pbz" \
    --match '*.xtb' --out "$OUT" --max-file-mib 64 --max-total-mib 128

npm run test:pbz
```

Test mencakup arsip raw deflate/zlib yang valid, berkas kosong, truncation di
setiap posisi fixture, path berbahaya POSIX/Windows, symlink, penimpaan,
kompresi rusak, batas dekompresi, filter/limit, dan exit code CLI. Fixture
test dibersihkan hanya di folder unik yang dibuat test itu sendiri.

Hasil verifikasi pemeriksaan ini: **22/22 test lulus**, tanpa diagnostic sintaks/type
pada dua berkas PBZ melalui TypeScript Language Service (pengganti tool LSP
yang tidak tersedia di pemeriksaan ini). `decode-pcap.ts --selftest` tetap lulus.
Build proyek penuh masih gagal pada error yang sudah ada sebelum pekerjaan ini:
`src/network/packetDebug.ts(1,10): TS2305` (`lookupIndexTable` tidak diekspor).

Validasi kompatibilitas hanya membaca metadata arsip klien yang sudah ada:
`core.pbz` (662 entri) dan `localize.pbz` (3718 entri, termasuk 7 tabel `.xtb`).
Tidak ada unduhan atau ekstraksi ulang seluruh aset.

## Batas Perlindungan

- Ekstraksi bukan transaksi: bila gagal pada entri berikutnya, berkas yang
  sudah berhasil dibuat tetap ada. Error menyebut jumlah berkas yang sudah
  ditulis. Gunakan folder baru saat mencoba lagi; tool tidak menghapus hasil
  lama secara otomatis.
- Pemeriksaan symlink melindungi kondisi filesystem saat diperiksa; ini bukan
  sandbox untuk direktori yang sedang diubah bersamaan oleh proses tidak
  tepercaya. Gunakan direktori lokal yang Anda kuasai.
- Arsip masih dibaca utuh ke memori. Batas di atas berlaku pada hasil
  dekompresi, bukan ukuran berkas arsip masukan.
- Hash 12 byte pada entri hanya dibaca sebagai metadata, belum diverifikasi.
