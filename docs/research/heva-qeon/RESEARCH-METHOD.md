# Metode riset native — cara menemukan kontrak dari binary

Dokumen ini mencatat cara riset yang dipakai di lab ini untuk
menemukan kontrak wire dari client, supaya sesi agent berikutnya
tidak mengulang jalan buntu yang sama. Berlaku untuk fitur native
apa pun; contoh-contoh VA di bawah diambil dari riset clone
combat (`NATIVE-CLONE.md`), yang menjadi kasus kerja pertamanya.

Tool yang dipakai adalah kontrak lab yang sudah ada
(`image_query.py` untuk dump, decoder capture yang sudah ada,
tabel `.xtb` lewat `read_xtb` lab) — tidak ada parser baru yang
ditulis untuk artefak run/dump. Kontrak tooling resminya ada di
AGENT-TOOLING; dokumen ini adalah lapisan metode di atasnya,
bukan pengganti.

## 1. Titik masuk murah dulu

1. Baca PLAN/HANDOFF/CLIENT-BUILDS dan dokumen `NATIVE-*.md`
   yang bersinggungan sebelum menyentuh binary. Di kasus clone,
   satu baris lama menjadi kunci: lab hanya punya jalur worn
   costume/pet (`NATIVE-TUTORIAL.md`), dan jalur pet/AUTOPET
   sudah terpetakan sampai handler `0x50` (`0x4e27a2`, use-type
   `0x226`). Koreksi pengguna memisahkan AUTOPET (loot pet)
   dari clone combat — tanpa koreksi itu riset akan berhenti
   di jalur yang salah.
2. Dekode tabelnya dulu dengan reader yang ada
   (`labserver/tables.read_xtb`): kolom dan distribusi nilai
   satu tabel sering menjawab separuh pertanyaan (di kasus
   clone: distribusi `아이템타입` 600/611/612/613 dan Resource
   ID kosong pada gear menjawab "yang mana punya model 3D")
   tanpa menyentuh binary sama sekali.
3. Cari katalog opcode yang sudah jadi
   (`qeon/catalog/opcode-handlers.json`) sebelum disasm:
   dari opcode langsung dapat VA handler (mis. `0x7a ->
   0x4de0c2`, `0x51 -> 0x4dfbaa`, `0x47 -> 0x4d9f1f`).

## 2. Dari string ke kode: pemanggil sender adalah jembatannya

Urutan yang bekerja: `strings --match <kata>` pada image →
nama callback UI dan nama tabel (`data/clone_list.xTB`) →
`refs <VA string>` (biasanya satu imm32 per string, di area
registrasi callback `0x40xxxx`) → `disasm` di sekitar
referensi untuk menemukan pola registrasi.

Nama callback yang teregistrasi lewat template terenkripsi
(didekripsi `0x405027`, didaftarkan lewat vcall) **tidak**
langsung memberi VA fungsi. Yang memberi VA adalah pemanggil
sender-nya, dicari dari arah sebaliknya:

- `callsites <sender VA> --args` — selalu pakai
  `--limit 100` dan cek baris `showing X of Y`; output
  default terpotong diam-diam.
- Site yang relevan biasanya menonjol lewat push immediat
  yang tidak biasa (kontainer `0xb`/`0xd` di kasus clone).
- Urutan eksekusi push adalah argumen sender terbalik:
  urutan push = arg terakhir dulu, arg1(container) terakhir.

Bacalah fungsi pemanggilnya utuh (`disasm` rentang lebar,
simpan ke file, grep `cmp`/`call`): di situlah syarat
validasi client dan bentuk frame sebenarnya tertulis
(mis. syarat equip di `0x570f6e`, bentuk `[11][0x0b]` di
`0x570299`).

Dua tabel kecil di `.rdata` sering memvalidasi interpretasi
slot/tipe: count tabel (`[0x7a9e70] = 851` persis baris
`clone_list`) dan tabel required-type (`[0x7726f4] =
[600,611,612,613]`). Nilai 4–6 dword mentah boleh dibaca
sebagai riset; `jumptable` menolak tabel non-VA, jadi jangan
dipaksa — baca nilainya dan tandai sebagai derivasi.

## 3. Handler S2C dan jumptable kontainer

Bila handler memakai jumptable byte-index (pola
`jmp dword [eax*4 + tabel]`), petakan entri dengan
`jumptable <tabel> --count <n> --width 4`. Pemetaan yang
bermakna dibaca dari badan handler tiap entri: offset objek
karakter yang ditulis tiap cabang (tas `+0x122f`, cash
`+0x2836`, clone `+0x4528`) mengidentifikasi kontainer tanpa
menunggu capture. Batas handler antar-entri diambil dari
alamat entri jumptable itu sendiri.

Kontrak frame yang baik ditemukan dari dua arah yang saling
mengunci: katalog opcode memberi VA handler, capture memberi
byte mentah. Offset field ditulis dari pembacaan handler
(`movzx word [ebx+6]`, `[ebx+0x3d]`, dst.) yang dicocokkan
dengan byte capture — bukan tebakan dari struktur capture
saja. Builder apa pun yang lahir dari kontrak itu diuji
byte-exact melawan frame capture (test JS), bukan hanya
dibaca.

## 4. Capture sebagai hakim, bukan sebagai tebakan

Capture terdecode yang sudah ada dipakai untuk hal yang tidak
bisa dijawab statik: isi sync saat entry, urutan frame saat
aksi, distribusi nilai mode. Hitung dengan skrip kecil atas
file `.txt` yang sudah terdecode (bukan parser pcap baru):
parse per (skill, actor, target), hitung kejadian, cek
keberadaan = 0. Kesimpulan "fitur X tidak pernah terjadi"
adalah hitungan nol, bukan kesan.

Bug follow clone adalah pelajaran arah sebaliknya: body
buatan lab salah satu byte karena split capture dibaca
sebagai `[id][01][packed]`, sedangkan handler unpack packed
tepat di body+2. Aturannya: **offset layout dari handler
menang atas tebakan split dari capture.**

## 5. Dari ikon HUD ke sender (order/mode)

Untuk fitur yang dikendalikan tombol HUD atau tombol
keyboard: string ikon (`PetAutoAttack.dds`) → string tombol
(`btnPet*State`) → `refs` keempat VA (biasanya satu kluster
inisialisasi HUD) → fungsi inisialisasi itu menyimpan
kontrol di offset tetap → dispatcher klik yang
membandingkan id kontrol terklik dengan slot-slot itu →
handler kecil per tombol → sender bersama. Membaca sender
utuh memberi format wire dan semantik bit dalam satu kali
baca (mode byte di body+0, dispatch internal per bit, cek
jarak dengan fcomp, dst.).

Balasan server dikonfirmasi dari arah berlawanan: handler
opcode yang sama di sisi S2C dispatch pada byte yang sama
dan menulis balik state ke objek yang bersangkutan —
persis cerminan dari sisi kirim. Selalu baca keduanya
sebelum mengklaim semantik sebuah mode.

## 6. Perangkap yang sudah menelan waktu (hindari)

- **Disasm mulai di tengah instruksi.** Linear sweep mulai
  dari alamat yang diminta apa adanya; hasil di tengah
  fungsi terlihat seperti kode sampah (`cmp al,0x70` dari
  immediate alamat string). Selalu verifikasi batas fungsi
  dengan `backwalk`/`funcstart` sebelum membaca.
- **`funcstart` heuristik bisa salah** (kandidat di tengah
  fungsi lain). Cek prologue `55 8b ec` dan konteks
  pemanggil (`refs`) sebelum percaya.
- **`callsites` terpotong diam-diam** di 50 site. Selalu
  `--limit 100` dan cek baris `showing X of Y`.
- **`pattern` byte-search penuh false-positive** dari
  immediate (mis. `3c 70` muncul di dalam alamat
  `0x703d70`). Pakai sebagai penghasil kandidat saja,
  wajib verifikasi disasm.
- **Dump bukan dump primary.** Riset clone memakai dump
  overnight (`a1b6a259…`) karena dump primary tercatat
  (`2fb62235…`) tidak ada di disk sesudah slim. VA
  dicocokkan silang ke katalog opcode dan handler yang
  sudah terdokumentasi, tetapi tetap berstatus wajib
  re-verify di dump yang hash-nya cocok. Jangan pernah
  mencampur VA antar-build (CLIENT-BUILDS.md).
- **Tooling capture bisa rusak oleh environment.**
  Decode pcap sempat gagal dua kali: ts-node dari cache
  npx tidak kompatibel dengan Node 24 (`ts.sys`
  undefined), lalu `MODULE_NOT_FOUND` tsconfig-paths.
  Akarnya `node_modules` tidak ada; `npm ci` dari lockfile
  memperbaikinya. Bila decoder gagal, jangan menulis
  parser pcap pengganti — perbaiki environment atau pakai
  capture yang sudah terdecode.
- **Launcher bisa meracuni pencarian tabel.**
  `play.py` mengeset `QEON_TABLES` ke folder client mentah
  (hanya `.pbz`, tidak ada `.xtb` lepas), sehingga semua
  lookup nama gagal diam-diam di proses live sementara
  test fresh lolos. Bila perilaku live dan test berbeda,
  curigai env/index cache proses live sebelum menyalahkan
  kode: index nama katalog dibangun sekali per proses
  (`_by_name`), dan kegagalan satu tabel saat build pertama
  meracuni sesi penuh (sekarang dibangun ulang sekali
  saat miss). Gejala pembedanya bisa dibuat terlihat
  dengan meletakkan diagnostik di pesan gagalnya sendiri,
  bukan menebak dari luar.
- **Tree tracked bebas pola tertentu.** Test isolasi
  melarang literal server pembanding dan alamat server
  teman di file tracked (`test_legacy_isolation.py`).
  Kutip capture dengan nama sesi netral di kode/komentar/
  test; detail mentah (nama file capture asli, IP) hanya
  di zona docs lokal yang tidak tracked.
- **Jangan berhenti di "terlihat masuk akal".** Setiap
  kontrak yang naik ke implementasi punya minimal satu
  dari: frame capture byte-exact, hitungan nol/positif di
  capture, atau pembacaan handler langsung. Sisanya
  ditulis eksplisit sebagai hipotesis/unknown di dokumen
  kontraknya.
