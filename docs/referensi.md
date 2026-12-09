# Referensi riset Heva Online / Qeon

Kumpulan bahan acuan yang relevan untuk proyek ini, dikumpulkan 16 Okt 2026.
Dikelompokkan: (A) proyek emulator, (B) metodologi, (C) komunitas & server
rujukan, (D) format & data game, (E) alat lokal.

## A. Proyek emulator & paket sumber

| Sumber | Isi | Relevansi |
|---|---|---|
| [victti/Heva-Reborn](https://github.com/victti/Heva-Reborn) | Emulator server Heva Online (TypeScript). Fork basis repo ini (`87bd873`). | Titik awal semua pekerjaan; readme-nya memuat format pbz + skrip QuickBMS, hasil deobfuscate, dan peringatan "doesn't work at all but useful information" |
| [luqman-v1/Heva-Reborn](https://github.com/luqman-v1/Heva-Reborn) | Satu-satunya fork upstream (history sama). | Pembanding bila ada perubahan upstream setelah `87bd873` |
| [YouTube — Heva Online Private Server](https://www.youtube.com/watch?v=DeBMg7Wuj_k) (victti, Apr 2025) | Proof of concept. Deskripsi menyatakan pendekatan sama berlaku untuk **Heva Online / Black Cat Online**. | Bukti bahwa jalur emulator layak; sumber kode ditautkan ke Heva-Reborn |
| [fishiatee/awesome-privateserver](https://github.com/fishiatee/awesome-privateserver) | Katalog proyek server emulator/revival lintas game (open source). | Contoh pola arsitektur & cara mendokumentasikan progres |

**Catatan penting:** server files resmi Heva Online **tidak pernah bocor**.
Artinya satu-satunya jalur adalah emulator/rekonstruksi seperti yang sedang dikerjakan.

## B. Metodologi (paling relevan dengan tahap sekarang)

| Sumber | Inti |
|---|---|
| [How to start developing an MMORPG Server Emulator](https://forum.ragezone.com/threads/how-to-start-developing-an-mmorpg-server-emulator.1135003/) (RaGEZONE, Taiga) | Urutan kerjanya: kuasai socket → petakan transport (TCP/UDP + port) → petakan struktur pesan → **hardcode respons paket sampai bisa masuk game** → tulis ulang dari awal sambil mengganti hardcode dengan emulasi. Burst replay yang sekarang dipakai = tahap hardcode; langkah berikutnya menggantinya bertahap (lihat milestone di `docs/CHANGELOG.md`) |
| [Reversing packets for making emulator server from scratch](https://forum.ragezone.com/threads/reversing-packets-for-making-emulator-server-from-scratch.1136480/) (RaGEZONE) | Cara menemukan kriptografi paket: breakpoint `WSASend`/`WSARecv` → lacak balik ke buffer plaintext → ekspor fungsi enkripsi/dekripsi ke bahasa server |
| [Party Time: Building a Private Game Server by Reverse Engineering](https://www.youtube.com/watch?v=ggy3DmIMpbg) (DefCamp 2023) | Metodologi end-to-end (framing, metadata koneksi, dekripsi, emulasi) dari kasus nyata |
| [kovidomi/game-reversing](https://github.com/kovidomi/game-reversing) | Bahan belajar dasar: hooking DirectX, pattern scanning (AoB), packet reversing |
| [morluto/awesome-reverse-engineering](https://github.com/morluto/awesome-reverse-engineering) | Katalog alat (Wireshark, Ghidra, OFRAK, dll.) untuk riset lanjutan |

## C. Sumber capture

Capture dan pengukuran lapangan berasal dari arsip pribadi dan tidak
didokumentasikan di repo publik. Yang disimpan di sini hanya kesimpulan
protokol, angka, dan bukti yang bisa diulang dengan fixture. Tidak ada nama
server, alamat, atau akun yang dicantumkan.

## D. Format & data game (bahan konten untuk S3)

| Artefak | Kegunaan | Alat yang sudah ada |
|---|---|---|
| `resource.pbz`, `texture.pbz`, `sfx.pbz`, `localize.pbz`, `core.pbz` | Arsip aset & teks. `localize.pbz` memuat seluruh STRID (pesan UI/error) yang belum diekstrak | Skrip QuickBMS format `PlayBuster package archive v0.02` (ada di readme upstream) |
| `.xtb` | Tabel data: `job_list`, `file_body`, `lv_exp_up`, item, monster | `src/libs/hevaReader/xtbReader.ts` |
| `.mif` | Definisi map (spawn, collision) | Belum dibaca script lab; dipakai manual untuk spawn tutorial |
| `.my3d`, `.pbm`, `.pba`, `.pbs` | Mesh, animasi, skeleton | `src/libs/hevaReader/*`, `src/libs/objExporter` |
| `itemsHashTable.txt`, `table2.txt` | Tabel hash item + tabel CRC yang sudah diekstrak | `src/res/*.txt`, `src/network/packetUtils.ts` |

Konteks teknis game (dari readme upstream, sudah terverifikasi di lab):
mesin **Irrlicht**, format buatan **PlayBuster**, paket wire =
`[2B panjang][2B protokol][1B validasi header][1B validasi body][body][5B sampah]`
dan seluruhnya terobfuskasi (deobfuscate kedua arah sudah dikuasai di repo ini).

## E. Alat lokal (buatan sendiri, tetap dipakai)

| Alat | Fungsi |
|---|---|
| `heva-pcap.py` (lokal) | Analisis kasar pcap: reassemble stream per arah, timeline byte/detik, distribusi ukuran segmen (menulis hasil ke `/tmp` — pindahkan ke `captures/`) |
| `heva-memscan.py` (lokal) | Pemindai memori read-only (`scan`/`rescan`/`read`) untuk proses client pembanding di Wine |
| `tools/decode-pcap.ts` | Decode capture jadi teks siap-diff (kedua arah); uji `--selftest`, `--calibrate`, `--roundtrip` |
| `tools/s2cDecode.ts` | Invers `obfuscateServerPacket` (arah server→klien) dengan verifikasi header + checksum + re-encode |
| `docs/research/heva-s2c-decode-notes.md` | Cara kerja + bukti decoder arah server→klien |
| `tools/pbz-extract.ts` | Ekstraktor arsip PlayBuster `.pbz` (pengganti QuickBMS): `--list`, `--match`, `--out` |

## F. Cara memakai daftar ini

1. Sebelum mengubah alur paket: baca utas metodologi RaGEZONE di bagian B
   (terutama saran "hardcode dulu, tulis ulang kemudian").
2. Sebelum menambah data dunia: cek bagian D — kemungkinan datanya sudah ada di
   `.xtb`/`.mif` dan reader-nya sudah ditulis.
4. Bila butuh keputusan desain server (auth, update, GM): rujuk `HevaLogin.ps1`
   dan `setup.ps1` di folder klien, bukan asumsi.
