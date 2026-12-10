# Restorasi Heva Online Indonesia — baseline Qeon

> Dokumen ini adalah baseline investigasi 16 Oktober 2026. Status terkini ada di
> [NOTES.md](NOTES.md) dan [CHANGELOG](../../CHANGELOG.md).

Tanggal investigasi: 16 Oktober 2026.

**Mulai dari [NOTES.md](NOTES.md)** untuk metode kerja, cara reproduksi,
knowledge teknis, evidence runtime, dan prioritas kerja berikutnya.

**Sebelum memakai VA/offset apa pun, baca [CLIENT-BUILDS.md](CLIENT-BUILDS.md).**
Ada dua build berbeda: **Qeon** (`HevaID.exe`, dengan `Hevaid-Dual.exe` sebagai
salinan ber-patch multi-client; dump `qeon/artifacts/boot-original-04/image.bin`,
sumber `NATIVE-*.md` dan `image_query.py`) dan **pembanding** (`HevaID.exe`, client
pembanding). Alamat keduanya tidak saling berlaku; offset Qeon yang dipakai di
pembanding menyebabkan bug `v25-seed` (client diam di awal).

**Milestone terbaru:** masuk terrain tutorial row36 dan Pirke row97 berhasil.
Karakter level1 hidup tampil; setelah tip ditutup di Pirke, panah menghasilkan
request gerak dan perubahan koordinat. Paket `0x42` membangun 64 NPC katalog MIF
(index baris `heva_NPC`) sehingga NPC tampil dengan model dan nameplate.
Ekonomi dasar ikut terbukti: gold maksimum 300.000.000 lewat wallet u64 pada
`0x16` subtipe 3, dan saldo qash 300.000.000 lewat push `0x01` subtipe `0xf0`
(muncul di Item Shop, HUD, dan inventory). Builder native mengganti replay
pembanding. Lihat [NATIVE-WORLD.md](NATIVE-WORLD.md) untuk ID gate, layout nama/ready,
entity `0x42`, wallet/qash, screenshot, bukti state, dan batas hasil. Default uji
manual kini Pirke + NPC + ekonomi penuh. SKIP→`Chico_Beach03` sudah terbukti;
persistence berjalan di lab dengan bukti client sebagian. Gerak/AI NPC,
pembelian qash penuh, dan musik belum dibuktikan.

Pembaruan startup: seluruh **45.031 payload** baseline telah lolos ukuran/CRC.
`HevaID.exe` dengan tiga penyesuaian startup di memori berhasil merender adegan pembuka,
mengirim handshake 19 byte, dan menerima respons lab 20 byte. Daftar server
HEVA serta tombol “Hubungkan” tampil. Login akun belum dibuktikan; rincian dan
batas eksperimen ada di catatan riset.

Riwayat handshake: daftar channel CH-01 tampil. Penelusuran primary menemukan
acknowledgment `0x0c` dan reset counter paket; urutan ini berhasil menampilkan
“Pilih Karakter” tanpa dialog tunggu/assertion, kemudian form “Buat Karakter”
beserta model 3D. Penelusuran berikutnya berhasil membuat karakter `teste`;
catatan validasi nama ada di [NATIVE-NAME.md](NATIVE-NAME.md).
Respons `0x1c` tebakan lab lama tidak cocok untuk transisi ini. Lihat
[kontrak native join](NATIVE-JOIN.md) dan catatan riset untuk bukti/reproduksi.

## Arah proyek

Preferensi pengguna: memulai restorasi dari client **Qeon Indonesia**, dengan
pengalaman nostalgia pengguna dan komunitas sebagai acuan. Executable, bahasa,
aset, tabel regional, dan perilaku client Qeon menjadi spesifikasi restorasi.

**Urutan awal: tetapkan baseline aset → boot client Qeon → rekam handshake lokal
→ implementasikan respons minimum → masuk satu map.**

Target pertama yang dapat diperagakan: layar awal/login Indonesia tampil dengan
aset yang benar, kemudian client mengirim koneksi pertama ke listener lokal.

## Sumber dan cakupan

- Sumber: `/path/to/Heva Online/`.
- Analisis: pembacaan file, parsing struktur PBZ/DB1, dekompresi di memori,
  pemeriksaan CRC32/SHA-256, dan disassembly statis melalui REA/Hopper.
- Investigasi awal di bawah dilanjutkan dengan eksekusi Wine terisolasi,
  snapshot memori primary, dan capture handshake lokal; lihat `NOTES.md`.
  `HevaID.exe` dan `Hevaid-Dual.exe` adalah client yang sama; Dual hanya
  menambah dukungan multi-client.
- Hash artefak terpilih: [SHA256SUMS](SHA256SUMS).

## 1. Baseline aset yang dapat dipertanggungjawabkan

**Kandidat kerja paling kuat adalah berkas tanpa `(2)`, memakai
`FileBuster.db1` tanpa `(2)` sebagai indeks.**

Parser eksperimental membaca dua kelompok record DB1 sampai akhir file:

| Indeks | Kelompok pertama, flag 0 | Kelompok kedua, flag 1 | Sisa byte |
|---|---:|---:|---:|
| `FileBuster.db1` | 45.031 | 94 | 0 |
| `FileBuster (2).db1` | 45.023 | 142 | 0 |
| `patch.fdb` | 1.179 | 0 | 0 |

Kelompok pertama mempunyai nama unik. Kelompok kedua memuat nama yang juga
muncul dalam riwayat update. Tafsir flag 0 sebagai entri aktif dan flag 1 sebagai
entri lama merupakan **inferensi struktur**; pembacaan oleh `FileBuster.dll`
saat runtime belum diamati.

Pencocokan kelompok pertama terhadap PBZ memeriksa nama, offset header, offset
payload, dan panjang payload terkompresi:

| Pasangan indeks / aset | Cocok | Tidak cocok |
|---|---:|---:|
| `FileBuster.db1` / paket tanpa `(2)` | **45.031** | **0** |
| `FileBuster.db1` / paket `(2)` bila tersedia | 44.900 | 131 |
| `FileBuster (2).db1` / paket tanpa `(2)` | 44.186 | 837 |
| `FileBuster (2).db1` / paket `(2)` bila tersedia | 44.623 | **400** |
| `patch.fdb` / `patch.pbz` | **1.179** | **0** |

Seluruh 400 ketidakcocokan pasangan `(2)` berada pada `patch.pbz`: indeks tersebut
menunjuk lokasi yang tidak cocok dengan satu-satunya `patch.pbz` yang tersedia.
Artinya set `(2)` belum mempunyai pasangan patch konsisten dalam folder ini.

Distribusi 45.031 referensi kandidat aktif:

| Paket | Referensi |
|---|---:|
| `resource.pbz` | 16.162 |
| `texture.pbz` | 21.996 |
| `sfx.pbz` | 2.252 |
| `localize.pbz` | 3.338 |
| `core.pbz` | 568 |
| `patch.pbz` | 714 |
| `-` | 1 |

File bernama `-` juga berformat PBZ; inventarisnya memuat 2.187 kemunculan nama
`hshield/anticpx.hsb`. Indeks menunjuk satu kemunculan. File ini bagian dari
referensi arsip, bukan file kosong yang boleh diabaikan berdasarkan namanya.

### Implikasi bagi ekstraksi

`core.pbz` mempunyai 688 record fisik dan 645 nama unik; 43 nama berulang.
`localize.pbz` mempunyai 3.682 record fisik dan 3.636 nama unik. Ekstraktor PBZ
proyek saat ini menolak nama berulang. Itu belum membuktikan arsip rusak.

Pembaca khusus Qeon sebaiknya menyelesaikan nama melalui **record DB1 dan offset
yang dipilihnya**, sambil menyimpan asal paket, revisi, ukuran, dan CRC32.
Jangan menganggap record terakhir dalam tiap PBZ atau seluruh isi `patch.pbz`
selalu menang: indeks utama juga memilih beberapa revisi lebih baru dari
`core.pbz`/`localize.pbz`.

Contoh nyata: `localize/indonesia/str_message.xtb` dipilih indeks utama dari
`localize.pbz`, field revisi **1080**; versi dalam `patch.fdb`/`patch.pbz` adalah
**1078**. Angka-angka ini field revisi record, bukan nomor protokol jaringan.

## 2. Konten yang sudah dapat dibaca

Seluruh **177 `.xtb` dan 13 `.as`** pada kelompok pertama indeks utama berhasil
didekompresi di memori. **190/190** cocok dengan ukuran hasil dekompresi dan
CRC32 yang tersimpan pada record DB1. Pemeriksaan lanjutan melalui
`server/hevalab/labserver/common/assets.py --verify all` telah meliputi seluruh 45.031 payload
kelompok pertama, total 2.966.082.962 byte terurai. Kelompok flag 1 belum
diverifikasi seluruh payload-nya.

Bahan awal yang tersedia:

- Lokalisasi: delapan tabel di `localize/indonesia/`, termasuk tujuh `str_*`
  dan `sector (1).xtb`. Sampel teks memuat “Pilih Karakter” dan
  “Kamu telah terputus dari server”. Tabel juga memuat teks bahasa lain;
  pemilihan kolom bahasa perlu diverifikasi saat runtime.
- Karakter/kelas: `data/job_list.xtb`, `job_group.xtb`, `init_setitem_id.xtb`.
- Dunia: `data/heva_region.xtb`, `heva_zone.xtb`, `heva_zone_new.xtb`,
  `warp_list.xtb`, dan 171 entri `.mif` di bawah `ground/`.
- Progresi/kombat: `lv_exp_up.xtb`, `skill_list.xtb`, `heva_npc.xtb`,
  `script/heva_formula.as`, dan `script/new_formula.as`. Katalog skill per
  class dibangun dari `skill_list.xtb` + `job_group.xtb` + `job_list.xtb` +
  `str_skill.xtb`: level, SP, prasyarat, dan grup job per level; gold hanya
  untuk skill scroll item.
- Konten regional: `quest_ep2_id.xtb`, `list_store_id.xtb`,
  `heva_costume_id.xtb`, `heva_upgrade_id.xtb`.
- Audio terindeks: 1.876 `.wav` dan 376 `.ogg`; 48 nama berkaitan dengan musik,
  termasuk `sound/music/m_title.ogg`, `tutori.ogg`, dan `pirke_village.ogg`.
  Folder lepas `BGMusic/` berisi gambar album; musik terindeks berada di paket.

Ketersediaan script/formula client memberi bahan rekonstruksi, tetapi belum
membuktikan aturan otoritatif server asli, kelengkapan quest, atau data ekonomi.

## 3. Executable dan jalur startup

| File | Fakta | Perlakuan awal |
|---|---|---|
| `HevaID.exe` | PE x86, 2.642.576 byte; timestamp PE 2013-12-18; section utama berentropi tinggi, import sangat terbatas | Executable Qeon asli; indikasi kuat packed/protected |
| `GameID.exe` | PE x86, resource menyebut launcher PlayBuster; referensi Qeon dan `HevaID.exe`; identik dengan `GameID (2).exe` | Titik masuk riset konfigurasi/launcher |
| `Hevaid-Dual.exe` | PE x86, 5.984.445 byte; client Qeon yang sama dengan patch multi-client; section tambahan `.Tut4you` dan `PE_ADS` | Dipakai untuk menjalankan lebih dari satu client; offset sama dengan `HevaID.exe` setelah load |
| `HevaCall.exe` | PE x86, timestamp PE 2016-02-26; peran belum ditentukan | Teliti provenance/perannya sebelum memilihnya untuk boot |

Timestamp PE dan metadata versi tidak mengautentikasi asal file atau tanggal
rilis. Resource Dual memuat `0.0.2096.0` serta tanggal build 2011, sehingga
nomor versi client/protokol tidak boleh ditentukan hanya dari metadata tersebut.
Inspeksi resource standar `HevaID.exe` gagal karena range resource tidak seluruhnya
file-backed; analisis overview native tetap berhasil.

### Launcher `GameID.exe`

Disassembly fungsi yang dikenali Hopper sebagai `0x405100` menunjukkan referensi:

- `@heva_config.ini`;
- pola key `%sCLIENT_EXE`, `%sPATCH_URL`, `%sPATCH_SCRIPT`, `%sREG_KEY`;
- default `HevaID.exe`, `HevaID.as`, dan `SOFTWARE\qeon\HevaID`;
- URL patch QA Qeon dan URL notice Qeon;
- pemeriksaan `PhysXLoader.dll`, serta referensi installer PhysX 2.8.1 lokal.

Fungsi `0x402fa6` membungkus `ShellExecuteExW`. Ini memberi titik telusur
pembuatan proses; parameter aktual peluncuran game belum dipulihkan sepenuhnya.
Nama `HevaID.as` tidak ditemukan dalam record DB1 yang diperiksa. Rantai patch
launcher belum terbukti bisa diselesaikan dari arsip lokal saja.

### Petunjuk koneksi dari `Hevaid-Dual.exe`

- String/config path memuat `@heva_config.ini`, `SYSTEM_ID`, `LOCALIZE`,
  `%sSERVER_IP`, `%sSERVER_PORT`, dan `INDONESIA`.
- Fungsi `0x4110ce` memuat pembacaan konfigurasi dan cabang `%sSERVER_IP` /
  `%sSERVER_PORT` di bagian `TEST`. Cabang ini bersyarat; jangan menganggap
  menulis INI saja pasti mengaktifkan override.
- Fungsi `0x411546` mengisi string `103.7.176.133` dan word `0xc350` (**50000**),
  lalu mempunyai cabang penggantian nilai dari array yang menyerupai argv saat
  jumlah elemennya setidaknya tiga. Hubungan lengkap dengan parsing command line
  dan socket belum ditelusuri; kandidat bentuk parameter adalah host dan port.
- Ada string `HShield/EHSvc.dll`, `hsms.qeon.co.id`, dan error HackShield.

Semua observasi terakhir terikat ke **hash Dual**, bukan otomatis berlaku untuk
`HevaID.exe`. Domain/IP merupakan jejak historis statis; tidak diuji koneksinya.

## 4. Milestone restorasi

| Tahap | Pekerjaan | Bukti selesai |
|---|---|---|
| Q0 — Baseline | Manifest hash, pembaca indeks read-only yang dapat diulang, pemilihan paket konsisten, salinan kerja Qeon | Pasangan DB1/PBZ tervalidasi; hasil ekstraksi memiliki asal dan CRC |
| Q1 — Boot | Petakan launcher, parameter startup, pemilihan bahasa, dependensi DirectX/PhysX, dan tahap inisialisasi HackShield pada salinan kerja | Layar awal/login Indonesia dapat diulang; log menjelaskan setiap blocker |
| Q2 — Handshake | Arahkan eksperimen ke endpoint lokal setelah jalur konfigurasi terbukti; listener menyimpan bytes, waktu, koneksi, dan arah | Capture Qeon pertama yang dapat direproduksi; framing/version/obfuscation dipetakan dari client ini |
| Q3 — Karakter | Bangun server minimum untuk versi, server/channel list, login, daftar/buat/pilih karakter sesuai kontrak Qeon | Satu karakter dapat dibuat dan dipilih tanpa putus |
| Q4 — Dunia nostalgia | Cocokkan zone/map dengan tabel Qeon; kirim scene/spawn minimum, gerakan, dan satu NPC | Terrain benar, karakter dapat berjalan, NPC statis (nameplate + model) tampil dari katalog MIF |
| Q5 — Gameplay | Satu monster, satu skill, damage/HP/EXP, loot, lalu satu quest; pakai tabel/formula sebagai bukti | Satu siklus bermain lengkap dengan state server yang konsisten |
| Q6 — Komunitas | Persistensi karakter; dua pemain, gerakan/chat bersama; baru perluas konten | Relog mempertahankan progres dan dua pemain saling melihat |

Fondasi parser, boot terkontrol, karakter, masuk terrain Pirke, dan NPC statis
kini tersedia. Pekerjaan terdekat adalah state server otoritatif kecil, gerak/AI
NPC, dan alur lanjut yang konsisten, bukan mengulang handshake. Urutan dan
reproduksi ada di [NOTES.md](NOTES.md).

Untuk target nostalgia, komunitas dapat membantu menentukan satu town awal,
musik, nama NPC, kelas awal, dan satu quest yang paling diingat. Screenshot/video
lama membantu memvalidasi visual dan urutan pengalaman; tidak menggantikan bukti
protokol atau rumus server.

## 5. Jejak bukti dan batas keyakinan

| Pertanyaan | Status |
|---|---|
| Ada pasangan indeks dan aset konsisten? | Terjawab untuk 45.031 record kelompok pertama set tanpa `(2)` |
| Data Indonesia dapat dipulihkan? | Terjawab untuk 190 payload tabel/script yang diuji |
| Executable utama resmi/tidak dimodifikasi? | Belum terautentikasi |
| Bagaimana client membaca revisi/flag DB1 saat runtime? | Sebagian; struktur dan kecocokan offset terbukti, perilaku loader belum |
| Jalur startup dan endpoint? | Sebagian; launcher dan kandidat konfigurasi Dual sudah ditelusuri |
| Client bisa boot/login ke server baru? | Adegan pembuka dan daftar server primary terinstrumentasi tampil; login akun belum |
| Protokol dan gameplay server Qeon? | Handshake/karakter/world-entry minimal, input gerak, dan NPC statis teruji; authority, gerak/AI NPC, quest, dan persistence belum |

Setiap klaim di atas mengacu ke hash artefak di [SHA256SUMS](SHA256SUMS) dan ke
hasil disassembly di dokumen `NATIVE-*.md`. Nama tool dan ID sesi analisis tidak
disertakan.

Hopper memecah beberapa fungsi secara tidak sempurna dan tidak menyediakan body
range lengkap. Pseudocode merupakan hasil decompiler; nama generik dan argument
recovery bukan source asli. Kesimpulan startup dibatasi oleh assembly/referensi
yang tercatat, bukan dugaan dari nama file saja.

### Struktur DB1 hasil eksperimen

Pembaca menggunakan little endian:

1. `u32 package_count`, diikuti nama paket berakhiran NUL.
2. Dua `u32` jumlah record.
3. Setiap record: `u8 flag`, tujuh `u32`, dua `u16`, nama berakhiran NUL.
   Format `struct` Python: `<B7IHH` (33 byte sebelum nama).
4. Interpretasi tujuh `u32`: CRC32 payload terurai, revisi, compressed size,
   size kedua, offset header PBZ, offset payload, uncompressed size.
5. Dua `u16`: marker (sampel `0xffff`) dan indeks paket.

Ukuran kedua/marker dan makna runtime flag tetap perlu dipastikan. Tool berulang
sekarang memakai decoding satu-byte `latin-1` untuk mempertahankan roundtrip
nama; encoding nama non-ASCII yang dimaksud publisher belum dipastikan.

Validasi PBZ berjalan dari magic `PlayBuster package archive v0.02\x1a\x00`,
field header empat byte, lalu metadata record 24 byte. Panjang nama di byte 3
metadata, compressed size di byte 19–22, dilanjutkan nama dan payload. Posisi
parser mencapai EOF setiap arsip yang diinventaris. Untuk payload tabel/script,
inflate dibatasi 16 MiB per entri dan hasil diperiksa terhadap DB1.

Hash untuk pemeriksaan ulang dapat dijalankan dengan working directory folder
arsip:

```sh
sha256sum -c docs/research/heva-qeon/SHA256SUMS
```

Kecocokan checksum mengikat hasil penelitian ke byte lokal yang sama; bukan
pengesahan provenance publisher atau jaminan seluruh game berfungsi.
