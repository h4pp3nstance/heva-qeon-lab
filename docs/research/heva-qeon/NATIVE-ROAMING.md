# Roaming NPC — bagaimana creature bergerak, dan kenapa lab diam

Tanggal: 9 Des 2026. Pertanyaan: musuh di lab tidak bergerak sama sekali dan
hanya membalas bila diserang. Riset langsung ke binary client Qeon lewat REA
(Ghidra 12.2, program `image-patched.bin` sha256
`0ece6c7916b0f7ae275cd5e9e627f22ff084087f7389ba1cb0fbad544d55837d`, dump memori
client yang sama dengan `image_query.py`) plus tabel client dan capture
pembanding-ref yang sudah terdistilasi di `captures/`.

## Jawaban singkat

Client **tidak punya AI roaming mandiri** untuk NPC/mob. Semua gerak entitas
lain datang dari paket S2C server. Server asli mengemudikan roaming dengan
satu frame **S2C `0x47` per kaki jalan** (satu destinasi); client lalu
pathfind dan berjalan sendiri ke sana pada kecepatan baris tabelnya, berhenti
saat tiba. Aggro/chase versi client ada lewat **S2C `0x4d`** (server memberi
target sekali, client mengejar dan repath sendiri), tetapi tidak ada satu pun
frame `0x4d` di capture pembanding yang diperiksa, jadi lab meniru pola capture:
koreksi lari `0x47` berkala ke posisi pemain. Lab sebelumnya tidak mengirim
keduanya sama sekali: `ZoneCombat` murni reaktif terhadap frame C2S, dan
balasan hanya keluar dari `_counter` setelah pemain memukul, sekali per mob.

## 1. Client tidak roaming sendiri

- Pencarian string REA atas inventory Ghidra: `wander`, `patrol`, `roam`,
  `AIMove`, `pathfind`, `ANpc`, `ACharacterAI` — nol hasil. Satu-satunya hit
  `MoveTo` adalah string skill `STRID_CVC_MOVETOWN` di `0x71f3c8`.
  Cakupan terbatas pada string terdefinisi Ghidra; bukan bukti mutlak
  atas seluruh byte binary, tetapi sejalan dengan handler di bawah.
- Semua pemanggil `FUN_00482230` (penulis posisi + snap terrain
  `FUN_0049696c`, dipakai semua handler gerak) terdaftar lewat
  `procedure_callers` REA: handler paket `0x3e`/`0x42`/`0x43`/`0x46`/`0x48`/
  `0x49`/`0x19`/`0x60`/`0x7a`, pembuatan objek pemain, loader portal/device,
  dan helper spawn/cutscene `0x4882fb`. Tidak ada loop update NPC yang
  memindahkan creature tanpa paket yang mendahuluinya.
- Vtable objek spawn `0x42` di `0x6e9a3c`; slot +4 (`0x492d80`) mengembalikan
  konstanta **6** — inilah "type" yang dicek handler gerak. Pemain type 9
  (vtable `0x6e9464`), device/picker type 6/7 di jalur lain.

## 2. Paket gerak S2C di client Qeon

Dispatcher play memetakan opcode ke handler berikut (peta lengkap:
`opcode-handlers.json`). `in_ECX` di pseudocode REA adalah buffer recv;
offset body = offset itu dikurangi 6 (header).

| S2C | Handler | Body | Perilaku client |
|---|---|---|---|
| `0x19` | `0x4e4063` | `[id u16][packed pos 8]` (+ opsional byte di +16) | Snap posisi (`FUN_482230`) + heading. Varian panjang dengan byte terakhir 1 memainkan efek `MON_TELEPORT_01/02`. Teleport, bukan jalan. |
| `0x46` | `0x4d9d0c` | `[id u16][packed pos 8]` | Snap posisi, bersihkan flag lock `0x20000` di entitas+0x1b0, lalu anim berhenti/jalan tergantung state. Mengabaikan type 9. |
| `0x48` | `0x4d9fcb` | `[id u16][packed pos 8]` | Snap posisi + heading vfunc+0x34 untuk non-pemain. Type 9 ke vfunc lain. |
| `0x49` | `0x4d9e32` | `[id u16][packed pos 8]` | Snap posisi, heading vfunc+0x98, lalu `FUN_4809a2` menyalakan anim `0x2101`. Mengabaikan type 9. |
| `0x47` | `0x4d9f1f` | `[id u16][packed pos 8][tail u16]` | **Jalan-ke-destinasi.** Hanya type 6/7. Bit 0 flag gerak entitas+0x1b0 = (heading 9 bit ≠ 0); lalu vfunc+0x3c(vec int xyz, tail). |
| `0x4d` | `0x4e1549` | `[id u16][packed pos 8][tail u16][target id u16]`, frame > 18 B | **Chase target.** Hanya type 6/7. Vfunc+0x40(vec int, tail, target id); menyimpan target id di entitas+0x454 untuk update client. Frame 18 B persis ditolak handler (`*in_ECX == 0x12` return). |

### Rantai `0x47` (roaming)

`0x4d9f1f` membongkar packed pos menjadi vektor int (skala 1/100 m baru
diterapkan di `FUN_496dce`) dan memanggil vfunc+0x3c. Untuk vtable NPC
(`0x6e9a3c`+0x3c = `0x4926a9`, MoveTo):

1. `FUN_492299(vec, tail, 1)` memvalidasi target (`FUN_4913b9`), lalu
   pathfind lewat `FUN_51b3df(*(world+0xcdc), vec, mode)` — objek navigasi
   dunia. Tanpa path (atau field mode entitas nol), cabang langsung
   snap dengan konversi terrain `FUN_496dce` + `FUN_482230`.
2. Sukses: simpan destinasi di entitas+0x488, set kecepatan animasi dari
   vfunc model +0xf4 (jalan) / +0xf8 (lari) dipilih oleh flag bit0,
   nyalakan anim jalan `0x2101`, set word state entitas+0x1b4 = 1. Bila
   `tail` ≠ 0, kecepatan diskalakan `panjangPath/tail` — di semua capture
   `tail` selalu 0 (kecepatan default baris).
3. Gagal pathfind: `FUN_49203e` — anim 0, word state +0x1b4 = 0.
4. Per-frame update model/path mengintegrasikan gerak menuju destinasi;
   handler chase `FUN_493286` (AObjNPC) menunjukkan state word yang sama:
   0 = diam, 1 = jalan ke posisi, 2 = mengejar target.

### Rantai `0x4d` (chase)

vfunc+0x40 NPC = `FUN_492788` (assert dari `src/AObjNPC.cpp` baris `0x235`:
target harus `IsChar()`). Ia menyimpan target id (+0x454), set flag gerak,
mengambil posisi target hidup dari model, dan bila jarak sudah di dalam
radius entitas+0x1b8 menyetop (`FUN_4920b2(1)`, state word = 2 = tiba).
Update `FUN_493286` lalu menjaga chase tetap hidup client-side: repath
bila perlu (`FUN_49305a`/`FUN_492984`), berhenti bila target hilang/mati.
`FUN_4933cc` adalah cek "target dalam jangkauan skill" (radius dari
`FUN_487c5c`). Handler `0x4d` juga memainkan suara `MON_SURPRISE01` saat
target baru adalah pemain lokal — suara aggro yang bisa didengar pemain.

## 3. Bukti capture server asli (pembanding-ref, `captures/`)

Frame terdistilasi di `20261025-190213.txt` (sesi 454 detik):

- S2C `0x47`: **389 frame**, 29 id creature, semua body 12 B
  `[id][packed][0000]`, heading hanya nilai **0 atau 1** (301× nol,
  88× satu). Heading di sini murni pemilih jalan/lari oleh handler
  `0x4d9f1f`, bukan arah hadap.
- NPC kota id 2020 menerima destinasi baru tiap 5–9 detik, selalu dalam
  ±500 unit dari titik (±16300, ±13400) — satu frame per kaki jalan,
  persis rantai MoveTo di §2. Frame tiba (heading 0) datang sebagai
  koreksi posisi sesekali, bukan penanda berhenti.
- `20261021-131634.txt`: mob 4042–4044 menerima koreksi `0x47`
  heading 1 tiap ~0,45 detik selama combat — pola server yang mengejar
  dengan koreksi posisi, karena server pembanding tidak memakai `0x4d`:
  **nol** frame S2C `0x4d` di ketiga capture yang dihitung
  (`20261025-190213`, `20261021-131634`, `20261020-061441`).
- Pemain lain teramati bergerak lewat `0x49` berkala + `0x46`/`0x48` —
  jalur snap, bukan jalur `0x47` (handler `0x47` memang menolak type 9).

## 4. Data tabel yang memilih perilaku

`data/heva_npc.xtb` (3501 baris; client dan server berbagi tabel yang sama):

| Kolom | Arti | Contoh |
|---|---|---|
| c4 | jenis: 0–2 mob, 3–4 boss, 101 npc, 103 guard, 106 teleport | echinoid c4=0 |
| c25 | 사정거리, jangkauan serang | echinoid 70, kador 150 |
| c26 / c27 | 걷기/뛰기 속도, kecepatan jalan/lari | echinoid 187/345 |
| c28 | Id AI (lihat `list_newai.xtb`) | `AI_MON_Defense1` |
| c37 | 1 = NPC lingkungan, 2 = NPC lingkungan bergerak | hanya 32 baris bernilai 2 |
| c46 | pekerjaan NPC: 0 = non-agresif, 2 = 선공 (menyerang duluan) | kador 2 walau AI-nya defense |

`list_newai.xtb` memberi nama AI + file skrip server `.aip` (tidak ada di
ekstraksi client `extracted/core/` yang diperiksa) dan deskripsi Korea:
`AI_MON_Defense1` = "비선공" (tidak menyerang duluan),
`AI_MON_Attack1/2/3` = "선공" (menyerang duluan), `AI_NPC_GUARD1` =
"이동 없이 주변 선공" (diam, menyerang sekitar), `AI_NPC_Attack1` =
"이동하며 주변 선공" (bergerak sambil menyerang sekitar),
`N_AI_SHOP01` = "비선공 / 고정" (tidak agresif, tetap), `N_AI_GUARD01` =
"선공 / 시야10m / 고정 / 리젠위치15m 이상일 시 회귀" (agresif, pandangan
10 m, tetap, kembali tepat ke titik regen bila >15 m). Angka pandangan/
leash per-AI mob ada di file `.aip` sisi server yang tidak tersedia di data
client; hanya pola guard itu yang terukur dari tabel.

Spawn mob dari `[REGEN Point]` MIF membawa pusat pool + `radius` (Chico
Beach03: 1200 unit) — rumah/leash alami untuk wander. NPC ramah dari
`[NPC/MOB]` tidak punya radius; katalog lab hanya membawa posisi MIF.

## 5. Kenapa lab diam (sebab di server lab, bukan client)

`ZoneCombat` (`server/hevalab/labserver/combat.py`) sebelum perubahan ini:

- `answer()` hanya bereaksi ke frame C2S (swing/skill/target/respawn);
  tidak ada timer, tidak ada status wander/aggro per mob.
- `_counter()` hanya dipanggil dari `_hit()`/`_skill_damage()` — sesudah
  pemain memukul — dan hanya sekali per mob (`countered` set). Itulah
  persis gejala "diam total, menyerang hanya bila diserang".
- Tidak ada builder S2C `0x47`/`0x4d` untuk mob; satu-satunya pemakai
  `0x47` adalah follow clone di shop.

## 6. Implementasi lab (9 Des 2026)

- `server/hevalab/labserver/constants.py`: konstanta tick roaming
  (`ZONE_ROAM_*`). Sight 1000 (10 m) dan leash 2500 adalah pilihan lab
  mengikuti pola `N_AI_GUARD01` di atas; angka `.aip` asli tidak tersedia.
- `server/hevalab/labserver/proto.py`: `pack_position` pasangan `unpack_position`.
- `tools/catalog-gen/npc_stats.ts` + `data/catalog/npc-stats.json`: kolom baru
  c25/c26/c27/c28/c37/c46 per baris.
- `load_zone_mobs`: pusat pool (`home_x/home_z`), `radius`, `y`, `range`,
  `walk`, `run`, `ai`, `job` pada dict mob.
- `ZoneCombat._roam_tick` (dipanggil `DeferredReplies` tiap 0,5 detik
  lewat `set_scheduler`, hanya di sesi interaktif):
  - posisi logis mob diinterpolasi dari kaki aktif memakai kecepatan baris;
  - wander: ping-pong spawn↔pusat pool sebagai destinasi logis yang
    digerakkan stream `0x49` terinterpolasi tiap tick (bukan leg
    `0x47` — MoveTo-nya hang untuk destinasi luar navmesh, lihat
    catatan freeze), jeda idle acak 1–4 detik antar kaki, stop
    `0x46` saat tiba, hanya dalam AOI 3000 unit dari pemain;
  - hostile (AI mengandung `Attack`/`ARENA` atau awalan `AI_MON_FAST`):
    aggro bila pemain dalam sight, mengejar lewat stream `0x49`
    yang sama ke posisi pemain terkini, gigitan berulang cooldown 2 detik memakai
    pacing/floor `_bite` yang sama dengan counter;
  - defense AI: aggro hanya setelah terkena hit (`_counter` menyalakan
    flag aggro) — perilaku balasan yang sudah ada, kini dengan gerak nyata
    (diubah 10 Des oleh deviasi lab di bawah);
  - leash: lewat 2500 unit dari pusat pool, aggro gugur dan mob berjalan
    pulang (satu leg `0x47` ke pusat);
  - pemain mati / tidak ada laporan posisi: aggro gugur, wander lanjut.
- Test: `ZoneRoamTest` di `tests/test_zone_combat.py` (5 test);
  suite zone combat 22/22, clone+zone 43/43, ruff bersih atas file berubah.

Tick yang sama berjalan di `TutorialTriggers` untuk map 36 (diperbaiki
9 Des malam sesudah screenshot pengguna menunjukkan Kasias diam):
`ZoneCombat` memang tidak pernah aktif di map tutorial. Aturannya
berbasis kecepatan baris, bukan daftar nama — creature yang fightable
(sudah di-spawn lewat `0x42`) dan barisnya bervspeed > 0 mengejar pemain
dengan koreksi lari `0x47` tiap 0,45 detik dan menggigit pada cooldown
2 detik memakai pacing counter tutorial yang sama; Kasias (206/397),
BloodKnight (232/442), wyvern dan boss arena masuk aturan ini, statue
dan crystal (0/0) tidak pernah bergerak. Transport chase tutorial
bukan leg `0x47` (validasi navmesh client menolaknya untuk spawn lab —
terbukti di sesi manual 9 Des: frame terkirim benar, Kasias diam;
snap `0x19` bergerak tanpa anim) melainkan stream `0x49` posisi
terinterpolasi tiap 0,25 detik: handler `0x49` snap + anim jalan
`0x2101` tanpa validasi navmesh, bentuk broadcast yang sama dengan
gerak pemain lain di capture. Gerbang sight 1500 unit
(`TUTORIAL_ROAM_SIGHT_UNITS`) menahan mover yang ter-spawn dari entry
burst di room berikutnya sampai pemain dekat; creature lazy-spawn
scene (Kasias, BOSS) mengejar tanpa gerbang itu — skrip menyalakannya
untuk bertarung sekarang. Tick berhenti total selama cutscene pause
(`SetPause` skrip .gm), dan practice dummy lab tidak pernah ikut tick
walau meminjam baris Kasias. Field Y pada leg `0x47` adalah tinggi
placement creature (bukan 0). Posisi logis creature tercermin ke
`monster["x"/"z"]` supaya swing tanpa target tetap mengukur jarak ke
creature yang bergerak.

**Freeze MoveTo `0x47` (probe `roam-probe-03` s.d. `18`, koreksi
10 Des dari audit subagent + hash screenshot).** Boot scripted
membuktikan tick mengirim leg dengan benar (frame terverifikasi di
stream S2C), tetapi run dengan leg `0x47` burst ke destinasi
map-wide membeku total di batch pertama (06/09/10/11/13/14):
screenshot berhenti berubah, window hidup sampai harness membunuh
di akhir durasi, tanpa exception. Pelakunya hang di dalam MoveTo
`0x47` (vcall `+0x3c`) untuk destinasi di luar navmesh/terrain —
bukan HackShield: exception `EHSvc.dll` offset `0x?E1FA` yang dulu
disangka alamat crash ternyata muncul sekali di startup semua run
(dan tertangani SEH internalnya), termasuk control tanpa leg.
Probe `0x49` (15) bertahan penuh 113 leg map-wide; probe satu leg
`0x47` (07/08/12) bertahan. Karena itu transport produksi sekarang
bukan `0x47`: tutorial memakai satu order chase `0x4d` per
aktivasi (upkeep client per-frame, manual-verified halus), zona
memakai stream `0x49` posisi terinterpolasi yang dibatasi AOI
3000 unit dari pemain (stream semua 217 mob pantai pada 20 Hz
membekukan sesi manual resume; lihat HANDOFF). Freeze sesi resume
pantai sendiri terbukti dari double-entry persistence, bukan
stream (audit sesi 053313).

**Deviasi lab zona (10 Des 2026, keputusan pengguna).** Di pantai semua
mob katalog adalah AI Defense, dan sesi manual 10 Des (run `062630`)
membuktikan tick zona mengirim stream `0x49` dengan benar (677 frame,
XZ bergerak di wire) tetapi pengguna melihat mob diam dan tidak pernah
menyerang. Tiga deviasi lab diterapkan di `ZoneCombat`, semuanya
berlabel lab dan tidak mengubah kontrak wire:

- Defense AI meng-aggro dalam sight pendek `ZONE_ROAM_DEFENSE_SIGHT_UNITS`
  = 400 unit (4 m); hostile tetap 1000. Tanpa ini tidak ada mob pantai
  yang memulai pertarungan, karena tabelnya memang non-agresif.
- Geometri jarak serang diukur ke posisi logis `rx/rz`, bukan titik
  spawn spiral: `_mob_advance` mencerminkan posisi ke `x/z` tiap
  langkah (pola driver tutorial), swing bertarget ditolak di luar
  `ZONE_COMBAT_RANGE_UNITS` dari posisi logis, dan `_bite` menolak
  gigitan di luar jangkauan baris + allowance. Audit run `100323`
  menemukan hit masuk dari 952 unit karena pengukuran lama memakai
  `x/z` statis.
- Cap damage per hit masuk = sepertiga pool (`_hit_cap`, diteruskan ke
  `zone_damage_roll(max_damage=...)`): roll fitted (attack 189+) terhadap
  echinoid 81 HP sebelumnya selalu one-shot, sehingga cabang `_counter`
  tidak pernah tercapai (nol event `zone_counter` di semua run pagi itu).
  Baris kuat yang roll-nya di bawah cap tidak berubah angkanya.
- Wander dari pusat pool pergi ke titik ring dalam radius pool
  (`radius*0.75`, maks `ZONE_ROAM_WANDER_MAX_UNITS` = 900), bukan lagi
  ping-pong rumah<->titik spiral spawn (<=240 unit); stagger leg pertama
  dipersempit dari ~31 detik menjadi 1-6 detik.
- Re-arm saat pindah map: `ZoneCombat` memeriksa `map_state` bersama
  pada `answer()` dan tiap tick; berubahnya map memuat ulang tabel mob
  scene tujuan lewat `_load_scene_mobs` dan memulai ulang grace masuk.
  Map tanpa katalog monster kini meng-arm placeholder inert (bukan
  None), supaya warp portal di tengah sesi tetap punya driver yang
  me-rearm. Map tutorial (36) selalu membersihkan tabel. Titik
  respawn mengikuti scene hasil re-arm terakhir: mati di zona hasil
  resume/warp me-reenter zona itu (dan snapshot profil menyimpan
  peta yang sama), bukan kembali ke scene fixture startup (run
  `100323`: mati di pantai, respawn Pirke, titik simpan Kai Bird's
  Nest tertimpa di snapshot disconnect).

Verifikasi visual di client untuk stream zona `0x49` (amplitudo ring
baru terlihat bergerak atau tidak) tetap menunggu sesi manual pengguna
sesudah restart lab; bukti yang ada baru wire benar dan boot probe
tanpa crash.

Sisa yang sengaja belum dikerjakan: roaming NPC ramah. Mekanismenya sama
(`0x42` spawn + leg `0x47`), tetapi hampir semua NPC kota adalah
`N_AI_SHOP01` (tetap) — hanya baris c37=2 (32 baris) atau AI bergerak yang
boleh jalan, dan lab belum punya driver pemilik id NPC yang di-spawn lewat
fixture entry. Mob hostile katalog Beach03 ternyata semuanya AI defense;
mob `AI_MON_Attack*` ada di zona lain dan akan mengejar lewat tick yang sama
begitu dimainkan di zona itu.
