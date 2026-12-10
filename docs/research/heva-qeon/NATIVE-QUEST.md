# Quest (accept → progress → complete) — kontrak wire dan model data

Riset 9 Desember 2026. Bukti: disassembly client Qeon
(`qeon/artifacts/overnight-tutorial-20261209-03/image.bin`, dump base
`0x400000`, sha256 `a1b6a259…`), capture live referensi
`captures/sesi-referensi` (segmen Chico t=390–405: accept →
talk → complete → auto-accept quest berikutnya) dan
`captures/sesi-referensi` (accept quest repeatable), tabel
client ter-ekstrak (`qeon/work/tables/data/**`, `qeon/work/evt-raw/**`,
`script/quest.as` + `script/ui.as` dari `core.pbz`).
Mini-game hadiah RPS di opcode yang sama dibahas terpisah di
[NATIVE-RPS.md](NATIVE-RPS.md); dokumen ini yang umum.

## 1. Vonis: kenapa quest mati di lab

Labserver **tidak pernah menjawab C2S `0x52`**. Satu-satunya pembaca
opcode itu adalah `ZoneCombat`/`TutorialTriggers` yang salah mengira
frame quest sebagai "target selection" (`constants.py`:
`[0][id u16][type]` — keliru: byte pertama adalah **subtype**, u16
berikutnya entity id, u16 sesudahnya **indeks entry grup quest**;
angka "type 7/4" di komentar lama adalah indeks entry 7 dan 4).
Akibatnya klik Accept di jendela quest NPC tidak pernah dibalas:
slot quest client tidak pernah terisi, `frmUserQuest` kosong, dan
rantai prasyarat tidak pernah bergerak — inilah "quest tidak bisa
diambil dan banyak yang belum muncul".

Bukti run lab `interactive-20261208-120425`: setelah warp ke
Chico_Beach03, entity 2000 = Kai (`0x42` pertama = `NPC_Ha_Kai_N_Beach`
seq 0). Client mengirim C2S `0x52` subtype 0 `entity=2000 idx=7`
(t=142,4 dan 144,9). Jendela quest Kai memang terisi **lokal oleh
client** (dari `quest_group.xtb`) — indeks 7 = `LV001_11_2` — tetapi
balasan accept (S2C subtype 1) tidak pernah datang, jadi tidak
terjadi apa-apa. `anomalies: []` karena peer tidak menuntut balasan
per-frame.

## 2. Wire `0x52`

Frame logis: `[u16 len][u16 proto][u16 flags][body…]`. Di bawah ini
offset relatif terhadap body (frame+6).

### 2.1 C2S — writer `0x4ed5da`, body tetap 7 byte

`[u8 subtype][u16 arg2][u16 arg3][u8 arg4][u8 arg5]`
(size `[msg+0x10]=0xd`, proto `[msg+0x12]=0x52`).

| Sub | Arti | arg2 | arg3 | arg4 | arg5 | Callsite | Bukti |
|---|---|---|---|---|---|---|---|
| 0 | **Accept** quest dari jendela NPC | entity world id NPC | indeks entry grup quest (0–14) | `0xff` | `0xff` | `0x4b347a` | live 061441 t390, 083422, lab 120425 |
| 1 | **Complete/turn-in** quest | entity world id NPC turn-in | indeks entry grup quest | `0xff` | `0xff` | `0x4b3ffd` | live 061441 t405 |
| 2 | Give up (inferensi) | quest row `edi` | slot `[ebp-0x78]` | `0` | `ebx` | `0x4b7bb9` | disasm: bersihkan flag row di manager `+0x1020`, cetak pesan, lalu kirim |
| 3 | Complete jalur lain di jendela store (inferensi) | `[ctrl+0x154]` atau global `[0x7a18d8]` | indeks entry | `0xff` | `0xff` | `0x4b34bf` | disasm cabang kedua fungsi accept |
| 4 | Notifikasi pakai quest-item (setelah C2S `0x50`) | `[slot+0x20]` | indeks slot `edi` | `[ebp+0x10]` | `0xff` | `0x4b3f45` | disasm: `0x4f06a0` (use 0x50) lalu sub 4, reset `[ebx+0x20]` |
| 5 | Pilihan tangan RPS | id tantangan `obj+0xFC` | `obj+0xFE` | `obj+0x100` | pilihan 0/1/2 | `0x5478f6`, `0x5484b5` | live 075139/083422, NATIVE-RPS §5 |
| 6 | Batal RPS | sama seperti sub 5 | | `obj+0x100` | `0xff` | `0x5482a2` | disasm |
| 7 | Complete by slot (inferensi) | `0` | indeks slot (hasil `0x48d610`) | `[ebp+0x10]` | `0xff` | `0x4b3e5e` | disasm cabang eventType `0x16` |

Pengirim sub 0 di fungsi `0x4b3358` (handler tombol Accept
`frmStoreQuest`, terikat lewat `SetNpcQuestControlIDs` di `ui.as`):
ambil indeks terpilih listbox, hitung quest aktif — bila `>= 0x14`
(20) tampilkan `STRID_OUT_OF_QUEST_SLOT` dan berhenti total — kosongkan
flag row quest di manager, coba grant item awal dari
`quest[+0x2c]` (gagal hasil 2 = berhenti), lalu: NPC bertipe 6/7 →
sub 0; selain itu bila `[ctrl+0x154] > 0` atau global `[0x7a18d8] > 0`
→ sub 3.

### 2.2 S2C — handler `0x4e7668`, subtype di body+0

Dispatcher `0x4d1c8d` → tabel byte `0x4d22f6` → `0x52` →
`0x4e7668` (rantai `cmp/sub/je` di `0x4e7676` untuk 1/3/5/7/9/10 dan
`0x4e7866` untuk 11–15). Subtype 2/4/6/8 jatuh ke exit tanpa aksi.

| Sub | Handler | Layout body | Perilaku client |
|---|---|---|---|
| 1 | `0x4e7790` | `[1][u8 slot][u16 questRow][u16 0]` (12 B) | **Accept confirm.** Lookup quest (null → log error `0x1adb`); bila vektor quest aktif `< 5` panggil `0x4d91f9(slot)` (status=2 di `[ctrl+0x124]`); pesan accept `0x4b7e83` (`STRID_QUEST_ACCEPT` + nama + `SND_QUEST_ADMIN`); tulis slot `0x51dc72` (`[world+0x33f3]+slot*0x1e`); grant start item `quest[+0x2c]` (tipe 3) bila nonzero |
| 3 | `0x4e7733` | `[3][u8 slot][u16 questRow][…]` | **Register/progress.** Grant item `quest[+0x34]` (tipe 3) bila nonzero; `0x51dcbd(slot, quest, 1)` verifikasi slot cocok lalu daftarkan rantai prasyarat/berikutnya (`0x517a72`) dan refresh jendela user quest (`0x4b7768`). Tanpa popup accept. Belum pernah tertangkap di capture — kandidat kiriman server saat quest masuk slot / progres berubah |
| 5 | `0x4e76e5` | `[5][u8][u32 itemKey]` (dword di body+2) | Grant satu item (lookup `0x4a2824`, tambah tipe 3). Belum tertangkap live |
| 7 | tail `0x4e798f` | `[7][u8 0xff][u32 questRow][u16 count=1]` (14 B) | **Complete.** Tail bersama sub 10/11-cap/12 (lihat bawah) |
| 9 | `0x4e76b1` | — | Pesan chat `STRID_CHAT_TIME_OVER` (berkaitan dengan kolom 제한 시간) |
| 10 | `0x4e7843` | seperti sub 7 + multiplier | Bila jendela RPS aktif, tulis word body+6 ke pengali `[0x77208c]`, lalu tail sub 7 |
| 11 | `0x4e7952` | `[11][0][u16 questRow][u16 0][u16 mult]` (8 B body) | RPS menang: pengali = min(mult, cap quest), tampilkan hasil; bila mencapai cap lanjut tail complete |
| 12 | `0x4e794a` | sama, mult=0 | RPS kalah: pengali reset, tampilkan hasil, lalu tail complete |
| 13 | `0x4e7944` | `[13]` (1 B) | RPS seri: tampilkan hasil, tanpa tail |
| 14 | `0x4e791a` | — | RPS menang varian (gerbang vtable `+0x2c` objek RPS) |
| 15 | `0x4e788b` | `[15][u8 count][u16 npcRow][count × u32 key]` | Grant banyak item (tipe 7). **u16 = row `heva_npc` sumber** (457/458/459/461 pot tutorial, 2004 Iris, 2048 di segmen akhir 061441); u32 **bukan** packed key tas — lihat §5 |

**Tail complete** (`0x4e798f`, dipakai sub 7/10/11-cap/12):
`edi = u16[body+6]` (count), `ecx = u8[body+7]` (`0xff`),
`eax = u32[body+2]` (questRow). Panggil `0x50e8fe(world, questRow,
0xff, count)`: lookup quest, grant reward item `quest[+0x30]`
(tipe 2) via `0x50e634`; hasil 0 → jalur pesan error format
(`0x6f5078`), hasil 1 → `0x4fa5b0` + `0x4f9652(8, count)`. Kedua
jalur lanjut ke: cek `0x5c7ee2` (mungkin class-change), bunyi
`QUEST_COMPLETE_01` (`0x43333f`), refresh `0x49c421(1)` dan
`0x4b4fb6()` (daftar quest). EXP dan gold **tidak** berada di frame
ini: EXP datang sebagai S2C `0x5a` terpisah sesudahnya (live t405),
gold untuk quest ber-`보상금액` belum tertangkap — kandidat sync
wallet `0x51` seperti pickup uang (belum terbukti).

### 2.3 Talk terkait quest

- C2S `0x53` — writer `0x4ed61a`, body `[u8 kind][u16 entity]`:
  kind `0xff` = talk generik (callsite `0x4a3c73`, entity dari
  `0x47eaeb`), kind `0xfe` = klik NPC di dunia (`0x4eeb2a`: cek
  jarak `0x50ea3a`, kirim `0x53 FE`, lalu C2S `0x3c`), kind dari
  argumen pemanggil (`0x4ecdc1` di fungsi `0x4ecd95`).
- C2S `0x3c` — writer generik `0x4ed434`, body `[u16 entity]`.
  Satu-satunya callsite berpasangan dengan `0x53 FE` di atas
  (live t403.314 `0x53 fe 2101` → t403.342 `0x3c 2101`): notifikasi
  "conversation dibuka". Server live tidak membalas keduanya di
  segmen ini; isi percakapan (`.cvt`) dan daftar quest adalah
  data lokal client.

## 3. Model data quest di client

- **`quest_ep2_id.xtb`** (2301 baris reader, 1632 bernama): indeks
  baris 0-based = `questRow` di wire (bukti: `0x053d`=1341 =
  `RP048_01_1`, `0x0890`=2192 = `LV001_11_2`, `0x0891`=2193 =
  `LV001_11_3` di capture). Kolom kunci: 레벨 시작 (2),
  퀘스트 파일 (4), 받기조건 체크 (5), 선행퀘스트 (8),
  완료시 자동 수행될 퀘스트 (9), 반복가능 (10), 제한 시간(분) (11),
  완료 경험치 (12), 보상금액 (13), 보상_1..4 (14–21),
  택일 보상_1..8 (22–37), 도전 여부 (39).
- **`quest_group.xtb`** (511 baris, 368 berisi quest): baris =
  satu NPC pemberi, `ID` bentuk `Z{zone}_N{row}` (varian `T` =
  pemberi kedua), 15 slot `(QuestID, flag)`, flag ∈ {1,2,3}
  (header: `주기(1)/받기(2)`; semantik penuh belum terkunci).
  1569 quest unik direferensikan grup.
- **`heva_npc.xtb` kolom 44** (`퀘스트그룹 ID`) mengikat row NPC →
  grup. Contoh: Kai `NPC_Ha_Kai_N_Beach` row 2047 →
  `Z004_N2047` (isi: `LV001_01_1`…`LV001_11_2`); ReturnStone
  `NPC_Ha_ReturnStone_N_ChicoBeach` → `Z004_N2048`.
- **Slot client**: 20 slot, tabel `[world+0x33f3] + slot*0x1e`
  (u16 questRow di +0), status di ctrl quest `+0x124`. Handler
  accept hanya menandai status bila jumlah quest aktif vektor
  `< 5` — arti angka 5 belum dipetakan (daftar "terbaru"?).
- **`script/quest.as`** (dari `core.pbz`): fungsi per quest
  `LV001_11_2(iQuestNum, iZoneNum)` mengembalikan 1 dan
  mendaftarkan panah minimap
  (`QF_MiniMapEffectToNPC(1, …, "NPC_Ha_ReturnStone_N_ChicoBeach")`).
  Murni client (panah), bukan penentu objective server.
- **`.evt` per quest** (`Event/Level/…/*.evt` di `qeon/work/evt-raw/`):
  logika sisi-server. Record dibaca parser yang sama seperti
  tutorial (`u8 kind | u32 id | u32 id2 | u16 namelen | nama | payload`):
  - `LV001_11_2.evt`: `LV001_11_2_REC` (payload numerik 21 B) dan
    `LV001_11_2_RWD` (string nama quest ×2). Tidak ada pemicu
    pembunuhan — objective = bicara ke NPC turn-in.
  - `LV004_01_1.evt`: pemicu kematian
    `Ha_Octopus_N_Baby_Dead{,_1,_2}` berisi aksi
    `LV003_11_4` (prasyarat), `col_PearlDust` (item objective),
    `MESSAGE_MomOcto_ON`, `Mon_Ha_baby_oct_Strong` (spawn), lalu
    `LV004_01_1_RWD`. Interpreter penuh = pekerjaan besar;
    implementasi v1 (di bawah) tidak memuatnya.
- **`QuestInfo.ini`** dibaca quest-control client saat init
  (`0x4b2dcb`) — cache lokal file client, bukan data wire.

UI (`script/questframe.xml` + `ui.as`): `frmStoreQuest` =
jendela quest NPC (tombol Accept `btnStoreQuestAccept` →
`DoEventQuestControls`), `frmUserQuest` = quest milik pemain
(Complete `btnUserQuestComplete`, Cancel `btnUserQuestCancel`),
`frmConversation` dengan `btnConvQuest` membuka jendela store.
Pengikatan kontrol dilakukan di `InitInterface()` (`ui.as`
`SetNpcQuestControlIDs`/`SetUsrQuestControlIDs`).

## 4. Urutan live lengkap (061441, Chico, char baru pasca-tutorial)

| t | Arah | Frame | Arti |
|---|---|---|---|
| 390.627 | C2S | `0x52` sub0 entity2100 idx7 | Accept `LV001_11_2` dari Kai (grup `Z004_N2047` idx7) |
| 390.636 | S2C | `0x52` sub1 slot0 quest2192 | Quest masuk slot 0 |
| 403.314 | C2S | `0x53 fe` entity2101 | Bicara ke ReturnStone |
| 403.342 | C2S | `0x3c` entity2101 | Conversation dibuka |
| 403.344 | S2C | `0x52` sub15 word2070 key1 | Grant item (sumber row guard 2070) — pemicu persisnya belum dipetakan (kemungkinan item objective/talk server-side) |
| 405.521 | C2S | `0x52` sub1 entity2101 idx4 | Complete dari jendela ReturnStone (grup `Z004_N2048` idx4 = quest yang sama) |
| 405.530 | S2C | `0x52` sub7 quest2192 count1 | Complete + hadiah tabel lokal |
| 405.530 | S2C | `0x5a` total 48 | EXP total baru (sebelumnya 7615; 7615+60−ambang level = 48, level naik) |
| 405.530 | S2C | `0x52` sub1 slot1 quest2193 | `LV001_11_3` auto-accept (kolom 완료시… LV001_11_2) |

Capture 083422 mengonfirmasi accept berulang: sub0 entity2104
idx0 → sub1 slot1 quest1341 (`RP048_01_1`, Request Board).

`0x5a` membawa **total EXP** (bukan delta), konsisten dengan
jalur kill lab: nilai tutorial live 575/1150/1725/2547… naik per
kill dan reset kecil setelah level-up (t405).

## 5. Sub15: u32 bukan packed item key (uji negatif)

34 dword unik dari sub15 di 061441 tidak cocok dengan satu pun:
(a) decode packed tas `type&0x3f | content<<6 | count<<20` (mentah,
XOR seed `0xabcdef12`, byte-swap) terhadap
`data/catalog/item-catalog.json` — 0 cocok; (b) hash nama item
(CRC32, FNV-1/1a, DJB2, DJB2-xor, Jenkins, SDBM atas 11.568 nama
dari katalog + `heva_itemetc` + `quest_item` + `heva_product`) —
0 cocok. Handler memang memperlakukan dword sebagai **kunci hash
tabel item** (`0x4a2824` → `0x4a21bd`: bucket `(key & 0xffff) % n`,
bandingkan kunci penuh 32-bit), jadi nilainya id internal —
algoritma penghasilnya belum terpetakan. Untuk quest-complete
tidak dibutuhkan: reward item complete berasal dari field quest
`+0x30` yang digrant client sendiri pada tail sub7 (§2.2).

## 6. Rencana implementasi lab (v1 = M7 minimal)

Status saat dokumen ditulis: riset selesai; implementasi mengikuti
di `server/hevalab/labserver/quest.py` dengan kontrak:

1. **Accept (C2S sub0)** → resolve entity→row NPC (registri spawn
   zona: NPC `2000+seq`, mob `2100+seq` seperti entry builder lab)
   → grup quest NPC → entry idx → questRow. Validasi: level ≥
   시작 레벨, prasyarat (선행퀘스트) sudah completed/aktif,
   belum aktif, belum completed kecuali 반복가능. Balas **S2C
   sub1** slot kosong pertama. Catat di profil
   `world.quests = {"active":[{slot,row,ready}], "completed":[...]}`.
2. **Progress v1 (talk-ready)**: C2S `0x53` ke NPC yang grupnya
   memuat quest aktif → tandai `ready`. Objective berbasis kill /
   `.evt` belum diinterpretasi (keterbatasan tercatat; quest tetap
   bisa di-complete dari NPC turn-in).
3. **Complete (C2S sub1)** → wajib aktif + ready (atau NPC turn-in
   cocok). Balas **S2C sub7** `[ff][row u32][1]` → EXP quest
   (`0x5a` total baru via jalur progression profil + level-up bila
   lewat ambang) → gold `보상금액` ke wallet lab + sync `0x51`
   bila > 0 → reward item tetap (`보상_1..4`) ditempatkan ke tas
   lab (state; client menampilkan grant lokalnya dari sub7) →
   pindah slot ke `completed` → auto-accept quest di kolom
   완료시… dengan **sub1** slot berikutnya bila lolos validasi.
   택일 보상 (pilihan) belum diimplementasi selain item pertama.
4. **Give up (C2S sub2, inferensi)** → hapus slot tanpa balasan
   (handler S2C sub2 client memang no-op).
5. **Entry/relog** → kirim ulang sub1 untuk tiap quest aktif
   setelah frame entry (hipotesis: belum ada sampel live relog
   ber-quest; popup accept akan muncul — diterima untuk lab).
6. **RPS sub5/sub6** → belum diimplementasi di v1 (log saja);
   kontraknya di NATIVE-RPS.md. Sub3/sub4/sub7 C2S → log +
   sub4 menandai ready (inferensi).

Yang **belum** terbukti dan tidak dikarang: carrier daftar quest
aktif saat relog di server asli, semantik flag grup {1,2,3},
angka `<5` di handler accept, pemicu sub3 S2C, frame gold saat
complete ber-`보상금액`, encoding dword sub15/sub5.

## 7. Bukti dan hash

| Berkas | SHA-256 |
|---|---|
| `qeon/artifacts/overnight-tutorial-20261209-03/image.bin` | `a1b6a2590c1b0e0b4abdfadc12a23d7b7653a446b57b9006b20725023f47a607` |
| `captures/sesi-referensi.txt` | `a1262b7d24c3c6f8d3044699af37765cb16df954a3db3b1b6fded826c78f5f05` |
| `captures/sesi-referensi.txt` | `d67ac28de1eb059164e6ebaa174f1d22043dbddddb09bbced12d08bca67363bc` |
| `qeon/work/tables/data/quest_ep2_id.xtb` | `470a1b8324b29fc1fe79ee18fed157a05abdbc3138a219ae3e0b124472e7f7e6` |
| `qeon/work/tables/data/quest_ep2.xtb` | `51b1a5a9ceed9e4318f634c7c1b7a26dcac53caf1274794985b2bcc06a26c254` |
| `qeon/work/tables/data/quest_group.xtb` | `7393ebfdb657b0bd815bba59f2496cd703de18e2168cef0cd96638ddf5f745d0` |
| `qeon/work/tables/data/heva_npc.xtb` | `6fbedf6e1c4a67212e34a6f492d2260909230f5fc78c731f8550a1c75c451b47` |
| `qeon/work/tables/data/quest_item.xtb` | `0979b39d7e22f1860d1fd669c5646421d6aa8d8ecd267848043ac43baf472253` |

Reproduksi cepat:

```sh
python3 -B tools/research/image_query.py \
  --image qeon/artifacts/overnight-tutorial-20261209-03/image.bin \
  disasm 0x4e7668 0x120
python3 -B tools/research/image_query.py \
  --image qeon/artifacts/overnight-tutorial-20261209-03/image.bin \
  callsites 0x4ed5da --args
grep -E "proto=0x0052|proto=0x0053|proto=0x003c" \
  captures/sesi-referensi.txt
```
