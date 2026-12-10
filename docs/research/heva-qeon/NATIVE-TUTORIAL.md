# Spawn tutorial dan mekanisme SKIP (Qeon)

Dokumen ini mengumpulkan **bukti statis** untuk dua hal yang belum direstorasi lab:
(1) karakter baru build Qeon Indonesia harus muncul di zona tutorial, dan
(2) mekanisme SKIP beserta tujuan pasca-tutorial yang **terekam di data client**.
Belum ada perubahan kode lab yang menyertai dokumen ini; ini bahan keputusan sebelum
implementasi. Metode/status umum ada di [NOTES.md](NOTES.md), kontrak wire di
[NATIVE-WORLD.md](NATIVE-WORLD.md).

## 0. Kesimpulan

1. **Zona spawn karakter baru = `tutorial_map` (baris 36 `heva_zone_new.xtb`)**, posisi
   marker `Tutorial_s` `(8062.04, 4788.55, 1288.90)` — sudah dipakai scene `tutorial`
   di `data/catalog/scenes.json` dan fixture `data/fixtures/world-native.json`.
   Marker ini **sudah divalidasi ada di lantai** lewat mesh terrain asli client
   (lihat §1.1); jadi kalau karakter terlihat melayang, penyebabnya bukan angka marker.
   **Sejak 19 Okt 2026 jalur ini sudah diimplementasikan dan diverifikasi runtime**:
   scene `tutorial` punya `spawnCatalog`, fixture `world-tutorial-npc.json`,
   dan `interactive_server.py --start tutorial` (lihat §10).
2. **Tombol SKIP muncul sendiri oleh client** (bukan flag server): handler visibilitas
   membandingkan id zona dengan rentang 31..36 (6 baris `tutorial_map1..5` + row 36).
   Bukti runtime: screenshot run lab `qeon/artifacts/boot-primary-world-id-01/screen-final.png`
   (map 36, tombol `SKIP` tampil) — meski fixture itu belum punya NPC/device apa pun.
3. **Tujuan SKIP terekam sebagai item, bukan pilihan kita**: init set tipe 1 baris 34 =
   `tp_Chico_Beach03`, komentarnya `귀환스크롤_괴조의 둥지(튜토리얼스킵)` ("return scroll –
   sarang burung roc (tutorial skip)"), kolom `워프할 존 ID` = **`Chico_Beach03`**.
   Hanya build **Indonesia** memakai item ini; KR/JP/TW memakai `tp_T_Chico`.
4. Event zona `Event/Dungeon/Tutoral.evt` memuat aksi `event_GameStartPoint_Change`
   dengan target **`Chico_Beach03`** (blok `WarpTown`) dan `T_Chico` (blok `WarpTown_01`).
   Link `[Potal] Tutorial_s → ChicoTown_S` di MIF (zona 2 `T_Chico`) adalah jalur KR lama;
   jangan pakai sebagai tujuan build ID.
5. Jadi desain restorasi untuk Qeon ID: **new character → `tutorial_map` (row 36), bawa
   init set tipe 1 termasuk `tp_Chico_Beach03`; skip/use item → `Chico_Beach03` (row 4)**.

## 1. Titik masuk tutorial (baris 36)

| Item | Nilai | Sumber |
|---|---|---|
| Zona | `tutorial_map` (row 36, komentar `튜토리얼맵`) | `qeon/work/tables/data/heva_zone_new.xtb` |
| MIF | `ground/pirke/tutorial_map/tutorial_map.mif`, sha256 `c29736533dfd…a42d` | scene `tutorial` (`data/catalog/scenes.json`) |
| Musik | `sound/music/Tutori.ogg` | `heva_zone_new` c4 |
| Event file | `Event/Dungeon/Tutoral.evt` (c14) | `heva_zone_new` c14 |
| Marker masuk | `Tutorial_s` `(8062.04, 4788.55, 1288.90)`, bagian `[Potal]` tipe 2 | MIF baris 1165 |
| Revive | `Tutorial_R` `(8056.26, 4788.55, 1633.45)` tipe 1 | MIF baris 1162 |
| Arrival intra-zona | `Tutorial_D2` `(3220.76, 6270.54, 16290.62)` tipe 3 | MIF baris 1163 |
| Gerbang intra-zona | `@Tutorial_W_D2@` tipe 0 `(7144.80, 6446.67, 18075.14)` → zona 36 `Tutorial_D2` | MIF baris 1164 |
| Link start (KR lama) | `Tutorial_s` → zona 2 `ChicoTown_S` `(9381.17, 2089.95, 10976.70)` | MIF baris 1165 |

Catatan: baris 31–35 (`tutorial_map1..5`) ada di tabel tapi MIF-nya tidak dipaketkan di
salinan kerja (hanya `tutorial_map` yang ada). Rentang 31..36 di client kemungkinan besar
dipakai sebagai "semua varian zona tutorial" untuk tombol SKIP.

### 1.1 Validasi tinggi tanah spawn (mesh terrain asli dari `resource.pbz`)

Arsip `resource.pbz` memuat geometri terrain tutorial: `tutorial_map.my3d`,
`tutorial_map.my3d.pnt`, `tutorial_map.xml` (mesh teks: `<vert x=… y=… z=…>`, di mana
`x`=x dunia, `y`=z dunia, `z`=tinggi/y dunia; `z` bisa berupa float heksa `x45a36824`).
Bounding mesh cocok dengan `[MapFileInfo]` MIF (`57; 15928.00; 7775.32; 41179.00`:
x 180..15928, z 758..41179, tinggi 1682..7775,3).

Hasil cek (vertex mesh terdekat, `k=3`):

| Titik | Koordinat (x, z) | Marker (y) | Mesh terrain |
|---|---|---|---|
| `Tutorial_s` (spawn) | 8062, 1289 | 4788.55 | **4787.6 / 4790.4** |
| `Tutorial_R` (revive) | 8056, 1633 | 4788.55 | 4787.6 / 4790.4 |
| Iris (`Key_Npc_M1_IRISE`) | 8538, 4171 | 5491.35 | 5504.1 / 5504.4 |
| Seal Jewel (`MON_TU_CRYSTAL_N_1`) | 8038, 4425 | 5522.93 | 5503.3 / 5613.7 |
| Kasias | 8030, 4956 | 5498.19 | 5503.3 / 5613.7 |
| `Tutorial_D2` | 3221, 16291 | 6270.54 | 6250.3 / 6406.2 |
| `@Tutorial_W_D2@` | 7145, 18075 | 6446.67 | 6439.1 |

Semua marker pemula berada di lantai dalam toleransi mesh (vertex rapat ~300–400 unit).
Echo posisi client (`0x4e`) di run `boot-primary-world-id-01` dan
`boot-primary-native-play-01` = `00fa3e9050005a09` → `(x=8061, y=4788, z=1289)`:
client menerima posisi marker dan menggeser y turun 1 unit (snap ke lantai), bukan jatuh.
Screenshot kedua run juga sama bentuknya dengan run map lain yang terbukti normal
(lihat `qeon/artifacts/int-link-08/drive-final.png`), jadi artefak lama tidak bisa
dipakai untuk menyimpulkan "terbang".

```bash
# ekstrak geometri tutorial dari arsip client (35 file, ~9,9 MB)
python3 -B server/hevalab/labserver/common/assets.py extract qeon/work/client --out $OUT/tut-res \
  --match 'ground/Pirke/tutorial_map/*'
# lalu baca <vert> dari tutorial_map.xml dan bandingkan dengan marker [Potal] MIF
```

## 2. Konten zona tutorial (katalog MIF)

Dibangun dengan tool lab yang sudah ada (tanpa kode baru):

```
python3 -B tools/catalog-gen/mif_spawns.py \
  --mif qeon/work/mif-check/ground/pirke/tutorial_map/tutorial_map.mif \
  --zone tutorial --zone-row 36 --out $OUT/tutorial-spawns.json
```

Hasil: **48 NPC/MOB, 0 mob REGEN, 118 device** (kind: 4×43, 1×40, 2×26, 0×7, 5×1, 3×1).

Objek kunci (nama = nama baris tabel; key MIF di `[NPC/MOB]`):

| Key MIF | Baris | Nama | Posisi (x,z,y) |
|---|---|---|---|
| `Key_Npc_M1_IRISE` | 2004 | `NPC_TU_IRISE_N_N` (Iris) | (8538, 4171, 5491) |
| `Key_Mon_M1_Crystal` | 2007 | `NPC_TU_CRYSTAL_N_1` ("Seal Jewel") | (8038, 4425, 5523) |
| `Key_Mon_M1_Kasias1..3` | 448 | `MON_TU_KASIAS_N_N` ×3 | (8030,4956) (7345,4806) (8772,4828) |
| `Key_Npc_M2_Kai` | 2003 | `NPC_TU_KAI_N_N` | (13980, 11210) |
| `Key_Mon_M2_Boss` | 450 | `MON_TU_WIVERN_N_KING` | (14922, 11655) |
| `Key_Mon_M4_Boss` | 455 | `MON_TU_GOLEM_N_ANCIENT` | (1693, 11259) |
| `Key_Mon_M1..M4_Crystal` | 2007/2008/469/2010 | crystal 1..4 | tersebar M1..M4 |

Device penting: 92 baris ber-`Key_` di `[DEVICE Info]` — `Key_Eff_M1_DemonGate`,
`Key_Dev_M1_Gate`, `Key_Dev_R1_Fire1..12`, `Key_Eff_M1_Arrow*`, `Key_Dev_M*_ColBox*`,
`Key_Dev_M*_HUGEBox*`, dll. Selain itu `TU_DOOR_EFF`, `TU_STONEMAN_GATE(_BOX)`,
`TR_CANON_BOOM_Delay*`, `BBox_*`, `BG_gate_ff_01`.

### 2.1 Event zona `tutoral.evt` (biner 21.335 B)

Format biner; string pertama = `발동체크` ("trigger check"). Urutan string
merekam alur skrip: kondisi (`Mon_M1_Kasias_Dead`, `Mon_Crystal1_Dead`, `On_Scene05..08`,
`Key_Dev_*`, `@Tutorial_W_D2@`) → aksi (`TIP_*`, `CL_Tu_M1_Irise` (dialog Iris),
`TUTORIAL_MSG_M*`, `cu_HPPotion_Deluxe`, `event_GameStartPoint_Change`).

Dua blok terakhir yang penting:

```
… TIP_Tutorial021 → "WarpTown"  → event_GameStartPoint_Change → "Chico_Beach03"
… (lanjutan)      → "WarpTown_01" → event_GameStartPoint_Change → "T_Chico"
```

`GameStartPoint_Change` hanya muncul di file ini (dicek atas 1.862 event file hasil
ekstraksi `Event/*`), jadi ini memang mekanisme khusus tutorial. Parser evt penuh
belum dibuat; yang dipakai di laporan ini hanya string + struktur blok.

### 2.2 Scene/cutscene & tips

- `ground/pirke/tutorial_map/sceneevt/sceneseq.xtb` (851 baris, 31 baris ber-nama):
  daftar motion/efek cutscene per frame (`Type 3 = 모션`, `4 = 이펙트`) dengan objek
  `SCN08_IRISE`, `Key_Mon_M1_Kasias*`, `Key_Npc_M2_Kai`, dst., dan action id yang
  diimplementasikan di `script/motionevent.as` (`EVT_TUTO_SCN*`). Ada varian
  `jp_sceneseq.xtb`.
- Tips `data/tip_list.xtb` baris 129–151 (`TIP_Tutorial001..023`, gambar
  `TutorialTips_0xx.dds`, suara `SND_TIP_VOICE*`); teksnya di `localize/indonesia/str_tip.xtb`
  (mis. `TIP_Conversation`: "Kamu dapat berbicara dengan NPC … Tekan Tombol Spasi").
- Alur panduan teks: `localize/indonesia/str_quest.xtb` baris `TUTORIAL_MSG_M1_1..M4_1`
  (5 bahasa). Indonesia contoh: M1_1 "Kalahkan semua Kasias, dan bicara pada Iris.";
  M1_2 "Berbicara kepada Iris."; M1_3 "Hancurkan Closed Space Marble.";
  M1_4 "Kamu akan dipanggil menuju Ariel Continent dalam beberapa saat."

## 3. Mekanisme SKIP (bukti berlapis)

### 3.1 Tombol & dialog (client)

- UI: `script/mainframe.xml` → `Button btnTutorialskip` (`RectName="imgBtnTutorialSkip"`,
  `Visible="false"`, `OnEvent="OnClickNewMainMenu"`).
- Native (dump `qeon/artifacts/boot-original-04/image.bin`, base 0x400000):
  nama kontrol `btnTutorialskip` @ VA `0x6ee828`; disimpan di anggota `+0x350`
  (init `0x4b9920`…`0x4b994e`).
- **Visibilitas**: `0x4e8d60`-blok membaca word `[[0x78c338]+0xc84]` (id zona aktif),
  `+(-0x1f) ≤ 5` → zona 31..36 → `SetVisible(1)` pada vtable `+0x30`; jadi tombol
  muncul otomatis di zona tutorial (tidak butuh S2C khusus).
- **Klik**: dispatcher `0x4b9e43` mencocokkan id kontrol `+0x34c/+0x350/+0x354`;
  untuk `+0x350` memanggil `0x4b9b5b`, yang menampilkan message box id `0x7a6`
  dengan teks `STRID_TUTORIAL_SKIP` (`push [0x6eeab0]` @ `0x4b9bf9`).
- **Handler OK tombol konfirmasi belum ditemukan statis**: tidak ada `cmp`/`push`
  lain untuk `0x7a6` di seluruh image, jadi aksinya bukan switch literal.
  **Terjawab runtime 19 Okt** (run `tutorial-npc-01`): dialog konfirmasi tertangkap
  di layar, dan penekanan tombol konfirmasi (`Return`) langsung menghasilkan
  **C2S `0x50` body `0302`** — `container 3` (tas) `slot 2`, yaitu slot yang di
  fixture berisi `tp_Chico_Beach03`. Jadi tombol SKIP tidak punya opcode khusus:
  aksinya = **use item skip yang direkam** (item itu ada di tas lewat init set),
  dan server cukup menjawab `0x50` seperti use biasa dengan cabang teleport
  (tipe 514 → entry ke `Chico_Beach03`).

Teks konfirmasi yang akan dilihat pemain (rekaman, 2 bahasa):

| Sel | Isi |
|---|---|
| EN (`str_message.xtb`) | "You can learn basic gameplay through Tutorial. Do you wish to continue after ending Tutorial?" |
| ID | "Kamu dapat mempelajari tombol dasar permainan di tutorial mode. Apa kamu yakin keluar dari tutorial mode ?" |

### 3.2 Item skip (data)

`qeon/work/tables/data/heva_itemetc.xtb` baris **92** `tp_Chico_Beach03`:

| Kolom | Nilai |
|---|---|
| `아이템타입` | 514 |
| `사용시 효과 이펙트 ID` | `CHA_TELEPORT` |
| `워프할 존 ID` | **`Chico_Beach03`** |
| `중첩 갯수` / harga | 999 / 1 |
| komentar | `귀환스크롤_괴조의 둥지(튜토리얼스킵)` |

Lokalisasi (`localize/indonesia/str_item.xtb` baris 7683):

| Sel | Isi |
|---|---|
| EN Name | "Return scroll (Skip Tutorial)" |
| EN Note | "It takes you to Ariel Continent after the tutorial. Tutorial cannot be replayed." |
| ID Note | "Keluar dari tutorial dan segera menuju ke Chico, Kota perdagangan. Jika keluar dari tutorial, kamu tidak dapat kembali lagi." |

Catatan: teks ID menyebut "Chico, Kota perdagangan"; **kolom data `워프할 존 ID`
tetap `Chico_Beach03`** dan itulah yang dipakai server asli untuk warp.

### 3.3 Perbedaan region (bukti ID ≠ KR)

`init_setitem_id.xtb` baris 34 (튜토리얼 아이템3):

| File | Baris 34 |
|---|---|
| `init_setitem.xtb` (KR) | `tp_T_Chico` |
| `init_setitem_jp.xtb` (JP) | `tp_T_Chico` |
| `init_setitem_tw.xtb` (TW) | `tp_T_Chico` |
| **`init_setitem_id.xtb` (ID)** | **`tp_Chico_Beach03`** |

Ini menutup pertanyaan "ke mana seharusnya"; build Qeon ID memang mengirim karakter baru
ke `Chico_Beach03`, dan item skip-nya adalah item yang sama.

### 3.4 Tujuan `Chico_Beach03` (row 4, `하즈_치코해안가`)

| Item | Nilai |
|---|---|
| Zona | `Chico_Beach03` (row 4), `[Potal]` baris MIF 760–765 |
| Musik | `sound/music/M_BEACH2.ogg` |
| Marker masuk | `Chico_Beach03_S` `(7467.40, 1740.31, 25944.38)` tipe 2 |
| Revive | `Chico_Beach03_R` `(7443.36, 1740.31, 25794.68)` tipe 1 |
| Portal | `Chico_Beach03_P_02` tipe 0 → zona 3 `Beach02_D1` `(19328.30, 2151.55, 12323.30)` |
| Arrival | `Chico_Beach03_D_02` `(22217.66, 1041.53, 6928.10)` tipe 3 — arrival **portal**; arrival **scroll skip** = marker `_S` (§11.9, capture live t=10,052: posisi packed `00563a8055066603` → 7467, 1740, 25944) |
| WarpID 1 | `NPC_Ha_Kai_N_Beach` |
| Katalog MIF | 92 NPC, 217 entri `[REGEN Point]`, 7 device |
| Mob (pool) | `MON_HA_CRAB_N_THORN` 51, `ECHINOID` 50, `MON_HA_CRAB_BL_N` 42, `MON_HA_CRAB_OR_N` 41, `BIRD'S_EGG_B` 25, `MON_HA_KADOR_N_N` 8 |
| NPC kunci | `NPC_HA_KAI_N_BEACH`, `NPC_HA_RETURNSTONE_N_CHICOBEACH` (return stone), `NPC_HA_TAR_N_GUARD`, `NPC_HA_RAHAR_N_BEACH`, 84× `BREAK_BOX01` |
| Device | `BG_gate_ff_01` (row 818), `BG_cannon_F` ×2, `TG_hand` ×2, `SELL_DUN02_DOOR_NEW`, `arrow_go_loop_01` |

**Bukti "zona start baru"**: `sceneevt/sceneseq.xtb` memainkan `sound\scene\gamestart.ogg`
pada objek `START_NPC` (frame 0–740) — dari seluruh zona, cue ini hanya ada di
`chico_beach03` dan `t_chico` (dua varian start KR vs ID).

Quest pertama (`LV001_01_1` "Adventure Begins") memang memakai minimap `Chico_Beach03`
(`script/quest.as`), dan `heva_zone_new` c21 baris 4 tetap `1` (zona pemula).
Zona ini juga yang dipakai contoh `tp_Return`/`region_drop` di awal game.

### 3.5 Bukti screenshot lab

`qeon/artifacts/boot-primary-world-id-01/screen-final.png`: karakter di map 36, tombol
**SKIP** tampil di kanan bawah (street `imgBtnTutorialSkip`), label `Tips!` tampil di kiri.
Run itu memakai fixture tutorial tanpa NPC/device (`world-native.json`) — artinya
tombol SKIP murni perilaku client per-zona.

## 4. Init set (`init_setitem_id.xtb`, 90 baris)

Kolom: `ID`, `0:기본,1:튜토기본,2:튜토보상`, `아이템 갯수`, `등록될 단축 슬롯 번호`.

**Tipe 1 — "튜토리얼 기본" (diberikan saat karakter baru; inilah set yang relevan):**

| # | ID | Jumlah | Resolusi lab (type:content) |
|---|---|---|---|
| 0 | `2h_sw_Hero` | 1 | `0:1382` (weapon) |
| 1 | `he_Hero` | 1 | `1:1477` (armor) |
| 2 | `bd_Hero` | 1 | `1:1478` |
| 3 | `pa_Hero` | 1 | `1:1479` |
| 4 | `ha_Hero` | 1 | `1:1480` |
| 5 | `bo_Hero` | 1 | `1:1481` |
| 7–30 | `SK_W_*` ×24 | 1 | **skill** (bukan item) |
| 32 | `cu_HPPotion_Lower` | 30 | `4:5` (itemetc row 5) |
| 33 | `cu_MPPotion_Lower` | 30 | `4:25` |
| 34 | `tp_Chico_Beach03` | 1 | `4:92` |

**Tipe 2 — "튜토리얼 보상"** (hadiah per milestone): `cu_HPPotion_Small` ×40/×20,
`cu_MPPotion_Small` ×10, `tp_Return` ×3, `1h_sw_Wooden_Beginer`, skill
`sk_C_act_bailing_01` + `SK_c_act_DUALATTACK_01` + `SK_c_act_CONDITIONMEND_01`,
9× `SK_EMOTION_*`.

**Tipe 0 — "기본" (pasca-tutorial / karakter lama)**: `1h_sw_Wooden_Beginer`,
`cu_HPPotion_Small` ×20, `cu_MPPotion_Small` ×10, `tp_Return` ×3, skill escape,
`odd_resurrection_Scroll` ×3, `cu_FishCake` ×30, `Pkg_EventOBT_Pack01`,
`Pkg_Event_ClonePack01`, `Pkg_Event_New_set_01`, `Gb_Event_KaiPet_Cupon02`,
`DANCE_MOTION_1`.

Catatan implementasi:

- **Item** mudah: fixture `world_packets.cjs --scene … --items type:content:count,…`
  (blob `0x16` subtipe 3 / AddItem `0x54`). Untuk tutorial minimal cukup
  `4:5:30,4:25:30,4:92:1` (+ equipment di tas sebagai ikon).
- **Skill/emotion bukan item**: mekanisme penyerahan skill (list skill + slot) belum
  ada di lab; jangan dicampur dengan AddItem.
- **Equipment worn (weapon/armor) belum ada jalur**: lab hanya punya jalur "worn"
  untuk costume/pet (S2C `0x50` cabang kostum → `char+0x63bc`). Hero set akan tampil
  sebagai ikon di tas sampai jalur equip native ditemukan. Ini gap terpisah.

## 5. Gap terhadap tooling lab sekarang

| Bagian | Status sekarang | Perlu |
|---|---|---|
| `data/catalog/scenes.json` | **`tutorial` sudah punya `spawnCatalog`** (19 Okt); belum ada scene `chico-beach03` | scene row 4 (Tahap B) |
| `tests/world_packets.test.cjs` | **assert lama sudah diganti** tes katalog + fixture tutorial (19 Okt) | — |
| `server/hevalab/interactive_server.py` | **`--start tutorial\|pirke`** (default `pirke`); `--fixture` tetap menang | — |
| `PORTALS_BY_MAP_ID` | tidak ada entri map 36/4 | hanya bila mau portal `Chico_Beach03_P_02` manual |
| Use item → warp | jalur `0x50/0x51` ada, tanpa cabang teleport | cabang tipe 514 → baca `heva_itemetc` c21 → entry ke zona tujuan (Tahap C) |
| Worn equipment | hanya costume/pet | jalur equip weapon/armor (gap terpisah) |
| Alarm/cutscene tutorial | klien memutar `Tutoral.evt` + `sceneseq` sendiri | verifikasi runtime apakah kondisi terpicu dengan spawn lab |

Yang **sudah** siap dipakai: `mif_spawns.py` (katalog), `buildSceneNpcSpawns` /
`buildSceneMobSpawns` / `buildSceneDeviceSpawns`, `buildZoneEntry()` (warp otomatis
membawa device + NPC + mob zona tujuan), `PortalWarps` (entry `0x15` + `0x16`×3 + `0x23`
+ `0x01`), dan jalur balasan use `0x50`.

## 6. Rencana implementasi (status per 19 Okt 2026)

1. **Tahap A — spawn & visual tutorial: SELESAI.** `spawnCatalog` +
   `data/catalog/tutorial-spawns.json` (48 npc / 0 mob / 118 device), fixture
   `data/fixtures/world-tutorial-npc.json` (init set `4:5`×30, `4:25`×30, `4:92`×1),
   mode `--start tutorial|pirke` di `interactive_server.py`, skenario
   `data/scenarios/world-tutorial-move.json`. Verifikasi: 2 run boot
   (`tutorial-npc-01`, `tutorial-move-01`) — map 36, 49 objek hidup
   (1 pemain + 48 entitas katalog), tanpa anomali, tombol SKIP tampil, karakter
   **jalan di lantai** (`y` tetap 4788). Detail: §10.
2. **Tahap B — tujuan pasca-tutorial**: scene `chico-beach03` (row 4,
   `Chico_Beach03_S`, `M_BEACH2.ogg`, katalog 92/217/7). Verifikasi: `buildZoneEntry`
   kirim mapId 4; screenshot; NPC/mob hidup.
3. **Tahap C — mekanisme skip**: cabang use item tipe 514 (`tp_Chico_Beach03`):
   konsumsi item + `entry` ke zona kolom c21. ~~C1 tangkapan runtime~~ **C1 selesai**:
   konfirmasi SKIP → C2S `0x50 [3][slot]` untuk scroll skip (§3.1), jadi tidak perlu
   opcode khusus; sisanya tinggal cabang teleport di jalur use yang sudah ada.
4. **Tahap D — paritas progresi** (setelah A–C terbukti): hadiah tipe 2 per milestone,
   skill/emotion, worn equipment, alarm/tips.
5. **Tahap E — driver mekanisme tutorial** (temuan §11): port semantik
   `script/zone/tutorial_map.gm` ke server lab — deteksi box dari posisi player,
   paket `0x6c` (cutscene `Z36_Event00N`), packet trigger user event (`TIP_*`/`MSG_*`),
   aktivasi objek, HP/kematian mob, dialog NPC. Ini yang membuat tutorial "hidup",
   bukan sekadar roaming.

## 7. Pertanyaan terbuka (butuh runtime)

1. ~~**C2S tombol SKIP**~~ **Terjawab 19 Okt** (`tutorial-npc-01`): konfirmasi mengirim
   `0x50` biasa ke slot tas berisi `tp_Chico_Beach03` (§3.1). Sisa pertanyaan kecil:
   aksi mana yang *membuka* dialog belum diisolasi — antara `key_up Right` dan `key End`
   pada skenario itu.
2. **Apakah `Tutoral.evt` client terpicu** dengan objek hasil spawn lab (kecocokan key
   MIF ↔ spawn `0x42`)? Cutscene/alarm `TUTORIAL_MSG_*` hanya muncul kalau kondisi
   pertama terpenuhi. Run `tutorial-npc-01`/`tutorial-move-01` belum menunjukkan alarm
   `TUTORIAL_MSG_*` meski 48 entitas hidup.
3. **Id entitas** `0x42` (2000+seq) — cukup? Beberapa kondisi evt memakai key MIF; cek
   apakah klien mengaitkan spawn ke entri MIF-nya lewat baris+posisi.
4. **Beban 118 device + 48 NPC**: tidak ada kendala teknis terlihat (Pirke 64 terbukti),
   tapi fixture tutorial masih **tanpa device**; device `BBox_*` (kind 4) belum diuji
   sebagai spawn nyata.
5. **Warp beda-zona saat masih di map 36** aman (bukan same-zone): sudah terbukti
   round-trip `[Potal]` Pirke↔Marimo/Avalon, begitu juga `buildZoneEntry`.

## 8. Reproduksi (perintah yang dipakai)

```bash
# katalog spawn tutorial & chico-beach03
python3 -B tools/catalog-gen/mif_spawns.py --mif qeon/work/mif-check/ground/pirke/tutorial_map/tutorial_map.mif \
  --zone tutorial --zone-row 36 --out $OUT/tutorial-spawns.json
python3 -B tools/catalog-gen/mif_spawns.py --mif qeon/work/mif-check/ground/haz/chico_beach03/chico_beach03.mif \
  --zone chico-beach03 --zone-row 4 --out $OUT/chico-beach03-spawns.json

# tabel: init set, item skip, teks
node -r ts-node/register/transpile-only tools/research/xtb-inspect.ts qeon/work/tables/data/init_setitem_id.xtb
node -r ts-node/register/transpile-only tools/research/xtb-inspect.ts qeon/work/tables/data/heva_itemetc.xtb

# image: visibilitas tombol + dialog konfirmasi
python3 -B tools/research/image_query.py disasm 0x4e8d60 0xa0 --annotate
python3 -B tools/research/image_query.py disasm 0x4b9b60 0x120 --annotate

# event file (string + blok)
python3 -B server/hevalab/labserver/common/assets.py extract qeon/work/client --out $OUT/evt-all --match 'Event/*'
strings -n 5 $OUT/evt-all/event/dungeon/tutoral.evt

# bukti screenshot tombol SKIP
# qeon/artifacts/boot-primary-world-id-01/screen-final.png

# --- implementasi 19 Okt 2026 (Tahap A) ---
# katalog dari extraction root (source.mif jadi path game-relatif)
python3 -B tools/catalog-gen/mif_spawns.py \
  --mif extracted/core/ground/pirke/tutorial_map/tutorial_map.mif \
  --zone tutorial_map --zone-row 36 --out data/catalog/tutorial-spawns.json

# fixture tutorial + init set — REGEN 22 Okt (fix bar HP, layout 0x42 baru);
# setiap perubahan builder S2C bake wajib regenerasi fixture ini dan pirke
node -r ts-node/register/transpile-only server/hevalab/common/world_packets.cjs \
  --out data/fixtures/world-tutorial-npc.json --scene tutorial \
  --entry-frames data/catalog/live-entry-frames.json \
  --items 4:8:30,4:28:30,4:92:1

# run verifikasi (boot, tanpa display pengguna)
timeout 130s bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/tutorial-npc-01" --duration 95 --lab-startup \
  --world-state --decoded-replies "$PWD/data/fixtures/world-tutorial-npc.json" \
  --ui-actions "$PWD/data/scenarios/world-native-move.json"
timeout 130s bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/tutorial-move-01" --duration 95 --lab-startup \
  --world-state --decoded-replies "$PWD/data/fixtures/world-tutorial-npc.json" \
  --ui-actions "$PWD/data/scenarios/world-tutorial-move.json"

# sesi manual (display pengguna): mode tutorial vs pirke
python3 -B server/hevalab/interactive_server.py --start tutorial
python3 -B server/hevalab/interactive_server.py --start pirke

# --- SKIP tutorial -> Chico_Beach03 (20 Okt 2026) ---
# katalog spawn zona 4 + scene (arrival = marker Chico_Beach03_S)
python3 -B tools/catalog-gen/mif_spawns.py \
  --mif extracted/core/ground/haz/chico_beach03/chico_beach03.mif \
  --zone Chico_Beach03 --zone-row 4 --out data/catalog/chico-beach03-spawns.json

# fixture tutorial + init set (scroll skip di slot tas 2 = tp_Chico_Beach03)
node -r ts-node/register/transpile-only server/hevalab/common/world_packets.cjs \
  --out data/fixtures/world-tutorial-skip.json --scene tutorial \
  --items 4:5:30,4:25:30,4:92:1

# run: klik SKIP (992,668) -> dialog konfirmasi -> Konfirm (576,460) -> C2S 0x50
timeout 220s bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/tutorial-skip-item-03" --duration 130 --lab-startup --shop \
  --world-state --decoded-replies "$PWD/data/fixtures/world-tutorial-skip.json" \
  --ui-actions "$PWD/data/scenarios/tutorial-skip-item.json"

# peta opcode S2C -> handler (108 opcode; dump image + jumptable)
#   hasilnya: data/catalog/opcode-handlers.json

# --- Tahap E lanjutan (19 Okt 2026, sesi malam) ---
# scene + pause 0x22 + lepas On_EventEnd (client mengirim C2S 0x01):
timeout 230s bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/tutorial-scene-wait-01" --duration 178 --lab-startup \
  --world-state --decoded-replies "$PWD/data/fixtures/world-tutorial-npc.json" \
  --ui-actions "$PWD/data/scenarios/tutorial-scene-wait.json"

# panjat tangga (C2S 0x4b) lalu scene 2 di puncak:
timeout 230s bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/tutorial-jump-02" --duration 178 --lab-startup \
  --world-state --decoded-replies "$PWD/data/fixtures/world-tutorial-npc.json" \
  --ui-actions "$PWD/data/scenarios/tutorial-walk-jump.json"

# mulai dekat trigger (--spawn x,y,z[,heading]); contoh fixture sesi skip/panjat:
node -r ts-node/register/transpile-only server/hevalab/common/world_packets.cjs \
  --out data/fixtures/world-tutorial-climb.json --scene tutorial \
  --spawn 8080,5100,2900

# durasi scene: timeline sceneseq.xtb + suara dialog (lihat §11.8)
node -r ts-node/register/transpile-only tools/research/xtb-inspect.ts \
  extracted/core/ground/pirke/tutorial_map/sceneevt/sceneseq.xtb --rows 900
python3 -B server/hevalab/labserver/common/assets.py extract qeon/work/client \
  --match "sound/voice/tutorial/scn02/*.wav" --verify none \
  --out qeon/work/voice-scn02 --max-total-mib 100
python3 -c "import wave, glob; print(sum(wave.open(p).getnframes()/wave.open(p).getframerate() for p in glob.glob('qeon/work/voice-scn02/sound/voice/tutorial/scn02/*.wav')))"
```

Ringkasan string blok `GameStartPoint_Change` di `tutoral.evt`:

```
0x2ec8: … "WarpTown"    "event_GameStartPoint_Change" "Chico_Beach03" …
0x2fe8: … "WarpTown_01" "event_GameStartPoint_Change" "T_Chico" …
```

## 9. Bukti yang dipakai (ringkas)

- `heva_zone_new.xtb` row 36/4/2 + `heva_itemetc.xtb` row 92 + `init_setitem{,_id,_jp,_tw}.xtb` row 34.
- `str_item.xtb` row 7683 (ID/EN), `str_message.xtb` STRID_TUTORIAL_SKIP, `str_quest.xtb` TUTORIAL_MSG_*.
- MIF `tutorial_map` (`[Potal]`, `[NPC/MOB]` 24 key, `[DEVICE Info]` 92 key) dan
  `chico_beach03` (`[Potal]`, `[REGEN Point]`).
- `sceneevt/sceneseq.xtb` tutorial (31 scene) dan chico_beach03 (`gamestart.ogg`).
- `Event/Dungeon/Tutoral.evt` (string kondisi/aksi + dua blok GameStartPoint_Change).
- Dump image primary: `0x4e8d60` (visibilitas), `0x4b9b5b` (dialog), `0x4b9e43` (dispatcher klik).
- Screenshot `boot-primary-world-id-01/screen-final.png` (SKIP tampil di map 36).

## 10. Implementasi Tahap A (19 Okt 2026)

Perubahan yang menyertai dokumen ini:

| Berkas | Isi |
|---|---|
| `data/catalog/tutorial-spawns.json` | katalog MIF zona 36: 48 `[NPC/MOB]`, 0 `[REGEN Point]`, 118 `[DEVICE Info]` |
| `data/catalog/scenes.json` | scene `tutorial` + `spawnCatalog`; catatan `interpretation` menunjuk validasi mesh |
| `data/fixtures/world-tutorial-npc.json` | entry map 36 + 48 spawn `0x42` + init set `4:5`×30, `4:25`×30, `4:92`×1 |
| `data/scenarios/world-tutorial-move.json` | skenario boot: tutup tip (831,277) lalu jalan (Right/Up) |
| `server/hevalab/interactive_server.py` | `--start tutorial\|pirke` (default `pirke`), `--fixture` tetap bisa menimpa |
| `tests/world_packets.test.cjs` | tes katalog + fixture tutorial (assert `null` lama dihapus) |
| `tests/test_mif_spawns.py` | `tutorial-spawns` masuk tabel paritas MIF + objek tanda tangan |

Tes: Node 528 lulus, Python 268 lulus, `ruff` bersih.

Bukti runtime (`qeon/artifacts/tutorial-npc-01`, `tutorial-move-01`):

- `world-state.json`: `current_zone = 36`, `entity_scan.alive_total = 49`
  (1 pemain vtable `0x6e9464` + **48 entitas** vtable `0x6e9a3c`) — seluruh katalog hidup.
- S2C 54 frame: `0x15` + `0x16`×3 + `0x23` + `0x01` + `0x42`×48; blob item memuat
  `t4:5x30`, `t4:25x30`, `t4:92x1`.
- `0x4e` echo `00fa3e9050005a09` = (8061, 4788, 1289) → snap 1 unit ke lantai mesh.
- Run `tutorial-move-01` (setelah tip ditutup): `0x48`/`0x46`/`0x49` — posisi berubah
  x/z sementara **`y` tetap 4788**: karakter berjalan di lantai, bukan melayang/terbang.
- Dialog SKIP tertangkap di screenshot (`screen-action-23-before.png`), dan konfirmasi
  mengirim **`0x50 0302`** (tas slot 2 = `tp_Chico_Beach03`).
- Anomali klien: 0 di kedua run.

Yang belum: fixture tutorial masih tanpa device (118 device MIF belum diuji sebagai
spawn `0x3f`), alarm `TUTORIAL_MSG_*` belum terlihat, dan jalur teleport item
(tipe 514) belum ada — itu Tahap B/C.

## 11. Siapa yang menjalankan tutorial? (temuan 19 Okt 2026, lanjutan)

Pertanyaan yang menentukan kenapa "roaming" jalan tapi mekanisme tidak: ternyata
**tutorial aslinya dijalankan skrip sisi server**, bukan diputar client sendiri.
Bukti statis (semua dari arsip client `core.pbz`, yang memang memuat berkas server
pula: `data/*.xtb`, `Event/*`):

### 11.1 Skrip zona server — `script/zone/tutorial_map.gm` (697 baris, CP949)

Header skrip menjelaskan kontraknya sendiri: `InitZone()` dipanggil saat zona
diinisialisasi, `SetEventFunction(hZone, "충돌박스", "EF_*")` memasang handler, dan
komentar `SetPause(hZone, 1)` berbunyi `서버 멈추기` ("hentikan server") — jadi ini
skrip server, bukan client.

Isi:
- `InitZone`: **menonaktifkan puluhan objek** — `Key_Dev_M*_ColBox*` / `TipBox*` /
  `HUGEBox*` / `Gate` / `Window`, `Key_Eff_M*_Arrow*` / `DemonGate*` / `Warp`,
  `Key_Mon_M1_Kasias1..3`, `BOSS`, pot. Jadi saat player masuk, hampir semua
  gerbang/panah/mob *mati* — itulah keadaan awal tutorial.
- Handler box (`EF_*`), pola: matikan box → nyalakan panah/gate lain → trigger:
  `EF_TIP_SKIP → DoUserEventTrigger("TIP_SKIP")`,
  `EF_TIP_JUMP → ColBox11 off, Arrow2 off, Arrow7 on, TIP_JUMP`,
  `EF_M1_HUGEBOX1 → TIP_CONRTOL`, `EF_WARP → DoUserEventTrigger("WarpTown")`, dst.
- Cutscene: `RunClientScript(hZone, "Key_Eff_M1_DemonGate", "Z36_Event003")`
  lalu `SetPause(hZone, 1)` (zona di-pause selama cutscene; `On_EventEnd` melepas).
- Callback quest-tool: `ON_SCENE03` (munculkan 3 Kasias setelah cutscene provokasi),
  `ON_SCENE04` (Iris diklik), `ON_SCENE05(.2/.3/.4)` (marble hancur per ruang),
  `ON_SCENE08` (terbang ke Ariel → `TF_WARP` → `WarpTown`).
- Penutup: trigger `WarpTown` dieksekusi `Tutoral.evt` sebagai
  `event_GameStartPoint_Change` → `Chico_Beach03`.

### 11.2 Berkas event zona — `Event/Dungeon/Tutoral.evt`

`data/heva_zone_new.xtb` **c14 (이벤트 파일)** baris 36 = `Event/Dungeon/Tutoral.evt`;
kolom c15..c18 (입장/퇴장/사망/킬링 시 발동 트리거ID) kosong untuk baris 36, c28
`필드 구분=1` (field), c34 `장치 데미지 보정 0.7`. Isi evt = blok nama objek +
nama keadaan: kondisi `Mon_M1_Kasias_Dead`, `Mon_Crystal1_Dead`, `On_Scene05..08`,
`@Tutorial_W_D2@`, `Key_Dev_*`; aksi `TIP_*`, `CL_Tu_M1_Irise`,
`cu_HPPotion_Deluxe`, `event_GameStartPoint_Change`. Jadi evt = daftar
*pengecekan + aksi* yang dieksekusi server saat `DoUserEventTrigger` /
callback quest-tool dipanggil.

### 11.3 Sisi client yang sudah tersedia (tinggal dipicu)

- `script/scenario.as`: `Z36_Event001..008` + `Z36_Inform001..006` — kamera
  cutscene (`SetSceneNumber("Scn…", n)` + `SetCharCameraEvent(-1,"EVT_…",true)`).
- `script/motionevent.as`: efek `TUTORIAL_SCN08_*`.
- `ground/pirke/tutorial_map/sceneevt/sceneseq.xtb`: 31 grup scene (`cmt` = nomor
  scene) — timeline dialog(1)/suara(2)/motion(3)/efek(4)/balon(5) per objek;
  voice `sound\scene\Z36_Event00N.ogg`.
- `data/tip_list.xtb` baris 129..151 = `TIP_Tutorial001..023` (grup 1001..1023 =
  "gambar output in-game", `TutorialTips_0xx.dds`, `SND_TIP_VOICE*`).
- API skrip client (blok registrasi `0x6d2xxx`): `SetSceneNumber`,
  `SetCharCameraEvent`, `StartConversation(hObject, stConvFile)`,
  `SetObjectActivate(string& szMifID)`, `PlaySoundTo`, `LoadScriptFile`.

### 11.4 Protokol: S2C `0x6c` = "jalankan skrip client"

Rantai dispatch (byte table `0x4d22f6`, dword table `0x4d2166`):
**opcode `0x6c` → index `0x42` → stub `0x4d1f77` → handler `0x4dbdb3`**:

1. baca u16 id objek di awal body (`[edi+6]`) → cari objek (`0x4120a0`);
2. bila objek tak ketemu: pakai posisi packed 8-byte di body+5 (+ heading `&0x1ff`);
3. baca nama fungsi (string NUL) lewat helper kursor `0x627206`;
4. panggil `0x4cfc01(engine, "scenario", <nama>, hObj, x, y, z, rotY)` — helper yang
   sama dipakai untuk `("interface","InitInterface")`, `("weapon", …)`.
5. Gerbang: `0x41db22(zona aktif)` (zona tutorial 31..36) + perbandingan state
   `[[0x78c3bc]+0x240]` vs `[[0x78c334]+0x66a8]` yang memilih karakter ke-6 nama
   harus `'1'` atau `'2'` — **hanya berlaku untuk nama ber-awalan `CVC_V`**
   (`strncmp(nama,"CVC_V",5)==0`); nama lain (mis. `Z36_EventNNN`) langsung
   dipanggil tanpa gerbang itu.

**Terverifikasi runtime 19 Okt 2026** (run `qeon/artifacts/tutorial-scene-01`):
frame S2C `0x6c` buatan append ke respons masuk-zona fixture
(`data/fixtures/world-tutorial-0x6c.json`) dengan body

```
ffff | 00 00 00 | 00c03e705081a60a | "Z36_Event002\0"
id     (3 pad)    packed pos (8032,5453,5383 — Key_Eff_M1_DemonGate)
```

→ client memutar **cutscene penuh**: letterbox sinematik, kamera event, latar nebula,
dan dialog Indonesia berganti-ganti ("Apa kau mendengar suaraku? buka matamu…" →
"Ini bukan mimpi. Kau sedang bersamaku saat ini.") dari
`conversation\DUNGEON\tutorial\turorial_scn02_text0N.cvt` (8 baris dialog,
timeline scene 2 = 3250 frame, motion `EVT_TUTO_SCN02_HERO_IDLE_DOWN`/`GETUP`/
`IDLE_NORMAL`). Zone tetap 36, 49 objek, 0 anomali, dan C2S tidak berubah
(hanya `0xb`/`0x4e`/`0x23`) — jadi scene murni digerakkan paket `0x6c` ini.
Screenshot: `screen-action-20-before.png` … `screen-final.png`.

Layout ini sudah masuk tooling: `world_packets.cjs` → `buildClientScriptCall({
name, position, objectId })` (frame 26 byte di atas, diuji byte-for-byte di
`world_packets.test.cjs`), dan reproducer-nya
`data/fixtures/world-tutorial-0x6c.json` (entry tutorial + frame `0x6c`).
Run lanjutan `tutorial-scene-02` (150 dtk) memperlihatkan scene berjalan sampai
adegan kuil (`TUTO_HERO`, dialog `…text07/08.cvt`) tanpa satu pun C2S tambahan.

Kandidat tetangga (keluarga objek): `0x6a` → handler `0x4dae42` (cari objek → panggil
`obj->f(1)`, kandidat `SetObjectActivate`), `0x6b` → `0x4de5cb`, `0x6f` → `0x4dbf3e`.

### 11.5 Yang masih kurang supaya mekanisme berjalan

| Bagian | Status |
|---|---|
| `0x6c` cutscene | **terverifikasi runtime** (`tutorial-scene-01`) dan **dipakai otomatis oleh driver** (`tutorial-driver-03`): layout body + pemanggilan `scenario.<nama>` jalan; client memutar scene penuh. Capture server asli (§11.8) mengonfirmasi frame yang sama untuk `Z36_Event001` |
| trigger user event (`TIP_*`, `MSG_*`, `WarpTown`) | **terpasang** (§11.9): S2C `0x33` = dispatcher pesan server (handler `0x4ea305`, subtipe di `body+0`, jump table `0x4ebb19`); subtipe `0x08` = "tampilkan tip dengan nama" (id tip ASCII di `body+5`). Peta lengkap 108 opcode S2C → handler di `data/catalog/opcode-handlers.json`; 20 trigger dipetakan ke id tip di `data/catalog/tutorial-events.json`. **Bukti:** tip pertama tampil di layar (run `tutorial-tip-03`) |
| alur SKIP tutorial → `Chico_Beach03` | **terpasang & terverifikasi** (§11.9): item `tp_Chico_Beach03` (itemetc row 92, tipe 514, `워프할 존 ID` = `Chico_Beach03`) → server memakai scroll + menyisipkan entry zona tujuan di balasan yang sama. Run `tutorial-skip-item-03`: klik SKIP → dialog konfirmasi → Konfirm → C2S `0x50` slot 2 → karakter mendarat di `Chico_Beach03` (minimap "Kai Bird's Nest"), arrival = marker `_S` (7467, 1740, 25944) sesuai capture live |
| `SetObjectActivate` | **terpasang** (§11.10): S2C `0x6a` = body 2 byte (u16 id objek di body+0; handler `0x4dae42` mencari objek di manajer dunia lalu memanggil method aktivasi). Driver mengirimnya untuk tiap aksi `object on`; arah "matikan" = `0x68` (handler `0x4dae26` → `0x48125c(obj)`, §11.13) dan kini ikut terkirim. Kandidat lama "0x6a bukan SetObjectActivate" ternyata keliru |
| dialog NPC (`CL_Tu_M1_Irise`) | **sisi server terpasang** (§11.11): tabel event diurai penuh, jadi `CL_Tu_M1_Irise` → spawn `NPC_Tu_Crystal_N_1` + `MON_Tu_Crystal_N_1` + handler `On_Scene04` + objek panah/`TipBox5`; file percakapan ada di tabel client sendiri (`heva_npc` kolom 42 = `conversation\Tu_Irise.cvt`) dan kolom 45 = `CL_Tu_M1_Irise`. Yang belum: opcode C2S yang membawa event klik itu |
| HP/kematian mob (Kasias, marble) | **terpasang sisi server** (§11.11): HP + death event dari `heva_npc` (kolom 10 & 35), serangan `C2S 0x4c` (1 byte state + posisi pemain) diresolusi server ke monster terdekat, HP habis → death event → tabel event (scene `Z36_Event003`, `Z36_Event005`..`05_4`, `Z36_Event008`). Damage per serangan masih nilai lab (`attack_damage()` = sepertiga HP monster; §11.16), rumus damage server asli belum dipetakan |
| `SetPause` | **terpasang** (§11.8): S2C `0x22` (u32 @body+0 + u8 @body+4, handler `0x4d95b0`); driver mengirim `pause:on` (nilai 4) bersama frame scene dan melepasnya (`pause:off`, nilai 0) saat client mengirim notifikasi `0x01` — persis pasangan di capture asli |
| scene pembuka `Z36_Event001` | **dipasang** (§11.8): `.gm` tidak pernah memulainya (server asli melakukannya dari lapisan quest); driver menjadwalkan frame `0x6c` yang sama 1,8 dtk setelah arm |
| deteksi tabrakan box | **selesai** (`TutorialTriggers`, §11.7): geometri baris MIF sendiri + sisi-naik, plus **sapuan lintasan antar-laporan** (client hanya melapor saat arah berubah/berhenti) — langkah 100 unit, batas lari 700 u/s + `|dy|` ≤ 500. Bukti: `tutorial-warp-02` memicu `Key_Dev_M1_Portal → EF_WARP` (box 500 unit yang dilewati di antara laporan z=5371 → z=6644); guard teleport diuji di `test_a_teleport_does_not_sweep_the_map` |
| notifikasi akhir cutscene dari client | **ada**: `C2S 0x01` (`body=…74`) memicu `On_EventEnd` → `.gm` `SetPause(hZone, 0)` → S2C `0x22` mode 0 pada milidetik yang sama (capture asli t=6,708; lab `tutorial-scene-wait-01` t=54,246, 10,1 dtk setelah scene 1 dikirim — durasi penuh scene 1). Frame yang sama juga = **tombol skip cutscene: `Escape`** (`tutorial-skip-03`: Escape t=68,13 → `0x01` t=68,134, 5 ms kemudian). Klaim lama "tidak ada" keliru dua kali: run lama tidak pernah mengirim pause sehingga client juga tidak mengirim notifikasinya, dan "diamnya" C2S di run itu berasal dari tidak adanya input, bukan cutscene yang masih berjalan |

### 11.6 Spesifikasi driver (ekstraksi `tutorial_map.gm`)

`InitZone` mematikan **52 objek** (box/gate/panah/mob) → keadaan awal tutorial;
`SetEventFunction(hZone, "<key>", "<EF_*>")` memasang 26 box ke handler (daftar
persisnya = `data/catalog/tutorial-driver.json`). Peta lengkap box → aksi:

| Box MIF (`Key`) | Aksi |
|---|---|
| `Key_Dev_M1_TipBox1` | panah2 on; timer 1 dtk → `TIP_CONRTOL2` |
| `Key_Dev_M1_TipBox2` | `TIP_CONVERSATION` |
| `Key_Dev_M1_ColBox6` | panah10 off → panah11 on |
| `Key_Dev_M1_TipBox3` | `ON_BLOOD` |
| `Key_Dev_M1_TipBox4` | `TIP_JUMP2` |
| `Key_Dev_M1_TipBox5` | `TIP_ATTACK2` |
| `Key_Dev_M1_TipBoxSKIP` | `TIP_SKIP` |
| `Key_Dev_M1_ColBox2` | panah7 off → panah3 on |
| `Key_Dev_M1_ColBox11` | panah2 off → panah7 on; `TIP_JUMP` |
| `Key_Dev_M1_HUGEBox1` / `M2` / `M3` / `M4` | `TIP_CONRTOL` (M3 tanpa trigger) |
| `Key_Dev_M1_SCEBox1` | cutscene `Z36_Event002` |
| `Key_Dev_M1_ColBox8` | `Z36_Event007` + `M1_ColBox7`/`M1_TipBox3`/`BOSS` on |
| `Key_Dev_M2_ColBox2` | `Z36_Event006` + `M2_ColBox5` on |
| `Key_Dev_M2_ColBox4` | `MSG_M2_3` |
| `Key_Dev_M2_ColBox3` | (hanya matikan box) |
| `Key_Dev_M3_TipBox1` / `2` / `3` | `TIP_CANNON` / `TIP_LEVER` / `TIP_CONRTOL` |
| `Key_Dev_M3_ColBox2` | `TIP_CRYSTAL` + `DVC_ENDGATE_ELE_01/02` on |
| `Key_Dev_M3_ColBox3` | `TIP_LEVER` + `Z36_Inform005` |
| `Key_Dev_M4_TipBox1` | (hanya matikan box) |
| `Key_Dev_M4_ColBox3` | `Z36_Inform006` + `ON_GOLEM` + `M4_ColBox2` on |
| `Key_Dev_M1_Portal` | `WarpTown` |

Milestone yang dipanggil sistem quest server (bukan box):

| Fungsi | Aksi |
|---|---|
| `ON_SCENE03` | `Z36_Event003` + munculkan 3 Kasias + `M1_TipBox5` on |
| `ON_SCENE04` | `Z36_Event004` (Iris diklik) |
| `ON_SCENE05` / `05_2` / `05_3` / `05_4` | `Z36_Event005*` (marble per ruang) |
| `ON_SCENE08` | `Z36_Event008` + timer 103 dtk → `WarpTown` |

Catatan implementasi: `mif_spawns.py` kini menyimpan kolom pertama MIF sebagai
`key` (npcs + devices; empat katalog zona + `pirke-npcs.json` sudah
diregenerasi), jadi box di atas bisa dicocokkan langsung — contohnya
`Key_Dev_M1_SCEBox1` → `BBox_2500*150*900` (`row` 930, worldId 152,
`collisionMesh` `ground\Trip\Device\BBox\B_box_2500x150x900.PBM`) di
(8017, 5494, 3383); `Key_Dev_M1_TipBoxSKIP` = BBox yang sama pada
(8017, 4790, 2033), konsisten dengan tombol SKIP yang sudah terlihat di client.
Driver cukup memakai dimensi box dari namanya (`2500*150*900`) atau PBM-nya
untuk deteksi tabrakan dari posisi player (`0x46/0x48`).

### 11.7 Driver v0 (19 Okt 2026): tabrakan box → handler

Implementasi Tahap E, semua terverifikasi tes (Node 537, Python 288, ruff bersih):

- **Spec**: `tools/catalog-gen/tutorial_driver_spec.py` membaca
  `script/zone/tutorial_map.gm` → `data/catalog/tutorial-driver.json`
  (26 binding, 52 objek dimatikan `InitZone`, 36 handler, 2 `LinkToDevice`,
  timer `TF_WARP`/`TF_DELAY_TIP_CONTROL`);
  `tests/test_tutorial_driver_spec.py` meregenerasi + membandingkan
  (parity) dan memaku fakta yang dipakai driver.
- **Runtime**: `interactive_server.py` → `TutorialTriggers`. Setiap laporan
  posisi (`0x46/0x48/0x49/0x4e`) diuji terhadap box aktif — geometri dari baris
  MIF sendiri (nama `BBox_2500*150*900` + heading; `BBox_HUGE` jatuh ke radius
  500) dan band vertikal ±(dy/2+150) karena arti y MIF (alas vs pusat) belum
  pasti. Sisi-naik memicu handler **sekali**; `RunClientScript` dikirim sebagai
  S2C `0x6c` (worker `kind: client-script` di `world_packets.cjs` yang memanggil
  `buildClientScriptCall`), sedangkan aksi lain (`TIP_*`/`MSG_*`, `pause`,
  object on/off, `LinkToDevice`) dicatat `pending` di `tutorial.jsonl` + event
  run sampai opcode-nya ketemu. Timer `AddTimeEventFuncion` dijalankan nyata
  (dijadwalkan, dipanen pada frame berikutnya setelah jatuh tempo).
- **Pemasangan**: jalan di dua runner — `interactive_server.py` (manual +
  `--replay`) dan `boot_probe.py` (run otomatis/screenshot, memakai worker
  `--shop` atau menyewa worker sendiri). Flag kontrol: `--no-tutorial`.
  State awal = 20 box aktif; 6 box (HugeBox×4, `M1_TipBox3`, `M1_TipBox5`)
  dimatikan `InitZone` dan dinyalakan lagi oleh handler lain (`EF_Scene07`,
  `ON_SCENE03`) → driver ikut men-arm ulang.
- **Bukti run `tutorial-driver-03`** (skenario `data/scenarios/tutorial-walk-scene.json`:
  tutup tip di (831,277) lalu 10 tap `Right` 1 dtk): jalan kaki itu melewati
  koridor dan memicu handler aslinya berurutan — `TipBox1 → EF_TIP_CONTROL`
  (t=45,6 dtk), timer `TF_DELAY_TIP_CONTROL` → `TIP_CONRTOL2` (49,3),
  `TipBoxSKIP → EF_TIP_SKIP` + `TIP_SKIP` (50,2), `ColBox11 → EF_TIP_JUMP`
  (54,3), `ColBox2 → EF_ARROW7` (58,3), **`SCEBox1 → EF_Scene02` → S2C `0x6c`
  `Z36_Event002`** (59,8), lalu `TipBox2 → EF_TIP_CONVERSATION` (59,8). Frame
  yang keluar identik dengan frame uji tangan
  (`ffff00000000c03e705081a60a5a33365f4576656e7430303200`), dan client memutar
  cutscene penuh: `screen-action-32-before.png` (nebula + "Apa kau mendengar
  suaraku? buka matamu…") sampai `screen-final.png` (adegan kuil, "Benar. Dia
  adalah pahlawan yang telah menyelamatkan dunia ini."). Jadi mekanismenya sudah
  jalan di lab: **jalan → box → handler → scene**, tanpa frame yang disuntik tangan.
- Sebelumnya `tutorial-driver-02` (kode pra-fix) hanya mencatat fire pertama
  (`TipBox1`) lalu jatuh pada bug `armed` (objek non-box ikut diuji tabrakan);
  bug itu kini diperbaiki + dites (`test_*_re_arms_the_boxes_it_owns`).

**Peta tombol map 36** (dari run recon `tutorial-driver-01`, 4 dtk per tombol):
`Right` menambah z, `Left` mengurangi z, `Up` mengurangi x, `Down` menambah x —
koridor tutorial membentang +z (1267→6268) di x≈8010..8045, jadi jalan ke depan
= tahan/tap `Right`. Client melaporkan posisi **saat arah berubah (0x48) dan
saat berhenti (0x49/0x46)**, bukan kontinu, sehingga skenario jalan harus berupa
tap-tap pendek (~1 dtk) supaya sampling posisi tidak melompati box.

**Tangga harus dilompati** (temuan 19 Okt 2026): setelah ~10 tap `Right`
karakter berhenti di kaki tangga batu dan tidak naik lagi — jalan datar saja
tidak memindahkan `y`. Run `tutorial-jump-01` merekamnya: posisi berhenti di
`z≈2672` (`y=4788`) dengan `x` masih bergeser 8061→8087 (menempel dinding
tangga), lalu **tiap lompatan menaikkan `y`**: `0x4b` (take-off, posisi
`y=4788`) → `4858` → `4975` → `4981` (undakan) → lompat lagi → `5057` → `5168`
→ `5172`. Jadi **C2S `0x4b` = lompat** (posisi packed take-off) dan client
melaporkan sendiri hasil lompatannya lewat `0x48`/`0x4e`/`0x49` (server tidak
perlu menjawab). Capture live mengonfirmasi pasangannya: di kota pemain
menyerang lalu melompat — `0x4c` (serangan) disusul `0x4b` (lompat), sesuai
catatan meta "1 attack → 1 jump". Tombolnya: tutorial Indonesia "Operasi Dasar"
= `Z` target, `X` attack, `C` jump, panah move. Skenario
`data/scenarios/tutorial-walk-jump.json` menambahkan burst `key_down Right` +
`C` ×2 + `key_up Right` (8 burst) lalu jalan datar + `X` ×2.
Catatan geometri: `SCEBox1` (scene 2) duduk di lantai `y=5494`, jadi selama
karakter masih di `y≈5172` box itu memang belum boleh terpicu (band vertikal
±225 di sekitar `5494`).

### 11.8 Capture server asli: alur tutorial di wire (19 Okt 2026)

Sumber: `captures/sesi-referensi.pcap` + `-ordered.txt` (recon live
16 Okt: hapus karakter → buat karakter → tutorial → SKIP → jalan/attack/jump;
meta: `captures/sesi-referensi.meta.txt`). Sesi game = conn 4.
Ini bukti pertama sisi server asli untuk alur tutorial, dan tiga temuan:

1. **Scene pembuka dikirim server.** `0x15` masuk zona 36 di t=1,105 dtk
   (mapId u16 @body+38 = 36 ✓ sama dengan layout lab). Lalu t=2,938 dtk:
   ```
   S2C 0x6c body = e015 0000 | 00c03e805081a60a | "Z36_Event001\0"   (32 B)
   ```
   objek `0x15e0` (DemonGate milik client) + posisi packed `(8032, 5453, 5384)`
   — satu unit dari baris MIF `Key_Eff_M1_DemonGate` (`5383`). `tutorial_map.gm`
   **tidak pernah** memanggil `Z36_Event001` (hanya `Z36_Event002` di baris 431),
   jadi scene pembuka datang dari lapisan quest server, bukan skrip zona. Lab
   memakainya: `TUTORIAL_ENTRY_SCENE_*` di `interactive_server.py` menjadwalkan
   frame yang sama 1,8 dtk setelah driver arm, beranchor di DemonGate (tes:
   `test_entry_scene_plays_after_the_recorded_delay`).
2. **`0x22` = `SetPause`.** Tepat sesudah `0x6c`: t=2,939 `S2C 0x22
   body=04000000ff`, lalu t=6,708 `body=00000000ff`. Handler: stub `0x4d1f83`
   → `0x4d95b0` (4 instruksi: u32 @body+0, u8 @body+4 → method manajer
   `[0x78c338]` via `0x4963db`). Pemetaan nilainya terkunci oleh pasangan di
   capture: `EF_Scene02` = `RunClientScript` + `SetPause(hZone, 1)` (baris
   431-433) → `04 00 00 00 ff`; dan `.gm` `On_EventEnd = SetPause(hZone, 0)`
   (baris 187-192) → `00 00 00 00 ff`. Pemicu lepasnya juga jelas: **t=6,708
   client mengirim `C2S 0x01`** (`body=07000100000074`) dan server membalas
   `0x22` pada milidetik yang sama. Jadi client memang melaporkan akhir scene;
   selama ini tidak terlihat karena run lab lama tidak mengirim pause (client
   hanya mengirim notifikasi itu saat zona sedang pause) dan tidak ada input,
   bukan karena cutscene masih berjalan — `tutorial-scene-wait-01` mengukur
   scene 1 = 10,1 dtk penuh dari kirim scene sampai notifikasi.
   **Implementasi:** driver kini
   mengirim `0x22` mode 4 bersama frame scene (`pause:on`, tercatat delivered)
   dan membalas notifikasi `0x01` dengan `0x22` mode 0 (`pause:off`, rekaman
   `tutorial_pause`/`On_EventEnd`) — frame-nya di `buildZonePause()` dan
   `world_packets.test.cjs` (byte-for-byte dengan capture).
3. **SKIP → `Chico_Beach03` di wire.** t=10,037 C2S `0x50` slot tas 2
   (`tp_Chico_Beach03`) → t=10,038 reply `0x50` → t=10,052 entry `0x15`
   dengan **mapId @body+38 = 4**. Jadi teleport pasca-tutorial memang dilakukan
   server lewat cabang item (efek 514), bukan client: bukti wire untuk
   tujuan `Chico_Beach03` (row 4) yang sebelumnya hanya dari tabel.
   Tanda tangan `WarpTown → event_GameStartPoint_Change + Chico_Beach03` di
   `Tutoral.evt` adalah sisi client (mulai titik spawn), bukan pemicu teleport.

**Peta opcode→handler 0x5c..0x7f** (dari byte[0x4d22f6+op] → dword[0x4d2166+idx*4],
tiap stub = `mov ecx, esi; call <handler>`):

| op | handler | catatan |
|---|---|---|
| `0x5e/0x5f` | `0x4dbbda` | LinkToDevice (sudah dipakai lab) |
| `0x60` | `0x4e5aab` | |
| `0x61` | `0x4da99f` | |
| `0x62/0x63/0x64` | `0x4dabf5` / `0x4dacab` / `0x4dad5f` | berurutan, satu keluarga |
| `0x65/0x68/0x6a` | `0x4dae60` / `0x4dae26` / `0x4dae42` | `0x6a` = u16 id → `0x481412(obj, 1)` (tampilkan), `0x68` = u16 id → `0x48125c(obj)` (sembunyikan); pasangan `SetObjectActivate(key, 1\|0)` — §11.13 |
| `0x6b` | `0x4de5cb` | |
| `0x6c` | `0x4dbdb3` | jalankan `scenario.<nama>` (terverifikasi) |
| `0x6d/0x6e` | `0x4e57b5` / `0x4e58a0` | |
| `0x6f` | `0x4dbf3e` | |
| `0x71..0x75` | `0x4e212c` / `0x4db610` / `0x4db89c` / `0x4d84f2` / `0x477dd7` | |
| `0x22` | `0x4d95b0` | kandidat SetPause (di atas) |

**Berkas `.evt` (1860 buah) sudah bisa diekstrak:**

```bash
python3 -B server/hevalab/labserver/common/assets.py extract qeon/work/client \
  --match "*.evt" --verify none --out qeon/work/evt-raw --max-total-mib 300
```

`event/dungeon/tutoral.evt` = tabel event **sisi server** (bukan client):
kondisi `Mon_*_Dead` / `CL_Tu_M1_Irise`, aksi memakai key MIF (`Key_*`),
item (`cu_*`), id tip (`TIP_Tutorial0NN`), callback (`On_SceneNN`), dan
`event_GameStartPoint_Change` + `Chico_Beach03`. Karena itu nama trigger
(`TIP_SKIP`, `WarpTown`, …) tidak ada di image client — client hanya menerima
perintah jadi.

**Bukti run lab (19 Okt 2026):**

- `tutorial-entry-01`: scene pembuka terkirim otomatis — `tutorial_trigger
  {origin: timer:__entry_scene01, delivered: [script:Z36_Event001]}` pada
  t=45,458 dtk (frame di S2C conn 2: `ffff 0000 00c03e705081a60a
  "Z36_Event001\0"`, layout identik capture asli selain object id `ffff` +
  posisi DemonGate yang sudah ada di lab).
- `tutorial-jump-01`: karakter macet di kaki tangga (sudah dijelaskan di atas);
  `0x4b` = lompat; y naik 4788 → 4981 → 5173.
- `tutorial-jump-02` (skenario `tutorial-walk-jump.json`): rantai handler terus
  berjalan — `TipBox1 → EF_TIP_CONTROL`, timer `TIP_CONRTOL2`, `TipBoxSKIP →
  EF_TIP_SKIP`, `ColBox11 → EF_TIP_JUMP`, `ColBox2 → EF_ARROW7`, **`SCEBox1 →
  EF_Scene02` → S2C `0x6c` `Z36_Event002`**, `TipBox2 → EF_TIP_CONVERSATION`;
  posisi naik 4788 → 4981 → 5173 → 5372. Sesudah scene menyala, C2S berhenti
  (lihat poin 2) — jadi jalan menuju Portal (`z=6268`, `EF_WARP`) belum
  tercapai dan menunggu implementasi 0x22/async.

**Durasi cutscene (sceneseq.xtb + suara, 19 Okt 2026).**
`sceneseq.xtb` menyimpan timeline per scene: kolom `Start Frame`, `Close Frame`
(frame), `Type` (1 dialog, 2 suara, 3 motion, 4 efek, 5 balon — data juga
memuat 6/7 untuk suara per-dialog), `Object ID`, `Action ID`, `loop`; `cmt` =
nomor scene. Rentang per grup: scene 1 `0..800` (1 entri efek
`TUTORIAL_SCN02_OPEN_02`, tanpa dialog), scene 2 `0..5600` (47 entri: 14 dialog
`turorial_scn02_text01..16.cvt` + suara), scene 3 `0..1000`, scene 4 `0..1760`,
scene 5 `0..500`, scene 6/7/8 `0..3300`, scene 9 `0..800`, scene 10 `0..950`,
scene 11 `0..140`, scene 12 `0..180`, scene 13 `0..210`, scene 14 `0..200`,
scene 15/16 `0..3300`, scene 17 `0..5000`.

Terukur di lab: scene 1 = 800 frame dan client memutarnya **10,06 dtk** (run
`tutorial-scene-wait-01`: scene dikirim t=44,19, `C2S 0x01` + lepas t=54,25) →
±79,5 frame/dtk. Scene 2 memakai 14 voice sungguhan
(`sound/voice/tutorial/scn02/scn02_voiceNN.wav`, total **103,9 dtk**; voice07
12,2 / voice11 17,5 / voice14 21,9 dtk). Model `max(rentang frame, durasi
voice)` per blok dialog + ekor ≈ **135 dtk**, dan run `tutorial-jump-04`
(scene 2 mulai t=76,4; run habis t=180,5) memang belum melihat ujungnya — tidak
ada `0x01` setelah >104 dtk di dalam scene. Konsekuensinya: scene 2 **tidak
muat dalam satu run 178 dtk** bila karakter harus memanjat tangga dulu;
tooling `--spawn x,y,z[,heading]` (world_packets.cjs) bisa memulai run tepat di
batas `SCEBox1`.

Catatan penting: dua scene beruntun membuat client **mengabaikan yang kedua** —
run `tutorial-skip-02` (spawn langsung di dalam `SCEBox1`) mengirim `Z36_Event001`
t=45,1 lalu `Z36_Event002` t=46,0; client hanya memutar scene 1 lalu kembali
normal, scene 2 tidak pernah jalan. Karena itu skenario lab harus masuk
`SCEBox1` **setelah** scene pembuka selesai (`tutorial-skip-03`/`warp-02`).

**Skip cutscene = `Escape` (terukur di `tutorial-skip-03`).** Scene 2 mulai
t=61,450; pada t=68,13 skenario menekan `Escape` dan **5 ms kemudian** client
mengirim `C2S 0x01` (`body=74`) — frame yang sama dengan "selesai scene" alami
di atas. Driver lalu melepas pause (`0x22` mode 0, t=68,144) dan client
langsung menerima input lagi (frame jalan `0x48/0x49/0x46` sejak t≈110).
Tombol panah/`c` yang ditekan di tengah scene **tidak** memicu apa pun
(jump-02/04 menahan scene >100 dtk walau `c`/klik ditekan), jadi `Escape`
memang jalur skip-nya, bukan "sembarang tombol". Capture asli konsisten:
pemain menekan sesuatu 3,77 dtk setelah `Z36_Event001` → `C2S 0x01` + `0x22`
lepas pada t=6,708 (meta capture: "tunggu tutorial → SKIP").

**Masih terbuka:** opcode trigger user event (`TIP_*`) dan `SetObjectActivate`. Capture di atas tidak memuat fase jalan tutorial
(pemain menunggu scene lalu langsung SKIP), jadi belum ada satu pun frame
`TIP_*` yang terekam. Langkah paling murah: satu recon live baru **sambil jalan
menyusuri TipBox1..TipBox3 lalu SKIP**, decode dengan `tools/decode-pcap.ts`,
dan cari opcode pada jendela t≈3..30 dtk.

### 11.9 Opcode `0x33` = dispatcher pesan server + alur SKIP → `Chico_Beach03` (20 Okt 2026)

**Peta opcode S2C lengkap.** Client tidak memanggil handler langsung: ia
memakai tabel byte `0x4d22f6` (opcode → indeks handler, `0x63` = tak
ditangani) lalu tabel dword `0x4d2166` (indeks → stub) dan setiap stub hanya
`jmp` ke handler asli. Membaca kedua tabel + target `jmp` menghasilkan peta
**108 opcode → handler** (94 handler unik) yang disimpan di
`data/catalog/opcode-handlers.json`. Nilainya cocok dengan peta lama:
`0x15`→`0x4df197`, `0x16`→`0x4dc5bc`, `0x22`→`0x4d95b0`, `0x5e/0x5f`→`0x4dbbda`,
`0x6a`→`0x4dae42`, `0x6c`→`0x4dbdb3`.

**`0x33` = "pesan server" (handler `0x4ea305`).** Body: byte `body+6` = subtipe
(bit `0x80` = flag tambahan), body+0 = awalan 6 byte. Subtype dipetakan lewat
jump table `0x4ebb19` (indeks 0x00..0x10, sisanya ke `0x4eafa2`/`0x4eafd0`).
Subtype yang terpetakan dari disassembly:

| Subtype | Alamat | Isi (terbaca dari handler) |
|---|---|---|
| `0x00` | `0x4ea374` | string (kapasitas 9) + u16 `body+7` → pesan sistem + suara |
| `0x01`,`0x0a`..`0x0c` | `0x4ea50f` | string + string → pesan/berita + suara (objek `0x7ac9a8`) |
| `0x08` | `0x4eae79` | string (kapasitas 11) → `0x4bdc1c` = **tampilkan tip dengan nama** |
| `0x09` | `0x4eae9d` | string (kapasitas 19) + dword `body+7` → pesan dengan id `0x5dd` + suara |
| `0x0d` | `0x4ea45d` | string (kapasitas 13, UTF-16 reader `0x62723c`) + dword `body+9` → **ubah start point** (tiga objek: `0x78c358`, `0x7afd40`, `0x7ad550`) |
| `0x0e` | `0x4ea49f` | string (13) + dword `body+9` → lookup nama objek + registry string |

Kapasitas 13 byte persis memuat "Chico_Beach03" (12 huruf + NUL) — cocok dengan aksi
`event_GameStartPoint_Change` pada blok `WarpTown` di `tutoral.evt` (§8).

**Tip tutorial ADA di build Indonesia.** `tip_list.xtb` punya baris
`TIP_Tutorial001..023` (gambar `TutorialTips_001.dds`, grup 1001..1023) dan
arsip client **memuat** 19 gambar tutorial: `localize/indonesia/tips/
tutorialtips_001.dds` … `tutorialtips_019.dds` (nama aset dibaca dari **index**
`FileBuster.db1`, bukan dari isi `.pbz` — pencarian grep mentah pada `.pbz`
menihilkan nama dan sempat membuat klaim "tidak ada" yang salah). Jumlah 19
cocok dengan baris tip yang punya gambar unik; `localize/indonesia/str_tip.xtb`
 Holds the localized strings. Jadi target tip tutorial adalah
`TIP_Tutorial001` s.d. `TIP_Tutorial019`, dan `tips.dds` pun ada
(`localize/indonesia/tips/tips.dds`).
Client tetap **tidak** menyimpan nama trigger server (`TIP_CONRTOL`,
`Tutoral.evt`, `GameStartPoint`, `CL_Tu_M1_Irise` = 0 hit di image) → resolusi
trigger tetap di sisi server ✓.

**Pemetaan trigger → tip** dari `Event/Dungeon/Tutoral.evt` (string-pool
berurutan: nama trigger diikuti aksi): `TIP_CONRTOL2`→`TIP_Tutorial001`,
`TIP_JUMP`→`TIP_Tutorial002`, `TIP_CONVERSATION`→`TIP_Tutorial003`,
`TIP_ATTACK`→`TIP_Tutorial004`, `TIP_GETTING`→`TIP_Tutorial005`,
`TIP_SKILL`→`TIP_Tutorial006`, `TIP_ITEMUSE`→`TIP_Tutorial007`,
`TIP_JUMP2`→`TIP_Tutorial008`, `TIP_SWAP`→`TIP_Tutorial009`,
`TIP_LEVER`→`TIP_Tutorial010`, `TIP_CANNON`→`TIP_Tutorial011`,
`TIP_CRYSTAL`→`TIP_Tutorial012`, `TIP_ATTACK2`→`TIP_Tutorial013`,
`MSG_M2_3`→`TIP_Tutorial014`, `TIP_WARP`→`TIP_Tutorial015`,
`ON_GOLEM`→`TIP_Tutorial016`, `ON_BLOOD`→`TIP_Tutorial017`,
`TIP_SKIP`→`TIP_Tutorial019`, `TIP_CONRTOL`→`TIP_Tutorial021`,
`TIP_CONVERSATION2`→`TIP_Tutorial023`. `.gm` memanggil 24
`DoUserEventTrigger` dengan 16 nama trigger unik ✓.

**SKIP → `Chico_Beach03` (terpasang & terverifikasi).** `heva_itemetc` row 92 =
`tp_Chico_Beach03` (tipe **514**, `사용시 효과 이펙트 ID` = `CHA_TELEPORT`,
`워프할 존 ID` = **`Chico_Beach03`**). Baris KR 90 `tp_T_Chico` → `T_Chico`
tidak dipakai (memang tidak ada di init set client ini). Implementasi lab:

1. `ShopCatalog.warp_item(type, content)` membaca baris itemetc → `{zone, itemId, effect}`.
2. `QashShop.answer_use` memakai scroll → memakai efek 0x50 lalu **menyisipkan
   entry zona tujuan** ke balasan yang sama (`answer_warp_item`), persis urutan
   server asli: C2S `0x50` (container 3 slot 2, t=10,037) → S2C `0x50`
   (t=10,038) → S2C `0x15` mapId 4 (t=10,052).
3. Worker Node menerima `{"kind":"entry","zone":"Chico_Beach03"}` (resolusi
   zone→scene lewat `sceneNameForZone`) dan membangun entry 322 frame
   (0x15 + 0x16×3 + 0x23 + 0x01 + 7 device + 92 NPC + 217 mob).

Bukti wire: capture live `sesi-referensi` — S2C `0x15` mapId 4
punya posisi packed `00563a8055066603` yang ter-decode jadi **(7467, 1740,
25944)**, persis marker **`Chico_Beach03_S`** (7467.40, 1740.31, 25944.38) —
bukan marker arrival `_D_02` dari portal. Jadi scroll skip mendarat di `_S`.

Bukti runtime lab (`qeon/artifacts/tutorial-skip-item-03`): klik tombol SKIP
(992, 668) membuka dialog client "News … yakin ke luar dari tutorial mode?"
(Confirm/Batal); klik **Konfirm** (576, 460) → C2S `0x50` slot 2 →
`uses.jsonl`: `warp_item` (zone Chico_Beach03, map_id 4, 322 frame, 28.844 B)
+ `use` (count 1→0). Screenshot akhir: minimap "**Kai Bird's Nest**", NPC
"Teleporter Kai", tombol SKIP hilang → karakter benar-benar berada di
`Chico_Beach03`.

**Yang masih perlu trigger server:** `WarpTown` (portal natural di akhir
tutorial) memakai aksi yang sama — `event_GameStartPoint_Change "Chico_Beach03"`
— jadi jalur ini tinggal mengirim 0x33 subtipe `0x0d` (nama zona) lalu entry
zona. `SetObjectActivate` kini lengkap dua arah (§11.13: `0x6a`/`0x68`);
yang masih kosong hanya frame **HP monster saat ini** (§11.14).

### 11.10 `SetObjectActivate` = S2C `0x6a`, dan `WarpTown` sebagai akhir tutorial (20 Okt 2026)

**Opcode `0x6a` (handler `0x4dae42`) = SetObjectActivate.** Handler-nya
singkat: `movzx eax, word ptr [ecx+6]` → cari objek di manajer objek
(`0x78c340`, lookup `0x41db53`) → `push 1; call 0x481412` (method aktivasi
entitas). Packet-nya cuma **body 2 byte**: u16 id objek di body+0 (handler
menerima *frame*, jadi offset 6 di handler = body+0 — sama seperti `0x42` yang
membaca id di `esi+6` dan baris NPC di `esi+0x37` = body+0x31 ✓).

Kandidat lama "0x6a bukan SetObjectActivate" (§11.5) ternyata **keliru**:
perbedaannya hanya arah — `0x6a` selalu mengaktifkan (argumen 1 ✓), sedangkan
`SetObjectActivate(..., 0)` (matikan) tidak punya opcode-nya sendiri, jadi
acciones "off" tetap tercatat sebagai `pending` ✓.

Server lab sekarang mengirim `0x6a` untuk setiap aksi `object on` di
driver: id objeknya berasal dari katalog MIF (NPC/MOB = entitas 2000+seq,
[DEVICE Info] = 101+seq ✓ — sama dengan penomoran spawn di
`world_packets.cjs`). Contoh dari `tutorial-driver.json`: `ON_SCENE03`
menyalakan `Key_Mon_M1_Kasias1..3` (entitas 2000+seq ✓) dan `Key_Dev_M1_TipBox5`;
`EF_Scene07` menyalakan `BOSS` ✓.

**`WarpTown` = akhir tutorial.** `.gm` memunculkan `DoUserEventTrigger(hZone,
"WarpTown")` saat karakter mencapai box portal; tabel event zona
(`Event/Dungeon/Tutoral.evt`, offset 0x2ec8) memetakannya ke
`event_GameStartPoint_Change` dengan nilai **`Chico_Beach03`** (blok KR
`WarpTown_01` → `T_Chico` di 0x2fe8 tidak dipakai). Pemetaan trigger ini kini
disimpan di `data/catalog/tutorial-events.json` ✓ (bersama pemicu kematian
mob: `Mon_M1_Kasias_Dead` → `ON_SCENE03`, `Mon_Crystal1..4_Dead` →
`On_Scene05*` ✓).

Ketika trigger itu masuk, lab menjawab dengan **entry zona tujuan** — bundle
yang sama seperti warp `[Potal]` dan scroll skip ✓ (0x15 + 0x16×3 + 0x23 + 0x01
+ device + NPC + mob ✓), jadi pemain berakhir di `Chico_Beach03` pada marker
`_S` ✓ (7467, 1740, 25944 ✓ — sama dengan capture live ✓).

Bukti runtime (`qeon/artifacts/tutorial-portal-warp-02`, fixture
`world-tutorial-portal.json` = spawn di dekat portal `Key_Dev_M1_Portal`):
`EF_WARP` → `event:WarpTown` → `tutorial_warp` (zone Chico_Beach03, map_id 4,
322 frame, 28.844 B) → **laporan posisi client berikutnya = (7467, 1740,
25944)** ✓ (persis marker `_S` ✓) dan screenshot akhir menampilkan minimap
"**Kai Bird's Nest**" + NPC "Teleporter Kai" ✓, tombol SKIP hilang ✓.
Dengan begitu **tutorial punya dua akhir yang terbukti**: scroll skip
(`tutorial-skip-item-03` ✓) dan warp natural di portal ✓.

**Kirim tip tutorial (terpasang).** Format paketnya sudah terkunci dari
disassembly: helper string `0x627206` (byte) dan `0x62723c` (UTF-16) membaca
**body[0..1] = panjang body**, lalu menyalin ekor body mulai dari offset tetap
per subtipe ke buffer lokal. Offset per subtipe terbaca dari nilai yang
disimpan handler sebelum memanggil helper: `0x00`→9, `0x01`/`0x02`→7,
`0x03`→9, `0x04`→7, `0x07`→11, `0x08`→11, `0x09`→19, `0x0d`/`0x0e`→13
(UTF-16), `0x0f`→9, `0x10`→11. Subtype `0x08` memanggil `0x4bdc1c` =
"tampilkan tip dengan nama" — nama itu dicari di peta nama tabel tip
(`0x507a3c`), jadi string-nya adalah **id tip** (`TIP_Tutorial001`, 15
karakter ✓ muat karena 11 itu offset, bukan kapasitas).

Encoder: `server/hevalab/common/world_packets.cjs` `buildServerMessage()` + kind worker
`"message"`. Driver: `TutorialTriggers._tip()` mengirimnya saat trigger
`TIP_*`/`MSG_*`/`ON_*` muncul, memakai pemetaan trigger→tip di
`data/catalog/tutorial-events.json` (20 trigger, dibaca dari urutan string-pool
`tutoral.evt` ✓).

**Bukti runtime (run `tutorial-tip-03`).** Tip pertama (`TIP_CONRTOL2` →
`TIP_Tutorial001`) tampil di layar: *"Silahkan bergerak ke lokasi Tanda Panah"*
dengan tombol panah —-bandingkan `tutorial-tip-02` (layout body salah: subtipe
di body+6, string di body+11) yang **tidak** menampilkan tip apa pun. Selisih
40.827 piksel pada frame yang sama. Jadi subtipe `0x08` memang "tampilkan tip
dengan nama", dan layout yang benar adalah:

| Offset (body) | Isi |
|---|---|
| +0 | byte subtipe (`0x08`); bit `0x80` adalah flag lain |
| +1 | u16 (dipakai subtipe `0x00` untuk id objek) |
| +3 | u32 (dipakai subtipe `0x0d` = start point) |
| +5 | string ASCII + NUL (id tip) |

Helper `0x627206` membaca string dari **frame** (bukan body): frame punya header
6 byte, jadi offset frame `0x0b` = body `+5` ✓. Offset per subtipe (terbaca dari
nilai yang disimpan handler sebelum memanggil helper): `0x00`→9, `0x01`/`0x02`→
7, `0x03`→9, `0x04`→7, `0x07`/`0x08`→11, `0x09`→19, `0x0a`..`0x0c`→7, `0x0d`/
`0x0e`→13 (UTF-16), `0x0f`→9, `0x10`→11.

Tip yang tertunda selama cutscene (zona di-pause) dikirim begitu client melepas
pause lewat `C2S 0x01` ✓ — jendela tip akan tertutup cutscene, jadi menundanya
menggantikan perilaku server asli.

### 11.11 Tabel event zona terurai penuh + HP/kematian monster (20 Okt 2026)

`Event/Dungeon/Tutoral.evt` **bisa diurai penuh** — ini yang menutup peta
mekanisme tutorial. `tools/catalog-gen/evt_table.py` membacanya dan menulis
`data/catalog/tutorial-events.json` (**56 rekaman**).

Format rekaman (little endian, dibaca dari berkas):

| Offset | Isi |
|---|---|
| +0 | u8 `0x00` \| `0x01` (jenis rekaman) |
| +1 | u32 id |
| +5 | u32 id |
| +9 | u16 panjang nama (tanpa NUL) |
| +11 | nama + NUL, lalu daftar aksi (nama + NUL) |

Aksi dikelompokkan dari bentuk namanya: id tip (`TIP_Tutorial*`), handler skrip
zona (`On_Scene*` / `ON_SCENE*`), kunci objek (`Key_*`, plus varian
`On_Eff_*`/`Off_Eff_*` untuk hidup/mati), baris spawn (`NPC_*`, `MON_*`), item
(`cu_*`), teks (`@...@`), `event_GameStartPoint_Change`, dan nama trigger itu
sendiri (yang memanggil rekaman lain).

Peta yang dihasilkan (dipilih):

| Trigger | Aksi server |
|---|---|
| `TIP_CONRTOL2` | `TIP_Tutorial001` (tip pertama, sudah terbukti tampil di layar) |
| `TIP_JUMP` / `TIP_JUMP2` | `TIP_Tutorial002` / `TIP_Tutorial008` |
| `TIP_CONVERSATION` / `TIP_CONVERSATION2` | `TIP_Tutorial003` / `TIP_Tutorial023` |
| `TIP_SKIP` | `TIP_Tutorial019` |
| `MSG_M2_3` | `TIP_Tutorial014` |
| `ON_GOLEM` / `ON_BLOOD` | `TIP_Tutorial016` / `TIP_Tutorial017` |
| `CL_Tu_M1_Irise` (klik Iris) | spawn `NPC_Tu_Crystal_N_1` + `MON_Tu_Crystal_N_1`, handler **`On_Scene04`**, objek `Key_Eff_M1_Arrow1`, `Key_Eff_M1_Arrow9`, `Key_Dev_M1_TipBox5` |
| `CL_Tu_M1_Irise-1` | item `cu_HPPotion_Deluxe`, **`On_Scene03`** (Kasias masuk + cutscene `Z36_Event003`) |
| `Mon_M1_Kasias_Dead` | tanpa aksi sendiri → turun ke `Mon_M1_Kasias_Dead_1` (`Key_Eff_M1_Arrow1`, `TIP_CONVERSATION2`) |
| `Mon_Crystal1_Dead` … `Mon_Crystal4_Dead` | `Key_Dev_M*_ColBox1`, `Key_Dev_M*_Gate`, handler **`On_Scene05` … `On_Scene05_4`**, panah + `Key_Dev_M*_HUGEBox1` |
| `Mon_M1_BloodKnight_Dead` | **`ON_SCENE08`**, `Key_Dev_M1_ColBox4`, `Key_Eff_M1_Portal`, `TIP_Tutorial021` |
| `WarpTown` | `event_GameStartPoint_Change` → **`Chico_Beach03`** ✓ (saudara KR `WarpTown_01` → `T_Chico` tidak dipakai) |

**HP & event kematian monster** ada di `data/heva_npc.xtb` (tabel yang juga
dikirim client, jadi client bisa menggambar bar HP sendiri):

| Kolom | Isi | Contoh baris 448 `MON_Tu_Kasias_N_N` |
|---|---|---|
| 4 | jenis (0..2 = monster, 101+ = NPC) | 0 |
| 6 | level | 58 |
| 10 | **HP** | **8834** |
| 35 | **event saat mati** | **`Mon_M1_Kasias_Dead`** |
| 42 | file percakapan | `conversation\Tu_Irise.cvt` (baris 2004 `NPC_Tu_Irise_N_N`) |
| 45 | event saat NPC diklik | `CL_Tu_M1_Irise` (baris 2004) |

`tools/catalog-gen/npc_stats.ts` menulis `data/catalog/npc-stats.json` (2785 baris
penting).

**Frame client yang dipakai (dibuktikan run lab):**

| Frame | Isi | Bukti |
|---|---|---|
| C2S `0x52` | **serang**: id target di **body+1** | run `interactive-20261020-052242` menyerang entitas 2000 = `Key_Mon_M1_Kasias1` |
| C2S `0x53` | **bicara**: id NPC di **body+1** | run `tutorial-iris-talk-02`: body `ffd307` → 2003 = `Key_Npc_M1_IRISE` |

Client menampilkan prompt "Berbicara kepada Iris / Tekan tombol SPASI depended
Iris untuk berbicara" → **percakapan dibuka client sendiri** dari tabelnya
(`conversation\Tu_Irise.cvt`), jadi sisi server cukup menjawab event klik.

**Gambar tip menjawab tombol kontrol** (arsip client
`localize/indonesia/tips/tutorialtips_001..019.dds` + `key_icon/*.dds`): gambar
tip `tutorialtips_004.dds` (tip `TIP_Tutorial004` = `TIP_ATTACK`) berbunyi
"Hancurkan semua Statue of Despair — **[X]** Tekan tombol X untuk menyerang".
Jadi tombol serangan = **X** (label UI "Attak" dari
`localize/indonesia/key_icon/attack.dds`), lompat = `C`, dan `Escape`
membatalkan cutscene.

**Bukti runtime dialog Iris** (run `qeon/artifacts/tutorial-iris-talk-02`):
`C2S 0x53` (entitas 2003) → `tutorial_talk` (`Key_Npc_M1_IRISE`, row 2004,
event `CL_Tu_M1_Irise`) → `tutorial_event` delivers
`spawn:NPC_Tu_Crystal_N_1`, `handler:On_Scene04`, `object on:Key_Eff_M1_Arrow1`,
`object on:Key_Eff_M1_Arrow9`, `object on:Key_Dev_M1_TipBox5` → skrip client
`Z36_Event004` + pause. Screenshot akhir menampilkan frame target "Iris" dan
teks percakapan "Closed Space Marble" (isi `conversation/Tu_Irise.cvt`) dengan
marble (kristal) terlihat di peta ✓. Sisi server人民检察院 HP:-frame heavyweight "C2S `0x4c`" (builder
client `0x4ee04f`, opcode di `body+2`, panjang frame 0x0f) hanya membawa **1 byte
state + posisi pemain sendiri** — tanpa id target — jadi server yang
memilih monster yang terkena (berdasar jarak) lalu mengurangi HP. Death event
ikut ke tabel event di atas, sehingga milestone Kasias/marble (scene
`Z36_Event003`, `Z36_Event005`..`Z36_Event005_4`, `Z36_Event008`) sekarang bisa
dijalankan lab.

### 11.12 Ground truth live: satu siklus tutorial penuh (capture 20 Okt 2026, 06:14)

Rekaman `captures/sesi-referensi.pcap` (server **singapore-1**,
`127.0.0.1:50000`; `indonesia-1:50000` sedang tertutup) berisi satu sesi
penuh: karakter baru → tutorial → teleport. Distilasinya
(`captures/sesi-referensi.md`) memberi urutan mekanisme
server yang sesungguhnya:

| t | frame | isi |
|---:|---|---|
| 0.296 | S2C `0x15` | entri zona **map 36** (tutorial), arrival (8062, 1289, 4789) — titik spawn yang sama dengan lab |
| 3.091 | S2C `0x6c` + `0x22` | skrip **`Z36_Event001`** + pause mode 4 |
| 4.637 | C2S `0x01` → S2C `0x22` mode 0 | client selesai cutscene → `On_EventEnd` → `SetPause(0)` ✓ |
| 7.146 | S2C `0x33`/0x08 | tip **`TIP_Tutorial001`** (tip pertama) |
| 10.174 | S2C `0x6c` | `Z36_Event002` |
| 44.824 | C2S **`0x53`** entitas **4000** | bicara dengan **Iris** (entitas 4000 = baris 2004 ✓) |
| 44.825 | S2C `0x6c` | `Z36_Event003` (Kasias/provokasi) |
| 76.719 | S2C `0x6c` | `Z36_Event004` (barrier, setelah percakapan) |
| 80.687 → 275.828 | S2C `0x6c` | `Z36_Event005`, `Z36_Event006`, `Z36_Event005_2`, `Z36_Event005_3`, `Z36_Inform005`, `Z36_Inform006`, `Z36_Event005_4`, `Z36_Event007`, `Z36_Event008` |
| 378.791 | C2S `0x01` → S2C `0x22` mode 0 | castscene terakhir selesai, zona jalan lagi |
| 378.997 | S2C `0x15` | **entri zona map 4** (Chico_Beach03), arrival **(7467, 25944, 1740)** = marker `Chico_Beach03_S`, tepat di samping `NPC_HA_KAI_N_BEACH` → **"Kai Bird's Nest"** |

Total **22 tip** (TIP_Tutorial001, 003, 004, 005, 006, 007, 018, 013, 023,
012, 021, 008, 011, 010, 016, …) dan **13 skrip client** — cocok dengan rantai
`.gm`/`.evt` yang sudah terurai.

Tiga koreksi penting terhadap model lab:

1. **Akhir tutorial di server rekaman = entry zona langsung**, bukan
   `0x33`/0x0d (tidak ada frame start-point sama sekali). Jadi jalan
   `WarpTown` di lab boleh tetap memakai `0x33`/0x0d, tapi ground truth-nya
   adalah `C2S 0x01` → `S2C 0x22` (pause 0) → `S2C 0x15` (map 4) ✓.
2. **Ruang id live**: entitas mulai dari **4000** (Iris = 4000, Kasias 4035+,
   baris 448), device dari **~584**; setelah teleport ke kota entitas mulai
   lagi dari **2100**. Lab memakai 2000+/101+ → jangan disamakan.
3. **`0x6a` di server rekaman selalu membawa `0x0020`** (= id karakter, sama
   seperti yang muncul di `0x23`/`0x4e`/`0x63`/`0x66`/`0x68`), **bukan** id
   objek seperti yang diasumsikan model lab. Jadi "SetObjectActivate =
   `0x6a` + id objek" perlu ditinjau ulang; kandidat `0x68` (44 frame, body
   `0x0020`) dan `0x66` (59 frame, body diawali id entitas) lebih mungkin
   memegang arti yang sebenarnya.

### 11.13 Pasangan on/off `SetObjectActivate` (20 Okt 2026)

Blocker lama "opcode mematikan objek belum diketahui" **selesai**: `0x68`
adalah pasangan `0x6a`. Keduanya membaca **id objek u16 di body+0**, mencari
objeknya di world manager (`0x41db53` untuk `0x6a`, `0x4120a0` untuk `0x68`)
lalu memanggil aktivasi objek yang sama dengan arah berlawanan:

| opcode | handler | panggilan | efek pada objek |
|---|---|---|---|
| `0x6a` | `0x4dae42` | `0x481412(obj, 1)` | `and dword [obj+0x1b0], 0xffcfffff` → flag render `0x300000` **dibersihkan** (objek tampil) |
| `0x68` | `0x4dae26` | `0x48125c(obj)` | `or dword [obj+0x1b0], 0x300000` → flag render `0x300000` **disetel** (objek tidak tampil) |
| `0x67` | `0x4e2c48` | `0x481412(obj, ![obj+0x21e] == 0)` | membalik keadaan menurut flag tersimpan di objek |

Dibuktikan dari capture live `captures/sesi-referensi.txt`: `0x68`
muncul 44 kali dan tidak hanya membawa id pemain (32) tetapi juga id entitas
tutorial yang memang menghilang — kristal `4042` (t=62,6), `4044` (t=65,3),
`4012` (t=181,1 & 187,0), `4048` (t=258,6..273,5, lima kali) — sementara `0x6a`
hanya membawa id pemain. Jadi server asli memakai pasangan ini untuk
menyembunyikan monster/objek yang mati maupun menyembunyikan pemain saat
adegan, dan lab sekarang mengirimkan arah "off"-nya:

- `server/hevalab/common/world_packets.cjs`: `buildObjectActivate({objectId, state})` →
  `proto 0x6a` bila `state` benar, `0x68` bila nol (`state` dari request
  `object-activate`).
- `server/hevalab/interactive_server.py`: `_activate(key, state=1)`; seluruh aksi
  `SetObjectActivate(hZone, key, 0)` dari `.gm` — termasuk kotak yang
  menonaktifkan dirinya sendiri (`EF_Scene02`, `EF_Scene07`, `EF_TIP_CONTROL`)
  — kini terkirim dan **tidak lagi tercatat `pending`**.

### 11.14 Bentuk opcode lain dari capture live (terverifikasi disasm)

Sekali jalan, capture yang sama menjawab beberapa opcode yang belum terpetakan:

| opcode | temuan |
|---|---|
| S2C `0x42` | **hanya spawn**. Handler `0x4ddda4` mencari id (`0x4120a0`); bila objeknya sudah ada ia melompat ke `0x4de0bc` = `call 0x667b74; ret` (log, tanpa perubahan). Jadi mengirim ulang `0x42` untuk id yang sudah hidup **tidak** memperbarui apa pun — jalur "respawn untuk memperbarui HP" tertutup |
| S2C `0x45` | daftar id entitas (body = N × u16, 2 byte per id; `eax=(len-6)/2`). Untuk tiap id: cari objek, lalu bila tipenya 6/7 panggil `[obj+0x60]` dan `0x46eeae` — operasi massal atas sekumpulan objek |
| S2C `0x4c` | **aksi/animasi entitas**: cari id di body+0, lalu `[obj+0x3d0] = body[2] & 0x3f` dan `body[2..4] >> 6` sebagai float ke transform objek — bukan HP |
| S2C `0x47` | gerak/arah entitas: id di body+0, posisi terkemas di body+2 (packing berbeda: `shl 4` + `shld 0x11` + `sar 0xd/0xf`), u16 di body+0x10 diteruskan ke objek |
| S2C `0x4e` | **efek pada entitas** (`0x47f0a1` add effect) — bukan laporan posisi (laporan posisi itu arah C2S) |
| S2C `0x56` | 104× body 6 byte `[id u16][u16 naik][65000]` = sinkronisasi status pemain (id 32) |
| S2C `0x3d` | 140× body 13 byte: id di body+0, lalu `byte@10` + `u16@11`; handler `0x4da965` meneruskan keduanya ke `0x486015(obj, byte, u16)` bila objeknya bertipe 3. Nilainya `(3,0)` 113×, `(1,0)` 20× → penyetel **status objek/box**, bukan HP |
| `0x62`/`0x63`/`0x66` | kluster "[id peristiwa ~2331/2334/3135][id karakter 32][id entitas]" pada milidetik yang sama dengan `0x68`; **terurai 22 Okt (catatan riset milestone 22 Okt)**: S2C `0x66` = hit skill `[u16 korban][u16 penyerang][u16 id skill][u8 index hit][u16 damage][u16 0]` (mis. `c70f 2400 1e09 03 2407 0000` = 2334 memukul 4039 oleh 36, damage 1828; saat kena serangan urutan `2400 ca0f 3f0c 00 a500 0000`), handler `0x4dcc7f` memvalidasi `body+4` sebagai id AListSkill 4× (`IsValidSkill` 0x439c5b). S2C `0x62` impact live = `[u16 id skill][u16 penyerang][u8 flag]` (`1e09 2400 00`); `0x63` masih terbuka. **AoE (22 Okt lanjutan)**: 2334 menyapu area (`적용범위` 350) — satu cast bisa berisi korban berbeda per tick (live 21 Okt: cast t=108.65 korban 4044 tick1, 4043 tick2; cast t=39.75 korban 4039 lalu 4040), **satu frame `0x66` per korban per tick**, tidak pernah dua korban dalam satu frame; monster tersapu tanpa damage kena knockback `0x47` saja (20 Okt: `0x47 c90f`@56.711) |
| S2C `0x67` | settle swing (body `[u16 aktor]`, handler `0x4e2c48`): `0x481412(entity, `[esi+0x21e]`==0)` lalu cek tipe skill row+0x40 — tipe 7/9–12/14 → reset aksi `0x46700a`(8/9); **tipe 4 (2334) → `0x4e2d15` → cek `0x41db22(id[0x78c338]+0xc84)` (tipe 6) → `0x47ecbe(e,0)`** — tidak reset aksi. Di `0x481412` jalur tipe-4-bukan-khusus hanya meng-clear **satu bit lock** (`0xffdfffff`) + efek `0x2719` — karena itu settle sendiri tidak menghentikan whirl 2334 (lihat §11.x cast-end, generasi 2026-10-22) |
| S2C `0x6a` | **dua fungsi, satu handler** (`0x4dae42` → `0x481412(entity, 1)`): (§11.10) SetObjectActivate — tampilkan objek; dan **cast-end**: live menutup **semua 9 cast windspin** dengan `0x6a 2000` ~2,5–2,9 s setelah impact (delta 2,873/2,585/2,596/2,523/2,772/2,920/2,534/2,928/2,948 s — cocok `발동후 유지 시간` 2500 ms row 2334), termasuk cast kosong yang juga dapat `0x67`. Arg 1 = jalur clear lock penuh `0xffcfffff` yang benar-benar menutup swing |

**HP monster: frame HP tidak ada — pool HP dibawa frame spawn `0x42` dan
dikurangi client dari frame `0x66`.** (Tuntas 22 Okt lanjutan 2.) Tidak ada
respawn `0x42` dengan HP lebih rendah di capture mana pun, `0x5c` = sink MP
pemain (stat 0x17, nilai hanya berayun ±40), `0x52`+`0x6d` = progres misi
tutorial, `0x5a` = notice EXP — jadi client menyimpan **current/max HP dari
body spawn itu sendiri**, lalu menguranginya sendiri per frame `0x66`. Layout
wire (byte-exact, statue row 448 vs priest row 2004):
`u16 id | pos 8B | u16 0 | u16 220 | u8 0 | u32 cur hp @0x0f | u32 max hp
@0x13 | u8 level @0x17 | i32 (−2 monster / 0 NPC) @0x18 | zeros×13 | pos
copy @0x29 | row `heva_npc` u16 @0x31`. Row **non-monster live membawa
konstanta `100000/100000`** (kolom heva_npc 759019 tetap di tabel); row
monster membawa HP row. Pergeseran/penulisan HP salah (u16 satu byte
belakangan, efeknya pool terbaca ×256) membuat bar tampak tidak pernah
turun — perbaikan + byte-identity test: milestone 22 Okt lanjutan 2,
`world_packets.cjs::buildEntitySpawn`.

### 11.15 Sisi client: tabel NPC, pabrik objek, dan apa yang **bukan** HP (20 Okt 2026)

Pengejaran frame HP lewat dump image memberi peta berikut (semua alamat = VA
dump primary, base 0x400000):

| Temuan | Bukti |
|---|---|
| Manajer tabel NPC = global **`0x78c33c`**; larik barisnya di **`[+0x14]`** | pabrik objek `0x4fd426` memakai `[edi+0x14]` dengan `edi = [0x78c33c]` |
| **Ukuran satu baris NPC = `0xc8` (200 byte)**, indeks baris di-`imul 0xc8` | `0x4fd47b`, `0x4fd539`, `0x4fd54a`, dan 60+ situs lain (`pattern 69 ?? c8 00 00 00`, 65 match) |
| Loader tabel = **`0x4fc3e0`** dipanggil dengan `ecx=[0x78c33c]` + 3 string (`0x6d62d8`, `0x6d62ec`, `0x6d6300` = `data/heva_NPC.xTB`) | `0x4101b5` |
| Berkas `heva_npc.xtb` punya **48 kolom**: c10 `HP` (type 3), c11 `MP`, c6 `레벨`, c26 `걷기 속도`, c47 `색상변경`; file yang dikirim client memang memuat HP → client tahu HP maksimum sendiri | `xtb-inspect.ts extracted/core/data/heva_npc.xtb` |
| Pabrik objek = **`0x4fd426`** (switch tipe 1–4 / 5–6 / 7, dari byte `[ebp+0x10]`), konstruktor per tipe `0x494f80` (≤6) & `0x492a57` (7), base `0x494c89`; vtable entitas dipasang di `[obj]`, `[obj+0x44]`, `[obj+0x1a8]`, `[obj+0x260]`, `[obj+0x4b0]` | `0x4fd426`–`0x494f80` |
| **`obj+0x270`/`+0x274` = pasangan FLAG, bukan HP**: semua pembacanya menggabungkan kedua dword dengan mask (`&3`/`&0xcc`, `&0xf`/`&0xcc`, `&0x40000`/`&0x14000600`) | pembaca `0x480d08`, `0x484d4c`, `0x490491`, `0x4924da` |
| Karena itu **`0x4f` bukan HP**: handler `0x4db2f6` menulis flag pair itu dari `body[2:6]`/`body[6:10]` **dan** memanggil `0x4827ee(obj, id_skill di body[10:12], teks di body+0x12, …)` yang memvalidasi id itu di tabel skill (baris 216 byte, `[0x770acc]`) lalu memutar animasinya | `0x4db35e`–`0x4db3a6`, `0x4827ee` |
| Spawn `0x42` mengirim **0/0** di pasangan itu (= "jangan ubah"), bukan 100000: dua `100000` di body ada di offset 15–18 dan 19–22 (bukan `0x1c`/`0x20` yang dibaca handler) | `0x4ddee1`/`0x4ddedc` push `[esi+0x22]`/`[esi+0x26]` = body[28:32]/[32:36] = nol di capture |

**Konsekuensi untuk restorasi:** statistik monster (termasuk HP maksimum)
memang datang dari tabel client (`heva_npc`), bukan dari frame spawn — jadi
frame HP yang dicari hanya perlu membawa **HP saat ini**.

**Sumber nama untuk RE berikutnya:** assert client memakai string **wide**
(UTF-16LE) dan memuat path sumber asli — mis. `0x6e2bd0`
`wCharNum < m_iNpcCount`, `0x6e2c00`
`d:\work\heva_src\client\src\../../common_all/AListCreature.h`, dan
`0x6fb14c` `..\common_all\AListStatus.cpp`. Jadi `image_query.py strings
--wide --match <pola>` bisa dipakai menamai fungsi/kelas pemilik assert
(`AListCreature.h` = kelas daftar baris NPC, `AListStatus.cpp` = sistem
status) sebelum menebak semantik field.

**Langkah RE berikutnya (belum selesai):** layout baris di memori **bukan**
urutan kolom berkas — c4 `구분` (kind) dibaca sebagai u16 di **row+0x96**
(`0x49144e`, dibandingkan 0x66/0x67/0x6b/0x7e), c26 `걷기 속도` di
**row+0x70**, c47 `색상변경` sebagai byte di **row+0xc4**. Pemetaan kolom →
offset ada di deskriptor tabel yang dipakai loader `0x4fc3e0` (tiga string di
`0x6d62d8`/`0x6d62ec`/`0x6d6300`).

> **Dikoreksi §11.16:** frame S2C yang "menulis HP" itu **tidak ada**. Client
> memegang HP sendiri dan menguranginya dari damage `0x4e`; capture 20 Okt
> membuktikan total damage tiap monster = HP tabelnya, dengan hit terakhir
> dipotong + flag kill. Pencarian offset HP di memori tidak lagi diperlukan
> untuk membuat bar bergerak.

### 11.16 HP monster: server **tidak pernah** mengirim HP — client menghitung dari damage `0x4e` (20 Okt 2026)

Capture `captures/sesi-referensi` (137 s, karakter lv70, bertarung
di lantai tiga: 3× *Statue of Despair*, Kasias, kristal) menjawab pertanyaan
"frame HP monster yang mana". **Tidak ada frame HP.** Yang ada frame damage,
dan totalnya jatuh tepat di HP tabel client.

| target (live) | damage tiap hit | total | flag hit terakhir |
|---|---|---|---|
| 4038 | 879, 870, **79** | **1828** | `1` |
| 4039 | 873, 866, **89** | **1828** | `1` |
| 4040 | 879, 869, **80** | **1828** | `1` |
| 4041 | 849, 836, 850, 856 | 3391 (belum mati) | `0` |
| 4042–4044 | 11× ~790 + **98** | **8834** | `1` |
| 4045 | **57** | 57 | `1` |

Angka 1828 = `MON_Tu_Pot_N_Desperate1/2/3` (baris 457–459, lv60) dan 8834 =
`MON_Tu_Kasias_N_N` (baris 448, lv58) — persis seperti di layar
("Statue of Despair", "Kasias Lv58"). Kristal = `MON_Tu_Crystal_N_*` (57 HP).
**Hit terakhir selalu dipotong ke sisa HP** (879+870+79 = 1828), bukan
overshoot — itu sebabnya bar berhenti tepat di nol.

**Bentuk frame `0x4e` (S2C), 8 byte body:**

```
body[0:2] attacker id   body[2:4] target id
body[4]   flag byte     body[5:7] damage u16     body[7] 0
```

Bukti handler `0x4dcbd0` (thunk `0x4d1cf5`): `word[esi+6]` = attacker,
`word[esi+8]` = target, `dword[esi+0xa]` dibaca utuh lalu `sar eax,8` =
damage (`0x47f0a1`), `test byte[edi],1` = jalur kill, `test byte[eax],8` =
lompati reaksi hit kalau bit 3. Flag yang terlihat di capture: `0` hit biasa,
`1` killing blow, `2` critical (damage lebih besar: 53/94 vs 32/59).
Sisa body (mulai `body+8`) adalah daftar efek 0x26 byte yang di capture ini
selalu kosong.

**Frame yang bukan HP:** `0x56` (12 byte, `2100 e8fd e8fd`) konstan
`65000/65000` dan muncul ~1,8 s setelah monster menyerang — bukan HP. Nilai
max HP pemain (9869) hanya muncul di `0x15`/`0x23` saat masuk zona dan tidak
pernah dikirim ulang. Jadi **client memegang HP kedua pihak** dan mengurangi
sendiri dari `0x4e` — untuk pemain maupun monster.

**Swing = C2S `0x4d`, bukan `0x4c`:**

```
[u8 combo][8 byte packed position][u16 attack id = 0x0083][u16 target id]
```

Capture berisi **50** frame `0x4d` dan tepat **50** damage player→monster,
masing-masing dijawab `0x4e` ~6 ms kemudian (mis. `0x4d` t=13.422 → `0x4e`
t=13.428). `0x4c` hanya 3 frame di dua capture dan **tanpa target** (body 9
byte: `[u8][pos 8]`), jadi itu swing tanpa target/legacy. Lab dulu hanya
mendengar `0x4c`; sekarang keduanya ditangani (`0x4d` memakai target eksplisit,
`0x4c` jatuh ke proximity).

**Bundle setelah killing blow** (t=15.644, kill 4038):
`0x4e`(flag 1) → `0x3d` → `0x52` → `0x33` tip `TIP_Tutorial005` → `0x44`
(ground item 2501) → `0x5a` → `0x6d`.

**Implementasi lab:** `world_packets.cjs` `buildDamage({attackerId, targetId,
flags, damage})` (opcode `0x4e`, `DAMAGE_FLAG_KILL`/`DAMAGE_FLAG_CRITICAL`);
`interactive_server.py` `_hit()` mengirimnya dengan damage dipotong ke sisa HP
dan flag kill, lalu `_counter()` mengirim satu balasan 8 damage ke pemain pada
hit pertama tiap monster (karakter lab 80 HP; live 32–59 vs 9869 HP) supaya
bar pemain juga bergerak. Semua frame tercatat di trigger log
(`tutorial:damage:<attacker>-><target>`).

**Reward kill = S2C `0x5a` berisi total EXP baru.** Handler `0x4da334`
(cabang `body+4 == 0`) memanggil `0x4906da`, yang menyimpan nilai itu di
`[character+0x5760]` lalu menghitung delta untuk pesan "EXP n". Capture
memuat 575, 1150, 1725 untuk tiga *Statue of Despair* yang identik — jadi
angkanya **total berjalan**, bukan delta. EXP mentah per monster ada di
`heva_npc` kolom 7 (statue 3199, Kasias 2966, kristal 2285); server retail
tampak mengalikannya dengan penalti beda level (575/3199 ≈ 0,18 untuk lv70
vs lv60), yang belum ditiru lab.

**Bukti runtime kill + reward** (`qeon/artifacts/tutorial-kill-reward-02`,
178 dtk, anomali kosong): tiga ayunan 2945 + 2945 + **2944** (dipotong,
`killing: true`) menghabiskan 8834 HP Kasias; `tutorial_reward` mengirim
EXP 2966; rantai death event berjalan (`Mon_M1_Kasias_Dead` →
`Mon_M1_Kasias_Dead_1` → `object on:Key_Eff_M1_Arrow1` + `TIP_CONVERSATION2`
→ `tip:TIP_Tutorial023`), semuanya `pending: []`.


**Bangkai mob (catatan pengguna, 20 Okt 2026).** Di client lab, mob yang mati
**langsung hilang** tanpa menyisakan bangkai — pengguna memastikan ini saat
bermain manual (`qeon/artifacts/interactive-20261020-111238`, tiga kill
Statue of Despair). Film otomatis `qeon/artifacts/tutorial-kill-film-02`
menunjukkan entitas Kasias masih tergambar 0,8 dtk dan 2,9 dtk setelah kill
lalu hilang sebelum 7,4 dtk, jadi durasi bisa berbeda per creature; yang
dicatat sebagai perilaku acuan adalah pengamatan pengguna: statue hilang
seketika. Protokol live tidak mengirim frame despawn khusus pada kill —
bundle-nya hanya `0x4e`(kill), `0x3d`, `0x52`, `0x33`, `0x44`, `0x5a`,
`0x6d` — jadi penghilangan bangkai memang keputusan client. Tidak diubah di
lab; kalau nanti perlu animasi mati, kandidat frame yang belum ditiru adalah
`0x3d`/`0x52`/`0x44`/`0x6d` di bundle itu.

### 11.17 Warp akhir tutorial lewat portal: rantai penuh + bukti client (20 Okt 2026)

Portal akhir bukan `Key_Eff_M3_Warp` (itu objek visual di lantai 3), melainkan
**`Key_Dev_M1_Portal`** — kotak `BBox_500*500*500` di `(x=8010, z=6268,
lantai y=5497)`, jadi bentang z 6018..6518. Kotak ini **tidak** ada di daftar
`initOff`, jadi aktif sejak zona dimuat.

Rantainya: laporan posisi client masuk kotak → `EF_WARP` →
`DoUserEventTrigger(WarpTown)` → tabel event zona
(`data/catalog/tutorial-events.json`) → `event_GameStartPoint_Change` dengan
zona **`Chico_Beach03`** (baris zona 4) → lab mengirim bundle entry penuh
(322 frame, 28.844 B). `Chico_Beach03` adalah map yang sama dengan tujuan
SKIP (`tp_Chico_Beach03`), jadi kedua jalur konsisten; `tp_T_Chico` (KR)
tetap tidak dipakai.

**Regresi server-side.** Tes
`test_a_walk_through_every_box_reaches_the_end_warp`
(`tests/test_tutorial_triggers.py`) mengunjungi **setiap** kotak yang
punya binding di katalog, berurutan: ≥15 trigger menyala, tidak ada satu pun
aksi `pending`, tepat **satu** warp dan **satu** permintaan entry
`Chico_Beach03`. Ini pengaman bahwa seluruh rantai zona (tip, scene, objek,
portal) tetap tersambung walau satu handler diubah.

**Bukti client.** Run `qeon/artifacts/tutorial-portal-spawn-01` (178 dtk,
fixture `world-tutorial-inportal.json`, spawn di dalam kotak portal):
`tutorial_warp` di **t=46,372** (`Key_Dev_M1_Portal` → `WarpTown` →
`Chico_Beach03`, map_id 4, 322 frame / 28.844 B), `tutorial_trigger`
`pending: []`, anomali kosong. Screenshot `screen-action-24-before.png`
menampilkan map tujuan: minimap "**Kai Bird's Nest**", NPC "Teleporter Kai",
HUD karakter baru (HP 407/450). Jadi warp terakhir tutorial sudah terbukti
**sampai client benar-benar pindah map**, bukan hanya di log server.

Catatan gerak: klik di layar atas membuat karakter bergerak ke **barat-daya**
(arah kamera miring), bukan ke utara. Run `tutorial-portal-walk-02` berjalan
dari `(8010, 5900)` ke `(7698, 5656)` sehingga tidak menyentuh kotak portal;
karena itu bukti deterministik memakai spawn di dalam kotak. Kalau nanti perlu
demo "berjalan masuk portal", arah klik harus dibalik (klik layar bawah).

### 11.18 Setelah tutorial: zona tujuan bisa dilawan (20 Okt 2026)

Driver tutorial hanya aktif di map 36, jadi sampai sekarang karakter yang
mendarat di `Chico_Beach03` bisa berjalan tetapi **tidak bisa memukul apa
pun**: ayunan client tidak pernah dijawab, tidak ada damage, tidak ada EXP.
Itu celah terbesar setelah warp akhir.

**Yang ditambahkan.** `ZoneCombat` (`server/hevalab/interactive_server.py`)
menjawab ayunan di zona mana pun yang punya spawn catalog di
`data/catalog/scenes.json`:

- Katalog `[REGEN Point]` zona itu dipetakan ke **id dunia yang sama** dengan
  yang dikirim encoder: `2100 + seq` (bukan `2000 + seq` milik daftar NPC
  tutorial), dan posisinya memakai rumus spiral sudut-emas yang sama dengan
  `world_packets.cjs`, sehingga id yang dijawab benar-benar creature yang
  digambar client.
- Hanya baris yang ditandai `monster` di `npc-stats.json` yang bisa kena;
  gather node dan NPC tidak.
- Damage tetap memakai pacing lab (sepertiga HP maksimum), hit terakhir
  dipotong sisa HP dan diberi flag kill, lalu kill dibayar **S2C `0x5a`
  berisi total EXP baru** (bukan delta).
- `open_zone_combat()` mengaktifkannya untuk map apa pun yang punya spawn
  catalog **kecuali 36** (tutorial tetap milik driver sendiri), dan dipanggil
  dari server interaktif maupun `boot_probe.py`.

**Bukti client.** Run `qeon/artifacts/beach-combat-04` (178 dtk, fixture
`world-beach-combat.json` = spawn di dekat pool ECHINOID):

| waktu | kejadian |
|---|---|
| 48,6 / 50,8 / 57,5 | ECHINOID#0 kena 27 + 27 + 27 (kill), HP tabel 81 |
| 57,5 | reward EXP 41, total 41 |
| 72,9 / 81,7 / 110,4 | ECHINOID#2 mati dengan pola yang sama |
| 110,4 | reward EXP 41, total 82 |

Screenshot `screen-action-30-before.png` (0,7 dtk setelah kill) menampilkan
teks **"Experience 41 Mendapatkan"**, bar EXP terisi **41/300**, dan plat
target "Lv0 Red Sea Urchin" dengan bar HP. Run `beach-combat-03` menyimpan
tangga HP 81 → 54 → 27 pada plat yang sama. Setelah kedua creature terdekat
mati, ayunan berikutnya tercatat `no creature in reach` — benar, karena tidak
ada lagi target dalam 400 unit.

**Serangan balik (20 Okt 2026).** Creature menjawab hit pertamanya dengan
satu S2C `0x4e` ber-arah monster → karakter (`attacker = 2100+seq`,
`target = 1`), 24 damage, sekali per creature, dengan lantai HP yang sama
seperti tutorial (`TUTORIAL_COUNTER_FLOOR`). Bukti run
`qeon/artifacts/beach-combat-05`: counter pada t=49,235 dan 66,874; tangkapan
layar memperlihatkan HP pemain turun **407/450 → 383/450**. Angka 24 adalah
pilihan pacing lab (live: 32–59 pada karakter 9869 HP); client tetap pemilik
nilai HP sebenarnya.

**Batas yang masih ada.** Di luar tutorial belum ada lapisan quest, jadi
`deathEvent` monster (kolom 35) tidak dijalankan; loot `0x52/0x0f` dan drop
`0x44` belum ditiru; skill belum dipetakan (tidak ada frame skill di dua
capture live — pemain hanya memakai serangan dasar).

### 11.19 Karakter lab kini karakter live: Lv70 job 122 (20 Okt 2026)

**Default (20 Okt, lanjutan).** Setelah pengguna masih melihat Lv1 pada run
`interactive-20261020-135132`, penyebabnya adalah fixture bawaan
(`data/fixtures/world-tutorial-npc.json` untuk `--start tutorial`,
`world-pirke-npc.json` untuk `--start pirke`) yang masih dibuat sebelum
perubahan. Builder sekarang **memakai `data/catalog/char-info-template.json`
sebagai default** (opsi `--no-char-stats` untuk run kontrol), dan kedua fixture
itu sudah diregenerasi: body spawnnya kini level 70, job 122, HP 9869, MP
2677 — hanya frame entri yang berubah (diff 9 baris). Bukti client run
`qeon/artifacts/tutorial-character-01` (map tutorial 36): HUD "**Lv70
teste**", EXP bar Lv70 "0/360.800.000", tip tutorial tetap berjalan.
Hotbar tetap kosong sampai paket skill dari bundel masuk live dipetakan.

Sampai hari ini lab **mengarang** karakternya: `buildSpawn` menulis level 1,
job 1, 80 HP, 60 MP dan daftar skill kosong. Capture Qeon pengguna
(`captures/sesi-referensi`, S2C `0x15` t=0,322) menunjukkan
karakter baru tutorial yang sebenarnya:

| field | offset body | nilai live |
|---|---|---|
| HP | +13 | 9869 |
| MP | +17 | 2677 |
| level | +21 | **70** |
| job | +23 | **122** (warrior) |
| map | +38 | 36 |

Akibat salah asumsi itu: skill window menampilkan "Skill Point 0", hotbar
kosong, dan EXP bar Lv1 (0/300) padahal live 0/360.800.000.

**Tooling baru.** `tools/catalog-gen/char_template.py` mengekstrak body `0x15` live
ke `data/catalog/char-info-template.json` (nama karakter dihapus sebelum
ditulis; offset nama dicatat, sha256 body disimpan). Builder menerima:

- `--char-stats <template>` — **aman, dipakai**: hanya nilai level/job/HP/MP
  yang disalin ke body lab sendiri.
- `--char-template <template>` — mengkloning body live utuh. **Jangan
  dipakai dulu**: run `beach-skill-02` membuat `HevaID.exe` crash saat
  loading (body live membawa record 0x17141 yang kemungkinan dirujuk sebagai
  item/equipment yang tidak ada di tas fixture).

Frame S2C `0x23` (ready) sekarang membawa HP/MP yang sama dengan spawn;
sebelumnya 80/60 sehingga bar client tidak sinkron dengan karakternya.

**Hasil di client.** Run `qeon/artifacts/beach-skill-03` dan `beach-skill-05`
(fixture `world-beach-live-stats.json`): HUD menampilkan "**Lv70 teste**",
bar HP/MP besar (9869/2677), EXP bar Lv70 "0/360.800.000", dan tombol **K**
membuka jendela **Job Skill** berisi pohon skill warrior. Hotbar tetap kosong
dan "Skill Point 0".

**Kesimpulan penting.** Client **tidak** menurunkan skill dari level: server
live mengirim paket terpisah di bundel masuk dunia. Yang belum ditiru lab,
berurutan pada t=1,21–1,29: S2C `0x51` ×6 (blok 34–3310 B; salah satunya
memuat record 0x17141/0x3e8 yang sama dengan body `0x15`), `0x01` subtype
`0xe0` sepanjang 3342 B (pola byte tampak seperti bitmask), `0x18` ×3
(`01 7c/7d/7e 00 00 00 00 00`), `0x21` (1050 B), `0x56` ×1. Langkah
berikutnya: petakan paket-paket itu — atau putar ulang bundel masuk dunia
dari capture — supaya skill point/daftar skill terisi.


### 11.20 Bundel masuk dunia live: pohon skill akhirnya terisi (20 Okt 2026)

Lab hanya pernah mengirim `0x15`, `0x16`, `0x23` dan `0x01` cash. Server rekaman
mengirim blok status lagi setelah spawn, dan di situlah data skill berada.
`tools/catalog-gen/char_template.py --bundle-out` sekarang mengekstrak frame S2C
pertama (t <= 2,5 dtk) ke `data/catalog/live-entry-frames.json`: 15 frame —
`0x51` x7, `0x18` x3, `0x01` subtype `0xe3` dan `0xe0`, `0x21` (1044 B),
`0x56`, `0x87`.

**`0x01` subtype `0xe0` adalah tabel skill.** Layout:
`[e0][bitmap_len u16][bitmap][count u16][count x u32]`. Handler `0x4ebd95`
(0x4ecc37) menyalin bitmap ke manager `0x7a7b60 + job*0x34`, lalu memanggil
`0x4d9383(index, value)` untuk setiap bit menyala. `0x4d9383` hanya punya dua
callsite, keduanya di handler ini — jadi tidak ada paket lain yang menetapkan
skill. Bandingkan: `0x18` adalah quest (tabel stride 0x7c, bitmap
`char+0x4969`), bukan skill.

**Format fixture.** Frame live yang tidak bisa di-encode ulang oleh encoder lab
disimpan di `step.replayed_hex` — **koreksi 11.24: jalur ini tidak pernah
diproses client**. Sekarang frame live di-encode lewat `encodePackets` dan
ditambahkan ke `response_hex` + `response_logical_frames`.

**Tabel body `0x15`.** Salinan tabel equipment di `0x620` aman
(`--char-tables 0x620-0x6f0`): client langsung menampilkan senjata dan
perisai. Salinan `0x170-0x210` **membuat HevaID crash saat loading** — jangan
dipakai sampai isinya dipahami.

**Bukti client.** `artifacts/tutorial-skill-02` (fixture default
`world-tutorial-npc.json`, map tutorial): K membuka **Job Skill** dengan pohon
warrior terisi penuh dan **70/73** poin di bar bawah; sebelumnya kosong dan
"Skill Point 0". `artifacts/beach-entry-01` menunjukkan hal yang sama di
Chico Beach. Catatan: setelah equipment dipakai, MP maksimum tampil 875
(client menghitung ulang dari stat + item), bukan 2677 dari body.

**Sisa.** Hotbar masih kosong: skill harus dipelajari/di-assign lewat UI
setelah poin ada. Langkah berikutnya: klik node skill (atau drag ke slot)
sambil merekam C2S, lalu decode opcode assignment/use-nya.


### 11.21 Skill point ada di head `0x15`, daftar skill di `0x170` (20 Okt 2026)

**Poin skill.** Window skill membaca poin dari head body `0x15`:
`u16` di **offset `0x3a`** (dan nilai kembar di `0x3c`). Body live membawa
**399/399**; body lab yang hanya menyalin HP/MP/level/job membuatnya 0,
sehingga semua node terkunci dan tooltip berbunyi "skill points 0, anda tidak
bisa mempelajari apapun jika 0". Menyalin rentang `0x30..0x40` mengubah
"Skill Point 0" menjadi **399** — sekarang dilakukan otomatis oleh
`--char-stats` (blok head ikut disalin), jadi karakter tutorial langsung punya
poin. Bukti: `artifacts/tutorial-learn-03` (window K, "Skill Point 399").

**Daftar skill yang sudah dipelajari.** Blok `0x170..0x210` berisi record
24 byte; id skill dipaket sebagai `(row << 6) | 7`. Empat id live menunjuk row
`skill_list.xtb` **2331-2334**, yaitu varian tutorial warrior:
`SK_W_ACT_SHADOWSTRIKE_TU`, `SK_w_act_DRGON_SWORD_ATTACK_TU`,
`SK_W_ACT_POWERATTACK_TU`, `SK_W_ACT_WINDSPIN_TU`.

Blok itu **tidak boleh disalin apa adanya**: menyalin seluruh blok, empat id
saja (`artifacts/tutorial-skills4-01`), bahkan satu id non-TU yang pasti ada di
tabel (`row 336` = `SK_W_ACT_WINDSPIN_01`, `artifacts/tutorial-oneskill-01`)
membuat `HevaID.exe` crash saat loading. Jadi `0x170` bukan list mandiri —
panjang/header-nya dihitung dari field lain, dan menulis id tanpa struktur itu
membuat client membaca di luar batas.

**Jalur belajar skill.** Client **tidak** mengirim paket saat node di klik,
double-click, klik kanan, atau tombol "Aplikasi" ditekan (semua sudah dicoba:
`tutorial-learn-03/04/05`, `beach-keylink-01` — nol frame C2S baru). Ini cocok
dengan kenyataan bahwa belajar skill memang lewat NPC dan sepenuhnya
server-driven. Kandidat paketnya: **`0x01` subtype `0xe2`**
(`[e2][index u16][value u32]`), yang memanggil setter skill `0x4d9383` yang
sama dengan `0xe0` lalu menyegarkan UI. Konfirmasi butuh capture live saat
belajar skill di NPC.

**CLI baru.** `--char-patch 0xOFFSET:hex` menulis byte tertentu ke body spawn
untuk eksperimen terbatas (dipakai untuk bisect di atas).


### 11.22 Koreksi penting: capture live itu **pembanding**, lab ini **Heva SE**

Judul window kedua client berbeda:

| | client | build |
|---|---|---|
| lab | `Heva SE` | 14,74,265 |
| capture `sesi-referensi` | `Heva pembanding Online` | 8,74,2574 |

Bukti: C2S `0x11` di capture berisi nama **Sig**, dan screenshot live pengguna
menampilkan karakter `Sig` di client pembanding. Jadi body `0x15` yang dibekukan di
`data/catalog/char-info-template.json` adalah body **pembanding**, bukan SE.

Head-nya kebetulan kompatibel (level 70, job 122, HP 9869, MP 2677, poin skill
399 di `0x3a`/`0x3c` — semuanya terbukti di client SE), dan tabel equipment
`0x620` juga tampil benar. Tapi blok action bar `0x170` **crash di client SE**,
termasuk saat hanya berisi satu id skill yang tabelnya identik
(`skill_list.xtb` SE dan pembanding sama persis di row 2331-2334 dan 336). Artinya
format/validasi blok itu berbeda antar-build, bukan soal id yang tidak dikenal.

Konsekuensi: untuk mengisi action bar di client **SE** kita butuh salah satu
dari:

1. capture **SE** (bukan pembanding) saat karakter masuk dunia dengan action bar
   terisi — sumber paling langsung; atau
2. probe Frida ke `HevaID.exe` SE untuk menemukan dari mana manager quick slot
   membaca datanya (offset body atau paket), lalu meniru sumber itu.


### 11.23 Region `0x170..0x620` = 5 halaman x 10 slot x 24 byte (bukan bar SE)

Perhitungan offset: `0x620 - 0x170 = 0x4B0 = 1200 = 5 x 10 x 24`, persis bentuk
quick-slot 5 halaman 10 tombol. Capture lama (`sesi-referensi`,
`sesi-referensi`) mengisinya dengan dua item di setiap halaman:

    slot0: a=0x00a00044  d=0x00280000      -> item 4:1
    slot1: a=0x00a00544  d=0x00280000      -> item 4:21

Capture `082928` mengisinya dengan 4 skill (`0x0246c7` dst) + 2 record item.

**Tetapi menulis region itu ke body SE tidak mengisi action bar:**

- menyalin seluruh region dari capture lama (1200 B) + tas berisi 4:1 dan 4:21
  -> client **tidak crash**, tapi bar tetap kosong (`tutorial-bar-01/02`);
- menulis satu id skill (row 336 atau 2331) -> client **crash** saat loading.

Jadi untuk client **SE**, action bar tidak dibaca dari region itu. Sumbernya
masih harus ditemukan (kandidat: paket, blok `0x16`, atau `0x01/0xe3`) — dan
pembanding tidak bisa dipakai sebagai acuan karena build-nya beda.


### 11.24 Bundel live tidak pernah diproses: `replayed_hex` harus di-encode (20 Okt 2026)

**Temuan.** Frame yang dikirim lewat `step.replayed_hex` **tidak pernah sampai
ke handler client**. Bukti memori (probe `/proc/<pid>/mem`, client SE berjalan):
replay mentah `0x16` subtype `0xe0` tidak mengisi `char+0x5046`, sedangkan frame
yang sama setelah di-encode `encodePackets` (`HevaProtocolWriter`) dan dikirim
di `response_hex` langsung mengisi `char+0x5046` dengan
`1b09 1e09 1c09 1d09` = row `2331/2334/2332/2333`. Penyebabnya: `replayed_hex`
berisi frame *logical*, sedangkan socket client mengharapkan frame wire.

**Perbaikan.** `readEntryFrames` mengembalikan paket logical;
`appendEntryFrames` meng-encode lewat `encodePackets` lalu menambahkan hasilnya
ke `response_hex` **dan** `response_logical_frames` (invarian fixture tetap
utuh). `replayed_hex` tidak dipakai lagi. Fixture default
(`world-tutorial-npc.json`, `world-pirke-npc.json`) sudah diregenerasi.

**Peta handler `0x16` SE** (disasm `0x4dc5bc`, dispatch subtype di `[ebp+6]`):

| subtype | tujuan di objek karakter | isi |
|---|---|---|
| `3` + `0x17` | `char+0x123c` (130 + 104 record 24 B) | container inventory/hotkey (dipakai `--items`) |
| `4` | `char+0x283b` (125 record) | cash container |
| `0xe0` | `char+0x5046` dan `char+0x53ca` (2 x 900 B) | daftar skill live (4 row TU) |
| `0xe2` | `char+0x463` dan `char+0xa03` (2 x 1440 B) | mall list |
| default | `char+0x452c` dan `char+0x4785` (2 x 20 record) | kosong di capture live |

`0x16/0xe0` yang sekarang benar-benar diterima **tidak** mengisi action bar; ia
hanya mengisi dua blok daftar skill di `char+0x5046`/`char+0x53ca`.

**Struktur karakter SE yang terverifikasi.**

- Head `0x15` (0x288 B) disalin ke `char+0xfa7`; parser `0x48e78a` membaca 13
  record equipment di head `0x0` dan 12 record di head `0x168`.
- Manager inventory/quick-slot UI ada di `char+0x122f`; refresh `0x4b0934`
  menghitung 25 record x 24 B per halaman di `char+0x12b4 + page*0x258`, setup
  kontrol lewat `0x4b1097` (`SetQuickSlotsControlIDs`, objek `0x7700a8`).
- Patch body `0x170` tetap **crash** di SE (uji ulang `bar-test-01`: client
  berhenti di layar loading), konsisten dengan 11.21/11.23.

**Sisa.** Sumber action bar SE belum ditemukan pada titik ini; lihat 11.25
(array 20 x 30 B di `char+0x33f3`).


### 11.25 Action bar SE ditemukan: `body 0x308`, 20 slot x 30 byte (20 Okt 2026)

**Pemetaan body -> objek karakter.** Handler `0x15` membaca dua blok dengan
kursor `word [ebp-0x10]` yang diinisialisasi `0x86` (frame, jadi body `0x80`):

- head `0x288` B -> `char+0xfa7` (13 record equipment di head 0, 12 record di
  head `0x168`; parser `0x48e78a`);
- blok `0x4f8` B -> **`char+0x33f3`**.

Bukti: menulis marker `deadbeef` di body `0x620` memunculkannya di
`char+0x370b` (`0x620 - 0x318 = 0x308`), dan record yang ditulis di body
`0x308` muncul persis di `char+0x33f3`.

**Array action bar.** `0x48fa2e` (dipanggil reset `0x490f51`) menginisialisasi
`char+0x33f3` sebagai **20 record x 30 byte** (`push 0x14` loop,
`esi += 0x1e`). Layout record dari `0x5138a4`:

| offset | isi |
|---|---|
| +0 | `u16` id skill (dicari oleh `0x48d610(array, id)` dengan stride `0x1e`) |
| +2 | `u32` (di-clamp `0x5138bb` dari definisi skill) |
| +6..+25 | 20 byte bebas |
| +26 | `u32` |

Jalur pakai: `0x4b6172` menyalin 30 B record, memanggil `0x5138bb` lalu
`0x51393a`. Tabel definisi ada di `[0x770ac8]+0x1050` (pointer), jumlah di
`+0x1054`: **2301 record x 0x1bc**.

**Mengisi array membuat client crash.** Empat percobaan:

- id `2331..2334` (index bitmap `0x01/0xe0`) -> crash; `2331` di luar batas
  2301;
- id `1143/1128/1139/1157` (index `skill-catalog.json` untuk 4 skill TU) ->
  crash;
- id `1143` + bit learned di bitmap `char+0x33f3+0x2e4` (body `0x5ec`) ->
  crash (dua patch terverifikasi mendarat: slot `77 04`, bitmap byte `0x80`);
- ulangan tanpa `--char-tables` (yang menimpa body `0x620..0x6f0`, termasuk
  `0x67a`) tetap crash — jadi bukan karena patch tertimpa;
- record item tas (`44 01 e0 01 ...`) di `char+0x452c`/`char+0x4785` (array 20
  record 24 B dari subtipe default `0x16`) -> **tidak crash, bar tetap kosong**.

Jadi `char+0x33f3` bukan bar yang digambar langsung, melainkan **daftar skill
yang dipelajari / dipakai bar** (20 entri, dicari per id oleh
`0x4b7a10`/`0x4b2f39`) dan record-nya butuh state lain (learned/definisi) yang
belum terkirim. Array `char+0x452c`/`char+0x4785` (20 record 24 B dari subtipe
default `0x16`) belum terbukti sebagai bar: satu record item di sana tidak
memunculkan ikon.

**Langkah berikutnya.** Cari fungsi yang *mengisi* record 30 B (bukan
mengosongkannya): `0x4b7bd2` memanggil `0x5138a4` (clear) saat skill hilang,
jadi pasangan "add" ada di dekat `0x4b7a10`; telusuri juga pemanggil
`0x517ac0` (dispatcher bitmap learned: set/clear bit lewat `0x517a53`/
`0x517a72`) untuk mengetahui paket yang menandai skill learned sebelum bar
diisi.


### 11.26 Action bar SE действи: `0x16` subtype `0xe2` + `0xe0` (21 Okt 2026)

**Koreksi 11.25.** Array 20 x 30 B di `char+0x33f3` **bukan** action bar.
`char+0x33f3` diisi dari body `0x15` blok kedua (`0x308`), dan id-nya mencari
tabel **EVT/event** (`[0x770ac8]+0x1050`, 2301 record x `0x1bc`, nama seperti
`MESSAGE_MON`, `PET_SUMMON`, `LV001_01_1`) — itu daftar quest/event, bukan
skill. Isi `char+0x33f3` yang salah itu memicu assert karena id event tidak
valid, bukan karena id skill.

**Sumber bar yang sebenarnya: `0x16` subtype `0xe2`.** Handler `0x4dc5bc`
(branch `0x4dc9d7`) menyalin **dua blok 0x5a0 B (60 x 24 B)**:

- body+1 -> **`char+0x463`** (baris angka 1..0, 6 halaman x 10 slot),
- body+1441 -> **`char+0xa03`** (baris huruf A..T),

dan hanya bila panjang logis frame tepat `0xb47` (blok kedua ikut tersalin;
kalau tidak, `0x4f381f` mengosongkan `char+0xa03`). Refresh bar
`0x4b904e` (dipanggil `0x7700a8` dari subtipe default `0x16`) menggambar
10 slot per halaman dari `char+0x463`/`char+0xa03`.

**Format record slot (24 B).** `d0 = (id << 6) | kind`:

| kind | isi |
|---|---|
| 7 | skill: `id` = **AListSkill id** = baris `data/skill_list.xtb` (6051 baris) |
| 4 | item: `id` = baris tabel item tipe 4 (handle yang sama dengan tas) |

`0x4b806a` hanya menerima kind 7 untuk jalur skill; kind lain/item lewat
jalur item. Bukti: 7 ikon muncul (5 skill + 2 potion) di baris `1..0`.

**Id skill = baris tabel, bukan index katalog.** Tabel skill milik client
(AListSkill) ada di `[0x770acc]`: pointer record di `[manager]`, jumlah di
`+0x18` = **6051**, stride record **0xd8**, flag valid di `+0x40`, nama skill
(`SK_c_act_HeavyStamp_01`) di `+0x38`, path ikon di `+0xc`. Baris 1 =
`SK_C_ACT_BAILING_01`, baris 3 = `SK_c_act_CONDITIONMEND_01` — cocok persis
dengan baris `skill_list.xtb`. `IsValidSkill` = `0x439c5b`:
`id < jumlah` **dan** `record[id].byte[+0x40] != 0`; id tidak valid memanggil
assert `AListSkill.h:417` ("AListSkill::I()->IsValidSkill(S)") — inilah crash
saat id `1`/`4` dipakai (baris kosong).

**Skill harus dimiliki karakter.** `0x4f588c(char+0x5046, id)` mencari id di
daftar **u16** (maks 150) yang dikirim frame `0x16` subtype `0xe0`:
`[e0][900 B -> char+0x5046][900 B -> char+0x53ca]` (panjang logis `0x70f`).
Daftar ini juga yang membuat client menggambar pohon skill sebagai "dipakai".
Tanpa frame `0xe0` tidak ada skill yang bisa tampil di bar.

**Bar item aktif bukan bar utama.** Tiga ikon di bawah tengah ("active item",
mis. pemungut item *Little Angel*) datang dari array 20 x 24 B di
`char+0x452c`/`char+0x4785` (subtipe default `0x16`, body+9 dan body+489) —
itu bar item aktif, bukan action bar. Screenshot `bar-items-01` membuktikan: tiga
potion/teleport muncul di sana, bukan di baris 1..0.

**Implementasi lab.** `data/catalog/quick-slots.json` (skills + items +
daftar owned) dibaca builder lewat `--quick-slots` (default aktif):
entri bar masuk daftar `0x16` subtype `0xe2` (page 0), daftar owned masuk
frame baru `0x16` subtype `0xe0` tepat setelahnya. Fixture default
(`world-tutorial-npc.json`, `world-pirke-npc.json`) diregenerasi.

**Bukti client.** `qeon/artifacts/mainbar2-01` (map tutorial) dan
`qeon/artifacts/pirke-bar-01` (Santiago Village): baris `1..0` menampilkan
5 ikon skill (Power Stamp, Heavy Stamp, Quad Attack, Dual Attack, Quick Move)
+ 2 potion (HP/MP, jumlah 30). Memori client: `char+0x463` = 7 record sesuai
katalog, `char+0x5046` = `(201, 244, 246, 37, 31, 49)`. Fixture default
`world-tutorial-npc.json` juga sudah terisi: `qeon/artifacts/tutorial-barshot-01`.

**Daftar skill yang dipelajari (`char+0x33f3`) — koreksi akhir 11.25.**
`char+0x33f3` diisi blok `0x15` body `0x308` (0x4f8 B, 318 dword, disalin
`0x4df28d`) dan **adalah** daftar skill milik karakter: 20 record x 30 B,
`+0 u16` id skill (AListSkill), dipakai `0x48d610` (cari per id) dan
`0x4b7a10` (jalur "beli skill": membuat *command* di `0x7af384` lewat
`0x576fa5`, lalu mengisi record 30 B itu). Yang dulu dikira "tabel event"
(`[0x770ac8]+0x1050`, 2301 record) dipakai jalur gambar quest/event yang
sebenarnya membaca array yang sama. Mengisi blok itu dengan **id AListSkill
valid** tidak membuat client crash (run `skillcmd-01`: `--char-patch
0x308:<5 record>`, client sehat, tanpa anomaly) — crash lama (11.23/11.25)
karena id-nya bukan baris `skill_list.xtb` yang valid.

**Hotbar belum bisa dipakai.** Tekan tombol `1..5` tidak mengirim C2S apa
pun. Daftar *command* client (`0x7af384`, record 0x28 B, u16 id) **kosong**
(begin=end=0) saat itu: command dibuat saat karakter *beli* skill
(`0x4b7a10` -> `0x576fa5`), bukan dari daftar bar/owned. Jadi untuk skill
yang benar-benar bisa dipakai perlu: (1) skill masuk daftar `char+0x33f3`
(body `0x308`), (2) client membuat command-nya, (3) bar menunjuk id itu, dan
(4) server harus tahu paket C2S skill (belum ditemukan). Ini langkah
berikutnya, bukan lagi masalah "bar kosong".

**Sisa.** Baris huruf A..T (`char+0xa03`) masih kosong: blok kedua diisi
dengan baris yang sama, tapi UI menggambar halaman 0 saja. Scenario
`data/scenarios/tutorial-bar-use.json` (klik target + tombol hotbar) dan
`data/scenarios/tutorial-skill-cmd.json` (buka window skill lalu tombol
hotbar) siap dipakai untuk eksperimen berikutnya.


### 11.27 Hotbar: tombolHOTBAR, "butuh target", dan isi tas yang benar (21 Okt 2026)

**Perbaikan isi tas (id item).** `content` pada key item **adalah** baris
tabel item milik client (`0x4f6cc4` memakai bit 6..19 sebagai indeks baris,
tabel per tipe di `[0x78C0E4 + type*4]`, stride `0x7c`) — tidak ada
"terjemahan" dari id server. Capture live mengirim baris **8/28/92**
(CU_HPPOTION_DELUXE x30, CU_MPPOTION_DELUXE x30, TP_CHICO_BEACH03 x1) dan
memori client persis seperti itu. Fixture lab sebelumnya memakai `4:5`,
`4:25`, `4:92` (baris **lain**: `cu_HPPotion_Lower`/`cu_MPPotion_Lower`);
bundel masuk dunia menimpa tas client dengan baris live, jadi tas di layar
selalu 8/28/92 sementara state lablanes 5/25 — dua sumber angka yang beda.
Sekarang fixture default memakai baris live (8/28/92) dan katalog
`quick-slots.json` menautkan bar bar ke baris tas yang sama.

**Efek potion dihitung client, bukan server.** Use potion live
(`captures/sesi-referensi.txt` t=35.484): C2S `0x50 [03][00]` ->
**hanya** S2C `0x50` 31 B (actor u16, type u8, content u16, container u8,
slot u8, entry 24 B pasca-pakai). Tidak ada blok tas `0x16`, tidak ada
`0x23`. Client sendiri yang menaikkan HP dari tabel efek item
(tabel paralel `[0x770a50]`, stride `0x68`: stat id, jumlah, persen; HP =
stat 21, MP = stat 23; `heal = min(max, cur + jumlah)`). Kasus "HP penuh"
disawab frame `0x50` pendek 5 B + pesan `0x33` "HP is already full." dan
**item tidak dikurangi**.

**Tangga hotbar client (dari disassemble `0x4b930f`/`0x4b885c`).**
`VK_1..VK_0` dan `VK_A..VK_T` -> slot 0..19 -> record 24 B bar
(`kind = rec[0] & 0x3f`; kind 7 = skill, `id = (rec >> 6) & 0x3fff`) ->
`0x7b0180->UseSkill` (`0x5a3fd0`). Gerbang: `IsValidSkill`, byte
`AListSkill[id]+0xb8 != 0`, byte `+0x40 != 0x17`, tabel level/exp skill
`0x7a7bd0`, dan kepemilikan (`0x4f588c` di `char+0x5046`). Semua gagal ->
**diam tanpa C2S**. Kalau lolos, client mengirim **C2S `0x6a` body 6 B**.

**Command skill dibuat client, bukan server.** Daftar command client
(`0x7af384`, record `0x28` B, u16 id) diisi lokal saat jendela skill dibangun
(`0x4b2ea0`, maksimum 5, dari baris `char+0x33f3` yang dicari `0x48d610`),
disertai prune `0x5770ee`. Tidak ada opcode S2C yang membuat command:
`0x576fa5` ternyata *menghapus* command; pembuatnya `0x577579(id, arg2!=0)`.
Jadi agar hotbar bisa dipakai: server mengirim (1) daftar skill milik karakter
(blok body `0x15` `0x308` -> `char+0x33f3`, 20 x 30 B, id AListSkill di +0),
(2) daftar owned (`0x16` subtype `0xe0` -> `char+0x5046`), lalu **pengguna
membuka jendela skill sekali** — baris itu yang membuat command.

**Bukti client (21 Okt 2026).** Run `qeon/artifacts/skillhotkey-01` (fixture
default + blok `0x308` berisi 6 id skill): jendela skill terbuka dan **dua
skill tampil sebagai milik karakter** (ikon terang + panah hijau, sisanya
still terkunci), dan setelah jendela ditutup tombol hotbar menjawab pesan
merah "*Kamu membutuhkan target untuk menggunakan skill*". Jadi command +
kepemilikan sudah benar; yang kurang adalah **target**.

**Perbaikan lab (21 Okt 2026).**
- Tas/aksi: `world_packets.cjs` menulis daftar skill milik karakter ke blok
  body `0x15` `0x308` dari katalog quick-slot (`buildLearnedSkills`), dan
  fixture default diregenerasi.
- Potion: `QashShop` tahu pool HP/MP karakter (dari frame `0x23` spawn),
  menolak pakai potion saat pool penuh **dengan balasan yang sama seperti
  server rekaman** — frame `0x50` pendek 5 B (`actor u16`, `type u8`,
  `content 0xffff`) + pesan `0x33` subtype `0x07` ("HP is already full."),
  item **tidak** dikurangi — dan kalau dipakai menambah jumlah heal dari
  katalog (2500 = `CU_HPPOTION_DELUXE`) lalu mendorong **bar** lagi
  (`0x16` subtype `0xe2` + subtype-0 sync = `0x4b904e` yang menggambar ulang
  bar) supaya angka di ikon bar ikut turun.
- Counter monster: damage sebelumnya tetap (8/24) padahal karakter punya
  9869 HP, jadi bar HP tidak bergerak. Sekarang counter = 1/10 pool dan
  floor = 1/3 pool (`_counter_pacing`), dan `player_hp` dibagi dengan model
  HP/MP yang sama lewat `vitals`.

**Bukti live penolakan (21 Okt 2026).** Run interaktif
`qeon/artifacts/interactive-potion-05` (server lab di display privat, login
ter automate): tombol `6`/`7` di bar -> `uses.jsonl` mencatat
`use_rejected` + `hp full`/`mp full`, dan client menampilkan popup **"News:
HP IS ALREADY FULL. (0 Sec)"**; angka di ikon bar tetap 30 (tidak ada item
yang berkurang) — persis perilaku server rekaman.

**Sisa.** (1) Skill butuh target: klik monster (C2S `0x52`) lalu tombol
hotbar -> C2S `0x6a` (6 B) yang belum didekode, jadi server belum tahu
efek/damage skill. (2) Tabel level/exp per skill (`0x7a7bd0`) belum pernah
dikirim lab; opcode S2C pengisinya belum dipetakan. (3) Baris huruf
A..T (`char+0xa03`) masih kosong.

### 11.28 Mob lab lahir "Lv0": statistik creature ada di frame spawn `0x42` (21 Okt 2026)

**Gejala.** Monster yang di-spawn lab terlihat sebagai "Lv0.Kasias" dengan bar
HP kosong, klik pada monster tidak pernah menjadi target, dan tiap skill
menjawab "*Kamu membutuhkan target untuk menggunakan skill*".

**Penyebab.** Frame spawn S2C `0x42` (handler `0x4ddda4`) tidak hanya id
dunia + posisi + baris `heva_npc`. Server rekaman juga menulis **statistik
creature** di body yang sama; lab menulis placeholder "tanpa statistik"
(`100000/100000/1`, level `0`).

**Field yang teridentifikasi** (diukur terhadap
`captures/sesi-referensi.txt`; tabel live 20+ baris monster, tiap
baris dicek terhadap `data/heva_npc.xtb`):

| Offset | Isi | Bukti |
|---|---|---|
| `+0x0f` | u8, stat kecil (beach creature: HP-nya sendiri) | echinoid 81 = HP 81, crab 113 = HP 113, crystal 57 = HP 57 |
| `+0x10` | u16, HP creature | 130/162/36/57 pada baris 448/449/457/467 |
| `+0x14` | u16, HP creature (maksimum; bar HP client memakai `+0x10` vs `+0x14`) | run `skill-click-probe-05`: level di `+0x10` -> bar kosong, maksimum di keduanya -> bar penuh |
| `+0x16` | u16, level << 8 | 0x3a00 = 58 << 8 untuk baris 448 |
| `+0x17` | u8, **level** | 1, 2, 3, 4, 58, 60 ... persis level `heva_npc` barisnya |
| `+0x18` | i32, damage yang sudah diterima | live -454 (Kasias) / -2 (beach) |
| `+0x1c` | u32, 0 (live 0xff untuk NPC) | |

Tabel creature milik client (`0x78C33C`, stride 0xc8) menyimpan level yang
sama di `row+0x84` dan klasifikasi `row+0x96`; jadi "Lv0" bukan karena tabel
client salah, tetapi karena frame spawn menimpa level creature dengan 0.

**Efek ke target.** `UseSkill` (`0x5a3fd0`) membaca target yang dipilih
client dari `world+0x28030` (`SetCurrentTarget` `0x488596`); kalau pointer itu
nol, skill ber-target menjawab STRID "butuh target" (`0x71791c`). Klik
client hanya menetapkan target itu untuk creature yang **boleh** jadi target:
`0x49172b` (vtable +0x50) mengembalikan 1 hanya selama `object+0x494` == 0,
dan konstruktor `0x492bb5` menulis 3 di sana bila klasifikasi baris >= 11
(NPC). Monster dengan level benar lolos dan target terbentuk.

**Bukti client.** `qeon/artifacts/skill-final-01`: name plate "Lv58.Kasias",
bar HP penuh, `world-state.json` melaporkan `current_target` = creature 2048
(dummy latihan), dan pesan "butuh target" hilang.

**Sisa.** Setelah target terbentuk, skill serang belum meninggalkan client
(tidak ada C2S `0x62`): `UseSkill` masih berhenti di gate tabel level/exp
skill `0x7a7bd0` atau gate state/cooldown `0x5209a1`, dan opcode S2C
pengisi tabel `0x7a7bd0` belum dipetakan.
