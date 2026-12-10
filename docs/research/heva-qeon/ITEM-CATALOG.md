# Katalog item offline — kontainer Umum (tas) vs Spesial (kantung cash)

Dokumen ini memetakan apa yang bisa diketahui **tanpa client hidup** tentang
item Heva Qeon: struktur kolom tabel item, penanda "item cash", selisih jumlah
baris tabel tipe 4, dan aturan klasifikasi offline. Semua aturan berbasis tabel
di bawah **sudah diverifikasi** terhadap dump tabel hidup
(`data/catalog/item-catalog.json`, run `item-catalog-01`) setelah dump itu
tersedia di paruh akhir pekerjaan. Dibuat 17 Oktober 2026 oleh sesi analisis analisis
offline (tidak menjalankan client sama sekali); integrasi lab (18 Okt 2026) ada
di §6.

Artefak:

| Berkas | Isi |
|---|---|
| `data/catalog/cash-shop-offline.json` | peta 471 baris `cash_store_id.xtb` → `(id, price, container_guess, rule, confidence)` + bukti + hasil verifikasi per baris |
| `data/catalog/item-tables-offline.json` | skema 6 tabel item, sinyal cash per tabel, hasil sapu 134 tabel |
| `tools/catalog-gen/item-catalog-offline.ts` | pembuat kedua berkas di atas (`--live <item-catalog.json>` untuk verifikasi) |
| `tools/research/xtb-inspect.ts` | dump header kolom + contoh baris `.xtb` (`--scan` = ringkasan semua tabel) |
| `tools/research/live-table-count.ts` | baca `used(+0x04)`/`count(+0x10)` objek tabel item dari `image.bin` dump lama |

## 1. Struktur tabel item

`content` pada entri inventory 24 B = indeks baris **0-based** tabel kategori
yang sama dengan `[0x78C0E4 + type*4]`; kolom pertama setiap tabel adalah **nama
item (string)**, bukan angka (mis. `heva_itemetc.xtb` baris 1 =
`cu_HPPotion_Small`, baris 619 = `CASH_Bag2_etc`).

| type | berkas (`qeon/work/tables/data/`) | baris | bernama | cash (dump hidup) | kolom |
|---:|---|---:|---:|---:|---:|
| 0 | `heva_weapon_new.xtb` | 2401 | 1336 | **0** | 31 |
| 1 | `heva_armor_new.xtb` | 2273 | 1486 | **0** | 25 |
| 2 | `heva_accessory.xtb` | 1163 | 936 | **0** | 28 |
| 3 | `heva_costume_id.xtb` | 1901 | 1249 | **1249 (semua)** | 32 |
| 4 | `heva_itemetc.xtb` | 3311 | 1942 | **386** | 31 |
| 5 | `clone_list.xtb` | 851 | 607 | **0** | 37 |

Header kolom yang relevan untuk klasifikasi:

- **`heva_itemetc.xtb`** — `ITEM_ID, 아이콘, FILE DROP ID, **아이템타입**,
  요구직업 그룹ID, 사용가능 레벨, 드롭/팔기/거래 제한, 습득시 발생 이벤트 ID,
  상점가격, 중첩 갯수, 적용능력치 번호1..2, 스킬 아이디, 사용시 효과 이펙트 ID,
  사용시 트리거 ID, 쿨타임…, 워프할 존 ID, 가방 슬롯 갯수, 대화파일,
  퀘스트 그룹 ID, 겜블ID시작/끝, 만료기간, 분해ID, 제조ID, 적용 버전`.
- **`heva_costume_id.xtb`** — `ITEM_ID, Resource ID(남/여), 아이콘(남/여),
  FILE DROP ID, 장착리스트 이팩트, 요구직업, 드롭/팔기/거래 제한, …, 세트 ID,
  대응성별 ID, 적용 버전` (tidak ada kolom `아이템타입`).
- **`heva_weapon_new.xtb`** — `ITEM_ID, Resource ID, 아이콘, FILE DROP ID, …,
  가능직업, 드롭/팔기/거래제한, 아이템 타입, 장착레벨, 상점가격, …, 분해id,
  강화id, 아이템등급, …`.
- `heva_armor_new.xtb`, `heva_accessory.xtb`, `clone_list.xtb` — serupa; tidak
  ada baris yang bertanda cash.

Skema lengkap ada di `data/catalog/item-tables-offline.json`.

## 2. Penanda cash: tidak ada kolom, tapi ada nilai kolom yang persis

Hasil sapu 134 tabel (`item-catalog-offline.ts --scan`): **tidak ada kolom**
yang namanya mengandung `cash`/`캐시` di berkas mana pun. Flag cash client
(`row+0x16`) diisi loader dari isi baris, bukan dari kolom bernama.

Perbandingan semua sinyal kandidat terhadap flag cash dump tabel hidup
(`signal_verification` di `cash-shop-offline.json`, 8346 baris hidup/bernama
yang bisa dipetakan ke `.xtb`):

| sinyal | akurasi vs flag hidup | catatan |
|---|---|---|
| **`heva_itemetc` kolom `아이템타입` ≥ 1000** | **100,00%** (1942/1942 baris tipe 4) | **aturan yang benar untuk tipe 4** |
| seluruh baris `heva_costume_id` bertanda | **100%** (1249/1249 cash) | tipe 3 selalu kantung cash |
| direktori ikon `\CASH\` | 96,1% (tipe 4) / 52,6% (tipe 3) | false positive: `cu_HPPotion_Small` ikon `\Icon\CASH\ETC\` tapi bukan cash |
| nama memuat `cash` | 93,8% (tipe 4) / 50,0% (tipe 3) | di tipe 4: 118 baris cash **tanpa** awalan `CASH_` (mis. `CHSH_SB_*`, `Gb_GoldenMarble_*`) dan 3 baris ber-awalan `CASH_` yang **bukan** cash (`CASH_PACK_ITEM1/2_etc`, `CASH_SkillPiontBook_etc`); `1h_Cash_ComicFish` (tipe 0) juga bukan cash |
| komentar baris memuat `캐시`/`cash` | 83,7% (tipe 4) / 90,9% (tipe 0) | banyak false positive di senjata |
| kolom `드롭/팔기/거래 제한` terisi | korelasi kuat (itemetc: 98% baris cash terisi vs 15% lainnya) | bukan definisi |
| `제조ID`/`분해ID` kosong, `상점가격` = 0 | 271/271 baris cash `CASH_` | atribut ikutan |

Kesimpulan praktis: **untuk tipe 4 pakai `아이템타입 >= 1000`**, **tipe 3 (costume)
selalu cash**, **tipe 0/1/2/5 selalu tas**. Aturan nama/ikon hanya untuk item
yang tidak ada di tabel ekstraksi (mis. item mall-only).

## 3. Berkas lain yang memuat item cash

| Berkas | baris | peran | contoh bukti |
|---|---:|---|---|
| `cash_store_id.xtb` | 601 (471 punya nama, 470 punya ID) | **toko qash Indonesia**; kolom `ID, 사용여부, 아이템 ID, 수량, 메인탭 타입, 단위, 날짜, 가격, 아이템 타입, 게임머니, 패키지1..10 ID, 나열순위` | `#25 = CASH_Bag2_etc 5900`, `#268 = CASH_Avatar_body_panda_T2 19550` |
| `cash_store.xtb` / `_kr` / `_jp` / `_tw` | 350 / 409 / 409 / 409 | varian regional toko | 237 sel `아이템 ID` ber-`cash` |
| `@verify_table.xtb` (+`_tw`) | 183 | **tabel QA internal**: `종류, 아이템 ID, 라인번호` = nama → baris tabel | `EtcCard_AllMPRec_01` line 2617 = `heva_itemetc#2617`; `get_KrugerLetter` line 1 = `quest_item#1` |
| `exchange_item_id.xtb` | 1021 | penukaran; hasil bisa item qash | `받을 아이템1 ID = CASH_Avatar_helmet_FairyM` |
| `list_store_id.xtb` (+`_kr`/`_tw`/`list_store`) | 201/177 | toko NPC biasa | `AvatarTrade_CASH_Avatar_top_Samurai` |
| `heva_gamble_id.xtb` | 7401 | kotak undian | 2293 sel `결과 아이템 ID` ber-`cash` |
| `item_option.xtb` | 1877 | opsi undian | 134 ID `OP_Cash_*` |
| `list_setitemtable.xtb` | 238 | set item | 60 set `SET_Cash_*` |
| `region_drop.xtb` | 2346 | drop per region | 123 drop senjata `1h_CashWP_*` |

Tidak ada berkas yang berisi daftar item + flag kontainer secara eksplisit;
kontainer hanya bisa diturunkan dari tabel item (§2) atau dibaca dari tabel
hidup.

## 4. Selisih 3311 vs 5051 baris (type 4) — terpecahkan

**Pengukuran offline** (`live-table-count.ts`, objek tabel hidup di `image.bin`):
`count(+0x10)` type 4 = **5051**, `used(+0x04)` = **2732**; untuk tipe lain
`used` = jumlah baris bernama `.xtb` (1336/1486/936/1249/607) dan `count` = jumlah
baris berkas. Nilai ini **identik di 26 dump** (termasuk run login pertama
`boot-primary-lab-01`) → konstanta load-time, bukan hasil penambahan runtime.
Tidak ada satu pun dari 177 tabel `.xtb` di `FileBuster.db1` yang berjumlah
5051/1740/689 baris; tiga salinan fisik `heva_itemetc.xtb`
(`core.pbz` rev 1082 = 3311 baris, `core.pbz` rev 1001/riwayat = 3201,
`patch.pbz` = 3311) semua lebih kecil.

**Jawaban dari dump tabel hidup** (`item-catalog.json`, type 4):

| rentang `content` | isi | jumlah |
|---|---|---|
| 0 … 3310 | baris `heva_itemetc.xtb` 0 … 3310 | 3311 (1942 bernama) |
| 3311 … 4000 | **baris kosong/tanpa nama** (cadangan) | 690 |
| 4001 … 5050 | **`quest_item.xtb` baris 1 … 1050** | 1050 (790 bernama) |
| total | | **5051 (2732 bernama, 386 cash)** |

Pemetaan blok quest diverifikasi nama-per-nama: `live[4001+k] ==
quest_item.xtb[k+1]` untuk **790/790 baris bernama** (contoh `content 4001 =
GET_KRUGERLETTER` = `get_KrugerLetter` = `quest_item` baris 1; `content 4210 =
COL_MASTERPIECEDAGGER` = `col_MasterpieceDagger`). Semua baris blok tambahan itu
**bukan cash** (`cash=0`), jadi barang quest tetap masuk tas.

Konsekuensi: pemetaan `type 4 → heva_itemetc.xtb` tetap sah untuk `content <
3311` (dibuktikan pula oleh `@verify_table.xtb` yang mencocokkan nama ke nomor
baris yang sama sampai baris 2617, dan oleh pembelian toko baris 25/268 yang
dirender client sebagai `CASH_Bag2_etc`/`CASH_Avatar_body_panda_T2`). Item quest
(`col_*`/`get_*`) hanya bisa dialamatkan lewat tabel hidup (`content 4000 + i`).

## 5. Aturan klasifikasi offline (terverifikasi) + cross-check pengguna

Aturan berurutan; yang pertama cocok dipakai (juga di `cash-shop-offline.json`):

| # | aturan | kontainer | keyakinan | status |
|---:|---|---|---|---|
| 1 | item resolve ke `heva_itemetc` dan `아이템타입 >= 1000` | spesial | 0,98 | **terverifikasi 100%** (1942/1942) |
| 2 | item resolve ke `heva_itemetc` dan `아이템타입 < 1000` | umum | 0,98 | terverifikasi 100% |
| 3 | item resolve ke `heva_costume_id` | spesial | 0,98 | **terverifikasi 100%** (1249/1249 named cash) |
| 4 | item resolve ke `heva_weapon_new`/`armor_new`/`accessory`/`clone_list` | umum | 0,95 | terverifikasi (0 baris cash di dump hidup) |
| 5 | nama diawali `CASH_` (tidak resolve) | spesial | 0,70 | heuristik nama |
| 6 | nama diawali `Avatar_` & mall-only (tidak resolve) | spesial | 0,60 | heuristik; 4 baris `Avatar_*_T2` |
| 7 | tidak ada penanda | umum | 0,50 | — |

Cross-check dengan pengalaman pengguna:

| item | bukti | aturan | hasil |
|---|---|---|---|
| `cu_HPPotion_Small` (itemetc#1), `cu_MPPotion_Small` (#21) | `아이템타입` 511 (<1000); **ikon di `\Icon\CASH\ETC\`** (jebakan ikon) | 2 | umum ✅ |
| `CASH_Bag2_etc` (itemetc#619) | `아이템타입` 1521 (≥1000) | 1 | spesial ✅ |
| `CASH_Avatar_body_panda_T2` (costume#1131) | costume_id | 3 | spesial ✅ |
| `Avatar_*` dari toko (mis. `Avatar_helmet_Diver_T2`, costume#1268) | costume_id (tanpa `CASH_` di nama) | 3 | spesial ✅ |

Hasil peta 471 baris toko (`data/catalog/cash-shop-offline.json`):

- kontainer: **spesial 471 / umum 0**;
- per aturan: tabel-costume 285, tabel-itemetc≥1000 181, fallback nama `CASH_` 1
  (`Cash_Itemautopet_ANGEL`), fallback `Avatar_` mall-only 4 (baris 500–503);
- keyakinan: 466 baris ≥ 0,95; 5 baris 0,6–0,7 (semuanya tidak ada di tabel
  ekstraksi, hanya ada di mall list);
- **verifikasi**: 466/466 baris yang itemnya ada di dump tabel hidup **setuju**
  dengan byte `cash` client (0 beda); 5 baris tak bisa diperiksa;
- 217 baris ditandai `사용여부=1` (252 = 0), 406 item unik, 3 baris tanpa harga
  numerik (baris 88 `CASH_PremiumSet_A` juga tanpa ID).

## 6. Integrasi lab (18 Okt 2026)

Aturan §5 dipindahkan ke kode. Modul `server/hevalab/labserver/common/item_container.py` (kelas
`ItemContainers.classify(type, content, name, from_store) -> (container, rule)`)
menggantikan heuristik nama/ikon lama (prefix `CASH_` / direktori ikon
`\CASH\`) di `server/hevalab/interactive_server.py`.

Presedensi final — yang pertama cocok dipakai, `rule` ikut dicatat:

| # | kondisi | kontainer | `rule` |
|---:|---|---|---|
| 1 | baris bernama di `data/catalog/item-catalog.json` | ikut byte `cash` (`+0x16`) | `catalog` |
| 2 | `type = 3` (costume) | spesial | `costume` |
| 3 | `type = 4` + `아이템타입` dari `heva_itemetc.xtb` | `>= 1000` spesial, `< 1000` umum | `itemetc` |
| 4 | `type = 4` + `content >= 3311` (baris cadangan/quest) | umum | `quest-block` |
| 5 | `type` 0/1/2/5 (senjata/armor/aksesori/clone) | umum | `equipment` |
| 6 | `from_store` dan nama terisi | spesial | `store` |
| 7 | nama berawalan `CASH_` | spesial | `name-prefix` |
| 8 | sisanya / type-content tak valid | umum | `default` / `invalid` |

Integrasi di `interactive_server.py`:

- `ShopCatalog.resolve(row)` mengembalikan `container` + `container_rule`
  (dan `cash = container == cash`); baris yang tidak ada di tabel ekstraksi
  diklasifikasi `classify(-1, -1, name, from_store=bool(name))`, sehingga 5
  baris mall-only (500–503 `Avatar_*_T2`, `Cash_Itemautopet_ANGEL`) tetap
  spesial lewat `store`.
- `QashShop.answer_purchase` memakai `resolved["container"] == cash` untuk
  `--item-delivery blob` (cash → subtipe 4, biasa → subtipe 3) dan mirror
  `grant_item`; `--item-delivery additem` tidak berubah (client memilih
  kontainer sendiri lewat `IsCashItem`).
- Setiap entri `purchases.jsonl` memuat `container` + `container_rule` (field
  lama dipertahankan); `uses.jsonl` tidak berubah (container di sana = nilai
  wire 3/4 yang dikirim client, bukan klasifikasi).
- Tes: `tests/test_item_container.py` (13 kasus: 4 identitas katalog,
  3 pengecualian prefix `CASH_`, seluruh 471 baris toko, aturan offline + batas
  `아이템타입` 1000/3311, type/content tak valid) plus asersi
  `container`/`container_rule` di `tests/test_interactive_purchase.py`.

### `tools/catalog-gen/catalog_query.py`

CLI pembaca katalog tanpa `.xtb` (hanya dua JSON di §Artefak):

```text
$ python3 tools/catalog-gen/catalog_query.py --type 4 --content 131
type  content  container  nama
4     131      bag        BG_SHABBYBAG
showing 1 of 1 match(es) (limit 25): 1 bag, 0 cash

$ python3 tools/catalog-gen/catalog_query.py --name CASH_PACK_ITEM
type  content  container  nama
4     595      bag        CASH_PACK_ITEM2_ETC
4     596      bag        CASH_PACK_ITEM1_ETC
showing 2 of 2 match(es) (limit 25): 2 bag, 0 cash

$ python3 tools/catalog-gen/catalog_query.py --stats
type   items  cash  bag
0      1336   0     1336
1      1486   0     1486
2      936    0     936
3      1249   1249  0
4      2732   386   2346
5      607    0     607
-----  -----  ----  ----
total  8346   1635  6711
store rows read: 471 (all cash; cash_store_id.xtb)
```

Opsi lain: `--cash-only`, `--container bag|cash`, `--limit N` (default 25),
`--name` (substring case-insensitive), `--type N --content M` (content wajib
disertai type).

## 7. Langkah lanjutan

1. **Integrasi lab selesai (§6)** — 118 baris cash tanpa awalan `CASH_` (mis.
   `CHSH_SB_*`) kini ikut `catalog`/`itemetc`, 3 baris ber-awalan `CASH_` yang
   bukan cash (`CASH_PACK_ITEM1/2_etc`, `CASH_SkillPiontBook_etc`) tetap umum,
   dan seluruh avatar non-`CASH_` ikut baris costume. Sisa: jaga
   `item-catalog.json` tetap sinkron dengan revisi tabel/client (jalankan ulang
   `item-catalog-offline.ts --live` bila perlu).
2. **Item di luar tabel** (mall-only: `Avatar_*_T2`, `Cash_Itemautopet_ANGEL`,
   item quest `content ≥ 3311`): butuh sumber tambahan (mall list `0x16 0xe2`
   atau tabel hidup) — jangan pakai aturan nama tanpa catatan.
3. **Pakai peta quest**: bila lab perlu memberi item quest, alamatnya
   `type 4, content = 4000 + baris quest_item.xtb` (baris 1-based).
4. **Perbarui dump** bila client/tabel berubah: ulangi
   `item-catalog-offline.ts --live data/catalog/item-catalog.json` dan cek
   `verification.rows_disagree` harus tetap 0.

## 8. Reproduksi

```bash
# skema + sapu 134 tabel + peta 471 baris toko (+verifikasi dump hidup bila ada)
node -r ts-node/register/transpile-only tools/catalog-gen/item-catalog-offline.ts

# tanpa dump hidup (murni offline)
node -r ts-node/register/transpile-only tools/catalog-gen/item-catalog-offline.ts \
  --tables --scan --out data/catalog/cash-shop-offline.json

# lihat kolom/contoh baris satu tabel
node -r ts-node/register/transpile-only tools/research/xtb-inspect.ts \
  qeon/work/tables/data/heva_itemetc.xtb --rows 5

# ukur count/used tabel hidup dari dump lama (offline)
node -r ts-node/register/transpile-only tools/research/live-table-count.ts qeon/artifacts/bag-sync-01
```

`cash_store_id.xtb` sha256: lihat `source.store_sha256` pada
`data/catalog/cash-shop-offline.json`.
