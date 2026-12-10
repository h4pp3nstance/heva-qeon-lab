# Native Qeon — validasi nama karakter

Tanggal: **16 Oktober 2026**. Hasil utama: `QeonLab` dan `qeonlab` cocok dengan
entri terlarang **`Qeon`** pada filter nama karakter. Filter berjalan **sebelum**
validator alphabet, mengganti substring cocok dengan `*`, yang kemudian ditolak
sebagai **“Format huruf salah”**. Ini bukan larangan huruf besar/kecil.

## Identitas dan batas metode

| Artefak | SHA-256 |
|---|---|
| `qeon/work/client/HevaID.exe` | `8d6c0a81f006fb3a29648449991737687e866c0b15c6404c6386ccb2a795216f` |
| `qeon/artifacts/boot-original-04/image.bin` | `2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c` |
| `qeon/work/tables/localize/indonesia/str_message.xtb` | `9131cd14c3174e7fea822ee6f4db3b64a604b200053ef560e59ca72f31a71b6d` |
| Payload terurai `localize/indonesia/filter_unicode_ch.dat` | `029f2a33b1f9a69db8a389c28f676615139ef5c438a1115a44024528e9454075` |
| Payload terurai `localize/indonesia/filter_unicode.dat` | `7c3eb39706815d8ab18d61b580586de7e81ee7a49fce3442255d29417bfc4e13` |

Hash primary, dump, XTB, dan kedua payload diperiksa langsung. Dump berukuran
5.922.816 byte; alamat native di bawah adalah **VA**, offset dump = VA −
`0x400000`. Analisis memakai Python `-B`, Capstone x86-32, pencarian literal
terbatas, dan `AssetStore` dari `server/hevalab/labserver/common/assets.py`. Setiap shell call dibatasi
maksimal 20 detik. Tidak memakai REA, menjalankan game/server/network, atau
mengubah source/artefak. Tidak mengasumsikan kesetaraan Dual dengan primary.

Observasi runtime pada bagian 5 berasal dari **catatan pengamatan runtime**, bukan run
yang dilakukan investigasi statis ini. Konteks alur join: [NATIVE-JOIN.md](NATIVE-JOIN.md)
dan [NOTES.md](NOTES.md).

## 1. Pesan kesalahan berasal dari XTB

Dalam payload `str_message.xtb`, string dibaca sebagai UTF-16LE:

- Offset file **`0x1eee2`**: `STRID_IMPROPER_SPELL`.
- Offset file **`0x1efd2`**: **`Format huruf salah`**.
- Kolom Inggris pada record yang sama: `Character name contains invalid characters.`
- `STRID_NAME_INPUT_LENGTH` pada `0x1ec40` mempunyai teks Indonesia
  `Dibutuhkan paling sedikit 2 huruf pada nama`.

String ID native `STRID_IMPROPER_SPELL` berada di **`0x715b88`**. Referensi
jalur pembuatan karakter ada pada **`0x5bc383`**; ada pengguna lain string yang
sama di fungsi lain, sehingga string tersebut sendirian tidak mengidentifikasi
handler Check.

## 2. Validator: panjang 2–9, ASCII, digit bukan karakter pertama

Validator utama **`0x5bc58f`** menghitung panjang string NUL-terminated dengan
pembacaan word dua byte: satuannya **UTF-16 code unit**, bukan byte jaringan.

```text
VA        Byte              Instruksi
005BC5D8  83F802            cmp eax,2
005BC5DB  7D26              jge 005BC603
005BC603  83F809            cmp eax,9
005BC606  7E7C              jle 005BC684
005BC684  6A20              push 20                ; U+0020
005BC686  56                push esi
005BC687  E8FC230B00        call 0066EA88          ; cari spasi
005BC6C2  E8A0FCFFFF        call 005BC367          ; validasi alphabet
```

Terlalu pendek memakai `STRID_NAME_INPUT_LENGTH`; terlalu panjang menyusun
pesan dengan batas **9** dan `STRID_NAME_LENGTH_01/02`. Spasi biasa ditolak
melalui `STRID_UNUSED_BLANK` sebelum pemeriksaan alphabet.

`0x5bc367` memanggil **`0x5bc311`**; bila false, ia menampilkan pesan format:

```text
005BC36B  E8A1FFFFFF        call 005BC311
005BC370  84C0              test al,al
005BC372  751F              jne 005BC393
005BC383  68885B7100        push 00715B88          ; STRID_IMPROPER_SPELL
```

Pemilih region/bahasa yang dipanggil dispatcher **hardcoded pada dump primary**:

```text
005035DD  B004              mov al,4
005035DF  C3                ret
```

Nilai 4 memilih helper **`0x5bc088`**. Helper ini menolak digit pada karakter
pertama, kemudian mengizinkan hanya `A–Z`, `a–z`, `0–9` sampai NUL:

```text
005BC08F  6683F830          cmp ax,30              ; '0'
005BC095  6683F839          cmp ax,39              ; '9'
005BC09B  32C0              xor al,al              ; leading digit: gagal
005BC0A9  6683F841          cmp ax,41              ; 'A'
005BC0AF  6683F85A          cmp ax,5a              ; 'Z'
005BC0B5  6683F861          cmp ax,61              ; 'a'
005BC0BB  6683F87A          cmp ax,7a              ; 'z'
005BC0C1  6683F830          cmp ax,30
005BC0C7  6683F839          cmp ax,39
```

Aturan efektif **setelah filter**: **`[A-Za-z][A-Za-z0-9]{1,8}`**, dicocokkan
ke seluruh nama. Tidak ada konversi codepage di helper ASCII tersebut. Cabang
region lain mempunyai helper Hangul/Jepang/Tionghoa, tetapi tidak dipilih getter
primary ini. Karena itu, `QeonLab` dan `qeonlab` asli memenuhi aturan alphabet
dan panjang; penolakan memerlukan penjelasan lapisan sebelumnya.

## 3. Check memfilter teks sebelum memvalidasinya

Rantai pada event handler **`0x5bcd86`**:

```text
5bcde6 → 5bfe84 : ambil teks dari widget [frame+5c], getter virtual +48
5bce08 → 529a25 : filter teks memakai objek [78c3f0]+4
5bce64 → 5bc58f : validasi HASIL filter
5bceb4 → 4ef2cc : kirim opcode 11 hanya jika validasi lolos
```

Filter `0x529a25` menggunakan matcher substring **`0x5297de`**. Matcher dapat
mengembalikan kecocokan ketika mencapai node terminal, tanpa mensyaratkan akhir
nama (`0x529861–0x529887`). Penggantian substring dilakukan dengan bintang:

```text
00529ABB  6A2A              push 2a                ; '*'
00529ABD  FF75D0            push [ebp-30]          ; panjang cocok
00529AC3  E8C1FDFFFF        call 00529889          ; bentuk pengganti
00529AD7  E84E01FAFF        call 004C9C2A          ; replace substring
```

**Case-insensitive untuk ASCII terbukti pada kedua sisi:**

- Loader dictionary: **`0x52a04e`, `e8eaf8ffff call 0x52993d`**, sebelum
  insertion melalui `0x52a079 → 0x529e78`.
- Filter input: **`0x529a6f`, `e8c9feffff call 0x52993d`**.
- Normalisasi ASCII dalam `0x52993d`:

```text
0052997D  8D48BF            lea ecx,[eax-41]
00529980  6683F919          cmp cx,19
00529984  7703              ja 00529989
00529986  83C020            add eax,20             ; A–Z → a–z
```

Nama dictionary karakter ditentukan oleh **`0x410cd7`**, merujuk string
`filter_UNICODE_CH.dat` pada **`0x6d6f74`**. Jalur startup `0x40f933 → 0x410cd7`,
lalu **`0x40f93c → 0x529f35`**, memuatnya ke objek filter karakter. Filter umum
`filter_UNICODE.dat` mempunyai objek terpisah (`0x78c3ec` versus `0x78c3f0`).

## 4. Dictionary terindeks: `Qeon` pada baris 32

`AssetStore` memakai salinan kerja `qeon/work/client`; path arsip sumber lama
`$CLIENT` tidak tersedia saat pemeriksaan ini. Hash
`FileBuster.db1` salinan kerja tetap cocok dengan baseline:
`ce18b23484ba82b164a36951b63376cb18f884de35db6281334fb88a9be5371f`.
Hash `patch.fdb`:
`353c18bc4302dc8f562a7471446737a917a7bd9a8c00208d297098fe55fffd9c`.

| Field | `localize/indonesia/filter_unicode_ch.dat` | `localize/indonesia/filter_unicode.dat` |
|---|---|---|
| Arsip terpilih | `patch.pbz` | `patch.pbz` |
| Revisi pada `FileBuster.db1` | 1019 | 1019 |
| Revisi pada `patch.fdb` | 1078 | 1078 |
| Header offset PBZ | 16549731 | 16547663 |
| Payload offset PBZ | 16549795 | 16547724 |
| Compressed / expanded | 827 / 3668 byte | 2007 / 10876 byte |
| CRC32 terurai | `99182211` | `d0e947e1` |
| Baris / nonempty | 240 / 240 | 689 / 687 |

Keduanya **UTF-16LE, BOM `ff fe`, pemisah CRLF**. Dictionary karakter memuat
**baris 32 `Qeon`**, offset payload terurai **`0x152`**:

```text
51 00 65 00 6f 00 6e 00 0d 00 0a 00    Qeon\r\n
```

Pemeriksaan seluruh entri nonempty terhadap empat input, tanpa mencetak daftar
kata terlarang:

| Input | Substring dictionary karakter | Dictionary umum |
|---|---|---|
| `qeon` | `Qeon`, posisi 0 | Tidak ada |
| `QeonLab` | `Qeon`, posisi 0 | Tidak ada |
| `qeonlab` | `Qeon`, posisi 0 | Tidak ada |
| `teste` | Tidak ada | Tidak ada |

**Ambiguitas revisi tidak berarti byte berbeda:** kedua indeks menunjuk header,
payload, ukuran, CRC, dan SHA yang identik untuk dua aset ini. Jangan memilih
payload lain hanya karena angka revisinya lebih besar; indeks baseline menentukan
record. Perbandingan ini tidak memetakan seluruh kebijakan overlay loader.

**Inferensi kuat:** nama awal menjadi `****Lab` / `****lab`, lalu gagal karena
`*`. Isi buffer hasil replacement tidak direkam langsung; transformasi persis
tersebut adalah prediksi dari kode dan dictionary, bukan screenshot/memory trace.

## 5. Korelasi runtime dari pengamatan runtime

Run awal menolak `QeonLab` dan `qeonlab` sebelum request `0x11`; screenshot
antara lain `qeon/artifacts/boot-primary-create-request-01/screen-final.png`.

Pada **`qeon/artifacts/boot-primary-create-request-03`**, pengamatan runtime menunjukkan:

1. Nama **`teste`** lolos filter/validasi dan menghasilkan C2S **opcode `0x11`**,
   **index 2**:
   ```text
   logical: 0c0011000000746573746500
   body:    74 65 73 74 65 00                 ; teste + NUL
   ```
2. Respons lab existing **`0x11/status=0`**, wire **`c3c31064097635`**, diterima.
3. Klik **Buat** menghasilkan C2S **opcode `0x13`**, **index 3**:
   ```text
   logical: 150013000000000000000000000000746573746500
   body:    gender u8=0; hair/face/top/bottom u16 LE=0; name teste + NUL
   ```

Ini menguatkan penjelasan filter dan membuktikan alur sampai **request pembuatan**.
**Karakter belum terbukti dibuat saat catatan ini ditulis** (lihat `NOTES.md` untuk status terkini); pengamatan runtime masih
menguji create acknowledgment. Respons existing lab bukan otomatis kontrak
seluruh alur Qeon.

## Reproduksi read-only terbatas

Dari root repo, baca hanya dua payload terpilih ke memori; jangan panggil
`AssetStore.extract()` yang menulis file. Konstruktor menginventaris metadata
PBZ dan memvalidasi referensi indeks; payload yang di-inflate tetap dua file:

```sh
timeout 20s python3 -B - <<'PY'
from pathlib import Path
from qeon.tools.assets import AssetStore
import hashlib

for index in ('FileBuster.db1', 'patch.fdb'):
    store = AssetStore(Path('qeon/work/client'), index)
    print(index, store.index.sha256)
    for e in store.select(['*/filter_unicode_ch.dat', '*/filter_unicode.dat']):
        data = store.payload(e, max_bytes=65536)  # validates size and CRC
        rows = data.decode('utf-16').splitlines()
        print(e.name, 'revision', e.revision, 'archive',
              store.index.packages[e.package], 'offset', e.payload_offset,
              'bytes', len(data), 'crc32', f'{e.crc32:08x}',
              'sha256', hashlib.sha256(data).hexdigest())
        print('rows/nonempty', len(rows), sum(bool(r) for r in rows))
        for name in ('qeon', 'QeonLab', 'qeonlab', 'teste'):
            matches = [(n, r) for n, r in enumerate(rows, 1)
                       if r and r.lower() in name.lower()]
            print(name, matches)  # only matches for these four inputs
PY
```

Potongan native kecil untuk memeriksa region, aturan ASCII, batas panjang,
dan lowercase; tidak menjalankan kode target:

```sh
timeout 20s python3 -B - <<'PY'
from pathlib import Path
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
import hashlib

b = Path('qeon/artifacts/boot-original-04/image.bin').read_bytes()
assert hashlib.sha256(b).hexdigest() == (
    '2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c')
md = Cs(CS_ARCH_X86, CS_MODE_32)
for lo, hi in [(0x5035dd, 0x5035e0), (0x5bc088, 0x5bc0df),
               (0x5bc5d8, 0x5bc608), (0x52997d, 0x529989),
               (0x529abb, 0x529adc)]:
    for i in md.disasm(b[lo-0x400000:hi-0x400000], lo):
        print(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic} {i.op_str}')
PY
```
