# Daftar Seluruh Item Avatar Heva Online Qeon (Indonesia)

Daftar ini diekstrak dari tabel client Qeon, bukan dari server live mana pun:

- `data/catalog/tables/data/heva_costume_id.xtb` (1901 baris, 1249 bernama) - semua item di sini `type = 3`, jadi semuanya masuk kantung cash (Spesial), terverifikasi 1249/1249 di dump hidup `data/catalog/item-catalog.json` (lihat `ITEM-CATALOG.md` §1-2).
- Nama Indonesia/Inggris/Korea dari `qeon/work/tables/localize/indonesia/str_item.xtb`.
- `content` = indeks baris 0-based di tabel type 3, sama dengan `content` di `data/catalog/item-catalog.json` dan di hasil `catalog_query.py --type 3`.
- Kolom `Tipe` = kolom 아이템 타입 (`heva_costume_id.xtb` c9). Digit kedua `1` = senjata avatar, `4` = armor costume. Baris `2xxx` adalah versi T2 (`[신]` = baru) dari baris `1xxx` yang sepadan; mesh/resource-nya umumnya sama.

> Ini adalah daftar **seluruh** item avatar yang ada di tabel client. Yang benar-benar dijual langsung di cash shop Indonesia hanya subset pakaian (289 baris toko kategori `Avatar - *`, 118 aktif) - lihat `CASH-SHOP-ITEMS.md`. Senjata avatar tidak dijual satuan di `cash_store_id.xtb`; mereka datang dari kotak gamble (mis. RandomBox Martian, Ariel Essence).

## Yang dicari: avatar weapon lightsaber 2-handed

- `2h_AvatarWP_Ariel_01` (content 817, tipe 1122): **Ariel lightsaber** / Beam Sword of Ariel / 아리엘의 광선검, Resource `C_light_01`, harga toko 10000, grade 1.
- `2h_AvatarWP_Ariel_01_T2` (content 1817, tipe 2122): **Ariel lightsaber** / Beam Sword of Ariel / [신]아리엘의 광선검, Resource `C_light_01`, harga toko 10000, grade 1.

Keduanya memakai mesh yang sama, `item\sword\C_light_01.PBM` (Resource `C_light_01` di `file_weapon.xtb` #2413, komentar 광선검_양손검_40 = pedang cahaya dua tangan Lv40; #2414 `C_light_02` memakai mesh yang sama). Versi T2 adalah hasil gamble `Gb_Ariel_Essence_03` di `heva_gamble_id.xtb` #6738 (segmen 12500 dari total 100000). Versi non-T2 tidak muncul di `cash_store_id`, `exchange_item_id`, `list_store_id`, maupun `heva_gamble_id` versi ID.

Ada juga senjata betulan (bukan avatar/costume) dengan nama sama: `C_LIGHT_01` (type 0, content 1353) dan `C_LIGHT_02` (type 0, content 1354) di `heva_weapon_new.xtb` #1353/#1354, komentar 광선검_양손검_40/50. Mesh lain, `cash_2h_sw_50` (`file_weapon.xtb` #2630, komentar 캐시_Lv50_스타워즈 광선검 = lightsaber Star Wars Lv50 cash), tidak dipakai baris item mana pun di tabel ID - jadi bukan item yang bisa didapat.

## Ringkasan per slot

| Slot | Non-T2 | T2 | Total |
|---|---:|---:|---:|
| Helm & topi | 109 | 108 | 217 |
| Senjata avatar | 101 | 111 | 212 |
| Rambut (hair) | 78 | 61 | 139 |
| Baju (top/body) | 67 | 66 | 133 |
| Sepatu (shoes) | 62 | 61 | 123 |
| Punggung (back/sayap/tas) | 60 | 60 | 120 |
| Sarung tangan (hand) | 48 | 47 | 95 |
| Mata (eye) | 44 | 43 | 87 |
| Celana (pant/dn) | 37 | 36 | 73 |
| Wajah (face) | 24 | 25 | 49 |
| Wajah (face, test) | 1 | 0 | 1 |
| **Total** | 631 | 618 | **1249** |

### Rincian senjata avatar per jenis

| Jenis | Non-T2 | T2 | Total |
|---|---:|---:|---:|
| 1H - pedang/palu satu tangan (`1H`) | 14 | 15 | 29 |
| 1HSF - wand satu tangan (`1HSF`) | 14 | 15 | 29 |
| 2H - pedang dua tangan (`2H`) | 13 | 14 | 27 |
| 2HSF - staff dua tangan (`2HSF`) | 14 | 15 | 29 |
| BW - bow (`BW`) | 2 | 2 | 4 |
| CS - card shooter (`CS`) | 10 | 12 | 22 |
| CU - cube (`CU`) | 10 | 12 | 22 |
| GN - gun (`GN`) | 11 | 12 | 23 |
| KN - knuckle/claw (`KN`) | 13 | 14 | 27 |

Catatan slot: kode 1418/2418 berisi item wajah, termasuk satu baris test mouse; kode 1419 hanya `Cash_test_face`. Sepuluh baris `Cash_test_*` (content 831-840) adalah item QA/test dan ikut terdaftar di slotnya masing-masing.

## 1. Senjata avatar

### 1H - pedang/palu satu tangan (29 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 701 | `1h_AvatarWP_ComicFish` | Fish Hammer | Fish Hammer | 1h_mace_cash_16 | 1113 | 2 |
| 708 | `1h_AvatarWP_Pirate` | Pirate king sword | Pirate King's Commander Sword | 1h_sw_cash_30 | 1112 | 2 |
| 715 | `1h_AvatarWP_halloween` | Skeleton sword | Demon's Skeleton Sword | 1h_sw_halloween | 1112 | 2 |
| 722 | `1h_AvatarWP_Samurai` | Samurai sword | Samurai's One-handed Sword | 1h_sw_Samurai | 1112 | 2 |
| 729 | `1h_AvatarWP_Cowboy` | Revolver Bayonet | Cowboy Gunblade | dagger_cash_cowboy | 1111 | 2 |
| 736 | `1h_AvatarWP_Saint01` | Sword of Judgement | Sword of Judgement | 1h_sw_Hyenja_s | 1112 | 2 |
| 743 | `1h_AvatarWP_Saint02` | Rune sword of judgement | Bejeweled Sword of Judgement | 1h_sw_Hyenja | 1112 | 2 |
| 750 | `1h_Avatar_WP_Maid01` | [Silver] Maid rose thorn | Maid's Silver Scissors | 1h_sw02_Maid | 1112 | 2 |
| 757 | `1h_Avatar_WP_Maid02` | [Golden] Maid rose thorn | Maid's Gold Scissors | 1h_sw01_Maid | 1112 | 2 |
| 779 | `1h_AvatarWP_Christmas` | Christmas Frying Pan | Christmas Frying Pan | Cristmas_1h_Mace | 1113 | 2 |
| 788 | `1h_AvatarWP_Couple` | Peach Mango | Frosted Chocolate | C_donut_wand | 1113 | 1 |
| 797 | `1h_AvatarWP_Martian` | Impulse Saber | Impulse Shovel | CASH_1h_sw_Martian | 1111 | 2 |
| 815 | `1h_AvatarWP_Ariel_01` | Ariel Hammer | Blacksmith Hammer of Ariel | N_B_hammer | 1113 | 1 |
| 816 | `1h_AvatarWP_Ariel_02` | Ariel Wrench | Spanner of Ariel | N_spanner | 1113 | 1 |
| 1701 | `1h_AvatarWP_ComicFish_T2` | Fish Hammer | Fish Hammer | 1h_mace_cash_16 | 2113 | 2 |
| 1708 | `1h_AvatarWP_Pirate_T2` | Pirate king sword | Pirate King's Commander Sword | 1h_sw_cash_30 | 2112 | 2 |
| 1715 | `1h_AvatarWP_halloween_T2` | Skeleton sword | Demon's Skeleton Sword | 1h_sw_halloween | 2112 | 2 |
| 1722 | `1h_AvatarWP_Samurai_T2` | Samurai sword | Samurai's One-handed Sword | 1h_sw_Samurai | 2112 | 2 |
| 1729 | `1h_AvatarWP_Cowboy_T2` | Revolver Bayonet | Cowboy Gunblade | dagger_cash_cowboy | 2111 | 2 |
| 1736 | `1h_AvatarWP_Saint01_T2` | Sword of Judgement | Sword of Judgement | 1h_sw_Hyenja_s | 2112 | 3 |
| 1743 | `1h_AvatarWP_Saint02_T2` | Rune sword of judgement | Bejeweled Sword of Judgement | 1h_sw_Hyenja | 2112 | 2 |
| 1750 | `1h_Avatar_WP_Maid01_T2` | [Silver] Maid rose thorn | Maid's Silver Scissors | 1h_sw02_Maid | 2112 | 2 |
| 1757 | `1h_Avatar_WP_Maid02_T2` | [Golden] Maid rose thorn | Maid's Gold Scissors | 1h_sw01_Maid | 2112 | 2 |
| 1779 | `1h_AvatarWP_Christmas_T2` | Christmas Frying Pan | Christmas Frying Pan | Cristmas_1h_Mace | 2113 | 2 |
| 1788 | `1h_AvatarWP_Couple_T2` | Peach Mango | Frosted Chocolate | C_donut_wand | 2113 | 1 |
| 1797 | `1h_AvatarWP_Martian_T2` | Impulse Saber | Impulse Shovel | CASH_1h_sw_Martian | 2111 | 2 |
| 1806 | `1h_AvatarWP_Shaman_T2` | Shaman sword | Exorcist Bamboo Sword | CASH_1h_sw_shaman | 2111 | 2 |
| 1815 | `1h_AvatarWP_Ariel_01_T2` | Ariel Blacksmith Hammer | Blacksmith Hammer of Ariel | N_B_hammer | 2113 | 1 |
| 1816 | `1h_AvatarWP_Ariel_02_T2` | Ariel spanner | Spanner of Ariel | N_spanner | 2113 | 1 |

### 2H - pedang dua tangan (27 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 702 | `2h_AvatarWP_ComicFish` | Angry fish hammer | Thorn Blowfish Hammer | mace_cash_16 | 1122 | 2 |
| 709 | `2h_AvatarWP_Pirate` | Anchor of Pirate King | Pirate King's Special Anchor | 2h_axe_cash_30 | 1123 | 2 |
| 716 | `2h_AvatarWP_halloween` | Grimreaper Sickle | Kronos's Pumpkin Sickle | 2h_axe_cash_halloween | 1123 | 2 |
| 723 | `2h_AvatarWP_Samurai` | Blue Dragon schimitar | Samurai's Blue Dragon Falcion | 2h_axe_spear_Samurai | 1124 | 2 |
| 730 | `2h_AvatarWP_Cowboy` | Red Bison | Cowboy Buffalo | 2h_mace_cash_cowboy | 1122 | 2 |
| 737 | `2h_AvatarWP_Saint01` | Spear of justice | Spear of Judgement | spear_Hyenja_s | 1124 | 2 |
| 744 | `2h_AvatarWP_Saint02` | Heavenly spear | Angelic Spear of Judgement | spear_Hyenja | 1124 | 2 |
| 751 | `2h_Avatar_WP_Maid01` | [Silver] Maid 100 forging cherry knife | Maid's Silverware | 2h_sw02_Maid | 1121 | 2 |
| 758 | `2h_Avatar_WP_Maid02` | [Golden] Maid 100 forging cherry knife | Maid's Goldware | 2h_sw01_Maid | 1121 | 2 |
| 780 | `2h_AvatarWP_Christmas` | Christmas Lollipop | Christmas Drops | Cristmas_2h_Mace | 1122 | 2 |
| 789 | `2h_AvatarWP_Couple` | Cappuccino chocolate donuts | Peach Mango | C_donut_mace | 1122 | 1 |
| 798 | `2h_AvatarWP_Martian` | Impulse Saw | Impulse Saw | CASH_2h_sw_Martian | 1121 | 2 |
| 817 | `2h_AvatarWP_Ariel_01` | Ariel lightsaber | Beam Sword of Ariel | C_light_01 | 1122 | 1 |
| 1702 | `2h_AvatarWP_ComicFish_T2` | Angry fish hammer | Thorn Blowfish Hammer | mace_cash_16 | 2122 | 2 |
| 1709 | `2h_AvatarWP_Pirate_T2` | Anchor of Pirate King | Pirate King's Special Anchor | 2h_axe_cash_30 | 2123 | 2 |
| 1716 | `2h_AvatarWP_halloween_T2` | Grimreaper Sickle | Kronos's Pumpkin Sickle | 2h_axe_cash_halloween | 2123 | 2 |
| 1723 | `2h_AvatarWP_Samurai_T2` | Blue Dragon schimitar | Samurai's Blue Dragon Falcion | 2h_axe_spear_Samurai | 2124 | 2 |
| 1730 | `2h_AvatarWP_Cowboy_T2` | Red Bison | Cowboy Buffalo | 2h_mace_cash_cowboy | 2122 | 2 |
| 1737 | `2h_AvatarWP_Saint01_T2` | Spear of justice | Spear of Judgement | spear_Hyenja_s | 2124 | 3 |
| 1744 | `2h_AvatarWP_Saint02_T2` | Heavenly spear | Angelic Spear of Judgement | spear_Hyenja | 2124 | 2 |
| 1751 | `2h_Avatar_WP_Maid01_T2` | [Silver] Maid 100 forging cherry knife | Maid's Silverware | 2h_sw02_Maid | 2121 | 2 |
| 1758 | `2h_Avatar_WP_Maid02_T2` | [Golden] Maid 100 forging cherry knife | Maid's Goldware | 2h_sw01_Maid | 2121 | 2 |
| 1780 | `2h_AvatarWP_Christmas_T2` | Christmas Lollipop | Christmas Drops | Cristmas_2h_Mace | 2122 | 2 |
| 1789 | `2h_AvatarWP_Couple_T2` | Cappuccino chocolate donuts | Peach Mango | C_donut_mace | 2122 | 1 |
| 1798 | `2h_AvatarWP_Martian_T2` | Impulse Saw | Impulse Saw | CASH_2h_sw_Martian | 2121 | 2 |
| 1807 | `2h_AvatarWP_Shaman_T2` | Shaman spear | Exorcist Spear | CASH_spear_shaman | 2124 | 2 |
| 1817 | `2h_AvatarWP_Ariel_01_T2` | Ariel lightsaber | Beam Sword of Ariel | C_light_01 | 2122 | 1 |

### GN - gun (23 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 703 | `gn_AvatarWP_ComicFish` | Baby dolphin gun | Baby Dolphin Gun | gun_cash_16 | 1133 | 2 |
| 710 | `gn_AvatarWP_Pirate` | Pirate king stylish gun | Pirate King's Stylish Gun | gun_cash_Lv30 | 1133 | 2 |
| 731 | `gn_AvatarWP_Cowboy` | Gatling gun | Cowboy Gatling Gun | gun_cash_cow | 1133 | 2 |
| 738 | `gn_AvatarWP_Saint01` | Flames of Judgement | Flame of Judgement | gun_Hyenja_s | 1133 | 2 |
| 745 | `gn_AvatarWP_Saint02` | Rune Flames of judgement | Torch of Judgement | gun_Hyenja | 1133 | 2 |
| 752 | `gn_Avatar_WP_Maid01` | [Silver] Maid rose blossoms | Maid's Pure White Bow | bow02_Maid | 1131 | 2 |
| 759 | `gn_Avatar_WP_Maid02` | [Golden] Maid rose blossoms | Maid's Blood Red Bow | bow01_Maid | 1131 | 2 |
| 781 | `gn_AvatarWP_Christmas` | Christmas Wreath | Christmas Wreath Stick | Cristmas_bow | 1131 | 2 |
| 790 | `gn_AvatarWP_Couple` | Cocoa Donuts | Chocolate Jelly Gun | gun_cash_donut | 1133 | 1 |
| 799 | `gn_AvatarWP_Martian` | Impulse Gun | Impulse Gun | CASH_gun_Martian | 1133 | 2 |
| 818 | `gn_AvatarWP_Ariel_01` | Ariel Heart sling | Heart Slingshot of Ariel | M_love_twig_01 | 1133 | 1 |
| 1703 | `gn_AvatarWP_ComicFish_T2` | Baby dolphin gun | Baby Dolphin Gun | gun_cash_16 | 2133 | 2 |
| 1710 | `gn_AvatarWP_Pirate_T2` | Pirate king stylish gun | Pirate King's Stylish Gun | gun_cash_Lv30 | 2133 | 2 |
| 1731 | `gn_AvatarWP_Cowboy_T2` | Gatling gun | Cowboy Gatling Gun | gun_cash_cow | 2133 | 2 |
| 1738 | `gn_AvatarWP_Saint01_T2` | Flames of Judgement | Flame of Judgement | gun_Hyenja_s | 2133 | 3 |
| 1745 | `gn_AvatarWP_Saint02_T2` | Rune Flames of judgement | Torch of Judgement | gun_Hyenja | 2133 | 2 |
| 1752 | `gn_Avatar_WP_Maid01_T2` | [Silver] Maid rose blossoms | Maid's Pure white Bow | bow02_Maid | 2131 | 2 |
| 1759 | `gn_Avatar_WP_Maid02_T2` | [Golden] Maid rose blossoms | Maid's Blood Red Bow | bow01_Maid | 2131 | 2 |
| 1781 | `gn_AvatarWP_Christmas_T2` | Christmas Wreath | Christmas Wreath Stick | Cristmas_bow | 2131 | 2 |
| 1790 | `gn_AvatarWP_Couple_T2` | Cocoa Donuts | Chocolate Jelly Gun | gun_cash_donut | 2133 | 1 |
| 1799 | `gn_AvatarWP_Martian_T2` | Impulse Gun | Impulse Gun | CASH_gun_Martian | 2133 | 2 |
| 1808 | `gn_AvatarWP_Shaman_T2` | Shaman bow | Exorcist Bamboo Bow | CASH_bow_shaman | 2131 | 2 |
| 1818 | `gn_AvatarWP_Ariel_01_T2` | Ariel Heart Sling | Heart Slingshot of Ariel | M_love_twig_01 | 2133 | 1 |

### KN - knuckle/claw (27 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 704 | `kn_AvatarWP_ComicFish` | Crayfish claw | Lobster Claws | claw_cash_16 | 1125 | 2 |
| 711 | `kn_AvatarWP_Pirate` | Skeleton claw | Pirate King's Blade Claw | claw_cash_30 | 1125 | 2 |
| 718 | `kn_AvatarWP_halloween` | Elyos Claw | Demon's Iron Claw | cash_claw_halloween | 1125 | 2 |
| 725 | `kn_AvatarWP_Samurai` | Heaven & Earth circle claw | Twin Dragon Genesis Fist | cash_claw_Samurai | 1125 | 2 |
| 732 | `kn_AvatarWP_Cowboy` | Bison claw | Cowboy Buffalo Claw | claw_cash_cowboy | 1125 | 2 |
| 739 | `kn_AvatarWP_Saint01` | Claw of judgement | Silver Horn of Judgement | claw_Hyenja_s | 1125 | 2 |
| 746 | `kn_AvatarWP_Saint02` | Rune claw of Judgement | Gold Horn of Judgement | claw_Hyenja | 1125 | 2 |
| 753 | `kn_Avatar_WP_Maid01` | [Silver] maidbutterfly wings | Maid's Silver Spoon | claw02_Maid | 1125 | 2 |
| 760 | `kn_Avatar_WP_Maid02` | [Golden] maidbutterfly wings | Maid's Golden Spoon | claw01_Maid | 1125 | 2 |
| 782 | `kn_AvatarWP_Christmas` | Christmas Crystal Ring | Christmas Crystal Ring | Cristmas_Claw | 1125 | 2 |
| 791 | `kn_AvatarWP_Couple` | Walnut Donuts | Walnut Jelly Donut | claw_cash_donut | 1125 | 1 |
| 800 | `kn_AvatarWP_Martian` | Impulse Knuckle | Impulse Knuckles | CASH_claw_Martian | 1125 | 2 |
| 819 | `kn_AvatarWP_Ariel_01` | Ariel Knuckle | Bone Knuckle of Ariel | M_goblin_bone | 1125 | 1 |
| 1704 | `kn_AvatarWP_ComicFish_T2` | Crayfish claw | Lobster Claws | claw_cash_16 | 2125 | 2 |
| 1711 | `kn_AvatarWP_Pirate_T2` | Skeleton claw | Pirate King's Blade Claw | claw_cash_30 | 2125 | 2 |
| 1718 | `kn_AvatarWP_halloween_T2` | Asmodian Claw | Demon's Iron Claw | cash_claw_halloween | 2125 | 2 |
| 1725 | `kn_AvatarWP_Samurai_T2` | Heaven & Earth circle claw | Twin Dragon Genesis Fist | cash_claw_Samurai | 2125 | 2 |
| 1732 | `kn_AvatarWP_Cowboy_T2` | Bison claw | Cowboy Buffalo Claw | claw_cash_cowboy | 2125 | 2 |
| 1739 | `kn_AvatarWP_Saint01_T2` | Claw of judgement | Silver Horn of Judgement | claw_Hyenja_s | 2125 | 3 |
| 1746 | `kn_AvatarWP_Saint02_T2` | Rune claw of Judgement | Gold Horn of Judgement | claw_Hyenja | 2125 | 2 |
| 1753 | `kn_Avatar_WP_Maid01_T2` | [Silver] maidbutterfly wings | Maid's Silver Spoon | claw02_Maid | 2125 | 2 |
| 1760 | `kn_Avatar_WP_Maid02_T2` | [Golden] maidbutterfly wings | Maid's Gold Spoon | claw01_Maid | 2125 | 2 |
| 1782 | `kn_AvatarWP_Christmas_T2` | Christmas Crystal Ring | Christmas Crystal Ring | Cristmas_Claw | 2125 | 2 |
| 1791 | `kn_AvatarWP_Couple_T2` | Walnut Donuts | Walnut Jelly Donut | claw_cash_donut | 2125 | 1 |
| 1800 | `kn_AvatarWP_Martian_T2` | Impulse Knuckle | Impulse Knuckles | CASH_claw_Martian | 2125 | 2 |
| 1809 | `kn_AvatarWP_Shaman_T2` | Shaman knuckle | Exorcist Magic Claw | CASH_claw_shaman | 2125 | 2 |
| 1819 | `kn_AvatarWP_Ariel_01_T2` | Ariel Knuckle | Bone Knuckle of Ariel | M_goblin_bone | 2125 | 1 |

### BW - bow (4 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 717 | `bw_AvatarWP_halloween` | Sky Bow | Demon's Bow of the Blue Sky | cash_bow_halloween | 1131 | 2 |
| 724 | `bw_AvatarWP_Samurai` | Earth dragon bow | Samurai's Twin Dragon Bow | cash_bow_Samurai | 1131 | 2 |
| 1717 | `bw_AvatarWP_halloween_T2` | Sky Bow | Demon's Bow of the Blue Sky | cash_bow_halloween | 2131 | 2 |
| 1724 | `bw_AvatarWP_Samurai_T2` | Earth dragon bow | Samurai's Twin Dragon Bow | cash_bow_Samurai | 2131 | 2 |

### 2HSF - staff dua tangan (29 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 705 | `2hsf_AvatarWP_ComicFish` | Fairy broom staff | Fairy's Broom | staff_cash_16 | 1126 | 2 |
| 712 | `2hsf_AvatarWP_Pirate` | Pirate stick | Pirate King's Coral Staff | staff_cash_Lv30 | 1126 | 2 |
| 719 | `2hsf_AvatarWP_halloween` | Pumpkin Staff | Demon's Pumpkin Wand | 1h_sf_cash_halloween | 1126 | 2 |
| 726 | `2hsf_AvatarWP_Samurai` | Sakura staff | Sakura's Exorcism Bell | 2h_sf_cash_Samurai | 1126 | 2 |
| 733 | `2hsf_AvatarWP_Cowboy` | Bison staff | Great Chief's Cow Stick | 1h_sf_cash_cowboy | 1126 | 2 |
| 740 | `2hsf_AvatarWP_Saint01` | Staff of judgement | Staff of Judgement | staff_Hyenja_s | 1126 | 2 |
| 747 | `2hsf_AvatarWP_Saint02` | Rune staff of judgement | Wand of Judgement | staff_Hyenja | 1126 | 2 |
| 754 | `2hsf_Avatar_WP_Maid01` | [Silver] Maid duplicate key | Maid's Silver Key of Magic | 2h_sf02_Maid | 1126 | 2 |
| 761 | `2hsf_Avatar_WP_Maid02` | [Golden] Maid duplicate key | Maid's Golden Key of Magic | 2h_sf01_Maid | 1126 | 2 |
| 783 | `2hsf_AvatarWP_Christmas` | Christmas Colorful lollipop Staff | Christmas Lollipop | Cristmas_Staff | 1126 | 2 |
| 792 | `2hsf_AvatarWP_Couple` | Cranberry staff | Cranberry Popping Stick | staff_cash_donut | 1126 | 1 |
| 801 | `2hsf_AvatarWP_Martian` | Impulse Staff | Impulse Staff | CASH_staff_Martian | 1126 | 2 |
| 820 | `2hsf_AvatarWP_Ariel_01` | Ariel Mop | Mop of Ariel | C_umbrella_01 | 1126 | 1 |
| 821 | `2hsf_AvatarWP_Ariel_02` | Ariel Pink Umbrella | Pink Umbrella of Ariel | N_mop | 1126 | 1 |
| 1705 | `2hsf_AvatarWP_ComicFish_T2` | Fairy broom staff | Fairy's Broom | staff_cash_16 | 2126 | 2 |
| 1712 | `2hsf_AvatarWP_Pirate_T2` | Pirate stick | Pirate King's Coral Staff | staff_cash_Lv30 | 2126 | 2 |
| 1719 | `2hsf_AvatarWP_halloween_T2` | Pumpkin Staff | Demon's Pumpkin Wand | 1h_sf_cash_halloween | 2126 | 2 |
| 1726 | `2hsf_AvatarWP_Samurai_T2` | Sakura staff | Sakura's Exorcism Bell | 2h_sf_cash_Samurai | 2126 | 2 |
| 1733 | `2hsf_AvatarWP_Cowboy_T2` | Bison staff | Great Chief's Cow Stick | 1h_sf_cash_cowboy | 2126 | 2 |
| 1740 | `2hsf_AvatarWP_Saint01_T2` | Staff of judgement | Staff of Judgement | staff_Hyenja_s | 2126 | 3 |
| 1747 | `2hsf_AvatarWP_Saint02_T2` | Rune staff of judgement | Wand of Judgement | staff_Hyenja | 2126 | 2 |
| 1754 | `2hsf_Avatar_WP_Maid01_T2` | [Silver] Maid duplicate key | Maid's Silver Key of Magic Power | 2h_sf02_Maid | 2126 | 2 |
| 1761 | `2hsf_Avatar_WP_Maid02_T2` | [Golden] Maid duplicate key | Maid's Golden Key of Magic Power | 2h_sf01_Maid | 2126 | 2 |
| 1783 | `2hsf_AvatarWP_Christmas_T2` | Christmas Colorful lollipop Staff | Christmas Lollipop | Cristmas_Staff | 2126 | 2 |
| 1792 | `2hsf_AvatarWP_Couple_T2` | Cranberry staff | Cranberry Popping Stick | staff_cash_donut | 2126 | 1 |
| 1801 | `2hsf_AvatarWP_Martian_T2` | Impulse Staff | Impulse Staff | CASH_staff_Martian | 2126 | 2 |
| 1810 | `2hsf_AvatarWP_Shaman_T2` | Shaman staff | Exorcist Long Hole | CASH_staff_shaman | 2126 | 2 |
| 1820 | `2hsf_AvatarWP_Ariel_01_T2` | Ariel Mop | Mop of Ariel | N_mop | 2126 | 1 |
| 1821 | `2hsf_AvatarWP_Ariel_02_T2` | Ariel Pink Umberlla | Pink Umbrella of Ariel | C_umbrella_01 | 2126 | 1 |

### 1HSF - wand satu tangan (29 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 706 | `1hsf_AvatarWP_ComicFish` | Octopus wand | Octopus Prince's Shooting Star Wand | wand_cash_16 | 1115 | 2 |
| 713 | `1hsf_AvatarWP_Pirate` | Pearl wand | Pirate King's Pearl Wand | wand_cash_30 | 1115 | 2 |
| 720 | `1hsf_AvatarWP_halloween` | Wand of Elyos | Demon's Skeleton Wand | cash_wand_halloween | 1115 | 2 |
| 727 | `1hsf_AvatarWP_Samurai` | Zhuge liang pachoseon | Zhuge Liang's Palm-leaf Fan | cash_wand_Samurai | 1115 | 2 |
| 734 | `1hsf_AvatarWP_Cowboy` | Crown Eagle Wand | Crown Eagle Wand | wand_cash_cowboy | 1115 | 2 |
| 741 | `1hsf_AvatarWP_Saint01` | Wand of judgement | King's Staff of Judgement | wand_Hyenja_s | 1115 | 2 |
| 748 | `1hsf_AvatarWP_Saint02` | Rune wand of judgement | Angelic Wand of Judgement | wand_Hyenja | 1115 | 2 |
| 755 | `1hsf_Avatar_WP_Maid01` | [Silver] maid Umbrella | Maid's Marvelous Umbrella | wand02_Maid | 1115 | 2 |
| 762 | `1hsf_Avatar_WP_Maid02` | [Golden] maid Umbrella | Maid's Miraculous Umbrella | wand01_Maid | 1115 | 2 |
| 784 | `1hsf_AvatarWP_Christmas` | Christmas Colorful lollipop wand | Christmas Sucker | Cristmas_Wand | 1115 | 2 |
| 793 | `1hsf_AvatarWP_Couple` | Heart Chocolate Muffin | Chocolate Heart Mufin | wand_cash_donut | 1115 | 1 |
| 802 | `1hsf_AvatarWP_Martian` | Impulse Wand | Impulse Wand | CASH_wand_Martian | 1115 | 2 |
| 822 | `1hsf_AvatarWP_Ariel_01` | Ariel Mortar | Pestle of Ariel | moon_weapone | 1115 | 1 |
| 823 | `1hsf_AvatarWP_Ariel_02` | Ariel Tornado Candy | Tornado Candy of Ariel | M_love_candy_01 | 1115 | 1 |
| 1706 | `1hsf_AvatarWP_ComicFish_T2` | Octopus wand | Octopus Prince's Shooting Star Wand | wand_cash_16 | 2115 | 2 |
| 1713 | `1hsf_AvatarWP_Pirate_T2` | Pearl wand | Pirate King's Pearl Wand | wand_cash_30 | 2115 | 2 |
| 1720 | `1hsf_AvatarWP_halloween_T2` | Wand of Elyos | Demon's Skeleton Wand | cash_wand_halloween | 2115 | 2 |
| 1727 | `1hsf_AvatarWP_Samurai_T2` | Zhuge liang pachoseon | Zhuge Liang's Palm-leaf Fan | cash_wand_Samurai | 2115 | 2 |
| 1734 | `1hsf_AvatarWP_Cowboy_T2` | Crown Eagle Wand | Crown Eagle Wand | wand_cash_cowboy | 2115 | 2 |
| 1741 | `1hsf_AvatarWP_Saint01_T2` | Wand of judgement | King's Staff of Judgement | wand_Hyenja_s | 2115 | 3 |
| 1748 | `1hsf_AvatarWP_Saint02_T2` | Rune wand of judgement | Angelic Wand of Judgement | wand_Hyenja | 2115 | 2 |
| 1755 | `1hsf_Avatar_WP_Maid01_T2` | [Silver] maid Umbrella | Maid's Marvelous Umbrella | wand02_Maid | 2115 | 2 |
| 1762 | `1hsf_Avatar_WP_Maid02_T2` | [Golden] maid Umbrella | Maid's Marvelous Umbrella | wand01_Maid | 2115 | 2 |
| 1784 | `1hsf_AvatarWP_Christmas_T2` | Christmas Colorful lollipop wand | Christmas Sucker | Cristmas_Wand | 2115 | 2 |
| 1793 | `1hsf_AvatarWP_Couple_T2` | Heart Chocolate Muffin | Chocolate Heart Mufin | wand_cash_donut | 2115 | 1 |
| 1802 | `1hsf_AvatarWP_Martian_T2` | Impulse Wand | Impulse Wand | CASH_wand_Martian | 2115 | 2 |
| 1811 | `1hsf_AvatarWP_Shaman_T2` | Shaman wand | Exorcist Short Hole | CASH_wand_shaman | 2115 | 2 |
| 1822 | `1hsf_AvatarWP_Ariel_01_T2` | Ariel Ball Mortar | Pestle of Ariel | moon_weapone | 2115 | 1 |
| 1823 | `1hsf_AvatarWP_Ariel_02_T2` | Ariel Twister Candy | Tornado Candy of Ariel | M_love_candy_01 | 2115 | 1 |

### CS - card shooter (22 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 764 | `cs_Avatar_ComicFish` | Ray shooter | Ray Shooter of the Sea | cash_sea_card | 1134 | 2 |
| 766 | `cs_Avatar_Pirate` | Pirate king compass | Pirate King's Compass Shooter Key | cash_pirate_card | 1134 | 2 |
| 768 | `cs_Avatar_halloween` | Shooter of Elyos | Demon's Bone Shooter | cash_halloween_card | 1134 | 2 |
| 770 | `cs_Avatar_Samurai` | Samurai shooter | Samurai's Kunai | card_Hyenja | 1134 | 2 |
| 772 | `cs_Avatar_Cowboy` | Hawk cowboy shooter | Cowboy Hawk Shooter | card_cash_cowboy | 1134 | 2 |
| 774 | `cs_Avatar_Saint02` | Angel Wing Shooter | Soul Wing Shooter of Judgement | card_Hyenja | 1134 | 2 |
| 785 | `cs_Avatar_Christmas` | Christmas Wreath Shooter | Christmas Wreath Shooter | Cristmas_card | 1134 | 2 |
| 794 | `cs_AvatarWP_Couple` | Candy Pretzels | Candy Pretzel Shooter | couple_card | 1134 | 1 |
| 803 | `cs_AvatarWP_Martian` | Impulse Card Shooter | Impulse Shooter | CASH_card_Martian | 1134 | 2 |
| 824 | `cs_AvatarWP_Ariel_01` | Ariel Frog Bag | Frog Bag of Ariel | C_frog_01 | 1134 | 1 |
| 1764 | `cs_Avatar_ComicFish_T2` | Ray shooter | Ray Shooter of the Sea | cash_sea_card | 2134 | 2 |
| 1766 | `cs_Avatar_Pirate_T2` | Pirate king compass | Pirate King's Compass Shooter Key | cash_pirate_card | 2134 | 2 |
| 1768 | `cs_Avatar_halloween_T2` | Shooter of Elyos | Demon's Bone Shooter | cash_halloween_card | 2134 | 2 |
| 1770 | `cs_Avatar_Samurai_T2` | Samurai shooter | Samurai's Kunai | card_Hyenja | 2134 | 2 |
| 1772 | `cs_Avatar_Cowboy_T2` | Hawk cowboy shooter | Cowboy Hawk Shooter | card_cash_cowboy | 2134 | 2 |
| 1774 | `cs_Avatar_Saint02_T2` | Angel Wing Shooter | Soul Wing Shooter of Judgement | card_Hyenja | 2134 | 2 |
| 1776 | `cs_Avatar_Saint01_T2` | Angel Wing Shooter |  | card_Hyenja_s | 2134 | 3 |
| 1785 | `cs_Avatar_Christmas_T2` | Christmas Wreath Shooter | Christmas Wreath Shooter | Cristmas_card | 2134 | 2 |
| 1794 | `cs_AvatarWP_Couple_T2` | Candy Pretzels | Candy Pretzel Shooter | couple_card | 2134 | 1 |
| 1803 | `cs_AvatarWP_Martian_T2` | Impulse Card Shooter | Impulse Shooter | CASH_card_Martian | 2134 | 2 |
| 1812 | `cs_AvatarWP_Shaman_T2` | Shaman card shooter | Exorcist Magic Teeth | CASH_card_shaman | 2134 | 2 |
| 1824 | `cs_AvatarWP_Ariel_01_T2` | Ariel Frog Bag | Frog Bag of Ariel | C_frog_01 | 2134 | 1 |

### CU - cube (22 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 765 | `cu_Avatar_ComicFish` | Sea serpents | Attacking Dragon of the Sea | cash_sea_cube | 1135 | 2 |
| 767 | `cu_Avatar_Pirate` | Pirate king cube | Pirate King's Portable Cannon Cube | cash_pirate_cube | 1135 | 2 |
| 769 | `cu_Avatar_halloween` | Box of Elyos | Demon's Reaper | cash_halloween_cube | 1135 | 2 |
| 771 | `cu_Avatar_Samurai` | Soul of samurai | Samurai's Horn | cube_Hyenja | 1135 | 2 |
| 773 | `cu_Avatar_Cowboy` | Soul of cowboy | Cowboy Chief's Soul | cube_cash_cowboy | 1135 | 2 |
| 775 | `cu_Avatar_Saint02` | Angel Crown | Soul Crown of Judgement | cube_Hyenja | 1135 | 2 |
| 786 | `cu_Avatar_Christmas` | Christmas Snowflake box | Christmas Snow Flower Crystal | Cristmas_cube | 1135 | 2 |
| 795 | `cu_AvatarWP_Couple` | Heart Strawberry Donuts | Strawberry Heart Donut | couple_cube | 1135 | 1 |
| 804 | `cu_AvatarWP_Martian` | Impulse Cube | Impulse Cube | CASH_cube_Martian | 1135 | 2 |
| 825 | `cu_AvatarWP_Ariel_01` | Ariel Wings | Heart Wing of Ariel | couple_cube | 1135 | 1 |
| 1765 | `cu_Avatar_ComicFish_T2` | Sea serpents | Attacking Dragon of the Sea | cash_sea_cube | 2135 | 2 |
| 1767 | `cu_Avatar_Pirate_T2` | Pirate king cube | Pirate King's Portable Cannon Cube | cash_pirate_cube | 2135 | 2 |
| 1769 | `cu_Avatar_halloween_T2` | Box of Elyos | Demon's Reaper | cash_halloween_cube | 2135 | 2 |
| 1771 | `cu_Avatar_Samurai_T2` | Soul of samurai | Samurai's Horn | cube_Hyenja | 2135 | 2 |
| 1773 | `cu_Avatar_Cowboy_T2` | Soul of cowboy | Cowboy Chief's Soul | cube_cash_cowboy | 2135 | 2 |
| 1775 | `cu_Avatar_Saint02_T2` | Angel Crown | Soul Crown of Judgement | cube_Hyenja | 2135 | 2 |
| 1777 | `cu_Avatar_Saint01_T2` | Angel Crown |  | cube_Hyenja_s | 2135 | 3 |
| 1786 | `cu_Avatar_Christmas_T2` | Christmas Snowflake box | Christmas Snow Flower Crystal | Cristmas_cube | 2135 | 2 |
| 1795 | `cu_AvatarWP_Couple_T2` | Heart Strawberry Donuts | Strawberry Heart Donut | couple_cube | 2135 | 1 |
| 1804 | `cu_AvatarWP_Martian_T2` | Impulse Cube | Impulse Cube | CASH_cube_Martian | 2135 | 2 |
| 1813 | `cu_AvatarWP_Shaman_T2` | Shaman cube | Exorcist Basket | CASH_cube_shaman | 2135 | 2 |
| 1825 | `cu_AvatarWP_Ariel_01_T2` | Ariel Heart Wings | Heart Wing of Ariel | Ariel_cube | 2135 | 1 |

## Slot: Helm & topi (217 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 3 | `CASH_Avatar_helmet_FairyM` | Fairy Hat | Fairy Hat | M_Fairy_helmet | 1411 | 2 |
| 10 | `CASH_Avatar_helmet_PirateM` | Pirate Helmet | Pirate Hat | CASH_Avatar_helmet_PirateM | 1411 | 2 |
| 15 | `CASH_Avatar_helmet_POfficerM` | Officer Hat | Pirke General's Hat | Uniform_helmet | 1411 | 2 |
| 21 | `CASH_Avatar_helmet_Halloween` | Elyos Hat | Demon Hat | CASH_Avatar_helmet_HalloweenM | 1411 | 2 |
| 27 | `CASH_Avatar_helmet_Cowboy` | Cowboy Hat | Cowboy Hat | CASH_Cow_cap_M | 1411 | 2 |
| 33 | `CASH_Avatar_cap_Saint` | Sage Head band | Sage Hair Band | CASH_Hyenja_cap_M | 1411 | 2 |
| 39 | `CASH_Avatar_helmet_Maid` | Maid Head band | Maid Hat | CASH_maid_cap_M | 1411 | 2 |
| 44 | `CASH_Avatar_helmet_Samurai` | Samurai Helmet | Samurai Headband | CASH_Avatar_helmet_SamuraiM | 1411 | 3 |
| 51 | `CASH_Avatar_helmet_punkW` | Punk Hair | Punker Hat | W_punk_cap | 1411 | 2 |
| 57 | `CASH_Avatar_helmet_Christmas` | Santa Hat | Santa Hat | M_Christmas_helmet | 1411 | 2 |
| 63 | `CASH_Avatar_helmet_ChristmasR` | Luxury Santa Hat | Luxurious Santa Hat | M_Christmas_helmet_c | 1411 | 2 |
| 69 | `CASH_Avatar_helmet_CloneTrainer_01` | Sea Urchin Helmet | Trainer's Sea Urchin Hat | CASH_Avatar_cap_CloneTrainer_01 | 1411 | 2 |
| 70 | `CASH_Avatar_helmet_CloneTrainer_02` | Lolo hat | Trainer's Loro Hat | CASH_Avatar_cap_CloneTrainer_02 | 1411 | 2 |
| 76 | `CASH_Avatar_helmet_Martian` | Martian Costum Helmet | Martian Helmet | CASH_Avatar_cap_Martian_M | 1411 | 2 |
| 82 | `CASH_Avatar_helmet_Shaman` | Shaman Cap | Exorcist's Kappa Cap | CASH_Avatar_cap_JP_Contest_M | 1411 | 3 |
| 87 | `CASH_Avatar_helmet_Shaman_B` | Shaman Hat | Exorcist's Puppy Cap | CASH_Avatar_cap_JP_Contest_W | 1411 | 3 |
| 96 | `CASH_Avatar_helmet_MilitaryBandM` | Military Uniform Hat | Marching Band Hat | W_militaryband_helmet | 1411 | 2 |
| 102 | `CASH_Avatar_helmet_MilitaryM` | Military Cap | Military Hat | Military_helmet | 1411 | 2 |
| 115 | `CASH_Avatar_helmet_Dog` | Dog Hat | Puppy Hat | HELMET_Dog | 1411 | 2 |
| 120 | `CASH_Avatar_helmet_Crocodile` | Alligator Hat | Crocodile Hat | HELMET_Crocodile | 1411 | 2 |
| 125 | `CASH_Avatar_helmet_Koala` | Koala Hat | Koala Hat | HELMET_Koala | 1411 | 2 |
| 130 | `CASH_Avatar_helmet_panda` | Panda Hat | Panda Hat | HELMET_panda | 1411 | 2 |
| 135 | `CASH_Avatar_helmet_Penguin` | Penguin Hat | Penguin Hat | HELMET_penguin | 1411 | 2 |
| 140 | `CASH_Avatar_helmet_Explorer` | Explorer Hat | Explorer Hat | HELMET_05 | 1411 | 2 |
| 151 | `CASH_Avatar_helmet_PajamaM` | Pajama Hat (Male) | Pajama Hat | M_Pajama_helmet | 1411 | 2 |
| 157 | `CASH_Avatar_helmet_ButlerM` | Butler's Helmet (Male) | Butler Cap | M_Butler_helmet_new | 1411 | 2 |
| 162 | `CASH_Avatar_helmet_T-ara` | Tiara Hat | Diva Hat | CASH_Avatar_cap_T-ara | 1411 | 2 |
| 168 | `CASH_Avatar_helmet_WarSchool_A` | Combat uniforms headband | Combat School Uniform Headband | CASH_Avatar_cap_Sailor_HairBand | 1411 | 3 |
| 169 | `CASH_Avatar_helmet_WarSchool_B` | Combat uniforms headset | Combat School Uniform Headset | CASH_Avatar_cap_Sailor_HeadPhone | 1411 | 3 |
| 182 | `CASH_Avatar_helmet_WeddingM` | Wedding Hat (Male) | Wedding Hat | M_Wedding_helmet | 1411 | 2 |
| 188 | `CASH_Avatar_helmet_WeddingW` | Wedding Veil (Female) | Wedding Veil (F) |  | 1411 | 1 |
| 193 | `CASH_Avatar_helmet_SeraUniformM` | Sailor's Hat (Male) | Sailor Hat | Sailor_helmet1 | 1411 | 2 |
| 198 | `CASH_Avatar_helmet_SeraUniformW` | Sailor's Hat (Female) | Sailor Hat (F) |  | 1411 | 1 |
| 210 | `Avatar_CatCap_kuruMW` | Nekomimi Band | Cat Headband | Avatar_CatCap_kuru_M | 1411 | 1 |
| 211 | `Avatar_RoseCap_kuruMW` | Rose Headband | Rose Headband | Avatar_RoseCap_kuru_M | 1411 | 1 |
| 219 | `CASH_Avatar_helmet_bonnyPW` | Pink Bunny hair band (Female) | Pink Bunny Ears (F) |  | 1411 |  |
| 224 | `CASH_Avatar_helmet_bonnyBW` | Black Bunny hair band (Female) | Black Bunny Ears (F) |  | 1411 |  |
| 229 | `CASH_Avatar_helmet_HunterGM` | Robin Hood Feather hats (Male) | Robin Hood Feather Cap (M) | HELMET_703 | 1411 |  |
| 234 | `CASH_Avatar_helmet_NinjacapM` | Ninja Hood (Male) | Ninja Hood (M) | HELMET_702 | 1411 | 2 |
| 240 | `CASH_Avatar_helmet_Templars01` | Beater Crown | Templar Knights' Crown | CASH_Avatar_cap_SAO_MA | 1411 | 2 |
| 241 | `CASH_Avatar_helmet_Templars02` | Beater Helmet | Templar Knights' Helmet | CASH_Avatar_cap_SAO_MB | 1411 | 2 |
| 247 | `Avatar_helmet_beginner` | Beginner's Helmet | Beginner's Helmet | HELMET_38 | 1411 | 1 |
| 263 | `Avatar_helmet_Juggler` | Magician Hat (Male) | Magician Hat | HELMET_802_1 | 1411 | 1 |
| 268 | `Avatar_helmet_Diver` | Diving Mask | Diving Helmet | HELMET_16 | 1411 | 1 |
| 275 | `Avatar_helmet_Magician` | Wizard Hat | Wizard Hat | HELMET_802 | 1411 | 2 |
| 284 | `Avatar_helmet_RomeM` | Roman Helmet (Male) | Roman Helmet (M) | HELMET_601 | 1411 | 1 |
| 289 | `Avatar_helmet_PlateM` | Metal Helmet (Male) | Platemail Helmet (M) | HELMET_603 | 1411 | 1 |
| 295 | `Avatar_helmet_Kai_violetM` | Kai's Violet Hat (Male) | Purple Kai Hat | Avatar_cat_helmet_01 | 1411 | 1 |
| 300 | `Avatar_helmet_Kai_brownM` | Kai's Brown Hat (Male) | Brown Kai Hat | Avatar_cat_helmet_02 | 1411 | 1 |
| 305 | `Avatar_helmet_SantaM` | Antler Head band | Antlers Hairband | Avatar_deer_cornu_helmet | 1411 | 1 |
| 307 | `Avatar_helmet_Santa1M` | Christmas hat | Red Hat | Avatar_santa_helmet | 1411 | 1 |
| 320 | `Avatar_helmet_GM_A` | GM Helmet | GM Kai Hat | HELMET_gm_01 | 1411 | 1 |
| 380 | `CASH_Avatar_helmet_FairyBlue` | Blue Fairy Feather | Blue Fairy Feather | CASH_blueangel_hairband | 1411 | 2 |
| 381 | `CASH_Avatar_helmet_FairyPink` | Pink Fairy Feather | Pink Fairy Feather | CASH_redangel_hairband | 1411 | 2 |
| 382 | `CASH_Avatar_helmet_FairyGreen` | Green Fairy Feather | Green Fairy Feather | CASH_greenangel_hairband | 1411 | 2 |
| 383 | `CASH_Avatar_helmet_Magicianband` | Magician hair band | Wizard Headband | HELMET_804 | 1411 | 2 |
| 384 | `CASH_Avatar_helmet_Bikehelmet` | Motorcycle Helmet | Motorcycle Helmet | HELMET_28 | 1411 | 2 |
| 385 | `CASH_Avatar_helmet_MagicHat001` | Black magician hat | Black Magic Hat | Avatar_MagicHat001 | 1411 | 2 |
| 386 | `CASH_Avatar_helmet_MagicHat002` | Red magician hat | Red Magic Hat | Avatar_MagicHat002 | 1411 | 2 |
| 387 | `CASH_Avatar_helmet_MagicHat003` | Clown Hat | Clown Magic Hat | Avatar_MagicHat003 | 1411 | 2 |
| 388 | `CASH_Avatar_helmet_MagicHat004` | Dark Magician hat | Checkered Magic Hat | Avatar_MagicHat004 | 1411 | 2 |
| 390 | `CASH_Avatar_helmet_FlowerHat001` | Beach lovers white hat | White Beach Hat | Avatar_FlowerHat001 | 1411 | 1 |
| 391 | `CASH_Avatar_helmet_FlowerHat003` | Beach lovers red hat | Red Beach Hat | Avatar_FlowerHat003 | 1411 | 1 |
| 392 | `CASH_Avatar_helmet_FlowerHat004` | Beach lovers green hat | Green Beach Hat | Avatar_FlowerHat004 | 1411 | 1 |
| 393 | `CASH_Avatar_helmet_FlowerHat005` | Beach lovers yellow hat | Yellow Beaech Hat | Avatar_FlowerHat005 | 1411 | 1 |
| 406 | `CASH_Avatar_helmet_Helloween` | Pumpkin hat | Pumpkin Hat | HELMET_ph | 1411 | 1 |
| 407 | `CASH_Avatar_helmet_Racinghelmet` | Racing Helmet | Racing Helmet | HELMET_29 | 1411 | 1 |
| 408 | `CASH_Avatar_helmet_Yellowballcap` | Yellow baseball hat | Yellow Baseball Cap | HELMET_20 | 1411 | 1 |
| 409 | `CASH_Avatar_helmet_Whiteballcap` | White baseball hat | White Baseball Cap | HELMET_21 | 1411 | 1 |
| 410 | `CASH_Avatar_helmet_Blueballcap` | Blue baseball hat | Blue Baseball Cap | HELMET_22 | 1411 | 1 |
| 411 | `CASH_Avatar_helmet_Greenballcap` | Green baseball hat | Green Baseball Cap | HELMET_19 | 1411 | 1 |
| 412 | `CASH_Avatar_helmet_Redballcap` | Red baseball hat | Red Baseball Cap | HELMET_18 | 1411 | 1 |
| 414 | `CASH_Avatar_helmet_Tutankhamun` | Tutankhamun mask | Tutankhamen Headress | Avatar_Tutankhamun | 1411 | 3 |
| 416 | `Avatar_helmet_RugbyR` | Red Rugby Helmet | Football Helmet (Red) | HELMET_26 | 1411 | 1 |
| 417 | `Avatar_helmet_RugbyW` | White Rugby Helmet | Football Helmet (White) | HELMET_25 | 1411 | 1 |
| 418 | `Avatar_helmet_Pilot` | Pilot Helmet (Black) | Black Pilot Helmet | HELMET_02 | 1411 | 1 |
| 419 | `Avatar_helmet_Firefighter` | Firefighter helmet | Fire Fighter Helmet | HELMET_27 | 1411 | 1 |
| 420 | `Avatar_helmet_Germanhelmet` | Army helmet | Baron Helmet | HELMET_03 | 1411 | 1 |
| 421 | `Avatar_helmet_Redballhelmet` | Red Baseball Helmet | Red Baseball Helmet | HELMET_23 | 1411 | 1 |
| 422 | `Avatar_helmet_Blueballhelmet` | Blue Baseball Helmet | Blue Baseball Helmet | HELMET_24 | 1411 | 1 |
| 423 | `Avatar_helmet_Inlinehelmet` | Inline Helmet | Bike Helmet | HELMET_30 | 1411 | 1 |
| 424 | `Avatar_helmet_RabbitEar` | Rabbit ear Hairband | Bunny Headband | HELMET_12 | 1411 | 1 |
| 425 | `Avatar_helmet_Cathairband` | Cat ear Hairband | Neko Headband | HELMET_14 | 1411 | 1 |
| 426 | `Avatar_helmet_Devilhairband` | Devil Hairband | Devil Headband | HELMET_13 | 1411 | 1 |
| 427 | `Avatar_helmet_Militaryberet` | Black Baret | Black Beret | HELMET_07 | 1411 | 1 |
| 428 | `Avatar_helmet_Blackfedora` | Black Gentleman hat | Black Fedora | HELMET_08 | 1411 | 1 |
| 429 | `Avatar_helmet_Woolenhat` | Fur hat | Fluffy Hat | HELMET_17 | 1411 | 1 |
| 430 | `Avatar_helmet_Graduationhat` | Graduation cap | Graduation Cap | HELMET_11 | 1411 | 1 |
| 431 | `Avatar_helmet_Kakihat` | Khaki hat | Khaki Hat | HELMET_10 | 1411 | 1 |
| 432 | `Avatar_helmet_Blackbandana` | Black bandana | Black Bandana | HELMET_09 | 1411 | 1 |
| 433 | `Avatar_helmet_BlackNuddle` | Noodles head | Black Noodle Hair | Black_Nuddle_Helmet | 1411 | 1 |
| 434 | `CASH_Avatar_helmet_Empty` | Transparant Cap | Transparent Hat |  | 1411 | 2 |
| 534 | `Avatar_helmet_RabbitEar_Star` | Star rabbit ear | Star Bunny Ears | band_star | 1411 | 1 |
| 535 | `Avatar_helmet_RabbitEar_Heart` | Love rabbit ear | Heart Bunny Ears | band_heart | 1411 | 1 |
| 536 | `Avatar_helmet_RabbitEar_Jewel` | Jewel rabbit ear | Jeweled Bunny Ears | band_jewellery | 1411 | 1 |
| 545 | `Avatar_helmet_Christmas_hairband` | Antler Hairband | Thermal Antler | CASH_Christmas_hairband | 1411 | 2 |
| 546 | `Avatar_helmet_ChristmasR_hairband` | Rudolph Horn | Rudolph's Antlers | CASH_Christmas_hairband_01 | 1411 | 3 |
| 547 | `Avatar_helmet_Angel_ring` | Angel Ring | Cherub Ring | CASH_Angel_ring | 1411 | 2 |
| 553 | `CASH_Avatar_helmet_Cowboy_red` | Western Hat | Red Cowboy Hat | Cow_redhelmet | 1411 | 2 |
| 554 | `CASH_Avatar_helmet_Cowboy_blue` | Twilight Cowboy Hat | Twilight Western Hat | Cow_bluehelmet | 1411 | 2 |
| 555 | `CASH_Avatar_helmet_Cowboy_mexi` | Sombrero | Mexican Hat | Cow_mexihelmet | 1411 | 2 |
| 556 | `CASH_Avatar_helmet_Cowboy_indi` | Indians Hat | Indian Hat | Cow_indihelmet | 1411 | 2 |
| 557 | `Avatar_helmet_Saint_Rome` | War Soul Helmet | Antler Helmet of Judgement | CASH_Hyenja_romehelmet | 1411 | 2 |
| 577 | `Avatar_helmet_band_T-ara01` | Tiara Hairband | Diva Hairband | CASH_Avatar_band_T-ara_M | 1411 | 2 |
| 671 | `Avatar_helmet_rudi` | Morriah hat | Rudy Hat | rudi_helmet | 1411 | 1 |
| 675 | `Avatar_helmet_seirua` | Seirua Helmet | Seirua Hat | seirua_helmet | 1411 | 1 |
| 679 | `Avatar_helmet_Raiki` | Rick Helmet | Raiki Hat | Raiki_helmet | 1411 | 1 |
| 683 | `Avatar_helmet_Railing` | Railing Hat | Rairing Hat | Railing_helmet | 1411 | 1 |
| 832 | `Cash_test_he` |  |  | HELMET_panda | 1411 |  |
| 1003 | `CASH_Avatar_helmet_FairyM_T2` | Fairy Hat | Fairy Hat | M_Fairy_helmet | 2411 | 2 |
| 1010 | `CASH_Avatar_helmet_PirateM_T2` | Pirate Helmet | Pirate Hat | CASH_Avatar_helmet_PirateM | 2411 | 2 |
| 1015 | `CASH_Avatar_helmet_POfficerM_T2` | Officer Hat | Pirke General's Hat | Uniform_helmet | 2411 | 2 |
| 1021 | `CASH_Avatar_helmet_Halloween_T2` | Asmodian Hat | Demon Hat | CASH_Avatar_helmet_HalloweenM | 2411 | 2 |
| 1027 | `CASH_Avatar_helmet_Cowboy_T2` | Cowboy Hat | Cowboy Hat | CASH_Cow_cap_M | 2411 | 2 |
| 1033 | `CASH_Avatar_cap_Saint_T2` | Sage Head band | Sage Hair Band | CASH_Hyenja_cap_M | 2411 | 2 |
| 1039 | `CASH_Avatar_helmet_Maid_T2` | Maid Head band | Maid Hat | CASH_maid_cap_M | 2411 | 2 |
| 1044 | `CASH_Avatar_helmet_Samurai_T2` | Samurai Helmet | Samurai Headband | CASH_Avatar_helmet_SamuraiM | 2411 | 3 |
| 1051 | `CASH_Avatar_helmet_punkW_T2` | Punk Hair | Punker Hat | W_punk_cap | 2411 | 2 |
| 1057 | `CASH_Avatar_helmet_Christmas_T2` | Santa Hat | Santa Hat | M_Christmas_helmet | 2411 | 2 |
| 1063 | `CASH_Avatar_helmet_ChristmasR_T2` | Luxury Santa Hat | Luxurious Santa Hat | M_Christmas_helmet_c | 2411 | 2 |
| 1069 | `CASH_Avatar_helmet_CloneTrainer_01_T2` | Sea Urchin Helmet | Trainer's Sea Urchin Hat | CASH_Avatar_cap_CloneTrainer_01 | 2411 | 2 |
| 1070 | `CASH_Avatar_helmet_CloneTrainer_02_T2` | Lolo hat | Trainer's Loro Hat | CASH_Avatar_cap_CloneTrainer_02 | 2411 | 2 |
| 1076 | `CASH_Avatar_helmet_Martian_T2` | Martian Costum Helmet | Martian Helmet | CASH_Avatar_cap_Martian_M | 2411 | 2 |
| 1082 | `CASH_Avatar_helmet_Shaman_T2` | Shaman Cap | Exorcist's Kappa Cap | CASH_Avatar_cap_JP_Contest_M | 2411 | 2 |
| 1087 | `CASH_Avatar_helmet_Shaman_B_T2` | Shaman Hat | Exorcist's Puppy Cap | CASH_Avatar_cap_JP_Contest_W | 2411 | 2 |
| 1096 | `CASH_Avatar_helmet_MilitaryBandM_T2` | Military Uniform Hat | Marching Band Hat | W_militaryband_helmet | 2411 | 2 |
| 1102 | `CASH_Avatar_helmet_MilitaryM_T2` | Military Cap | Military Hat | Military_helmet | 2411 | 2 |
| 1115 | `CASH_Avatar_helmet_Dog_T2` | Dog Hat | Puppy Hat | HELMET_Dog | 2411 | 2 |
| 1120 | `CASH_Avatar_helmet_Crocodile_T2` | Alligator Hat | Crocodile Hat | HELMET_Crocodile | 2411 | 2 |
| 1125 | `CASH_Avatar_helmet_Koala_T2` | Koala Hat | Koala Hat | HELMET_Koala | 2411 | 2 |
| 1130 | `CASH_Avatar_helmet_panda_T2` | Panda Hat | Panda Hat | HELMET_panda | 2411 | 2 |
| 1135 | `CASH_Avatar_helmet_Penguin_T2` | Penguin Hat | Penguin Hat | HELMET_penguin | 2411 | 2 |
| 1140 | `CASH_Avatar_helmet_Explorer_T2` | Explorer Hat | Explorer Hat | HELMET_05 | 2411 | 2 |
| 1151 | `CASH_Avatar_helmet_PajamaM_T2` | Pajama Hat | Pajama Hat | M_Pajama_helmet | 2411 | 2 |
| 1157 | `CASH_Avatar_helmet_ButlerM_T2` | Butler's Helmet (Male) | Butler Cap | M_Butler_helmet_new | 2411 | 2 |
| 1162 | `CASH_Avatar_helmet_T-ara_T2` | T-ara Hat | Diva Hat | CASH_Avatar_cap_T-ara | 2411 | 2 |
| 1168 | `CASH_Avatar_helmet_WarSchool_A_T2` | Combat uniforms headband | Combat School Uniform Headband | CASH_Avatar_cap_Sailor_HairBand | 2411 | 3 |
| 1169 | `CASH_Avatar_helmet_WarSchool_B_T2` | Combat uniforms headset | Combat School Uniform Headset | CASH_Avatar_cap_Sailor_HeadPhone | 2411 | 3 |
| 1182 | `CASH_Avatar_helmet_WeddingM_T2` | Wedding Hat (Male) | Wedding Hat | M_Wedding_helmet | 2411 | 2 |
| 1188 | `CASH_Avatar_helmet_WeddingW_T2` | Wedding Veil (Female) | Wedding Veil (F) |  | 2411 | 1 |
| 1193 | `CASH_Avatar_helmet_SeraUniformM_T2` | Sailor's Hat (Male) | Sailor Hat | Sailor_helmet1 | 2411 | 2 |
| 1198 | `CASH_Avatar_helmet_SeraUniformW_T2` | Sailor's Hat (Female) | Sailor Hat (F) |  | 2411 | 1 |
| 1210 | `Avatar_CatCap_kuruMW_T2` | Nekomimi Band | Cat Headband | Avatar_CatCap_kuru_M | 2411 | 1 |
| 1211 | `Avatar_RoseCap_kuruMW_T2` | Rose Headband | Rose Headband | Avatar_RoseCap_kuru_M | 2411 | 1 |
| 1219 | `CASH_Avatar_helmet_bonnyPW_T2` | Pink Bunny hair band (Female) | Pink Bunny Ears (F) |  | 2411 |  |
| 1224 | `CASH_Avatar_helmet_bonnyBW_T2` | Black Bunny hair band (Female) | Black Bunny Ears (F) |  | 2411 |  |
| 1229 | `CASH_Avatar_helmet_HunterGM_T2` | Robin Hood Feather hats (Male) | Robin Hood Feather Cap (M) | HELMET_703 | 2411 |  |
| 1234 | `CASH_Avatar_helmet_NinjacapM_T2` | Ninja Hood (Male) | Ninja Hood (M) | HELMET_702 | 2411 | 2 |
| 1240 | `CASH_Avatar_helmet_Templars01_T2` | Beater Crown | Templar Knights' Crown | CASH_Avatar_cap_SAO_MA | 2411 | 2 |
| 1241 | `CASH_Avatar_helmet_Templars02_T2` | Beater Helmet | Templar Knights' Helmet | CASH_Avatar_cap_SAO_MB | 2411 | 2 |
| 1247 | `Avatar_helmet_beginner_T2` | Beginner's Helmet | Beginner's Helmet | HELMET_38 | 2411 | 1 |
| 1263 | `Avatar_helmet_Juggler_T2` | Magician Hat (Male) | Magician Hat | HELMET_802_1 | 2411 | 1 |
| 1268 | `Avatar_helmet_Diver_T2` | Diving Mask | Diving Helmet | HELMET_16 | 2411 | 1 |
| 1275 | `Avatar_helmet_Magician_T2` | Wizard Hat | Wizard Hat | HELMET_802 | 2411 | 2 |
| 1284 | `Avatar_helmet_RomeM_T2` | Roman Helmet (Male) | Roman Helmet (M) | HELMET_601 | 2411 | 1 |
| 1289 | `Avatar_helmet_PlateM_T2` | Metal Helmet (Male) | Platemail Helmet (M) | HELMET_603 | 2411 | 1 |
| 1295 | `Avatar_helmet_Kai_violetM_T2` | Kai's Violet Hat (Male) | Kai Hat (Purple) | Avatar_cat_helmet_01 | 2411 | 1 |
| 1300 | `Avatar_helmet_Kai_brownM_T2` | Kai's Brown Hat (Male) | Kai Hat (Brown) | Avatar_cat_helmet_02 | 2411 | 1 |
| 1305 | `Avatar_helmet_SantaM_T2` | Antler Head band | Antlers Hairband | Avatar_deer_cornu_helmet | 2411 | 1 |
| 1307 | `Avatar_helmet_Santa1M_T2` | Christmas hat | Red Hat | Avatar_santa_helmet | 2411 | 1 |
| 1320 | `Avatar_helmet_GM_A_T2` | GM Helmet | GM Kai Hat | HELMET_gm_01 | 2411 | 1 |
| 1380 | `CASH_Avatar_helmet_FairyBlue_T2` | Blue Fairy Feather | Blue Fairy Feather | CASH_blueangel_hairband | 2411 | 2 |
| 1381 | `CASH_Avatar_helmet_FairyPink_T2` | Pink Fairy Feather | Pink Fairy Feather | CASH_redangel_hairband | 2411 | 2 |
| 1382 | `CASH_Avatar_helmet_FairyGreen_T2` | Green Fairy Feather | Green Fairy Feather | CASH_greenangel_hairband | 2411 | 2 |
| 1383 | `CASH_Avatar_helmet_Magicianband_T2` | Magician hair band | Wizard Headband | HELMET_804 | 2411 | 2 |
| 1384 | `CASH_Avatar_helmet_Bikehelmet_T2` | Motorcycle Helmet | Motorcycle Helmet | HELMET_28 | 2411 | 1 |
| 1385 | `CASH_Avatar_helmet_MagicHat001_T2` | Black magician hat | Black Magic Hat | Avatar_MagicHat001 | 2411 | 2 |
| 1386 | `CASH_Avatar_helmet_MagicHat002_T2` | Red magician hat | Red Magic Hat | Avatar_MagicHat002 | 2411 | 2 |
| 1387 | `CASH_Avatar_helmet_MagicHat003_T2` | Clown Hat | Clown Magic Hat | Avatar_MagicHat003 | 2411 | 2 |
| 1388 | `CASH_Avatar_helmet_MagicHat004_T2` | Dark Magician hat | Checkered Magic Hat | Avatar_MagicHat004 | 2411 | 2 |
| 1390 | `CASH_Avatar_helmet_FlowerHat001_T2` | Beach lovers white hat | White Beach Hat | Avatar_FlowerHat001 | 2411 | 1 |
| 1391 | `CASH_Avatar_helmet_FlowerHat003_T2` | Beach lovers red hat | Red Beach Hat | Avatar_FlowerHat003 | 2411 | 1 |
| 1392 | `CASH_Avatar_helmet_FlowerHat004_T2` | Beach lovers green hat | Green Beach Hat | Avatar_FlowerHat004 | 2411 | 1 |
| 1393 | `CASH_Avatar_helmet_FlowerHat005_T2` | Beach lovers yellow hat | Yellow Beaech Hat | Avatar_FlowerHat005 | 2411 | 1 |
| 1406 | `CASH_Avatar_helmet_Helloween_T2` | Pumpkin hat | Pumpkin Hat | HELMET_ph | 2411 | 1 |
| 1407 | `CASH_Avatar_helmet_Racinghelmet_T2` | Racing Helmet | Racing Helmet | HELMET_29 | 2411 | 1 |
| 1408 | `CASH_Avatar_helmet_Yellowballcap_T2` | Yellow baseball hat | Yellow Baseball Cap | HELMET_20 | 2411 | 1 |
| 1409 | `CASH_Avatar_helmet_Whiteballcap_T2` | White baseball hat | White Baseball Cap | HELMET_21 | 2411 | 1 |
| 1410 | `CASH_Avatar_helmet_Blueballcap_T2` | Blue baseball hat | Blue Baseball Cap | HELMET_22 | 2411 | 1 |
| 1411 | `CASH_Avatar_helmet_Greenballcap_T2` | Green baseball hat | Green Baseball Cap | HELMET_19 | 2411 | 1 |
| 1412 | `CASH_Avatar_helmet_Redballcap_T2` | Red baseball hat | Red Baseball Cap | HELMET_18 | 2411 | 1 |
| 1414 | `CASH_Avatar_helmet_Tutankhamun_T2` | Tutankhamun mask | Tutankhamen Headress | Avatar_Tutankhamun | 2411 | 3 |
| 1416 | `Avatar_helmet_RugbyR_T2` | Red Rugby Helmet | Football Helmet (Red) | HELMET_26 | 2411 | 1 |
| 1417 | `Avatar_helmet_RugbyW_T2` | White Rugby Helmet | Football Helmet (White) | HELMET_25 | 2411 | 1 |
| 1418 | `Avatar_helmet_Pilot_T2` | Pilot Helmet (Black) | Pilot Helmet (Black) | HELMET_02 | 2411 | 1 |
| 1419 | `Avatar_helmet_Firefighter_T2` | Firefighter helmet | Fire Fighter Helmet | HELMET_27 | 2411 | 1 |
| 1420 | `Avatar_helmet_Germanhelmet_T2` | Army helmet | Baron Helmet | HELMET_03 | 2411 | 1 |
| 1421 | `Avatar_helmet_Redballhelmet_T2` | Red Baseball Helmet | Red Baseball Helmet | HELMET_23 | 2411 | 1 |
| 1422 | `Avatar_helmet_Blueballhelmet_T2` | Blue Baseball Helmet | Blue Baseball Helmet | HELMET_24 | 2411 | 1 |
| 1423 | `Avatar_helmet_Inlinehelmet_T2` | Inline Helmet | Bike Helmet | HELMET_30 | 2411 | 1 |
| 1424 | `Avatar_helmet_RabbitEar_T2` | Rabbit ear Hairband | Bunny Headband | HELMET_12 | 2411 | 1 |
| 1425 | `Avatar_helmet_Cathairband_T2` | Cat ear Hairband | Neko Headband | HELMET_14 | 2411 | 1 |
| 1426 | `Avatar_helmet_Devilhairband_T2` | Devil Hairband | Devil Headband | HELMET_13 | 2411 | 1 |
| 1427 | `Avatar_helmet_Militaryberet_T2` | Black Baret | Black Beret | HELMET_07 | 2411 | 1 |
| 1428 | `Avatar_helmet_Blackfedora_T2` | Black Gentleman hat | Black Fedora | HELMET_08 | 2411 | 1 |
| 1429 | `Avatar_helmet_Woolenhat_T2` | Fur hat | Fluffy Hat | HELMET_17 | 2411 | 1 |
| 1430 | `Avatar_helmet_Graduationhat_T2` | Graduation cap | Graduation Cap | HELMET_11 | 2411 | 1 |
| 1431 | `Avatar_helmet_Kakihat_T2` | Khaki hat | Khaki Hat | HELMET_10 | 2411 | 1 |
| 1432 | `Avatar_helmet_Blackbandana_T2` | Black bandana | Black Bandana | HELMET_09 | 2411 | 1 |
| 1433 | `Avatar_helmet_BlackNuddle_T2` | Noodles head | Black Noodle Hair | Black_Nuddle_Helmet | 2411 | 1 |
| 1434 | `CASH_Avatar_helmet_Empty_T2` | Transparant Cap | Transparent Hat |  | 2411 | 2 |
| 1534 | `Avatar_helmet_RabbitEar_Star_T2` | Star rabbit ear | Star Bunny Ears | band_star | 2411 | 1 |
| 1535 | `Avatar_helmet_RabbitEar_Heart_T2` | Love rabbit ear | Heart Bunny Ears | band_heart | 2411 | 1 |
| 1536 | `Avatar_helmet_RabbitEar_Jewel_T2` | Jewel rabbit ear | Jeweled Bunny Ears | band_jewellery | 2411 | 1 |
| 1545 | `Avatar_helmet_Christmas_hairband_T2` | Antler Hairband | Thermal Antler | CASH_Christmas_hairband | 2411 | 2 |
| 1546 | `Avatar_helmet_ChristmasR_hairband_T2` | Rudolph Horn | Rudolph's Antlers | CASH_Christmas_hairband_01 | 2411 | 3 |
| 1547 | `Avatar_helmet_Angel_ring_T2` | Angel Ring | Cherub Ring | CASH_Angel_ring | 2411 | 2 |
| 1553 | `CASH_Avatar_helmet_Cowboy_red_T2` | Western Hat | Red Cowboy Hat | Cow_redhelmet | 2411 | 2 |
| 1554 | `CASH_Avatar_helmet_Cowboy_blue_T2` | Twilight Cowboy Hat | Twilight Western Hat | Cow_bluehelmet | 2411 | 2 |
| 1555 | `CASH_Avatar_helmet_Cowboy_mexi_T2` | Sombrero | Mexican Hat | Cow_mexihelmet | 2411 | 2 |
| 1556 | `CASH_Avatar_helmet_Cowboy_indi_T2` | Indians Hat | Indian Hat | Cow_indihelmet | 2411 | 2 |
| 1557 | `Avatar_helmet_Saint_Rome_T2` | War Soul Helmet | Antler Helmet of Judgement | CASH_Hyenja_romehelmet | 2411 | 2 |
| 1577 | `Avatar_helmet_band_T-ara01_T2` | T-ara Hairband | Diva Hairband | CASH_Avatar_band_T-ara_M | 2411 | 2 |
| 1671 | `Avatar_helmet_rudi_T2` | Ruffy hat | Rudy Hat | rudi_helmet | 2411 | 1 |
| 1675 | `Avatar_helmet_seirua_T2` | Seirua Helmet | Seirua Hat | seirua_helmet | 2411 | 1 |
| 1679 | `Avatar_helmet_Raiki_T2` | Rick Helmet | Raiki Hat | Raiki_helmet | 2411 | 1 |
| 1683 | `Avatar_helmet_Railing_T2` | Railing Hat | Rairing Hat | Railing_helmet | 2411 | 1 |

## Slot: Baju (top/body) (133 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 4 | `CASH_Avatar_top_FairyM` | Fairy Cloth | Fairy Overall | M_Fairy_up | 1412 | 2 |
| 11 | `CASH_Avatar_body_PirateM` | Pirate Cloth | Pirate Overall | CASH_Avatar_body_Pirate | 1412 | 2 |
| 16 | `CASH_Avatar_top_POfficerM` | Officer Top Uniform | Pirke General's Shirt | Uniform_up | 1412 | 2 |
| 22 | `CASH_Avatar_top_Halloween` | Elyos Cloth | Demon Top | CASH_Avatar_body_Halloween | 1412 | 2 |
| 28 | `CASH_Avatar_top_CowboyM` | Cowboy Cloth | Cowboy Shirt | BODY_23 | 1412 | 2 |
| 34 | `CASH_Avatar_body_Saint` | Sage Armor | Sage Armor | CASH_Avatar_body_Hyenja | 1412 | 2 |
| 40 | `CASH_Avatar_top_Maid` | Maid Cloth | Maid Top | CASH_Avatar_body_Maid | 1412 | 2 |
| 45 | `CASH_Avatar_top_Samurai` | Samurai Cloth | Samurai Armor | CASH_Avatar_body_Samurai | 1412 | 3 |
| 52 | `CASH_Avatar_top_PunkM` | Punk Shirt | Punker Top | M_Punk_up | 1412 | 2 |
| 58 | `CASH_Avatar_top_Christmas` | Santa Cloth | Santa Top | CASH_Avatar_body_Christmas | 1412 | 2 |
| 64 | `CASH_Avatar_top_ChristmasR` | Luxury Santa Cloth | Luxurious Santa Top | CASH_Avatar_body_Christmas_01 | 1412 | 2 |
| 71 | `CASH_Avatar_top_CloneTrainer` | Clone trainer suit | Clone Trainer Top | CASH_Avatar_body_CloneTrainer | 1412 | 2 |
| 77 | `CASH_Avatar_top_Martian` | Martian Costum Shirt | Martian Top | CASH_Avatar_body_Martian | 1412 | 2 |
| 83 | `CASH_Avatar_top_Shaman` | Shaman Tunic | Exorcist Top | CASH_Avatar_body_JP_Contest | 1412 | 3 |
| 91 | `CASH_Avatar_top_MummyM` | Mummy Tops | Mummy Top | BODY_28 | 1412 | 2 |
| 97 | `CASH_Avatar_top_MilitaryBandM` | Military Uniform Shirt | Marching Band Top | M_militaryband_up | 1412 | 2 |
| 103 | `CASH_Avatar_top_MilitaryM` | Military Jacket | Military Top | military_body | 1412 | 2 |
| 116 | `CASH_Avatar_body_Dog` | Dog Costume | Puppy Costume | BODY_Dog | 1412 | 2 |
| 121 | `CASH_Avatar_body_Crocodile` | Alligator Costume | Crocodile Costume | BODY_Crocodile | 1412 | 2 |
| 126 | `CASH_Avatar_body_Koala` | Koala Costume | Koala Costume | BODY_Koala | 1412 | 2 |
| 131 | `CASH_Avatar_body_panda` | Panda Costume | Panda Costume | BODY_panda | 1412 | 2 |
| 136 | `CASH_Avatar_body_Penguin` | Penguin Costume | Penguin Costume | BODY_penguin | 1412 | 2 |
| 141 | `CASH_Avatar_top_ExplorerM` | Explorer Shirt | Explorer Shirt | BODY_18 | 1412 | 2 |
| 146 | `CASH_Avatar_top_ExplorerW` | Explorer Shirt (Female) | Explorer Shirt (F) |  | 1412 | 1 |
| 152 | `CASH_Avatar_top_PajamaM` | Pajama Top (Male) | Pajama Top | Pajama_up | 1412 | 2 |
| 158 | `CASH_Avatar_top_ButlerM` | Butler's Top (Male) | Butler Outfit | M_Butler_up | 1412 | 2 |
| 163 | `CASH_Avatar_top_T-ara` | Tiara Cloth | Diva Top | CASH_Avatar_body_T-ara | 1412 | 2 |
| 170 | `CASH_Avatar_top_WarSchool` | Top Combat uniforms | Combat School Uniform Top | CASH_Avatar_body_Sailor | 1412 | 3 |
| 183 | `CASH_Avatar_top_WeddingM` | Wedding Tuxedo Jacket (Male) | Wedding Suit | M_Wedding_onepiece | 1412 | 2 |
| 189 | `CASH_Avatar_body_WeddingW` | Wedding Dress (Female) | Wedding Dress (F) |  | 1412 | 1 |
| 194 | `CASH_Avatar_top_SeraUniformM` | Sailor's Top (Male) | Sailor Top | Sailor_up | 1412 | 2 |
| 199 | `CASH_Avatar_top_SeraUniformW` | Sailor's Top (Female) | Sailor Top (F) |  | 1412 | 1 |
| 203 | `CASH_Avatar_top_school` | School Uniform Tops | School Uniform Top | CASH_Avatar_body_school | 1412 | 1 |
| 212 | `Avatar_body_kuruMW` | Kuroneko costume | Kuroneko One-piece | Avatar_body_kuru | 1412 | 1 |
| 220 | `CASH_Avatar_body_bonnyPW` | Pink Bunny costume (Female) | Pink Bunny Outfit (F) |  | 1412 |  |
| 225 | `CASH_Avatar_body_bonnyBW` | Black Bunny costume (Female) | Black Bunny Outfit (F) |  | 1412 |  |
| 235 | `CASH_Avatar_top_NinjabodyM` | Ninjas Suit Top (Male) | Ninja Top (M) | BODY_702 | 1412 | 2 |
| 242 | `CASH_Avatar_top_Templars` | Beater Top | Templar Knights' Top | CASH_Avatar_body_SAO | 1412 | 2 |
| 248 | `Avatar_top_beginner` | Beginner's Top | Beginner's Top | BODY_38 | 1412 | 1 |
| 255 | `Avatar_top_CasualM` | Casual Top | Casual Top | Casual_up | 1412 | 1 |
| 259 | `Avatar_top_CasualW` | Casual Top | Casual Top | Casual_up | 1412 | 1 |
| 264 | `Avatar_top_JugglerM` | Magician Cloak (Male) | Magician Top (M) | BODY_802 | 1412 | 1 |
| 269 | `Avatar_top_DiverM` | Diving Suit (Male) | Diving Suit Top | BODY_22 | 1412 | 1 |
| 271 | `Avatar_top_DiverW` | Diving Suit (Female) | Diving Suit Top (F) |  | 1412 |  |
| 276 | `Avatar_top_MagicianM` | Wizard Cloak (Male) | Wizard Top | BODY_803 | 1412 | 2 |
| 285 | `Avatar_top_RomeM` | Roman top armor (Male) | Roman Top (M) | BODY_601 | 1412 | 1 |
| 290 | `Avatar_top_PlateM` | Metal Armor Top (Male) | Platemail Top (M) | BODY_603 | 1412 | 1 |
| 296 | `Avatar_body_Kai_violetM` | Kai's Violet Clothes (Male) | Purple Kai Top | Avatar_cat_body_01 | 1412 | 1 |
| 301 | `Avatar_body_Kai_brownM` | Kai's Brown Clothes (Male) | Brown Kai Top | Avatar_cat_body_02 | 1412 | 1 |
| 308 | `Avatar_body_SantaM` | Santa Costume | Red Underclothes | Avatar_santa_body | 1412 | 1 |
| 321 | `Avatar_top_GM_A` | GM Suit | GM Kai Top | BODY_gm_01 | 1412 | 1 |
| 479 | `Avatar_top_Navytshirt` | Navy Blue Vest | Navy Beach T-Shirt | BODY_05 | 1412 | 1 |
| 480 | `Avatar_top_Kakitshirt` | Sexy Khaki Vest | Khaki Military T-Shirt | BODY_06 | 1412 | 1 |
| 481 | `Avatar_top_Stripetshirt` | Blue Stripe T-shirt | Blue Striped T-Shirt | BODY_11 | 1412 | 1 |
| 482 | `Avatar_top_Spandextshirt` | Khaki T-Shirt | Khaki T-Shirt | BODY_12 | 1412 | 1 |
| 483 | `Avatar_top_Chinatshirt` | Kung fu costume | Kung Fu Dress | White_Top | 1412 | 1 |
| 484 | `Avatar_top_Basistshirt` | Sporty T-Shirt | Dirty T-Shirt | BODY_13 | 1412 | 1 |
| 486 | `Avatar_top_PolatshirtW` | Turtleneck T-Shirt (Female) | Pola Sleeveless Shirt (F) |  | 1412 | 1 |
| 487 | `Avatar_top_BlueshirtW` | Blue Denim Shirt (Female) | Blue Y-shirt (F) |  | 1412 | 1 |
| 488 | `Avatar_top_JacketW` | Jacket (Female) | Jacket (F) |  | 1412 | 1 |
| 489 | `Avatar_top_RedjacketW` | Red Jacket (Female) | Red Jacket (F) |  | 1412 | 1 |
| 490 | `Avatar_top_BlackjacketW` | Black Jacket (Female) | Black Jacket (F) |  | 1412 | 1 |
| 672 | `Avatar_body_rudi` | Morriah top | Rudy Top | rudi_body | 1412 | 1 |
| 676 | `Avatar_body_seirua` | Seirua Cloth | Seirua Top | seirua_body | 1412 | 1 |
| 680 | `Avatar_body_Raiki` | Rick Suit | Raiki Top | Raiki_body | 1412 | 1 |
| 684 | `Avatar_body_Railing` | Railing Cloth | Rairing Top | Railing_body | 1412 | 1 |
| 835 | `Cash_test_bd` |  |  | BODY_19 | 1412 |  |
| 1004 | `CASH_Avatar_top_FairyM_T2` | Fairy Cloth | Fairy Overall | M_Fairy_up | 2412 | 2 |
| 1011 | `CASH_Avatar_body_PirateM_T2` | Pirate Cloth | Pirate Overall | CASH_Avatar_body_Pirate | 2412 | 2 |
| 1016 | `CASH_Avatar_top_POfficerM_T2` | Officer Top Uniform | Pirke General's Shirt | Uniform_up | 2412 | 2 |
| 1022 | `CASH_Avatar_top_Halloween_T2` | Asmodian Cloth | Demon Top | CASH_Avatar_body_Halloween | 2412 | 2 |
| 1028 | `CASH_Avatar_top_CowboyM_T2` | Cowboy Cloth | Cowboy Shirt | BODY_23 | 2412 | 2 |
| 1034 | `CASH_Avatar_body_Saint_T2` | Sage Armor | Sage Armor | CASH_Avatar_body_Hyenja | 2412 | 2 |
| 1040 | `CASH_Avatar_top_Maid_T2` | Maid Cloth | Maid Top | CASH_Avatar_body_Maid | 2412 | 2 |
| 1045 | `CASH_Avatar_top_Samurai_T2` | Samurai Cloth | Samurai Armor | CASH_Avatar_body_Samurai | 2412 | 3 |
| 1052 | `CASH_Avatar_top_PunkM_T2` | Punk Shirt | Punker Top | M_Punk_up | 2412 | 2 |
| 1058 | `CASH_Avatar_top_Christmas_T2` | Santa Cloth | Santa Top | CASH_Avatar_body_Christmas | 2412 | 2 |
| 1064 | `CASH_Avatar_top_ChristmasR_T2` | Luxury Santa Cloth | Luxurious Santa Top | CASH_Avatar_body_Christmas_01 | 2412 | 2 |
| 1071 | `CASH_Avatar_top_CloneTrainer_T2` | Clone trainer suit | Clone Trainer Top | CASH_Avatar_body_CloneTrainer | 2412 | 2 |
| 1077 | `CASH_Avatar_top_Martian_T2` | Martian Costum Shirt | Martian Top | CASH_Avatar_body_Martian | 2412 | 2 |
| 1083 | `CASH_Avatar_top_Shaman_T2` | Shaman Tunic | Exorcist Top | CASH_Avatar_body_JP_Contest | 2412 | 2 |
| 1091 | `CASH_Avatar_top_MummyM_T2` | Mummy Tops | Mummy Top | BODY_28 | 2412 | 2 |
| 1097 | `CASH_Avatar_top_MilitaryBandM_T2` | Military Uniform Shirt | Marching Band Top | M_militaryband_up | 2412 | 2 |
| 1103 | `CASH_Avatar_top_MilitaryM_T2` | Military Jacket | Military Top | military_body | 2412 | 2 |
| 1116 | `CASH_Avatar_body_Dog_T2` | Dog Costume | Puppy Costume | BODY_Dog | 2412 | 2 |
| 1121 | `CASH_Avatar_body_Crocodile_T2` | Alligator Costume | Crocodile Costume | BODY_Crocodile | 2412 | 2 |
| 1126 | `CASH_Avatar_body_Koala_T2` | Koala Costume | Koala Costume | BODY_Koala | 2412 | 2 |
| 1131 | `CASH_Avatar_body_panda_T2` | Panda Costume | Panda Costume | BODY_panda | 2412 | 2 |
| 1136 | `CASH_Avatar_body_Penguin_T2` | Penguin Costume | Penguin Costume | BODY_penguin | 2412 | 2 |
| 1141 | `CASH_Avatar_top_ExplorerM_T2` | Explorer Shirt | Explorer Shirt | BODY_18 | 2412 | 2 |
| 1146 | `CASH_Avatar_top_ExplorerW_T2` | Explorer Shirt (Female) | Explorer Shirt (F) |  | 2412 | 1 |
| 1152 | `CASH_Avatar_top_PajamaM_T2` | Pajama Top | Pajama Top | Pajama_up | 2412 | 2 |
| 1158 | `CASH_Avatar_top_ButlerM_T2` | Butler's Top (Male) | Butler Outfit | M_Butler_up | 2412 | 2 |
| 1163 | `CASH_Avatar_top_T-ara_T2` | T-ara Cloth | Diva Top | CASH_Avatar_body_T-ara | 2412 | 2 |
| 1170 | `CASH_Avatar_top_WarSchool_T2` | Top Combat uniforms | Combat School Uniform Top | CASH_Avatar_body_Sailor | 2412 | 3 |
| 1183 | `CASH_Avatar_top_WeddingM_T2` | Wedding Tuxedo Jacket (Male) | Wedding Suit | M_Wedding_onepiece | 2412 | 2 |
| 1189 | `CASH_Avatar_body_WeddingW_T2` | Wedding Dress (Female) | Wedding Dress (F) |  | 2412 | 1 |
| 1194 | `CASH_Avatar_top_SeraUniformM_T2` | Sailor's Top (Male) | Sailor Top | Sailor_up | 2412 | 2 |
| 1199 | `CASH_Avatar_top_SeraUniformW_T2` | Sailor's Top (Female) | Sailor Top (F) |  | 2412 | 1 |
| 1203 | `CASH_Avatar_top_school_T2` | School Uniform Tops | School Uniform Top | CASH_Avatar_body_school | 2412 | 1 |
| 1212 | `Avatar_body_kuruMW_T2` | Kuroneko costume | Kuroneko One-piece | Avatar_body_kuru | 2412 | 1 |
| 1220 | `CASH_Avatar_body_bonnyPW_T2` | Pink Bunny costume (Female) | Pink Bunny Outfit (F) |  | 2412 |  |
| 1225 | `CASH_Avatar_body_bonnyBW_T2` | Black Bunny costume (Female) | Black Bunny Outfit (F) |  | 2412 |  |
| 1235 | `CASH_Avatar_top_NinjabodyM_T2` | Ninjas Suit Top (Male) | Ninja Top (M) | BODY_702 | 2412 | 2 |
| 1242 | `CASH_Avatar_top_Templars_T2` | Beater Top | Templar Knights' Top | CASH_Avatar_body_SAO | 2412 | 2 |
| 1248 | `Avatar_top_beginner_T2` | Beginner's Top | Beginner's Top | BODY_38 | 2412 | 1 |
| 1255 | `Avatar_top_CasualM_T2` | Casual Top | Casual Top | Casual_up | 2412 | 1 |
| 1259 | `Avatar_top_CasualW_T2` | Casual Top | Casual Top | Casual_up | 2412 | 1 |
| 1264 | `Avatar_top_JugglerM_T2` | Magician Cloak (Male) | Magician Top (M) | BODY_802 | 2412 | 1 |
| 1269 | `Avatar_top_DiverM_T2` | Diving Suit (Male) | Diving Suit Top | BODY_22 | 2412 | 1 |
| 1271 | `Avatar_top_DiverW_T2` | Diving Suit (Female) | Diving Suit Top (F) |  | 2412 |  |
| 1276 | `Avatar_top_MagicianM_T2` | Wizard Cloak (Male) | Wizard Top | BODY_803 | 2412 | 2 |
| 1285 | `Avatar_top_RomeM_T2` | Roman top armor (Male) | Roman Top (M) | BODY_601 | 2412 | 1 |
| 1290 | `Avatar_top_PlateM_T2` | Metal Armor Top (Male) | Platemail Top (M) | BODY_603 | 2412 | 1 |
| 1296 | `Avatar_body_Kai_violetM_T2` | Kai's Violet Clothes (Male) | Kai Top (Purple) | Avatar_cat_body_01 | 2412 | 1 |
| 1301 | `Avatar_body_Kai_brownM_T2` | Kai's Brown Clothes (Male) | Kai Top (Brown) | Avatar_cat_body_02 | 2412 | 1 |
| 1308 | `Avatar_body_SantaM_T2` | Santa Costume | Red Underwear | Avatar_santa_body | 2412 | 1 |
| 1321 | `Avatar_top_GM_A_T2` | GM Suit | GM Kai Top | BODY_gm_01 | 2412 | 1 |
| 1479 | `Avatar_top_Navytshirt_T2` | Navy Blue Vest | Navy Beach T-Shirt | BODY_05 | 2412 | 1 |
| 1480 | `Avatar_top_Kakitshirt_T2` | Sexy Khaki Vest | Khaki Military T-Shirt | BODY_06 | 2412 | 1 |
| 1481 | `Avatar_top_Stripetshirt_T2` | Blue Stripe T-shirt | Blue Striped T-Shirt | BODY_11 | 2412 | 1 |
| 1482 | `Avatar_top_Spandextshirt_T2` | Khaki T-Shirt | Khaki T-Shirt | BODY_12 | 2412 | 1 |
| 1483 | `Avatar_top_Chinatshirt_T2` | Kung fu costume | Kung Fu Dress | White_Top | 2412 | 1 |
| 1484 | `Avatar_top_Basistshirt_T2` | Sporty T-Shirt | Dirty Shirt | BODY_13 | 2412 | 1 |
| 1486 | `Avatar_top_PolatshirtW_T2` | Turtleneck T-Shirt (Female) | Pola Sleeveless Shirt (F) |  | 2412 | 1 |
| 1487 | `Avatar_top_BlueshirtW_T2` | Blue Denim Shirt (Female) | Blue Y-shirt (F) |  | 2412 | 1 |
| 1488 | `Avatar_top_JacketW_T2` | Jacket (Female) | Jacket (F) |  | 2412 | 1 |
| 1489 | `Avatar_top_RedjacketW_T2` | Red Jacket (Female) | Red Jacket (F) |  | 2412 | 1 |
| 1490 | `Avatar_top_BlackjacketW_T2` | Black Jacket (Female) | Black Jacket (F) |  | 2412 | 1 |
| 1672 | `Avatar_body_rudi_T2` | Ruffy top | Rudy Top | rudi_body | 2412 | 1 |
| 1676 | `Avatar_body_seirua_T2` | Seirua Cloth | Seirua Top | seirua_body | 2412 | 1 |
| 1680 | `Avatar_body_Raiki_T2` | Rick Suit | Raiki Top | Raiki_body | 2412 | 1 |
| 1684 | `Avatar_body_Railing_T2` | Railing Cloth | Rairing Top | Railing_body | 2412 | 1 |

## Slot: Celana (pant/dn) (73 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 17 | `CASH_Avatar_pant_POfficerM` | Officer Pants | Pirke General's Pants | Uniform_dn | 1413 | 2 |
| 23 | `CASH_Avatar_pant_Halloween` | Elyos Pants | Demon Bottom | CASH_Avatar_dn_Halloween | 1413 | 2 |
| 29 | `CASH_Avatar_pant_CowboyM` | Cowboy Pants | Cowboy Pants | PANTS_15 | 1413 | 2 |
| 35 | `CASH_Avatar_dn_Saint` | Sage Leg Armor | Sage Chausses | CASH_Avatar_dn_Hyenja | 1413 | 2 |
| 41 | `CASH_Avatar_pant_Maid` | Maid Skirt | Maid Bottom | CASH_Avatar_dn_Maid | 1413 | 2 |
| 53 | `CASH_Avatar_pant_PunkM` | Punk Pants | Punker Bottom | M_Punk_dn | 1413 | 2 |
| 59 | `CASH_Avatar_pant_Christmas` | Santa Pants | Santa Bottom | CASH_Avatar_dn_Christmas | 1413 | 2 |
| 65 | `CASH_Avatar_pant_ChristmasR` | Luxury Santa Pants | Luxurious Santa Bottom | CASH_Avatar_dn_Christmas_01 | 1413 | 2 |
| 72 | `CASH_Avatar_pant_CloneTrainer` | Clone trainer pants | Clone Trainer Bottom | CASH_Avatar_pants_CloneTrainer | 1413 | 2 |
| 78 | `CASH_Avatar_pant_Martian` | Martian Costum Pants | Martian Bottom | CASH_Avatar_pants_Martian | 1413 | 2 |
| 84 | `CASH_Avatar_pant_Shaman` | Shaman pants | Exorcist Bottom | CASH_Avatar_pants_JP_Contest | 1413 | 3 |
| 92 | `CASH_Avatar_pant_MummyM` | Mummy Pants | Mummy Bottom | PANTS_20 | 1413 | 2 |
| 98 | `CASH_Avatar_pant_MilitaryBandM` | Military Uniform Pants | Marching Band Bottom | M_militaryband_dn | 1413 | 2 |
| 104 | `CASH_Avatar_pant_MilitaryM` | Military Pants | Military Bottom | Military_pants | 1413 | 2 |
| 142 | `CASH_Avatar_pant_ExplorerM` | Explorer Pants | Explorer Pants | PANTS_03 | 1413 | 2 |
| 147 | `CASH_Avatar_pant_ExplorerW` | Explorer Pants (Female) | Explorer Skirt (F) |  | 1413 | 1 |
| 153 | `CASH_Avatar_pant_PajamaM` | Pajama Bottom (Male) | Pajama Bottoms | Pajama_dn | 1413 | 2 |
| 164 | `CASH_Avatar_pant_T-ara` | Tiara Pants | Diva Bottom | CASH_Avatar_pants_T-ara | 1413 | 2 |
| 171 | `CASH_Avatar_pant_WarSchool` | Under Combat uniforms | Combat School Uniform Bottom | CASH_Avatar_pants_Sailor | 1413 | 3 |
| 184 | `CASH_Avatar_pant_WeddingM` | Wedding Tuxedo Pants (Male) | Wedding Pants | M_Wedding_dn | 1413 | 2 |
| 195 | `CASH_Avatar_pant_SeraUniformM` | Sailor's Bottom (Male) | Sailor Bottom | Sailor_dn | 1413 | 2 |
| 200 | `CASH_Avatar_pant_SeraUniformW` | Sailor's Bottom (Female) | Sailor Bottom (F) |  | 1413 | 1 |
| 204 | `CASH_Avatar_pant_school` | School Uniform Bottom | School Uniform Bottom | CASH_Avatar_dn_school | 1413 | 1 |
| 230 | `CASH_Avatar_pant_HunterGM` | Robin Hood Feather Pants (Male) | Robin Hood Leather Pants (M) | PANTS_701 | 1413 |  |
| 236 | `CASH_Avatar_pant_NinjapantsM` | Ninjas Suit Bottom (Male) | Ninja Pants (M) | PANTS_702 | 1413 | 2 |
| 243 | `CASH_Avatar_pant_Templars` | Beater Pants | Templar Knights' Bottom | CASH_Avatar_pants_SAO | 1413 | 2 |
| 249 | `Avatar_pant_beginner` | Beginner's Pants | Beginner's Bottom | PANTS_38 | 1413 | 1 |
| 256 | `Avatar_pant_CasualM` | Casual Bottom | Casual Bottom | Casual_dn | 1413 | 1 |
| 260 | `Avatar_pant_CasualW` | Casual Bottom | Casual Bottom | Casual_dn | 1413 | 1 |
| 265 | `Avatar_pant_JugglerM` | Magician Bottom (Male) | Magician Bottom (M) | PANTS_802 | 1413 | 1 |
| 270 | `Avatar_pant_DiverM` | Diving Pants (Male) | Diving Suit Bottom | PANTS_14 | 1413 | 1 |
| 272 | `Avatar_pant_DiverW` | Diving Pants (Female) | Diving Suit Bottom (F) |  | 1413 | 1 |
| 277 | `Avatar_pant_MagicianM` | Wizard Pants (Male) | Wizard Bottom | PANTS_803 | 1413 | 2 |
| 286 | `Avatar_pant_RomeM` | Roman bottom armor (Male) | Roman Bottom (M) | PANTS_601 | 1413 | 1 |
| 291 | `Avatar_pant_PlateM` | Metal Armor Bottom (Male) | Platemail Bottom (M) | PANTS_603 | 1413 | 1 |
| 322 | `Avatar_pant_GM_A` | GM Pants | GM Kai Bottom | PANTS_gm_01 | 1413 | 1 |
| 836 | `Cash_test_pa` |  |  | PANTS_11 | 1413 |  |
| 1017 | `CASH_Avatar_pant_POfficerM_T2` | Officer Pants | Pirke General's Pants | Uniform_dn | 2413 | 2 |
| 1023 | `CASH_Avatar_pant_Halloween_T2` | Asmodian Pants | Demon Bottom | CASH_Avatar_dn_Halloween | 2413 | 2 |
| 1029 | `CASH_Avatar_pant_CowboyM_T2` | Cowboy Pants | Cowboy Pants | PANTS_15 | 2413 | 2 |
| 1035 | `CASH_Avatar_dn_Saint_T2` | Sage Leg Armor | Sage Chausses | CASH_Avatar_dn_Hyenja | 2413 | 2 |
| 1041 | `CASH_Avatar_pant_Maid_T2` | Maid Skirt | Maid Bottom | CASH_Avatar_dn_Maid | 2413 | 2 |
| 1053 | `CASH_Avatar_pant_PunkM_T2` | Punk Pants | Punker Bottom | M_Punk_dn | 2413 | 2 |
| 1059 | `CASH_Avatar_pant_Christmas_T2` | Santa Pants | Santa Bottom | CASH_Avatar_dn_Christmas | 2413 | 2 |
| 1065 | `CASH_Avatar_pant_ChristmasR_T2` | Luxury Santa Pants | Luxurious Santa Bottom | CASH_Avatar_dn_Christmas_01 | 2413 | 2 |
| 1072 | `CASH_Avatar_pant_CloneTrainer_T2` | Clone trainer pants | Clone Trainer Bottom | CASH_Avatar_pants_CloneTrainer | 2413 | 2 |
| 1078 | `CASH_Avatar_pant_Martian_T2` | Martian Costum Pants | Martian Bottom | CASH_Avatar_pants_Martian | 2413 | 2 |
| 1084 | `CASH_Avatar_pant_Shaman_T2` | Shaman pants | Exorcist Bottom | CASH_Avatar_pants_JP_Contest | 2413 | 2 |
| 1092 | `CASH_Avatar_pant_MummyM_T2` | Mummy Pants | Mummy Bottom | PANTS_20 | 2413 | 2 |
| 1098 | `CASH_Avatar_pant_MilitaryBandM_T2` | Military Uniform Pants | Marching Band Bottom | M_militaryband_dn | 2413 | 2 |
| 1104 | `CASH_Avatar_pant_MilitaryM_T2` | Military Pants | Military Bottom | Military_pants | 2413 | 2 |
| 1142 | `CASH_Avatar_pant_ExplorerM_T2` | Explorer Pants | Explorer Pants | PANTS_03 | 2413 | 2 |
| 1147 | `CASH_Avatar_pant_ExplorerW_T2` | Explorer Pants (Female) | Explorer Skirt (F) |  | 2413 | 1 |
| 1153 | `CASH_Avatar_pant_PajamaM_T2` | Pajama Bottom | Pajama Bottoms | Pajama_dn | 2413 | 2 |
| 1164 | `CASH_Avatar_pant_T-ara_T2` | T-ara Pants | Diva Bottom | CASH_Avatar_pants_T-ara | 2413 | 2 |
| 1171 | `CASH_Avatar_pant_WarSchool_T2` | Under Combat uniforms | Combat School Uniform Bottom | CASH_Avatar_pants_Sailor | 2413 | 3 |
| 1184 | `CASH_Avatar_pant_WeddingM_T2` | Wedding Tuxedo Pants (Male) | Wedding Pants | M_Wedding_dn | 2413 | 2 |
| 1195 | `CASH_Avatar_pant_SeraUniformM_T2` | Sailor's Bottom (Male) | Sailor Bottom | Sailor_dn | 2413 | 2 |
| 1200 | `CASH_Avatar_pant_SeraUniformW_T2` | Sailor's Bottom (Female) | Sailor Bottom (F) |  | 2413 | 1 |
| 1204 | `CASH_Avatar_pant_school_T2` | School Uniform Bottom | School Uniform Bottom | CASH_Avatar_dn_school | 2413 | 1 |
| 1230 | `CASH_Avatar_pant_HunterGM_T2` | Robin Hood Feather Pants (Male) | Robin Hood Leather Pants (M) | PANTS_701 | 2413 |  |
| 1236 | `CASH_Avatar_pant_NinjapantsM_T2` | Ninjas Suit Bottom (Male) | Ninja Pants (M) | PANTS_702 | 2413 | 2 |
| 1243 | `CASH_Avatar_pant_Templars_T2` | Beater Pants | Templar Knights' Bottom | CASH_Avatar_pants_SAO | 2413 | 2 |
| 1249 | `Avatar_pant_beginner_T2` | Beginner's Pants | Beginner's Bottom | PANTS_38 | 2413 | 1 |
| 1256 | `Avatar_pant_CasualM_T2` | Casual Bottom | Casual Bottom | Casual_dn | 2413 | 1 |
| 1260 | `Avatar_pant_CasualW_T2` | Casual Bottom | Casual Bottom | Casual_dn | 2413 | 1 |
| 1265 | `Avatar_pant_JugglerM_T2` | Magician Bottom (Male) | Magician Bottom (M) | PANTS_802 | 2413 | 1 |
| 1270 | `Avatar_pant_DiverM_T2` | Diving Pants (Male) | Diving Suit Bottom | PANTS_14 | 2413 | 1 |
| 1272 | `Avatar_pant_DiverW_T2` | Diving Pants (Female) | Diving Suit Bottom (F) |  | 2413 | 1 |
| 1277 | `Avatar_pant_MagicianM_T2` | Wizard Pants (Male) | Wizard Bottom | PANTS_803 | 2413 | 2 |
| 1286 | `Avatar_pant_RomeM_T2` | Roman bottom armor (Male) | Roman Bottom (M) | PANTS_601 | 2413 | 1 |
| 1291 | `Avatar_pant_PlateM_T2` | Metal Armor Bottom (Male) | Platemail Bottom (M) | PANTS_603 | 2413 | 1 |
| 1322 | `Avatar_pant_GM_A_T2` | GM Pants | GM Kai Bottom | PANTS_gm_01 | 2413 | 1 |

## Slot: Sarung tangan (hand) (95 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 5 | `CASH_Avatar_hand_FairyM` | Fairy Gloves | Fairy Gloves | M_Fairy_hand | 1414 | 2 |
| 12 | `CASH_Avatar_hand_PirateM` | Pirate Glove | Pirate Gloves | CASH_Avatar_hand_PirateM | 1414 | 2 |
| 18 | `CASH_Avatar_hand_POfficerM` | Officer Gloves | Pirke General's Gloves | Uniform_hand | 1414 | 2 |
| 24 | `CASH_Avatar_hand_Halloween` | Elyos Gloves | Demon Battle Gloves | CASH_Avatar_hand_HalloweenM | 1414 | 2 |
| 30 | `CASH_Avatar_hand_CowboyM` | Cowboy Gloves | Cowboy Gloves | HAND_07 | 1414 | 2 |
| 36 | `CASH_Avatar_hand_Saint` | Sage Gauntlet | Sage Gauntlets | CASH_Avatar_hand_Hyenja | 1414 | 2 |
| 42 | `CASH_Avatar_hand_Maid` | Maid Gloves | Maid Gloves | CASH_Avatar_hand_Maid_M | 1414 | 2 |
| 46 | `CASH_Avatar_hand_Samurai` | Samurai Gloves | Samurai Wrist Pads | CASH_Avatar_hand_SamuraiM | 1414 | 3 |
| 54 | `CASH_Avatar_hand_PunkM` | Punk Gloves | Punker Gloves | M_Punk_hand | 1414 | 2 |
| 60 | `CASH_Avatar_hand_Christmas` | Santa Gloves | Santa Mittens | M_Christmas_hand | 1414 | 2 |
| 66 | `CASH_Avatar_hand_ChristmasR` | Luxury Santa Gloves | Luxurious Santa Mittens | M_Christmas_hand_c | 1414 | 2 |
| 73 | `CASH_Avatar_hand_CloneTrainer` | Clone trainer gloves | Clone Trainer Gloves | CASH_Avatar_hand_CloneTrainer_M | 1414 | 2 |
| 79 | `CASH_Avatar_hand_Martian` | Martian Costum Gloves | Martian Gloves | CASH_Avatar_hand_Martian_M | 1414 | 2 |
| 85 | `CASH_Avatar_hand_Shaman` | Shaman Gloves | Exorcist Gloves | CASH_Avatar_hand_JP_Contest_M | 1414 | 3 |
| 93 | `CASH_Avatar_hand_MummyM` | Mummy Gloves | Mummy Gloves | HAND_10 | 1414 | 2 |
| 99 | `CASH_Avatar_hand_MilitaryBandM` | Military Uniform Gloves | Marching Band Gloves | W_militaryband_hands | 1414 | 2 |
| 105 | `CASH_Avatar_hand_MilitaryM` | Military Gloves | Military Gloves | Military_hand | 1414 | 2 |
| 117 | `CASH_Avatar_hand_Dog` | Dog Gloves | Puppy Gloves | HAND_Dog | 1414 | 2 |
| 122 | `CASH_Avatar_hand_Crocodile` | Alligator Gloves | Crocodile Gloves | HAND_Crocodile | 1414 | 2 |
| 127 | `CASH_Avatar_hand_Koala` | Koala Gloves | Koala Gloves | HAND_Koala | 1414 | 2 |
| 132 | `CASH_Avatar_hand_panda` | Panda Gloves | Panda Gloves | HAND_panda | 1414 | 2 |
| 137 | `CASH_Avatar_hand_Penguin` | Penguin Gloves | Penguin Gloves | HAND_penguin | 1414 | 2 |
| 143 | `CASH_Avatar_hand_ExplorerM` | Explorer Gloves | Explorer Gloves | HAND_03 | 1414 | 2 |
| 148 | `CASH_Avatar_hand_ExplorerW` | Explorer Gloves (Female) | Explorer Gloves (F) |  | 1414 | 1 |
| 154 | `CASH_Avatar_hand_PajamaM` | Pajama Gloves (Male) | Pajama Gloves | M_Pajama_hand | 1414 | 2 |
| 159 | `CASH_Avatar_hand_ButlerM` | Butler's Gloves (Male) | Butler Gloves | M_Butler_hand | 1414 | 2 |
| 165 | `CASH_Avatar_hand_T-ara` | Tiara Gloves | Diva Gloves | CASH_Avatar_hand_T-ara_M | 1414 | 2 |
| 172 | `CASH_Avatar_hand_WarSchool` | Combat uniforms gloves | Combat School Uniform Gloves | CASH_Avatar_hand_Sailor_M | 1414 | 3 |
| 185 | `CASH_Avatar_hand_WeddingM` | Wedding Gloves (Male) | Wedding Gloves | M_Wedding_hand | 1414 | 2 |
| 190 | `CASH_Avatar_hand_WeddingW` | Wedding Gloves (Female) | Wedding Gloves (F) |  | 1414 | 1 |
| 213 | `Avatar_hand_kuruMW` | Kuroneko Gloves | Kuroneko Gloves | Avatar_hand_kuru | 1414 | 1 |
| 221 | `CASH_Avatar_hand_bonnyPW` | Pink Bunny Gloves (Female) | Pink Bunny Gloves (F) |  | 1414 |  |
| 226 | `CASH_Avatar_hand_bonnyBW` | Black Bunny Gloves (Female) | Black Bunny Gloves (F) |  | 1414 |  |
| 231 | `CASH_Avatar_hand_HunterGM` | Robin Hood Leather Gloves (Male) | Robin Hood Leather Gloves (M) | HAND_701 | 1414 |  |
| 237 | `CASH_Avatar_hand_NinjahandM` | Ninja Gloves (Male) | Ninja Gloves (M) | HAND_702 | 1414 | 2 |
| 244 | `CASH_Avatar_hand_Templars` | Beater Gloves | Templar Knights' Gloves | CASH_Avatar_hand_SAO_M | 1414 | 2 |
| 250 | `Avatar_hand_beginner` | Beginner's Gloves | Beginner's Gloves | HAND_38 | 1414 | 1 |
| 278 | `Avatar_hand_MagicianM` | Wizard Gloves (Male) | Wizard Gloves | HAND_803 | 1414 | 2 |
| 292 | `Avatar_hand_PlateM` | Metal Gauntlet (Male) | Platemail Gauntlet (M) | HAND_601 | 1414 | 1 |
| 297 | `Avatar_hand_Kai_violetM` | Kai's Violet Gloves (Male) | Purple Kai Gloves | Avatar_cat_hand_01 | 1414 | 1 |
| 302 | `Avatar_hand_Kai_brownM` | Kai's Brown Gloves (Male) | Brown Kai Gloves | Avatar_cat_hand_02 | 1414 | 1 |
| 309 | `Avatar_hand_SantaM` | Red Gloves | Red Gloves | Avatar_santa_hand | 1414 | 1 |
| 323 | `Avatar_hand_GM_A` | GM Glove | GM Kai Gloves | HAND_gm_01_A | 1414 | 1 |
| 673 | `Avatar_hand_rudi` | Morriah Gloves | Rudy Gloves | rudi_hand | 1414 | 1 |
| 677 | `Avatar_hand_seirua` | Seirua Gloves | Seirua Gloves | seirua_hand | 1414 | 1 |
| 681 | `Avatar_hand_Raiki` | Rick Gloves | Raiki Gloves | Raiki_hand | 1414 | 1 |
| 685 | `Avatar_hand_Railing` | Railing Gloves | Rairing Gloves | Railing_hand | 1414 | 1 |
| 837 | `Cash_test_ha` |  |  | HAND_panda | 1414 |  |
| 1005 | `CASH_Avatar_hand_FairyM_T2` | Fairy Gloves | Fairy Gloves | M_Fairy_hand | 2414 | 2 |
| 1012 | `CASH_Avatar_hand_PirateM_T2` | Pirate Glove | Pirate Gloves | CASH_Avatar_hand_PirateM | 2414 | 2 |
| 1018 | `CASH_Avatar_hand_POfficerM_T2` | Officer Gloves | Pirke General's Gloves | Uniform_hand | 2414 | 2 |
| 1024 | `CASH_Avatar_hand_Halloween_T2` | Asmodian Gloves | Demon Battle Gloves | CASH_Avatar_hand_HalloweenM | 2414 | 2 |
| 1030 | `CASH_Avatar_hand_CowboyM_T2` | Cowboy Gloves | Cowboy Gloves | HAND_07 | 2414 | 2 |
| 1036 | `CASH_Avatar_hand_Saint_T2` | Sage Gauntlet | Sage Gauntlets | CASH_Avatar_hand_Hyenja | 2414 | 2 |
| 1042 | `CASH_Avatar_hand_Maid_T2` | Maid Gloves | Maid Gloves | CASH_Avatar_hand_Maid_M | 2414 | 2 |
| 1046 | `CASH_Avatar_hand_Samurai_T2` | Samurai Gloves | Samurai Wrist Pads | CASH_Avatar_hand_SamuraiM | 2414 | 3 |
| 1054 | `CASH_Avatar_hand_PunkM_T2` | Punk Gloves | Punker Gloves | M_Punk_hand | 2414 | 2 |
| 1060 | `CASH_Avatar_hand_Christmas_T2` | Santa Gloves | Santa Mittens | M_Christmas_hand | 2414 | 2 |
| 1066 | `CASH_Avatar_hand_ChristmasR_T2` | Luxury Santa Gloves | Luxurious Santa Mittens | M_Christmas_hand_c | 2414 | 2 |
| 1073 | `CASH_Avatar_hand_CloneTrainer_T2` | Clone trainer gloves | Clone Trainer Gloves | CASH_Avatar_hand_CloneTrainer_M | 2414 | 2 |
| 1079 | `CASH_Avatar_hand_Martian_T2` | Martian Costum Gloves | Martian Gloves | CASH_Avatar_hand_Martian_M | 2414 | 2 |
| 1085 | `CASH_Avatar_hand_Shaman_T2` | Shaman Gloves | Exorcist Gloves | CASH_Avatar_hand_JP_Contest_M | 2414 | 2 |
| 1093 | `CASH_Avatar_hand_MummyM_T2` | Mummy Gloves | Mummy Gloves | HAND_10 | 2414 | 2 |
| 1099 | `CASH_Avatar_hand_MilitaryBandM_T2` | Military Uniform Gloves | Marching Band Gloves | W_militaryband_hands | 2414 | 2 |
| 1105 | `CASH_Avatar_hand_MilitaryM_T2` | Military Gloves | Military Gloves | Military_hand | 2414 | 2 |
| 1117 | `CASH_Avatar_hand_Dog_T2` | Dog Gloves | Puppy Gloves | HAND_Dog | 2414 | 2 |
| 1122 | `CASH_Avatar_hand_Crocodile_T2` | Alligator Gloves | Crocodile Gloves | HAND_Crocodile | 2414 | 2 |
| 1127 | `CASH_Avatar_hand_Koala_T2` | Koala Gloves | Koala Gloves | HAND_Koala | 2414 | 2 |
| 1132 | `CASH_Avatar_hand_panda_T2` | Panda Gloves | Panda Gloves | HAND_panda | 2414 | 2 |
| 1137 | `CASH_Avatar_hand_Penguin_T2` | Penguin Gloves | Penguin Gloves | HAND_penguin | 2414 | 2 |
| 1143 | `CASH_Avatar_hand_ExplorerM_T2` | Explorer Gloves | Explorer Gloves | HAND_03 | 2414 | 2 |
| 1148 | `CASH_Avatar_hand_ExplorerW_T2` | Explorer Gloves (Female) | Explorer Gloves (F) |  | 2414 | 1 |
| 1154 | `CASH_Avatar_hand_PajamaM_T2` | Pajama Gloves | Pajama Gloves | M_Pajama_hand | 2414 | 2 |
| 1159 | `CASH_Avatar_hand_ButlerM_T2` | Butler's Gloves (Male) | Butler Gloves | M_Butler_hand | 2414 | 2 |
| 1165 | `CASH_Avatar_hand_T-ara_T2` | T-ara Gloves | Diva Gloves | CASH_Avatar_hand_T-ara_M | 2414 | 2 |
| 1172 | `CASH_Avatar_hand_WarSchool_T2` | Combat uniforms gloves | Combat School Uniform Gloves | CASH_Avatar_hand_Sailor_M | 2414 | 3 |
| 1185 | `CASH_Avatar_hand_WeddingM_T2` | Wedding Gloves (Male) | Wedding Gloves | M_Wedding_hand | 2414 | 2 |
| 1190 | `CASH_Avatar_hand_WeddingW_T2` | Wedding Gloves (Female) | Wedding Gloves (F) |  | 2414 | 1 |
| 1213 | `Avatar_hand_kuruMW_T2` | Kuroneko Gloves | Kuroneko Gloves | Avatar_hand_kuru | 2414 | 1 |
| 1221 | `CASH_Avatar_hand_bonnyPW_T2` | Pink Bunny Gloves (Female) | Pink Bunny Gloves (F) |  | 2414 |  |
| 1226 | `CASH_Avatar_hand_bonnyBW_T2` | Black Bunny Gloves (Female) | Black Bunny Gloves (F) |  | 2414 |  |
| 1231 | `CASH_Avatar_hand_HunterGM_T2` | Robin Hood Leather Gloves (Male) | Robin Hood Leather Gloves (M) | HAND_701 | 2414 |  |
| 1237 | `CASH_Avatar_hand_NinjahandM_T2` | Ninja Gloves (Male) | Ninja Gloves (M) | HAND_702 | 2414 | 2 |
| 1244 | `CASH_Avatar_hand_Templars_T2` | Beater Gloves | Templar Knights' Gloves | CASH_Avatar_hand_SAO_M | 2414 | 2 |
| 1250 | `Avatar_hand_beginner_T2` | Beginner's Gloves | Beginner's Gloves | HAND_38 | 2414 | 1 |
| 1278 | `Avatar_hand_MagicianM_T2` | Wizard Gloves (Male) | Wizard Gloves | HAND_803 | 2414 | 2 |
| 1292 | `Avatar_hand_PlateM_T2` | Metal Gauntlet (Male) | Platemail Gauntlet (M) | HAND_601 | 2414 | 1 |
| 1297 | `Avatar_hand_Kai_violetM_T2` | Kai's Violet Gloves (Male) | Kai Gloves (Purple) | Avatar_cat_hand_01 | 2414 | 1 |
| 1302 | `Avatar_hand_Kai_brownM_T2` | Kai's Brown Gloves (Male) | Kai Gloves (Brown) | Avatar_cat_hand_02 | 2414 | 1 |
| 1309 | `Avatar_hand_SantaM_T2` | Red Gloves | Red Gloves | Avatar_santa_hand | 2414 | 1 |
| 1323 | `Avatar_hand_GM_A_T2` | GM Glove | GM Kai Gloves | HAND_gm_01_A | 2414 | 1 |
| 1673 | `Avatar_hand_rudi_T2` | Ruffy Gloves | Rudy Gloves | rudi_hand | 2414 | 1 |
| 1677 | `Avatar_hand_seirua_T2` | Seirua Gloves | Seirua Gloves | seirua_hand | 2414 | 1 |
| 1681 | `Avatar_hand_Raiki_T2` | Rick Gloves | Raiki Gloves | Raiki_hand | 2414 | 1 |
| 1685 | `Avatar_hand_Railing_T2` | Railing Gloves | Rairing Gloves | Railing_hand | 2414 | 1 |

## Slot: Sepatu (shoes) (123 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 6 | `CASH_Avatar_shoes_FairyM` | Fairy Shoes | Fairy Shoes | M_Fairy_shoes | 1415 | 2 |
| 13 | `CASH_Avatar_shoes_PirateM` | Pirate Shoes | Pirate Shoes | CASH_Avatar_shoes_PirateM | 1415 | 2 |
| 19 | `CASH_Avatar_shoes_POfficerM` | Officer Shoes | Pirke General's Boots | Uniform_shoes | 1415 | 2 |
| 25 | `CASH_Avatar_shoes_Halloween` | Elyos Shoes | Demon Shoes | CASH_Avatar_shoes_HalloweenM | 1415 | 2 |
| 31 | `CASH_Avatar_shoes_CowboyM` | Cowboy Shoes | Cowboy Boots | CASH_Avatar_shoes_Cow_M | 1415 | 2 |
| 37 | `CASH_Avatar_shoes_Saint` | Sage Boots | Sage Boots | CASH_Avatar_shoes__Hyenja_M | 1415 | 2 |
| 43 | `CASH_Avatar_shoes_Maid` | Maid Shoes | Maid Shoes | CASH_Avatar_shoes_Maid_M | 1415 | 2 |
| 47 | `CASH_Avatar_shoes_Samurai` | Samurai Shoes | Samurai Clogs | CASH_Avatar_shoes_SamuraiM | 1415 | 3 |
| 55 | `CASH_Avatar_shoes_PunkM` | Punk Shoes | Punker Shoes | M_Punk_shoes | 1415 | 2 |
| 61 | `CASH_Avatar_shoes_Christmas` | Santa Boots | Santa Boots | CASH_Avatar_shoes_Christmas_m | 1415 | 2 |
| 67 | `CASH_Avatar_shoes_ChristmasR` | Luxury Santa Boots | Luxurious Santa Boots | CASH_Avatar_shoes_Christmas_m_c | 1415 | 2 |
| 74 | `CASH_Avatar_shoes_CloneTrainer` | Clone trainer shoes | Clone Trainer Boots | CASH_Avatar_shoes_CloneTrainer_M | 1415 | 2 |
| 80 | `CASH_Avatar_shoes_Martian` | Martian Costum Shoes | Martian Shoes | CASH_Avatar_shoes_Martian_M | 1415 | 2 |
| 86 | `CASH_Avatar_shoes_Shaman` | Shaman Shoes | Exorcist Shoes | CASH_Avatar_shoes_JP_Contest_M | 1415 | 3 |
| 94 | `CASH_Avatar_shoes_MummyM` | Mummy Boots | Mummy Boots | SHOES_14 | 1415 | 2 |
| 100 | `CASH_Avatar_shoes_MilitaryBandM` | Military Uniform Boots | Marching Band Boots | M_militaryband_shoes | 1415 | 2 |
| 106 | `CASH_Avatar_shoes_MilitaryM` | Military Boots | Military Shoes | Military_shoes | 1415 | 2 |
| 118 | `CASH_Avatar_shoes_Dog` | Dog Shoes | Puppy Shoes | SHOES_Dog | 1415 | 2 |
| 123 | `CASH_Avatar_shoes_Crocodile` | Alligator Shoes | Crocodile Shoes | SHOES_Crocodile | 1415 | 2 |
| 128 | `CASH_Avatar_shoes_Koala` | Koala Shoes | Koala Shoes | SHOES_Koala | 1415 | 2 |
| 133 | `CASH_Avatar_shoes_panda` | Panda Shoes | Panda Shoes | SHOES_panda | 1415 | 2 |
| 138 | `CASH_Avatar_shoes_Penguin` | Penguin Shoes | Penguin Shoes | SHOES_penguin | 1415 | 2 |
| 144 | `CASH_Avatar_shoes_ExplorerM` | Explorer Shoes | Explorer Shoes | SHOES_04 | 1415 | 2 |
| 149 | `CASH_Avatar_shoes_ExplorerW` | Explorer Gloves (Female) | Explorer Shoes (F) |  | 1415 | 1 |
| 155 | `CASH_Avatar_shoes_PajamaM` | Pajama Shoes (Male) | Pajama Slippers | M_Pajama_shoes | 1415 | 2 |
| 160 | `CASH_Avatar_shoes_ButlerM` | Butler's Shoes (Male) | Butler Shoes | M_Butler_shoes | 1415 | 2 |
| 166 | `CASH_Avatar_shoes_T-ara` | Tiara Shoes | Diva Shoes | CASH_Avatar_shoes_T-ara_M | 1415 | 2 |
| 173 | `CASH_Avatar_shoes_WarSchool` | Combat uniforms shoes | Combat School Uniform Shoes | CASH_Avatar_shoes_Sailor_M | 1415 | 3 |
| 186 | `CASH_Avatar_shoes_WeddingM` | Wedding Shoes (Male) | Wedding Dress Shoes | M_Wedding_shoes | 1415 | 2 |
| 191 | `CASH_Avatar_shoes_WeddingW` | Wedding Shoes (Female) | Wedding Dress Shoes (F) |  | 1415 | 1 |
| 196 | `CASH_Avatar_shoes_SeraUniformM` | Sailor's Shoes (Male) | Sailor Shoes | Sailor_shoes | 1415 | 2 |
| 201 | `CASH_Avatar_shoes_SeraUniformW` | Sailor's Shoes (Female) | Sailor Shoes (F) |  | 1415 | 1 |
| 205 | `CASH_Avatar_shoes_school` | School Uniform Shoes | School Uniform Shoes | CASH_Avatar_shoes01_school_M | 1415 | 1 |
| 206 | `CASH_Avatar_shoes02_school` | School Uniform Shoes | School Uniform Shoes | CASH_Avatar_shoes02_school_M | 1415 | 1 |
| 214 | `Avatar_shoes_kuruMW` | Kuroneko Shoes | Kuroneko Shoes | Avatar_shoes_kuru | 1415 | 1 |
| 222 | `CASH_Avatar_shoes_bonnyPW` | Pink Bunny Shoes(Female) | Pink Bunny Slippers (F) |  | 1415 |  |
| 227 | `CASH_Avatar_shoes_bonnyBW` | Black Bunny Shoes (Female) | Black Bunny Slippers (F) |  | 1415 |  |
| 232 | `CASH_Avatar_shoes_HunterGM` | Robin Hood Leather Boots (Male) | Robin Hood Leather Boots (M) | SHOES_701 | 1415 |  |
| 238 | `CASH_Avatar_shoes_NinjabootsM` | Ninja boots (Male) | Ninja Boots (M) | SHOES_702 | 1415 | 2 |
| 245 | `CASH_Avatar_shoes_Templars` | Beater Shoes | Templar Knights' Shoes | CASH_Avatar_shoes_SAO_M | 1415 | 2 |
| 251 | `Avatar_shoes_beginner` | Beginner's Shoes | Beginner's Shoes | SHOES_38 | 1415 | 1 |
| 257 | `Avatar_shoes_CasualM` | Casual Shoes | Casual Shoes | Casual_shoes | 1415 | 1 |
| 261 | `Avatar_shoes_CasualW` | Casual Shoes | Casual Shoes | Casual_shoes | 1415 | 1 |
| 266 | `Avatar_shoes_JugglerM` | Magician Shoes (Male) | Magician Shoes (M) | SHOES_802 | 1415 | 1 |
| 273 | `Avatar_shoes_Diver` | Fin | Flippers | SHOES_09 | 1415 | 1 |
| 279 | `Avatar_shoes_MagicianM` | Wizard Shoes (Male) | Wizard Shoes | SHOES_803 | 1415 | 2 |
| 287 | `Avatar_shoes_RomeM` | Rome Boots (Male) | Roman Boots (M) | SHOES_601 | 1415 | 1 |
| 293 | `Avatar_shoes_PlateM` | Metal Boots (Male) | Platemail Boots (M) | SHOES_603 | 1415 | 1 |
| 298 | `Avatar_shoes_Kai_violetM` | Kai's Violet Shoes (Male) | Purple Kai Shoes | Avatar_cat_shoes_01 | 1415 | 1 |
| 303 | `Avatar_shoes_Kai_brownM` | Kai's Brown Shoes (Male) | Brown Kai Shoes | Avatar_cat_shoes_02 | 1415 | 1 |
| 310 | `Avatar_shoes_SantaM` | Santa Shoes | Red Boots | Avatar_santa_shoes | 1415 | 1 |
| 324 | `Avatar_shoes_GM_A` | GM Shoes | GM Kai Shoes | SHOES_gm_01 | 1415 | 1 |
| 499 | `Avatar_shoes_Blackboots` | Black Boots | Black Boots | SHOES_06 | 1415 | 1 |
| 500 | `Avatar_shoes_Violetloafer` | Purple Boots | Purple Loafers | SHOES_07 | 1415 | 1 |
| 501 | `Avatar_shoes_Westernboots` | Western Boots | Western Boots | SHOES_11 | 1415 | 1 |
| 502 | `Avatar_shoes_Whiteloafer` | White Boots | White Loafers | SHOES_08 | 1415 | 1 |
| 503 | `Avatar_shoes_Greenboots` | Green Boots | Green Boots | SHOES_05 | 1415 | 1 |
| 674 | `Avatar_shoes_rudi` | Morriah Shoes | Rudy Shoes | rudi_shoes | 1415 | 1 |
| 678 | `Avatar_shoes_seirua` | Seirua Shoes | Seirua Shoes | seirua_shoes | 1415 | 1 |
| 682 | `Avatar_shoes_Raiki` | Rick Shoes | Raiki Shoes | Raiki_shoes | 1415 | 1 |
| 686 | `Avatar_shoes_Railing` | Railing Shoes | Rairing Shoes | Railing_shoes | 1415 | 1 |
| 839 | `Cash_test_shoes` |  |  | SHOES_panda | 1415 |  |
| 1006 | `CASH_Avatar_shoes_FairyM_T2` | Fairy Shoes | Fairy Shoes | M_Fairy_shoes | 2415 | 2 |
| 1013 | `CASH_Avatar_shoes_PirateM_T2` | Pirate Shoes | Pirate Shoes | CASH_Avatar_shoes_PirateM | 2415 | 2 |
| 1019 | `CASH_Avatar_shoes_POfficerM_T2` | Officer Shoes | Pirke General's Boots | Uniform_shoes | 2415 | 2 |
| 1025 | `CASH_Avatar_shoes_Halloween_T2` | Asmodian Shoes | Demon Shoes | CASH_Avatar_shoes_HalloweenM | 2415 | 2 |
| 1031 | `CASH_Avatar_shoes_CowboyM_T2` | Cowboy Shoes | Cowboy Boots | CASH_Avatar_shoes_Cow_M | 2415 | 2 |
| 1037 | `CASH_Avatar_shoes_Saint_T2` | Sage Boots | Sage Boots | CASH_Avatar_shoes__Hyenja_M | 2415 | 2 |
| 1043 | `CASH_Avatar_shoes_Maid_T2` | Maid Shoes | Maid Shoes | CASH_Avatar_shoes_Maid_M | 2415 | 2 |
| 1047 | `CASH_Avatar_shoes_Samurai_T2` | Samurai Shoes | Samurai Clogs | CASH_Avatar_shoes_SamuraiM | 2415 | 3 |
| 1055 | `CASH_Avatar_shoes_PunkM_T2` | Punk Shoes | Punker Shoes | M_Punk_shoes | 2415 | 2 |
| 1061 | `CASH_Avatar_shoes_Christmas_T2` | Santa Boots | Santa Boots | CASH_Avatar_shoes_Christmas_m | 2415 | 2 |
| 1067 | `CASH_Avatar_shoes_ChristmasR_T2` | Luxury Santa Boots | Luxurious Santa Boots | CASH_Avatar_shoes_Christmas_m_c | 2415 | 2 |
| 1074 | `CASH_Avatar_shoes_CloneTrainer_T2` | Clone trainer shoes | Clone Trainer Boots | CASH_Avatar_shoes_CloneTrainer_M | 2415 | 2 |
| 1080 | `CASH_Avatar_shoes_Martian_T2` | Martian Costum Shoes | Martian Shoes | CASH_Avatar_shoes_Martian_M | 2415 | 2 |
| 1086 | `CASH_Avatar_shoes_Shaman_T2` | Shaman Shoes | Exorcist Shoes | CASH_Avatar_shoes_JP_Contest_M | 2415 | 2 |
| 1094 | `CASH_Avatar_shoes_MummyM_T2` | Mummy Boots | Mummy Boots | SHOES_14 | 2415 | 2 |
| 1100 | `CASH_Avatar_shoes_MilitaryBandM_T2` | Military Uniform Boots | Marching Band Boots | M_militaryband_shoes | 2415 | 2 |
| 1106 | `CASH_Avatar_shoes_MilitaryM_T2` | Military Boots | Military Shoes | Military_shoes | 2415 | 2 |
| 1118 | `CASH_Avatar_shoes_Dog_T2` | Dog Shoes | Puppy Shoes | SHOES_Dog | 2415 | 2 |
| 1123 | `CASH_Avatar_shoes_Crocodile_T2` | Alligator Shoes | Crocodile Shoes | SHOES_Crocodile | 2415 | 2 |
| 1128 | `CASH_Avatar_shoes_Koala_T2` | Koala Shoes | Koala Shoes | SHOES_Koala | 2415 | 2 |
| 1133 | `CASH_Avatar_shoes_panda_T2` | Panda Shoes | Panda Shoes | SHOES_panda | 2415 | 2 |
| 1138 | `CASH_Avatar_shoes_Penguin_T2` | Penguin Shoes | Penguin Shoes | SHOES_penguin | 2415 | 2 |
| 1144 | `CASH_Avatar_shoes_ExplorerM_T2` | Explorer Shoes | Explorer Shoes | SHOES_04 | 2415 | 2 |
| 1149 | `CASH_Avatar_shoes_ExplorerW_T2` | Explorer Gloves (Female) | Explorer Shoes (F) |  | 2415 | 1 |
| 1155 | `CASH_Avatar_shoes_PajamaM_T2` | Pajama Shoes | Pajama Slippers | M_Pajama_shoes | 2415 | 2 |
| 1160 | `CASH_Avatar_shoes_ButlerM_T2` | Butler's Shoes (Male) | Butler Shoes | M_Butler_shoes | 2415 | 2 |
| 1166 | `CASH_Avatar_shoes_T-ara_T2` | T-ara Shoes | Diva Shoes | CASH_Avatar_shoes_T-ara_M | 2415 | 2 |
| 1173 | `CASH_Avatar_shoes_WarSchool_T2` | Combat uniforms shoes | Combat School Uniform Shoes | CASH_Avatar_shoes_Sailor_M | 2415 | 3 |
| 1186 | `CASH_Avatar_shoes_WeddingM_T2` | Wedding Shoes (Male) | Wedding Dress Shoes | M_Wedding_shoes | 2415 | 2 |
| 1191 | `CASH_Avatar_shoes_WeddingW_T2` | Wedding Shoes (Female) | Wedding Dress Shoes (F) |  | 2415 | 1 |
| 1196 | `CASH_Avatar_shoes_SeraUniformM_T2` | Sailor's Shoes (Male) | Sailor Shoes | Sailor_shoes | 2415 | 2 |
| 1201 | `CASH_Avatar_shoes_SeraUniformW_T2` | Sailor's Shoes (Female) | Sailor Shoes (F) |  | 2415 | 1 |
| 1205 | `CASH_Avatar_shoes_school_T2` | School Uniform Shoes | School Uniform Shoes | CASH_Avatar_shoes01_school_M | 2415 | 1 |
| 1206 | `CASH_Avatar_shoes02_school_T2` | School Uniform Shoes | School Uniform Shoes | CASH_Avatar_shoes02_school_M | 2415 | 1 |
| 1214 | `Avatar_shoes_kuruMW_T2` | Kuroneko Shoes | Kuroneko Shoes | Avatar_shoes_kuru | 2415 | 1 |
| 1222 | `CASH_Avatar_shoes_bonnyPW_T2` | Pink Bunny Shoes(Female) | Pink Bunny Slippers (F) |  | 2415 |  |
| 1227 | `CASH_Avatar_shoes_bonnyBW_T2` | Black Bunny Shoes (Female) | Black Bunny Slippers (F) |  | 2415 |  |
| 1232 | `CASH_Avatar_shoes_HunterGM_T2` | Robin Hood Leather Boots (Male) | Robin Hood Leather Boots (M) | SHOES_701 | 2415 |  |
| 1238 | `CASH_Avatar_shoes_NinjabootsM_T2` | Ninja boots (Male) | Ninja Boots (M) | SHOES_702 | 2415 | 2 |
| 1245 | `CASH_Avatar_shoes_Templars_T2` | Beater Shoes | Templar Knights' Shoes | CASH_Avatar_shoes_SAO_M | 2415 | 2 |
| 1251 | `Avatar_shoes_beginner_T2` | Beginner's Shoes | Beginner's Shoes | SHOES_38 | 2415 | 1 |
| 1257 | `Avatar_shoes_CasualM_T2` | Casual Shoes | Casual Shoes | Casual_shoes | 2415 | 1 |
| 1261 | `Avatar_shoes_CasualW_T2` | Casual Shoes | Casual Shoes | Casual_shoes | 2415 | 1 |
| 1266 | `Avatar_shoes_JugglerM_T2` | Magician Shoes (Male) | Magician Shoes (M) | SHOES_802 | 2415 | 1 |
| 1273 | `Avatar_shoes_Diver_T2` | Fin | Flippers | SHOES_09 | 2415 | 1 |
| 1279 | `Avatar_shoes_MagicianM_T2` | Wizard Shoes (Male) | Wizard Shoes | SHOES_803 | 2415 | 2 |
| 1287 | `Avatar_shoes_RomeM_T2` | Rome Boots (Male) | Roman Boots (M) | SHOES_601 | 2415 | 1 |
| 1293 | `Avatar_shoes_PlateM_T2` | Metal Boots (Male) | Platemail Boots (M) | SHOES_603 | 2415 | 1 |
| 1298 | `Avatar_shoes_Kai_violetM_T2` | Kai's Violet Shoes (Male) | Kai Shoes (Purple) | Avatar_cat_shoes_01 | 2415 | 1 |
| 1303 | `Avatar_shoes_Kai_brownM_T2` | Kai's Brown Shoes (Male) | Kai Shoes (Brown) | Avatar_cat_shoes_02 | 2415 | 1 |
| 1310 | `Avatar_shoes_SantaM_T2` | Santa Shoes | Red Boots | Avatar_santa_shoes | 2415 | 1 |
| 1324 | `Avatar_shoes_GM_A_T2` | GM Shoes | GM Kai Shoes | SHOES_gm_01 | 2415 | 1 |
| 1499 | `Avatar_shoes_Blackboots_T2` | Black Boots | Black Boots | SHOES_06 | 2415 | 1 |
| 1500 | `Avatar_shoes_Violetloafer_T2` | Purple Boots | Purple Loafers | SHOES_07 | 2415 | 1 |
| 1501 | `Avatar_shoes_Westernboots_T2` | Western Boots | Western Boots | SHOES_11 | 2415 | 1 |
| 1502 | `Avatar_shoes_Whiteloafer_T2` | White Boots | White Loafers | SHOES_08 | 2415 | 1 |
| 1503 | `Avatar_shoes_Greenboots_T2` | Green Boots | Green Boots | SHOES_05 | 2415 | 1 |
| 1674 | `Avatar_shoes_rudi_T2` | Ruffy Shoes | Rudy Shoes | rudi_shoes | 2415 | 1 |
| 1678 | `Avatar_shoes_seirua_T2` | Seirua Shoes | Seirua Shoes | seirua_shoes | 2415 | 1 |
| 1682 | `Avatar_shoes_Raiki_T2` | Rick Shoes | Raiki Shoes | Raiki_shoes | 2415 | 1 |
| 1686 | `Avatar_shoes_Railing_T2` | Railing Shoes | Rairing Shoes | Railing_shoes | 2415 | 1 |

## Slot: Punggung (back/sayap/tas) (120 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 7 | `CASH_Avatar_back_FairyWing` | Fairy Wings | Fairy Wings | Fairy_wing | 1416 | 2 |
| 207 | `CASH_Avatar_back_SchoolBackpack` | School Bag | School Bag | School_backpack01 | 1416 | 1 |
| 208 | `CASH_Avatar_back_SchoolBackpack02` | School Bag pack | School Bag | School_backpack02 | 1416 | 1 |
| 252 | `Avatar_bag_beginner` | Beginner's Mini Backpack | Beginner's Mini Backpack | BACK_05_mini | 1416 | 1 |
| 342 | `CASH_Avatar_back_Dragonflywing` | Dragonfly Wings | Dragonfly Wings | BACK_09 | 1416 | 2 |
| 343 | `CASH_Avatar_back_Bluewing` | Blue Butterfly Wings | Blue Butterfly Wings | BACK_10 | 1416 | 2 |
| 344 | `CASH_Avatar_back_DevilwingB` | Black Devil Wings | Black Demon Wings | BACK_14 | 1416 | 2 |
| 345 | `CASH_Avatar_back_DevilwingR` | Red Devil Wings | Red Demon Wings | BACK_15 | 1416 | 3 |
| 346 | `CASH_Avatar_back_AngelwingW` | White Angel Wings | White Angel Wings | BACK_16 | 1416 | 2 |
| 347 | `CASH_Avatar_back_AngelwingP` | Pink Angel Wings | Pink Angel Wings | BACK_17 | 1416 | 2 |
| 348 | `CASH_Avatar_back_Eaglewing` | Eagle Wing | Heroic Eagle Wings | BACK_08 | 1416 | 2 |
| 349 | `CASH_Avatar_back_Tortoise` | Turtle Shell | Turtle Shell | BACK_07 | 1416 | 2 |
| 350 | `CASH_Avatar_back_Ninja` | Ninja Shuriken | Ninja Shuriken | BACK_04 | 1416 | 2 |
| 351 | `CASH_Avatar_back_Dragonwing` | Dragon Wing | Dragon Wings | BACK_03 | 1416 | 2 |
| 352 | `CASH_Avatar_back_Guitar` | Acoustic guitar | Guitar | BACK_11 | 1416 | 2 |
| 354 | `CASH_Avatar_back_Knapsack` | Backpack | Backpack | BACK_06 | 1416 | 2 |
| 355 | `CASH_Avatar_back_Yellowbag` | Yellow Bag | Yellow Bag | BACK_05 | 1416 | 2 |
| 356 | `CASH_Avatar_back_Angelwing` | Angel Wings | Angel Wings | BACK_12 | 1416 | 2 |
| 358 | `CASH_Avatar_back_OxygenbottlesM` | Yellow oxygen tank (Male) | Yellow Oxygen Tank (M) | BACK_02 | 1416 | 2 |
| 360 | `Avatar_back_Noblecape` | Noble Cape | Noble Cape | BACK_01 | 1416 | 1 |
| 361 | `Avatar_back_Emb_Mantle` | Knight Mantle | Knights Cape | BACK_13 | 1416 | 1 |
| 362 | `Avatar_back_Emb_Pirate` | Pirate Cloak | Pirate's Cape | pirate_back | 1416 | 2 |
| 363 | `Avatar_back_halloween` | Elyos Cloak | Demon Cloak | halloween_manteau | 1416 | 2 |
| 364 | `Avatar_back_halloween_wing` | Elyos Wing | Demon Wings | halloween_wing | 1416 | 2 |
| 365 | `Avatar_back_Samurai_scarf` | Wanderer Muffler | Samurai Scarf | samurai_back_01 | 1416 | 3 |
| 366 | `Avatar_back_Samurai_gourd` | Vase of fighting spirit | Samurai's Gourd Bottle | samurai_back_02 | 1416 | 3 |
| 367 | `Avatar_back_Samurai_scroll` | Samurai Scroll | Samurai Scroll | samurai_back_03 | 1416 | 3 |
| 368 | `Avatar_back_Samurai_rope` | Samurai Rope | Samurai Rope | samurai_back | 1416 | 3 |
| 369 | `Avatar_back_Christmas_scarf` | Scarf | Thermal Scarf | Christmas_muffler | 1416 | 1 |
| 370 | `Avatar_back_ChristmasR_scarf` | Muffler | Luxurious Christmas Scarf | Christmas_muffler_p | 1416 | 2 |
| 371 | `Avatar_back_Christmas_wing` | Angel Wings | Cherub Wings | Christmas_wing_b | 1416 | 2 |
| 372 | `Avatar_back_Christmas_wing_P` | Pink Angel Wings | Pink Angel Wings | Christmas_wing_p | 1416 | 2 |
| 373 | `Avatar_back_Christmas_Shield` | Ornamental Christmas Tree | Decorated Christmas Tree Shield | Christmas_wreath | 1416 | 2 |
| 374 | `Avatar_back_ChristmasR_Shield` | Christmas tree | Christmas Tree Shield | Christmas_wreath_01 | 1416 | 3 |
| 375 | `CASH_Avatar_back_Cow_Guitar` | Cowboy Guitar | Cowboy Guitar | Cow_Guitar | 1416 | 2 |
| 376 | `CASH_Avatar_back_Cow_Rifle` | Cowboy Rifle | Cowboy Gun | Cow_Rifle | 1416 | 2 |
| 377 | `CASH_Avatar_back_WarSchool` | Shinai Combat uniforms | Combat School Uniform Sword | Sailor_back | 1416 | 3 |
| 560 | `Avatar_back_SaintCape` | Saint Cape | Arch Angel Cape | Hyenja_cape | 1416 | 2 |
| 561 | `Avatar_back_SaintWing` | ArchAngel Cloak | Arch Angel Wings | Hyenja_wing | 1416 | 2 |
| 562 | `Avatar_back_MaidCapeM` | Butler Cape | Maid Cape | Maid_cape | 1416 | 2 |
| 563 | `Avatar_back_MaidBackpack` | Maid Backpack | Maid Almighty Bag | Maid_backpack | 1416 | 2 |
| 566 | `Avatar_back_TrainerBack01` | Clone Blue Backpack | Blue Trainer's Backpack | CloneTrainer_BackPack01 | 1416 | 2 |
| 567 | `Avatar_back_TrainerBack02` | Clone Pink Backpack | Pink Trainer's Backpack | CloneTrainer_BackPack02 | 1416 | 2 |
| 572 | `Avatar_back_MartianWing01` | Rocket Wing | Mars Rocket | Martian_wing01 | 1416 | 2 |
| 573 | `Avatar_back_MartianWing02` | Black Rocket Wing | Black Mars Rocket | Martian_wing02 | 1416 | 2 |
| 574 | `CASH_Avatar_back_Templars01` | Beater Knight Double Hand Sword | Templar Knight's Sword | SAO_sword_M | 1416 | 2 |
| 575 | `CASH_Avatar_back_Templars02` | Beater Knight Shield | Templar Knight's Shield | SAO_shield_M | 1416 | 2 |
| 576 | `Avatar_back_T-ara_wing01` | Kai Wings | Kai Wings | T-ara_wing | 1416 | 2 |
| 604 | `Avatar_back_Samurai_rope02` | Red rope of fate | Commitment Rope | samurai_back02 | 1416 | 1 |
| 608 | `Avatar_back_Arass_Bag` | Arras Bag | Arras Bag | Tiras_bag | 1416 | 1 |
| 609 | `Avatar_back_Reass_Bag` | Reass Bag | Tiberias Bag | KTiras_bag | 1416 | 1 |
| 612 | `Avatar_back_SantaSock_01` | Santa socks | Psyshe Santa Claus Socks | Cristmas_psyche_back | 1416 | 1 |
| 613 | `Avatar_back_SantaSock_02` | Christmas socks | Loro Santa Claus Socks | Cristmas_roro_back | 1416 | 1 |
| 614 | `Avatar_back_Newyear_rope01` | Dragon Lunar New Year waist rope | Dragon's Wish Rope | NewYear_Rope_Back_01 | 1416 | 1 |
| 615 | `Avatar_back_Newyear_GourdBottle01` | Lucky Gourd | Full of Luck Gourd Bottle | NewYear_GourdBottle_Back_01 | 1416 | 1 |
| 616 | `Avatar_Event_back_Angelwing` | Angel wings | Angel Wings | BACK_12 | 1416 | 1 |
| 617 | `Avatar_back_NewYear_2013` | Rope of new year luck | Auspicious Wish Rope | 2013_Rope_back | 1416 | 1 |
| 687 | `Avatar_back_Rudy_Bag` | Ruffy Bag | Rudy Bag | Mon_Cp_Rudi_N_Bear | 1416 | 1 |
| 688 | `Avatar_back_Raiki_Bag` | Rick Bag | Raiki Bag | Mon_Cp_Raiki_N_Lion | 1416 | 1 |
| 838 | `Cash_test_back` |  |  | BACK_11 | 1416 |  |
| 1007 | `CASH_Avatar_back_FairyWing_T2` | Fairy Wings | Fairy Wings | Fairy_wing | 2416 | 2 |
| 1207 | `CASH_Avatar_back_SchoolBackpack_T2` | School Bag | School Bag | School_backpack01 | 2416 | 1 |
| 1208 | `CASH_Avatar_back_SchoolBackpack02_T2` | School Bag pack | School Bag | School_backpack02 | 2416 | 1 |
| 1252 | `Avatar_bag_beginner_T2` | Beginner's Mini Backpack | Beginner's Mini Backpack | BACK_05_mini | 2416 | 1 |
| 1342 | `CASH_Avatar_back_Dragonflywing_T2` | Dragonfly Wings | Dragonfly Wings | BACK_09 | 2416 | 2 |
| 1343 | `CASH_Avatar_back_Bluewing_T2` | Blue Butterfly Wings | Blue Butterfly Wings | BACK_10 | 2416 | 2 |
| 1344 | `CASH_Avatar_back_DevilwingB_T2` | Black Devil Wings | Black Demon Wings | BACK_14 | 2416 | 2 |
| 1345 | `CASH_Avatar_back_DevilwingR_T2` | Red Devil Wings | Red Demon Wings | BACK_15 | 2416 | 3 |
| 1346 | `CASH_Avatar_back_AngelwingW_T2` | White Angel Wings | White Angel Wings | BACK_16 | 2416 | 2 |
| 1347 | `CASH_Avatar_back_AngelwingP_T2` | Pink Angel Wings | Pink Angel Wings | BACK_17 | 2416 | 2 |
| 1348 | `CASH_Avatar_back_Eaglewing_T2` | Eagle Wing | Heroic Eagle Wings | BACK_08 | 2416 | 1 |
| 1349 | `CASH_Avatar_back_Tortoise_T2` | Turtle Shell | Turtle Shell | BACK_07 | 2416 | 1 |
| 1350 | `CASH_Avatar_back_Ninja_T2` | Ninja Shuriken | Ninja Star | BACK_04 | 2416 | 2 |
| 1351 | `CASH_Avatar_back_Dragonwing_T2` | Dragon Wing | Dragon Wings | BACK_03 | 2416 | 2 |
| 1352 | `CASH_Avatar_back_Guitar_T2` | Acoustic guitar | Guitar | BACK_11 | 2416 | 2 |
| 1354 | `CASH_Avatar_back_Knapsack_T2` | Backpack | Backpack | BACK_06 | 2416 | 2 |
| 1355 | `CASH_Avatar_back_Yellowbag_T2` | Yellow Bag | Yellow Bag | BACK_05 | 2416 | 2 |
| 1356 | `CASH_Avatar_back_Angelwing_T2` | Angel Wings | Angel Wings | BACK_12 | 2416 | 2 |
| 1358 | `CASH_Avatar_back_OxygenbottlesM_T2` | Yellow oxygen tank (Male) | Yellow Oxygen Tank (M) | BACK_02 | 2416 | 2 |
| 1360 | `Avatar_back_Noblecape_T2` | Noble Cape | Noble Cape | BACK_01 | 2416 | 1 |
| 1361 | `Avatar_back_Emb_Mantle_T2` | Knight Mantle | Templar Cloak | BACK_13 | 2416 | 1 |
| 1362 | `Avatar_back_Emb_Pirate_T2` | Pirate Cloak | Pirate's Cape | pirate_back | 2416 | 2 |
| 1363 | `Avatar_back_halloween_T2` | Asmodian Cloak | Demon Cloak | halloween_manteau | 2416 | 2 |
| 1364 | `Avatar_back_halloween_wing_T2` | Elyos Wing | Demon Wings | halloween_wing | 2416 | 2 |
| 1365 | `Avatar_back_Samurai_scarf_T2` | Wanderer Muffler | Samurai Scarf | samurai_back_01 | 2416 | 3 |
| 1366 | `Avatar_back_Samurai_gourd_T2` | Vase of fighting spirit | Samurai Norigae | samurai_back_02 | 2416 | 3 |
| 1367 | `Avatar_back_Samurai_scroll_T2` | Samurai Scroll | Samurai Scroll | samurai_back_03 | 2416 | 3 |
| 1368 | `Avatar_back_Samurai_rope_T2` | Samurai Rope | Samurai Rope | samurai_back | 2416 | 3 |
| 1369 | `Avatar_back_Christmas_scarf_T2` | Scarf | Thermal Scarf | Christmas_muffler | 2416 | 1 |
| 1370 | `Avatar_back_ChristmasR_scarf_T2` | Muffler | Luxurious Christmas Scarf | Christmas_muffler_p | 2416 | 2 |
| 1371 | `Avatar_back_Christmas_wing_T2` | Angel Wings | Cherub Wings | Christmas_wing_b | 2416 | 2 |
| 1372 | `Avatar_back_Christmas_wing_P_T2` | Pink Angel Wings | Pink Angel Wings | Christmas_wing_p | 2416 | 2 |
| 1373 | `Avatar_back_Christmas_Shield_T2` | Ornamental Christmas Tree | Decorated Christmas Tree Shield | Christmas_wreath | 2416 | 2 |
| 1374 | `Avatar_back_ChristmasR_Shield_T2` | Christmas tree | Christmas Tree Shield | Christmas_wreath_01 | 2416 | 3 |
| 1375 | `CASH_Avatar_back_Cow_Guitar_T2` | Cowboy Guitar | Cowboy Guitar | Cow_Guitar | 2416 | 2 |
| 1376 | `CASH_Avatar_back_Cow_Rifle_T2` | Cowboy Rifle | Cowboy Gun | Cow_Rifle | 2416 | 2 |
| 1377 | `CASH_Avatar_back_WarSchool_T2` | Shinai Combat uniforms | Combat School Uniform Sword | Sailor_back | 2416 | 3 |
| 1560 | `Avatar_back_SaintCape_T2` | Saint Cape | Arch Angel Cape | Hyenja_cape | 2416 | 2 |
| 1561 | `Avatar_back_SaintWing_T2` | ArchAngel Cloak | Arch Angel Wings | Hyenja_wing | 2416 | 2 |
| 1562 | `Avatar_back_MaidCapeM_T2` | Butler Cape | Maid's Cape | Maid_cape | 2416 | 2 |
| 1563 | `Avatar_back_MaidBackpack_T2` | Maid Backpack | Maid's Almighty Bag | Maid_backpack | 2416 | 2 |
| 1566 | `Avatar_back_TrainerBack01_T2` | Clone Blue Backpack | Blue Trainer's Backpack | CloneTrainer_BackPack01 | 2416 | 2 |
| 1567 | `Avatar_back_TrainerBack02_T2` | Clone Pink Backpack | Pink Trainer's Backpack | CloneTrainer_BackPack02 | 2416 | 2 |
| 1572 | `Avatar_back_MartianWing01_T2` | Rocket Wing | Mars Rocket | Martian_wing01 | 2416 | 2 |
| 1573 | `Avatar_back_MartianWing02_T2` | Black Rocket Wing | Black Mars Rocket | Martian_wing02 | 2416 | 2 |
| 1574 | `CASH_Avatar_back_Templars01_T2` | Beater Knight Double Hand Sword | Templar Knight's Sword | SAO_sword_M | 2416 | 2 |
| 1575 | `CASH_Avatar_back_Templars02_T2` | Beater Knight Shield | Templar Knight's Shield | SAO_shield_M | 2416 | 2 |
| 1576 | `Avatar_back_T-ara_wing01_T2` | Kai Wings | Kai Wings | T-ara_wing | 2416 | 2 |
| 1604 | `Avatar_back_Samurai_rope02_T2` | Red rope of fate | Commitment Rope | samurai_back02 | 2416 | 1 |
| 1608 | `Avatar_back_Arass_Bag_T2` | Arras Bag | Arras Bag | Tiras_bag | 2416 | 1 |
| 1609 | `Avatar_back_Reass_Bag_T2` | Reass Bag | Tiberias Bag | KTiras_bag | 2416 | 1 |
| 1612 | `Avatar_back_SantaSock_01_T2` | Santa socks | Psyshe Santa Claus Socks | Cristmas_psyche_back | 2416 | 1 |
| 1613 | `Avatar_back_SantaSock_02_T2` | Christmas socks | Loro Santa Claus Socks | Cristmas_roro_back | 2416 | 1 |
| 1614 | `Avatar_back_Newyear_rope01_T2` | Dragon Lunar New Year waist rope | Dragon's Wish Rope | NewYear_Rope_Back_01 | 2416 | 1 |
| 1615 | `Avatar_back_Newyear_GourdBottle01_T2` | Lucky Gourd | Full of Luck Gourd Bottle | NewYear_GourdBottle_Back_01 | 2416 | 1 |
| 1616 | `Avatar_Event_back_Angelwing_T2` | Angel wings | Angel Wings | BACK_12 | 2416 | 1 |
| 1617 | `Avatar_back_NewYear_2013_T2` | Rope of new year luck | Auspicious Wish Rope | 2013_Rope_back | 2416 | 1 |
| 1687 | `Avatar_back_Rudy_Bag_T2` | Ruffy Bag | Rudy Bag | Mon_Cp_Rudi_N_Bear | 2416 | 1 |
| 1688 | `Avatar_back_Raiki_Bag_T2` | Rick Bag | Raiki Bag | Mon_Cp_Raiki_N_Lion | 2416 | 1 |
| 1689 | `Avatar_back_BlackDevil_Sword_B_T2` | Black Devil Sword | Sapphire Devil Sword | SAO_sword_M_Half | 2416 | 3 |

## Slot: Mata (eye) (87 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 306 | `Avatar_eye_SantaM` | Red nose | Red Shining Nose | EYE_17 | 1417 | 1 |
| 378 | `CASH_Avatar_eye_WarSchool_A` | Combat uniforms Eyepatch | Combat School Uniform Eye Patch | Sailor_EyePatch | 1417 | 3 |
| 379 | `CASH_Avatar_eye_WarSchool_B` | Combat uniforms glasses | Combat School Uniform Glasses | Sailor_PinkGlasses | 1417 | 3 |
| 451 | `Avatar_eye_SiverMask` | Silver Mask | Silver Mask | EYE_11 | 1417 | 2 |
| 452 | `Avatar_eye_BlackMask` | Zorro Mask | Black Mask | EYE_04 | 1417 | 2 |
| 453 | `Avatar_eye_NinjaTurtle` | Turtle Mask | Ninja Turtles Mask | Ninja_line | 1417 | 2 |
| 454 | `Avatar_eye_Cow_blackglass` | Western black sunglasses | Black Sunglasses | Cow_blackglass | 1417 | 2 |
| 455 | `Avatar_eye_Cow_brownglass` | Western brown sunglasses | Brown Sunglasses | Cow_brownglass | 1417 | 2 |
| 456 | `Avatar_eye_Cow_redglass` | Western red sunglasses | Red Sunglasses | Cow_redglass | 1417 | 2 |
| 457 | `Avatar_eye_School_glasses` | Students glasses | Student Glasses | School_glass | 1417 | 2 |
| 459 | `CASH_Avatar_eye_Gogle01` | Goggles | Goggles | EYE_01 | 1417 | 2 |
| 460 | `CASH_Avatar_eye_Brownsunglasses` | Blue Sunglasses | Blue Rimless Sunglasses | EYE_02 | 1417 | 2 |
| 461 | `CASH_Avatar_eye_Blacksunglasses` | Black Sunglasses | Black Rimless Sunglasses | EYE_10 | 1417 | 2 |
| 462 | `CASH_Avatar_eye_Revivalblown` | Simple wind brown sunglasses | Chic Man Sunglasses | EYE_12 | 1417 | 2 |
| 463 | `CASH_Avatar_eye_Revivalblack` | Simple wind black sunglasses | Simple Black Sunglasses | EYE_14 | 1417 | 2 |
| 464 | `CASH_Avatar_eye_Revivalgreen` | Simple wind green sunglasses | Fashionable Sunglasses | EYE_13 | 1417 | 2 |
| 465 | `CASH_Avatar_eye_Butler` | Butler Glasses | Butler Glasses | M_Butler_eye | 1417 | 2 |
| 466 | `Avatar_eye_Pinkglasses` | Pink framed glasses | Pink Rimmed Glasses | EYE_09 | 1417 | 1 |
| 467 | `Avatar_eye_Blackglasses` | Black framed glasses | Black Rimmed Glasses | EYE_15 | 1417 | 1 |
| 468 | `Avatar_eye_Blacksquaresunglasses` | Black Square Sunglasses | Black Square Sunglasses | EYE_03 | 1417 | 1 |
| 469 | `Avatar_eye_Greensunglasses` | Green Sunglasses | Green Sunglasses | EYE_05 | 1417 | 1 |
| 470 | `Avatar_eye_Rimlessglasses` | Rimless Sunglasses | Half-rimmed Glasses | EYE_16 | 1417 | 1 |
| 471 | `Avatar_eye_Studyglasses` | Honor student glasses | Nerd Glasses | EYE_06 | 1417 | 1 |
| 472 | `Avatar_eye_Bigsquareglasses` | Square glasses | Square Glasses | EYE_08 | 1417 | 1 |
| 473 | `Avatar_eye_Pincenez` | Nose glasses | Nose Glasses | EYE_07 | 1417 | 1 |
| 531 | `Avatar_eye_PirateBlack` | Black Pirate Eyepatch | Black Pirate Eye Patch | CASH_Avatar_eyepatch_b_Pirate | 1417 | 2 |
| 532 | `Avatar_eye_PirateRed` | Red Pirate Eyepatch | Red Pirate Eye Patch | CASH_Avatar_eyepatch_r_Pirate | 1417 | 2 |
| 533 | `Avatar_eye_PirateBlue` | Blue Pirate Eyepatch | Blue Pirate Eye Patch | CASH_Avatar_eyepatch_bl_Pirate | 1417 | 2 |
| 537 | `Avatar_eye_BatMask_01` | Black bat mask | Black Bat Mask | bat_mask_black | 1417 | 2 |
| 538 | `Avatar_eye_BatMask_02` | Red bat mask | Red Bat Mask | bat_mask_red | 1417 | 2 |
| 539 | `Avatar_eye_DevilMask_01` | Demon mask of darkness | Demon Mask of Darkness | devil_mask02 | 1417 | 2 |
| 540 | `Avatar_eye_DevilMask_02` | Demon mask of chaos | Demon Mask of Chaos | devil_mask | 1417 | 2 |
| 541 | `Avatar_eye_tenmask_r` | Red Tengu mask | Red Tengu Mask | samurai_tenmask_r | 1417 | 3 |
| 542 | `Avatar_eye_tenmask_y` | Yellow Tengu mask | Yellow Tengu Mask | samurai_tenmask_y | 1417 | 3 |
| 543 | `Avatar_eye_tenmask_b` | Blue Tengu mask | Blue Tengu Mask | samurai_tenmask_b | 1417 | 3 |
| 548 | `Avatar_eye_SantaEye` | Santa's eyebrow | Santa Eyebrows | Christmas_eye | 1417 | 2 |
| 549 | `Avatar_eye_SantaEye_R` | Santa's glasses | Santa Glasses | Christmas_glass | 1417 | 3 |
| 550 | `Avatar_eye_DeerNose` | Reindeer Red Nose | Deer Nose | EYE_17 | 1417 | 1 |
| 551 | `Avatar_eye_DeerNose_R` | Shining Reindeer Red Nose | Rudolph's Nose | deer_nose | 1417 | 3 |
| 558 | `Avatar_eye_Scouter_blue` | Blue Philosopher's eye | Blue Sage's Eye Patch | Hyenja_blueeye | 1417 | 2 |
| 559 | `Avatar_eye_Scouter_red` | Red Philosopher's eye | Red Sage's Eye Patch | Hyenja_redeye | 1417 | 2 |
| 568 | `Avatar_eye_Trainer_RedGoggle` | Clone Red Goggles | Red Trainer's Goggles | CloneTrainer_RedGoggles | 1417 | 2 |
| 569 | `Avatar_eye_Trainer_BlueGoggle` | Clone Blue Goggles | Blue Trainer's Goggles | CloneTrainer_BlueGoggles | 1417 | 2 |
| 834 | `Cash_test_eye` |  |  | EYE_01 | 1417 |  |
| 1306 | `Avatar_eye_SantaM_T2` | Red nose | Red Shining Nose | EYE_17 | 2417 | 1 |
| 1378 | `CASH_Avatar_eye_WarSchool_A_T2` | Combat uniforms Eyepatch | Combat School Uniform Eye Patch | Sailor_EyePatch | 2417 | 3 |
| 1379 | `CASH_Avatar_eye_WarSchool_B_T2` | Combat uniforms glasses | Combat School Uniform Glasses | Sailor_PinkGlasses | 2417 | 3 |
| 1451 | `Avatar_eye_SiverMask_T2` | Silver Mask | Silver Mask | EYE_11 | 2417 | 1 |
| 1452 | `Avatar_eye_BlackMask_T2` | Zorro Mask | Black Mask | EYE_04 | 2417 | 2 |
| 1453 | `Avatar_eye_NinjaTurtle_T2` | Turtle Mask | Ninja Turtles Mask | Ninja_line | 2417 | 2 |
| 1454 | `Avatar_eye_Cow_blackglass_T2` | Western black sunglasses | Black Sunglasses | Cow_blackglass | 2417 | 2 |
| 1455 | `Avatar_eye_Cow_brownglass_T2` | Western brown sunglasses | Brown Sunglasses | Cow_brownglass | 2417 | 2 |
| 1456 | `Avatar_eye_Cow_redglass_T2` | Western red sunglasses | Red Sunglasses | Cow_redglass | 2417 | 2 |
| 1457 | `Avatar_eye_School_glasses_T2` | Students glasses | Student Glasses | School_glass | 2417 | 2 |
| 1459 | `CASH_Avatar_eye_Gogle01_T2` | Goggles | Goggles | EYE_01 | 2417 | 2 |
| 1460 | `CASH_Avatar_eye_Brownsunglasses_T2` | Blue Sunglasses | Brown Rimless Sunglasses | EYE_02 | 2417 | 2 |
| 1461 | `CASH_Avatar_eye_Blacksunglasses_T2` | Black Sunglasses | Black Rimless Sunglasses | EYE_10 | 2417 | 1 |
| 1462 | `CASH_Avatar_eye_Revivalblown_T2` | Simple wind brown sunglasses | Chic Man Sunglasses | EYE_12 | 2417 | 2 |
| 1463 | `CASH_Avatar_eye_Revivalblack_T2` | Simple wind black sunglasses | Simple Black Sunglasses | EYE_14 | 2417 | 2 |
| 1464 | `CASH_Avatar_eye_Revivalgreen_T2` | Simple wind green sunglasses | Fashionable Sunglasses | EYE_13 | 2417 | 2 |
| 1465 | `CASH_Avatar_eye_Butler_T2` | Butler Glasses | Butler Glasses | M_Butler_eye | 2417 | 2 |
| 1466 | `Avatar_eye_Pinkglasses_T2` | Pink framed glasses | Pink Rimmed Glasses | EYE_09 | 2417 | 1 |
| 1467 | `Avatar_eye_Blackglasses_T2` | Black framed glasses | Black Rimmed Glasses | EYE_15 | 2417 | 1 |
| 1468 | `Avatar_eye_Blacksquaresunglasses_T2` | Black Square Sunglasses | Black Square Sunglasses | EYE_03 | 2417 | 1 |
| 1469 | `Avatar_eye_Greensunglasses_T2` | Green Sunglasses | Green Sunglasses | EYE_05 | 2417 | 1 |
| 1470 | `Avatar_eye_Rimlessglasses_T2` | Rimless Sunglasses | Half-rimmed Glasses | EYE_16 | 2417 | 1 |
| 1471 | `Avatar_eye_Studyglasses_T2` | Honor student glasses | Nerd Glasses | EYE_06 | 2417 | 1 |
| 1472 | `Avatar_eye_Bigsquareglasses_T2` | Square glasses | Square Glasses | EYE_08 | 2417 | 1 |
| 1473 | `Avatar_eye_Pincenez_T2` | Nose glasses | Nose Glasses | EYE_07 | 2417 | 1 |
| 1531 | `Avatar_eye_PirateBlack_T2` | Black Pirate Eyepatch | Black Pirate Eye Patch | CASH_Avatar_eyepatch_b_Pirate | 2417 | 2 |
| 1532 | `Avatar_eye_PirateRed_T2` | Red Pirate Eyepatch | Red Pirate Eye Patch | CASH_Avatar_eyepatch_r_Pirate | 2417 | 2 |
| 1533 | `Avatar_eye_PirateBlue_T2` | Blue Pirate Eyepatch | Blue Pirate Eye Patch | CASH_Avatar_eyepatch_bl_Pirate | 2417 | 2 |
| 1537 | `Avatar_eye_BatMask_01_T2` | Black bat mask | Black Bat Mask | bat_mask_black | 2417 | 2 |
| 1538 | `Avatar_eye_BatMask_02_T2` | Red bat mask | Red Bat Mask | bat_mask_red | 2417 | 2 |
| 1539 | `Avatar_eye_DevilMask_01_T2` | Demon mask of darkness | Demon Mask of Darkness | devil_mask02 | 2417 | 2 |
| 1540 | `Avatar_eye_DevilMask_02_T2` | Demon mask of chaos | Demon Mask of Chaos | devil_mask | 2417 | 2 |
| 1541 | `Avatar_eye_tenmask_r_T2` | Red Tengu mask | Red Tengu Mask | samurai_tenmask_r | 2417 | 3 |
| 1542 | `Avatar_eye_tenmask_y_T2` | Yellow Tengu mask | Yellow Tengu Mask | samurai_tenmask_y | 2417 | 3 |
| 1543 | `Avatar_eye_tenmask_b_T2` | Blue Tengu mask | Blue Tengu Mask | samurai_tenmask_b | 2417 | 3 |
| 1548 | `Avatar_eye_SantaEye_T2` | Santa's eyebrow | Santa Eyebrows | Christmas_eye | 2417 | 2 |
| 1549 | `Avatar_eye_SantaEye_R_T2` | Santa's glasses | Santa Glasses | Christmas_glass | 2417 | 3 |
| 1550 | `Avatar_eye_DeerNose_T2` | Reindeer Red Nose | Deer Nose | EYE_17 | 2417 | 1 |
| 1551 | `Avatar_eye_DeerNose_R_T2` | Shining Reindeer Red Nose | Rudolph's Nose | deer_nose | 2417 | 3 |
| 1558 | `Avatar_eye_Scouter_blue_T2` | Blue Philosopher's eye | Blue Sage's Eye Patch | Hyenja_blueeye | 2417 | 2 |
| 1559 | `Avatar_eye_Scouter_red_T2` | Red Philosopher's eye | Red Sage's Eye Patch | Hyenja_redeye | 2417 | 2 |
| 1568 | `Avatar_eye_Trainer_RedGoggle_T2` | Clone Red Goggles | Red Trainer's Goggles | CloneTrainer_RedGoggles | 2417 | 2 |
| 1569 | `Avatar_eye_Trainer_BlueGoggle_T2` | Clone Blue Goggles | Blue Trainer's Goggles | CloneTrainer_BlueGoggles | 2417 | 2 |

## Slot: Wajah (face) (49 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 50 | `CASH_Avatar_face_PunkM` | Punk Mask | Punker Mask | Punk_mask | 1418 | 2 |
| 90 | `CASH_Avatar_face_MummyM` | Mummy Mask | Mummy Mask | MOUSE_05 | 1418 | 2 |
| 253 | `Avatar_face_beginner` | Beginner's Kai Sticker | Beginner's Kai Sticker | KaiSticker_beginner | 1418 | 1 |
| 254 | `Avatar_face_Junior` | Junior's Kai Sticker | Junior's Kai Sticker | KaiSticker_junior | 1418 | 1 |
| 439 | `CASH_Avatar_face_Gasmask` | Gas Mask | Gas Mask | MOUSE_01 | 1418 | 2 |
| 440 | `CASH_Avatar_face_PierrorMask` | Clown mask | Pierrot Mask | Avatar_PierrorMask | 1418 | 2 |
| 444 | `Avatar_face_RobberMask` | Red Mask | Red Burglar's Mask | Avatar_RobberMask | 1418 | 2 |
| 445 | `Avatar_face_RobberMask002` | Black Mask | Black Burglar's Mask | Avatar_RobberMask002 | 1418 | 2 |
| 446 | `Avatar_face_starmask` | Star Mask | Black Star Mask | Cow_starmask | 1418 | 2 |
| 447 | `Avatar_face_firemask` | Fire Mask | Fire Bird Mask | Cow_firemask | 1418 | 2 |
| 448 | `Avatar_face_bluemask` | Blue Mask | Blue Check Mask | Cow_bluemask | 1418 | 2 |
| 544 | `Avatar_eye_foxmask` | Fox mask | Fox Mask | samurai_foxmask | 1418 | 3 |
| 552 | `Avatar_eye_Christmas_beard` | Santa's beard | Santa Beard | Christmas_beard | 1418 | 2 |
| 570 | `Avatar_face_Trainer_01` | Clone Sticker (Sea Urchin) | Clone Sticker (Sea Urchin) | CloneTrainer_face_SeaUrchin | 1418 | 2 |
| 571 | `Avatar_face_Trainer_02` | Clone Sticker (Sky Mushroom) | Clone Sticker (Sky Mushroom) | CloneTrainer_face_mushroom | 1418 | 2 |
| 601 | `Avatar_face_Sticker_Star01` | Tattoo sticker of love | Star Tatoo Sticker of Love | CupidBox_StarTattoo | 1418 | 1 |
| 602 | `Avatar_face_Sticker_Band01` | Sweet Honey Band | Sweet Honey Bandaid | CupidBox_HoneyBand | 1418 | 1 |
| 603 | `Avatar_face_Sticker_Cristal01` | Heart Paint | Eternal Vows Crystal | CupidBox_VowCrystal | 1418 | 1 |
| 605 | `Avatar_face_Sticker_Guild01` | Cross Sticker | Symbol of Unity | FaceSticker_Guild01 | 1418 | 1 |
| 606 | `Avatar_face_Sticker_Guild02` | Shield Sticker | Sticker of Unity | FaceSticker_Guild02 | 1418 | 1 |
| 607 | `Avatar_face_KaiSticker` | Kai paint | Kai's Token | KaiSticker | 1418 | 1 |
| 610 | `Avatar_face_Sticker_Blion01` | Blion Sticker | Birthday Perty Hat Brion Sticker | Birth_blion | 1418 | 1 |
| 611 | `Avatar_face_Sticker_Kabang01` | Carbuncle Sticker | Birthday Perty Hat Carbuncle Sticker | Birth_kabang | 1418 | 1 |
| 840 | `Cash_test_mouse` |  |  | MOUSE_01 | 1418 |  |
| 1050 | `CASH_Avatar_face_PunkM_T2` | Punk Mask | Punker Mask | Punk_mask | 2418 | 2 |
| 1090 | `CASH_Avatar_face_MummyM_T2` | Mummy Mask | Mummy Mask | MOUSE_05 | 2418 | 2 |
| 1253 | `Avatar_face_beginner_T2` | Beginner's Kai Sticker | Beginner's Kai Sticker | KaiSticker_beginner | 2418 | 1 |
| 1254 | `Avatar_face_Junior_T2` | Junior's Kai Sticker | Junior's Kai Sticker | KaiSticker_junior | 2418 | 1 |
| 1439 | `CASH_Avatar_face_Gasmask_T2` | Gas Mask | Gas Mask | MOUSE_01 | 2418 | 2 |
| 1440 | `CASH_Avatar_face_PierrorMask_T2` | Clown mask | Pierrot Mask | Avatar_PierrorMask | 2418 | 2 |
| 1444 | `Avatar_face_RobberMask_T2` | Red Mask | Red Burglar's Mask | Avatar_RobberMask | 2418 | 2 |
| 1445 | `Avatar_face_RobberMask002_T2` | Black Mask | Black Burglar's Mask | Avatar_RobberMask002 | 2418 | 2 |
| 1446 | `Avatar_face_starmask_T2` | Star Mask | Black Star Mask | Cow_starmask | 2418 | 2 |
| 1447 | `Avatar_face_firemask_T2` | Fire Mask | Fire Bird Mask | Cow_firemask | 2418 | 2 |
| 1448 | `Avatar_face_bluemask_T2` | Blue Mask | Blue Check Mask | Cow_bluemask | 2418 | 2 |
| 1544 | `Avatar_eye_foxmask_T2` | Fox mask | Fox Mask | samurai_foxmask | 2418 | 3 |
| 1552 | `Avatar_eye_Christmas_beard_T2` | Santa's beard | Santa Beard | Christmas_beard | 2418 | 2 |
| 1570 | `Avatar_face_Trainer_01_T2` | Clone Sticker (Sea Urchin) | Clone Sticker (Sea Urchin) | CloneTrainer_face_SeaUrchin | 2418 | 2 |
| 1571 | `Avatar_face_Trainer_02_T2` | Clone Sticker (Sky Mushroom) | Clone Sticker (Sky Mushroom) | CloneTrainer_face_mushroom | 2418 | 2 |
| 1599 | `CASH_Avatar_face_SB_Sticker_01` | Rugby Ball Sticker | Football Sticker | SuperBall_Sticker_01 | 2418 | 1 |
| 1600 | `CASH_Avatar_face_SB_Sticker_02` | Touchdown Sticker | Touchdown Sticker | SuperBall_Sticker_02 | 2418 | 1 |
| 1601 | `Avatar_face_Sticker_Star01_T2` | Tattoo sticker of love | Star Tatoo Sticker of Love | CupidBox_StarTattoo | 2418 | 1 |
| 1602 | `Avatar_face_Sticker_Band01_T2` | Sweet Honey Band | Sweet Honey Bandaid | CupidBox_HoneyBand | 2418 | 1 |
| 1603 | `Avatar_face_Sticker_Cristal01_T2` | Heart Paint | Eternal Vows Crystal | CupidBox_VowCrystal | 2418 | 1 |
| 1605 | `Avatar_face_Sticker_Guild01_T2` | Cross Sticker | Symbol of Unity | FaceSticker_Guild01 | 2418 | 1 |
| 1606 | `Avatar_face_Sticker_Guild02_T2` | Shield Sticker | Sticker of Unity | FaceSticker_Guild02 | 2418 | 1 |
| 1607 | `Avatar_face_KaiSticker_T2` | Kai paint | Kai's Token | KaiSticker | 2418 | 1 |
| 1610 | `Avatar_face_Sticker_Blion01_T2` | Blion Sticker | Birthday Perty Hat Carbuncle Sticker | Birth_blion | 2418 | 1 |
| 1611 | `Avatar_face_Sticker_Kabang01_T2` | Carbuncle Sticker | Birthday Perty Hat Brion Sticker | Birth_kabang | 2418 | 1 |

## Slot: Wajah (face, test) (1 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 833 | `Cash_test_face` |  |  | FACE_10 | 1419 |  |

## Slot: Rambut (hair) (139 item)

| content | ITEM_ID | Nama Indonesia | Nama Inggris | Resource | Tipe | Grade |
|---:|---|---|---|---|---:|---:|
| 215 | `Avatar_Kuru_hair_M` | Kuroneko Hair | Kuroneko Hair | Kuru_hair_M | 1420 | 1 |
| 394 | `CASH_Avatar_hair_SportM` | Short Hair (Male) | Sports Hair (M) | Sport_hair | 1420 | 1 |
| 395 | `CASH_Avatar_hair_BagagiM` | Bobbed Hair (Male) | Bowl Cut (M) | hair_bagagi | 1420 | 1 |
| 396 | `CASH_Avatar_hair_ChickenM` | Mohawk Hair (Male) | Mohawk (M) | Chicken_hair | 1420 | 1 |
| 397 | `CASH_Avatar_hair_AproM` | Afro Hair (Male) | Afro (M) | Hair_Apro | 1420 | 1 |
| 398 | `CASH_Avatar_helmet_GainW` | Fashion Bob hairstyle (female) | Idol Hair (F) | W_gain_helmet | 1420 | 1 |
| 399 | `CASH_Avatar_helmet_PtW` | Cute pony tail hair (female) | Ponytail (F) | W_pt_helmet | 1420 | 1 |
| 400 | `CASH_Avatar_helmet_TtW` | Twin pony tail hair (female) | Twintail (F) | W_tt_helmet | 1420 | 1 |
| 505 | `CASH_Avatar_hair_Type_A_01` | Hair A - A Tipe | Hair A - A Type | HAIR_F_00 | 1420 | 1 |
| 506 | `CASH_Avatar_hair_Type_A_02` | Hair A - B Tipe | Hair A - B Type | HAIR_F_01 | 1420 | 1 |
| 507 | `CASH_Avatar_hair_Type_A_03` | Hair A - C Tipe | Hair A - C Type | HAIR_F_02 | 1420 | 1 |
| 508 | `CASH_Avatar_hair_Type_A_04` | Hair A - D Tipe | Hair A - D Type | HAIR_F_03 | 1420 | 1 |
| 509 | `CASH_Avatar_hair_Type_A_05` | Hair A - E Tipe | Hair A - E Type | HAIR_F_04 | 1420 | 1 |
| 510 | `CASH_Avatar_hair_Type_A_06` | Hair A - F Tipe | Hair A - F Type | HAIR_F_05 | 1420 | 1 |
| 511 | `CASH_Avatar_hair_Type_B_01` | Hair B - A Tipe | Hair B - A Type | HAIR_A_00 | 1420 | 1 |
| 512 | `CASH_Avatar_hair_Type_B_02` | Hair B - B Tipe | Hair B - B Type | HAIR_A_01 | 1420 | 1 |
| 513 | `CASH_Avatar_hair_Type_B_03` | Hair B - C Tipe | Hair B - C Type | HAIR_A_02 | 1420 | 1 |
| 514 | `CASH_Avatar_hair_Type_B_04` | Hair B - D Tipe | Hair B - D Type | HAIR_A_03 | 1420 | 1 |
| 515 | `CASH_Avatar_hair_Type_B_05` | Hair B - E Tipe | Hair B - E Type | HAIR_A_04 | 1420 | 1 |
| 516 | `CASH_Avatar_hair_Type_B_06` | Hair B - F Tipe | Hair B - F Type | HAIR_A_05 | 1420 | 1 |
| 517 | `CASH_Avatar_hair_Type_C_01` | Hair C - A Tipe | Hair C - A Type | HAIR_E_00 | 1420 | 1 |
| 518 | `CASH_Avatar_hair_Type_C_02` | Hair C - B Tipe | Hair C - B Type | HAIR_E_01 | 1420 | 1 |
| 519 | `CASH_Avatar_hair_Type_C_03` | Hair C - C Tipe | Hair C - C Type | HAIR_E_02 | 1420 | 1 |
| 520 | `CASH_Avatar_hair_Type_C_04` | Hair C - D Tipe | Hair C - D Type | HAIR_E_03 | 1420 | 1 |
| 521 | `CASH_Avatar_hair_Type_C_05` | Hair C - E Tipe | Hair C - E Type | HAIR_E_04 | 1420 | 1 |
| 522 | `CASH_Avatar_hair_Type_C_06` | Hair C - F Tipe | Hair C - F Type | HAIR_E_05 | 1420 | 1 |
| 523 | `CASH_Avatar_hair_Type_D_01` | Hair D - A Tipe | Hair D - A Type | HAIR_C_00 | 1420 | 1 |
| 524 | `CASH_Avatar_hair_Type_D_02` | Hair D - B Tipe | Hair D - B Type | HAIR_C_01 | 1420 | 1 |
| 525 | `CASH_Avatar_hair_Type_D_03` | Hair D - C Tipe | Hair D - C Type | HAIR_C_02 | 1420 | 1 |
| 526 | `CASH_Avatar_hair_Type_D_04` | Hair D - D Tipe | Hair D - D Type | HAIR_C_03 | 1420 | 1 |
| 527 | `CASH_Avatar_hair_Type_D_05` | Hair D - E Tipe | Hair D - E Type | HAIR_C_04 | 1420 | 1 |
| 528 | `CASH_Avatar_hair_Type_D_06` | Hair D - F Tipe | Hair D - F Type | HAIR_C_05 | 1420 | 1 |
| 564 | `CASH_Avatar_hair_MaidBlondW` | Maid Hair | Blonde Maid Hair | CASH_Maid_hair_M | 1420 | 2 |
| 579 | `CASH_Avatar_hair_Type_E_01` | Hair E - A Tipe | Hair E - A Type | HAIR_G_00 | 1420 | 1 |
| 580 | `CASH_Avatar_hair_Type_E_02` | Hair E - B Tipe | Hair E - B Type | HAIR_G_01 | 1420 | 1 |
| 581 | `CASH_Avatar_hair_Type_E_03` | Hair E - C Tipe | Hair E - C Type | HAIR_G_02 | 1420 | 1 |
| 582 | `CASH_Avatar_hair_Type_E_04` | Hair E - D Tipe | Hair E - D Type | HAIR_G_03 | 1420 | 1 |
| 583 | `CASH_Avatar_hair_Type_E_05` | Hair E - E Tipe | Hair E - E Type | HAIR_G_04 | 1420 | 1 |
| 584 | `CASH_Avatar_hair_Type_E_06` | Hair E - F Tipe | Hair E - F Type | HAIR_G_05 | 1420 | 1 |
| 585 | `CASH_Avatar_hair_Type_F_01` | Hair F - A Tipe | Hair F - A Type | HAIR_H_00 | 1420 | 1 |
| 586 | `CASH_Avatar_hair_Type_F_02` | Hair F - B Tipe | Hair F - B Type | HAIR_H_01 | 1420 | 1 |
| 587 | `CASH_Avatar_hair_Type_F_03` | Hair F - C Tipe | Hair F - C Type | HAIR_H_02 | 1420 | 1 |
| 588 | `CASH_Avatar_hair_Type_F_04` | Hair F - D Tipe | Hair F - D Type | HAIR_H_03 | 1420 | 1 |
| 589 | `CASH_Avatar_hair_Type_F_05` | Hair F - E Tipe | Hair F - E Type | HAIR_H_04 | 1420 | 1 |
| 590 | `CASH_Avatar_hair_Type_F_06` | Hair F - F Tipe | Hair F - F Type | HAIR_H_05 | 1420 | 1 |
| 591 | `CASH_Avatar_hair_Type_G_01` | Hair G - A Tipe | Hair G - A Type | HAIR_I_00 | 1420 | 1 |
| 592 | `CASH_Avatar_hair_Type_G_02` | Hair G - B Tipe | Hair G - B Type | HAIR_I_01 | 1420 | 1 |
| 593 | `CASH_Avatar_hair_Type_G_03` | Hair G - C Tipe | Hair G - C Type | HAIR_I_02 | 1420 | 1 |
| 594 | `CASH_Avatar_hair_Type_G_04` | Hair G - D Tipe | Hair G - D Type | HAIR_I_03 | 1420 | 1 |
| 595 | `CASH_Avatar_hair_Type_G_05` | Hair G - E Tipe | Hair G - E Type | HAIR_I_04 | 1420 | 1 |
| 596 | `CASH_Avatar_hair_Type_G_06` | Hair G - F Tipe | Hair G - F Type | HAIR_I_05 | 1420 | 1 |
| 618 | `CASH_Avatar_hair_Type_H_01` | Hair H - A Tipe | Hair H - A Type | HAIR_J_00 | 1420 | 1 |
| 619 | `CASH_Avatar_hair_Type_H_02` | Hair H - B Tipe | Hair H - B Type | HAIR_J_01 | 1420 | 1 |
| 620 | `CASH_Avatar_hair_Type_H_03` | Hair H - C Tipe | Hair H - C Type | HAIR_J_02 | 1420 | 1 |
| 621 | `CASH_Avatar_hair_Type_H_04` | Hair H - D Tipe | Hair H - D Type | HAIR_J_03 | 1420 | 1 |
| 622 | `CASH_Avatar_hair_Type_H_05` | Hair H - E Tipe | Hair H - E Type | HAIR_J_04 | 1420 | 1 |
| 623 | `CASH_Avatar_hair_Type_H_06` | Hair H - F Tipe | Hair H - F Type | HAIR_J_05 | 1420 | 1 |
| 624 | `CASH_Avatar_hair_Type_I_01` | Hair I - A Tipe | Hair I - A Type | HAIR_D_00 | 1420 | 1 |
| 625 | `CASH_Avatar_hair_Type_I_02` | Hair I - B Tipe | Hair I - B Type | HAIR_D_01 | 1420 | 1 |
| 626 | `CASH_Avatar_hair_Type_I_03` | Hair I - C Tipe | Hair I - C Type | HAIR_D_02 | 1420 | 1 |
| 627 | `CASH_Avatar_hair_Type_I_04` | Hair I - D Tipe | Hair I - D Type | HAIR_D_03 | 1420 | 1 |
| 628 | `CASH_Avatar_hair_Type_I_05` | Hair I - E Tipe | Hair I - E Type | HAIR_D_04 | 1420 | 1 |
| 629 | `CASH_Avatar_hair_Type_I_06` | Hair I - F Tipe | Hair I - F Type | HAIR_D_05 | 1420 | 1 |
| 630 | `CASH_Avatar_hair_Type_J_01` | Hair J - A Tipe | Hair J - A Type | HAIR_B_00 | 1420 | 1 |
| 631 | `CASH_Avatar_hair_Type_J_02` | Hair J - B Tipe | Hair J - B Type | HAIR_B_01 | 1420 | 1 |
| 632 | `CASH_Avatar_hair_Type_J_03` | Hair J - C Tipe | Hair J - C Type | HAIR_B_02 | 1420 | 1 |
| 633 | `CASH_Avatar_hair_Type_J_04` | Hair J - D Tipe | Hair J - D Type | HAIR_B_03 | 1420 | 1 |
| 634 | `CASH_Avatar_hair_Type_J_05` | Hair J - E Tipe | Hair J - E Type | HAIR_B_04 | 1420 | 1 |
| 635 | `CASH_Avatar_hair_Type_J_06` | Hair J - F Tipe | Hair J - F Type | HAIR_B_05 | 1420 | 1 |
| 831 | `Cash_test_hair` |  |  | HAIR_G_05 | 1420 |  |
| 1215 | `Avatar_Kuru_hair_M_T2` | Kuroneko Hair | Kuroneko Hair | Kuru_hair_M | 1420 | 1 |
| 1394 | `CASH_Avatar_hair_SportM_T2` | Short Hair (Male) | Sports Hair (M) | Sport_hair | 1420 | 1 |
| 1395 | `CASH_Avatar_hair_BagagiM_T2` | Bobbed Hair (Male) | Bowl Cut (M) | hair_bagagi | 1420 | 1 |
| 1396 | `CASH_Avatar_hair_ChickenM_T2` | Mohawk Hair (Male) | Mohawk (M) | Chicken_hair | 1420 | 1 |
| 1397 | `CASH_Avatar_hair_AproM_T2` | Afro Hair (Male) | Afro (M) | Hair_Apro | 1420 | 1 |
| 1398 | `CASH_Avatar_helmet_GainW_T2` | Fashion Bob hairstyle (female) | Idol Hair (F) | W_gain_helmet | 1420 | 1 |
| 1399 | `CASH_Avatar_helmet_PtW_T2` | Cute pony tail hair (female) | Ponytail (F) | W_pt_helmet | 1420 | 1 |
| 1400 | `CASH_Avatar_helmet_TtW_T2` | Twin pony tail hair (female) | Twintail (F) | W_tt_helmet | 1420 | 1 |
| 1505 | `CASH_Avatar_hair_Type_A_01_T2` | Hair A - A Tipe | Hair A - A Type | HAIR_F_00 | 2420 | 1 |
| 1506 | `CASH_Avatar_hair_Type_A_02_T2` | Hair A - B Tipe | Hair A - B Type | HAIR_F_01 | 2420 | 1 |
| 1507 | `CASH_Avatar_hair_Type_A_03_T2` | Hair A - C Tipe | Hair A - C Type | HAIR_F_02 | 2420 | 1 |
| 1508 | `CASH_Avatar_hair_Type_A_04_T2` | Hair A - D Tipe | Hair A - D Type | HAIR_F_03 | 2420 | 1 |
| 1509 | `CASH_Avatar_hair_Type_A_05_T2` | Hair A - E Tipe | Hair A - E Type | HAIR_F_04 | 2420 | 1 |
| 1510 | `CASH_Avatar_hair_Type_A_06_T2` | Hair A - F Tipe | Hair A - F Type | HAIR_F_05 | 2420 | 1 |
| 1511 | `CASH_Avatar_hair_Type_B_01_T2` | Hair B - A Tipe | Hair B - A Type | HAIR_A_00 | 2420 | 1 |
| 1512 | `CASH_Avatar_hair_Type_B_02_T2` | Hair B - B Tipe | Hair B - B Type | HAIR_A_01 | 2420 | 1 |
| 1513 | `CASH_Avatar_hair_Type_B_03_T2` | Hair B - C Tipe | Hair B - C Type | HAIR_A_02 | 2420 | 1 |
| 1514 | `CASH_Avatar_hair_Type_B_04_T2` | Hair B - D Tipe | Hair B - D Type | HAIR_A_03 | 2420 | 1 |
| 1515 | `CASH_Avatar_hair_Type_B_05_T2` | Hair B - E Tipe | Hair B - E Type | HAIR_A_04 | 2420 | 1 |
| 1516 | `CASH_Avatar_hair_Type_B_06_T2` | Hair B - F Tipe | Hair B - F Type | HAIR_A_05 | 2420 | 1 |
| 1517 | `CASH_Avatar_hair_Type_C_01_T2` | Hair C - A Tipe | Hair C - A Type | HAIR_E_00 | 2420 | 1 |
| 1518 | `CASH_Avatar_hair_Type_C_02_T2` | Hair C - B Tipe | Hair C - B Type | HAIR_E_01 | 2420 | 1 |
| 1519 | `CASH_Avatar_hair_Type_C_03_T2` | Hair C - C Tipe | Hair C - C Type | HAIR_E_02 | 2420 | 1 |
| 1520 | `CASH_Avatar_hair_Type_C_04_T2` | Hair C - D Tipe | Hair C - D Type | HAIR_E_03 | 2420 | 1 |
| 1521 | `CASH_Avatar_hair_Type_C_05_T2` | Hair C - E Tipe | Hair C - E Type | HAIR_E_04 | 2420 | 1 |
| 1522 | `CASH_Avatar_hair_Type_C_06_T2` | Hair C - F Tipe | Hair C - F Type | HAIR_E_05 | 2420 | 1 |
| 1523 | `CASH_Avatar_hair_Type_D_01_T2` | Hair D - A Tipe | Hair D - A Type | HAIR_C_00 | 2420 | 1 |
| 1524 | `CASH_Avatar_hair_Type_D_02_T2` | Hair D - B Tipe | Hair D - B Type | HAIR_C_01 | 2420 | 1 |
| 1525 | `CASH_Avatar_hair_Type_D_03_T2` | Hair D - C Tipe | Hair D - C Type | HAIR_C_02 | 2420 | 1 |
| 1526 | `CASH_Avatar_hair_Type_D_04_T2` | Hair D - D Tipe | Hair D - D Type | HAIR_C_03 | 2420 | 1 |
| 1527 | `CASH_Avatar_hair_Type_D_05_T2` | Hair D - E Tipe | Hair D - E Type | HAIR_C_04 | 2420 | 1 |
| 1528 | `CASH_Avatar_hair_Type_D_06_T2` | Hair D - F Tipe | Hair D - F Type | HAIR_C_05 | 2420 | 1 |
| 1564 | `CASH_Avatar_hair_MaidBlondW_T2` | Maid Hair | Blonde Maid Hair | CASH_Maid_hair_M | 2420 | 2 |
| 1579 | `CASH_Avatar_hair_Type_E_01_T2` | Hair E - A Tipe | Hair E - A Type | HAIR_G_00 | 2420 | 1 |
| 1580 | `CASH_Avatar_hair_Type_E_02_T2` | Hair E - B Tipe | Hair E - B Type | HAIR_G_01 | 2420 | 1 |
| 1581 | `CASH_Avatar_hair_Type_E_03_T2` | Hair E - C Tipe | Hair E - C Type | HAIR_G_02 | 2420 | 1 |
| 1582 | `CASH_Avatar_hair_Type_E_04_T2` | Hair E - D Tipe | Hair E - D Type | HAIR_G_03 | 2420 | 1 |
| 1583 | `CASH_Avatar_hair_Type_E_05_T2` | Hair E - E Tipe | Hair E - E Type | HAIR_G_04 | 2420 | 1 |
| 1584 | `CASH_Avatar_hair_Type_E_06_T2` | Hair E - F Tipe | Hair E - F Type | HAIR_G_05 | 2420 | 1 |
| 1585 | `CASH_Avatar_hair_Type_F_01_T2` | Hair F - A Tipe | Hair F - A Type | HAIR_H_00 | 2420 | 1 |
| 1586 | `CASH_Avatar_hair_Type_F_02_T2` | Hair F - B Tipe | Hair F - B Type | HAIR_H_01 | 2420 | 1 |
| 1587 | `CASH_Avatar_hair_Type_F_03_T2` | Hair F - C Tipe | Hair F - C Type | HAIR_H_02 | 2420 | 1 |
| 1588 | `CASH_Avatar_hair_Type_F_04_T2` | Hair F - D Tipe | Hair F - D Type | HAIR_H_03 | 2420 | 1 |
| 1589 | `CASH_Avatar_hair_Type_F_05_T2` | Hair F - E Tipe | Hair F - E Type | HAIR_H_04 | 2420 | 1 |
| 1590 | `CASH_Avatar_hair_Type_F_06_T2` | Hair F - F Tipe | Hair F - F Type | HAIR_H_05 | 2420 | 1 |
| 1591 | `CASH_Avatar_hair_Type_G_01_T2` | Hair G - A Tipe | Hair G - A Type | HAIR_I_00 | 2420 | 1 |
| 1592 | `CASH_Avatar_hair_Type_G_02_T2` | Hair G - B Tipe | Hair G - B Type | HAIR_I_01 | 2420 | 1 |
| 1593 | `CASH_Avatar_hair_Type_G_03_T2` | Hair G - C Tipe | Hair G - C Type | HAIR_I_02 | 2420 | 1 |
| 1594 | `CASH_Avatar_hair_Type_G_04_T2` | Hair G - D Tipe | Hair G - D Type | HAIR_I_03 | 2420 | 1 |
| 1595 | `CASH_Avatar_hair_Type_G_05_T2` | Hair G - E Tipe | Hair G - E Type | HAIR_I_04 | 2420 | 1 |
| 1596 | `CASH_Avatar_hair_Type_G_06_T2` | Hair G - F Tipe | Hair G - F Type | HAIR_I_05 | 2420 | 1 |
| 1618 | `CASH_Avatar_hair_Type_H_01_T2` | Hair H - A Tipe | Hair H - A Type | HAIR_J_00 | 2420 | 1 |
| 1619 | `CASH_Avatar_hair_Type_H_02_T2` | Hair H - B Tipe | Hair H - B Type | HAIR_J_01 | 2420 | 1 |
| 1620 | `CASH_Avatar_hair_Type_H_03_T2` | Hair H - C Tipe | Hair H - C Type | HAIR_J_02 | 2420 | 1 |
| 1621 | `CASH_Avatar_hair_Type_H_04_T2` | Hair H - D Tipe | Hair H - D Type | HAIR_J_03 | 2420 | 1 |
| 1622 | `CASH_Avatar_hair_Type_H_05_T2` | Hair H - E Tipe | Hair H - E Type | HAIR_J_04 | 2420 | 1 |
| 1623 | `CASH_Avatar_hair_Type_H_06_T2` | Hair H - F Tipe | Hair H - F Type | HAIR_J_05 | 2420 | 1 |
| 1624 | `CASH_Avatar_hair_Type_I_01_T2` | Hair I - A Tipe | Hair I - A Type | HAIR_D_00 | 2420 | 1 |
| 1625 | `CASH_Avatar_hair_Type_I_02_T2` | Hair I - B Tipe | Hair I - B Type | HAIR_D_01 | 2420 | 1 |
| 1626 | `CASH_Avatar_hair_Type_I_03_T2` | Hair I - C Tipe | Hair I - C Type | HAIR_D_02 | 2420 | 1 |
| 1627 | `CASH_Avatar_hair_Type_I_04_T2` | Hair I - D Tipe | Hair I - D Type | HAIR_D_03 | 2420 | 1 |
| 1628 | `CASH_Avatar_hair_Type_I_05_T2` | Hair I - E Tipe | Hair I - E Type | HAIR_D_04 | 2420 | 1 |
| 1629 | `CASH_Avatar_hair_Type_I_06_T2` | Hair I - F Tipe | Hair I - F Type | HAIR_D_05 | 2420 | 1 |
| 1630 | `CASH_Avatar_hair_Type_J_01_T2` | Hair J - A Tipe | Hair J - A Type | HAIR_B_00 | 2420 | 1 |
| 1631 | `CASH_Avatar_hair_Type_J_02_T2` | Hair J - B Tipe | Hair J - B Type | HAIR_B_01 | 2420 | 1 |
| 1632 | `CASH_Avatar_hair_Type_J_03_T2` | Hair J - C Tipe | Hair J - C Type | HAIR_B_02 | 2420 | 1 |
| 1633 | `CASH_Avatar_hair_Type_J_04_T2` | Hair J - D Tipe | Hair J - D Type | HAIR_B_03 | 2420 | 1 |
| 1634 | `CASH_Avatar_hair_Type_J_05_T2` | Hair J - E Tipe | Hair J - E Type | HAIR_B_04 | 2420 | 1 |
| 1635 | `CASH_Avatar_hair_Type_J_06_T2` | Hair J - F Tipe | Hair J - F Type | HAIR_B_05 | 2420 | 1 |

## Cara verifikasi ulang

```sh
python3 -B tools/catalog-gen/catalog_query.py --type 3 --name ARIEL --limit 100
python3 -B tools/catalog-gen/catalog_query.py --name AVATARWP --limit 1000
node -r ts-node/register/transpile-only tools/research/xtb-inspect.ts data/catalog/tables/data/heva_costume_id.xtb --rows 3 --from 815
```
