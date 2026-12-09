# Perbaikan Entry World Berdasarkan Capture Utuh

Status: 16 Oktober 2026. Screenshot lab masih menampilkan karakter dan minimap
tanpa terrain. Setelah perubahan berikut **render klien belum diuji ulang**;
hasil encode/decode saja tidak membuktikan masalah visual selesai.

## Bukti Dan Koreksi

Analisis mandiri memakai parser lokal Node/Python. Tool REA
`inspect_packet_capture` dicoba tetapi tidak tersedia karena TShark belum
dikonfigurasi; tidak ada instalasi atau perubahan konfigurasi untuk analisis ini.

1. Capture `captures/sesi-referensi.pcap` menyimpan segmen awal
   koneksi game tidak berurutan: frame 53/54 lebih dahulu berisi suffix, lalu
   frame 57 membawa prefix. Decoder lama membaca urutan kedatangan dan
   membuang prefix tersebut sebagai retransmisi.
2. Setelah sequence TCP diurutkan, stream game S→C adalah satu rentang utuh
   `0x1564d648..0x1565e1e7` (akhir eksklusif): **68511 byte, 367 paket,
   0 celah, 0 byte resync**. Stream login S→C juga utuh: 960 byte, 13 paket.
   Jumlah byte payload semua frame game 68526 karena ada 15 byte overlap.
   Jadi klaim sebelumnya tentang Wi-Fi drop tidak didukung bukti dan ditarik
   kembali. Decode C→S masih parsial (22 paket); ini bukan bukti kehilangan
   capture, karena byte arah itu juga lengkap.
3. Spawn live `0x15` berisi 3493 byte body untuk nama `Dudu`, dengan map 36,
   level 70, dan byte posisi/arah packed pada offset 40..47:
   `00 fc 3e 90 50 80 5a 09`. Spawn town memakai map 4 dan level 1.
4. Kode lab sebelumnya membuat prefix 2216 byte dengan pola `01 02`, mengubah
   sebagian field, lalu menambahkan nama. Posisi diperlakukan sebagai tiga
   `uint16`, tidak seperti byte live. Walaupun klien bisa menampilkan avatar,
   ini bukan paket entry world yang cocok dengan rekaman.
5. Tabel klien `heva_zone_new.xtb` memetakan row 36 ke `tutorial_map`; row 31
   adalah `tutorial_map1`. Keduanya memakai model dasar yang sama, sehingga
   **perbedaan nomor map saja belum membuktikan penyebab void**. Perbaikan
   mempertahankan seluruh snapshot live, bukan sekadar menebak nomor/posisi.

## Perubahan Lab

- `sendPlay` sekarang memutar `tutorialEntryOrdered.json`: satu spawn live
  ditambah paket inisialisasinya, total **135 paket**. Hanya string nama di
  ekor `0x15` ditambal. Prefix, id, stat, equipment, dan posisi snapshot tidak
  diubah. Replay tutorial lama tidak dikirim sekali lagi sesudahnya.
- Tombol SKIP tetap dipicu body C→S `0x50/0302`, sekarang memutar
  `townTransitionOrdered.json`, **232 paket** dari reassembly utuh.
- Handshake `0xe3` pada koneksi login tidak dimasukkan ke snapshot tutorial,
  karena handler login lab sudah melayaninya tersendiri.
- Dua notifikasi `0xe1` sesudah SKIP juga berasal dari socket login, bukan
  socket game. Ekstraktor kini membatasi hasil ke koneksi pemicunya; kedua
  snapshot bersama-sama persis seluruh 367 paket stream game tanpa sisipan
  dari socket login. Pelayanan notifikasi lintas socket belum diemulasikan.
- Artefak replay lama dan dump awal tidak dihapus. Dump terkoreksi disimpan
  dengan akhiran `-ordered.txt`.
- Ekstraktor memilih arah TCP sebenarnya, mendukung pemicu/batas akhir dengan
  body persis, dan menolak membuat burst bila ada celah TCP atau byte S→C
  yang gagal didecode.

Ini masih mode replay satu rekaman, bukan simulasi otoritatif atau persistence.
Id entity dan stat template dipertahankan supaya seluruh paket satu snapshot
konsisten. Stat/appearance karakter yang dibuat di lab belum dipetakan penuh.

## Reproduksi

```bash
cd $REPO
node -r ts-node/register/transpile-only tools/burst-extract.ts \
  captures/sesi-referensi.pcap \
  --after 0x15 --after-dir S2C --before 0x50 --before-body 0302 \
  --drop 0xe3 --gap 20 --limit 500 --out src/res/tutorialEntryOrdered.json

node -r ts-node/register/transpile-only tools/burst-extract.ts \
  captures/sesi-referensi.pcap \
  --after 0x50 --after-body 0302 --gap 3 --limit 500 \
  --out src/res/townTransitionOrdered.json

npm run test:world
```

Test: **15/15 lulus**, mencakup reorder, overlap, SYN retransmisi/epoch,
rollover sequence, celah sungguhan, pemulihan spawn dari capture asli, handler
play/SKIP, patch nama, serta encode/decode seluruh **367 paket** kedua snapshot.
Test capture asli dilewati bila pcap lokal tidak tersedia; berkas itu gitignored.
Test PBZ **22/22** tetap lulus. File yang diubah tidak mempunyai diagnostic
TypeScript Language Service; build penuh masih diblokir error import lama di
`src/network/packetDebug.ts`.

## Tes Berikutnya

Login ulang ke lab setelah restart dev. Catat tampilan **sebelum** dan
**sesudah** SKIP. Log yang diharapkan:

```text
Played recorded tutorial entry for <nama>: 135 packets (live map 36)
Played town transition burst for <nama>: 232 packets
```

Jika masih void, simpan screenshot dan kedua log itu. Pemeriksaan berikutnya
adalah penerapan state/scene di klien dan urutan transisi lintas dua socket;
jangan menyimpulkan aset rusak atau mengganti koordinat tanpa bukti tambahan.
