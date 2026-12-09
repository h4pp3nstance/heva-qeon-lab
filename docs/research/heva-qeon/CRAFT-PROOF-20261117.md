# Bukti craft 100% sukses — Golden Arousal Shot [E] → [S] (17 Nov 2026)

Eksperimen exhaustive (bukan sampel): **15.000 transaksi [E] → [S]** dari sesi
rekaman. Capture: `captures/sesi-referensi.pcap` (sesi 1,
[E]→[D]) dan `captures/sesi-referensi.pcap` (sesi 2,
[D]→[C]→[B]→[A]→[S]) + file `.meta.txt` masing-masing.
Verifikasi tas: `/proc/<pid>/mem` read-only. Verifikasi gold: frame wallet S2C `0x51` (`00 01 0a 00 <u32 gold>`, absolute).

## Aturan resep (tabel `heva_product.xtb`, kolom identik Qeon & pembanding)

| Resep | Ubah | Rate | Fee (terukur, lihat §4) |
|---|---|---|---|
| `ma_Amp_cri1` | 2× [E] → 1× [D] | 100% | 10/craft |
| `ma_Amp_cri2` | 2× [D] → 1× [C] | 100% | 20/craft |
| `ma_Amp_cri3` | 2× [C] → 1× [B] | 100% | 20/craft |
| `ma_Amp_cri4` | 2× [B] → 1× [A] | 100% | 40/craft |
| `ma_Amp_cri5` | 2× [A] → 1× [S] | 100% | 60/craft |

Fee tidak ada di tabel client (wiki sudah mencatat ini); angka di atas diukur dari delta wallet absolut di wire — lihat §4. Kolom `c12` "extra rate" (25 ⇒ 2,5% di [E]→[D]) **tidak terwujud** sebagai grant apa pun pada 14.530 craft (0 grant di luar hasil resep; batas atas 95% ≈ 3/14.530 ≈ 0,021% per craft, aturan rule-of-three).

## 1. Rumus per tier

Untuk input `n` (item genap/ganjil):

```
crafts(n) = ⌊n / 2⌋          (multi craft memproses 1 stack input per klik, maks 5.000)
hasil(n)  = ⌊n / 2⌋          (output resep = crafts, 1 item per craft)
sisa(n)   = n mod 2          (tetap di tas)
fee(n)    = ⌊n / 2⌋ × fee_per_craft(resep)
```

## 2. Hitungan rantai lengkap (input 15.000 [E])

| Tier | Input n | ⌊n/2⌋ = output | Sisa n mod 2 | Crafts kumulatif |
|---|---|---|---|---|
| [E]→[D] | 15.000 | **7.500** | 0 | 7.500 |
| [D]→[C] | 7.500 | **3.750** | 0 | 11.250 |
| [C]→[B] | 3.750 | **1.875** | 0 | 13.125 |
| [B]→[A] | 1.875 | **937** | **1** ← sisa [B] | 14.062 |
| [A]→[S] | 937 | **468** | **1** ← sisa [A] | 14.530 |

Identitas ringkas: `[S] = ⌊15000/32⌋ = ⌊468,75⌋ = 468`; `[B] sisa = 1`, `[A] sisa = 1` — persis yang terbaca di tas (`[S] ×468` slot 17, `[A] ×1` slot 16, `[B] ×1` slot 15), dan persis "hitungan ganjil" yang diklaim.

Cek bonus/kurang per tier: `bonus = terukur − ⌊n/2⌋`, `kurang = ⌊n/2⌋ − terukur` — **0 semua tier** (D 7.500 = 7.500; C 3.750; B 1.875; A 937; S 468).

## 3. Rekonsiliasi gold (buku tertutup)

```
fee_total = 7.500×10 + 3.750×20 + 1.875×20 + 937×40 + 468×60
          = 75.000 + 75.000 + 37.500 + 37.480 + 28.080
          = 253.060
gold_akhir = gold_awal − fee_total = 17.358.660 − 253.060 = 17.105.600  ✓ (frame wallet terakhir)
```

Jejak wallet absolut di wire (semua terekam):

```
17.358.660  → (sesi 1: −25.000 ×3 klik) → 17.333.660 → 17.308.660 → 17.283.660
            → (sesi 2: klik 1 D→C)  −50.000 → 17.233.660
            → (sesi 2: klik 2 D→C)  −25.000 → 17.208.660
            → (sesi 2: klik 3 C→B)  −37.500 → 17.171.160
            → (sesi 2: klik 4 B→A)  −37.480 → 17.133.680
            → (sesi 2: klik 5 A→S)  −28.080 → 17.105.600
```

Setiap delta persis `crafts × fee_per_craft` — tidak ada potongan lain, tidak ada pengembalian, tidak ada bonus gold.

Verifikasi fee per klik (dari jumlah craft × fee resep): D→C klik 1 (2.500 craft) 2.500×20 = 50.000 ✓; klik 2 (1.250) 1.250×20 = 25.000 ✓; C→B (1.875)×20 = 37.500 ✓; B→A (937)×40 = 37.480 ✓; A→S (468)×60 = 28.080 ✓. Sesi 1: 3 klik × 2.500 craft × 10 = 75.000 ✓.

## 4. Fee per resep — cara pengukuran

`fee_per_craft = Δgold / jumlah_craft`, dengan `Δgold` dari dua frame wallet absolut berurutan dan `jumlah_craft` dari update slot (`count×4` LE = count×4, u16, offset 10 pada frame `0x51` len 34; atau `count` di key u64: `key>>20`). Nilai terukur stabil di seluruh klik; tidak ada tier dengan fee menyimpang.

Catatan ekonomi: [A]→[S] = **60/craft** — jauh lebih mahal dari [E]→[D] (10). Untuk 468 [S] butuh 28.080 gold.

## 5. Protokol Multi Craft (tertangkap di capture)

1. Klik Multi Craft → client kirim C2S `0x86` sub `0x00` (trailing const 12 B: `00 ff ff <u32> <counter u16 LE> ff ff ff`; counter naik per klik).
2. Server memproses batch penuh secara atomik → S2C: full bag sync `0x51` (len 3310/3258 + partial 1750), update slot `0x51` len 34 (`count×4` LE @ offset 10), wallet absolut `0x51` len 34, `S2C 0x86 01 11 00`.
3. Bar progress ~6 s → C2S `0x86` sub `0x01` (body `01`) → S2C `0x86 00 11 00`.
4. Batas per klik = **satu stack input** (terbukti: [D] 5.000+2.500 butuh 2 klik D→C).

## 6. Apa yang BUKAN dibuktikan di sini

- Resep Arousal Shot Silver/Blue (`ma_Amp_atk*`/`ma_Amp_matk*`) dan resep non-Arousal belum diuji.
- Rate <100% resep lain di server rekaman belum diuji — tabel client rate ≠ bukti server; eksperimen ini hanya untuk keluarga Arousal Shot.
- Dasar "nol bonus" = 0 grant dalam 14.530 craft; batas atas 95% ≈ 0,021% (rule-of-three). Klaim "mustahil ada bonus" lebih kuat dari yang dibuktikan — tapi untuk tujuan praktis (dan untuk craft yang diperdebatkan) buktinya exhaustive.
- Stack Almion di tas diabaikan (sudah ada sebelum eksperimen).
