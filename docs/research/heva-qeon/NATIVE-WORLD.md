# Native Qeon — terrain dan gerak pertama

Tanggal: **16 Oktober 2026**. Target: primary `HevaID.exe`, SHA-256
`8d6c0a81f006fb3a29648449991737687e866c0b15c6404c6386ccb2a795216f`.

**Hasil teramati:** client masuk tutorial row36 dan Pirke row97, menampilkan
terrain dan karakter level1. Setelah dialog tip ditutup, input panah di Pirke
menghasilkan request gerak `0x48` dan berhenti `0x46`, dengan koordinat berubah.
Paket `0x42` membangun entitas NPC pada baris `heva_NPC`; run terbaru
menampilkan NPC Pirke ber-nameplate. Ini belum simulasi server otoritatif,
gerak/AI NPC, quest, persistence, atau dua pemain.

## 1. Penyebab layar karakter tidak berpindah

Dispatcher jaringan `0x4d1c6a` memberi state UI aktif kesempatan menangani paket
sebelum handler dunia global. Pada state7, virtual `+0x28` adalah `0x5bda06`.
Untuk opcode `0x15`, ia memanggil `0x5bf3c4`, yang memeriksa:

```text
005BF3E4  mov eax,[eax+1090]     ; ID karakter pilihan pada state aktif
005BF3EA  mov ecx,[esp+4]        ; logical packet
005BF3EE  cmp eax,[ecx+6]        ; ID pada awal body spawn
005BF3F1  je 005BF414
```

Jika ID cocok, `0x5bda3c..0x5bda59` beralih ke state2 dan memanggil handler
world `0x4df197`. Replay pembanding memakai **ID22**, sedangkan daftar/buat/pilih
karakter lab memakai **ID1**. Mengganti nama saja tidak memenuhi gate ini.

Snapshot read-only membuktikan sebelum perbaikan: `application_state=7`,
`current_zone=39`, model `ground/UI/Intro/Intro`. Karena itu screenshot lama
`primary-world-entry.png` bukan bukti masuk terrain tutorial: latarnya masih
character-selection. Klaim world-render pada catatan riset lama dikoreksi.

## 2. Layout spawn Qeon bukan layout pembanding

Analisis memakai Capstone x86-32 pada dump primary:
`qeon/artifacts/boot-original-04/image.bin`, SHA-256
`2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c`.
Alamat di sini VA; offset dump = VA − `0x400000`. Tidak ada pencarian native
macet yang diulang. Shell disassembly dibatasi 10 detik.

Handler `0x4df197` mengatur cursor logical **`0x86`**, lalu membaca blok
**`0x288`** dan **`0x4f8`**, kemudian cstring melalui `0x627206`.
Helper rentang `0x627279` memajukan cursor sebesar jumlah byte yang diminta.

| Bagian | Offset body | Ukuran |
|---|---:|---:|
| Prefix fixed | 0 | 128 |
| Blok variabel A | 128 | 648 |
| Blok variabel B | 776 | 1272 |
| Nama + NUL | **2048** | panjang nama + 1 |
| Sisa | sesudah nama | daftar `u16`, kosong pada lab |

Untuk `teste`, body2054B / logical2060B. Replay sebelumnya menaruh nama di body3488
dan menyisakan data asing sebagai daftar lanjutan. Arti lengkap kedua blok
belum dipetakan; builder mengosongkannya, bukan menamai semua byte sebagai item.

`world_packets.cjs` membangun prefix baru: ID1, nama `teste`, level1, job1,
appearance default. HP80/MP60 adalah **nilai lab**, bukan rumus balance asli.
Client menampilkan HP80/230 dan MP40/40 karena batas yang dihitungnya sendiri.

### Packed position

`0x4df585..0x4df5f9` mengekstrak integer bertanda lalu mengalikan 0.01:

```text
bits  0..8   heading (9 bit, bukan langsung derajat)
bits  9..27  X signed19
bits 28..46  Z signed19
bits 47..63  Y signed17
```

Byte `00fc3e9050805a09` menghasilkan `(8062,4789,1289)`. Nilai itu juga cocok
dengan pembulatan marker `Tutorial_s` dalam MIF Qeon. Encoder menolak koordinat
pecahan/di luar range, bukan memotong diam-diam.

## 3. Paket ready `0x23` tidak boleh bodyless

`0x4e8987` dan `0x4e8995` membaca HP/MP pada logical `+8`/`+0xc`, lalu
`0x4e8f0b..0x4e8f65` melakukan tiga copy tanpa pemeriksaan panjang paket.
Ukuran yang teramati pada primary ini: 84B, 124B, dan 16B; data mulai logical
`0x29`. Total minimum varian lab: **logical265B / body259B**.

Bodyless `0x23` terdahulu membaca byte di luar pesan dan mengatur HP0. Sesudah
ID diperbaiki saja, terrain muncul tetapi dialog revive tampil. Builder baru
mengirim body lengkap berisi handle1, HP/MP, dan tiga blok nol. Foreign cooldown
ID dari pembanding tidak dibawa. Respons `0x16` memakai subtipe3 yang sudah dipetakan:
prefix9B + 130 × 24B, total3129B.

Urutan masuk dunia kini paket yang dibangun, bukan burst replay:
**`0x15` spawn → `0x16` sub3 → `0x16` sub0xe2 (daftar mall kosong) →
`0x16` sub0 (sync tas) → `0x23` ready** (sync dapat dimatikan dengan
`--no-bag-sync`; lihat bagian "Sinkron 0x16 subtipe 0" di bawah).

### Wallet gold pada `0x16` subtipe 3

Dispatch subtipe ada di `0x4dc5bc` (`movzx eax, byte ptr [ebp+6]`, jadi body+0);
subtipe 3 masuk ke `0x4dcb0a`:

| Field | Offset body | Catatan |
|---|---:|---|
| subtipe | 0 | u8 = 3 |
| gold lo | 1 | u32 low dari u64 wallet |
| gold hi | 5 | u32 high |
| 130 entri item | 9 | 0xc30 byte tanpa validasi |

Handler memanggil vtable `+0x54` (`0x48f3e5`, `SetMoney(u64)`) dengan pasangan
lo/hi, lalu menyalin blok item. `SetMoney` menyimpan wallet di character manager
`+0x1234`/`+0x1238` dan meng-**clamp** ke global `0x78c868`/`0x78c86c`. Nilai
global itu dibaca dari `system_option.xtb` baris `Server_OP_LimitGold`; kolom
yang dipakai client Qeon Indonesia di lab (INDONESIA-CS) = **300000000**
(terverifikasi pada dump run: `0x78c868` = 300000000). Karena clamp, mengirim
nilai jauh di atas batas tetap berakhir di angka maksimum tersebut.

Builder kini menulis wallet u64 itu: `buildStorageBlock({ gold })`,
`LAB_MAX_GOLD = 300000000`, dan `createFixture` memakai max gold sebagai default
(bisa ditimpa dengan `--gold N`). `world_state.observe_world` menambahkan blok
`wallet` (`gold`, `gold_lo`, `gold_hi`, `cash_candidates`) dari manager.

### Qash lewat socket: `0x01` subtipe `0xf0`

Koreksi temuan lama ("qash tidak lewat socket game"): nilai qash **memang**
datang lewat socket. Handler `0x01` (`0x4ebd95`) mencabang pada `body+0`; nilai
`0xf0` masuk ke dispatcher bersama `0x4d3623`, yang membaca **type byte di
`body+1`**:

| Type | Handler | Arti |
|---:|---|---|
| 1 | `0x4d37ca` → `0x4d3296` → `SetCashInfo 0x551241` | info saldo qash |
| `0x80`/`0x81`/`0x84` | `0x4d37b0`/`0x4d37ab`/`0x4d377f` → `0x4d3573` | hadiah/present + saldo |
| `0x82`/`0x83` | `0x4d32c6`/`0x4d32ee` | error "friend exist/not find" pada alur hadiah |
| `0xf0` | `0x4d36ab` | pesan + angka (clamp 2000) |

Body type 1: `+2` status/valid byte, `+3..6` cash u32, `+7..0xa` point u32,
`+0xb..0xe` PC-bang u32 (dipakai `0x4a7791` → label `strInvPCBangPoint` +
`char+0x5780`). `SetCashInfo` menyimpan di manager global **`0x7ada58`**:
cash `+0x28`, point `+0x2c`, total (cash+point) `+0x30`, flag valid `+0x34`;
lalu `0x55107b` memperbarui label Item Shop (`[manager+0x10]`), HUD
`strCoinCashMoney` (`0x4a76fc`) dan label inventory `strInvCashPoint`. Setelah
push diterima, store menampilkan "QASH 300,000,000" dan dialog beli menghitung
sisa saldo dari total itu. Jalur web/charge (`GACTCash`, HTTP `0x4d3xxx`) hanya
 jalur lain menuju setter yang sama.

Client juga **mengirim** permintaan qash lewat socket yang sama (sender
`0x4ed3e2`: opcode `1`, `body[0]=0xf0`, `body[1]=sub-op`, payload di `body+3`):

| Permintaan | Body | Catatan |
|---|---|---|
| saldo | `f0 01 00` | dijawab push type 1 |
| beli item | `f0 06 00 <baris u16> <harga u32>` | baris = indeks tabel `cash_store_id.xtb`; harga = kolom harga baris itu |

Bukti: sesi manual pengguna (`qeon/artifacts/interactive-20261017-130902`)
memuat sebelas permintaan beli; baris/harga yang dikirim persis cocok dengan
`cash_store_id.xtb` (mis. baris 380 `Avatar_eye_SiverMask_T2` → 6325, baris 470
`Avatar_helmet_Diver_T2` → 6900). **17 Okt 2026: server lab kini menjawab**
permintaan itu dengan pasangan frame yang sudah terverifikasi — lihat bagian
"Balasan beli qash (lab)" di bawah.

Catatan mata uang lain di inventory: `M` = medal dan `PC` = poin internet-café
(`strInvPCBangPoint`) — keduanya terpisah dari qash (medal tidak diisi paket
qash di atas; `SetCashInfo` mengisi point di `+0x2c`, sedangkan PC-bang lewat
`0x4a7791`/`char+0x5780`).

### Entri item 24 B dan slot tas

Handler yang sama (`0x4dcb0a`) menyalin 130 entri 24 B ke
`[[0x78C334]] + 0x123c` = objek **AInventory** (`+0x122f`, assert
`d:\work\heva_src\common_all\AInventory.h`) field `+0xd`. Isi blob itu:
**5 entri header halaman** (0x4f4f10/0x4f5488) lalu **125 slot tas**
(aksesor `0x4f3b64` = `object+0x85+idx*0x18`), yaitu 5 halaman × 25 slot —
cocok dengan tab I–V di jendela tas. Objek penuh AInventory 0x15f0 B =
5 header + 225 slot + 4 header; salinan penuh dipakai handler `0x4dca9e`
(234 entri).

Kunci entri (u64 LE di `+0`):

| Bit | Lebar | Arti | Bukti |
|---|---:|---|---|
| 0..5 | 6 | type/kategori (0..5; ≥6 invalid) | `0x4f3dd8` `and cl,0x3f`; `0x4f6c8b` `cmp edx,6` |
| 6..19 | 14 | contentNum = baris tabel kategori | `0x4f3dd8` `shrd edx,eax,6` + `and 0x3fff` |
| 20..51 | 32 | count (stack) | `0x4f46ef`/`0x4f4c54` mask `0xfff00000`; `0x50c410` `shld edx,eax,0x14`; `0x4f8e7f` `isStackable ? key>>20 : 1` |

Payload `+0x08/+0x10/+0x14` (disalin/dibersihkan saja) dan `+0x0c` (bukan nol =
instance unik, `0x4f4755`). Slot kosong: `key==0 && dword+4==0` (`0x4a7e97`,
`0x4b1c78`, `0x4f45e9`). Tabel kategori dibaca dari `[0x78c0e4 + type*4]`;
pengukuran runtime (`boot-primary-pirke-items-01/image.bin`) memberi
type0 weapon_new (2401 baris), type1 armor_new (2273), type2 accessory (1163),
type3 costume_id (1901), type4 = 5051 baris stackable, type5 = 851 (clone_list).
Catatan: jumlah baris type4 (5051) ≠ `heva_itemetc.xtb` hasil ekstraksi (3311);
tabel "etc" yang dipakai client Indonesia menggabungkan lebih dari satu sumber
saat load (dump hidup `item-catalog-01` memakai stride 0x7C yang sama dan
menemukan ~2732 baris bernama; baris sisanya kosong). Identitas item per baris
kini diambil dari dump hidup, bukan dari pencocokan indeks xtb.

Builder kini mengisi slot itu: `encodeItemEntry({type, content, count})`,
`buildStorageBlock({gold, items})` menaruh item mulai entri blob 5, dan CLI
menerima `--items 4:1:40,4:21:40`. `world_state.observe_world` menambah blok
`inventory` (header halaman + item non-kosong + slot + dasar bukti).

Bukti run `qeon/artifacts/boot-primary-pirke-items-01`
(evidence `ev_5052b118e339ecde134970ac25daccf9ba8ba3de0dff5b277ed55739073673cc`):
dua entri (type4 content1 count40, type4 content21 count40) tersimpan di
`world-state.json.inventory.items` slot 0/1, gold/qash tetap maksimum, tanpa
assert dan executable disk tidak berubah. **17 Okt 2026:** render jendela tas
tercapai lewat klik ikon bag — lihat bagian berikut.

### Balasan beli qash (lab)

**Kontrak balasan yang dipakai lab** untuk `01 | f0 06 00 <baris> <harga>`:

1. `0x01` subtype `0xf0` type 1 — push saldo baru (`SetCashInfo 0x551241`),
   `cash = max(saldo - harga, 0)`; point/PC-bang tetap 0.
2. `0x16` subtype 3 — blok 3129 B yang sama seperti world entry: wallet gold
   dipertahankan, entri 0..4 = header halaman (entry 0 `type4 content131` +
   dword `+8 = 0x40000` bila fixture belum punya header), item lama tetap di
   slotnya dan item yang dibeli masuk **slot tas kosong pertama** (entri blob
   5..129) dengan `value8 = count << 16`. Frame sinkron `0x16` subtipe 0
   **tidak** dikirim (assert `AItem.cpp:840`).

Kedua frame dikirim berurutan dalam satu buffer wire. Pembelian berurutan
menyimpan saldo + isi tas di server lab (`purchases.jsonl` mencatat setiap
permintaan: baris, harga, saldo sebelum/sesudah, slot, identitas item).
Harga di atas saldo → saldo dijepit ke 0, item tidak diberikan, log
`purchase_rejected` (tidak ada crash).

**Resolusi baris → item** (best effort; `server/hevalab/interactive_server.py`):
baris `cash_store_id.xtb` → kolom `아이템 ID` (indeks data 2) → nama dicari di
tabel kategori yang dipakai client → `(type, content = indeks baris 0-based)`:

| Tipe | Tabel diekstrak | Baris client terukur |
|---:|---|---:|
| 0 | `heva_weapon_new.xtb` | 2401 |
| 1 | `heva_armor_new.xtb` | 2273 |
| 2 | `heva_accessory.xtb` | 1163 |
| 3 | `heva_costume_id.xtb` | 1901 |
| 4 | `heva_itemetc.xtb` | 3311 diekstrak; tabel hidup 5051 baris (dua berkas xtb digabung saat load — ~2732 baris punya nama hidup) |

Contoh terverifikasi pada sebelas permintaan terekam: baris 380 →
`(3, 1451)`, 470 → `(3, 1268)`, 25 → `(4, 619)`, 89 → `(4, 668)`,
92 → `(4, 649)`, 177 → `(4, 581)`, 181 → `(4, 621)`, 198 → `(4, 560)`,
108 → `(4, 721)`. Dari 471 baris toko yang punya nama, 466 resolve;
5 baris (mis. 500 `Avatar_Helmet_RUGBYR_T2`) tidak ada di tabel hasil
ekstraksi mana pun → fallback `4:1` (`cu_HPPotion_Small`) + log alasan.
Kolom nama/harga ditemukan dengan nama kolom hasil pembacaan `xtbReader.ts`
(reader membuang nama kolom pertama; data baris berpasangan dengan `names[1:]`).

**Smoke server (tanpa client):** `qeon/artifacts/interactive-20261017-173834`
— mode `--server-only` pada port privat menerima replay byte-for-byte stream
`connection-2.c2s.bin` dari sesi pengguna (indeks 0..16, 11 pembelian) dan
membalas 11× pasangan frame; hasil decode `tools/s2cDecode.ts`: saldo turun
tepat sesuai jumlah harga (300.000.000 → 299.946.825) dan blob memuat 2 potion
+ 11 item pembelian di entri 7..17, tanpa frame subtipe 0. Bukti ini
**server-side**; render item di jendela tas tetap lewat klik ikon bag.

### Render jendela tas lewat klik ikon bag (tanpa `0x16` subtipe 0)

Jalur refresh yang sama `0x4b0934(0x7700a8, 0, 1)` juga dipanggil dari WndProc
ikon bag: blok notification `0x405fa2` (kasus 0 → `0x405fc8`, kasus 2 →
`0x406074`; `di` = indeks slot/key dropdown). Karena itu tombol **I** lalu
**klik ikon bag pertama** (baris 5 ikon pertama grid, pusat `(784,267)` pada
layar 1280×800) membangun baris item langsung dari entri AInventory tanpa
frame sync — tanpa assert. Dua run pembanding (fixture `--items 4:1:40,4:21:40
--no-bag-sync`, skenario `data/scenarios/world-pirke-bag-click.json`):

| Run | Header halaman 0 | Hasil |
|---|---|---|
| `bag-click-01` | `4:131:0:262144` | dua potion (count 40) tampil di grid + ikon bag-1 tersorot; 0 assert |
| `bag-click-02` | tidak ada | grid tetap kosong, ikon tidak tersorot; 0 assert |

Kontrak: header halaman 0 (Traveler's Bag `4:131`, dword `+8 = 0x40000`)
wajib agar halaman tas ada dan bisa dipilih lewat klik. Bagian ini adalah
fallback lama (klik ikon bag); sync subtipe 0 kini aman dan menjadi jalur
default — lihat bagian berikut. `buildStorageBlock`
kini memakai header itu sebagai default bila `items` tidak kosong (eksplisit
`headers: []` mengosongkan). Sisa jalur "full inventory sync"
`0x50e634`/`0x50d312` (update tanpa klik) belum dipetakan.

### Sinkron `0x16` subtipe 0: layout body dan akar assert `AItem.cpp:840` (17 Okt)

Disassembly ulang (Capstone, image `boot-original-04`) plus bukti runtime
membalik kesimpulan sesi sebelumnya: **body pembanding 1474 B sudah sesuai** dengan
pembaca default `0x4dc5f4`; assert `AItem.cpp:840` berasal dari daftar
mall/pending-item yang divalidasi di jalur sync, bukan dari body.

Layout body subtipe 0 (semua baca variabel memakai helper berkursor berbatas
`0x627279`, jadi body lebih pendek hanya mengosongkan struktur sisa):

| Offset body | Ukuran | Tujuan | Catatan |
|---:|---:|---|---|
| +0 | 9 | prefix | byte 0 = subtipe (0), 8 byte lain tak dipakai |
| +9 | 480 | `manager+0x4785` | 20 entri x 24 B; tiap entri lewat `0x4f6cc4` GetItemType (assert `AItem.cpp:51` bila invalid) + kasus subtype 0x225/0x221 |
| +489 | 480 | `manager+0x452c` | 20 entri x 24 B, salinan mentah |
| +969 | 117 | `manager+0x470c` | byte +0x472c negatif => update UI `[0x7b09e0]`/`0x5ac854` dilewati |
| +1086 | 388 | `manager+0x4965` | |
| > +1474 | - | `manager+0x4ae9`, `+0x4cb1` (25 entri), `+0x4f21`, `+0x4f44`, `+0x502e` | kursor berikutnya 1480 di luar pesan => di-zero-fill |

Bukti pemetaan: satu-satunya byte non-nol body pembanding (`ff` di +1001) mendarat
di `manager+0x472c` (blok C offset 0x20) pada dump run; `manager+0x472c` juga
terbaca `0xff` di `bag-sync-01/world-character.bin`. Setelah blok C/D, jalur
sync memanggil `0x4b02ec` (bersihkan jendela), `0x51e02c`, lalu
`0x4b0934(0x7700a8,0,1)` — refresh yang sama dengan klik ikon bag.

Akar assert: `0x51e02c` (dipanggil `0x4dc950`) dan `0x4a6d37 -> 0x4b872e`
(`0x4dc967`) mengiterasi daftar 60x24 B di `manager+0x463` (atau `+0xa03`
menurut selector). Guard `0x4b806a` melewati entri bertipe 7 (produk); setiap
entri non-kosong lain dipass ke `tagBaseItem::IsCashItem 0x4f7546`, yang
meng-assert `AItem.cpp:840 IsValidItem()` untuk key yang bukan item valid.
Di lab, daftar itu tidak pernah diinisialisasi server sehingga berisi sisa
string UI (mis. key `01ffffff7f060000` -> content 16380 >= count type1 2273) =>
assert tepat saat world entry. Frame yang menginisialisasi daftar itu adalah
**`0x16` subtipe `0xe2`** (`0x4dc9d7`: `memcpy(manager+0x463, body+1, 0x5a0)`,
blok kedua ke `manager+0xa03` bila panjang logis tepat `0xb47`).

Perbaikan lab: `buildMallList()` mengirim `0x16` subtipe `0xe2` dua blok 60
entri nol (daftar kosong) **sebelum** frame sync, dan urutan world entry jadi
`0x15 -> 0x16 sub3 -> 0x16 sub0xe2 -> 0x16 sub0 -> 0x23 -> 0x01`. Opsi
`--no-bag-sync` tetap ada; `--bag-sync-body <file.hex>` menimpa body subtipe 0.

Bukti run `qeon/artifacts/bag-sync-01` (fixture `--items 4:1:40,4:21:40`,
skenario `world-pirke-bag-open.json`, hanya tekan **I** tanpa klik ikon bag):

- `screen-final.png`: jendela Inventory terbuka dengan dua potion count 40 di
  slot baris-1 dan ikon bag-1 tersorot; world Pirke + NPC tampil; **tanpa
  dialog assert** (pembanding lama `bag-1/screen-final.png` menampilkan
  "Assertion failed! ... AItem.cpp:840 IsValidItem() && ... IsCashItem()").
- `world-state.json`: item di slot 0/1, gold/qash 300000000, cash `connected 1`;
  `world-character.bin`: `manager+0x463` dan `+0xa03` seluruhnya nol (daftar
  mall kosong), `manager+0x452c` nol, `manager+0x472c = 0xff`.
- `wine.log`: 0 baris "Assertion" (dialog assert memang tidak masuk log; bukti
  utama tetap screenshot + dump).

*Screenshot lokal: Pirke dengan tas terbuka berisi dua potion tanpa klik ikon bag.*

Fallback manual tetap: `--no-bag-sync` + tekan **I** lalu klik ikon bag
(`bag-click-01`), atau `--bag-sync-body` untuk membandingkan body lain. Sisa
ketidakpastian: arti field mall di luar tipe 7, selector `manager+0x5f49` vs
global `0x7b0300`, dan apakah server asli mengirim daftar produk (bukan kosong)
pada world entry.

### Subtipe `0x17`: refresh otomatis yang belum dipakai

Bongkar image primary (`qeon/artifacts/boot-original-04/image.bin`, base
`0x400000`) untuk subtipe berikutnya yang menyentuh jendela tas. Dispatcher
`0x4dc5bc` memetakan `body[0]` = 3→`0x4dcb0a`, 4→`0x4dcad6`,
`0x17`→`0x4dca9e`, `0xe0`→`0x4dca37`, `0xe2`→`0x4dc9d7`.

Handler `0x4dca9e` (subtipe `0x17`):

```text
0x4dca9e  mov eax, 0xc30            ; mulai di entri blob 130
0x4dcaa3  mov ecx, [0x78c334]
0x4dcaa9  lea edi, [eax+ecx+0x123c] ; dest = AInventory blob + offset
0x4dcab0  lea esi, [eax+ebp-0xc21]  ; src  = body+9 (buffer paket, offset 0xc30-0xc21=0xf)
0x4dcac2  rep movsd (6 dwords = 24 B)
0x4dcac4  jl 0x4dcaa3               ; sampai eax = 0x15f0
0x4dcac6  push 1 / push 0 / mov ecx, 0x7700a8 / call 0x4b0934  ; RefreshBagPage
```

Artinya: body = 9 byte prefix (subtipe + field lain) + **104 entri × 24 B** =
2505 byte; entri disalin ke blob AInventory 130..233 (slot tas 125..224 + 4
header ekor objek), lalu langsung memanggil refresh jendela yang sama dengan klik
ikon (`0x4b0934(0x7700a8,0,1)`). Disassembly `0x4b0934` **tidak** memanggil
`0x4f7546 IsCashItem` (assert `AItem.cpp:840`); ia memakai `0x43cc00 IsValidItem`
yang tidak meng-assert dan hanya mengisi slot UI.

Keputusan lab: **tidak dikirim**. Tiga alasan dari disassembly: (1) sumbernya
buffer paket tanpa cek panjang — body < 2505 B membaca memori di luar pesan;
(2) entri 230..233 adalah 4 header ekor AInventory yang nilainya tidak
diketahui, jadi menulis nol berisiko merusak state yang sudah benar; (3)
`0x4b0934` melakukan dereference objek jendela (`[esi+0x10]`,
`[esi+edi*4+0x2c]`, panggilan tak langsung lewat vtable `[eax+0x80]`) yang
baru terbukti aman pada jalur klik ikon (run `bag-click-01`). Eksperimen
client belum dijalankan untuk subtipe ini; klik ikon bag tetap jalur render
yang terbukti.

### Pakai item dari jendela tas (C2S `0x50`) dan balasan lab (17 Okt)

**Rantai VA (klik ganda item).** Nama script `ClickInventoryItem(iSlotNum,
iEventType)` dipetakan ke callback `0x40607d` (thunk → `0x4b21ee`); event 2
(klik ganda) masuk `0x4b1330`:

- `0x4b21ee`: guard senyap `[esi+0xd4] != 0`, modal `0x405524(0x7aff28)`,
  `[0x7727f8] != 0`, lalu `[0x7b1b65]`/`[0x7afd13]`/`[0x7b0100]`; slot absolut
  = `page([esi+8]) * 0x19 + slot`. Handler juga memeriksa flag char
  `[char+0x61d4] & 0x4000600`/`[char+0x6110] & 0x818c0000`, state aplikasi
  0xd/0xe, dan `0x4f24b8(0x7a7bd0, entry)` — semuanya gagal senyap.
- `0x4b1330`: cek `slot < 0x19`, guard `[char+0x6110] & 0x800000`, entri
  kontainer (`page*0x19+slot`); potion jatuh ke switch default
  (`0x4b191b`) → `0x4b1973`.
- `0x4b1973`: `0x4f06a0(container=3, slot=page*25+slot, 1, 0, 0)` dengan
  `ecx = 0x7a5880` (objek sender).
- `0x4f06a0` (twin `0x4f0095`): tulis proto `0x50` di `[ecx+0x12]`, panjang
  `[ecx+0x10] = 8`, `[ecx+0x16] = container` (`[ebp+8]`), `[ecx+0x17] = slot`
  (`dl = [ebp+0xc]`). Guard senyap sebelum kirim: `[char+0x61d4] & 0x4000600`
  (`0x4f06b5`) dan `[char+0x6110] & 0x818c0000` (`0x4f06c7`) → `return 1` tanpa
  paket. Container 3 → tas `[char+0x12b4]`, container 4 → cash
  `[char+0x283b]`; tipe pakai khusus menambahkan arg4/arg5 (logical len 12).

**Permintaan client (C2S `0x50`).** Body 2 B: `[0]` container (3 tas, 4 cash),
`[1]` slot. Bukti terekam: `0800500000000300` (tas slot 0, 12× pada
`interactive-20261017-203317` t≈67.97–76.14), lalu `0800500000000301` (1×) dan
`0800500000000403` (2×, cash slot 3) pada `interactive-20261017-203456`. Dua
sender `0x4f06a0`/`0x4f0095` adalah satu-satunya jalur pakai item yang
memancarkan opcode ini — jadi "klik ganda tidak bereaksi" adalah lab yang
tidak menjawab, bukan blok di client.

**Handler balasan (S2C `0x50`, `0x4e2230`).** Body
`[actorId u16][type u8][content u16][container u8][slot u8]`. `len 11` = short
form (content dipakai langsung sebagai baris itemetc); long form (dipakai lab)
mengambil entri kontainer `container + slot*0x18` → `0x4f6cc4` (kolom tipe
pakai `row+0x18`) untuk dispatch. Item tipe 4 (itemetc) dengan tipe pakai
`!= 0x200` jatuh ke `0x4e24eb` → `0x520051(charManager, content, &out)` yang
menerapkan kolom 적용능력치/수치 baris item lewat tabel efek `0x770a50`
(stride `0x68`; nomor 21 = HP, 23 = MP, nilai ditambah ke stat). **HP/MP
dihitung client**; lab cukup mengirim type/content yang benar. Contoh
`heva_itemetc.xtb`: `cu_HPPotion_Small` 아이템타입 `511` + 적용능력치 21/150;
`cu_MPPotion_Small` 23/100.

Handler `0x50` **tidak menulis kontainer**, jadi efek saja tidak mengurangi
count. Balasan lab karenanya berpasangan: efek `0x50` (body 7 B; wire 13 B)
lalu `0x16` subtipe 3 dengan count baru (40→39; count 1 → slot hilang). Slot
kosong/asing tidak dibalas (client tetap punya itemnya) dan dicatat
`use_rejected`; tiap pakai sukses dicatat `uses.jsonl`. Grid tas baru berubah
setelah refresh (klik ikon bag — subtipe 3 hanya menyalin blob); refresh
otomatis `0x50e634`/subtipe `0x17` tetap tidak dipakai dengan alasan di bagian
sebelumnya.

**Verifikasi server tanpa client.** Replay `0800500000000300` pada state
fixture dua potion count 40: slot 0 → 39 dan wire balasan ter-decode
`s2cDecode.ts` sebagai `proto=50 size=13 body=01000401000300` + `proto=16
size=3135` (subtipe 3). Round-trip wire dan tolakan slot kosong dikunci unit
test (Python + Node).

**Layout `0x54` subtipe 5 (AddItem) — konteks investigasi.** Sempat diduga
pakai terblokir karena item instance hilang; disassembly menunjukkan tidak.
Body: +0 u16 object id, +2 u8 subtipe, +3 u16 slot, +5 entri 24 B (layout sama
dengan bagian "Entri item 24 B dan slot tas"). Subtipe 5
(`0x4f45d7`, AddItem) menaruh entri ke kontainer cash `[char+0x2836]` bila
`IsCashItem` (baris `row+0x16`) atau tas `[char+0x122f]`, lalu refresh jendela
tas `0x4b01b4`, dengan pesan `STRID_ITEM_GET`; subtipe 1–4 memakai
`STRID_ITEM_DISAPPEAR`/`NO_OWNERSHIP`/`HAVE_NOT_ITEM`/`CANT_PICK_UP_ITEM`.
Byte `+0xc` entri = instance unik: 0 = bisa merge (`0x4f4755`), non-nol =
tidak bisa merge — **tidak wajib** untuk pakai, jadi jalur penyerahan item
(beli/AddItem) tidak perlu diubah. Koreksi (17 Okt, disassembly ulang):
`0x16` subtipe 4 = salinan kontainer cash **125 entri** (bukan 200), lihat
bagian berikut.

### Kantung cash (container 4) dan penyerahan item beli (17 Okt)

**Rantai container 3 vs 4 — dari mana nilainya.** Nilai `container` pada C2S
`0x50` **bukan** ditentukan tab aktif atau sifat item saat pakai, melainkan
per-call-site: jendela tas selalu mengirim 3, jendela/klik yang menyentuh
kontainer cash selalu mengirim 4.

| VA | Peran |
|---|---|
| `0x4b1330` | callback klik ganda jendela tas; ambil entri `[char+0x12b4]` untuk `page*25+slot` |
| `0x4b13d5` | `call 0x4f7546` = `tagBaseItem::IsCashItem(entry)`; `je 0x4b13f9` bila bukan cash |
| `0x4b191b`/`0x4b1973` | default switch: `0x4f06a0(3, absSlot, 1, 0, 0)` (container 3) |
| `0x4a7900` | jalur item cash: entry `3 → [char+0x12b4]`, `4 → [char+0x283b]`; ujungnya `0x4a8e55` `0x4f06a0(4, slot, 1, 0, 0)` |
| `0x4f06a0` | sender: proto `0x50`, `[ecx+0x10]=8`, `[ecx+0x16]=container`, `[ecx+0x17]=dl (slot)`, lalu pilih kontainer `0x4f0707` (4→`+0x283b`) / `0x4f071f` (3→`+0x12b4`); guard senyap `[char+0x61d4]&0x4000600` / `[char+0x6110]&0x818c0000` |
| `0x564383` (dipanggil `0x5cc658`) | use dari daftar cash: `0x4f6cc4(entry) == 0x226` lalu `0x4f06a0(4, word[esi+4], 0, 4, arg)` |
| `0x569c90` | `onClick` jendela cash: `arg2 == 4`, `0x4f06a0(4, slot, 1, 0, 0)` |
| `0x4e22c5` / `0x4e22e4` | handler S2C `0x50`: container 4→entri `+0x283b` + objek `+0x2836`; 3→`+0x12b4`/`+0x122f` |

Konsekuensinya: pada run pengguna `interactive-20261017-222911` item cash
(panda) yang lab taruh di **slot tas 2** diklik sebagai **container 4 slot 2**
(`0c0050000000040204020000`, 3×) — slot yang dikirim adalah indeks yang
ditampilkan jendela yang diklik, dan handler balasan membaca entri kontainer
**yang dinamai frame** (`0x4e2300 call 0x4f6cc4`) lalu menyalin entri post-use
ke slot yang sama (`0x4f453e`). Jadi entri di slot itu harus valid di client,
jika tidak dispatch tipe pakai membaca key kosong.

**Kontrak balasan lab container 4** (dipakai `interactive_server.py`, sejak
perbaikan kontainer tunggal 18 Okt):

1. efek `0x50` body 31 B: `[actorId u16][type u8][content u16][container=4 u8]
   [slot u8][entri 24 B post-use]` (entri nol = slot dihapus);
2. `0x16` subtipe 4 — state pasca-pakai (125 entri, `[char+0x283b]`, + rebuild
   jendela cash `0x4a6d37`);
3. **tidak ada** pre-state/self-heal dan **tidak ada** subtipe 3 untuk pakai
   biasa dari cash: item hanya ada di kontainer 4, jadi lookup client sudah
   menemukan barisnya. Pengecualian: pakai page-item dari cash tetap mengirim
   blob tas karena header halaman (bukan item) hidup di sana.

Catatan historis: kontrak lama menyalin item cash ke slot tas yang sama
(mirror indeks) dan mengirim subtype 4 pra-pakai + subtype 3; salinan itu
menyebabkan item yang sama dirender di kedua tab dan sudah dihapus.

**Layout `0x16` subtipe 4 (`0x4dcad6`).** `memcpy` berulang 6 dword: 125 entri ×
24 B dari **body+9** ke `[[0x78C334]]+0x283b` (`eax` naik 0x18 sampai `0xbb8`),
tanpa wallet dan **tanpa header halaman** (entri i = slot cash i). Penutupnya:
`0x4a6d37(ecx=0x76ff18, push 1)` = rebuild baris jendela cash (iterasi
`[char+0x110f]` dan `[char+0x283b]`), lalu `0x4b872e` = validator daftar
mall/pending `manager+0x463`/`+0xa03` (assert `AItem.cpp:840` bila daftar berisi
key invalid) — karena itu subtipe 4 **hanya aman setelah `0x16` subtipe `0xe2`
mengosongkan daftar mall** (urutan world entry lab: `0x15 → sub3 → sub0xe2 →
sub4 → sub0 → 0x23 → 0x01`).

**Penyerahan item beli (akuisisi asli `0x54` subtipe 5).** `0x4e9905` bercabang
pada `[ebx+8]`: subtipe 5 (dan 0) masuk `0x4e9966`; di `0x4e9b10`
`cmp byte [ebx+8], 5`, entry = `[ebx+0xb]` (body+5), slot = word `[ebx+9]`
(body+3), lalu `call 0x4f7546` (`IsCashItem`): bila cash → `AddItem(container
[char+0x2836], slot, entry)` + refresh jendela cash `0x76ff18` via `0x4b01b4`;
bila tidak → `AddItem([char+0x122f], slot, entry)` + refresh jendela tas
`0x7700a8`; keduanya dengan notifikasi `0x4a1643` (`STRID_ITEM_GET`). Body+0
(u16 object id) **tidak dibaca** di jalur subtipe 5 (`[ebx+6]` hanya dibaca di
subtipe 1/2), jadi jalur ini tidak butuh state tambahan. Lab memakai ini sebagai
delivery default (`--item-delivery additem`); mode `blob` mengirim pasangan
`0x01` saldo + `0x16` subtipe 4 (cash) / subtipe 3 (biasa) untuk penempatan yang
ditentukan lab. Kontainer ditentukan flag client: byte baris `+0x16` yang
dibaca `IsCashItem 0x4f7546`. Lab memakai katalog hasil dump tabel hidup
(`server/hevalab/labserver/common/item_container.py` → `data/catalog/item-catalog.json`) dengan
aturan offline berurutan — lihat bagian "Katalog item hasil dump tabel hidup"
dan ITEM-CATALOG.md §6. 471 baris toko semuanya item Spesial (5 baris mall-only
lewat aturan `store`), dan 3 baris ber-prefix `CASH_` yang byte `+0x16`-nya 0
tetap Umum; heuristik nama/ikon lama sudah dihapus 18 Okt.
Item stackable
(`중첩 갯수` > 1) merge seperti AddItem; kontainer penuh → `purchase_rejected`.

**Bukti replay tanpa client** (`--replay`, run `interactive-20261017-cash-01`
additem dan `-cash-02` blob, sumber `interactive-20261017-222911/
connection-2.c2s.bin`): dua pembelian masuk slot 2/3 (`CASH_Avatar_body_panda_T2`
→ `cash slot 2`, `CASH_Bag2_etc` → `cash slot 3`; saldo 300.000.000 →
299.974.550), lalu klik `container 4 slot 2` **dipakai**: `uses.jsonl`
`{"kind":"use","container":4,"slot":2,"count_before":1,"count_after":0,
"removed":true,"reply_bytes":6187}`; balasan (decode `s2cDecode.ts`) =
`proto=80 body=31` (`01 00 | 03 | 6b 04 | 04 | 02 | entry nol`) + `proto=22
body=3009` subtipe 4 + `proto=22 body=3129` subtipe 3; pembelian additem =
`proto=1 body=15` (`f0 01 01 a2 56 e1 11` = 299.980.450) + `proto=84 body=29`
`00 00 05 02 <entry c3 1a 11…>` (subtype 5, slot 2). Dua klik berikutnya
`use_rejected` "empty slot" karena item count 1 sudah habis — benar.

Sisa ketidakpastian: kelas assert runtime subtipe 4 pada client hidup belum
diuji ulang (probe client butuh port 50000 dari transfer response terekam),
apakah client benar-benar me-render item cash di tab Spesial pada pemeriksaan ini
belum difoto ulang, dan apakah client memilih kontainer yang sama dengan
klasifikasi lab (byte `+0x16` tabel hidup) untuk item tipe 4.

### Pakai item Spesial: C2S `0x51` + klik ganda yang benar (18 Okt)

**Pertanyaan pengguna** ("klik ganda item hasil beli di tab Spesial tidak
menghasilkan apa pun") ternyata dua masalah terpisah: request client memang
keluar untuk sebagian item, tetapi **opcode-nya `0x51`**, yang tidak pernah
dijawab lab; dan probe otomatis sebelumnya tidak pernah benar-benar melakukan
klik ganda.

**Sender C2S `0x51` (`0x4f0f76`, sub-fungsi `0x4f1200`).** Argumen stack
(`ret 0x14`) dipetakan ke body 8 byte:

```text
body[0] = arg1 = container   (3 = tas [char+0x12b4], 4 = kantung cash [char+0x283b],
                              1/6/7/0xe/0x13/0x16… = kontainer UI lain)
body[1] = arg3 = cmd         (operasi; nilai teramati 2, 4, 5, 7, 0xd, 0xe, 0xff, 0x13)
body[2] = arg2 = slot        (indeks slot di kontainer itu)
body[3] = arg4               (argumen u8; mis. indeks halaman/kandidat)
body[4..7] = arg5 u32        (0 atau -1)
```

Bukti frame (decoded penuh, `frames-<conn>.jsonl`):

| Frame | Asal | Item |
|---|---|---|
| `0e00510000000404020100000000` | sesi pengguna `interactive-20261018-003211` t=70.69 | `CASH_Avatar_helmet_Cowboy_indi_T2` (cash slot 2), cmd 4, arg4 1 |
| `0e00510000000402010100000000` …`0104` (4×) | probe `cash-use-2` t=63.84, `cash-use-3`/`cash-use-4` | `CASH_Bag1_etc` (cash slot 1/0), cmd 2, arg4 1..4 |
| `0800500000000401` | probe `cash-use-4` t=61.37 | `CASH_Scroll_EXPUPS3D_02` (cash slot 1) → **0x50 biasa** |

Jadi: item cash di kantung Spesial **tidak selalu** memakai `0x50`. Voucher EXP
mengirim `0x50 [04][slot]` (jalur `0x4b13d5`/`0x4f06a0` yang lama), sedangkan
item ekspansi tas (`use-type` `0x209`, baris `+0x18`) masuk jalur
`0x4a7e77`–`0x4a7f1a`: `0x4f7ac2(entry, 0x209)` → memindai slot halaman tas yang
kosong → satu `0x51(container 4, cmd 2, slot, arg4 = indeks halaman)` **per
halaman kosong** (karena itu 4 frame dalam satu klik ganda). Costume
(`use-type` `0x19b`/`0x19c`) tidak mengirim apa pun di probe (kedua tab) —
tetapi sesi pengguna menunjukkan `cmd 4` muncul untuk costume yang diserahkan
lewat AddItem, jadi jalur itu ada dan ikut ditangani lab.

**Balasan lab.** `interactive_server.py` memperlakukan `0x51` container 3/4
sebagai *pakai slot itu*: konsumsi 1, lalu balas seperti jalur `0x50` (efek
`0x50` 31 B + `0x16` subtipe 4 + subtipe 3) dan catat `uses.jsonl` dengan field
`opcode`/`cmd`/`arg4`/`arg5`. Self-heal dari peta tas **dimatikan untuk `0x51`**
(kalau tidak, tiga frame sisa dari satu klik KaiBag ikut mengonsumsi item tas
yang kebetulan seindeks — terlihat di run `cash-use-4`: HP potion 40→37 masuk ke
slot cash 0). Jalur `0x50` tetap memakai self-heal lama (klik dari jendela tas).

**Bukti client hidup** (probe `cash-use-3`/`cash-use-4`, fixture + `--shop`):
KaiBag di slot 0 Spesial (0x51 cmd 2) **hilang dari grid** setelah balasan lab
(`screen-action-26-before.png` run 3), voucher EXP (0x50 `04 01`) juga hilang,
dan potion tas count 40 → **39** tampil di grid Umum (`screen-final.png` run 3) —
jadi handler efek `0x50` client menerima balasan container 4 pada client hidup
(bukan hanya replay). Run 4 (fixture AddItem + bug self-heal) memperlihatkan
client setia menulis balasan lab ke slot cash — bukti dua arah.

**Klik ganda di probe: temuan alat.** Setiap aksi probe memakan ~0.9 s
(snapshot + `windowfocus --sync` + klik), jadi dua aksi `click` terpisah pada
0.3 s selalu ~0.9 s — di luar jendela double-click client, sehingga klik ganda
tidak pernah terjadi (run `use-potion-1` dan `cash-use-1/2` awal). Aksi `click`
kini menerima `"repeat"` (1..4) dan `"delay_ms"` (1..500) dan mengirimnya dalam
**satu** pemanggilan `xdotool click --repeat N --delay D 1`
(`data/scenarios/world-pirke-cash-use.json`, `0e0051…` di
`qeon/artifacts/cash-use-2/frames-2.jsonl` adalah bukti pertama klik ganda
otomatis yang benar-benar sampai ke client).

**Log frame c2s yang bisa dibaca.** `FrameLog` (`server/hevalab/labserver/common/fixture_peer.py`)
menulis `frames-<conn>.jsonl` — satu objek JSON per frame decoded
(`connection`, `opcode`, `opcode_hex`, `body_hex`, `logical_hex`, `wire_bytes`).
`boot_probe.py` (mode `--decoded-replies`) dan `interactive_server.py` (sesi
manual + `--replay`) memakainya; server juga mencetak baris ringkas untuk opcode
`0x01`/`0x50`/`0x51` supaya pengguna bisa melihat "klik saya sampai ke lab atau
tidak" dari terminal. Fixture yang membawa frame `0x54` subtipe 5 (AddItem)
sekarang ikut mengisi state lab (`initial_shopping_state` → `QashShop.additems`)
supaya fixture bisa mereproduksi pembelian asli + klik sesudahnya.

Sisa ketidakpastian: arti tiap `cmd` `0x51` (2 vs 4 vs lainnya) belum pasti —
lab menjawab semuanya sebagai "pakai", dan tugas berikutnya adalah memetakan
cmd dari sesi pengguna berikutnya; apakah item Spesial yang *bukan* di slot
cash-container (mis. pesan AddItem gagal) tetap bisa dipakai; dan perilaku
assert runtime untuk subtipe 4 pada client hidup sudah tidak menjadi blocker
(terbukti aman di `cash-use-3`/`cash-use-4`).

### Satu kontainer per item (18 Okt)

Byte `+0x16` baris item (`tagBaseItem::IsCashItem 0x4f7546`) adalah satu-satunya
penentu kantung: `1` → kontainer cash/Spesial 4 (`[char+0x283b]`, blob `0x16`
subtipe 4), `0` → tas/Umum 3 (`[char+0x12b4]`, blob subtipe 3). Client tidak
pernah menyalin item antar-kontainer, dan handler pakai (`0x4e2230`) menulis
balik entri hanya ke kontainer yang dinamai frame. Lab karena itu tidak lagi
memelihara salinan mirror same-index: `QashShop.slots` dan `QashShop.cash_slots`
independen, `grant_item`/AddItem menempatkan item di satu mapa, dan balasan
pakai/pindah/equip/drop hanya membawa blob kontainer itu (page-use dari cash
tetap membawa blob tas karena header halaman hidup di sana). Bukti hidup:
`qeon/artifacts/single-container-a-02` (Kai Bag hanya di tab Spesial, Umum
kosong) dan `single-container-a-04` (`uses.jsonl` `bag_page` container 4 slot 0
→ halaman I baru + 20 slot di Umum, item hilang dari Spesial).

### Drop ke tanah (18 Okt)

**Permintaan client.** Dua fungsi mengirim operasi yang sama setelah dialog
konfirmasi "item yang telah dibuang tidak dapat dikembalikan":

| VA | Peran |
|---|---|
| `0x4b06e4` | drop dari jendela tas: slot `[esi+0xd0]`, entri `[char+0x12b4+slot*0x18]` |
| `0x4a68a9` | drop dari jendela Spesial: slot `[esi+0xbc]`, entri `[char+0x283b+slot*0x18]` |
| `0x4f0f76` | sender `0x51`: body `[container][cmd=0xff][slot][arg4=0xff][arg5 u32=0]` |

Setelah mengirim, client memeriksa `IsEnableDrop` (`0x4f7ac2` use-type `0x20a`,
tas juga menerima `0x20e`) dan hanya bila lolos mengosongkan entri lokalnya.
Jadi server harus memutuskan sendiri; lab menghapus seluruh stack. Bukti frame
asli: `interactive-20261018-065332` t=136.986 `03 ff 34 ff 00000000` (tas slot
52); probe `single-container-b-drop-03` t≈61 `03 ff 00 ff 00000000` (tas slot 0,
Wooden dagger), `drops.jsonl` mencatat `kind:"drop"`, `count:1`, `removed:true`.

**Spawn item tanah.** S2C `0x44` (index tabel byte `0x1b` → stub `0x4d1d5b`)
memanggil handler `0x4d98da`, yang meneruskan ke `AObjManager::CreateItem
0x48982e`; S2C `0x4e` adalah varian batch (`0x4dcbd0`, prefix 8 B + N record
`0x26` B). Body `0x44` yang dibaca handler (40 B):

| Offset | Isi |
|---:|---|
| `+0..7` | posisi packed 8 B, format sama dengan `0x15`/`0x42` |
| `+8..31` | entri AInventory 24 B (wajib lolos `0x43cc00 IsValidItem`) |
| `+0x20` | u16 object id; `CreateItem` menghapus objek lama dengan id itu |
| `+0x22` | u32 di objek `+0xfc` — **hipotesis id pemilik pelempehan** (client membandingkan dengan `char+0x66a8`); lab kirim `LAB_PLAYER_WORLD_ID` |
| `+0x26` | u16 di objek `+0x100`; capture server pembanding asli (`src/res/tutorialBurst.json`, 5 frame) memakai id 2501+ urut, u32 `0x13`, u16 `0` |

Lab mengirim `0x44` di posisi packed terakhir dari C2S `0x4e` (8 B; contoh
`00a27f903a02c90a` = 16337,5522,9129). **Status bukti:** dirender client —
run `interactive-20261018-143848`, screenshot pengguna dengan dua potion di
tanah. S2C `0x45` = despawn (body = daftar u16 id; `0x4d9b8d`). Loot:
**C2S `0x54` body = u16 object id** → lab kirim `0x45` + AddItem (`0x54`
subtipe 5) + blob kontainer asal. Semantik cmd `0x51` (dipastikan pengguna,
18 Okt): **cmd `0xff`+arg4 `0xff` = lempar ke tong sampah = delete
permanen** (tanpa `0x44`); **cmd `5` = drop ke tanah** dengan `arg5` =
jumlah yang dibawa cursor (0 = seluruh stack); `arg4` lain tidak disentuh.
Unknown: konfirmasi visual tanda hijau milik pemain; loot antar pemain.

### Katalog item hasil dump tabel hidup (17 Okt)

Byte yang menentukan kantung **tidak perlu ditebak lagi**: flag itu dibaca dari
tabel hidup dan sudah didump. `tagBaseItem::IsCashItem 0x4f7546` (disassembly
ulang) menetapkan kontraknya:

```text
0x4f75b9  mov  eax,[edi+0x14]        ; records     (table = [0x78c0e4 + type*4])
0x4f75bc  imul esi,esi,0x7c          ; stride 0x7c untuk SEMUA type 0..5
0x4f75bf  mov  al,[esi+eax*1+0x16]   ; flag cash = byte row+0x16
```

Jadi `imul ...,0x7c` adalah stride baris yang otoritatif (asumsi lama `0x68`
untuk tipe 4 salah dan sudah dibuang). Call site `0x4b13d5` memakai
`test al,al; je` → **byte nonzero = item cash (kantung Spesial/container 4),
nol = Umum (container 3)**; byte itu hanya bernilai 0/1 pada seluruh 13.640
baris hidup.

Dump lengkap (probe `qeon/artifacts/item-catalog-01`, observasi `item_catalog`
di `tools/research/world_state.py` via `boot_probe.py --item-catalog`):

- `<type>.rows.bin` — baris mentah seluruh tabel (count × 0x7C).
- `item-catalog-raw.json` — per baris: nomor, flag `+0x16`, 8 dword pertama,
  nama hasil resolusi pointer + offset field-nya.
- `data/catalog/item-catalog.json` — katalog bersih `{c, id, cash}` per type.
- `data/catalog/cash-shop-catalog.json` — 471 baris `cash_store_id.xtb`
  dipetakan nama (case-insensitive) ke katalog.
- `data/catalog/item-catalog-validation.json` — hasil cek silang.

Isi 13.640 baris hidup: type0 2401 (1336 bernama, 0 cash), type1 2273 (1486,
0), type2 1163 (936, 0), type3 1901 (1249 bernama, **semua bernama cash**;
total 1260 baris cash, 11 di antaranya belum bernama), type4 5051 (2732, 386
cash), type5 851 (607, 0). Baris tanpa nama hampir semuanya baris kosong
(head delapan dword nol); resolusi nama memakai 16 dword pertama sesuai
kontrak probe, jadi baris dengan pointer nama di luar 0x40 tetap "unnamed"
(mis. 11 baris type3 di 109–112/728/… yang tetap terbaca cash).

Cek silang terhadap kasus yang sudah diketahui:

| Item | Bukti | Hasil |
|---|---|---|
| `(4,1)` `cu_HPPotion_Small` | xtb row 1 | Umum (cash 0) |
| `(4,21)` `cu_MPPotion_Small` | xtb row 21 | Umum (cash 0) |
| `(4,131)` `bg_ShabbyBag` | xtb row 131 | **Umum (cash 0)** — asumsi lama "header tas = cash" tidak berlaku |
| `(4,619)` `CASH_Bag2_etc` | beli user, cash slot 3 | Spesial (cash 1) |
| `(3,1131)` `CASH_Avatar_body_panda_T2` | beli user, cash slot 2 | Spesial (cash 1) |
| `(4,394)` `Gb_GoldenMarble_C` | baris hidup | Spesial (cash 1) |

Temuan penting: klasifikasi tidak bisa ditebak dari nama. Prefix `CASH_`
**tidak selalu** cash (3 pengecualian: `CASH_SkillPiontBook_etc` 591,
`CASH_Pack_Item2_etc` 595, `CASH_Pack_Item1_etc` 596 semuanya cash 0), dan
`bg_ShabbyBag`/`bg_SmallBag`/`bg_StarBag` (bag dasar, dipakai lab sebagai
header halaman) ternyata **Umum**, sedangkan `bg_EventTW01_Bag*` cash 1. Satu
id xtb juga bisa memuat dua baris hidup (`CASH_RepairKit_etc` → content 601
untuk varian 5/10 buah).

Semua 471 baris toko (406 id unik) yang punya nama kini resolve ke katalog
hidup (sebelumnya best-effort 466, 5 fallback): 289 baris type3 + 182 baris
type4, **semua cash 1** — seluruh isi `cash_store_id.xtb` memang item Spesial.
`interactive_server.py` kini memakai katalog ini lewat `item_container.py`
(18 Okt) sebagai sumber klasifikasi; heuristik nama/ikon lama sudah dihapus.

## 4. Entity spawn `0x42` — NPC Pirke

Handler `0x4ddda4` mencari objek berdasarkan id (`0x4120a0`); bila belum ada,
`0x48819e` membuat objek lewat factory `0x4fd426`. Body `0x42` 55B:

| Field | Offset body | Catatan |
|---|---:|---|
| world id | 0 | unik; registry `world+0x802c+id*2 → slot`, `world+0x24+slot*4 → objek` |
| packed position | 2 | format sama dengan `0x15` |
| word interaksi | 0xa | 0 pada body pembanding |
| word konstanta | 0xc | 220 pada body pembanding |
| flag | 0xe | 0 |
| konstanta | 0x10/0x14/0x18 | 100000 / 100000 / 1 pada body pembanding |
| packed position kedua | 0x29 | sama dengan posisi pertama pada body pembanding |
| baris `heva_NPC` | 0x31 | u16; indeks baris tabel `heva_NPC` |
| sisa | 0x33 | 0 |

Koreksi temuan lama: `0x3f` (`0x4d9a63 → 0x4896ad → 0x508df0`) **bukan** spawn
NPC melainkan objek scene/device. Manager `0x78C364` menyimpan 1066 baris
`0xa4` berisi path `ground/…PBM`; indeks MIF NPC (mis. 2253) selalu ditolak di
sana. Tabel creature yang benar ada di manager `0x78C33C`: count `+0x10` = 3501
(persis jumlah baris `heva_NPC`), tabel `+0x14`, stride `0xc8`; factory membaca
word `+0x70` per baris.

Bukti run `qeon/artifacts/pirke-entity-run-01` (fixture katalog MIF + 3 NPC uji
di dekat pemain):

- `world-state.json`: 64 id (2000–2063) terdaftar di `entity_registry` dengan
  objek vtable `0x6e9a3c`, di samping id1 pemain; `creature_templates.count`
  = 3501; dump `world-npc-template-table.bin` (1066 baris device) sebagai
  pembanding;
- screenshot: NPC uji menampilkan model dan nameplate judul+nama
  (Eikar "General Merchant", Kamir "Armor Merchant", returnstone "Town Stone"),
  dan setelah berjalan NPC katalog MIF ikut tampil (Town Stone, Wood Elf Male,
  Teleporter/Kai).

Katalog 64 NPC: `data/catalog/pirke-npcs.json`, dibangun dari section
`[NPC/MOB]` MIF (`7558516c…`); field kedua baris = baris `heva_NPC`. Builder
mengirim satu `0x42` per NPC dengan world id 2000+seq. Fixture
`data/fixtures/world-pirke-npc.json` berisi `0x15`, `0x16`, `0x23`, `0x01`
(push qash), lalu 64× `0x42` (sha256
`c1d4ff39e02d10412317ea63c7d688cbf05ef3d55b876fa4a70abd5937825bd3`, wallet gold
dan qash maksimum).
Heading MIF (derajat) dipetakan ke 9 bit sebagai pilihan lab; world id dan
konstanta interaksi belum dipetakan ke arti aslinya.

## 5. Zona dari aset Qeon

Katalog: `data/catalog/scenes.json`. Sumber DB1 baseline telah diperiksa sebelumnya;
pemeriksaan lanjutan membaca payload terpilih dari salinan kerja, dengan CRC/ukuran
dan hash tabel. Kedua tabel zone mempunyai306 row, zero-based.

| Row | ZONE ID | Musik tabel | Marker kandidat masuk |
|---:|---|---|---|
| 36 | `tutorial_map` | `Tutori.ogg` | `Tutorial_s`: `(8062.04,4788.55,1288.90)` |
| 97 | `Pi_Pirk_Town` | `Pirke_village.ogg` | `PirkeTown_S`: `(16337.97,5522.35,9129.04)` |
| 4 | `Chico_Beach03` | `M_BEACH2.ogg` | Bukan Pirke |

Hash, nama MIF, offset marker, dan koordinat sebelum pembulatan disimpan dalam
katalog. Marker adalah kandidat spawn dari aset; bukan bukti aturan server asli.
UI Qeon pada row97 menampilkan nama **Santiago Village**. Musik baru referensi
tabel: opsi audio pada salinan kerja mati, sehingga pemutaran belum dibuktikan.

## 6. Eksperimen dan evidence

Semua run memakai prefix proyek, Xvfb serta loopback dalam bwrap. Tiga wrapper
startup diberi return sukses **di RAM**, sama dengan boot sebelumnya; tidak ada
patch gameplay baru. Hash executable disk sebelum/sesudah run cocok.

| Run di `qeon/artifacts/` | Perbedaan / hasil | Evidence REA |
|---|---|---|
| `boot-primary-native-layout-01` | Ditolak validator skenario: timeout90 > durasi80; game belum dijalankan | `ev_d95c247398264cc601072189bb8c490f6c2477ea1d30319081d55b3d9c52d259` |
| `boot-primary-native-layout-02` | Nama layout native, ID tetap22; tetap layar karakter | `ev_e44dcb2b57b5e325c21a8140dc89f84b3b0c585680e6168f544a119366328e11` |
| `boot-primary-world-state-01` | Observer baru: state7 / zone39; membatasi diagnosis ke state nyata | `ev_d092b8f2d7458171d87f871e6bcc3bbc63cdaaf4c3195851b106af2eacb2266a` |
| `boot-primary-world-id-01` | Hanya ID diperbaiki dari varian native-layout: state2 / zone36; terrain tampil, HP0 | `ev_4fe04a5e5a80f5135333981ef88c04df7f044c777b40a139c6eebf75447b9044` |
| `boot-primary-native-play-01` | Builder penuh: level1, HP80, terrain tutorial; panah/End belum menghasilkan gerak/SKIP | `ev_cd653a1b98d6ce13951fd563c620651899b64aa69d4c4fcb0ba184c013e3ee79` |
| `boot-primary-pirke-01` | State2 / zone97, terrain Pirke; tip Operasi Dasar masih modal | `ev_4531ef26064c770dee04b46cc3dd9418507332ad9596304710a7c9912b7cb3c5` |
| `boot-primary-pirke-input-01` | Tip ditutup klik X `(831,277)`; panah menghasilkan `0x48` lalu `0x46` | `ev_8d46838261e2dc451e95ec28e03755678e2e7825bf10cabf670bb895ae44125d` |

Gerak run terakhir, coordinate units sebelum skala0.01:

```text
t44.562  C2S 0x4e  (16337,5522,9129), heading0  ; posisi awal / koreksi
t55.712  C2S 0x48  (16337,5522,9129), heading270
t58.782  C2S 0x46  (14957,5513,9129), heading270
```

Ini membuktikan input/gerak **client**, belum validasi collision/speed atau
broadcast server. Tekan X/C belum menghasilkan bukti attack/jump. Skenario
menahan tombol panah tiga detik dan selalu melepasnya; aksi hanya pada display
privat, bukan desktop pengguna.

Snapshot ringkas portable ada di `world-runtime-manifest.json`. Process sampling
dapat melewatkan proses singkat; host environment tidak seluruhnya direkam.
Byte/decoded request berasal dari probe. Rendered
terminal run native-layout02 terpotong, tetapi summary/screenshot lokal utuh.

Run NPC (17 Okt 2026) belum dibundel ke REA; bukti utama ada di folder run:

| Run | Hasil | Bukti |
|---|---|---|
| `pirke-npc-run-01` | Replay 0x3f (1066 baris device) ke MIF index 2253: tidak ada NPC; mengarahkan koreksi ke tabel creature | `world-state.json` (count device 1066; tidak ada entitas 2000+) |
| `pirke-npc-feet-run-03` | Dump nama baris device dan tabel creature; count creature 3501 | `world-npc-names.json`, `world-state.json` |
| `pirke-entity-run-01` | `0x42` katalog MIF: 64 entitas terdaftar + NPC tampil ber-nameplate | `world-state.json` (`entity_registry`), `screen-final.png` |

*Screenshot lokal: Tutorial native Qeon.*
*Screenshot lokal: Pirke setelah tip ditutup dan input gerak.*
*Screenshot lokal: NPC Pirke tampil: Town Stone, Wood Elf Male, Teleporter/Kai.*
*Screenshot lokal: Nameplate NPC uji di dekat pemain: Eikar, Kamir, Town Stone.*

## 7. Reproduksi dan batas milestone

Jalur manual sekarang default ke Pirke agar tidak bergantung pada SKIP tutorial:

```sh
python3 -B server/hevalab/interactive_server.py
```

HEVA → Hubungkan → CH-01 → Hubungkan → Buat → nama tepat `teste`, default
appearance → Check → Buat → pilih `teste` → Mulai. Tutup tip melalui X,
lalu gunakan panah. Untuk uji beli qash: buka Item Shop, pilih item, dan klik
beli; saldo di dialog ikut turun, item masuk ke kontainernya (Umum atau
Spesial, sesuai `IsCashItem`). Render item di
grid: tekan **I** — fixture bawaan kini mengirim `0x16` subtipe `0xe2` (daftar
mall kosong) lalu subtipe 0 sehingga baris item langsung dibangun; klik ikon
bag pertama (mis. `(784,267)` pada layar 1280×800) tetap tersedia sebagai
fallback bila memakai fixture `--no-bag-sync`. Balasan beli (subtipe 3) sendiri
hanya menyalin blob, jadi item baru terlihat setelah refresh (sync world entry
atau klik ikon bag).

Untuk uji pakai item: dengan tas terbuka, **klik ganda** potion di slot tas.
Lab membalas efek `0x50` + blob subtipe 3: HP/MP naik sesuai baris item
(`cu_HPPotion_Small` +150 HP, `cu_MPPotion_Small` +100 MP) dan state server
menyusutkan count (40→39; count 1 → slot hilang); bila grid masih menampilkan
count lama, klik ikon bag pertama untuk refresh (subtipe 3 tidak memanggil
refresh jendela). Tiap pakai tercatat di `uses.jsonl` pada folder run server;
slot kosong/asing dijawab senyap dan dicatat `use_rejected`.

Jangan menjalankan responder lain pada port 50000 atau
dua client pada prefix Qeon yang sama. Interaktif memakai desktop/loopback host;
namespace/display privat hanya berlaku untuk probe otomatis.

```sh
timeout 110s bash apps/boot-primary.sh \
  --out "$PWD/qeon/artifacts/pirke-new-run" --duration 80 --lab-startup \
  --world-state --decoded-replies "$PWD/data/fixtures/world-pirke-npc.json" \
  --ui-actions "$PWD/data/scenarios/world-pirke-move.json"
```

Output harus baru. Untuk menghasilkan ulang fixture ke path baru:

```sh
node -r ts-node/register/transpile-only server/hevalab/common/world_packets.cjs \
  --out qeon/artifacts/world-pirke-npc-rebuilt.json --scene pirke
```

Verifikasi: **86 Python + 260 Node = 346 tes lulus**, Ruff lulus. Meliputi
framing/checksum fixture, ID gate, posisi signed/bounds, layout nama, panjang
ready, wallet u64, push qash (`0x01` subtipe `0xf0`), entri item AInventory
(key type/content/count, header halaman default untuk room ber-item, penempatan
mulai entri blob 5), layout body sync subtipe 0 + daftar mall subtipe `0xe2`,
permintaan beli qash (`f0 06 00 <baris> <harga>`), balasan
beli (saldo baru + blok subtipe 3 dengan item di slot kosong pertama, tolakan
saldo kurang, round-trip wire), resolver `cash_store_id.xtb` → baris tabel item
(fallback `4:1` + alasan), state saldo/tas server lab, **permintaan pakai item
(C2S `0x50` `[container][slot]` termasuk frame asli `0300`/`0301`/`0403` dan
tolakan slot kosong), konsumsi stack 40→39/1→hilang, balasan pakai (efek
`0x50` + blob subtipe 3, round-trip wire, cabang worker `kind: "use"`)**,
protokol worker Node,
snapshot terbatas/hash, registry entitas, tabel creature/device, dan key
hold/release. Tes bukan pengganti bukti runtime di atas. Belum selesai:
interaksi item di jendela tas (ambil/pick-up — pakai sudah dijawab lab),
jalur full-sync `0x50e634`,
isi daftar mall nyata (produk tipe-7) bila Item Shop perlu render penuh,
medal/PC point, gerak dan AI NPC, alur
SKIP→town, musik, equipment, quest/kombat, persistence, serta
authority/multiplayer.

## 8. Portal `[Potal]` dan device `0x3f` — investigasi 18 Okt 2026

Status: **belum ada trigger portal yang hidup**. Lima probe runtime
(`portal-device-01..05`, artefak `qeon/artifacts/`) membuktikan masuk dunia,
gerak, dan toleransi fixture, tetapi tidak ada satu pun C2S portal/warp baru
dari client, dan device `0x3f` row 818 tidak pernah tampil di registry entitas.
Branch `portal-investigate`, tooling baru: `world_packets.cjs --device-spawn
row:id:x:y:z` / `--transfer-port N`, `boot_probe.py --port N`, scene
`pirke-portal` / `pirke-east`.

### 8.1 Sumber data portal (MIF `pi_pirk_town.mif`)

- Section `[Potal]`: `PirkeTown_G_to_gaul_nor` → dest zone row 65
  (`gaul_north_D_02`); `PirkeTown_G_to_Sarronea` → dest row 75
  (`Sarron_east_D_01`); marker dest type-3 `PirkeTown_D1`/`PirkeTown_D_02`
  (dieja `Potal` di file, bukan typo lab); spawn type-2 `PirkeTown_S`
  (16337.97, 5522.35, 9129.04).
- Section `[DEVICE Info]`: dua baris `BG_gate_ff_01` ditempatkan persis di dua
  gerbang G; baris 818 (`0xa4` byte) memetakan ke
  `ground\Trip\Device\BBox\BBox_200_200.PBM` kind 4 — kotak pemicu 200×200.
- Urutan koordinat MIF: X, Y(ketinggian), Z. Native parser MIF portal di
  `0x517428` (dipanggil `0x51774f`; entry name +0x18, type +0x3c, xyz
  +0x30/+0x34/+0x38, dest zone row +0x40 → byte `(zone_row*0x1cc)+0x1be`,
  dest marker +0x44, dest xyz +0x5c..+0x64). Vektor per-type di
  `obj+0xa0+type*0x18`, marker type-3 `obj+0x100`, semua `obj+0x118`.

### 8.2 Handler device `0x3f`

- `0x4d9a63` baca body 15 byte (`esi+6` = body): row u16 @+0, packed position
  @+2, world id u16 @+10 (`movzx [esi+0x10]`), u8 @+0xc (`[esi+0x12]`),
  u16 @+0xd (`[esi+0x13]`). Heading diambil dari 9 bit low packed.
- Panggil `0x4896ad` **ret 0x1c = 7 arg** (urutan push): arg1 = world id,
  arg2 = row, arg3 = pointer hasil parse (`&[ebp-0x1c]` di `0x4d9a63`), arg4
  = float −heading, arg5 = u16 body+0xd, arg6 = u8 body+0xc, arg7 = 0 konst.
- Dalam `0x4896ad`: factory `0x508df0` (ecx `[0x78c364]` manager 1066 baris
  × 0xa4; id echo u16 pada +0xca) — bila return 0 → jalur senyap `0x489824`;
  bila sukses lanjut ke `0x508a60(man, parsed, ebx(letterbox), u8@+0xc, 0)`.
  Bayangan: u8/u16 body zero kita bisa jadi penyebab reject, atau butuh
  pointer zone/scene (`[[0x78c338]+0xc88]` saat `arg+p+0x7c`-variabel = 0).

### 8.3 Hasil runtime

| Run | Setup | Hasil |
|---|---|---|
| `portal-device-01` | spawn `PirkeTown_S`, device 3×0x3f row818 id 100/101/102, Right 3s + Up 2s | 65 entitas = player + 64 NPC `0x42`; **tidak ada** entitas 100/101/102; speed ≈443 u/s; 0x4e echo heading 0; tidak ada C2S portal |
| `portal-device-02` | spawn pusat portal G-Sarronea, tapi listener 50021 vs fixture 0x0f port 50020 | conn2 **tidak pernah** dibuka (dial ditolak) — run invalid; dipakai hanya sebagai data "refused transfer" |
| `portal-device-03` | spawn pusat portal (22512,6094,9576), port 50020 benar | 0x4e echo (22512,6093,9575) — dunia load; **Up-hold 4 s = 0 paket** (player inert di titik portal); akhir state2 zone97 normal |
| `portal-device-04` | spawn S, heading spawn 90raw, walk panjang | 0x4e tetap heading 0 (spawn heading diabaikan); keypress pertama **senyap**; walk −x 440 u/s; `0x49` broadcast ±7 s (13214,5559,9134); 3 s terakhir −15 unit: berhenti/jalan terblokir di x≈13200 |
| `portal-device-05` | matriks dummy Right + Up×2 + Right rotate 3s + Left rotate 3s | heading `0x48` bergantian 270 (−x), 0 (+z), 270 (−x); Right-hold = gerak lambat ~54 u/s + spam `0x49`; ** pewarnaan arah tidak konsisten — belum menemukan cara menuju portal timur x=22512 |

### 8.4 Kesimpulan sementara dan langkah berikut

1. Client **tidak memicu** warp otomatis saat berada/menyeberang area [Potal]
   (kita belum benar-benar menyeberang — jalan baru mencapai x≈13200 arah
   barat; arah timur belum tercapai).
2. Device `0x3f` row 818 ditolak/bidang belum ada: tiga id tidak pernah muncul
   di `entity_registry` (0x78C340, id→slot +0x802c). Row valid (818 < 1066)
   jadi penolakan bukan range.
3. Heading spawn pada `0x15` tidak mengubah arah jalan; `0x4e` selalu echo
   heading 0. Arah Up tampak bergantung keadaan kamera — belum ada pemetaan
   stabil panah → arah.
4. Kalibrasi gerak: Up/Up ≈ 443 u/s lurus; `0x49` broadcast posisi saat jalan
   panjang (~7 s) dan saat Right-hold; keypress pertama setelah masuk dunia
   selalu senyap (tip/tutup-tutup overlay?).
5. Berikutnya (urutan murah → mahal):
   - Kajian statis xref konsumen vektor portal (`obj+0xa0+type*0x18`) ke
     pemroses gerak/batas + fungsi yang menandai zona tujuan (byte
     `(zone*0x1cc)+0x1be` yang di-set parser MIF).
   - Uji `0x3f` dengan u8@+0xc/u16@+0xd non-nol (kandidat kind/zone) dan
     bandingkan path `0x508df0`.
   - Probe jalan dengan key matra via input key tabel (camera-free?) atau
     klik-tujuan (bila engine punya pathing klik); target melintasi x=22512
     (portal G Sarronea) atau x=6843/u5285 (portal G gaul).
   - Ulangi fixture transfer untuk tiap zona tujuan (0x15 mapId = dest row 75,
     data MIF zona Sarronea) setelah trigger C2S portal ditemukan.

### 8.5 Xref statis konsumen portal/device (18 Okt, sesi kedua)

Tiga round xref statis (image_refs global, funcstart heuristik, disasm
penuh) memetakan siapa yang membaca data portal/device dan apa syarat
spawn-nya. Semua alamat berasal dari dump `boot-original-04` (base 0x400000).

**Pemeta `[DEVICE Info]` → baris device.** Resolver nama→row: `0x496db1`
(wrapper) → `0x409acb` pada map by-name di `manager+0x20`, `ecx =
[0x78c364]` (ADeviceManager). Parser MIF region `0x51706a..` menulis hasil
resolver ke `entry+0x18` (u16 row) — slot ini dipakai semua konsumen
berikutnya. Manager: rows di `+4` (stride `0xa4`), count `+8` (1066),
name-map `+0x20`, slot-table `+0x1c` (u32 per row), byte kind pada
`rows[row]+1`, pointer nama `rows[row]+0x68`.

**Konsumsi saat load (fungsi map-load `0x464bec`, caller parser portal
`0x51774f` tunggal di `0x464c61`):**
- Loop vektor device `parse+0xa0` (`0x4650a5`): row dari `entry+0x18`,
  gate `cmp byte [rows_base + row*0xa4 + 1], 5` — hanya kind 5 yang
  di-spawn saat load; posisi skala `fmul qword [0x6d1040]` (≈0.032); emanggil
  `0x4896ad` dengan `this = [0x78c340]`; registrasi objek nama via
  `0x5b17f0(ecx=0x7b0f38, nama, pos, row)`.
- Loop konsumsi `[Potal]` (`0x465400..0x465600`): dari map pair
  (portal → daftar nama), entri **type 3** (marker tujuan): resolve marker
  by-name pada `[edi+8]+0x88`, ambil `marker+0x18` (row), spawn device
  dengan `0x508df0(0, row, [[0x78c338]+0xc88], 0, 1)` (`0x4654c4`) — NULL
  → skip senyap; sukses → `call [vtable+0x24]`, `and [eax+0xb4],0`, bind
  nama `0x4bc809`, posisi `0x4866e0` (skala 0x6d1040), heading
  `marker+0x5c`.
- **Arg3 factory selalu `[[0x78c338]+0xc88]`** di semua callsite —
  controller scene/zone dunia; hipotesis §8.2 terbukti: pointer itu
  diberikan factory, bukan pointer hasil parse body.

**Enam callsite `0x508df0`** (push terakhir = arg1; arg1..arg5):

| VA | Konteks | arg1 | arg2 (row) | arg3 | arg4 | arg5 |
|---|---|---|---|---|---|---|
| 0x4654c4 | load marker dest `[Potal]` | 0 | row(marker+0x18) | `[[0x78c338]+0xc88]` | 0 | 1 |
| 0x4701677 | func `0x47bbe2` | 0 | row via `[vtable+8]` | `[[0x78c338]+0xc88]` | 0 | 1 |
| 0x4711656 | func `0x47e475` | 0 | row (edi) | `[[0x78c338]+0xc88]` | 1 | 1 |
| 0x4896d5 | wrapper packet 0x3f (func `0x4896ad`) | `[ebp+0x64]` | `[ebp+0x68]` | `[[0x78c338]+0xc88]` | 0 | 1 |
| 0x497ef5 | func region `0x497856..` | 0 | row (edi) | `[[0x78c338]+0xc88]` | 0 | 1 |
| 0x4d9aef | **handler body 0x3f `0x4d9a63` langsung** | row(body+6) | **u16 @body+0xc** | `[[0x78c338]+0xc88]` | 2 | 1 |

Konsistensi: `arg3` identik di semua jalur; `arg5`=1 di semua jalur hidup.
Wrapper `0x4896ad` punya cabang `test eax,eax / jne 0x4896d2` atas
`[[0x78c338]+0xc88]` — bila NULL, fall-through ke push langsung factory
dengan arg3 NULL.

**Internal factory `0x508df0` (disasm 0x508df0..0x508fxx):**
- `row (arg2) == 0` → NULL; `row >= dword [manager+8]` → NULL (`jge
  0x508fbb`) — penolakan row 818 bukan soal range.
- `cmp byte [ebp+0x14], 2` (arg4==2 = cabang utama) + dispatch per-kind
  byte `rows[row]+1` (`movzx eax, byte [eax+1]`); ukuran objek ctor:
  `0x25c`+`0x486cca(row, [ebp+0x10])`, `0xec`+`0x486920`, `0xd8`+
  `0x4865a6`, `0x11c`+`0x476ba9`, lanjut `0x476056([manager+0x1c][row])`.
- Gate tambahan: global `0x7a9084` → `call [vtable+0x14]`; `al==0` → NULL
  (syarat lanjut `jne 0x508fc5`) — pool/renderer menolak.
- `arg1` (u16) disimpan ke `device+0xca` (echo).
- `arg5 == 1` → registrasi registry dunia: `mov ecx,[0x78c340]; push esi;
  push [ebp+8]; call 0x487e78`. **Implikasi:** device load (arg5=1) ikut
  registry; device paket kita tidak pernah sampai ke sini.

**Koreksi layout body `0x3f` (penting).** Handler `0x4d9a63` membaca
`movzx eax, word ptr [esi+6]` (row) dan `movzx eax, word ptr [esi+0xc]` —
satu field **u16 @ body+0xc** (`buildDeviceSpawn` menulis byte+u16 di
+0xc/+0xd sehingga u16-nya 0), dipush sebagai **arg2** factory. Karena itu
`cmp ax, si` pada factory membaca row==0 → **return NULL** — penyebab
utama seluruh probe `0x3f` gagal masuk registry (bukan zone, bukan
heading). Layout 15 byte kini: row u16 @+0, pos paket 8 B @+2, world id
u16 @+0xa, u16 unknown @+0xc, 1 byte sisa @+0xe.

**Konsekuensi untuk probe berikutnya:**
1. Patch `buildDeviceSpawn` agar field +0xc bisa diisi (sekalian sisa
   +0xe) dan rerun `--device-spawn`: uji nilai u16 non-nol (kandidat
   `2`, id jenis, atau angka dari capture referensi) sampai factory tidak
   NULL dan device tampil di registry.
2. Validasi runtime `[[0x78c338]+0xc88]` (non-NULL?) dengan perluasan
   `world_state.py` (tool + test sesuai aturan lab) sebelum menguji
   lebih dalam.
3. Trigger evaluator (box trigger 200×200) tidak ada di jalur parse;
   kandidat: virtual device `[vtable+0x24]` dan cluster manager
   `0x482cd7 / 0x486026..0x48640a / 0x486f1d / 0x4873c6`. Sasaran
   berikutnya: temukan fungsi yang menjalankan C2S warp dari device.

### 8.6 Buktikan runtime: device `0x3f` hidup di registry (19 Okt)

Rantai probe gagal menutup tiga non-klient (semua artefak tooling, bukan
kontrak native):

1. `boot_probe.py` tanpa `--lab-startup` → tanpa penyesuaian startup,
   klien berhenti sebelum memanggil server (window baru tampil ±15 s, event
   `connected` tidak pernah ada). Run sukses `portal-device-03/05` selalu
   punya `startup_instrumented` @t≈1.3 s + connect @7 s. Run `06`/`06b`
   gagal dengan pola berhenti ini.
2. Artefak merge §drop-item: `boot_probe` mem-pass 4 arg ke `DecodedPeer`
   (`..., shop`) sedangkan `__init__` HEAD menerima 3 → TypeError
   `takes 4 positional arguments but 5 were given` per koneksi baru.
   Perbaikan: `DecodedPeer.__init__(..., shop=None)` (diabaikan; mode
   transcript-only). `PurchasePeer` tidak berubah (subclass override).
3. Skenario `world-portal-probe-e.json` versi pertama hanya 8 langkah
   (salinan tampilan `head`, bukan file penuh) → klien berhenti setelah
   `0x12` karena tak ada klik lanjutan. Diperbaiki menjadi salinan penuh
   24 langkah `world-portal-probe-a.json`.

`world_state.py` diperluas blok `entity_scan`: satu bulk read peta
id→slot u16 `world+0x802c` (0..4095) dan satu bulk read slot→object
`world+0x24`, lalu per id hidup di luar preset: object ptr, vtable,
id echo `+0xca`, slot echo `+0x18` (kontrak `0x487e78`:
`[edi+slot*4+0x24]=esi`, insert pakai slot dari `0x4879c0`, sub-list
type-4 `+0x28040` dari `[esi+0xd8]`, type≥8 `+0x8` dari `[esi+0x400]`,
type-3 `+0x14`). Konstanta `ENTITY_REGISTRY_SCAN_IDS = 4096`. Alasan:
preset `ENTITY_IDS` hanya membuktikan id tetap; keberhasilan device lab
(id kecil 100/101/102) mustahil terlihat sebelum scan ini. Tes:
`test_entity_scan_reports_non_preset_ids_without_preset_duplicates`,
`test_entity_scan_reports_error_when_map_range_short` (22 test lulus).

**Runtime `portal-device-06f`** (fixture `world-pirke-portal-u16.json`,
3× `0x3f` id 100/101/102, `u16@+0xc` = 2/818/1, wire terkonfirmasi
0x3f×3 + 0x42×64 di conn 2 via digest):

- `entity_scan.alive_total` = 68; non-preset = **id 100, 101, 102 hidup**
  (slot == id, object `0x113c01f8`/`0x113c1cf8`/`0x113c1df8` — objek
  bertetangga ~7 KB), vtable ketiganya **`0x6e82c4`** (kelas Device),
  `slot_echo` 100/101/102, `id_echo +0xca` = 0 (artinya mapping id→device
  memakai transport lain dari echo +0xca — disimpan id, bukan hasil echo).
- Kesimpulan kontrak: **arg2 factory = `u16@+0xc` body** terkonfirmasi
  runtime — probe kirim fieldC 2/818/1, jadi device id 100/102 sebenarnya
  lahir dari row 2/1 (kind 0 scenery `Ani_shipflag01`/`Ani_LightBone`), dan
  **id 101 lahir dari row 818 (kind 4 `BBox_200_200`)**. Harta yang
  dibutuhkan: device BBox row 818 benar-benar hidup dengan vtable Device.
- `[[0x78c338]+0xc88]` = `0xe3fec68` (bukan NULL) pada
  `world-scene.bin` 06f — arg3 factory selalu valid di jalur paket.

Bedah statis ekor factory (lengkapi §8.5): tabel slot per-row ternyata
`[manager+0x1c][row]` (u32) — bila occupied, alokasi `0x11c` + ctor
`0x476ba9` + `0x476056(this, lama)`; resource per model diresolve **per
nama** lewat `0x416d0a([0x78c308], name, id, 0)` (`0x78c308` = resource
manager, bukan gate mati) di dalam loop `[ebp+0x14] = 0..1`
(`imul eax,0x14; +[ebx+4]`; device slot `[esi+0xd0+i*4]`), attach via
`0x486b29(esi, controller, handle, i)` dan flag `byte [rows+0x99]`/`0xf`.
Registrasi `arg5==1` juga via `0x488c76([0x78c340], device, 0)` (cabang
ekor 0x508f98) selain `0x487e78`; `0x508fc5` = jalur sukses yang melewati
gate `0x7a9084` vtable+0x14. Verifikasi semantik tiap jalur masih
terbuka, tetapi hasil runtime menunjukkan device id kecil lolos.

Distribusi kind byte seluruh 1066 row (06f `world-npc-names.json`):
**0→665** (`ground/Haz/Maps/…` — scenery), **4→125**
(`ground\Trip\Device\BBox\BBox_*.PBM` — trigger kandidat, termasuk row
818), 1→108, 2→91, 6→53, **5→23** (kind yang di-spawn loop load map —
kandidat marker `[Potal]`), 3→1. Baris kind 4 berarti box/event.

**Koreksi tafsir scan (19 Okt, lanjutan).** `entity_registry.entries` =
daftar **preset** (`ENTITY_IDS` 1 + 2000..2063); id di luar preset tidak
pernah muncul di sana. Occupancy sesungguhnya (khususnya device id 100-an)
hanya di `entity_scan.found` — ini yang menjelaskan kenapa run Marimo/Avalon
awal "terlihat kosong" padahal device-nya hidup.

**`fieldC` = 0 pun hidup.** `probe-sarron-02` (fixture dengan `u16@+0xc` = 0)
menghasilkan id 101/102 (vtable `0x6e82c4`) + 103/104 (`0x6e822c`) hidup, jadi
handler punya dua jalur: `fieldC != 0` → jalur langsung `0x4d9aef` (baris =
`u16@+0xc`), `fieldC == 0` → jalur wrapper `0x4896ad` (baris = `u16@+0`).
`buildDeviceSpawn` kini default `fieldC = row` supaya baris eksplisit di kedua
jalur.

**Spawn lengkap zona tujuan (19 Okt, lanjutan).**

| Run | Isi bundle | Hasil |
|-----|-----------|-------|
| `probe-sarron-03` | 16 device + 38 NPC Marimo | id 101/102 Device `0x6e82c4`, 103/104 tornado `0x6e822c`; preset 2000–2037 hidup, 2038–2063 kosong |
| `probe-gaul-01` | 15 device + 48 NPC Avalon | 8 device hidup (2 gate 813 + 6 cannon 799), 48 NPC hidup |
| `probe-pirke-gates-01` | 2 gate + 64 NPC Pirke | 2 device hidup, 64 NPC preset hidup |

Preset Marimo yang kosong membuktikan klien **tidak** men-spawn NPC dari file
lokalnya: hanya id yang dikirim server yang hidup.

**Koreksi (19 Okt, lanjutan).** Klaim lama "prop `TG_hand` (828/833) dan
`BG_PLAN` (801) tidak ter-registrasi" berasal dari fixture yang saat itu hanya
membawa 4 device. `probe-sarron-dodo-01` dengan **16 device penuh** menunjukkan
semuanya hidup: 8 device vtable `0x6e82c4` (`BG_PLAN`, gate) + 8 vtable
`0x6e822c` (`TG_hand`, tornado). Baris 828 di `list_object` memang **kosong**;
baris `TG_hand` yang benar adalah 833 (lihat resolusi nama di §9).
Implikasi: hanya 23 row (kind 5) yang hidup otomatis di load map — 125
BBox menunggu spawn dari server/paket/gather, sama seperti 665 scenery
yang lahir lewat cabang kind-0 (`0x497e2x` resolve nama→row di 0x496db1
dengan gate `cmp byte [row+1],0; jne skip`).

Langkah berikutnya (semakin konkret):
1. Probe `portal-device-07`: fixture varian dengan **satu** device id 101
   row 818 (`fieldC 818`) dan scene spawn dekat posisi device
   `(22512,6094,9576)` — coba BBox 200×200 memicu C2S portal saat pemain
   masuk box (bentuk movable: spawn tepat pusat lalu gerak kecil).
2. Bila ada C2S baru selain 0x46/0x48/0x49/0x4e — itu opcode transfer.
3. Integrasikan `--device-spawn` ke server interaktif agar uji manual user
   (klik server interaktifmu, jalan ke gerbang timur Pirke) memakai device
   hidup yang sama.

### 8.7 Hasil lanjutan probe 07–09: posisi device ÷100, trigger belum menyala (19 Okt)

- `portal-device-07` (scene `pirke-portal-outer`, pemain 130 u barat pusat):
  device id 101 hidup; 0x48 start (22382, 6093, 9575, **heading 270**) lalu
  0x4e memindah pemain ke barat (22158 → 22014 → 21357) — tombol `Right`
  berjalan arah barat di tempat itu, pemain **tidak pernah masuk** jendela
  BBox (x 22412..22612). C2S tetap normal; tanpa opcode baru.
- `portal-device-08` (scene `pirke-portal`, pemain DI DALAM box sejak
  spawn): device id 101 hidup, pemain di dalam, **tetap tanpa C2S portal**
  → device "kosong" tidak mengevaluasi trigger saat pemain di dalam.
- `portal-device-09` (sama + world_state diperluas): posisi device terbaca
  `[225.1, 60.9, 95.8]` — **persis nilai paket ÷100** (22512/6094/9576).
  Ruang device = skala 1/100 dunia (meter). Konversi terjadi di jalur
  wrapper: `[ebp+0x70] * qword [0x6d12d0]` sebelum `0x488970`.

**Kontrak wrapper `0x4896ad` (disasm penuh, sajikan kontrak arg final):**
`(id u16 [+0x64], row u16 [+0x68], vec3* [+0x6c], float [+0x70], 3× nol,
 flag [+0x7c])`; float dikali `[0x6d12d0]`; posisi device ditulis lewat
`0x4866e0(device, vec3*)`, arah kosong via `0x48673e`; string nama device
= `0x412285([device+0x74], hasil 0x41ac23/rows-nameparse)`; blob row
`rows[row]+0x44` disalin ke `[device+0x5c]`. `flag==0` → controller =
`[[0x78c338]+0xc88]` dan `arg5 factory = 1` (registrasikan);
`flag != 0` → controller = flag dan **arg5 = 0** (tanpa registrasi).
Jalur paket kita memilih flag 0 → kelas device sama dengan spawn load
`[Potal]` (vtable `0x6e82c4`).

Implikasi: perbedaan trigger tidak di kelas device tapi di **lampiran data**
— jalur saudara `0x4d9ad5` membaca `0x627206(frame, 0x17)` (string script)
dan menempel lewat `0x487173(device, frame)` `[wrapper+0xd8=frame+8;
wrapper+0xdc=string]`; bila string kosong → diag `0x6d12fc` + lookup
`0x409b2b([0x7ac9a8],[0x78c334]+0x5f60)`. Dugaan utama: BBox evaluator
baru aktif pada device ber-scriptorial, atau koordinat pemain di evaluator
dibaca dalam ruang meter dan butuh pemain bergerak (0x48/0x49) setelah
device hidup — belum sepenuhnya disingkap. Uji berikutnya memakai server
interaktif dengan `data/fixtures/world-pirke-portal-u16c.json`.

## 9. Warp zona server-driven — portal `[Potal]` hidup (19 Okt 2026)

**Kesimpulan:** klien Qeon tidak pernah mengirim permintaan portal (lima probe
dan sesi pengguna `int-device-04` nol opcode portal). Perpindahan zona
sepenuhnya **server-driven**: klien menerima **core entry dunia** dengan
`mapId` dan posisi tujuan, memuat zona tujuan, lalu mengulang handshake
entry-nya sendiri. Tidak ada handler paket khusus di client yang memicu load;
`0x15` (char-info) yang membawa `mapId` di body+38 + packed position di body+40
adalah pemicunya (sama seperti entry pertama).

**Kontrak wire terbukti** (frame S2C, urutan persis):

| # | opcode | isi | catatan |
|---|--------|-----|---------|
| 1 | `0x15` | char-info 2054 B: `mapId` u16 @38, posisi packed 8 B @40 | `mapId` = baris `heva_zone_new.xtb` tujuan |
| 2 | `0x16` | subtype 3 (wallet u64 + blob tas) | live state lab, bukan default |
| 3 | `0x16` | subtype `0xe2` (mall list) | wajib sebelum sync (assert `IsCashItem`) |
| 4 | `0x16` | subtype 0 (bag sync) | |
| 5 | `0x23` | ready | |
| 6 | `0x01` | subtype `0xf0` type 1 (cash push) | |
| 7+ | `0x3f` | device spawn **seluruh** `[DEVICE Info]` zona tujuan | katalog spawn; `fieldC` = row |
| 8+ | `0x42` | NPC spawn `[NPC/MOB]` + enemy spawn `[REGEN Point]` | id dunia `2000+seq` (NPC) / `2100+seq` (enemy) |

**Batas penting same-zone.** Entry `0x15` **kedua di zona yang masih termuat**
memicu assert klien `AObjManager.cpp:415` (`m_listObject.IsEmpty()`) — objek
zona lama belum dihancurkan karena `mapId` tidak berubah. Karena itu launcher
intra-zona (cannon Avalon, tornado Marimo) **tidak boleh** memakai entry;
destinasinya dikirim sebagai **S2C `0x19`**.

**S2C `0x19` — pindahkan satu entitas (handler `0x4e4063`).** Body 10 B:
`u16` id dunia @0 + packed position 8 B @2. Handler membongkar posisi lewat
`0x4d9463`, memanggil `0x482230(entity, pos, 1)` (snap tinggi terrain lewat
`0x49696c`), dan **khusus tipe 9 (kelas pemain `0x6e9464`)** membersihkan flag
gerak `[0x78c334]+0x6110 &= ~0x40000` sebelum menerapkan heading.
`0x46`/`0x48`/`0x49` **mengabaikan** tipe 9 (cabang `cmp eax,9; je ...`),
sehingga tidak bisa dipakai untuk memindahkan pemain — ini yang membuat
percobaan awal 0x46/0x48 tidak berefek. Klien **tidak** mengirim laporan posisi
baru setelah `0x19` (posisi hanya dilaporkan saat input gerak), jadi server
mengosongkan posisinya dan menunggu laporan berikutnya.

**S2C `0x5e` — LINK_TO_DEVICE, mekanisme cannon asli (19 Okt 2026).**
`0x19` hanya memindahkan posisi; ia **tidak** menjalankan lompatan cannon.
Mekanisme native ditemukan di `AClientNetRecv.cpp`: dispatcher play
`0x4d1c6a` (`word [recv+0x1046]` = opcode) memetakan **opcode `0x5e`/`0x5f`
→ byte-table index 53 → stub `0x4d1f8f` → handler `0x4dbbda`**. Handler
meng-assert ukuran frame `m_kRecv.m_kHeader.m_nSize ==
sizeof(tNetPos) + sizeof(fsv_LINK_TO_DEVICE)` = **26 byte** (6 header +
20 body):

| offset body | isi |
|---|---|
| +0 | `u16` id karakter (entitas yang dilontarkan) |
| +2 | `u16` id device (entitas device di world manager) |
| +4 | packed position 8 B — titik awal |
| +12 | packed position 8 B — titik akhir (landing) |

Handler `0x4dbbda`: resolve karakter `0x41db53(id)` dan device
`0x4120a0(id)` di world manager `[0x78c340]`; ambil baris device dari
`device+0xcc`; baca **impact type** `row+2` dan **jump power** `row+4`.
Untuk cannon (`BG_cannon_F_silver` row 799: impact type **3**, jump power
**1500**) cabang `0x4dbc92` membongkar kedua posisi (`0x4d9463`), menynap
tinggi titik akhir lewat terrain `0x49696c`, lalu memanggil
`0x48263e(karakter, start, end, jumpPower, 0)`. Fungsi itu membuat objek
lompatan `0x42399d` (0x40 byte: start, end, arah ternormalisasi, durasi) dan
menjalankan busur lompatan **di klien**; `0x48263e` juga menaikkan
`jumpPower <= 500` menjadi **1500** (default). Impact type 2/4 hanya
mengubah kecepatan (`0x480a8e`/`0x480b94`), bukan lompatan.

Konsekuensi praktis:

- Server **wajib** mengirim `0x5e` saat pemain menyentuh device; tanpa itu
  klien hanya memutar suara/hint dan pemain tidak bergerak.
- Server **wajib** mengirim `0x46` (S2C, body `u16` id + packed pos, 10 B)
  tepat setelah `0x5e`. Handler `0x4dbbda` menyalakan bit lock `0x30000` di
  `[character+0x1b0]`; kode pendaratan (`0x48547b`) hanya membersihkan
  `0x10000`, sedangkan semua gate input/aksi memakai
  `test [character+0x1b0], 0x30000`. Handler `0x46` (stub `0x4d1cad` →
  `0x4d9d0c`) membersihkan `0x20000` **dan melewati penulisan posisi saat
  state karakter 9 (state lompatan)**, jadi busur tetap berjalan lalu
  karakter bebas bergerak setelah mendarat. Tanpa `0x46`, karakter mendarat
  tetapi tidak bisa bergerak (bit `0x20000` tertinggal).
- Klien **tidak mengirim laporan posisi** selama busur berlangsung; posisi
  baru dilaporkan saat pemain berjalan setelah mendarat. Server harus
  mengosongkan posisinya dan membiarkan laporan berikutnya memperbarui.
- Klien sendiri menggambar **garis titik-titik di minimap** dari device yang
  dipijak ke device pasangannya. Blok 4 angka setelah tiap baris
  `[DEVICE Info]` adalah **link device seq** (contoh cannon `seq 2` → `seq 6`
  TG_hand di 3917.88,10893.92); ujung garis hint jatuh persis di koordinat
  itu. Pasangan: cannon seq 2→6, 3→9, 4→5, 8→7, 11→12, 13→14.

**Bukti runtime:**

- `qeon/artifacts/int-link-01` — spawn di cannon #1, frame `0x5e` 26 B
  dikirim pada laporan posisi pertama; klien menjalankan busur ke device
  link (TG_hand seq 6), tanpa assert; `warps.jsonl` mode `link`.
- `qeon/artifacts/int-link-06` — `0x5e` + `0x46` (42 B total): flag pemain
  `[player+0x6110]` dibaca langsung dari memori proses saat run:
  `0x00030001` (lompat) → `0x00010001` (setelah `0x46`) → `0x00000001`
  (mendarat). Tap gerak setelah mendarat mengubah posisi
  (7372,6508) → (4210,10893); tanpa `0x46` flag tetap `0x00020001` dan
  karakter tidak bergerak.
- `qeon/artifacts/int-link-07/drive-flight-live-2.png` — tangkapan mid-air
  membuktikan `0x46` tidak men-snap posisi saat state 9. 
- `qeon/artifacts/int-cannon-06` — pembanding lama: `0x19` memindahkan pemain
  ke (7885,5098) tetapi bukan lompatan cannon.
- `qeon/artifacts/replay-warp-01` — replay offline stream C2S `int-device-04`;
  watcher portal menembak saat frame posisi pertama (22512,9576,6094) masuk
  region; 6 frame entry terkirim.
- `qeon/artifacts/int-warp-self-02` — `--self-warp east-marimo@8` + tap tombol;
  klien membalas **`0x4e` baru di (1460,4498,3642)** = `Sarron_east_D_01`
  (mapId 75 `Pi_Sarron_east` / Marimo) + `0x23`, lalu jalan normal di zona baru.
- `qeon/artifacts/int-warp-roundtrip-02` — spawn di dalam region gerbang timur
  (warp menyala pada `0x4e` entry, sebelum dunia selesai dimuat — **tetap
  diterima**), lalu jalan ke portal pulang `Sarron_east_P_01`
  (902,4651,3672): warp `sarron-return` → klien di **`0x4e` (21873,8230,5372)**
  = `PirkeTown_D_02`, dengan 2 device gerbang Pirke di-spawn ulang.
- `qeon/artifacts/int-warp-roundtrip-03` — round-trip dengan bundle katalog:
  warp entry **60 frame** (16 device + 38 NPC) → Marimo, jalan ke
  `Sarron_east_P_01`, warp balik **72 frame** (2 device + 64 NPC) → Pirke
  `0x4e` (21873,8230,5372); `anomalies: []`, klien hidup dan tetap jalan.
- `qeon/artifacts/int-warp-roundtrip-04` — jalur barat (kasus pengguna "NPC
  Pirke hilang setelah Avalon"): warp `west-avalon` **69 frame** (15 device +
  48 NPC) → Avalon, jalan ke `gaul_north_P_02`, warp balik **72 frame**
  (2 device + 64 NPC) → Pirke `PirkeTown_D1` (6907,10851,4560); `anomalies: []`.
- `qeon/artifacts/probe-sarron-03` / `probe-gaul-01` / `probe-pirke-gates-01`
  — `entity_scan.found` membuktikan device + NPC hidup per zona (tabel di
  §8.6).
- `qeon/artifacts/int-cannon-04` — percobaan awal: cannon dikirim sebagai
  **entry** same-zone → dialog assert `AObjManager.cpp:415`, pemain tidak
  pindah. `int-cannon-06` — cannon yang sama dikirim sebagai S2C `0x19` →
  kamera/pemain pindah ke landing (7885,5098) **tanpa reload zona**, tanpa
  assert; log `warps.jsonl` mode `move`.

**Geometri trigger lab:** region lingkaran radius **250 unit** (packet = cm)
di pusat portal `[Potal]` tipe 0; menutup BBox device `row 818`
(`BBox_200_200.PBM`, 2×2 m). Marker kedatangan tipe 3 tiap tujuan selalu
>600 unit dari region portal lain di zona yang sama (tes invarian
`test_portal_warps.py`), jadi tidak ada warp berantai saat mendarat.

**Tabel portal lab** (`PORTALS_BY_MAP_ID` di `server/hevalab/interactive_server.py`):

| mapId | portal | gerbang | tujuan |
|-------|--------|---------|--------|
| 97 | east-marimo | `PirkeTown_G_to_Sarronea` (22512,9576,6094) | 75 `Sarron_east_D_01` (1460,4498,3642) |
| 97 | west-avalon | `PirkeTown_G_to_gaul_nor` (6843,12353,5285) | 65 `gaul_north_D_02` (13226,12286,2113) |
| 75 | sarron-return | `Sarron_east_P_01` (902,4651,3672) | 97 `PirkeTown_D_02` (21873,8230,5372) |
| 75 | sarron-tornado-north | `Sarron_east_W_D01@` (4145,8100,3372) | 75 `Sarron_east_D_11` (5102,23941,2178) |
| 75 | sarron-tornado-plaza | `Sarron_east_W_D02@` (4699,24876,2267) | 75 `Sarron_east_D_10` (4746,8099,3373) |
| 65 | gaul-return | `gaul_north_P_02` (13696,12566,2244) | 97 `PirkeTown_D1` (6907,10851,4560) |
| 65 | cannon-1 (103) | `BG_cannon_F_silver` row 799 | `0x5e` link → seq 6 TG_hand (3918,10894) |
| 65 | cannon-2 (104) | `BG_cannon_F_silver` row 799 | `0x5e` link → seq 9 TG_hand (7368,5808) |
| 65 | cannon-3 (105) | `BG_cannon_F_silver` row 799 | `0x5e` link → seq 5 TG_hand (10812,7931) |
| 65 | cannon-4 (109) | `BG_cannon_F_silver` row 799 | `0x5e` link → seq 7 TG_hand (7566,15534) |
| 65 | cannon-5 (112) | `BG_cannon_F_silver` row 799 | `0x5e` link → seq 12 TG_hand (14991,3068) |
| 65 | cannon-6 (114) | `BG_cannon_F_silver` row 799 | `0x5e` link → seq 14 TG_hand (2598,7114) |

Launcher intra-zona memakai `"mode": "move"` (S2C `0x19`); portal antar-zona
memakai mode default `entry` (`0x15` + bundle).

### Katalog spawn zona (19 Okt, lanjutan)

Klien **menghancurkan objek zona lama saat map dimuat ulang** dan **tidak**
men-spawn NPC dari file lokalnya (probe `probe-sarron-03`: preset id 2038–2063
tetap kosong saat 38 spawn Marimo dikirim). Jadi bundle warp harus membawa
spawn lengkap zona tujuan, sama seperti server asli.

`tools/catalog-gen/mif_spawns.py` membangun katalog spawn dari MIF:

- `[NPC/MOB]` → `npcs[]` (`seq`, `templateIndex` = baris `heva_npc.xtb`,
  `name`, `x`, `z`, `height`, `headingDegrees`) → frame `0x42`, id `2000+seq`.
- `[REGEN Point]` → `mobs[]` (`seq`, `pool`, `poolIndex`, `row` = baris
  `heva_npc`, `name`, posisi pool, `radius`) → frame `0x42`, id `2100+seq`.
  Musuh **tidak** ada di `[NPC/MOB]`; daftar itu hanya NPC statis, node gather
  dan box. Pool Marimo: `MON_Pi_Dodo/Marimi/Marimi_GWarrior/Marimi_Archer`
  (111 entri); Avalon: `MON_Ah_Draco/Draco_Crazy/Priest/DarkGuardian` (95).
  Entri pool menumpuk di pusat pool, jadi builder menyebarkannya deterministik
  pada spiral golden-angle di dalam radius pool (≤240 unit).
- `[DEVICE Info]` → `devices[]` (`seq`, `row`, `mifRow`, `name`, `kind`, `x`,
  `y`, `z`, `headingDegrees`, plus metadata `list_object.xtb`:
  `actionType`, `jumpPower`, `collisionMesh`, `clientComment`) → frame `0x3f`,
  id `101+seq`.

**Resolusi baris device lewat nama.** MIF zona ditulis terhadap versi
`list_object.xtb` yang lebih lama: `ah_gaul_north.mif` menyebut row **813**
untuk gate `BG_gate_ff_01`, padahal row 813 di build ini `BG_BRIDGE2`
(징검다리, batu pijakan tanpa kolisi) dan gate sebenarnya row **818**. Maka
`tools/catalog-gen/object_rows.ts` men-dump tabel klien ke
`data/catalog/list-object-rows.json` dan `mif_spawns.py` meresolusi
`row` lewat `NAME_ID` (menyimpan angka MIF di `mifRow`). Efek nyata: gerbang
Avalon dulu tampil sebagai batu pijakan kayu; sekarang `BG_gate_ff_01`.

Hasil: `data/catalog/pirke-spawns.json` (64 NPC + 2 gate),
`sarron-east-spawns.json` (38 NPC + 111 enemy + 16 device: 2 gate 818, 2
`BG_tornado_gate_BLUE_S` 844, 6 `BG_PLAN` 801, 6 `TG_hand` 833),
`gaul-north-spawns.json` (48 NPC + 95 enemy + 15 device: 2 gate **818** [MIF
813], 6 `BG_cannon_F_silver` 799, 7 `TG_hand` 833 [MIF 828]). Paritas NPC
Pirke terhadap `pirke-npcs.json` lama diuji di
`tests/test_mif_spawns.py`; `buildZoneEntry()` memuat katalog scene
tujuan otomatis (override lewat `devices`/`npcs`/`mobs` di request worker),
jadi warp selalu membawa spawn lengkap.

Marimo "cannon"/pelontar = `BG_tornado_gate_BLUE_S` (row 844) dari
`[DEVICE Info]`; `[Potal]` intra-zona `Sarron_east_W_D01@`/`W_D02@` membuatnya
berfungsi (S2C `0x19` di map 75 yang sama). Trigger portal kini **edge**
(keluar region → re-arm), jadi gate dan launcher bisa dipakai berulang.

**Belum diuji / terbuka:** apakah `0x15` saja (tanpa container/ready) cukup
untuk transisi; jalur `0x7b` (device spawn + string script di body+0x17) belum
dicoba; **trigger native cannon** belum tereproduksi — device hasil `0x3f`
hanya membawa model (tanpa collision/trigger), jadi lompatan asli (fisika
klien, `jumpPower` 1500) diganti teleport `0x19` sebagai semantik lab;
geometri trigger server asli (persegi BBox? event device?) belum dipastikan —
radius lab adalah pendekatan; enemy dari `[REGEN Point]` belum punya AI/HP/
damage (spawn statis).
