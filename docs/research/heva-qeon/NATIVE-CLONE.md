# Native Qeon — clone combat (equip, spawn 0x7A, animasi, skill)

Tanggal: **9 Des 2026**. Status: **terimplementasi di lab** (equip/unequip/
spawn/follow/skill, test `test_clone.py` + builder byte-exact di
`world_packets.test.cjs`), **belum lolos uji terima client SE** — penerimaan
visual oleh pengguna masih menunggu sesi manual.

Sumber bukti:

- Disasm dump `qeon/artifacts/overnight-tutorial-20261209-03/image.bin`
  (SHA-256 `a1b6a259…`; dump primary tercatat `2fb62235…` tidak ada di disk
  sesudah slim). VA di bawah cocok dengan katalog
  `qeon/catalog/opcode-handlers.json` dan handler `0x50` yang sudah
  terdokumentasi, tetapi **wajib diverifikasi ulang ke dump primary**
  sebelum dipakai sebagai kontrak implementasi.
- Capture pembanding `capture sesi 2026-10-25`
  (char Py id17, clone terpasang, clone food ~15x). Sesuai PLAN prinsip 2,
  ini hipotesis lintas-build sampai client SE menerimanya.
- Tabel: `clone_list.xtb` (851 baris), `clone_skilltree.xtb`,
  `clone_tribe.xtb`, `clone_book.xtb`, `file_npc.xtb`, `skill_list.xtb`.

Catatan istilah: **AUTOPET** (itemetc type 4, use-type `0x226`, model
`PET\…` di `file_npc`) adalah loot pet kosmetik — bukan clone combat.
Clone combat adalah item **type 5** dari `clone_list.xtb`.

## 1. Identitas item clone

`clone_list.xtb` kolom `아이템타입` (live word row+0x18, tabel global
`[0x7a9e70]` count=851, `[0x7a9e74]` records stride 0x7c):

| 아이템타입 | Isi | Contoh | Resource ID (model) |
|---|---|---|---|
| 600 | creature clone | `P_CI_bird_02_01` | `bird_02` (kolom 1) |
| 611 | pendant clone | `ci_pe_R_Metal` | kosong |
| 612 | ring clone | `ci_ri_R_Metal` | kosong |
| 613 | bead clone | `ci_be_R_Metal` | kosong |

Creature: kolom 10 = scale, 11 = job clone, 12/13 = HP/MP, 14/15 = atk,
20 = def, 27 = range, 32 = trait (1 buff, 2 attack, 3 defense, 4 healer,
5 riding), 34 = race (tribe). Gear 611–613 Resource ID-nya kosong: tidak
punya model sendiri, hanya stat untuk clone.

Slot worn clone (tabel required-type `[0x7726f4] = [600, 611, 612, 613]`,
type-list `[0x772708]` urutan sama):

| Slot kontainer 11 | Isi | Tipe wajib |
|---|---|---|
| 0 | creature | 600 |
| 1 | pendant | 611 |
| 2 | ring | 612 |
| 3 | bead | 613 |

Entri clone adalah **instance unik**: key u64 = type5 | content<<6 |
UID<<20. Contoh capture: storage hi≈`0x1fdffc0001…` (bit25 dword+4 = 0),
creature terpasang hi=`0x5fdffc5e16` (bit25 dword+4 = 1). Bit25 itu yang
dicek `0x570bf2` (entry sudah terpasang → tolak equip ulang dari tas).

Field tail entry (24 B): `0x493de8` membaca dword+8: `&7` = **grade**
clone (menskalakan scale dari word row+0x1c dan satu word stat
row+0x16) dan `(>>3)&0x3f` diteruskan ke setter visual `0x51bc47`.
Contoh worn slot0 capture: +8 = `0x5b` (grade 3, flag 11). Entry
storage di capture yang sama +8 = 0 dan dword+12 berkelompok
(10 untuk slot 1–11, 18 untuk slot 13–18, 3/5/7 untuk slot 29/41/48)
— diduga level atau batch, belum terbukti. Gear worn tail-nya semua
nol. Untuk lab: pindahkan entry apa adanya antar-kontainer; saat
grant clone baru tiru pola storage (hi `0x1fdffc0<seq>`, +12 = 1
sementara) dan tandai sebagai tebakan terlabel.

## 2. Equip: C2S 0x51

Sender `0x4f0f76` (body `[container][cmd][slot][arg4][arg5 u32]`).
Handler UI clone = fungsi di `0x570f6e` (obj jendela `[0x78c3c0]`),
dipanggil dispatcher `0x49e7ab` untuk drop ke jendela clone.

**Pasang dari tas/cash** (jalur utama, `0x570f6e` → tail `0x57112d`):

```text
C2S 0x51 body: [srcContainer=3|4][cmd=0x0b][slot=bagSlot][arg4=destSlot+4][0]
```

- srcContainer 3 = tas (`char+0x12b4`), 4 = cash (`char+0x283b`), dipilih
  dari `srcKind` argumen handler (0→3, 2→4).
- destSlot 0..3 (creature/pe/ri/be). Wire arg4 = destSlot+4. Bila UI tidak
  memberi dest (dest<0), client memetakan tipe→slot sendiri lewat
  `0x570148` (cari di `[0x772708]`) dan mengirim arg4 = indeks tipe
  (0..3) — dua bentuk ini belum dibandingkan di capture; terima keduanya
  di server sampai ada bukti sebaliknya.
- Validasi client sebelum kirim: entry type==5 (`0x57101a cmp al,5`),
  `0x570bf2` (bit25 instance + `char+0x63f0==0`), dest<16, tipe cocok
  slot (`0x5700d8` vs `[0x7726f4+dest*4]`).

Konfirmasi server teman (pembanding): log `Swapped (3:8) <-> (11:0)` =
swap tas slot 8 dengan kontainer 11 slot 0. Bug server mereka:
`syncPlayerEquippedClone` membaca container 0 slot 13..15, bukan
kontainer 11 — akibatnya clone terpasang tidak terdeteksi dan spawn
`0x7A` tidak dikirim. Di lab jangan ulangi kesalahan itu: state clone
worn hidup di **kontainer 11 slot 0..3**, storage di **kontainer 0x0d**.

**Lepas creature** (dari 3 capture, konsisten):

```text
C2S 0x51 body: [11][0x03][slot=0][arg4=bagSlot][0]
```

Contoh: `0b030032…` (20261025 t=350.89), `0b030017…` (20261026-134143),
`0b030002…` (20261027-163514). Gear slot 1..3 bentuk sama (belum ada
contoh capture; inferensi). Balasan terkonfirmasi di capture yang
sama (t=350.818–350.823): sync `0x51` kontainer 3 berisi entry clone
di slot 50 (arg4), kontainer 11 slot 0 di-nol-kan (gear slot 1–3
tetap), lalu `0x45` despawn id clone. Entry di tas hi-nya berubah
dari entry worn (UID/seq digenerate ulang server); lab boleh
mempertahankan entry apa adanya.

**Aktifkan dari jendela clone** (`0x570299`, caller dispatcher dest=0x2e):
entry dibaca dari kontainer 11 slot+4, tipe dicek vs `[0x7726f4+mode*4]`,
lalu kirim `[11][0x0b][slot+4][mode+4][0]`. Semantik persisnya
(summon-toggle vs pindah storage→worn) belum terbukti; jangan kirim dari
lab sampai ada capture yang menunjukkannya.

Balasan yang diharapkan server (dari handler S2C `0x51` `0x4dfbaa`):
record kontainer tujuan + record kontainer asal. Handler kontainer 11
(`0x4e01e1`) menulis ke `char+0x4528` (slot<4: refresh khusus slot 0,
salin ke `[0x79fe98]+0x4bc`; slot>=4: refresh jendela `0x5717a1`).
Handler kontainer 0x0d ada di jumptable `[0x0d]=0x4e0334`.

## 3. Sync S2C 0x51 (kontainer 11 dan 0x0d)

Format frame (handler `0x4dfbaa`): body = `[0x00][count u8]` + record
26 B berulang `[container u8][slot u8][entry 24 B]`. Count = byte body+1
& 0x7f. Frame boleh campur kontainer.

Urutan world-entry live (capture 20261025, t=2.519–2.582, sesudah
`0x16` sub3, `0x16` sub0, `0x23`):

```text
0x51 kontainer 2 (tas) -> 0x51 kontainer 3 -> 0x51 kontainer 4 (cash)
-> 0x51 kontainer 0/1/7/8/9/10 (nol) -> 0x51 kontainer 11 (worn 0..3)
-> 0x51 kontainer 0x0d (storage clone) -> 0x87
-> 0x51 kontainer 0/1/7… lagi -> 0x16 sub 0xe0 -> 0x51 kontainer 10 (wallet)
-> 0x01 -> 0x61 -> spawn 0x42 …
```

Contoh isi capture itu: kontainer 11 slot0 = content 26
(`P_CI_bird_02_01`, trait 3), slot1/2/3 = content 565/625/685
(`ci_pe_R_Metal`, `ci_ri_R_Metal`, `ci_be_R_Metal`). Kontainer 0x0d =
17 creature storage (content 1,3,4,7,8,10,…). Lab cukup mengirim
kontainer 11 + 0x0d sesudah sync tas world-entry (setelah `0x16` sub0xe2
agar validator mall lolos, sama seperti syarat subtipe 4).

## 4. Spawn clone di dunia: S2C 0x7A

Handler `0x4de0c2` (katalog opcode `0x7a`). Body 82 B (payload sesudah
header 6 B):

| Offset body | Isi | Bukti |
|---|---|---|
| +0 | world id clone u16 (2400 di capture) | `0x4de0d0` |
| +2 | packed position 8 B (format `0x15`/`0x42`) | `0x4de189` → `0x4d9463` |
| +10..+0x36 | konstanta spawn (salin template capture: `0000 dc00 00 a7180000 a7180000 16…`, posisi kedua di +0x28) | byte capture |
| +0x37 | owner id u16 (17) | `0x4de12e`, disimpan obj+0x5a4 |
| +0x39 | entry clone 24 B (sama persis entri kontainer 11 slot 0) | `0x4de0fe` |

Alur handler: lookup object by id (gagal bila sudah ada) → factory
`0x4880c8(id, content, id, owner, flags)` (flags = hash dword entry+0x10
& 0x1f) → bila object milik pemain sendiri (`vcall+0x4c`), salin entry ke
`char+0x452c` (slot0 worn) → `0x493de8(obj, entry)` memasang model/stat →
unpack posisi → cek relasi owner (`0x47eaeb` pada `char+0x5f60`).

Di capture, `0x7A` dikirim: saat world entry (id 2400 milik pemain +
id-id clone pemain lain di zona), sesudah despawn `0x45` saat re-entry
zona (t=14.597), dan ulang saat clone berpindah jauh (t=15.303, 24.672,
24.940 — posisi baru, id sama). Clone pemain lain di zona yang sama
juga spawn dengan `0x7A` yang entry-nya entri mereka.

Despawn: S2C `0x45` body = daftar u16 id (handler `0x4d9b8d`, sama
dengan despawn creature lain).

## 5. Model 3D, animasi, follow

Model clone **tidak** lewat paket: client menurunkan dari content.

```text
clone_list.content -> kolom Resource ID (mis. bird_02, echinoid)
  -> file_npc.NAME ID yang sama -> body .PBS/.PBM + animasi
  -> scale dari clone_list kolom 10
```

`file_npc.xtb` per model memuat: idle (대기1), walk (걷기), run (뛰기),
attack1 (공격1), hit (맞기1), down, spawn (출현), die (죽기), skill1
casting (스킬1), part mesh/texture folder (파츠1–3), effect slot 1–5,
sound atk/dmg/die, dan **클론 스킬1/2/3** (animasi skill clone per model:
1=heal+weak attack, 2=strong heal+narrow AoE, 3=strong attack+wide AoE).

Preview 3D di jendela clone adalah kontrol UI `IconClone3DView` —
client-side dari entry terpilih, tidak butuh paket server khusus.

Follow/gerak: server mengirim sync gerak creature biasa
**S2C `0x47`** (handler `0x4d9f1f`) untuk id clone, tetapi hanya
**11 frame dalam sesi 421 detik** di capture 20261025 — mengelompok
saat pemain berpindah zona/berlari (t=6.9, 20–33, 276–278), nol saat
clone diam di camp. Artinya salah satu dari dua hal benar: client
melakukan follow lokal untuk objek clone dan `0x47` hanya koreksi
server sesekali, atau server hanya sync saat clone berubah posisi
berarti. Bedakan lewat eksperimen lab: spawn clone via `0x7A` tanpa
`0x47` sama sekali, jalan menjauh, foto apakah clone mengikuti.
Sampai itu terbukti, lab kirim `0x47` koreksi bila pemain bergerak
>800 unit dari titik sinkron terakhir + `0x7A` baru saat warp
(`0x7A` id yang sama sesudah `0x45` teramati di capture).

Uji live pertama di client SE (9 Des, screenshot pengguna): spawn
berhasil (model bird_02, panel clone Lv2 Guardian, HP 1168, gear
terbaca dengan syarat level clone), tetapi clone tidak follow.
Akarnya bug body lab: builder pertama mengirim 13 byte
`[id][01][packed][0000]` padahal handler `0x4d9f1f` unpack packed
tepat di body+2 — byte separator membuat posisi sampah. Body yang
benar 12 byte `[id u16][packed 8][u16]` (trailing word dibaca
handler hanya untuk objek type 6/7). Retest follow sesudah fix
masih menunggu sesi manual berikutnya.

Perintah mode clone dari keyboard (semantik dari pengguna:
**F1** passive attack = menyerang target karakter, **F2** return,
**F3** auto attack, **F4** standby) teridentifikasi statik sesudah
uji live pertama. Tombol HUD `btnPetSubAttackState` /
`btnPetSummonState` / `btnPetAttackState` / `btnPetWaitState`
menyala lewat dispatcher `0x5a1ba3` ke empat sender kecil yang
semuanya bermuara ke `0x4f151e(net, mode, word, word)`:

| Tombol | Sender | Wire mode |
|---|---|---|
| F1 sub-attack | `0x5a16e8` | 1 |
| F2 summon/return | `0x5a16f9` | 2 |
| F3 auto (toggle) | `0x5a170a` | 4 saat on, 0 saat off |
| F4 wait (toggle) | `0x5a1726` | 8 saat on, 0 saat off |

Wire C2S **opcode 0x87**, body `[mode u8][word u16]` (len logis 9).
Mode adalah bitflag stance, bukan enum: bit1 passive (sender
memvalidasi target karakter saat ini dan menulis id-nya ke word;
di luar jangkauan client menolak dengan pesan), bit2 return
(momentary), bit4/bit8 toggle HUD. Balasan server S2C `0x87`
kind `0x81` body 8 B `[0x81][stance][u16][u32]` (handler
`0x4de858` menyimpan stance di objek kontainer clone
`char+0x4528+0x204` dan me-refresh tombol HUD dari bit 2/3);
capture entry membawanya dengan stance `0xff`. Frame C2S mode
`0x80` periodik di capture diabaikan lab.

Implementasi lab: `clone_mode` di shop (default passive 1),
parser `0x87` di `answer_clone_order`, standby mematikan follow
`0x47` dan cast, passive/auto mengizinkan cast, return =
koreksi follow langsung ke posisi pemain, setiap perubahan
stance dijawab S2C `0x81`, entry bundle mengirim stance di
antara sync dan spawn. Belum terbukti di client SE: apakah
tombol HUD berubah dari balasan lab, dan apakah mode 0 dari
toggle-off memang membersihkan semua bit di server asli.

Status clone: S2C `0x56` body 6 B `[id u16][u16][u16]` terkirim
121x untuk clone di capture (handler `0x4e2fc3`; di tutorial
terdokumentasi sebagai sinkronisasi status dengan skala 65000).
Semantik dua u16 terakhir belum dipetakan (diduga HP/max
terpermil); lab boleh kirim `[cloneId][65000][65000]` atau tidak
mengirim sama sekali untuk v1.

## 6. Skill clone (follow-up effect)

Pemicu skill adalah **AI server**, bukan input pemain:

- Pool skill dari `clone_skilltree.xtb` per job clone (`clone_list`
  kolom 11): 6 skill + kolom frekuensi (weighted pick), trait dari
  kolom 32 menentukan peran (buff/attack/defense/healer).
- Frame cast/hit memakai pipeline yang sama dengan skill pemain,
  urutan persis di capture (t=36.620): `0x63`
  `[skill u16][actor u16=cloneId][target u16][tail]`, lalu `0x68`
  `[actor u16]` (marker act/cast-end — jumlahnya 32, sama dengan
  total cast clone 23 attack + 9 buff), lalu `0x66`
  `[target u16][actor u16][skill u16][flag u8][dmg u32]` (short form;
  extended+status seperti skill pemain bila skill punya slot status).
  Di capture: actor 2400 memakai skill 2784
  (`SK_Clone_Act_HateAura_03`) ke mob 2075/2076/2078/2021 (23x),
  skill 2708 (`Sk_Clone_PowerDefense1`) ke pemain 17 (9x). Mob
  membalas clone dengan `0x63` skill 2963/2964. Skill id = **indeks
  baris `skill_list.xtb`** (6051 baris; 190 baris bernama `Sk_Clone_*`).
- **Clone tidak basic attack**: nol frame `0x4e`/`0x4d` dengan actor
  clone dalam 421 detik capture. Seluruh output damage clone lewat
  skill `0x63`. (Basic attack mob ke clone juga berbentuk `0x63`
  skill 2963 — di client pembanding mob basic-nya skill-framed;
  jangan disimpulkan untuk SE tanpa uji.)
- Animasi cast: kode motion di `skill_list` kolom 2 (`캐스팅 시작 모션`
  1/3 pada contoh) memilih kolom 클론 스킬1–3 di `file_npc` model clone;
  efek visual dari definisi skill (effect file) dan slot efek model.
  Semua client-side — server cukup mengirim `0x63` + `0x66` yang benar.
- Cooldown pengamatan di CvC: maks 1 cast per unit per ~1–2 dtk
  (meta `captures/sesi CvC 2026-11-19`).
- Stat skill clone dari `clone_list` creature (HP/MP/atk/magic/hit/
  crit/def/range) ditambah gear 611/612/613. EXP/level clone dan
  fatigue/life masuk payload entri kontainer 11 slot 0 (field persis
  belum dipetakan; byte tail entri capture slot0 berbeda dari storage).
- Clone food: item itemetc dipakai dengan C2S `0x50` container 3
  (frame `0800500000000302` berulang di capture) — server membalas efek
  `0x50` + update entri clone. Resurrection scroll clone memakai
  use-type `0x232` (cabang `0x50` di `0x4e2713`, bukan `0x226` autopet).

Clone tidak punya basic attack teramati (lihat pool di atas) — AI
lab v1 cukup skill saja.

## 7. Rencana implementasi lab (terimplementasi 9 Des 2026)

1. State clone di `QashShop`/profil: worn (4 slot) + storage (kontainer
   0x0d), entri unik dengan encoding UID capture. Persist di profil.
2. Builder S2C `0x51` multi-record di `world_packets.cjs`
   (`buildContainerSync(records)`), kirim kontainer 11 + 0x0d saat
   world entry dan sebagai balasan equip/unequip.
3. C2S `0x51`: terima cmd `0x0b` dari container 3/4 (equip, arg4 dest
   atau dest+4) dan `[11][3]` (unequip); validasi tipe per slot
   600/611/612/613; swap dengan isi slot lama.
4. Spawn: kirim `0x7A` (template capture, patch id/pos/owner/entry)
   saat creature slot0 terpasang/aktif dan saat re-entry; `0x45` saat
   lepas/zona berubah. Verifikasi di client SE: model tampil, scale
   benar, tidak crash.
5. Follow: loop tick lab mengirim `0x47` posisi clone mengikuti pemain;
   idle/walk anim dari client sendiri.
6. Skill: AI clone sederhana (target = target pemain/aggro terdekat,
   weighted pick dari skilltree job, cooldown 1,5 dtk) → `0x63` +
   `0x68` + `0x66` memakai builder yang sudah ada untuk skill pemain
   dengan actor=cloneId. Tanpa basic attack (tidak ada di capture).
   Eksperimen follow pertama: spawn tanpa `0x47` sama sekali, jalan
   menjauh, simpulkan follow client-side atau wajib koreksi server.
7. Acceptance: screenshot model + animasi jalan client SE, cast skill
   dengan efek, `anomalies: []`, lalu baru kontrak ini naik status.

## 8. Unknown yang masih terbuka

- Arti dword+12 entry storage (level? batch?) dan field
  level/exp/hp/mp/fatigue clone di tempat lain (kemungkinan besar
  di luar entry 24 B atau diturunkan client dari grade).
- Bentuk wire dest pada equip jalur auto: arg4 = dest (0..3) vs
  dest+4 (4..7). Server lab terima keduanya (≥4 → −4), log mentah.
- Semantik `[11][0x0b]` dari `0x570299`: hipotesis terkuat
  storage kontainer 11 slot4–7 → worn (arg4 mode+4). Apakah ada
  frame start/stop summon terpisah di luar `0x7A`/`0x45` belum
  terbukti — capture menunjukkan spawn selalu `0x7A`.
- Follow client-side vs koreksi `0x47` server (11 frame/sesi) —
  eksperimen lab penentu di §7 langkah 6.
- Sender C2S untuk order F1–F4 teridentifikasi statik (0x87,
  lihat §5); yang belum terbukti adalah perilaku server asli
  untuk toggle-off mode 0 dan isi word pada mode passive.
- Target selection AI server asli (aggro owner vs target owner).
- Decode ulang pcap `sesi unequip 2026-10-26` gagal di environment
  ini (ts-node npx vs Node 24: `ts.sys` undefined, lalu
  `MODULE_NOT_FOUND` tsconfig-paths). Tidak menghalangi riset ini
  karena unequip terkonfirmasi dari capture 20261025.
- Apakah VA di dokumen ini identik di dump primary (verifikasi wajib).

## 9. Metode riset

Cara jalur riset ini ditemukan (string -> refs -> callsites ->
handler -> capture -> implementasi, plus perangkap yang sudah
menelan waktu) ditulis sebagai dokumen terpisah:
[RESEARCH-METHOD.md](RESEARCH-METHOD.md). Dokumen itu berlaku
umum untuk riset native lab ini; clone adalah kasus kerjanya.
