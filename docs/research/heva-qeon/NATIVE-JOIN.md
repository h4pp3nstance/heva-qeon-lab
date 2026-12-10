# Native Qeon — acknowledgment join dan reset counter

Tanggal: **16 Oktober 2026**. Cakupan: dua investigasi statis read-only;
hasil runtime/codec di bagian akhir **dilaporkan oleh pengamatan runtime**, bukan
dijalankan ulang dalam investigasi ini.

## Identitas dan metode

| Artefak | SHA-256 |
|---|---|
| `qeon/work/client/HevaID.exe` | `8d6c0a81f006fb3a29648449991737687e866c0b15c6404c6386ccb2a795216f` |
| `qeon/artifacts/boot-original-04/image.bin` | `2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c` |

Kedua hash diperiksa langsung. Dump berukuran **5.922.816 byte**, image base
`0x400000`; seluruh alamat di bawah adalah **VA**, dengan offset dump = VA −
`0x400000`. Dump berasal dari primary setelah unpack, bukan PE siap dieksekusi.
Sebagian call/import menuju alamat di luar dump.

Metode: Python `-B`, pembacaan literal/uint32, `pefile` untuk layout, dan
Capstone x86-32 untuk rentang terpilih. Setiap shell call ber-timeout maksimal
20 detik. **Tidak memakai REA**, menjalankan game/listener/network, mengubah
binary, atau menyentuh Wine pengguna. Kesimpulan berikut tidak bergantung pada
kesetaraan `Hevaid-Dual.exe`. Konteks eksperimen: [NOTES.md](NOTES.md).

## 1. Dispatch yang menutup dialog adalah `0x0c`

Receive dispatcher mulai `0x5bea5d`, membaca opcode pada logical offset `+2`:

```text
VA        Byte              Instruksi
005BEA65  0FB74102          movzx eax,word ptr [ecx+2]
005BEA6C  83E804            sub eax,4           ; opcode 04
005BEA75  83E804            sub eax,4           ; opcode 08
005BEA7A  48                dec eax
005BEA7B  48                dec eax             ; opcode 0a
005BEA7C  7443              je 005BEAC1
005BEA7E  48                dec eax
005BEA7F  48                dec eax             ; opcode 0c
005BEA80  742A              je 005BEAAC
005BEA82  83E806            sub eax,6           ; opcode 12
005BEA85  7407              je 005BEA8E
```

Cabang `0x0c` memanggil handler lalu membersihkan dialog:

```text
005BEAB0  E8C70B0000        call 005BF67C
005BEAB5  B9282E7B00        mov ecx,007B2E28
005BEABA  E811E80000        call 005CD2D0
```

`0x5cd2d0` membersihkan dialog aktif dan daftar dialog pada objek `0x7b2e28`.
Objek yang sama dipakai untuk menampilkan string `STRID_GAME_JOINING`
(`0x71c15c`, referensi antara lain `0x5bd8ab` dan `0x5bdf58`). Ini menjelaskan
mengapa daftar karakter saja tidak memenuhi jalur penutupan dialog tunggu.

### Bentuk body acknowledgment

Handler `0x5bf67c` membaca status byte pada logical offset `+6`. Tabel string
di `0x5bf6a9–0x5bf6c5` memetakan 0 = `eRESULT_JOIN_SERVER_OK`, lalu FAILED,
TIME_OUT, INVALID_PASSWORD, ALREADY_LOGGEDIN untuk nilai 1–4.

```text
005BF6F3  807E0600          cmp byte ptr [esi+6],0
005BF6F7  7423              je 005BF71C
005BF71C  8B4607            mov eax,dword ptr [esi+7]
005BF71F  B980587A00        mov ecx,007A5880
005BF724  A3A0797A00        mov dword ptr [007A79A0],eax
005BF729  E864DDF2FF        call 004ED492
005BF72E  B001              mov al,1
```

Jadi body sukses yang dibaca adalah **`u8 status=0` + `u32 LE counter`**,
minimal lima byte body. Penyebutan dword ini sebagai `id` pada hipotesis awal
digantikan oleh dataflow counter di bagian 3.

## 2. `0x0a` bukan acknowledgment sukses satu byte

Dispatch `0x5beac1–0x5beac5` memanggil **`0x5bf505`** untuk opcode `0x0a`.
Pada status 0 di `[esi+6]`, jalur ini mengakses data lebih panjang:

- `0x5bf538`: offset data variabel diinisialisasi ke `0x0f`.
- `0x5bf540`, `0x5bf550`: pemanggilan `0x627206` / `0x627279` dengan packet dan
  offset data variabel; format lengkap data tersebut belum dipulihkan.
- `0x5bf5e8`: `mov ecx,[esi+7]`.
- `0x5bf5fb`, `0x5bf603`: call `0x4d17e0` / `0x4d1600`.
- `0x5bf608`: `push dword ptr [esi+0xb]`, kemudian call `0x4d11eb`.

**Observasi:** body `00` saja tidak mencukupi pembacaan cabang sukses ini.
**Inferensi:** handler tersebut menangani tahap pengaturan koneksi/state,
bukan sekadar menutup modal. Arti dan bentuk lengkap field belum menjadi
kontrak. Jangan mengganti acknowledgment `0x0c` dengan tebakan `0x0a/00`.

## 3. Dword acknowledgment mereset counter, bukan seed

`0x4ed492` menyusun request **opcode `0x12`, panjang logis 6, tanpa body**.
Instruksi `push 1` di `0x4ed49f` membuat sender virtual `0x4d125a` memilih
socket pada `[this+0x20b4]`:

```text
network  0x7a5880
socket   0x7a5880 + 0x20b4 = 0x7a7934
counter  0x7a7934 + 0x006c = 0x7a79a0
board    0x7a7934 + 0x0070 = 0x7a79a4
```

Rantai pengiriman yang ditelusuri:
`4ed492 → virtual 4d125a → 4d1202 → 628d7c → virtual +0x30 (4d133e) → 6280a9`.
Wrapper encoder meneruskan **alamat counter**, terpisah dari GameBoard:

```text
004D133E  8D416C            lea eax,[ecx+6c]
004D1341  50                push eax
004D1342  FF742408          push dword ptr [esp+8]
004D1346  83C170            add ecx,70
004D1349  E85B6D1500        call 006280A9
00628101  8127FF010000      and dword ptr [edi],1ff
00628107  8B5308            mov edx,[ebx+8]       ; lookup table
0062810A  8B07              mov eax,[edi]
0062810C  0FB71442          movzx edx,word ptr [edx+eax*2]
00628110  40                inc eax
00628111  8907              mov [edi],eax
```

Tidak ada regenerasi tabel antara write acknowledgment dan encoding request.
Inisialisasi tabel yang terpisah terlihat di `0x4d1c1e`:

```text
004D1C1E  6812EFCDAB        push abcdef12
004D1C23  8D8E24210000      lea ecx,[esi+2124] ; GameBoard yang sama
004D1C29  899E20210000      mov [esi+2120],ebx  ; counter
004D1C2F  E85C631500        call 00627F90      ; pembentukan tabel
```

Implikasi: dword acknowledgment 0/1/3 memilih index request berikutnya 0/1/3,
kemudian counter menjadi 1/2/4. Dword `0xabcdef12` **bukan mempertahankan seed**:
encoder memask-nya menjadi index `0x112` (274), lalu counter 275. Seed tabel
tidak diganti oleh handler acknowledgment ini.

## 4. Korelasi runtime dan koreksi codec — catatan pengamatan runtime

- `qeon/artifacts/boot-primary-characters-06`: setelah acknowledgment `0x0c`
  body `0001000000`, primary mengirim **`ae44c132b4e0af8955`** (9 byte).
- Pada index 1 dan seed default, header terurai menjadi **`0920412b6a`**:
  panjang logis 6, opcode `0x12`; CRC header **`e0`** cocok dengan byte wire
  `e0`. Ini konsisten dengan reset counter native ke 1.
- Penolakan legacy `deobfuscateClientPacket()` bukan bukti seed berubah:
  `xorByte` tetap 0 untuk `logicalBytes=6` karena loop body tidak berjalan,
  sehingga CRC header-only tidak diterapkan dengan benar.
- Sesi utama melaporkan perbaikan **wrapper** `server/hevalab/common/wire_codec.cjs`
  untuk CRC bodyless, bukan perubahan library existing
  `src/network/packetUtils.ts`; `DecodedPeer` di `server/hevalab/labserver/common/codec_peer.py`
  memakai step `request_packet_index=1` sesuai reset ini.

**Pembaruan pengamatan:** `boot-primary-characters-07` berhasil menjalankan
urutan acknowledgment `0x0c` → request `0x12` pada index 1 → daftar kosong.
Screenshot menunjukkan layar “Pilih Karakter” tanpa dialog tunggu/assertion.
`boot-primary-create-ui-01` kemudian membuka form “Buat Karakter” dan model 3D.
Ini membuktikan urutan lokal tersebut diterima, bukan autentikasi akun atau
pembuatan karakter yang sudah selesai.

## Reproduksi statis terfokus

Jalankan dari root repo; hanya membaca artefak dan mencetak disassembly:

```sh
timeout 20s python3 -B - <<'PY'
from pathlib import Path
import hashlib
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

dump = Path('qeon/artifacts/boot-original-04/image.bin').read_bytes()
assert hashlib.sha256(dump).hexdigest() == (
    '2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c')
exe = Path('qeon/work/client/HevaID.exe').read_bytes()
assert hashlib.sha256(exe).hexdigest() == (
    '8d6c0a81f006fb3a29648449991737687e866c0b15c6404c6386ccb2a795216f')
md = Cs(CS_ARCH_X86, CS_MODE_32)
for lo, hi in [(0x5bea5d, 0x5beacc), (0x5bf67c, 0x5bf730),
               (0x5bf505, 0x5bf618), (0x4ed492, 0x4ed4aa),
               (0x4d125a, 0x4d12aa), (0x4d133e, 0x4d1351),
               (0x628101, 0x628113), (0x4d1c1e, 0x4d1c34)]:
    print(f'\nVA {lo:#x}..{hi:#x}')
    for ins in md.disasm(dump[lo-0x400000:hi-0x400000], lo):
        print(f'{ins.address:08x} {ins.bytes.hex():24} '
              f'{ins.mnemonic} {ins.op_str}')
PY
```
