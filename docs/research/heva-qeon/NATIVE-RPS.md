# Quest reward mini-game "Jan Ken Pon" (가위바위보 / RPS)

Analisis statis 17 Oktober 2026. Semua temuan berasal dari arsip client Qeon
yang sudah terekstrak (`qeon/work/tables/**`) dan dump memori client
`qeon/artifacts/boot-original-04/image.bin` (base image `0x400000`, offset file =
RVA). Tidak ada server asli yang tersedia; perilaku jaringan di bawah ini
dibuktikan dari sisi **client** (sender + handler), bukan dari server.

## 1. Ringkasan

"Jan Ken Pon" adalah **mini-game gunting-batu-kertas** untuk **pengganda hadiah
quest**. Setelah menyelesaikan quest tertentu, jendela hadiah menampilkan tombol
**Challenge**; pemain memilih 가위/바위/보:

- **Menang beruntun** → hadiah EXP quest dikali **2× → 4× → 8× → 16× → 32× → 64×**
  (enam langkah; batas pengali ditentukan per quest).
- **Seri (무)** → boleh mencoba lagi (재도전).
- **Kalah (패)** → EXP quest **dipotong menjadi setengah** dari nilai dasar.
- **Batal (Cancel)** → hadiah kembali **1×** (EXP normal), tanpa pengganda.

Sistem ini dipakai di tiga bentuk: quest level/Request Board (EXP), event
turnamen `EV_ChallengeRPS` (koin berlipat; **hanya sisa string — konten event
sudah dilepas dari client Qeon**, lihat §3.2), dan achievement `HQ_ChallengeH/W`
(Hoflin/Udin; tangga hadiah item 6 langkah). Ada juga lapisan akun: poin
achievement harian, gelar (title), dan sound notifikasi global untuk 32×+.

Klien menyimpan fitur ini sebagai kelas **`CSRPSGame`** (singleton di `0x771f98`)
plus UI **`frmChallengeReward`** di dalam `script/questframe.xml`. Nama internal
berbau "gamble" (YGambleSystem, `UI_GAMBLE_KEY`, partikel `gamble_icon_*`), tetapi
UI-nya terpisah dari **item gamble** (`frmGamble` di `mainframe.xml`; golden box/
slot machine/relic/chaos stone) — lihat §8.

## 2. Aturan main (teks resmi client)

`localize/indonesia/str_message.xtb` (UTF-16LE; kartu `STRID_REWARDGAME_*`):

| Key | ENGLISH (kolom resmi) | KOREAN |
|---|---|---|
| `STRID_REWARDGAME_BRIEF` | "Press the Challenge button to start the Bonus Game. If successful EXP is doubled, however if you fail EXP will be halved." | "도전 버튼을 누르게 되면, 보상게임이 시작됩니다. 도전에 성공하면 해당하는 배수만큼의 경험치를 획득할 수 있게 됩니다. 단, 도전 실패시에는 기본 획득 경험치의 절반으로 줄어듭니다." |
| `STRID_REWARDGAME_SELECT` | "Select rock, paper, or scissors." | "가위, 바위, 보를 선택하세요" |
| `STRID_REWARDGAME_SUCCESS1/2` | "Congratulations!" / "x EXP multiplier" | "축하 합니다. 도전 성공~!!" / "배 경험치를 획득하셨습니다." |
| `STRID_REWARDGAME_FAILED1/2` | "Too bad..." / "EXP Earned is halved" | "도전 실패~!!" / "기본 경험치의 절반 획득" |
| `STRID_REWARDGAME_DRAW1/2` | "Draw" / "Would you like to try again?" | "비겼습니다." / "재도전 하시겠습니까?" |
| `STRID_REWARDGAME_CANCLE` | "If you cancel, you will earn the original EXP" | "취소하게 되면 창이 꺼지며 보상은 1배로 돌아가게 됩니다." |
| `STRID_REWARDGAME_CHALLENGE` | "EXP Multiplier x" | "도전 보상 X" |
| `STRID_REWARDGAME_EXP` | "EXP Earned" | "획득 경험치" |

Translasi Indonesia dari kartu-kartu ini **rusak/salah** (mis. FAILED2 menjadi
"Kamu tidak dapat memperoleh Experience"); jangan pakai kolom Indonesia sebagai
spesifikasi aturan.

Aturan tambahan dari text lain:

- `localize/indonesia/str_tip.xtb` → `TIP_QuestMinigame` (EN): "Upon completing
  certain quests you can participate in a game of Rock, Paper, Scissors. If you
  choose to participate and win the amount of EXP received will double. This can
  be repeated up to 4 times. However, if you lose you will receive no experience
  from the quest." — versi tip ini lebih tua/lebih keras (kalah = 0 EXP) dan
  berbeda dari BRIEF/FAILED2 (kalah = ½ EXP). Gunakan BRIEF sebagai kontrak
  terakhir.
- `str_message.xtb` `STRID_GAMBLEHELPMSG1..3` (help reward game): "보상 게임은
  하루 최대 5회까지 재도전이 가능합니다" (hingga 5 kali coba ulang per hari) dan
  "재도전시 게임머니가 소모되며, 횟수가 늘어날수록 소모되는 비용도 커지게
  됩니다" (coba ulang memakai *game money*, biaya naik tiap percobaan). Angka 5×
  dan jenis biaya ini **belum terverifikasi di runtime**.
- `heva_dailytitle.xtb` `DailyTitle_Qgamble_K01` (EN): "You can get better
  rewards by winning Rock-Paper-Scissors in certain quests; you earn daily
  achieve points by winning; RPS quests are also given by Request Board on the
  field; Reward EXP of double to 64 times if you win. Only 50% if you lose."
  TIP-nya: menang 2×=2 pts, 4×=4 pts, 16×=6 pts, 32×=8 pts, maksimum 10 pts/hari.
- Sound `file_sound.xtb`: `UI-가위바위보 시작/승/무/패`, `UI-2~4배`, `UI-8~16배`,
  `UI-32배`, `UI-64배`, `UI-32배이상 전체공지` — ada pengumuman **seluruh server
  untuk hasil 32×+**.

## 3. Pemakaian pada quest

### 3.1 Quest level / Request Board — pengali EXP

`quest_ep2.xtb` (region ID: `quest_ep2_ID.xTB`, dipilih lewat
`system_option.xtb` `Server_Op_Quest = quest_ep2_ID.xTB` untuk INDONESIA) punya
kolom **`도전 여부(2 4 8 …64)`** = "ada tantangan (2/4/8…64)".

Distribusi nilai pada 2301 baris: `''`=2105, `8`=8, `16`=4, `32`=140, `64`=27,
`1032`=13, `1064`=4 → **196 quest** punya flag tantangan. Contoh:

| QuestID | Lv | file | EXP dasar | 도전 | catatan |
|---|---|---|---|---|---|
| `LV004_01_2` | 4 | `Event/Level/Lv10/LV004_01_2.evt` | 440 | 8 | satu rangkaian dengan `LV004_01_1` (hadiah `Gb_LuckQuestItem_Stone`) |
| `LV007_01_1` | 7 | `Event/Level/Lv10/LV007_01_1.evt` | 1300 | 16 | hadiah `Gb_LuckQuestItem_Sliver` |
| `LV010_01_1` | 10 | `Event/Level/Lv10/LV010_01_1.evt` | 1000 | 16 | hadiah `Gb_LuckQuestItem_Gold` |
| `LV011_02_1` … `LV040_03_5` | 11–40 | `Event/Level/Lv*/*.evt` | — | 32 (kadang 64) | mayoritas |
| `RP004_01_1` … `RP074_01_2` | 4–74 | `Event/Level/Repeat/RP*.evt` | — | 32/64 | quest "Repeat" |
| `CO038_01_1` … `CO073_01_2` | 38–73 | `Event/Level/Repeat/CO*.evt` | — | 1032/64 | varian `_1`=1032, `_2`=64 |
| `HQ_ChallengeH/W(+J)` | 10 | `Event/Event/HQ_Challenge*.evt` | 0 | 1064 | achievement RPS (hadiah item) |
| `HQ_FINDMABLE` | 10 | `Event/Event/HQ_FINDMABLE.evt` | 3000 | 64 | — |

Catatan angka `1032`/`1064`: nilai = `1000 + 32` / `1000 + 64` (hipotesis: bit
tambahan `1000` = mode/papan khusus; belum terbukti). Nilai umum lain 8/16/32/64
= batas pengali tertinggi. Kolom yang sama juga dipakai untuk quest tantangan
dungeon lain, jadi ia adalah satu-satunya penanda "quest bisa ditantang" di data.

Teks tutorial in-game `LV004_03_1` (str_quest) menjelaskan fitur persis:
"의뢰 게시판(Request Board)에서 퀘스트를 받으면 … 완료 경험치로 간단한
가위바위보 미니게임을 할 수 있다냥 … 이기면 경험치가 2배에서 많게는 64배까지"
(Request Board → main RPS → hingga 64× EXP).

### 3.2 Varian event (hanya tersisa string di client Qeon)

- NPC `NPC_Event_RPS_MASTER_N` = "가위바위보 마스터 / Rock-Paper-Scissors
  Master / **Master Of Jan Ken Pon**" (EN) masih ada sebagai string
  (`str_quest` baris 2274), teks questnya di Chico.
- `EV_TicketRPS` (tiket harian dari Master) dan `EV_ChallengeRPS` (turnamen:
  menang 1×=2, 2×=4, 3×=8, 4×=16, 5×=32, 6×=64 **Jankenpon Coin/승리 증표**;
  kalah = 0 koin) hanya tersisa sebagai **string** (`str_quest` baris
  8740–8747).
- **Kontennya sudah dilepas dari versi Qeon**: `quest_ep2_id.xtb` tidak punya
  baris `EV_TicketRPS`/`EV_ChallengeRPS` (50 quest `EV_*` lain ada), tidak ada
  file `Event/Event/EV_*RPS*.evt` di indeks DB1, dan tidak ada baris NPC
  `NPC_Event_RPS_MASTER_N` di `heva_npc.xtb` (hanya 4 NPC `NPC_Event_*` lain).
  Jadi varian ini adalah warisan versi KR/JP, bukan target implementasi Qeon.

### 3.3 Achievement vs NPC toko: Hoflin & Udin (ada di client Qeon)

- `HQ_ChallengeH` — "[Achieve] Challenge to Hoflin": tantang **Hoflin** RPS.
  Hadiah dasar 2 Ariel Coin, lalu per kemenangan: 5 Almion → 5 Alminion →
  2 World Warp Scroll → 1 Golden Key → 1 Protection Stone → 2 Soul Stones
  (6 langkah). Teks JP menambahkan: "kalah pun hadiah sampai sebelum kalah
  tetap didapat".
- `HQ_ChallengeW` — versi **Udin** (hadiah bertema clone).
- Pemetaan NPC di client Qeon (`heva_npc.xtb` + `quest_group.xtb`):
  - **Hoflin** = NPC `mouse_shop` (General Vendor Chico; dialog
    `conversation\chico_etcshop.cvt`), grup quest `Z002_N2085` berisi
    `LV010_01_2`, `DG012_03_1`, **`HQ_ChallengeH`**, **`HQ_ChallengeHJ`**;
  - **Udin** = NPC `NPC_Ha_Rahar_N_N` (nama string 5 NPC "우딘/Udin" dipakai
    ulang di beberapa zona), grup quest `Z002_N2104` berisi **`HQ_ChallengeW`**,
    **`HQ_ChallengeWJ`**;
  - grup `Z002_T0977/T0978/T0988/T0989` memakai quest HQ yang sama (id "T" =
    pemberi kedua, mis. townstone/objek).
- Tiket masuk kedua achievement: item `get_ChallengeH_use` / `get_ChallengeW_use`
  di `quest_item.xtb` baris 977/978 (icon
  `interface\Icon\ETC\Quest\RPC_Challenge.dds`, tipe 515, level 10; varian JP
  `get_ChallengeHJ_use`/`get_ChallengeWJ_use` baris 988/989) — diberikan lewat
  threshold poin daily achievement (`heva_dailytitle.xtb` baris 1–5:
  10 pts→`Gb_Daily_LuckBox01`×1, 30 pts→tiket Hoflin×1, 50 pts→tiket Udin×1,
  70 pts→Hoflin×2, 80 pts→Udin×2).
- File event: `event/event/hq_challengeh.evt` dsb. (biner, isi: `발동체크`,
  `HQ_ChallengeH_REC/RWD`, nama NPC) — logika hadiah ada di server, file client
  hanya memicu cek.

### 3.4 Lapisan akun: achievement harian & gelar

- `heva_dailytitle.xtb` `DailyTitle_Qgamble_K01` (score `Daily_Qgamble`, maks 10
  pts/hari) — poin dari kemenangan RPS (2/4/6/8 pts untuk 2×/4×/16×/32×).
- `heva_title_id.xtb`: `Title_QST_GB_01..05` (goal type **`Title_Qgamble_stage`**,
  target 4/8/16/32/64 = pengali RPS) dan `Title_QST_GB_06/07` (counter
  `count_33` 10×/30× pada 32×+). Nama gelar ada di `str_basic`
  (`NAME_Title_QST_GB_*`, mis. "가위바위보 신 / God JanKenPon").

## 4. Client UI

`core.pbz` → `script/questframe.xml` (diextrak; hash di §9) memuat:

- `frmChallengeReward` (`imgQusetGameBaseFrameTop`) — jendela permainan:
  - tombol pilihan: `btnChallengeRwardScissors` / `btnChallengeRwardRock` /
    `btnChallengeRwardPaper` (kartu `imgQusetCompensationGame*`);
  - icon besar NPC: `IconChallengeChoiceScissors/Rock/Paper`
    (`imgQusetGameNPC*Big`);
  - ikon tangan NPC: `IconChallengeRewardScissors/Rock/Paper`;
  - teks hasil: `IconChallengeRewardWinText/LoseText/DrawText`,
    `strUpText`/`strDownText`, `strRewardExpText`/`strExpText`
    (rect `rectChallengeRewardExpStr`), NPC text, `IconChallengeRewardKiaMark`;
  - tangga hadiah: `IconChallengeRewardCnt1..6` (gambar
    `imgQuestGameGawibawibo01/02/03`) + `IconChallengeRewardCheck1..6` +
    `IconChallengeRewardItem` (array 6×1) — enam langkah 2×…64×;
  - tombol aksi: `btnGameChallenge` (도전), `btnGameCompensation` (ambil hadiah),
    `btnGameCancel` (batal).
- `frmQuestGameGuide` — jendela bantuan (`STRID_GAMBLEHELPMSG%d`).
- Penanda di daftar quest: `IconNpcQuestGameGawibawibo` /
  `IconUsrQuestGameGawibawibo`, `iconNpcQstMultiple`/`iconUsrQstMultiple`
  ("Win-win" `imgQuestGameGawibawiboWinwin`), `strNpcQstExpRequital`.

Dump client (`image.bin`) memuat string/kelas yang mengonfirmasi implementasi:

- `.?AVCSRPSGame@@` (RTTI) @ `0x771f8c`; singleton `this` di `0x771f98` dengan
  vtable `0x7056c8`; string `SRPSGame` @ `0x7056d0`.
- `RewardGameControls()` @ `0x6d4e94` (nama pengendali UI), `Server_OP_Challenge`,
  `Daily_Qgamble`, `Title_Qgamble_stage`, `strPScore`, `UI_GAMBLE_KEY`,
  sound `SND_UI_RULLETSTART`, `SND_UI_SLOTWINDOW`, partikel
  `effect/particle/system/gamble_icon_glow01|lose|same|success.ptc`.
- Alamat fungsi kunci CSRPSGame (image dump):
  - `0x547256` bangun jendela + ikat tombol (dipanggil via `0x402e4a`);
  - `0x547c3f(this, mode, flag)` — tampilkan hasil. Bukti dari string yang
    dipasang tiap cabang:
    - `mode=1` **menang**: tangan NPC = `(pilihan+2) % 3`
      (`STRID_REWARDGAME_SUCCESS1` + `STRID_REWARDGAME_CHALLENGE`
      "EXP Multiplier x" diisi dari word `[obj+0xF4]`);
    - `mode=0` **seri**: tangan NPC = sama dengan pemain, memakai
      `GAMBLEl_SAME_icon_glow_ready` + `STRID_REWARDGAME_DRAW1/2`;
    - `mode=2` **kalah**: tangan NPC = `(pilihan+1) % 3`, memakai
      `GAMBLEl_LOSE_icon_glow_ready` + `STRID_REWARDGAME_FAILED1/2`
      ("EXP halved").
    Urutan pilihan = **0=gunting, 1=batu, 2=kertas** (tombol UI tersusun
    gunting→batu→kertas; modulo cocok dengan +1 kalah / +2 menang).
  - `0x548081(this, show, id)` — tampil/sembunyikan jendela (± sound);
  - `0x54811d(this, ctrlId)` — klik ikon pilihan (set field obj+0xD8);
  - `0x5482be(this)` — tick animasi (timer, `imgQuestGameGawibawiboRounding`);
  - `0x5484cc` — filter input jenis kontrol.

## 5. Protokol (dari client, kedua arah pakai opcode `0x52`)

Dispatcher play: `0x4d1c8d` membaca word proto dari pesan, memetakan lewat byte
table `0x4d22f6` (0x63 = tidak valid) → jump table `0x4d2166`.

- **S2C `0x52`** → handler `0x4e7668` (stub `0x4d1e4b`). Body diawali byte
  subtipe di offset pesan `+6`; cabang yang terbaca:
  `1`, `3`, `5`, `7`, `9`, `10`, `11`(`0xb`), `12`, `13`, `14`, `15`, dan `>15`.
  - subtipe **1**: grant item (lookup `0x4b285e`; jika item punya field lanjutan
    → entri inventory + **sync tas penuh `0x50e634`**);
  - subtipe **3/5**: item lookup + `0x50e634` (sync tas), subtipe 5 membaca
    dword item `[esi+8]`;
  - subtipe **11**: **menang** — cari nilai lookup dari word `body+2`, lalu
    `min(count, lookup)` disimpan ke word pengali `[obj+0xF4]` (`0x77208c`) dan
    `0x547c3f(1, 0)`; jalur `count >= lookup` memakai `0x547c3f(1, 1)`;
  - subtipe **12**: **kalah** — reset pengali `[obj+0xF4] = 0` dan
    `0x547c3f(2, 1)`;
  - subtipe **13**: **seri** — `0x547c3f(0, 0)`;
  - subtipe **14**: **menang (varian)** — jika gerbang `[0x771fb4]→vtable+0x2c`
    lolos, `0x547c3f(1, [obj+0xDC])`;
  - subtipe **10**: menulis pengali dari word `body+6` ke `[obj+0xF4]` (hanya
    bila flag tampil/aktif `[obj+0xF6/F7]` menyala) lalu masuk tail grant item;
  - subtipe **15**: loop beberapa item (byte count + array dword) untuk
    ditambahkan;
  - subtipe **7**: tail bersama `0x4e798f` (grant item hadiah + pesan UI;
    dipakai juga oleh subtipe 10) — bukan panggilan CSRPSGame;
  - subtipe **9**: memperbarui teks kontrol UI memakai string
    `STRID_CHAT_TIME_OVER` (semantik belum dipetakan).

  Field objek CSRPSGame yang terbukti dipakai: `obj+0xD8` = indeks pilihan
  pemain (0/1/2), `obj+0xDC` = nilai tersimpan (dipakai subtipe 14/penutupan),
  `obj+0xF4` (=`0x77208c`) = pengali kemenangan, `obj+0xF6`/`F7` = flag tampil/
  aktif, `obj+0xE0` = jumlah langkah, `obj+0xFC/0xFE/0x100` = tiga field kiriman
  (belum dipetakan artinya).
- **C2S `0x52`** → writer `0x4ed5da` (family penulis pesan di `0x4ed5xx`):
  body tetap **7 byte**: `[u8 arg1][u16 arg2][u16 arg3][u8 arg4][u8 arg5]`,
  size di `[msg+0x10] = 0xd`, proto di `[msg+0x12] = 0x52`.
  Pemanggil yang teridentifikasi (scan rel32 `call`):
  - `0x5478f6` & `0x5484b5` (di dalam CSRPSGame): `arg1 = 5`, arg2=`obj+0xFC`,
    arg3=`obj+0xFE`, arg4=`obj+0x100`, **arg5=`obj+0xD8` = indeks pilihan
    (0/1/2 = gunting/batu/kertas)** → *subtipe 5 = kirim pilihan tangan*.
  - `0x5482a2` (CSRPSGame::tick saat `[obj+0xDC]==2` / jendela ditutup):
    `arg1 = 6`, arg4=`obj+0x100`, arg5=`0xff` → *subtipe 6 = batal/tutup*.
  - `0x4b347a`, `0x4b34bf`, `0x4b3e5e`, `0x4b3f45`, `0x4b7bb9` (jalur tas/
    inventori) → subtipe 0/3/7/4/2. Beberapa di antaranya jalan berdampingan
    dengan pengirim use-item `0x4f06a0` (opcode `0x50`), jadi `0x52` juga dipakai
    untuk aksi inventori/quest lain, bukan hanya RPS.
- Flag fitur: `system_option.xtb` baris `Server_OP_Challenge = 1` untuk **semua
  region** (termasuk INDONESIA) → fitur aktif di client Qeon.

### 5b. Bukti runtime (capture `075139`, 29 Okt 2026)

Capture live 19,7 dtk saat memainkan RPS membuktikan pemetaan subtipe. Lima
aksi klien semuanya **C2S `0x52` subtipe 5** (`arg1=5`, `arg5` = pilihan
0/1/2), `arg2=0x0838` stabil, `arg3=0`, `arg4=0`. Balasan server:

| kiriman (pilihan) | balasan | arti |
|---|---|---|
| `1` (batu) | `0d` | seri (13) |
| `0` (gunting) | `0d` | seri (13) |
| `0` (gunting) | `0b 00 3d 05 00 00 02 00` | menang (11), pengali **2×** |
| `1` (batu) | `0b 00 3d 05 00 00 04 00` | menang (11), pengali **4×** |
| `2` (kertas) | `0c 00 3d 05 00 00 00 00` | kalah (12), pengali **0** |

Kesimpulan yang naik dari hipotesis ke bukti:

- subtipe **11 = menang, 12 = kalah, 13 = seri**;
- tangga pengali berjalan **2× → 4×** lalu **reset 0** saat kalah;
- seri **tidak** mengubah pengali dan tidak memutus rantai (dua seri di awal,
  kemenangan pertama tetap 2×);
- kata `0x053d` (1341) hadir di setiap hasil menang/kalah. Sebagai indeks baris
  `quest_ep2.xtb` 0-based = **`RP048_01_1`** (Repeat Lv48, EXP 158.500, flag
  `32`); 1-based = `RP047_01_1` (flag 32). Indeks pasti (0/1-based) belum
  dikunci, tetapi nilainya jatuh tepat di quest ber-flag tantangan → kuat
  sebagai referensi quest untuk lookup pengali/hadiah.
- `arg2=0x0838` (2104) bukan baris quest (baris 2104 = `LV065_07_1`, tanpa
  flag); kandidatnya id tantangan runtime (`obj+0xFC`).

Belum tertangkap: paket **mulai** (S2C subtipe pembuka), **batal** (C2S
subtipe 6), dan klaim hadiah (memang tidak ada di client). Setelah kalah,
server mengirim blok sinkronisasi `0x51` (3310/86/3258/34 B) + `0x5a` 20 B;
tidak ada nilai EXP mentah di paket mana pun.

**Sesi kedua (`083422`)** mengulang pola yang sama (4 ronde: seri, menang 2×,
seri, kalah) dan menangkap pasangan baru **C2S subtipe 0 → S2C subtipe 1**.
Pasangan itu **bukan** RPS: pengirimnya fungsi jendela quest (`0x4B347A`,
`arg4=arg5=0xff`) dan handler `0x4E7790` menampilkan `STRID_QUEST_ACCEPT` +
nama quest, memutar `SND_QUEST_ADMIN`, lalu menandai slot. Artinya `byte[msg+7]`
= **indeks slot 0–19**, `u16[msg+8]` = indeks quest — jalur *accept quest*
repeatable, bukan pembuka/pembatal tantangan. Lihat §5c.

Tata letak pasti (dari handler `0x4E7668`, `esi` = awal frame; frame S2C =
`[u16 size][u16 proto][u16 cadangan]` + body):

```
S2C +6  u8  subtipe (11/12/13)
    +7  u8  (0)
    +8  u16 id baris quest (0x053d = 1341) -> lookup 0x4B28A2 = cap pengali
    +10 u16 (0)
    +12 u16 pengali/langkah (2, 4, 0)
```

Cabang `0x4E7952`: `cap = lookup([msg+8])`; bila `[msg+12] < cap` pengali =
`[msg+12]` (flag 0), bila `>=` pengali = `cap` (flag 1). Jadi `RP048_01_1`
dengan cap 32 memang bisa naik sampai 32×; capture berhenti di 4× karena kalah.

C2S (writer `0x4ED5DA`) memakai tata letak yang sama: `+6` subtipe `5`,
`+7` u16 `arg2` (0x0838 di semua frame), `+9` u16 `arg3`, `+11` u8 `arg4`,
`+12` u8 pilihan. `arg2` bukan baris quest (baris 2104 = `LV065_07_1` tanpa
flag) — kemungkinan id tantangan runtime dari `obj+0xFC`.

Rincian: `captures/sesi-referensi.md`.

### 5c. Subtipe 0/1 = accept quest (capture `083422`)

Capture kedua menunjukkan satu paket di luar jalur ronde:

```
C2S t=12,557 : 0d 00 52 00 00 00 00 38 08 00 00 ff ff
               size  proto  --  sub=0  arg2=0x0838  arg3=0  ff  ff
S2C t=13,169 : 01 01 3d 05 00 00
               sub=1  slot=1  quest=0x053d  --
```

Bukti disasm:

- pengirim C2S sub 0 di `0x4B347A` (fungsi jendela quest `0x4B3358`). Fungsi
  itu menghitung quest aktif; bila `>= 0x14` (20 slot) muncul error
  `STRID_OUT_OF_QUEST_SLOT`, lalu ia mengirim `arg2 = word[obj+0xE0]`,
  `arg3 = word[quest+0xFC]`, `arg4 = arg5 = 0xff`. Pembatalan RPS yang asli ada
  di `0x5482A2` dan mengirim **subtipe 6** (`arg4 = byte[obj+0x100]`,
  `arg5 = 0xff`) — belum pernah muncul di capture.
- handler S2C sub 1 `0x4E7790`: `0x4D91F9(byte[msg+7])` menulis status `2` ke
  `[0x7A4968 + slot + 0x124]` (batas `< 0x14` = 20 slot), `0x4B7E83(quest)`
  menyusun `"%s %s"` dari `STRID_QUEST_ACCEPT` + nama quest dan memutar
  `SND_QUEST_ADMIN`, lalu `0x51DCBD(slot, quest, 1)` memverifikasi tabel
  `slot * 0x1E + 0x33F3` dan menyegarkan daftar quest.

Jadi `byte[msg+7]` adalah **indeks slot** dan `u16[msg+8]` indeks quest; bukan
pengali dan bukan hasil ronde. Ini juga menjelaskan bagaimana quest repeatable
dimulai ulang: pemain menerima quest lagi (`sub 0`), server mengonfirmasi
(`sub 1`), lalu jendela challenge RPS terbuka di klien.

## 6. Alur yang direkonstruksi

1. Quest selesai → jendela kompensasi quest menampilkan tombol **Challenge**
   (hanya untuk quest dengan `도전 여부`).
2. `btnGameChallenge` → server mengirim S2C `0x52` (subtipe mulai) → client
   membuka `frmChallengeReward`, memutar animasi putar, menampilkan teks
   SELECT ("Pilih batu, kertas, atau gunting").
3. Pemain klik salah satu tangan → client kirim **C2S `0x52` subtipe 5**
   (pilihan 0/1/2).
4. Server membalas S2C `0x52` hasil: client menampilkan WIN/DRAW/LOSE + pengali
   (2×…64×) atau teks kalah (½ EXP). Seri menawarkan 재도전; hierarki hadiah
   (Cnt/Check 1–6) terisi per kemenangan beruntun.
5. `btnGameCompensation` → hadiah diterapkan (EXP quest × pengali; atau item
   tangga untuk varian event/achievement). Sync tas `0x16`/`0x54`/`0x50e634`
   tetap jalur normal; batal (subtipe 6) → hadiah 1×.

## 7. Yang terbukti vs yang belum

**Terbukti (statis + runtime 29 Okt):**

- Aturan main dari STRID resmi (menang = kelipatan, kalah = ½, seri = ulang,
  batal = 1×).
- Subtipe S2C **11 menang / 12 kalah / 13 seri**, subtipe C2S **5 pilihan**,
  dan tangga pengali 2×→4×→reset saat kalah (capture `075139`).
- Kolom `도전 여부` di `quest_ep2.xtb` + 196 quest ber-flag; tabel-tabel
  pendukung (item, daily title, title, system_option).
- UI `frmChallengeReward` + seluruh kontrol dan alamat code client (CSRPSGame).
- Keberadaan opcode `0x52` dua arah, subtipe pilihan=5 dan batal=6, serta
  handler S2C yang memanggil CSRPSGame dan grant item.

**Hipotesis / belum terbukti:**

- Pemetaan lengkap subtipe S2C ↔ aksi ("mulai tantangan", "langkah ke-n",
  "hasil") — **hasil menang/seri/kalah kini terbukti runtime** (11/12/13,
  capture `075139`); subtipe pembuka tantangan masih belum tertangkap.
- Arti `1032`/`1064` pada kolom `도전 여부` (dugaan `1000 + 32/64` = flag mode).
- Biaya "game money" dan maksimum 5 coba ulang/hari (hanya dari teks help).
- Apakah hasil RNG ditentukan server penuh (sangat mungkin karena EXP/koin),
  dan format field `[obj+0xFC/0xFE/0x100]` pada subtipe 5.
- Hubungan `Gb_LuckQuestItem_*` (item type 524) dengan UI mana (lihat §8).
- Apakah tiket `get_ChallengeH_use/W_use` benar-benar bisa diperoleh lewat UI
  daily achievement di client Qeon (row daily tersedia; alur klaim belum diuji).
- Perilaku `HQ_ChallengeW` di Qeon: NPC-nya memakai nama/model "Udin"
  (`NPC_Ha_Rahar_N_N`) — perlu verifikasi runtime apakah penempatan NPC-nya ada
  di scene Chico Qeon.

## 7b. Langkah berikutnya untuk lab

1. **Uji jendela challenge di client hidup**: kirim S2C `0x52` buatan
   (subtipe mulai) lewat `interactive_server.py` pada quest ber-flag, lalu
   tangkap C2S `0x52` subtipe 5/6 saat memilih/membatalkan. Dengan ini pemetaan
   subtipe S2C dapat dikunci tanpa server asli.
2. **Implementasi server mini**: state tantangan per quest (batas pengali dari
   `도전 여부`), RNG 0/1/2 lawan, aturan menang/kalah/seri/batal, dan
   penerapan EXP (menang = EXP dasar × 2^n dibatasi cap; kalah = EXP/2; batal =
   EXP dasar). Tambahkan gate `Server_OP_Challenge`.
3. **Verifikasi item gamble** (`Gb_LuckQuestItem_*`): pakai kotak di client,
   lihat UI yang terbuka (`frmGamble` vs `frmSlotMachine`), lalu implementasi
   roll dari `heva_gamble_id.xtb` (bobot `구간확률값`).
4. Pertimbangkan pencatatan gelar (`Title_QST_GB_*`) dan poin daily
   (`DailyTitle_Qgamble_K01`) setelah alur utama jalan.

## 8. Pembedaan: reward game (RPS) vs item gamble

Dua sistem berbeda tapi sama-sama ber-nama "gamble":

- **Reward game quest = RPS** (dokumen ini): `frmChallengeReward`
  (questframe.xml), string `STRID_REWARDGAME_*`, kelas `CSRPSGame`, opcode 0x52.
- **Item gamble** (`frmGamble` di `mainframe.xml`): `frmSlotMachine`,
  `iconGambleSlot1..4`, `frmGoldBox` (+`iconGoldKeySlot`, Gold Key), relic,
  soul stone, chaos stone; string `STRID_GAMBLE_GOLDBOX_*` /
  `STRID_GAMBLE_CHAOS_*`; sound `SND_UI_RILL*`; tabel **`heva_gamble_id.xtb`**
  (region ID, dari `system_option.xtb` `Server_OP_Gamble = Heva_gamble_ID.xTB`).

Item `Gb_LuckQuestItem_*` (Stone/Sliver/Gold/Lv4..Lv75) adalah **item type 524**
dengan kolom `겜블ID시작/끝` menunjuk blok baris `heva_gamble_id.xtb`
(mis. `Gb_LuckQuestItem_Lv4_01` … `Gb_LuckQuestItem_Lv4_End`) berisi item hasil
+ kolom probabilitas `구간확률값(최대10만)`. Item-item ini hadiah quest
level/Request Board (mis. `LV004_01_1` → Stone, `LV007_01_1` → Sliver). Jadi
kotak ini milik **item gamble**, bukan RPS; keduanya dipakai berdampingan di
quest yang sama. (UI mana yang dibuka saat kotak dipakai belum diverifikasi —
kandidat `frmGamble`/`frmSlotMachine`.)

## 9. Reproduksi

```sh
# tabel (ANSI) — reader yang sama seperti interactive_server.py
python3 -B -c '
import sys; sys.path.insert(0, "server/hevalab")
from pathlib import Path
from interactive_server import read_xtb
t = read_xtb(Path("qeon/work/tables/data/quest_ep2.xtb"))
cols = t["columns"]; ci = cols.index
for r in t["rows"]:
    v = r[ci("도전 여부(2 4 8 …64)")].strip()
    if v and v != "0":
        print(r[ci("QuestID")], r[ci("완료 경험치")], v)
'

# teks UTF-16LE (str_*.xtb) — reader varian: panjang string = byte, decode utf-16-le
# (lihat implementasi kecil di bawah; file lokal qeon/work/debug/read_xtb16.py)
python3 -B - <<'EOF'
import struct
from pathlib import Path
data = Path('qeon/work/tables/localize/indonesia/str_message.xtb').read_bytes()
_, row_count, column_count = struct.unpack_from('<iii', data, 4)
pos = 20 + 2*column_count + 2 + 2 + 2*(column_count-1)
def s():
    global pos
    (n,) = struct.unpack_from('<h', data, pos); pos += 2
    v = data[pos:pos+n].decode('utf-16-le','replace').rstrip('\x00'); pos += n
    return v
names = [s() for _ in range(column_count)]
(skip,) = struct.unpack_from('<h', data, pos); pos += 2 + skip
for _ in range(row_count-2):  # komentar per baris
    s()
for _ in range(row_count-2):
    row = [s() for _ in range(column_count-1)]
    if row[1].startswith('STRID_REWARDGAME'):
        print(row[1], '|', row[4], '|', row[3])
EOF

# dump client: string + xref (capstone)
python3 -B qeon/work/debug/find_xrefs.py qeon/artifacts/boot-original-04/image.bin \
  'CSRPSGame' 'frmChallengeReward' 'Server_OP_Challenge'

# ekstrak UI/evt dari arsip client
python3 -B server/hevalab/labserver/common/assets.py extract qeon/work/client --out qeon/work/rps-extract2 \
  --match 'script/*frame*.xml' --match 'script/mainframe.xml' --match 'script/mainmenu.xml'
python3 -B server/hevalab/labserver/common/assets.py extract qeon/work/client --out qeon/work/rps-extract \
  --match 'event/event/hq_challenge*.evt' --match 'event/level/lv10/lv004_01_1.evt' \
  --match 'event/level/repeat/rp004_01_1.evt'
```

Peta opcode → handler dapat dihitung ulang dari table `0x4d22f6` (byte per
opcode; `0x63` = invalid) dan jump table `0x4d2166` (dword per indeks) pada
`image.bin`; stub `0x4d1e4b` → `0x4e7668` untuk opcode **0x52**.

## 10. Bukti & hash

| Berkas | SHA-256 |
|---|---|
| `qeon/artifacts/boot-original-04/image.bin` | `2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c` |
| `qeon/work/client/FileBuster.db1` | `ce18b23484ba82b164a36951b63376cb18f884de35db6281334fb88a9be5371f` |
| `qeon/work/client/core.pbz` | `49e4433ffb21083198c3eb335cd90f8d501206c05c7d152147241137381bc7b9` |
| `qeon/work/tables/data/quest_ep2.xtb` | `51b1a5a9ceed9e4318f634c7c1b7a26dcac53caf1274794985b2bcc06a26c254` |
| `qeon/work/tables/data/heva_itemetc.xtb` | `bed3e58bb2a033e2d35f53ba10c7e9176469e8a2d3fc93708db12ac6bacc9658` |
| `qeon/work/tables/data/heva_gamble_id.xtb` | `67fad01324bdd069662789a5c910a2b2ad5d19384c43ca127e31be2bb673ef0b` |
| `qeon/work/tables/data/system_option.xtb` | `1cb5ac4ef0d30be2511388d34c2af1b36d489d9d4c110da45b06895ba5965675` |
| `qeon/work/tables/data/heva_dailytitle.xtb` | `49e4b59cc9f9767bdf8c1bf2cbb139f45edc659ebfcf4ada5c7d478f1063c957` |
| `qeon/work/tables/data/heva_title_id.xtb` | `c0e3b46ebf195c924e0341bf484d0de6dcb50faa1973ea8a2c16b07a760915b4` |
| `qeon/work/tables/data/quest_item.xtb` | `0979b39d7e22f1860d1fd669c5646421d6aa8d8ecd267848043ac43baf472253` |
| `qeon/work/tables/data/quest_group.xtb` | `7393ebfdb657b0bd815bba59f2496cd703de18e2168cef0cd96638ddf5f745d0` |
| `qeon/work/tables/data/heva_npc.xtb` | `6fbedf6e1c4a67212e34a6f492d2260909230f5fc78c731f8550a1c75c451b47` |
| `qeon/work/tables/localize/indonesia/str_message.xtb` | `9131cd14c3174e7fea822ee6f4db3b64a604b200053ef560e59ca72f31a71b6d` |
| `qeon/work/tables/localize/indonesia/str_quest.xtb` | `9a15591bd2d87b393739295010a65a740a02731000ecce2cf765617d1f0ecdea` |
| `qeon/work/rps-extract2/script/questframe.xml` | `085bfc262a2ae4df35f604e52ef19de61ed6c19b7d3bc5f18dfd5035d711d97b` |

Catatan: `image.bin` adalah dump memori proses (base `0x400000`), bukan PE di
disk; alamat di dokumen ini = VA dump. Ekstraksi tabel/UI/evt memakai
`server/hevalab/labserver/common/assets.py` (indeks DB1 client Qeon); arsip mentah dan dump
merupakan artefak lokal (di-gitignore) dan dapat direproduksi ulang dari arsip
client di `$CLIENT` atau salinan `qeon/work/client`.

## 11. Peta field runtime `CSRPSGame`

Field objek yang sudah terbukti dari disassembly dan diverifikasi ulang dari byte
dump `image.bin` (vtable di `0x771f98` = `c8 56 70 00`, pilihan `ff` = -1,
pengali `01 00` = 1):

| Field | VA | Tipe | Catatan |
|---|---|---|---|
| objek dasar / vtable | `0x771f98` | dword | harus `0x7056c8` |
| pilihan pemain | `0x772070` | int8 | 0 gunting / 1 batu / 2 kertas, -1 kosong |
| mode hasil | `0x772074` | int32 | 1 menang / 0 seri / 2 kalah |
| id tantangan | `0x772078` | uint16 | |
| tick gulir / glow | `0x772080` / `0x772084` | uint32 | 100 ms / 600 ms |
| tick kirim | `0x772088` | uint32 | 0 → kirim ulang pilihan otomatis (4 dtk) |
| pengali | `0x77208c` | uint16 | nilai yang ditampilkan saat menang |
| rolling / aktif | `0x77208e` / `0x77208f` | uint8 | 1 = jendela menunggu pilihan |
| key item | `0x772094` | uint64 | type (bit 0-5) ∥ content (6-19) ∥ count (20-51) |

Catatan: jendela RPS hanya mengirim tiga paket ke server — pilihan tangan (2×,
termasuk kirim ulang tiap 4 dtk) dan batal (1×); **tidak ada paket klaim
hadiah**. Hadiah dan pengali resmi karenanya sepenuhnya ditentukan server;
field di atas hanya memengaruhi perilaku/tampilan sisi klien.
