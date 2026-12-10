# Lab client Qeon Indonesia

Panduan metode, bukti, keputusan, dan rencana kerja:
[`docs/research/heva-qeon/NOTES.md`](../docs/research/heva-qeon/NOTES.md).

## Pemeriksaan tanpa menjalankan game

Jalankan dari root repo:

```sh
python3 -B -m unittest discover -s tests -v
ruff check --no-cache server/hevalab tools/research tools/catalog-gen apps tests
node -r ts-node/register/transpile-only --test tests/*.test.cjs
python3 -B server/hevalab/labserver/common/assets.py inspect '/path/to/Heva Online' --verify all
```

## Tabel client

Server lab butuh tabel `.xtb` hasil ekstraksi client. Tabel tidak disertakan di
repo. Ekstrak ke `data/catalog/tables/data/`, atau arahkan variabel lingkungan
`QEON_TABLES` ke folder hasil ekstraksi:

```sh
export QEON_TABLES="$PWD/qeon/work/tables/data"
```

Tanpa tabel, unit test yang membutuhkannya otomatis di-skip dan server lab
melaporkan tabel yang belum ditemukan.

Variabel lingkungan yang dipakai lab:

| Variabel | Arti |
|---|---|
| `QEON_TABLES` | folder tabel hasil ekstraksi (biasanya `.../tables/data`); `QOEN_TABLES` diterima sebagai alias |
| `QEON_IMAGE` | path dump `image.bin` untuk `image_query.py` |
| `QEON_WINE` | path binary Wine untuk boot client |
| `QEON_ISOLATED` | penanda internal yang dipasang `boot-primary.sh` |

## Eksperimen client lokal

Membutuhkan salinan `qeon/work/client`, Wine GE, prefix 32-bit khusus proyek,
Bubblewrap, Xvfb, xdotool, dan ImageMagick. Sumber arsip tidak dijalankan langsung.
Jangan menjalankan dua eksperimen pada prefix yang sama secara bersamaan.

```sh
bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/my-new-run" \
  --duration 35 --lab-startup \
  --decoded-replies "$PWD/data/fixtures/server-channel.json" \
  --ui-actions "$PWD/data/scenarios/select-channel.json"
```

Output harus folder baru. `--lab-startup` menyesuaikan tiga titik startup
di **memori proses**, hanya untuk hash executable utama yang sudah diteliti.
`--version-reply` mengirim satu respons fixture. `--replies <file.json>` memilih
transcript eksperimen bertahap; belum merupakan server game umum.
Utamakan `--decoded-replies`: panjang wire/checksum diperiksa sebelum pencocokan
logical request, sehingga variasi padding antar-run tidak dianggap salah.
Untuk hard timeout, jalankan perintah melalui runner/shell dengan batas 70 detik.

## Mencoba sendiri (interaktif)

Jalankan dari root repo — server lab + client di layarmu:

```sh
python3 -B server/hevalab/interactive_server.py                  # otomatis: tutorial bila ada karakter baru
python3 -B server/hevalab/interactive_server.py --start pirke    # paksa: Santiago Village (row 97)
python3 -B server/hevalab/interactive_server.py --start tutorial # paksa: tutorial_map (row 36)
```

Jendela game terbuka; alur yang didukung: HEVA → Hubungkan → CH-01 →
Hubungkan → Buat, nama tepat `teste` (huruf kecil, tanpa ubah tampilan) →
Check → Buat → pilih teste → Mulai. Jalan dengan tombol panah.
Dua mode start: `--start pirke` masuk **Pirke row97** (UI: Santiago
Village) dengan 64 NPC katalog MIF lewat paket `0x42` — dipakai untuk memetakan
dan memeriksa zona mana pun tanpa melewati tutorial; `--start tutorial` masuk
**`tutorial_map` row 36** (marker `Tutorial_s`, lantai 4788) dengan 48 entitas
katalog MIF (Iris, Seal Jewel, kamp Kasias/Golem), init set terekam di tas
(`4:5`×30, `4:25`×30, `4:92`×1 `tp_Chico_Beach03` = scroll skip) dan tombol
**SKIP** client-side yang aktif di zona 31..36. Tanpa `--start`/`--fixture`,
fixture startup dipilih seperti di atas (tutorial bila profil berisi karakter
yang belum pernah masuk dunia, selain itu Pirke), tetapi entry per karakter
dipilih ulang saat masuk dunia: karakter tanpa world selalu masuk tutorial
(map 36), termasuk yang dibuat di sesi yang sama; karakter ber-world masuk
fixture startup/resume. `--start pirke` eksplisit tetap memaksa karakter baru
ke Pirke. `--fixture <file.json>` tetap bisa menunjuk transcript lain dan
menang atas `--start`.
Tutup dialog **Operasi Dasar** melalui X sebelum berjalan. Terrain, input gerak,
NPC statis (nameplate + model), dan teleport SKIP→`Chico_Beach03` sudah diuji
pada probe privat. Gerak/AI NPC dan simulasi server penuh belum tersedia.
Konfirmasi SKIP tertangkap sebagai `0x50 [3][slot]` untuk item skip di tas.

**Profil persisten antar run:** `--profile <dir>` (default mode interaktif:
`qeon/work/lab-profile/`) menyimpan daftar karakter ke `0x12` dan state dunia
per karakter (posisi terakhir, wallet, tas, halaman, owned skill) di dalam
record karakter pada `state.json` (versi 3). Run berikutnya menampilkan
karakter itu di layar pilih (bukan form Buat Karakter) dan memulihkan state
karakter yang dipilih saat masuk dunia; karakter yang belum punya world masuk
tutorial. Posisi dipulihkan bila map terakhir sama dengan map entry; kalau
pemain terakhir di map lain (mis. setelah warp scroll), lab mengirim entry zona
map itu dan menempatkan karakter di posisi tersimpan. Profil v1/v2 lama
dimigrasi otomatis: world bersama versi 2 diberikan ke karakter pertama.
Hapus folder profil untuk mulai dari nol. `--replay` tetap stateless kecuali
`--profile` diberikan. Layout record
`0x12` = `u32 id | u32 packed | u16 | u16 | u32 | 12×9 B item | nama NUL`
(diff level di byte 5), diverifikasi dari capture live 25 Oktober 2026 (arsip lokal).
Variabel yang belum dipulihkan: level di dalam dunia (menunggu M4) dan status
buff. Membuat karakter kedua, kembali ke layar pilih, dan hapus karakter sudah
dijawab di jalur protokol. Hapus karakter: C2S `0x14` (`00 01` + nama dua kali)
menghapus record dari profil dan dijawab S2C `0x14` (`u32 id | u8 status | nama
NUL`) lalu daftar `0x12` baru, mengikuti balasan server live pada capture
`sesi-referensi`.

Tidak ada akun/password dalam alur client ini; "login" adalah pemilihan
server/channel/karakter. Penyesuaian startup hanya di RAM, `.exe` di disk tidak
diubah. Semua byte dua arah tercatat di `artifacts/interactive-<waktu>/`.
Hentikan dengan menutup game atau Ctrl-C di terminal.

Jalur interaktif memakai **desktop dan loopback host**, bukan namespace privat.
Jangan jalankan dua client pada prefix yang sama atau dua server di port 50000.
Probe `boot-primary.sh` memakai display/jaringan privat. Rekaman byte dua
arah, screenshot, aksi UI, log DLL, identitas executable, dan hash tool disimpan
di folder output. Tambahkan `--dump-image` untuk snapshot image memori.

`work/` dan `artifacts/` tidak masuk Git. Fixture dan skenario kecil berada di
`fixtures/` dan `scenarios/`; hasil visual penting disalin ke dokumentasi riset.

### Mengulang milestone Pirke tanpa desktop pengguna

```sh
timeout 110s bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/pirke-new-run" --duration 80 --lab-startup \
  --world-state --decoded-replies "$PWD/data/fixtures/world-pirke-npc.json" \
  --ui-actions "$PWD/data/scenarios/world-pirke-move.json"
```

Output harus folder baru. `world-state.json` mencatat state2 dan zone97 pada
run yang berhasil; screenshot dan request gerak tetap diperlukan sebagai bukti.
`world-allzero.json` / `world-burst*.json` adalah eksperimen lama, bukan baseline
yang aman. Rincian: [NATIVE-WORLD.md](../docs/research/heva-qeon/NATIVE-WORLD.md).
