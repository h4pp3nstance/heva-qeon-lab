# Katalog Lengkap Item Shop (Cash Shop) Heva Online Qeon Indonesia

Dokumen ini berisi dump lengkap item cash shop berdasarkan **client Heva Qeon Indonesia** (`HevaID-Dual.exe`, dump memory `image.bin`, dan tabel ekstraksi client). Eksplisit **tidak menggunakan** client pembanding.

## Ringkasan Ekstraksi

- **Tabel Utama**: `qeon/work/tables/data/cash_store_id.xtb`
- **Tabel Lokalisasi**: `qeon/work/tables/localize/indonesia/str_item.xtb`
- **Total Baris Toko**: 601 baris
- **Total Item Bernama**: 471 item
- **Item Aktif (`사용여부 = 1`)**: 217 item
- **Item Tidak Aktif (`사용여부 = 0`)**: 254 item
- **Baris Kosong**: 130 baris
- **Item Terkonfirmasi di Screenshot HOT**: 22/22 item (100% matched)

> **Catatan Harga & Diskon:**
> Kolom `Harga (Qash)` adalah harga dasar resmi dari `cash_store_id.xtb`. Pada tangkapan layar in-game (subtab HOT), harga promo diskon (misal `10 Qash (1500 (100%OFF))`) dirender secara dinamis oleh client/server promotion feed di atas harga dasar tabel tersebut.

---
## 1. Item Tab HOT (Terkonfirmasi dari Screenshot In-Game)

22 item yang tampil pada subtab **Utama > HOT** di client Heva Qeon:

| Row | ID Toko | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga Asli | Harga Promo | Diskon | Kategori |
|:---:|:---:|:---|:---|:---:|:---:|:---:|:---:|:---:|:---|
| 1 | 20060110 | **Craftman Whetstone** | Artisan's Whetstone | 5 | Permanen | 1,500 Qash | **19 Qash** | 99%OFF | Bantuan - Fungsional |
| 7 | 20060510 | **WareHouse Expansion** | Storage Extension Scroll | 1 | Permanen | 2,900 Qash | **29 Qash** | 99%OFF | Bantuan - Fungsional |
| 14 | 20060810 | **Vicarious Stone** | Protection Stone | 1 | Permanen | 1,300 Qash | **19 Qash** | 99%OFF | Bantuan - Material |
| 20 | 20061010 | **Soul Stone** | Soul Stone | 1 | Permanen | 2,900 Qash | **29 Qash** | 99%OFF | Bantuan - Material |
| 25 | 20061910 | **Kai Bag (20 squares)** | Kai Bag (20 slot) | 1 | Permanen | 5,900 Qash | **99 Qash** | 99%OFF | Bantuan - Fungsional |
| 86 | 20064510 | **Loudspeaker** | Megaphone | 10 | Permanen | 1,500 Qash | **10 Qash** | 100%OFF | Bantuan - Lain-lain |
| 89 | 20066810 | **Kai Set (30 days)** | Kai's Prayer | 1 | 30 Hari | 14,600 Qash | **1,999 Qash** | 87%OFF | Paket - Premium |
| 90 | 20066910 | **Khun Set (3 hari)** | Kane's Luck | 1 | 3 Hari | 2,800 Qash | **1,999 Qash** | 60%OFF | Paket - Premium |
| 96 | 20064610 | **Pet time extention** | Pet Extension | 1 | Permanen | 2,300 Qash | **99 Qash** | 93%OFF | Bantuan - Fungsional |
| 98 | 20064720 | **Ressurection Reset Scroll** | Clone Revive Reset | 11 | Permanen | 6,600 Qash | **29 Qash** | 99%OFF | Bantuan - Klona |
| 99 | 20066310 | **Character Slot Expansion  ticket** | Character Slot Extension | 1 | Permanen | 5,175 Qash | **1,000 Qash** | 81%OFF | Bantuan - Lain-lain |
| 102 | 20065010 | **Wealiz** | Werith | 1 | 30 Hari | 3,700 Qash | **999 Qash** | 93%OFF | Bantuan - Fungsional |
| 104 | 20065210 | **Walkie Harvey** | Havi-Wiki | 1 | 30 Hari | 3,700 Qash | **999 Qash** | 93%OFF | Bantuan - Fungsional |
| 107 | 20062201 | **Secondary Skill Scroll** | Skill Tree Scroll | 1 | Permanen | 26,000 Qash | **19 Qash** | 99%OFF | Bantuan - Fungsional |
| 118 | 20072110 | **Shop License** | Personal Store Ticket | 1 | 7 Hari | 1,500 Qash | **99 Qash** | 94%OFF | Bantuan - Fungsional |
| 138 | 20072001 | **AI battle refresh scroll** | AI Battle Reset Scroll | 1 | Permanen | 800 Qash | **49 Qash** | 90%OFF | Bantuan - Klona |
| 172 | 20072399 | **Sealing Stone** | Sealing Stone | 100 | Permanen | 40,950 Qash | **19 Qash** | 99%OFF | Bantuan - Fungsional |
| 250 | 10009001 | **Mummy Mask** | Mummy Mask | 1 | Permanen | 9,200 Qash | **99 Qash** | 99%OFF | Avatar - Wajah |
| 251 | 10009101 | **Mummy Tops** | Mummy Top | 1 | Permanen | 11,500 Qash | **99 Qash** | 100%OFF | Avatar - Baju |
| 252 | 10009201 | **Mummy Pants** | Mummy Bottom | 1 | Permanen | 8,050 Qash | **99 Qash** | 100%OFF | Avatar - Celana |
| 253 | 10009301 | **Mummy Gloves** | Mummy Gloves | 1 | Permanen | 8,050 Qash | **99 Qash** | 99%OFF | Avatar - Sarung Tangan |
| 254 | 10009401 | **Mummy Boots** | Mummy Boots | 1 | Permanen | 8,050 Qash | **99 Qash** | 99%OFF | Avatar - Sepatu |

---
## 2. Seluruh Item Cash Shop Berdasarkan Kategori

### Avatar - Baju (28 item: 17 aktif, 11 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 202 | 10000401 | ✅ Aktif | **Fairy Cloth** | Fairy Overall | 1 | Permanen | 19,550 | `CASH_Avatar_top_FairyM_T2` | Model kostum ini dibuat setelah peri hutan berpetualang melintasi kota Haz da... |
| 240 | 10001601 | ✅ Aktif | **Officer Top Uniform** | Pirke General's Shirt | 1 | Permanen | 11,500 | `CASH_Avatar_top_POfficerM_T2` | Baju petugas yang rendah hati, Digunakan officer Pirke saat bertugas. |
| 251 | 10009101 | ✅ Aktif | **Mummy Tops** | Mummy Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_MummyM_T2` | Kostum mummi yang sering digunakan dalam film horor. Terbuat dari perban yang... |
| 256 | 10011601 | ✅ Aktif | **Dog Costume** | Puppy Costume | 1 | Permanen | 19,550 | `CASH_Avatar_body_Dog_T2` | Costum anjing yang lucu. Dibuat dari bulu yang halus, membuat orang-orang ing... |
| 264 | 10012601 | ✅ Aktif | **Koala Costume** | Koala Costume | 1 | Permanen | 19,550 | `CASH_Avatar_body_Koala_T2` | Bagian tubuh dari kostum Koala yang lucu. |
| 268 | 10013101 | ✅ Aktif | **Panda Costume** | Panda Costume | 1 | Permanen | 19,550 | `CASH_Avatar_body_panda_T2` | Black & White ! Never say no to Panda !! |
| 276 | 10014101 | ✅ Aktif | **Explorer Shirt** | Explorer Shirt | 1 | Permanen | 11,500 | `CASH_Avatar_top_ExplorerM_T2` | Kompas di tangan kiri, Peta di tangan kanan, dan teleskop menggantung di lehe... |
| 282 | 10023501 | ✅ Aktif | **Ninjas Suit Top (Male)** | Ninja Top (M) | 1 | Permanen | 11,500 | `CASH_Avatar_top_NinjabodyM_T2` | Kostum berwarna gelap yang digunakan para ninja, sehingga memudahkan mereka u... |
| 292 | 10019401 | ✅ Aktif | **Sailor's Top (Male)** | Sailor Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_SeraUniformM_T2` | Seragam yang digunakan oleh para Pelaut. Membuat pemakainya terlihat rapi dan... |
| 296 | 10009701 | ✅ Aktif | **Military Uniform Shirt** | Marching Band Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_MilitaryBandM_T2` | Baju seragam Militer yang digunakan oleh para prajurit. Membuatnya pemakainya... |
| 301 | 10015801 | ✅ Aktif | **Butler's Top (Male)** | Butler Outfit | 1 | Permanen | 19,550 | `CASH_Avatar_top_ButlerM_T2` | Kostum yang digunakan oleh Butler, Pelayan pria. |
| 305 | 10010301 | ✅ Aktif | **Military Jacket** | Military Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_MilitaryM_T2` | Jaket militer yang membuatmu terlihat lebih berwibawa. |
| 310 | 10027601 | ✅ Aktif | **Wizard Cloak (Male)** | Wizard Top | 1 | Permanen | 11,500 | `Avatar_top_MagicianM_T2` | Jubah yang membuatmu terlihat seperti penyihir. |
| 346 | 10015201 | ✅ Aktif | **Pajama Top** | Pajama Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_PajamaM_T2` | Baju piyama yang digunakan untuk tidur. Memberikan kenyamanan pemakainya. |
| 352 | 10016301 | ✅ Aktif | **T-ara Cloth** | Diva Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_T-ara_T2` | Baju Hanbok yang dimodifikasi dengan hiasan ornamen kecil, membuatnya lebih e... |
| 361 | 10007101 | ✅ Aktif | **Clone trainer suit** | Clone Trainer Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_CloneTrainer_T2` | Seragam yang hanya boleh digunakan oleh Klone Master Trainer. Terbuat dari ba... |
| 505 | 10120301 | ✅ Aktif | **School Uniform Tops** | School Uniform Top | 1 | Permanen | 11,500 | `CASH_Avatar_top_school_T2` | Seragam sekolah yang dirancang oleh desainer terkenal. Pemakainya akan terlih... |
| 215 | 10001101 | ⚪ Non-aktif | **Pirate Cloth** | Pirate Overall | 1 | Permanen | 7,500 | `CASH_Avatar_body_PirateM` | Baju bajak laut dan kompas? Tunggu apa lagi ? segera berlayar dan temukan har... |
| 226 | 10004501 | ⚪ Non-aktif | **Samurai Cloth** | Samurai Armor | 1 | Permanen | 20,000 | `CASH_Avatar_top_Samurai` | Baju pelindung yang digunakan para Samurai di masa lalu. Terkandung semangat ... |
| 246 | 10005201 | ⚪ Non-aktif | **Punk Shirt** | Punker Top | 1 | Permanen | 7,500 | `CASH_Avatar_top_PunkM` | Baju ini membuatmu ingin melakukan atraksi yang liar diatas panggung. Musik H... |
| 260 | 10012101 | ⚪ Non-aktif | **Alligator Costume** | Crocodile Costume | 1 | Permanen | 7,500 | `CASH_Avatar_body_Crocodile` | Walaupun bentuknya tidak lucu, namun costum ini terbuat dari kulit buaya asli. |
| 272 | 10013601 | ⚪ Non-aktif | **Penguin Costume** | Penguin Costume | 1 | Permanen | 7,500 | `CASH_Avatar_body_Penguin` | Kostum pinguin yang didesain menyerupai pinguin yang hidup di daerah salju. |
| 288 | 10018301 | ⚪ Non-aktif | **Wedding Tuxedo Jacket (Male)** | Wedding Suit | 1 | Permanen | 7,500 | `CASH_Avatar_top_WeddingM` | Kostum tuxedo yang digunakan oleh pengantin pria saat menikah. Membuat pemaka... |
| 316 | 10002801 | ⚪ Non-aktif | **Cowboy Cloth** | Cowboy Shirt | 1 | Permanen | 7,500 | `CASH_Avatar_top_CowboyM` | Kostum yang digunakan oleh para cowboy sherrif di kota barat. Dilengkapi deng... |
| 336 | 10004001 | ⚪ Non-aktif | **Maid Cloth** | Maid Top | 1 | Permanen | 7,500 | `CASH_Avatar_top_Maid` | Kostum yang digunakan oleh para pelayan wanita. |
| 471 | 10026901 | ⚪ Non-aktif | **Diving Suit (Male)** | Diving Suit Top | 1 | Permanen | 0 | `Avatar_top_DiverM_T2` | Baju selam anti air yang digunakan oleh penyelam profesional. |
| 476 | 10005801 | ⚪ Non-aktif | **Santa Cloth** | Santa Top | 1 | Permanen | 1 | `CASH_Avatar_top_Christmas` | Kostum natal yang dibuat oleh desainer terkenal kota Chico. Jingle Bell !~! |
| 481 | 10006401 | ⚪ Non-aktif | **Luxury Santa Cloth** | Luxurious Santa Top | 1 | Permanen | 1 | `CASH_Avatar_top_ChristmasR` | Kostum natal yang dibuat oleh desainer terkenal kota Chico. Terbuat dari baha... |

### Avatar - Celana (18 item: 12 aktif, 6 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 241 | 10001701 | ✅ Aktif | **Officer Pants** | Pirke General's Pants | 1 | Permanen | 8,050 | `CASH_Avatar_pant_POfficerM_T2` | Celana petugas yang rendah hati, Digunakan officer Pirke saat bertugas. |
| 252 | 10009201 | ✅ Aktif | **Mummy Pants** | Mummy Bottom | 1 | Permanen | 8,050 | `CASH_Avatar_pant_MummyM_T2` | Kostum mummi yang sering digunakan dalam film horor. Terbuat dari perban yang... |
| 277 | 10014201 | ✅ Aktif | **Explorer Pants** | Explorer Pants | 1 | Permanen | 8,050 | `CASH_Avatar_pant_ExplorerM_T2` | Kompas di tangan kiri, Peta di tangan kanan, dan teleskop menggantung di lehe... |
| 283 | 10023601 | ✅ Aktif | **Ninjas Suit Bottom (Male)** | Ninja Pants (M) | 1 | Permanen | 8,050 | `CASH_Avatar_pant_NinjapantsM_T2` | Kostum berwarna gelap yang digunakan para ninja, sehingga memudahkan mereka u... |
| 293 | 10019501 | ✅ Aktif | **Sailor's Bottom (Male)** | Sailor Bottom | 1 | Permanen | 8,050 | `CASH_Avatar_pant_SeraUniformM_T2` | Seragam yang digunakan oleh para Pelaut. Membuat pemakainya terlihat rapi dan... |
| 297 | 10009801 | ✅ Aktif | **Military Uniform Pants** | Marching Band Bottom | 1 | Permanen | 8,050 | `CASH_Avatar_pant_MilitaryBandM_T2` | Celana seragam Militer yang digunakan oleh para prajurit. Membuatnya pemakain... |
| 306 | 10010401 | ✅ Aktif | **Military Pants** | Military Bottom | 1 | Permanen | 8,050 | `CASH_Avatar_pant_MilitaryM_T2` | Celana militer yang membuatmu terlihat lebih berwibawa. |
| 311 | 10027701 | ✅ Aktif | **Wizard Pants (Male)** | Wizard Bottom | 1 | Permanen | 8,050 | `Avatar_pant_MagicianM_T2` | Celana yang membuatmu terlihat seperti penyihir. |
| 347 | 10015301 | ✅ Aktif | **Pajama Bottom** | Pajama Bottoms | 1 | Permanen | 8,050 | `CASH_Avatar_pant_PajamaM_T2` | Celana piyama yang digunakan untuk tidur. Memberikan kenyamanan pemakainya. |
| 353 | 10016401 | ✅ Aktif | **T-ara Pants** | Diva Bottom | 1 | Permanen | 8,050 | `CASH_Avatar_pant_T-ara_T2` | Celana Hanbok yang dimodifikasi dengan hiasan ornamen kecil, membuatnya lebih... |
| 362 | 10007201 | ✅ Aktif | **Clone trainer pants** | Clone Trainer Bottom | 1 | Permanen | 8,050 | `CASH_Avatar_pant_CloneTrainer_T2` | Seragam yang hanya boleh digunakan oleh Klone Master Trainer. Terbuat dari ba... |
| 506 | 10120401 | ✅ Aktif | **School Uniform Bottom** | School Uniform Bottom | 1 | Permanen | 8,050 | `CASH_Avatar_pant_school_T2` | Seragam sekolah yang dirancang oleh desainer terkenal. Pemakainya akan terlih... |
| 247 | 10005301 | ⚪ Non-aktif | **Punk Pants** | Punker Bottom | 1 | Permanen | 6,300 | `CASH_Avatar_pant_PunkM` | Celana ini membuatmu ingin melakukan atraksi yang liar diatas panggung. Musik... |
| 317 | 10002901 | ⚪ Non-aktif | **Cowboy Pants** | Cowboy Pants | 1 | Permanen | 6,300 | `CASH_Avatar_pant_CowboyM` | Celana yang digunakan oleh para cowboy sherrif di kota barat. Celana ini meli... |
| 337 | 10004101 | ⚪ Non-aktif | **Maid Skirt** | Maid Bottom | 1 | Permanen | 6,300 | `CASH_Avatar_pant_Maid` | Kostum yang digunakan oleh para pelayan wanita. |
| 472 | 10027001 | ⚪ Non-aktif | **Diving Pants (Male)** | Diving Suit Bottom | 1 | Permanen | 0 | `Avatar_pant_DiverM_T2` | Baju selam anti air yang digunakan oleh penyelam profesional. |
| 477 | 10005901 | ⚪ Non-aktif | **Santa Pants** | Santa Bottom | 1 | Permanen | 1 | `CASH_Avatar_pant_Christmas` | Kostum natal yang dibuat oleh desainer terkenal kota Chico. Jingle Bell !~! |
| 482 | 10006501 | ⚪ Non-aktif | **Luxury Santa Pants** | Luxurious Santa Bottom | 1 | Permanen | 1 | `CASH_Avatar_pant_ChristmasR` | Kostum natal yang dibuat oleh desainer terkenal kota Chico. Terbuat dari baha... |

### Avatar - Helm & Topi (48 item: 23 aktif, 25 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 201 | 10000301 | ✅ Aktif | **Fairy Hat** | Fairy Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_FairyM_T2` | Model topi ini dibuat setelah peri hutan berpetualang melintasi kota Haz dan ... |
| 239 | 10001501 | ✅ Aktif | **Officer Hat** | Pirke General's Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_POfficerM_T2` | Topi petugas yang rendah hati, Digunakan officer Pirke saat bertugas. |
| 255 | 10011501 | ✅ Aktif | **Dog Hat** | Puppy Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_Dog_T2` | Costum kepala anjing yang lucu. Membuatmu dicintai oleh para penyayang anjing... |
| 263 | 10012501 | ✅ Aktif | **Koala Hat** | Koala Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_Koala_T2` | Bagian kepala dari kostum Koala yang lucu. |
| 267 | 10013001 | ✅ Aktif | **Panda Hat** | Panda Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_panda_T2` | Black & White ! Never say no to Panda !! |
| 275 | 10014001 | ✅ Aktif | **Explorer Hat** | Explorer Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_Explorer_T2` | Kompas di tangan kiri, Peta di tangan kanan, dan teleskop menggantung di lehe... |
| 281 | 10023401 | ✅ Aktif | **Ninja Hood (Male)** | Ninja Hood (M) | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_NinjacapM_T2` | Tudung kepala yang membuat pemakainya hanya terlihat matanya. Melindungi pema... |
| 291 | 10019301 | ✅ Aktif | **Sailor's Hat (Male)** | Sailor Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_SeraUniformM_T2` | Topi yang digunakan oleh para Pelaut. Membuat pemakainya terlihat rapi dan di... |
| 295 | 10009601 | ✅ Aktif | **Military Uniform Hat** | Marching Band Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_MilitaryBandM_T2` | Topi Militer yang digunakan oleh para prajurit. Membuatnya pemakainya terliha... |
| 300 | 10015701 | ✅ Aktif | **Butler's Helmet (Male)** | Butler Cap | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_ButlerM_T2` | Topi yang digunakan oleh Butler, Pelayan pria. |
| 304 | 10010201 | ✅ Aktif | **Military Cap** | Military Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_MilitaryM_T2` | Topi militer yang membuatmu terlihat lebih berwibawa. |
| 309 | 10027501 | ✅ Aktif | **Wizard Hat** | Wizard Hat | 1 | Permanen | 9,200 | `Avatar_helmet_Magician_T2` | Topi yang membuatmu terlihat seperti penyihir. |
| 330 | 10055301 | ✅ Aktif | **Western Hat** | Red Cowboy Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_Cowboy_red_T2` | Topi yang membuat mu terlihat seperti koboi-koboi di kota barat. |
| 331 | 10055401 | ✅ Aktif | **Twilight Cowboy Hat** | Twilight Western Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_Cowboy_blue_T2` | Topi yang menarik perhatian banyak orang karena desainnnya yang inovatif. Dib... |
| 332 | 10055501 | ✅ Aktif | **Sombrero** | Mexican Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_Cowboy_mexi_T2` | Topi yang digunakan oleh para penduduk Mexico. Salah satu item suvenir yang h... |
| 333 | 10055601 | ✅ Aktif | **Indians Hat** | Indian Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_Cowboy_indi_T2` | Topi yang digunakan oleh suku Indian kuno. Simbol dari kehormatan dan kemenan... |
| 345 | 10015101 | ✅ Aktif | **Pajama Hat** | Pajama Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_PajamaM_T2` | Penutup mata yang digunakan untuk tidur bersama baju piyama. Memberikan kenya... |
| 351 | 10016201 | ✅ Aktif | **T-ara Hat** | Diva Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_T-ara_T2` | Tiara dengan hiasan kucing kecil yang lucu. |
| 359 | 10006901 | ✅ Aktif | **Sea Urchin Helmet** | Trainer's Sea Urchin Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_CloneTrainer_01_T2` | Topi dengan bentuk Sea Urchin. Merupakan simbol dari Clone. |
| 360 | 10007001 | ✅ Aktif | **Lolo hat** | Trainer's Loro Hat | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_CloneTrainer_02_T2` | Topi yang diproduksi dalam jumlah banyak, dalam bentuk Lolo, moster kecil yan... |
| 371 | 10041901 | ✅ Aktif | **Firefighter helmet** | Fire Fighter Helmet | 1 | Permanen | 6,900 | `Avatar_helmet_Firefighter_T2` | Helm yang digunakan para anggota pemadam kebarakan. Melindungi rambut dari api. |
| 373 | 10038401 | ✅ Aktif | **Motorcycle Helmet** | Motorcycle Helmet | 1 | Permanen | 6,900 | `CASH_Avatar_helmet_Bikehelmet_T2` | Helm keras yang berguna untuk melindungi kepala dari benturan. |
| 470 | 10026801 | ✅ Aktif | **Diving Mask** | Diving Helmet | 1 | Permanen | 6,900 | `Avatar_helmet_Diver_T2` | Helm yang digunakan oleh penyelam proffesional saat menyelam ke dasar laut. H... |
| 208 | 10038001 | ⚪ Non-aktif | **Blue Fairy Feather** | Blue Fairy Feather | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_FairyBlue` | Sayap peri Peter Pan berwarna biru, membuatmu serasa ingin terbang ke langit. |
| 209 | 10038101 | ⚪ Non-aktif | **Pink Fairy Feather** | Pink Fairy Feather | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_FairyPink` | Sayap peri Peter Pan berwarna pink, membuatmu serasa ingin terbang ke langit. |
| 210 | 10038201 | ⚪ Non-aktif | **Green Fairy Feather** | Green Fairy Feather | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_FairyGreen` | Sayap peri Peter Pan berwarna hijau, membuatmu serasa ingin terbang ke langit. |
| 214 | 10001001 | ⚪ Non-aktif | **Pirate Helmet** | Pirate Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_PirateM` | Topi bajak laut dan kompas? Tunggu apa lagi ? segera berlayar dan temukan har... |
| 225 | 10004401 | ⚪ Non-aktif | **Samurai Helmet** | Samurai Headband | 1 | Permanen | 20,000 | `CASH_Avatar_helmet_Samurai` | Topi pelindung yang digunakan para Samurai di masa lalu. Terkandung semangat ... |
| 245 | 10005101 | ⚪ Non-aktif | **Punk Hair** | Punker Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_punkW` | Rambut ini membuatmu ingin melakukan atraksi yang liar diatas panggung. Musik... |
| 259 | 10012001 | ⚪ Non-aktif | **Alligator Hat** | Crocodile Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_Crocodile` | Walaupun bentuknya tidak lucu, namun costum ini terbuat dari kulit buaya asli. |
| 271 | 10013501 | ⚪ Non-aktif | **Penguin Hat** | Penguin Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_Penguin` | Topi pinguin dengan paruh besar yang didesain menyerupai pinguin yang hidup d... |
| 287 | 10018201 | ⚪ Non-aktif | **Wedding Hat (Male)** | Wedding Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_WeddingM` | Topi yang digunakan oleh pengantin pria saat menikah. Membuat pemakainya terl... |
| 315 | 10002701 | ⚪ Non-aktif | **Cowboy Hat** | Cowboy Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_Cowboy` | Topi yang digunakan oleh para cowboy sherrif di kota barat. |
| 335 | 10003901 | ⚪ Non-aktif | **Maid Head band** | Maid Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_Maid` | Hair band yang digunakan oleh para pelayan wanita. |
| 357 | 10057701 | ⚪ Non-aktif | **Tiara Hairband** | Diva Hairband | 1 | Permanen | 6,300 | `Avatar_helmet_band_T-ara01` | Hiasan rambut yang digunakan oleh girlband Tiara. |
| 372 | 10038301 | ⚪ Non-aktif | **Magician hair band** | Wizard Headband | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_Magicianband` | Ikat kepala yang dipakai para penyihir, untuk menyembunyikan kekuatan magis m... |
| 374 | 10038501 | ⚪ Non-aktif | **Black magician hat** | Black Magic Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_MagicHat001` | Topi yang digunakan oleh para penyihir. Mengandung kekuatan misterius. |
| 375 | 10038601 | ⚪ Non-aktif | **Red magician hat** | Red Magic Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_MagicHat002` | Topi yang digunakan oleh para penyihir. Mengandung kekuatan misterius. |
| 376 | 10038701 | ⚪ Non-aktif | **Clown Hat** | Clown Magic Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_MagicHat003` | Topi yang digunakan oleh para badut sirkus. Mengandung kekuatan misterius. |
| 377 | 10038801 | ⚪ Non-aktif | **Dark Magician hat** | Checkered Magic Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_MagicHat004` | Topi yang digunakan oleh para penyihir. Mengandung kekuatan misterius. |
| 394 | 10043401 | ⚪ Non-aktif | **Transparant Cap** | Transparent Hat | 1 | Permanen | 6,300 | `CASH_Avatar_helmet_Empty` | Topi yang didesain untuk memamerkan model rambut pemakainya. |
| 475 | 10005701 | ⚪ Non-aktif | **Santa Hat** | Santa Hat | 1 | Permanen | 1 | `CASH_Avatar_helmet_Christmas` | Topi yang digunakan untuk merayakan hari natal. Jingle Bell !~! |
| 480 | 10006301 | ⚪ Non-aktif | **Luxury Santa Hat** | Luxurious Santa Hat | 1 | Permanen | 1 | `CASH_Avatar_helmet_ChristmasR` | Topi yang digunakan untuk merayakan hari natal. Terbuat dari bahan yang kuat ... |
| 485 | 10054501 | ⚪ Non-aktif | **Antler Hairband** | Thermal Antler | 1 | Permanen | 1 | `Avatar_helmet_Christmas_hairband` | Tanduk Rudolph. Membuatmu terlihat seperti rusa. |
| 486 | 10054601 | ⚪ Non-aktif | **Rudolph Horn** | Rudolph's Antlers | 1 | Permanen | 1 | `Avatar_helmet_ChristmasR_hairband` | Tanduk Rudolph. Membuatmu terlihat seperti rusa. |
| 487 | 10054701 | ⚪ Non-aktif | **Angel Ring** | Cherub Ring | 1 | Permanen | 1 | `Avatar_helmet_Angel_ring` | Hiasan kepala berbentuk lingkaran. Hiasan ini telah diberkati oleh para malai... |
| 500 | 10141601 | ⚪ Non-aktif | **Red Rugby Helmet** | Football Helmet (Red) | 1 | Permanen | 6,900 | `Avatar_Helmet_RUGBYR_T2` | Touch down ! Membuat pemakainya serasa bermain rugby. |
| 501 | 10141701 | ⚪ Non-aktif | **White Rugby Helmet** | Football Helmet (White) | 1 | Permanen | 6,900 | `Avatar_Helmet_RUGBYW_T2` | Touch down ! Membuat pemakainya serasa bermain rugby. |

### Avatar - Jubah & Sayap (34 item: 15 aktif, 19 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 205 | 10000701 | ✅ Aktif | **Fairy Wings** | Fairy Wings | 1 | Permanen | 14,950 | `CASH_Avatar_back_FairyWing_T2` | Sayap ini membuatmu terlihat seperti peri. |
| 206 | 10034201 | ✅ Aktif | **Dragonfly Wings** | Dragonfly Wings | 1 | Permanen | 14,950 | `CASH_Avatar_back_Dragonflywing_T2` | Sayap Capung ini akan membuat pemakainya terasa lebih ringan. |
| 207 | 10034301 | ✅ Aktif | **Blue Butterfly Wings** | Blue Butterfly Wings | 1 | Permanen | 14,950 | `CASH_Avatar_back_Bluewing_T2` | Sayap kupu-kupu cantik berwarna biru langit. Membuat pemakainya serasa dapat ... |
| 280 | 10035401 | ✅ Aktif | **Backpack** | Backpack | 1 | Permanen | 14,950 | `CASH_Avatar_back_Knapsack_T2` | Tas punggung yang digunakan oleh para pengelana. |
| 286 | 10035001 | ✅ Aktif | **Ninja Shuriken** | Ninja Star | 1 | Permanen | 14,950 | `CASH_Avatar_back_Ninja_T2` | Senjata yang dilemparkan para ninja jepang dalam pertempuran. |
| 384 | 10034401 | ✅ Aktif | **Black Devil Wings** | Black Demon Wings | 1 | Permanen | 14,950 | `CASH_Avatar_back_DevilwingB_T2` | Sayap hitam yang melambangkan kekuatan suku Elyos. Membuat pemakainya serasa ... |
| 386 | 10034601 | ✅ Aktif | **White Angel Wings** | White Angel Wings | 1 | Permanen | 14,950 | `CASH_Avatar_back_AngelwingW_T2` | Sayap putih Malaikat. Sayap ini memancarkan aura suci malaikat disekitar pema... |
| 387 | 10034701 | ✅ Aktif | **Pink Angel Wings** | Pink Angel Wings | 1 | Permanen | 14,950 | `CASH_Avatar_back_AngelwingP_T2` | Sayap pink Malaikat. Sayap ini memancarkan aura suci malaikat disekitar pemak... |
| 388 | 10034801 | ✅ Aktif | **Eagle Wing** | Heroic Eagle Wings | 1 | Permanen | 12,650 | `CASH_Avatar_back_Eaglewing_T2` | Terbang di langit biru! Sayap elang ini memberikan perasaan ingin terbang dan... |
| 390 | 10034901 | ✅ Aktif | **Turtle Shell** | Turtle Shell | 1 | Permanen | 12,650 | `CASH_Avatar_back_Tortoise_T2` | Cangkang kura-kura yang terlihat keras dan kuat! |
| 392 | 10035101 | ✅ Aktif | **Dragon Wing** | Dragon Wings | 1 | Permanen | 14,950 | `CASH_Avatar_back_Dragonwing_T2` | Tidak perlu dikatakan lagi, Sayap ini adalah bukti Keberanian !! |
| 393 | 10035201 | ✅ Aktif | **Acoustic guitar** | Guitar | 1 | Permanen | 14,950 | `CASH_Avatar_back_Guitar_T2` | Gitar akustik yang digunakan oleh para penyair cinta yang berkelana. |
| 503 | 10136001 | ✅ Aktif | **Noble Cape** | Noble Cape | 1 | Permanen | 12,650 | `Avatar_Back_Noblecape_T2` | Jubah elegan yang sering digunakan oleh para bangsawan. |
| 508 | 10120701 | ✅ Aktif | **School Bag** | School Bag | 1 | Permanen | 8,050 | `CASH_Avatar_back_SchoolBackpack_T2` | Tas sekolah dengan desain kucing hitam. Dibuat oleh desain terkenal, "Mr Don ... |
| 509 | 10120801 | ✅ Aktif | **School Bag pack** | School Bag | 1 | Permanen | 12,650 | `CASH_Avatar_back_SchoolBackpack02_T2` | Tas sekolah yang digunakan dipunggung dengan desain kucing hitam. Dibuat oleh... |
| 218 | 10036201 | ⚪ Non-aktif | **Pirate Cloak** | Pirate's Cape | 1 | Permanen | 8,100 | `Avatar_back_Emb_Pirate` | Jubah bajak laut dengan desain tengkorak di belakangnya, memberikan kesan men... |
| 229 | 10036501 | ⚪ Non-aktif | **Wanderer Muffler** | Samurai Scarf | 1 | Permanen | 20,000 | `Avatar_back_Samurai_scarf` | Syal yang digunakan oleh para pengembara yang bertualang. |
| 230 | 10036601 | ⚪ Non-aktif | **Vase of fighting spirit** | Samurai's Gourd Bottle | 1 | Permanen | 20,000 | `Avatar_back_Samurai_gourd` | Botol berisi wine yang berbau darah para korban pertempuran. |
| 231 | 10036701 | ⚪ Non-aktif | **Samurai Scroll** | Samurai Scroll | 1 | Permanen | 20,000 | `Avatar_back_Samurai_scroll` | Gulungan surat yang dikirimkan ke medan perang. Memberikan informasi mengenai... |
| 232 | 10036801 | ⚪ Non-aktif | **Samurai Rope** | Samurai Rope | 1 | Permanen | 20,000 | `Avatar_back_Samurai_rope` | Tali yang digunakan untuk mengikat tahanan yang tertangkap di medan perang. S... |
| 320 | 10037501 | ⚪ Non-aktif | **Cowboy Guitar** | Cowboy Guitar | 1 | Permanen | 8,100 | `CASH_Avatar_back_Cow_Guitar` | Senapan panjang berbentuk gitar. Sering digunakan sebagai pelengkap dekorasi. |
| 321 | 10037601 | ⚪ Non-aktif | **Cowboy Rifle** | Cowboy Gun | 1 | Permanen | 8,100 | `CASH_Avatar_back_Cow_Rifle` | Senapan yang digunakan untuk berburu. Saat ini. tidak memiliki efek lain, sel... |
| 340 | 10056201 | ⚪ Non-aktif | **Butler Cape** | Maid Cape | 1 | Permanen | 8,100 | `Avatar_back_MaidCapeM` | Jubah pelayan pria, yang pembuatannya didasarkan untuk fungsinya. |
| 341 | 10056301 | ⚪ Non-aktif | **Maid Backpack** | Maid Almighty Bag | 1 | Permanen | 8,100 | `Avatar_back_MaidBackpack` | Tas pelayanan, berisi segala keperluan yang kamu butuhkan. |
| 356 | 10057601 | ⚪ Non-aktif | **Kai Wings** | Kai Wings | 1 | Permanen | 8,100 | `Avatar_back_T-ara_wing01` | Sayap yang dibuat dengan motif Kucing hitam, "Kai". Sayap ini hanya hiasan, d... |
| 365 | 10056601 | ⚪ Non-aktif | **Clone Blue Backpack** | Blue Trainer's Backpack | 1 | Permanen | 8,100 | `Avatar_back_TrainerBack01` | Tas punggung yang berisi berbagai macam perlengkapan untuk clone. |
| 366 | 10056701 | ⚪ Non-aktif | **Clone Pink Backpack** | Pink Trainer's Backpack | 1 | Permanen | 8,100 | `Avatar_back_TrainerBack02` | Tas punggung yang berisi berbagai macam perlengkapan untuk clone. |
| 385 | 10034501 | ⚪ Non-aktif | **Red Devil Wings** | Red Demon Wings | 1 | Permanen | 8,100 | `CASH_Avatar_back_DevilwingR` | Sayap yang melambangkan kekuatan Iblis. Membuat emosi pemakainya meluap-luap. |
| 391 | 10035601 | ⚪ Non-aktif | **Angel Wings** | Angel Wings | 1 | Permanen | 8,100 | `CASH_Avatar_back_Angelwing` | Sayap malaikat yang berwarna putih. Mengeluarkan aura suci disekitar pemakainya. |
| 492 | 10037001 | ⚪ Non-aktif | **Muffler** | Luxurious Christmas Scarf | 1 | Permanen | 1 | `Avatar_back_ChristmasR_scarf` | Syal dengan model terbaru yang mempercantik penampilan. Seorang Fashionista h... |
| 493 | 10037101 | ⚪ Non-aktif | **Angel Wings** | Cherub Wings | 1 | Permanen | 1 | `Avatar_back_Christmas_wing` | Sayap yang dibuat untuk memperingati hari kelahiran Tuhan. Sayap ini telah di... |
| 494 | 10037201 | ⚪ Non-aktif | **Pink Angel Wings** | Pink Angel Wings | 1 | Permanen | 1 | `Avatar_back_Christmas_wing_P` | Sayap merah muda yang dibuat untuk memperingati hari kelahiran Tuhan. Sayap i... |
| 495 | 10037301 | ⚪ Non-aktif | **Ornamental Christmas Tree** | Decorated Christmas Tree Shield | 1 | Permanen | 1 | `Avatar_back_Christmas_Shield` | Hiasan yang digunakan pada pohon natal. |
| 496 | 10037401 | ⚪ Non-aktif | **Christmas tree** | Christmas Tree Shield | 1 | Permanen | 1 | `Avatar_back_ChristmasR_Shield` | Hiasan yang berkilau, digunakan untuk melengkapi pohon natal. |

### Avatar - Kepala & Rambut (68 item: 11 aktif, 57 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 395 | 10039401 | ✅ Aktif | **Short Hair (Male)** | Sports Hair (M) | 1 | Permanen | 9,200 | `CASH_Avatar_hair_SportM_T2` | Model rambut yang populer di musim panas. |
| 396 | 10039501 | ✅ Aktif | **Bobbed Hair (Male)** | Bowl Cut (M) | 1 | Permanen | 9,200 | `CASH_Avatar_hair_BagagiM_T2` | Model rambut seperti ember air yang terbaik. Tidak seperti namanya, model ram... |
| 397 | 10039601 | ✅ Aktif | **Mohawk Hair (Male)** | Mohawk (M) | 1 | Permanen | 9,200 | `CASH_Avatar_hair_ChickenM_T2` | Model rambut yang memberikan kesan liar dan brutal. Sangat digemari oleh para... |
| 398 | 10039701 | ✅ Aktif | **Afro Hair (Male)** | Afro (M) | 1 | Permanen | 9,200 | `CASH_Avatar_hair_AproM_T2` | Model rambut seperti lingkaran di kepala. Kamu dapat merasakan keinginan yang... |
| 399 | 10039801 | ✅ Aktif | **Fashion Bob hairstyle (female)** | Idol Hair (F) | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_GainW_T2` | Model rambut modis yang sering digunakan oleh para artis. |
| 400 | 10039901 | ✅ Aktif | **Cute pony tail hair (female)** | Ponytail (F) | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_PtW_T2` | Cute Princess! Model rambut ini, membuat setiap wanita tampak cantik. |
| 401 | 10040001 | ✅ Aktif | **Twin pony tail hair (female)** | Twintail (F) | 1 | Permanen | 9,200 | `CASH_Avatar_helmet_TtW_T2` | Model yang merupakan hasil pengembangan cute pony tail. Memberikan kesan elegan. |
| 402 | 10050501 | ✅ Aktif | **Hair A - A Tipe** | Hair A - A Type | 1 | Permanen | 9,200 | `CASH_Avatar_hair_Type_A_01_T2` |  |
| 408 | 10051101 | ✅ Aktif | **Hair B - A Tipe** | Hair B - A Type | 1 | Permanen | 9,200 | `CASH_Avatar_hair_Type_B_01_T2` |  |
| 414 | 10051701 | ✅ Aktif | **Hair C - A Tipe** | Hair C - A Type | 1 | Permanen | 9,200 | `CASH_Avatar_hair_Type_C_01_T2` |  |
| 420 | 10052301 | ✅ Aktif | **Hair D - A Tipe** | Hair D - A Type | 1 | Permanen | 9,200 | `CASH_Avatar_hair_Type_D_01_T2` |  |
| 342 | 10056401 | ⚪ Non-aktif | **Maid Hair** | Blonde Maid Hair | 1 | Permanen | 4,600 | `CASH_Avatar_hair_MaidBlondW` | Model rambut yang digunakan oleh para pelayanan wanita. Terlihat indah dan rapi. |
| 403 | 10050601 | ⚪ Non-aktif | **Hair A - B Tipe** | Hair A - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_A_02` |  |
| 404 | 10050701 | ⚪ Non-aktif | **Hair A - C Tipe** | Hair A - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_A_03` |  |
| 405 | 10050801 | ⚪ Non-aktif | **Hair A - D Tipe** | Hair A - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_A_04` |  |
| 406 | 10050901 | ⚪ Non-aktif | **Hair A - E Tipe** | Hair A - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_A_05` |  |
| 407 | 10051001 | ⚪ Non-aktif | **Hair A - F Tipe** | Hair A - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_A_06` |  |
| 409 | 10051201 | ⚪ Non-aktif | **Hair B - B Tipe** | Hair B - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_B_02` |  |
| 410 | 10051301 | ⚪ Non-aktif | **Hair B - C Tipe** | Hair B - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_B_03` |  |
| 411 | 10051401 | ⚪ Non-aktif | **Hair B - D Tipe** | Hair B - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_B_04` |  |
| 412 | 10051501 | ⚪ Non-aktif | **Hair B - E Tipe** | Hair B - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_B_05` |  |
| 413 | 10051601 | ⚪ Non-aktif | **Hair B - F Tipe** | Hair B - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_B_06` |  |
| 415 | 10051801 | ⚪ Non-aktif | **Hair C - B Tipe** | Hair C - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_C_02` |  |
| 416 | 10051901 | ⚪ Non-aktif | **Hair C - C Tipe** | Hair C - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_C_03` |  |
| 417 | 10052001 | ⚪ Non-aktif | **Hair C - D Tipe** | Hair C - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_C_04` |  |
| 418 | 10052101 | ⚪ Non-aktif | **Hair C - E Tipe** | Hair C - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_C_05` |  |
| 419 | 10052201 | ⚪ Non-aktif | **Hair C - F Tipe** | Hair C - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_C_06` |  |
| 421 | 10052401 | ⚪ Non-aktif | **Hair D - B Tipe** | Hair D - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_D_02` |  |
| 422 | 10052501 | ⚪ Non-aktif | **Hair D - C Tipe** | Hair D - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_D_03` |  |
| 423 | 10052601 | ⚪ Non-aktif | **Hair D - D Tipe** | Hair D - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_D_04` |  |
| 424 | 10052701 | ⚪ Non-aktif | **Hair D - E Tipe** | Hair D - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_D_05` |  |
| 425 | 10052801 | ⚪ Non-aktif | **Hair D - F Tipe** | Hair D - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_D_06` |  |
| 426 | 10057901 | ⚪ Non-aktif | **Hair E - A Tipe** | Hair E - A Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_E_01` |  |
| 427 | 10058001 | ⚪ Non-aktif | **Hair E - B Tipe** | Hair E - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_E_02` |  |
| 428 | 10058101 | ⚪ Non-aktif | **Hair E - C Tipe** | Hair E - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_E_03` |  |
| 429 | 10058201 | ⚪ Non-aktif | **Hair E - D Tipe** | Hair E - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_E_04` |  |
| 430 | 10058301 | ⚪ Non-aktif | **Hair E - E Tipe** | Hair E - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_E_05` |  |
| 431 | 10058401 | ⚪ Non-aktif | **Hair E - F Tipe** | Hair E - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_E_06` |  |
| 432 | 10058501 | ⚪ Non-aktif | **Hair F - A Tipe** | Hair F - A Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_F_01` |  |
| 433 | 10058601 | ⚪ Non-aktif | **Hair F - B Tipe** | Hair F - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_F_02` |  |
| 434 | 10058701 | ⚪ Non-aktif | **Hair F - C Tipe** | Hair F - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_F_03` |  |
| 435 | 10058801 | ⚪ Non-aktif | **Hair F - D Tipe** | Hair F - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_F_04` |  |
| 436 | 10058901 | ⚪ Non-aktif | **Hair F - E Tipe** | Hair F - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_F_05` |  |
| 437 | 10059001 | ⚪ Non-aktif | **Hair F - F Tipe** | Hair F - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_F_06` |  |
| 438 | 10059101 | ⚪ Non-aktif | **Hair G - A Tipe** | Hair G - A Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_G_01` |  |
| 439 | 10059201 | ⚪ Non-aktif | **Hair G - B Tipe** | Hair G - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_G_02` |  |
| 440 | 10059301 | ⚪ Non-aktif | **Hair G - C Tipe** | Hair G - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_G_03` |  |
| 441 | 10059401 | ⚪ Non-aktif | **Hair G - D Tipe** | Hair G - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_G_04` |  |
| 442 | 10059501 | ⚪ Non-aktif | **Hair G - E Tipe** | Hair G - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_G_05` |  |
| 443 | 10059601 | ⚪ Non-aktif | **Hair G - F Tipe** | Hair G - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_G_06` |  |
| 444 | 10061801 | ⚪ Non-aktif | **Hair H - A Tipe** | Hair H - A Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_H_01` |  |
| 445 | 10061901 | ⚪ Non-aktif | **Hair H - B Tipe** | Hair H - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_H_02` |  |
| 446 | 10062001 | ⚪ Non-aktif | **Hair H - C Tipe** | Hair H - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_H_03` |  |
| 447 | 10062101 | ⚪ Non-aktif | **Hair H - D Tipe** | Hair H - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_H_04` |  |
| 448 | 10062201 | ⚪ Non-aktif | **Hair H - E Tipe** | Hair H - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_H_05` |  |
| 449 | 10062301 | ⚪ Non-aktif | **Hair H - F Tipe** | Hair H - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_H_06` |  |
| 450 | 10062401 | ⚪ Non-aktif | **Hair I - A Tipe** | Hair I - A Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_I_01` |  |
| 451 | 10062501 | ⚪ Non-aktif | **Hair I - B Tipe** | Hair I - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_I_02` |  |
| 452 | 10062601 | ⚪ Non-aktif | **Hair I - C Tipe** | Hair I - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_I_03` |  |
| 453 | 10062701 | ⚪ Non-aktif | **Hair I - D Tipe** | Hair I - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_I_04` |  |
| 454 | 10062801 | ⚪ Non-aktif | **Hair I - E Tipe** | Hair I - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_I_05` |  |
| 455 | 10062901 | ⚪ Non-aktif | **Hair I - F Tipe** | Hair I - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_I_06` |  |
| 456 | 10063001 | ⚪ Non-aktif | **Hair J - A Tipe** | Hair J - A Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_J_01` |  |
| 457 | 10063101 | ⚪ Non-aktif | **Hair J - B Tipe** | Hair J - B Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_J_02` |  |
| 458 | 10063201 | ⚪ Non-aktif | **Hair J - C Tipe** | Hair J - C Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_J_03` |  |
| 459 | 10063301 | ⚪ Non-aktif | **Hair J - D Tipe** | Hair J - D Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_J_04` |  |
| 460 | 10063401 | ⚪ Non-aktif | **Hair J - E Tipe** | Hair J - E Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_J_05` |  |
| 461 | 10063501 | ⚪ Non-aktif | **Hair J - F Tipe** | Hair J - F Type | 1 | Permanen | 1,300 | `CASH_Avatar_hair_Type_J_06` |  |

### Avatar - Mata (25 item: 3 aktif, 22 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 380 | 10045101 | ✅ Aktif | **Silver Mask** | Silver Mask | 1 | Permanen | 6,325 | `Avatar_eye_SiverMask_T2` | Topeng yang membuat pemakainya lebih percaya diri... Topeng ini sering diguna... |
| 463 | 10045901 | ✅ Aktif | **Goggles** | Goggles | 1 | Permanen | 9,200 | `CASH_Avatar_eye_Gogle01_T2` | Kacamata yang melindungi mata dari angin dan pasir. |
| 465 | 10046101 | ✅ Aktif | **Black Sunglasses** | Black Rimless Sunglasses | 1 | Permanen | 6,325 | `CASH_Avatar_eye_Blacksunglasses_T2` | Kacamata hitam yang trendi. Membuat pemakainya serasa menjadi superstar. |
| 219 | 10053101 | ⚪ Non-aktif | **Black Pirate Eyepatch** | Black Pirate Eye Patch | 1 | Permanen | 4,600 | `Avatar_eye_PirateBlack` | Penutup mata yang dipakai kapten bajak laut, yang kehilangan matanya dalam pe... |
| 220 | 10053201 | ⚪ Non-aktif | **Red Pirate Eyepatch** | Red Pirate Eye Patch | 1 | Permanen | 4,600 | `Avatar_eye_PirateRed` | Penutup mata yang dipakai kapten bajak laut, yang kehilangan matanya dalam pe... |
| 221 | 10053301 | ⚪ Non-aktif | **Blue Pirate Eyepatch** | Blue Pirate Eye Patch | 1 | Permanen | 4,600 | `Avatar_eye_PirateBlue` | Penutup mata yang dipakai kapten bajak laut, yang kehilangan matanya dalam pe... |
| 233 | 10054101 | ⚪ Non-aktif | **Red Tengu mask** | Red Tengu Mask | 1 | Permanen | 20,000 | `Avatar_eye_tenmask_r` | Topeng Tengu, siluman legendaris dari jepang berhidung panjang. |
| 234 | 10054201 | ⚪ Non-aktif | **Yellow Tengu mask** | Yellow Tengu Mask | 1 | Permanen | 20,000 | `Avatar_eye_tenmask_y` | Topeng Tengu, siluman legendaris dari jepang berhidung panjang. |
| 235 | 10054301 | ⚪ Non-aktif | **Blue Tengu mask** | Blue Tengu Mask | 1 | Permanen | 20,000 | `Avatar_eye_tenmask_b` | Topeng Tengu, siluman legendaris dari jepang berhidung panjang. |
| 322 | 10045401 | ⚪ Non-aktif | **Western black sunglasses** | Black Sunglasses | 1 | Permanen | 4,600 | `Avatar_eye_Cow_blackglass` | Kacamata hitam yang sering digunakan para koboy di negeri barat. |
| 323 | 10045501 | ⚪ Non-aktif | **Western brown sunglasses** | Brown Sunglasses | 1 | Permanen | 4,600 | `Avatar_eye_Cow_brownglass` | Kacamata coklat yang sering digunakan para koboy di negeri barat. |
| 324 | 10045601 | ⚪ Non-aktif | **Western red sunglasses** | Red Sunglasses | 1 | Permanen | 4,600 | `Avatar_eye_Cow_redglass` | Kacamata merah yang sering digunakan para koboy di negeri barat. |
| 343 | 10046501 | ⚪ Non-aktif | **Butler Glasses** | Butler Glasses | 1 | Permanen | 4,600 | `CASH_Avatar_eye_Butler` | Siap melayani anda tuan… Kacamata yang digunakan para pelayan laki-laki. |
| 367 | 10056801 | ⚪ Non-aktif | **Clone Red Goggles** | Red Trainer's Goggles | 1 | Permanen | 4,600 | `Avatar_eye_Trainer_RedGoggle` | Kacamata yang melindungi mata dari angin dan debu. |
| 368 | 10056901 | ⚪ Non-aktif | **Clone Blue Goggles** | Blue Trainer's Goggles | 1 | Permanen | 4,600 | `Avatar_eye_Trainer_BlueGoggle` | Kacamata yang melindungi mata dari angin dan debu. |
| 381 | 10045201 | ⚪ Non-aktif | **Zorro Mask** | Black Mask | 1 | Permanen | 4,600 | `Avatar_eye_BlackMask` | Topeng yang digunakan Zorro, pembela keadilan yang beraksi di malam hari. |
| 382 | 10045301 | ⚪ Non-aktif | **Turtle Mask** | Ninja Turtles Mask | 1 | Permanen | 4,600 | `Avatar_eye_NinjaTurtle` | Kawabangga!! Membuatmu terlihat seperti Kura-kura ninja. |
| 464 | 10046001 | ⚪ Non-aktif | **Blue Sunglasses** | Blue Rimless Sunglasses | 1 | Permanen | 4,600 | `CASH_Avatar_eye_Brownsunglasses` | Kacamata biru yang trendi. Membuat pemakainya serasa menjadi superstar. |
| 466 | 10046201 | ⚪ Non-aktif | **Simple wind brown sunglasses** | Chic Man Sunglasses | 1 | Permanen | 4,600 | `CASH_Avatar_eye_Revivalblown` | Kacamata model terbaru untuk para fashionista. Membuatmu terlihat lebih keren. |
| 467 | 10046301 | ⚪ Non-aktif | **Simple wind black sunglasses** | Simple Black Sunglasses | 1 | Permanen | 4,600 | `CASH_Avatar_eye_Revivalblack` | Kacamata model terbaru untuk para fashionista. Membuatmu terlihat lebih keren. |
| 468 | 10046401 | ⚪ Non-aktif | **Simple wind green sunglasses** | Fashionable Sunglasses | 1 | Permanen | 4,600 | `CASH_Avatar_eye_Revivalgreen` | Kacamata model terbaru untuk para fashionista. Membuatmu terlihat lebih keren. |
| 488 | 10054801 | ⚪ Non-aktif | **Santa's eyebrow** | Santa Eyebrows | 1 | Permanen | 1 | `Avatar_eye_SantaEye` | Alis tebal yang motifnya dibuat dari alis tebal Sinterklas. |
| 489 | 10054901 | ⚪ Non-aktif | **Santa's glasses** | Santa Glasses | 1 | Permanen | 1 | `Avatar_eye_SantaEye_R` | Kacamata yang dipakai sinterklas untuk membaca. |
| 490 | 10055101 | ⚪ Non-aktif | **Shining Reindeer Red Nose** | Rudolph's Nose | 1 | Permanen | 1 | `Avatar_eye_DeerNose_R` | Hiasan hidung merah Rudolph, membuatmu terlihat seperti Rudolph. |
| 502 | 10147001 | ⚪ Non-aktif | **Rimless Sunglasses** | Half-rimmed Glasses | 1 | Permanen | 6,325 | `Avatar_Eye_Rimlessglasses_T2` | Kacamata tanpa bingkai, populer di kalangan anak muda. |

### Avatar - Sarung Tangan (25 item: 15 aktif, 10 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 203 | 10000501 | ✅ Aktif | **Fairy Gloves** | Fairy Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_FairyM_T2` | Model sarung tangan ini dibuat setelah peri hutan berpetualang melintasi kota... |
| 242 | 10001801 | ✅ Aktif | **Officer Gloves** | Pirke General's Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_POfficerM_T2` | Sarung tangan petugas yang rendah hati, Digunakan officer Pirke saat bertugas. |
| 253 | 10009301 | ✅ Aktif | **Mummy Gloves** | Mummy Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_MummyM_T2` | Kostum mummi yang sering digunakan dalam film horor. Terbuat dari perban yang... |
| 257 | 10011701 | ✅ Aktif | **Dog Gloves** | Puppy Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_Dog_T2` | Costum tangan anjing yang lucu. Dibuat dari bulu yang halus, membuat orang-or... |
| 265 | 10012701 | ✅ Aktif | **Koala Gloves** | Koala Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_Koala_T2` | Bagian tangan dari kostum Koala yang lucu. |
| 269 | 10013201 | ✅ Aktif | **Panda Gloves** | Panda Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_panda_T2` | Black & White ! Panda panda panda !! |
| 278 | 10014301 | ✅ Aktif | **Explorer Gloves** | Explorer Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_ExplorerM_T2` | Kompas di tangan kiri, Peta di tangan kanan, dan teleskop menggantung di lehe... |
| 284 | 10023701 | ✅ Aktif | **Ninja Gloves (Male)** | Ninja Gloves (M) | 1 | Permanen | 8,050 | `CASH_Avatar_hand_NinjahandM_T2` | Sarung tangan yang digunakan para ninja, untuk melindungi tangan mereka saat ... |
| 298 | 10009901 | ✅ Aktif | **Military Uniform Gloves** | Marching Band Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_MilitaryBandM_T2` | Sarung tangan Militer yang digunakan oleh para prajurit. Membuatnya pemakainy... |
| 302 | 10015901 | ✅ Aktif | **Butler's Gloves (Male)** | Butler Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_ButlerM_T2` | Sarung tangan yang digunakan oleh Butler, Pelayan pria. |
| 307 | 10010501 | ✅ Aktif | **Military Gloves** | Military Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_MilitaryM_T2` | Sarung tangan militer yang membuatmu terlihat lebih berwibawa. |
| 312 | 10027801 | ✅ Aktif | **Wizard Gloves (Male)** | Wizard Gloves | 1 | Permanen | 8,050 | `Avatar_hand_MagicianM_T2` | Sarung tangan yang membuatmu terlihat seperti penyihir. |
| 348 | 10015401 | ✅ Aktif | **Pajama Gloves** | Pajama Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_PajamaM_T2` | Sarung tangan yang digunakan untuk tidur. Memberikan kenyamanan pemakainya. |
| 354 | 10016501 | ✅ Aktif | **T-ara Gloves** | Diva Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_T-ara_T2` | Sarung tangan yang dibuat dengan motif tangan kucing. |
| 363 | 10007301 | ✅ Aktif | **Clone trainer gloves** | Clone Trainer Gloves | 1 | Permanen | 8,050 | `CASH_Avatar_hand_CloneTrainer_T2` | Sarung tangan dari bahan spesial yang dibuat khusus untuk melindungi pergelan... |
| 216 | 10001201 | ⚪ Non-aktif | **Pirate Glove** | Pirate Gloves | 1 | Permanen | 6,300 | `CASH_Avatar_hand_PirateM` | Sarung tangan bajak laut dan kompas? Tunggu apa lagi ? segera berlayar dan te... |
| 227 | 10004601 | ⚪ Non-aktif | **Samurai Gloves** | Samurai Wrist Pads | 1 | Permanen | 20,000 | `CASH_Avatar_hand_Samurai` | Sarung tangan yang melindungi pergelangan tangan saat menggunakan pedang. |
| 248 | 10005401 | ⚪ Non-aktif | **Punk Gloves** | Punker Gloves | 1 | Permanen | 6,300 | `CASH_Avatar_hand_PunkM` | Sarung tangan ini membuatmu ingin melakukan atraksi yang liar diatas panggung... |
| 261 | 10012201 | ⚪ Non-aktif | **Alligator Gloves** | Crocodile Gloves | 1 | Permanen | 6,300 | `CASH_Avatar_hand_Crocodile` | Sarung tangan yang keras dan tebal.Terbuat dari kulit buaya asli. |
| 273 | 10013701 | ⚪ Non-aktif | **Penguin Gloves** | Penguin Gloves | 1 | Permanen | 6,300 | `CASH_Avatar_hand_Penguin` | Sarung tangan pinguin  yang didesain menyerupai tangan pinguin yang hidup di ... |
| 289 | 10018501 | ⚪ Non-aktif | **Wedding Gloves (Male)** | Wedding Gloves | 1 | Permanen | 6,300 | `CASH_Avatar_hand_WeddingM` | Sarung tangan yang digunakan oleh pengantin pria saat menikah. Membuat pemaka... |
| 318 | 10003001 | ⚪ Non-aktif | **Cowboy Gloves** | Cowboy Gloves | 1 | Permanen | 6,300 | `CASH_Avatar_hand_CowboyM` | Sarung tangan yang digunakan oleh para cowboy sherrif di kota barat. Sarung t... |
| 338 | 10004201 | ⚪ Non-aktif | **Maid Gloves** | Maid Gloves | 1 | Permanen | 6,300 | `CASH_Avatar_hand_Maid` | Sarung tangan yang digunakan oleh para pelayan wanita. |
| 478 | 10006001 | ⚪ Non-aktif | **Santa Gloves** | Santa Mittens | 1 | Permanen | 1 | `CASH_Avatar_hand_Christmas` | Sarung tangan yang didesain untuk melindungi tangan dari hawa dingin di hari ... |
| 483 | 10006601 | ⚪ Non-aktif | **Luxury Santa Gloves** | Luxurious Santa Mittens | 1 | Permanen | 1 | `CASH_Avatar_hand_ChristmasR` | Sarung tangan yang didesain untuk melindungi tangan dari hawa dingin di hari ... |

### Avatar - Sepatu (28 item: 18 aktif, 10 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 204 | 10000601 | ✅ Aktif | **Fairy Shoes** | Fairy Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_FairyM_T2` | Model sepatu ini dibuat setelah peri hutan berpetualang melintasi kota Haz da... |
| 243 | 10001901 | ✅ Aktif | **Officer Shoes** | Pirke General's Boots | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_POfficerM_T2` | Sepatu petugas yang rendah hati, Digunakan officer Pirke saat bertugas. |
| 254 | 10009401 | ✅ Aktif | **Mummy Boots** | Mummy Boots | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_MummyM_T2` | Kostum mummi yang sering digunakan dalam film horor. Terbuat dari perban yang... |
| 258 | 10011801 | ✅ Aktif | **Dog Shoes** | Puppy Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_Dog_T2` | Costum kaki anjing yang lucu. Dibuat dari bulu yang halus, membuat orang-oran... |
| 266 | 10012801 | ✅ Aktif | **Koala Shoes** | Koala Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_Koala_T2` | Bagian kaki dari kostum Koala yang lucu. |
| 270 | 10013301 | ✅ Aktif | **Panda Shoes** | Panda Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_panda_T2` | Black & White ! Panda panda panda !! |
| 279 | 10014401 | ✅ Aktif | **Explorer Shoes** | Explorer Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_ExplorerM_T2` | Kompas di tangan kiri, Peta di tangan kanan, dan teleskop menggantung di lehe... |
| 285 | 10023801 | ✅ Aktif | **Ninja boots (Male)** | Ninja Boots (M) | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_NinjabootsM_T2` | Sepatu yang didesain khusus untuk para ninja, agar dapat bergerak cepat. |
| 294 | 10019601 | ✅ Aktif | **Sailor's Shoes (Male)** | Sailor Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_SeraUniformM_T2` | Sepatu yang digunakan oleh para Pelaut. Membuat pemakainya terlihat rapi dan ... |
| 299 | 10010001 | ✅ Aktif | **Military Uniform Boots** | Marching Band Boots | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_MilitaryBandM_T2` | Sepatu Militer yang digunakan oleh para prajurit. Membuatnya pemakainya terli... |
| 303 | 10016001 | ✅ Aktif | **Butler's Shoes (Male)** | Butler Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_ButlerM_T2` | Sepatu yang digunakan oleh Butler, Pelayan pria. |
| 308 | 10010601 | ✅ Aktif | **Military Boots** | Military Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_MilitaryM_T2` | Sepatu militer yang membuatmu terlihat lebih berwibawa. |
| 313 | 10027901 | ✅ Aktif | **Wizard Shoes (Male)** | Wizard Shoes | 1 | Permanen | 8,050 | `Avatar_shoes_MagicianM_T2` | Sepatu yang membuatmu terlihat seperti penyihir. |
| 349 | 10015501 | ✅ Aktif | **Pajama Shoes** | Pajama Slippers | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_PajamaM_T2` | Sepatu yang digunakan untuk tidur. Memberikan kenyamanan pemakainya. |
| 355 | 10016601 | ✅ Aktif | **T-ara Shoes** | Diva Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_T-ara_T2` | Sarung tangan yang dibuat dengan motif kaki kucing. |
| 364 | 10007401 | ✅ Aktif | **Clone trainer shoes** | Clone Trainer Boots | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_CloneTrainer_T2` | Sepatu casual yang dapat dipakai kapan saja. Memberikan kenyamanan pada pemak... |
| 473 | 10027301 | ✅ Aktif | **Fin** | Flippers | 1 | Permanen | 6,900 | `Avatar_shoes_Diver_T2` | Sepatu berbentuk sirip, sehingga memudahkan penyelam untuk berenang di dasar ... |
| 507 | 10120501 | ✅ Aktif | **School Uniform Shoes** | School Uniform Shoes | 1 | Permanen | 8,050 | `CASH_Avatar_shoes_school_T2` | Sepatu sekolah yang dirancang oleh desainer terkenal. Pemakainya akan terliha... |
| 217 | 10001301 | ⚪ Non-aktif | **Pirate Shoes** | Pirate Shoes | 1 | Permanen | 6,300 | `CASH_Avatar_shoes_PirateM` | Sepatu bajak laut dan kompas? Tunggu apa lagi ? segera berlayar dan temukan h... |
| 228 | 10004701 | ⚪ Non-aktif | **Samurai Shoes** | Samurai Clogs | 1 | Permanen | 20,000 | `CASH_Avatar_shoes_Samurai` | Sepatu kayu yang dirancang untuk memudahkan pemakainya bertempur, walau dalam... |
| 249 | 10005501 | ⚪ Non-aktif | **Punk Shoes** | Punker Shoes | 1 | Permanen | 6,300 | `CASH_Avatar_shoes_PunkM` | Sepatu ini membuatmu ingin melakukan atraksi yang liar diatas panggung. Musik... |
| 262 | 10012301 | ⚪ Non-aktif | **Alligator Shoes** | Crocodile Shoes | 1 | Permanen | 6,300 | `CASH_Avatar_shoes_Crocodile` | Sepatu yang keras dan tebal.Terbuat dari kulit buaya asli. |
| 274 | 10013801 | ⚪ Non-aktif | **Penguin Shoes** | Penguin Shoes | 1 | Permanen | 6,300 | `CASH_Avatar_shoes_Penguin` | Sepatu pinguin  yang didesain menyerupai kaki pinguin yang hidup di daerah sa... |
| 290 | 10018601 | ⚪ Non-aktif | **Wedding Shoes (Male)** | Wedding Dress Shoes | 1 | Permanen | 6,300 | `CASH_Avatar_shoes_WeddingM` | Sepatu yang digunakan oleh pengantin pria saat menikah. Membuat pemakainya te... |
| 319 | 10003101 | ⚪ Non-aktif | **Cowboy Shoes** | Cowboy Boots | 1 | Permanen | 6,300 | `CASH_Avatar_shoes_CowboyM` | Sepatu yang digunakan oleh para cowboy sherrif di kota barat. Sepatu ini meny... |
| 339 | 10004301 | ⚪ Non-aktif | **Maid Shoes** | Maid Shoes | 1 | Permanen | 6,300 | `CASH_Avatar_shoes_Maid` | Sepatu yang digunakan oleh para pelayan wanita. |
| 479 | 10006101 | ⚪ Non-aktif | **Santa Boots** | Santa Boots | 1 | Permanen | 1 | `CASH_Avatar_shoes_Christmas` | Sepatu bulu yang dibuat untuk menghangatkan kaki di hari Natal yang dingin. J... |
| 484 | 10006701 | ⚪ Non-aktif | **Luxury Santa Boots** | Luxurious Santa Boots | 1 | Permanen | 1 | `CASH_Avatar_shoes_ChristmasR` | Sepatu bulu yang dibuat untuk menghangatkan kaki di hari Natal yang dingin. T... |

### Avatar - Wajah (15 item: 4 aktif, 11 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 250 | 10009001 | ✅ Aktif | **Mummy Mask** | Mummy Mask | 1 | Permanen | 9,200 | `CASH_Avatar_face_MummyM_T2` | Topeng mummi yang sering digunakan dalam film horor. Terbuat dari perban yang... |
| 378 | 10043901 | ✅ Aktif | **Gas Mask** | Gas Mask | 1 | Permanen | 9,200 | `CASH_Avatar_face_Gasmask_T2` | Topeng yang dapat menghalau bau apapun. |
| 498 | 10060501 | ✅ Aktif | **Cross Sticker** | Symbol of Unity | 1 | Permanen | 6,325 | `Avatar_face_Sticker_Guild01_T2` | Stiker dengan desain sederhana, yang dapat ditempelkan di wajah. Memberikan k... |
| 499 | 10060601 | ✅ Aktif | **Shield Sticker** | Sticker of Unity | 1 | Permanen | 6,325 | `Avatar_face_Sticker_Guild02_T2` | Stiker dengan desain perisai, yang dapat ditempelkan di wajah. Memberikan kes... |
| 236 | 10054401 | ⚪ Non-aktif | **Fox mask** | Fox Mask | 1 | Permanen | 20,000 | `Avatar_eye_foxmask` | Topeng rubah yang digunakan untuk menyembunyikan identitas. Digunakan oleh pa... |
| 244 | 10005001 | ⚪ Non-aktif | **Punk Mask** | Punker Mask | 1 | Permanen | 4,600 | `CASH_Avatar_face_PunkM` | Topeng ini membuatmu ingin melakukan atraksi yang liar diatas panggung. Musik... |
| 325 | 10044401 | ⚪ Non-aktif | **Red Mask** | Red Burglar's Mask | 1 | Permanen | 4,600 | `Avatar_face_RobberMask` | Tidak seperti warna hitam, Topeng merah ini mengexpresikan pemakainya. |
| 326 | 10044501 | ⚪ Non-aktif | **Black Mask** | Black Burglar's Mask | 1 | Permanen | 4,600 | `Avatar_face_RobberMask002` | Topeng yang dirancang untuk bersembunyi di kegelapan. Jangan biarkan lawan me... |
| 327 | 10044601 | ⚪ Non-aktif | **Star Mask** | Black Star Mask | 1 | Permanen | 4,600 | `Avatar_face_starmask` | Topeng dengan pola bintang yang digunakan pada para pelanggar hukum. Topeng i... |
| 328 | 10044701 | ⚪ Non-aktif | **Fire Mask** | Fire Bird Mask | 1 | Permanen | 4,600 | `Avatar_face_firemask` | Topeng dengan pola phoenix yang digunakan pada para pelanggar hukum. Topeng i... |
| 329 | 10044801 | ⚪ Non-aktif | **Blue Mask** | Blue Check Mask | 1 | Permanen | 4,600 | `Avatar_face_bluemask` | Topeng berwarna biru laut yang digunakan pada para pelanggar hukum. Topeng in... |
| 369 | 10057001 | ⚪ Non-aktif | **Clone Sticker (Sea Urchin)** | Clone Sticker (Sea Urchin) | 1 | Permanen | 3,500 | `Avatar_face_Trainer_01` | Stiker berbentuk Sea Urchin yang dapat ditempelkan di wajah. |
| 370 | 10057101 | ⚪ Non-aktif | **Clone Sticker (Sky Mushroom)** | Clone Sticker (Sky Mushroom) | 1 | Permanen | 3,500 | `Avatar_face_Trainer_02` | Stiker berbentuk Sky Mushroom yang dapat ditempelkan di wajah. |
| 379 | 10044001 | ⚪ Non-aktif | **Clown mask** | Pierrot Mask | 1 | Permanen | 4,600 | `CASH_Avatar_face_PierrorMask` | Topeng badut yang tersenyum. Terkandung kesedihan dibalik senyuman topeng ini. |
| 491 | 10055201 | ⚪ Non-aktif | **Santa's beard** | Santa Beard | 1 | Permanen | 1 | `Avatar_eye_Christmas_beard` | Ciri khas Sinterklas, Janggut putih. Dipakai bersamaan dengan eyebrow, akan s... |

### Bantuan - Fungsional (46 item: 33 aktif, 13 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 1 | 20060110 | ✅ Aktif | **Craftman Whetstone** | Artisan's Whetstone | 5 | Permanen | 1,500 | `CASH_RepairKit_etc` | Peralatan yang dapat mengembalikan daya tahan equipment kapan saja dan dimana... |
| 2 | 20060120 | ✅ Aktif | **Craftman Whetstone** | Artisan's Whetstone | 11 | Permanen | 2,900 | `CASH_RepairKit_etc` | Peralatan yang dapat mengembalikan daya tahan equipment kapan saja dan dimana... |
| 4 | 20060310 | ✅ Aktif | **WareHouse Ticket** | Storage Remote Control | 1 | 7 Hari | 2,900 | `CASH_Scroll_RemoteCShop` | Kamu dapat membuka warehouse dimana saja, walaupun tidak berada didepan wareh... |
| 5 | 20060320 | ✅ Aktif | **WareHouse Ticket** | Storage Remote Control | 1 | 30 Hari | 5,900 | `CASH_Scroll_RemoteCShop` | Kamu dapat membuka warehouse dimana saja, walaupun tidak berada didepan wareh... |
| 7 | 20060510 | ✅ Aktif | **WareHouse Expansion** | Storage Extension Scroll | 1 | Permanen | 2,900 | `CASH_warehousescroll_etc` | Menambah jumlah slot di WareHouse. |
| 24 | 20061810 | ✅ Aktif | **Kai Bag (15 squares)** | Kai Bag (15 slot) | 1 | Permanen | 2,900 | `CASH_Bag1_etc` | Meningkatkan jumlah slot inventory. (Dapat digunakan untuk WareHouse, Guild W... |
| 25 | 20061910 | ✅ Aktif | **Kai Bag (20 squares)** | Kai Bag (20 slot) | 1 | Permanen | 5,900 | `CASH_Bag2_etc` | Meningkatkan jumlah slot inventory. (Dapat digunakan untuk WareHouse, Guild W... |
| 33 | 20071610 | ✅ Aktif | **Low Chaos Memory** | Basic Chaotic Memory | 1 | Permanen | 9,200 | `CASH_chaosmemory_Lv29` | [Lv1 ~ 29] Mereset ulang skill yang telah dipelajari. Skill point yang terpak... |
| 34 | 20071710 | ✅ Aktif | **Medium Chaos Memory** | Intermediate Chaotic Memory | 1 | Permanen | 17,940 | `CASH_chaosmemory_Lv49` | [Lv30 ~ 49] Mereset ulang skill yang telah dipelajari. Skill point yang terpa... |
| 96 | 20064610 | ✅ Aktif | **Pet time extention** | Pet Extension | 1 | Permanen | 2,300 | `CASH_AutoPet_Renew` | Menambah durasi Pet yang diinginkan selama 30 hari. |
| 100 | 20066110 | ✅ Aktif | **Golden Key** | Golden Key | 1 | Permanen | 700 | `CASH_GoldenKey_01` | Kunci yang digunakan untuk membuka Golden Box. |
| 101 | 20066120 | ✅ Aktif | **Golden Key** | Golden Key | 10 | Permanen | 6,400 | `CASH_GoldenKey_01` | Kunci yang digunakan untuk membuka Golden Box. |
| 102 | 20065010 | ✅ Aktif | **Wealiz** | Werith | 1 | 30 Hari | 3,700 | `CASH_ItemAutoPet_A` | Wealiz adalah pesawat luar angkasa yang cerdas. Datang untuk menjelajahi plan... |
| 104 | 20065210 | ✅ Aktif | **Walkie Harvey** | Havi-Wiki | 1 | 30 Hari | 3,700 | `CASH_ItemAutoPet_C` | Walkie Harvey telah datang dan dia siap untuk membantumu melindungi alam. Dia... |
| 105 | 20071110 | ✅ Aktif | **Sage Crusader** | Sage's Crusaders | 1 | 30 Hari | 3,700 | `CASH_ItemAutoPet_FairySoldier` | Bertugas melindungi Holy Sage, yang dalam petualangan menyelesaikan misi suci. |
| 106 | 20071310 | ✅ Aktif | **School Girl** | Hamong-Hamong | 1 | 30 Hari | 3,700 | `CASH_ItemAutoPet_Schoolgirl` | Ketua murid dengan bentuk kucing kecil hitam. Walaupun memiliki karakter yang... |
| 108 | 20065610 | ✅ Aktif | **Clone Rename Card** | Clone Rename Card | 1 | Permanen | 900 | `CASH_Scroll_CloneRename` | Kartu yang berguna untuk merubah nama Clone mu. |
| 109 | 20072210 | ✅ Aktif | **Guild Rename Card** | Gulld Rename Card | 1 | Permanen | 6,950 | `CASH_Scroll_GuildRename` | Kartu yang berguna untuk merubah nama Guild mu. |
| 111 | 20065810 | ✅ Aktif | **Sale Coupon Shop** | Auction Additional Ticket (+8) | 1 | 7 Hari | 2,900 | `CASH_SaleCoupon_etc` | Menambah jumlah item (+8) yang dapat dijual pada toko pribadi, dan mengurangi... |
| 112 | 20065820 | ✅ Aktif | **Sale Coupon Shop** | Auction Additional Ticket (+8) | 1 | 30 Hari | 5,900 | `CASH_SaleCoupon_etc` | Menambah jumlah item (+8) yang dapat dijual pada toko pribadi, dan mengurangi... |
| 113 | 20065910 | ✅ Aktif | **Store Searching (Period)** | Auction Reseach Ticket (Period) | 1 | 7 Hari | 1,500 | `CASH_stsearch_etc` | Kamu dapat mencari Toko dan membeli dari toko tersebut kapan saja dan dimana ... |
| 114 | 20065920 | ✅ Aktif | **Store Searching (Period)** | Auction Reseach Ticket (Period) | 1 | 30 Hari | 3,700 | `CASH_stsearch_etc` | Kamu dapat mencari Toko dan membeli dari toko tersebut kapan saja dan dimana ... |
| 118 | 20072110 | ✅ Aktif | **Shop License** | Personal Store Ticket | 1 | 7 Hari | 1,500 | `CASH_shop_premiumst01_etc` | Dengan surat ini, kamu dapat membuka Toko Pribadi (15 Spaces) kapan saja. (Ha... |
| 119 | 20072120 | ✅ Aktif | **Shop License** | Personal Store Ticket | 1 | 30 Hari | 3,700 | `CASH_shop_premiumst01_etc` | Dengan surat ini, kamu dapat membuka Toko Pribadi (15 Spaces) kapan saja. (Ha... |
| 135 | 20082501 | ✅ Aktif | **Avatar Dye** | Avatar Dye | 1 | Permanen | 1,150 | `CASH_ColorDyes_Avartar` | Avatarmu dapat diwarnai menggunakan benda ini. |
| 139 | 20081101 | ✅ Aktif | **Color Dyes** | Almighty Dye | 1 | Permanen | 1,500 | `CASH_ColorDyes_All` | Cat yang dapat merubah warna avatar dan Clone. Expresikan jiwa seni mu! |
| 140 | 20081111 | ✅ Aktif | **Color Dyes** | Almighty Dye | 11 | Permanen | 15,000 | `CASH_ColorDyes_All` | Cat yang dapat merubah warna avatar dan Clone. Expresikan jiwa seni mu! |
| 170 | 20072301 | ✅ Aktif | **Sealing Stone** | Sealing Stone | 10 | Permanen | 5,850 | `CASH_Scroll_SealStone` | Digunakan untuk membuat item yang tidak bisa ditransaksikan menjadi dapat dit... |
| 171 | 20072350 | ✅ Aktif | **Sealing Stone** | Sealing Stone | 50 | Permanen | 23,400 | `CASH_Scroll_SealStone` | Digunakan untuk membuat item yang tidak bisa ditransaksikan menjadi dapat dit... |
| 172 | 20072399 | ✅ Aktif | **Sealing Stone** | Sealing Stone | 100 | Permanen | 40,950 | `CASH_Scroll_SealStone` | Digunakan untuk membuat item yang tidak bisa ditransaksikan menjadi dapat dit... |
| 174 | 20065501 | ✅ Aktif | **Little Angel** | Cherub | 1 | 30 Hari | 3,700 | `Cash_Itemautopet_ANGEL` | Tidak seperti penampilannya, malaikat kecil ini memiliki kemampuan untuk memu... |
| 511 | 20071201 | ✅ Aktif | **BlackCat Fairy** | Black Cat Fairy | 1 | 30 Hari | 3,700 | `CASH_ItemAutoPet_kuruneko` |  |
| 512 | 20071401 | ✅ Aktif | **Kai Jr** | Orange Kai | 1 | 30 Hari | 3,700 | `ETC_Event_ItemAutoPet_Kai02_r` | Kai, kucing yang dikirim untuk menemanimu berpetualang di benua Ariel. |
| 26 | 20062010 | ⚪ Non-aktif | **Kai Bag (25 squares)** | Kai Bag (25 slot) | 1 | Permanen | 11,800 | `CASH_Bag3_etc` | Meningkatkan jumlah slot inventory. (Dapat digunakan untuk WareHouse, Guild W... |
| 27 | 20061210 | ⚪ Non-aktif | **Exp Charger (Lv20)** | EXP Saving Chair | 1 | Permanen | 600 | `CASH_ExpCharger_etc` | Ketika membunuh monster, kamu memperoleh tambahan EXP sebesar 20% dari EXP ya... |
| 28 | 20061310 | ⚪ Non-aktif | **Exp Charger (LV30)** | EXP Saving Chair | 1 | Permanen | 700 | `CASH_ExpCharger02_etc` | Ketika membunuh monster, kamu memperoleh tambahan EXP sebesar 20% dari EXP ya... |
| 29 | 20061410 | ⚪ Non-aktif | **Exp Capsule (Lv40)** | EXP Saving Capsule | 1 | Permanen | 900 | `CASH_ExpChargerB_01_etc` | Ketika membunuh monster, kamu memperoleh tambahan EXP sebesar 20% dari EXP ya... |
| 30 | 20061510 | ⚪ Non-aktif | **Exp Capsule (Lv50)** | EXP Saving Capsule | 1 | Permanen | 1,000 | `CASH_ExpChargerB_02_etc` | Ketika membunuh monster, kamu memperoleh tambahan EXP sebesar 20% dari EXP ya... |
| 31 | 20061610 | ⚪ Non-aktif | **Exp Carpet Bear (Lv60)** | EXP Saving Red Bear Carpet | 1 | Permanen | 1,200 | `CASH_ExpChargerC_01_etc` | Ketika membunuh monster, kamu memperoleh tambahan EXP sebesar 20% dari EXP ya... |
| 32 | 20061710 | ⚪ Non-aktif | **Exp Carpet Bear (Lv70)** | EXP Saving Polar Bear Carpet | 1 | Permanen | 1,300 | `CASH_ExpChargerC_02_etc` | Ketika membunuh monster, kamu memperoleh tambahan EXP sebesar 20% dari EXP ya... |
| 35 | 20071810 | ⚪ Non-aktif | **High Chaos Memory** | Superior Chaotic Memory | 1 | Permanen | 34,800 | `CASH_chaosmemory_Lv69` | [Lv50 ~ 69] Mereset ulang skill yang telah dipelajari. Skill point yang terpa... |
| 103 | 20065110 | ⚪ Non-aktif | **Twinkle Fairy** | Twinkle | 1 | 30 Hari | 3,700 | `CASH_ItemAutoPet_B` | Walaupun lucu, Peri kecil ini sangatlah posesif. Dia berpikir semua hal milik... |
| 107 | 20062201 | ⚪ Non-aktif | **Secondary Skill Scroll** | Skill Tree Scroll | 1 | Permanen | 26,000 | `CASH_SkillTreeScroll_etc` | Scroll ini dapat menambahkan 1 tab skill tree yang dapat membantumu mengatur ... |
| 110 | 20065710 | ⚪ Non-aktif | **Character Rename Card** | Rename Card | 1 | Permanen | 10,000 | `CASH_Scroll_CHRename` | Kartu yang berguna untuk merubah nama karaktermu. |
| 132 | 20073201 | ⚪ Non-aktif | **Fairy Repair Kit** | Master's Whetstone | 1 | Permanen | 10,000 | `CASH_RepairKit_All_etc` | Repair kit yang dibuat oleh para peri. Dengan alat ini, kamu dapat mengembali... |
| 133 | 20073211 | ⚪ Non-aktif | **Fairy Repair Kit** | Master's Whetstone | 11 | Permanen | 100,000 | `CASH_RepairKit_All_etc` | Repair kit yang dibuat oleh para peri. Dengan alat ini, kamu dapat mengembali... |

### Bantuan - Gulungan (30 item: 10 aktif, 20 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 8 | 20060610 | ✅ Aktif | **World Warp** | World Warp Scroll | 5 | Permanen | 400 | `CASH_worldwarp_etc` | Kamu dapat berpindah tempat kemanapun di peta yang telah terbuka menggunakan ... |
| 9 | 20060620 | ✅ Aktif | **World Warp** | World Warp Scroll | 20 | Permanen | 1,300 | `CASH_worldwarp_etc` | Kamu dapat berpindah tempat kemanapun di peta yang telah terbuka menggunakan ... |
| 10 | 20060630 | ✅ Aktif | **World Warp** | World Warp Scroll | 50 | Permanen | 2,900 | `CASH_worldwarp_etc` | Kamu dapat berpindah tempat kemanapun di peta yang telah terbuka menggunakan ... |
| 17 | 20060910 | ✅ Aktif | **Spellbook of the Resurrection** | Revival Scroll | 5 | Permanen | 2,900 | `CASH_odd_Nresurrectionscroll_etc` | Scroll ini dapat menghidupkan kembali karakter yang terbunuh, tanpa terkena e... |
| 18 | 20060920 | ✅ Aktif | **Spellbook of the Resurrection** | Revival Scroll | 11 | Permanen | 5,900 | `CASH_odd_Nresurrectionscroll_etc` | Scroll ini dapat menghidupkan kembali karakter yang terbunuh, tanpa terkena e... |
| 19 | 20060930 | ✅ Aktif | **Spellbook of the Resurrection** | Revival Scroll | 50 | Permanen | 22,100 | `CASH_odd_Nresurrectionscroll_etc` | Scroll ini dapat menghidupkan kembali karakter yang terbunuh, tanpa terkena e... |
| 514 | 20070701 | ✅ Aktif | **Edgy Growth Scroll (3 hours)** | EXP. Rush Up Scroll (3 hrs) | 1 | 60 Menit | 1,550 | `CASH_Scroll_EXPUPS3H_02` | Meningkatkan EXP yang didapat sebesar 500% selama periode tertentu. |
| 515 | 20070711 | ✅ Aktif | **Edgy Growth Scroll (3 hours)** | EXP. Rush Up Scroll (3 hrs) | 11 | 60 Menit | 15,000 | `CASH_Scroll_EXPUPS3H_02` | Meningkatkan EXP yang didapat sebesar 500% selama periode tertentu. |
| 516 | 20070801 | ✅ Aktif | **Edgy Growth Scroll (3 days)** | EXP. Rush Up Scroll (3 Days) | 1 | 3 Hari | 6,200 | `CASH_Scroll_EXPUPS3D_02` | Meningkatkan EXP yang didapat sebesar 500% selama 3 hari. |
| 517 | 20070811 | ✅ Aktif | **Edgy Growth Scroll (3 days)** | EXP. Rush Up Scroll (3 Days) | 11 | 3 Hari | 60,000 | `CASH_Scroll_EXPUPS3D_02` | Meningkatkan EXP yang didapat sebesar 500% selama 3 hari. |
| 11 | 20060710 | ⚪ Non-aktif | **Scroll of Space & Time** | Summon Scroll | 5 | Permanen | 600 | `CASH_Scroll_TeleportCH` | Scroll yang membuatmu dapat mengendalikan ruang dan waktu. Dengan scroll ini,... |
| 12 | 20060720 | ⚪ Non-aktif | **Scroll of Space & Time** | Summon Scroll | 20 | Permanen | 1,900 | `CASH_Scroll_TeleportCH` | Scroll yang membuatmu dapat mengendalikan ruang dan waktu. Dengan scroll ini,... |
| 13 | 20060730 | ⚪ Non-aktif | **Scroll of Space & Time** | Summon Scroll | 50 | Permanen | 4,200 | `CASH_Scroll_TeleportCH` | Scroll yang membuatmu dapat mengendalikan ruang dan waktu. Dengan scroll ini,... |
| 65 | 20063501 | ⚪ Non-aktif | **Scroll of growth (1 hour)** | EXP Up Scroll (1hr) | 1 | 60 Menit | 10,000 | `CASH_Scroll_EXPUP1H` | Meningkatkan EXP yang didapat sebesar 50% selama 1 jam. |
| 66 | 20063511 | ⚪ Non-aktif | **Scroll of growth (1 hour)** | EXP Up Scroll (1hr) | 10 | 60 Menit | 100,000 | `CASH_Scroll_EXPUP1H` | Meningkatkan EXP yang didapat sebesar 50% selama 1 jam. |
| 67 | 20063601 | ⚪ Non-aktif | **Scroll of growth (7 days)** | Exp. Up Scroll (7 days) | 1 | 7 Hari | 1,000,000 | `CASH_Scroll_EXPUP7D` | Meningkatkan EXP yang didapat sebesar 50% selama 7 hari. |
| 68 | 20063710 | ⚪ Non-aktif | **Scroll of Max Health (1Hour)** | Health Up Scroll (1hr) | 1 | 60 Menit | 600 | `CASH_Scroll_MaxHpUP1H` | Meningkatkan Maximal HP sebesar 50% selama 1 jam. |
| 69 | 20063720 | ⚪ Non-aktif | **Scroll of Max Health (1Hour)** | Health Up Scroll (1hr) | 10 | 60 Menit | 5,000 | `CASH_Scroll_MaxHpUP1H` | Meningkatkan Maximal HP sebesar 50% selama 1 jam. |
| 70 | 20063810 | ⚪ Non-aktif | **Scroll of Max Mana (1Hour)** | Mana Up Scroll (1hr) | 1 | 60 Menit | 600 | `CASH_Scroll_MaxMpUP1H` | Meningkatkan Maximal MP sebesar 50% selama 1 jam. |
| 71 | 20063820 | ⚪ Non-aktif | **Scroll of Max Mana (1Hour)** | Mana Up Scroll (1hr) | 10 | 60 Menit | 5,000 | `CASH_Scroll_MaxMpUP1H` | Meningkatkan Maximal MP sebesar 50% selama 1 jam. |
| 72 | 20063910 | ⚪ Non-aktif | **Scroll of Strength (1 Hour)** | Damage Up Scroll (1hr) | 1 | 60 Menit | 600 | `CASH_Scroll_AttackUP1H` | Meningkatkan kekuatan serangan fisik sebesar 15% selama 1 jam. |
| 73 | 20063920 | ⚪ Non-aktif | **Scroll of Strength (1 Hour)** | Damage Up Scroll (1hr) | 10 | 60 Menit | 5,000 | `CASH_Scroll_AttackUP1H` | Meningkatkan kekuatan serangan fisik sebesar 15% selama 1 jam. |
| 74 | 20064010 | ⚪ Non-aktif | **Scroll of Magic (1 Hour)** | Magic Up Scroll (1hr) | 1 | 60 Menit | 600 | `CASH_Scroll_MAttackUP1H` | Meningkatkan kekuatan serangan magic sebesar 15% selama 1 jam. |
| 75 | 20064020 | ⚪ Non-aktif | **Scroll of Magic (1 Hour)** | Magic Up Scroll (1hr) | 10 | 60 Menit | 5,000 | `CASH_Scroll_MAttackUP1H` | Meningkatkan kekuatan serangan magic sebesar 15% selama 1 jam. |
| 76 | 20064110 | ⚪ Non-aktif | **Scroll of Accuracy (1 Hour)** | Accuracy Up Scroll (1hr) | 1 | 60 Menit | 600 | `CASH_Scroll_RatingUP1H` | Meningkatkan akurasi sebesar 20% selama 1 jam. |
| 77 | 20064120 | ⚪ Non-aktif | **Scroll of Accuracy (1 Hour)** | Accuracy Up Scroll (1hr) | 10 | 60 Menit | 5,000 | `CASH_Scroll_RatingUP1H` | Meningkatkan akurasi sebesar 20% selama 1 jam. |
| 78 | 20064210 | ⚪ Non-aktif | **Scroll of Critical (1 Hour)** | Critical Up Scroll (1hr) | 1 | 60 Menit | 600 | `CASH_Scroll_CriticalUP1H` | Meningkatkan kritikal sebesar 20% selama 1 jam. |
| 79 | 20064220 | ⚪ Non-aktif | **Scroll of Critical (1 Hour)** | Critical Up Scroll (1hr) | 10 | 60 Menit | 5,000 | `CASH_Scroll_CriticalUP1H` | Meningkatkan kritikal sebesar 20% selama 1 jam. |
| 80 | 20064310 | ⚪ Non-aktif | **Scroll of Defense** | Defence Up Scroll (1hr) | 1 | 60 Menit | 600 | `CASH_Scroll_DefenceUP1H` | Meningkatkan pertahanan fisik sebesar 20% selama 1 jam. |
| 81 | 20064320 | ⚪ Non-aktif | **Scroll of Defense** | Defence Up Scroll (1hr) | 10 | 60 Menit | 5,000 | `CASH_Scroll_DefenceUP1H` | Meningkatkan pertahanan fisik sebesar 20% selama 1 jam. |

### Bantuan - Klona (18 item: 18 aktif, 0 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 36 | 20071901 | ✅ Aktif | **Chaos Memory** | Chaotic Memory (Refund Gold) | 1 | Permanen | 23,000 | `CASH_chaosmemory_etc_N` | Mereset ulang skill yang telah dipelajari. Skill point dan gold yang digunaka... |
| 82 | 20064410 | ✅ Aktif | **Scroll of Growth Clone** | Clone EXP Up Scroll (1hr) | 1 | 60 Menit | 900 | `CASH_Scroll_CloneEXP_100` | Meningkatkan EXP yang didapat Clone sebesar 100% selama 1 jam. |
| 83 | 20064420 | ✅ Aktif | **Scroll of Growth Clone** | Clone EXP Up Scroll (1hr) | 11 | 60 Menit | 8,800 | `CASH_Scroll_CloneEXP_100` | Meningkatkan EXP yang didapat Clone sebesar 100% selama 1 jam. |
| 92 | 20064910 | ✅ Aktif | **Clone Vicarious Stone** | Clone Saving Stone | 1 | Permanen | 1,200 | `CASH_Etc_Savingstone03` | Batu yang digunakan untuk melindungi Clone jika gagal berevolusi. |
| 93 | 20064920 | ✅ Aktif | **Clone Vicarious Stone** | Clone Saving Stone | 11 | Permanen | 12,000 | `CASH_Etc_Savingstone03` | Batu yang digunakan untuk melindungi Clone jika gagal berevolusi. |
| 94 | 20070401 | ✅ Aktif | **Clone Guardian Stone** | Clone Protection Stone | 1 | Permanen | 4,400 | `CASH_Etc_Savingstone_C01` | Melindungi Clone jika gagal melakukan evolusi. |
| 95 | 20070411 | ✅ Aktif | **Clone Guardian Stone** | Clone Protection Stone | 11 | Permanen | 44,000 | `CASH_Etc_Savingstone_C01` | Melindungi Clone jika gagal melakukan evolusi. |
| 97 | 20064710 | ✅ Aktif | **Ressurection Reset Scroll** | Clone Revive Reset | 1 | Permanen | 700 | `CASH_ResurrectionReset_etc` | Mereset ulang status ressurection pada Clone, hingga menjadi 100% kembali. |
| 98 | 20064720 | ✅ Aktif | **Ressurection Reset Scroll** | Clone Revive Reset | 11 | Permanen | 6,600 | `CASH_ResurrectionReset_etc` | Mereset ulang status ressurection pada Clone, hingga menjadi 100% kembali. |
| 136 | 20073101 | ✅ Aktif | **Clone Fatigue Potion** | Clone Energy Drink | 1 | Permanen | 300 | `Cu_CloneFatigue_Potion_01` | Memulihkan tingkat fatigue Clone. Item ini tidak dapat digunakan pada Clone d... |
| 137 | 20073111 | ✅ Aktif | **Clone Fatigue Potion** | Clone Energy Drink | 11 | Permanen | 2,900 | `Cu_CloneFatigue_Potion_01` | Memulihkan tingkat fatigue Clone. Item ini tidak dapat digunakan pada Clone d... |
| 138 | 20072001 | ✅ Aktif | **AI battle refresh scroll** | AI Battle Reset Scroll | 1 | Permanen | 800 | `CASH_CloneAIBattle_Reset` | Ada batasan hadiah dalam bermain AI Clone battle per hari. Dengan scroll ini,... |
| 181 | 20062101 | ✅ Aktif | **Clone Chaos Stone** | Clone's Chaotic Stone | 1 | Permanen | 1,700 | `CASH_Clone_ChaosStone` | Batu yang digunakan untuk mereset ulang skill Clone. |
| 182 | 20062111 | ✅ Aktif | **Clone Chaos Stone** | Clone's Chaotic Stone | 11 | Permanen | 17,000 | `CASH_Clone_ChaosStone` | Batu yang digunakan untuk mereset ulang skill Clone. |
| 518 | 20070901 | ✅ Aktif | **Edgy Clone Growth Scroll (3 hours)** | Clone EXP. Rush Up Scroll (3 hrs) | 1 | 60 Menit | 1,550 | `CASH_Scroll_CloneEXP_500_3H_02` | Meningkatkan EXP yang didapat Clone sebesar 500% selama periode tertentu. |
| 519 | 20070911 | ✅ Aktif | **Edgy Clone Growth Scroll (3 hours)** | Clone EXP. Rush Up Scroll (3 hrs) | 11 | 60 Menit | 15,000 | `CASH_Scroll_CloneEXP_500_3H_02` | Meningkatkan EXP yang didapat Clone sebesar 500% selama periode tertentu. |
| 520 | 20071001 | ✅ Aktif | **Edgy Clone Growth Scroll (3 days)** | Clone EXP. Rush Up Scroll (3 Days) | 1 | 3 Hari | 6,200 | `CASH_Scroll_CloneEXP_500_3D_02` | Meningkatkan EXP yang didapat Clone sebesar 500% selama periode tertentu. |
| 521 | 20071011 | ✅ Aktif | **Edgy Clone Growth Scroll (3 days)** | Clone EXP. Rush Up Scroll (3 Days) | 11 | 3 Hari | 60,000 | `CASH_Scroll_CloneEXP_500_3D_02` | Meningkatkan EXP yang didapat Clone sebesar 500% selama periode tertentu. |

### Bantuan - Lain-lain (16 item: 3 aktif, 13 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 86 | 20064510 | ✅ Aktif | **Loudspeaker** | Megaphone | 10 | Permanen | 1,500 | `CASH_Etc_Speaker01` | Digunakan untuk mengirimkan pesan kepada seluruh pemain di dunia ini. |
| 87 | 20064520 | ✅ Aktif | **Loudspeaker** | Megaphone | 50 | Permanen | 5,900 | `CASH_Etc_Speaker01` | Digunakan untuk mengirimkan pesan kepada seluruh pemain di dunia ini. |
| 99 | 20066310 | ✅ Aktif | **Character Slot Expansion  ticket** | Character Slot Extension | 1 | Permanen | 5,175 | `CASH_Scroll_CharSlot` | Menambah jumlah slot karakter yang dapat dibuat. Kamu dapat menambahkan hingg... |
| 115 | 20066210 | ⚪ Non-aktif | **Cupid Love Firework** | Cupid Stamp | 50 | Permanen | 1,500 | `CASH_Etc_CupidStamp` | Kembang Api indah milik Cupid. Membuat suasana romantis di malam hari. |
| 116 | 20066220 | ⚪ Non-aktif | **Cupid Love Firework** | Cupid Stamp | 100 | Permanen | 2,900 | `CASH_Etc_CupidStamp` | Kembang Api indah milik Cupid. Membuat suasana romantis di malam hari. |
| 117 | 20066230 | ⚪ Non-aktif | **Cupid Love Firework** | Cupid Stamp | 200 | Permanen | 4,400 | `CASH_Etc_CupidStamp` | Kembang Api indah milik Cupid. Membuat suasana romantis di malam hari. |
| 121 | 20068801 | ⚪ Non-aktif | **"The best hip dancer"** | Kara Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_KARA` | Gerakkan bokong sambil memutar pinggul, diikuti dengan memutar tubuh dalam be... |
| 122 | 20068901 | ⚪ Non-aktif | **"The best cocky dancer"** | Abracadabra Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_ABRA` | Tangan menyilang dan tambahkan ekspresi wajah sombong. Goyang pinggul dari si... |
| 123 | 20069001 | ⚪ Non-aktif | **"The best opening door dancer"** | Chu Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_CHU` | Memegang mulut dengan satu tangan sementara melayangkan ciuman dalam bentuk m... |
| 124 | 20069101 | ⚪ Non-aktif | **"The best shaking head dancer"** | Gee Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_GEE` | Melebarkan kaki sambil menempatkan tangan pada pinggang sambil menggoyangkan ... |
| 125 | 20069201 | ⚪ Non-aktif | **"The best warm-up dancer"** | Shuttlecock Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_GENIE` | Merentangkan kedua kaki, satu kaki diangkat sebagai tindakan selanjutnya meng... |
| 126 | 20069301 | ⚪ Non-aktif | **"The best neck exercise dancer"** | Heartbeat Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_HEART` | Berdansa bolak balik dari sisi ke sisi untuk melembutkan sendi seluruh tubuh ... |
| 127 | 20069401 | ⚪ Non-aktif | **"The best runaway dancer"** | Lupin Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_LUPIN` | Berdansa cepat melompat keluar dari tangga tampak seperti seseorang yang kelu... |
| 128 | 20069501 | ⚪ Non-aktif | **"The best arrogant naïve dancer"** | Cherleader Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_OH` | Menggoyangkan bahu sambil memetik rambut dan menari |
| 129 | 20069601 | ⚪ Non-aktif | **"The best OX dancer"** | SorrySorry Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_SORRY` | Berdansa dengan tangan saling menggosok tangan lainnya. |
| 130 | 20069701 | ⚪ Non-aktif | **"The best nagging dancer"** | Cat Dance Master | 1 | Permanen | 10,000 | `CHSH_SB_TIARA` | Menarilah seperti kucing yang lucu dan menggemaskan, lawan anda akan meleleh ... |

### Bantuan - Material (10 item: 10 aktif, 0 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 14 | 20060810 | ✅ Aktif | **Vicarious Stone** | Protection Stone | 1 | Permanen | 1,300 | `CASH_Etc_Savingstone` | Batu yang digunakan untuk melindungi equipment dari kehancuran saat gagal diu... |
| 15 | 20060820 | ✅ Aktif | **Vicarious Stone** | Protection Stone | 11 | Permanen | 13,200 | `CASH_Etc_Savingstone` | Batu yang digunakan untuk melindungi equipment dari kehancuran saat gagal diu... |
| 20 | 20061010 | ✅ Aktif | **Soul Stone** | Soul Stone | 1 | Permanen | 2,900 | `CASH_SoulStone_etc` | Memberikan status tambahan pada equipment. Status yang didapat bersifat rando... |
| 21 | 20061020 | ✅ Aktif | **Soul Stone** | Soul Stone | 11 | Permanen | 25,000 | `CASH_SoulStone_etc` | Memberikan status tambahan pada equipment. Status yang didapat bersifat rando... |
| 175 | 20058001 | ✅ Aktif | **Scroll of Ariel Blessing** | Avatar Power-Up Scroll | 1 | Permanen | 5,600 | `CASH_Avatar_Option_Add_01` | Menambahkan opsi khusus pada avatar, bisa digunakan hingga dua kali (Pemakaia... |
| 176 | 20058011 | ✅ Aktif | **Scroll of Ariel Blessing** | Avatar Power-Up Scroll | 11 | Permanen | 56,000 | `CASH_Avatar_Option_Add_01` | Menambahkan opsi khusus pada avatar, bisa digunakan hingga dua kali (Pemakaia... |
| 177 | 20058101 | ✅ Aktif | **Ariel Blessing Reset Scroll** | Avatar Power-Up Reset Scroll | 1 | Permanen | 1,650 | `CASH_Avatar_Option_Del_01` | Dapat mereset option yang dihasilkan oleh Scroll of Ariel Blessing |
| 178 | 20058111 | ✅ Aktif | **Ariel Blessing Reset Scroll** | Avatar Power-Up Reset Scroll | 11 | Permanen | 16,500 | `CASH_Avatar_Option_Del_01` | Dapat mereset option yang dihasilkan oleh Scroll of Ariel Blessing |
| 179 | 20064801 | ✅ Aktif | **Stone of Blessing** | Blessing Protection Stone | 1 | Permanen | 2,300 | `CASH_Etc_Savingstone02` | Batu yang digunakan untuk mengupgrade equipment. Kemungkinan berhasil akan be... |
| 180 | 20064811 | ✅ Aktif | **Stone of Blessing** | Blessing Protection Stone | 11 | Permanen | 23,000 | `CASH_Etc_Savingstone02` | Batu yang digunakan untuk mengupgrade equipment. Kemungkinan berhasil akan be... |

### Bantuan - Ramuan (27 item: 15 aktif, 12 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 37 | 20062310 | ✅ Aktif | **Mysterious Health Potion** | Healing Extract | 100 | Permanen | 2,300 | `CASH_hppotion_a_etc` | Memulihkan sejumlah HP secara cepat. |
| 38 | 20062320 | ✅ Aktif | **Mysterious Health Potion** | Healing Extract | 200 | Permanen | 4,600 | `CASH_hppotion_a_etc` | Memulihkan sejumlah HP secara cepat. |
| 39 | 20062410 | ✅ Aktif | **Mysterious Magic Potion** | Mana Extract | 100 | Permanen | 2,300 | `CASH_mppotion_a_etc` | Memulihkan sejumlah MP secara cepat. |
| 40 | 20062420 | ✅ Aktif | **Mysterious Magic Potion** | Mana Extract | 200 | Permanen | 4,600 | `CASH_mppotion_a_etc` | Memulihkan sejumlah MP secara cepat. |
| 41 | 20062510 | ✅ Aktif | **Mysterious Stamina Potion** | Energy Extract | 100 | Permanen | 2,800 | `CASH_energypotion_a_etc` | Memulihkan sejumlah HP & MP secara cepat. |
| 42 | 20062520 | ✅ Aktif | **Mysterious Stamina Potion** | Energy Extract | 200 | Permanen | 5,500 | `CASH_energypotion_a_etc` | Memulihkan sejumlah HP & MP secara cepat. |
| 43 | 20066410 | ✅ Aktif | **Small Mysterious Health Potion** | Lesser Healing Extract | 100 | Permanen | 1,800 | `CASH_hppotion_b_etc` | Memulihkan sedikit HP secara cepat. |
| 44 | 20066420 | ✅ Aktif | **Small Mysterious Health Potion** | Lesser Healing Extract | 200 | Permanen | 3,700 | `CASH_hppotion_b_etc` | Memulihkan sedikit HP secara cepat. |
| 45 | 20066510 | ✅ Aktif | **Small Mysterious Magic Potion** | Lesser Mana Extract | 100 | Permanen | 1,800 | `CASH_mppotion_b_etc` | Memulihkan sedikit MP secara cepat. |
| 46 | 20066520 | ✅ Aktif | **Small Mysterious Magic Potion** | Lesser Mana Extract | 200 | Permanen | 3,700 | `CASH_mppotion_b_etc` | Memulihkan sedikit MP secara cepat. |
| 47 | 20066610 | ✅ Aktif | **Small Mysterious Stamina Potion** | Lesser Energy Extract | 100 | Permanen | 2,300 | `CASH_energypotion_b_etc` | Memulihkan sedikit HP & MP secara cepat. |
| 48 | 20066620 | ✅ Aktif | **Small Mysterious Stamina Potion** | Lesser Energy Extract | 200 | Permanen | 4,600 | `CASH_energypotion_b_etc` | Memulihkan sedikit HP & MP secara cepat. |
| 49 | 20062610 | ✅ Aktif | **Red Holy Water** | Red Holy Water | 1 | Permanen | 1,265 | `CASH_HP_Water_A` | Health Potion yang dapat memulihkan HP, dengan kapasitas sebesar 100000. |
| 50 | 20062710 | ✅ Aktif | **Blue Holy Water** | Blue Holy Water | 1 | Permanen | 1,265 | `CASH_MP_Water_A` | Magic Potion yang dapat memulihkan MP, dengan kapasitas sebesar 100000. |
| 51 | 20062810 | ✅ Aktif | **Purple Holy Water** | Pink Holy Water | 1 | Permanen | 1,725 | `CASH_HPMP_Water_A` | Stamina Potion yang dapat memulihkan HP dan MP, dengan kapasitas sebesar 100000. |
| 52 | 20062910 | ⚪ Non-aktif | **Large Red Holy Water** | Massive Red Holy Water | 1 | Permanen | 1,500 | `CASH_HP_Water_B` | Health Potion yang dapat memulihkan HP, dengan kapasitas sebesar 300000. |
| 53 | 20063010 | ⚪ Non-aktif | **Large Blue Holy Water** | Massive Blue Holy Water | 1 | Permanen | 1,500 | `CASH_MP_Water_B` | Magic Potion yang dapat memulihkan MP, dengan kapasitas sebesar 300000. |
| 54 | 20063110 | ⚪ Non-aktif | **Large Purple Holy Water** | Massive Pink Holy Water | 1 | Permanen | 1,800 | `CASH_HPMP_Water_B` | Stamina Potion yang dapat memulihkan HP dan MP, dengan kapasitas sebesar 300000. |
| 55 | 20073310 | ⚪ Non-aktif | **Dual Small Red Holy Water** | Red Almight Holy Water (Small) | 1 | Permanen | 700 | `CASH_HP_DualWater_A` | Health Potion yang dapat memulihkan HP karakter dan Clone, dengan kapasitas s... |
| 56 | 20073410 | ⚪ Non-aktif | **Dual Small Blue Holy Water** | Blue Almight Holy Water (Small) | 1 | Permanen | 700 | `CASH_MP_DualWater_A` | Magic Potion yang dapat memulihkan MP karakter dan Klone, dengan kapasitas se... |
| 57 | 20073510 | ⚪ Non-aktif | **Dual Small Purple Holy Water** | Pink Almight Holy Water (Small) | 1 | Permanen | 900 | `CASH_HPMP_DualWater_A` | Stamina Potion yang dapat memulihkan HP MP karakter dan Klone, dengan kapasit... |
| 58 | 20073610 | ⚪ Non-aktif | **Dual Red Holy Water** | Red Almight Holy Water (Medium) | 1 | Permanen | 1,500 | `CASH_HP_DualWater_B` | Health Potion yang dapat memulihkan HP karakter dan Clone, dengan kapasitas s... |
| 59 | 20073710 | ⚪ Non-aktif | **Dual Blue Holy Water** | Blue Almight Holy Water (Medium) | 1 | Permanen | 1,500 | `CASH_MP_DualWater_B` | Magic Potion yang dapat memulihkan MP karakter dan Klone, dengan kapasitas se... |
| 60 | 20073810 | ⚪ Non-aktif | **Dual Purple Holy Water** | Pink Almight Holy Water (Medium) | 1 | Permanen | 1,800 | `CASH_HPMP_DualWater_B` | Stamina Potion yang dapat memulihkan HP MP karakter dan Klone, dengan kapasit... |
| 61 | 20063210 | ⚪ Non-aktif | **Dual Large Red Holy Water** | Red Almight Holy Water (Large) | 1 | Permanen | 10,000 | `CASH_HP_DualWater_C` | Health Potion yang dapat memulihkan HP karakter dan Clone, dengan kapasitas s... |
| 62 | 20063310 | ⚪ Non-aktif | **Dual Large Blue Holy Water** | Blue Almight Holy Water (Large) | 1 | Permanen | 10,000 | `CASH_MP_DualWater_C` | Magic Potion yang dapat memulihkan MP karakter dan Klone, dengan kapasitas se... |
| 63 | 20063410 | ⚪ Non-aktif | **Dual Large Purple Holy Water** | Pink Almight Holy Water (Large) | 1 | Permanen | 10,000 | `CASH_HPMP_DualWater_C` | Stamina Potion yang dapat memulihkan HP MP karakter dan Klone, dengan kapasit... |

### Paket - Klona (4 item: 4 aktif, 0 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 185 | 20174001 | ✅ Aktif | **Mysterious Egg blessing Vol.1** | Mystery Egg of Blessing Vol. 1 | 1 | Permanen | 2,300 | `CASH_BlessCloneBox_V01` | Random box yang berisi clone level 1 ~ 29 yang kuat. Terdapat banyak clone he... |
| 186 | 20174011 | ✅ Aktif | **Mysterious Egg blessing Vol.1** | Mystery Egg of Blessing Vol. 1 | 11 | Permanen | 23,000 | `CASH_BlessCloneBox_V01` | Random box yang berisi clone level 1 ~ 29 yang kuat. Terdapat banyak clone he... |
| 187 | 20174101 | ✅ Aktif | **Mysterious Egg blessing Vol.2** | Mystery Egg of Blessing Vol. 2 | 1 | Permanen | 2,700 | `CASH_BlessCloneBox_V02` | Random box yang berisi clone level 30  ~ 49 yang kuat. Terdapat banyak clone ... |
| 188 | 20174111 | ✅ Aktif | **Mysterious Egg blessing Vol.2** | Mystery Egg of Blessing Vol. 2 | 11 | Permanen | 27,000 | `CASH_BlessCloneBox_V02` | Random box yang berisi clone level 30  ~ 49 yang kuat. Terdapat banyak clone ... |

### Paket - Kotak Acak (28 item: 4 aktif, 24 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 165 | 20181801 | ✅ Aktif | **Box of Shaman** | Theme Box (Marine) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Shaman` | Kotak yang berisi Armor Avatar yang berisi kekuatan dari Shaman |
| 166 | 20181811 | ✅ Aktif | **Box of Shaman** | Theme Box (Marine) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Shaman` | Kotak yang berisi Armor Avatar yang berisi kekuatan dari Shaman |
| 198 | 20056001 | ✅ Aktif | **Hair Collection Box** | Hairstyle Box | 1 | Permanen | 6,900 | `CASH_RandomBox_Hair` | Avatar berbagai macam rambut |
| 199 | 20056011 | ✅ Aktif | **Hair Collection Box** | Hairstyle Box | 11 | Permanen | 69,000 | `CASH_RandomBox_Hair` | Avatar berbagai macam rambut |
| 141 | 20180501 | ⚪ Non-aktif | **Box of elyos** | Theme Box (Demon's Whisper) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Devil` | Kotak yang mengandung Energi iblis kegelapan. Kunci untuk membuka kotak ini, ... |
| 142 | 20180511 | ⚪ Non-aktif | **Box of elyos** | Theme Box (Demon's Whisper) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Devil` | Kotak yang mengandung Energi iblis kegelapan. Kunci untuk membuka kotak ini, ... |
| 143 | 20180601 | ⚪ Non-aktif | **Box of Fairy** | Theme Box (Forest Fairy) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Fairy` | Kotak misterius yang dibuat oleh peri-peri Elf. Kotak ini berisi berbagai mac... |
| 144 | 20180611 | ⚪ Non-aktif | **Box of Fairy** | Theme Box (Forest Fairy) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Fairy` | Kotak misterius yang dibuat oleh peri-peri Elf. Kotak ini berisi berbagai mac... |
| 145 | 20180801 | ⚪ Non-aktif | **Christmas Box of Blessing** | Theme Box (Christmas) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Christmas` | Kotak Natal yang telah diberkati oleh Dewa. Kotak ini berisi hiasan natal yan... |
| 146 | 20180811 | ⚪ Non-aktif | **Christmas Box of Blessing** | Theme Box (Christmas) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Christmas` | Kotak Natal yang telah diberkati oleh Dewa. Kotak ini berisi hiasan natal yan... |
| 147 | 20180901 | ⚪ Non-aktif | **Box of Clone Trainer** | Theme Box (Clone Trainer) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_CloneTrainer` | Kotak yang berisi perlengkapan Klone Trainer. |
| 148 | 20180911 | ⚪ Non-aktif | **Box of Clone Trainer** | Theme Box (Clone Trainer) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_CloneTrainer` | Kotak yang berisi perlengkapan Klone Trainer. |
| 149 | 20181001 | ⚪ Non-aktif | **Box of Beater Knight** | Theme Box (Holy Templar) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Templars` | Box yang berisikan perlengkapan Beater Knight. Sebagai tambahan berisikan jug... |
| 150 | 20181011 | ⚪ Non-aktif | **Box of Beater Knight** | Theme Box (Holy Templar) | 11 | Permanen | 11,150 | `CASH_ID_RandomBox_Templars` | Box yang berisikan perlengkapan Beater Knight. Sebagai tambahan berisikan jug... |
| 151 | 20181101 | ⚪ Non-aktif | **Box of Maid** | Theme Box (Maid) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Maid` | Kotak yang berisi perlengkapan set Maid. |
| 152 | 20181111 | ⚪ Non-aktif | **Box of Maid** | Theme Box (Maid) | 11 | Permanen | 11,150 | `CASH_ID_RandomBox_Maid` | Kotak yang berisi perlengkapan set Maid. |
| 153 | 20181201 | ⚪ Non-aktif | **Box of Mars** | Theme Box (Martian) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Martian` | Kotak yang berisi peradaban dari Mars. Berisi avatar armor dan item lainnya. |
| 154 | 20181211 | ⚪ Non-aktif | **Box of Mars** | Theme Box (Martian) | 11 | Permanen | 11,150 | `CASH_ID_RandomBox_Martian` | Kotak yang berisi peradaban dari Mars. Berisi avatar armor dan item lainnya. |
| 155 | 20181301 | ⚪ Non-aktif | **Box of Punk** | Theme Box (Funky) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Punk` | Kotak yang berisi perlengkapan set Punk. |
| 156 | 20181311 | ⚪ Non-aktif | **Box of Punk** | Theme Box (Funky) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Punk` | Kotak yang berisi perlengkapan set Punk. |
| 157 | 20181401 | ⚪ Non-aktif | **Box of Pirate** | Theme Box (Pirate King) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Pirate` | Kotak yang berisi satu set Pirate avatar. Siap kah dirimu menjelajahi tujuh s... |
| 158 | 20181411 | ⚪ Non-aktif | **Box of Pirate** | Theme Box (Pirate King) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Pirate` | Kotak yang berisi satu set Pirate avatar. Siap kah dirimu menjelajahi tujuh s... |
| 159 | 20181501 | ⚪ Non-aktif | **Box of Sage** | Theme Box (Sage) | 1 | Permanen | 1,725 | `CASH_ID_RandomBox_Saint` | Kotak misterius ini berisi perlengkapan Sage, yang dapat meningkatkan kebijak... |
| 160 | 20181511 | ⚪ Non-aktif | **Box of Sage** | Theme Box (Sage) | 11 | Permanen | 17,250 | `CASH_ID_RandomBox_Saint` | Kotak misterius ini berisi perlengkapan Sage, yang dapat meningkatkan kebijak... |
| 161 | 20181601 | ⚪ Non-aktif | **Box of Punk** | Theme Box (Funky) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Punk` | Kotak yang berisi perlengkapan set Punk. |
| 162 | 20181611 | ⚪ Non-aktif | **Box of Punk** | Theme Box (Funky) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Punk` | Kotak yang berisi perlengkapan set Punk. |
| 163 | 20181701 | ⚪ Non-aktif | **Box of Cowboys** | Theme Box (Cowboy) | 1 | Permanen | 1,150 | `CASH_ID_RandomBox_Cowboy` | Kotak misterius ini berisi avatar Cowboy, rasakan petualangannya. |
| 164 | 20181711 | ⚪ Non-aktif | **Box of Cowboys** | Theme Box (Cowboy) | 11 | Permanen | 11,500 | `CASH_ID_RandomBox_Cowboy` | Kotak misterius ini berisi avatar Cowboy, rasakan petualangannya. |

### Paket - Premium (3 item: 2 aktif, 1 non-aktif)

| Row | ID Toko | Status | Nama Indonesia | Nama Inggris | Qty | Durasi | Harga (Qash) | Item ID | Deskripsi |
|:---:|:---:|:---:|:---|:---|:---:|:---:|:---:|:---|:---|
| 89 | 20066810 | ✅ Aktif | **Kai Set (30 days)** | Kai's Prayer | 1 | 30 Hari | 14,600 | `CASH_PremiumSet_B` | Dengan perlindungan dan keberuntungan Kai, kamu akan mendapatkan bermacam efe... |
| 90 | 20066910 | ✅ Aktif | **Khun Set (3 hari)** | Kane's Luck | 1 | 3 Hari | 2,800 | `CASH_PremiumSet_C` | Dengan berkat dari Khun, kamu akan mendapatkan bermacam efek tambahan. Kamu j... |
| 88 |  | ⚪ Non-aktif | **Iris Set (30 days)** | Iris's Blessing Set | 1 | 30 Hari | 0 | `CASH_PremiumSet_A` | Dengan berkat dari Iris, kamu akan mendapatkan bermacam efek tambahan. Kamu j... |
