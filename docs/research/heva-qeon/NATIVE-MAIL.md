# Native Qeon — mail/쪽지 (Mail, "Paper") dari klien primary

Tanggal: **18 Oktober 2026**. Cakupan: pemetaan statis read-only sistem surat
dalam game (클라이언트 쪽지 = "Paper") pada klien Qeon: UI, skrip, opcode
protokol dua arah, alur kirim/klaim/hapus/simpan, dan permukaan risiko
duplikasi item. Semua alamat adalah **VA** pada dump primary.

## Identitas dan metode

| Artefak | SHA-256 |
|---|---|
| `qeon/work/client/HevaID.exe` | `8d6c0a81f006fb3a29648449991737687e866c0b15c6404c6386ccb2a795216f` |
| `qeon/artifacts/boot-original-04/image.bin` | `2fb62235998b5acc1a53ff32ac0008e45214607f4739ecff4b36316d8032256c` |

Semua query memakai tooling resmi (tanpa script ad-hoc):

```sh
# UI surat (diextrak dari resource.pbz, indeks utama)
python3 -B server/hevalab/labserver/common/assets.py extract "qeon/work/client" \
  --match "*communityframe*" --match "*mainframe*" --out $OUT/qeon-mail

# kode native
python3 -B tools/research/image_query.py disasm <VA> <LEN>
python3 -B tools/research/image_query.py refs <VA>
python3 -B tools/research/image_query.py jumptable 0x4e46c8 --count 18 --width 4

# teks STRID (ID + Korea + Inggris + Jepang + Mandarin + Indonesia)
node -r ts-node/register/transpile-only tools/research/xtb-inspect.ts \
  "qeon/work/tables/localize/indonesia/str_message.xtb"
```

`HevaID.exe` di disk terpack; string surat muncul di **dump memori** setelah
unpack dan juga di `Hevaid-Dual.exe`. Tidak ada byte klien yang diubah.

## 1. Bukti klien: fitur surat lengkap dan terlokalisasi

Fitur ini bukan sisa mati: UI, skrip, kontrol, dan seluruh teks (Korea,
Inggris, Jepang, Mandarin, **Indonesia**) ada di klien Qeon.

- `script/communityframe.xml` (dan versi di `patch.fdb`) memuat:
  - `frmCommunityPaper` (kotak surat utama), `frmCommunityPaperWrite`,
    `frmCommunityReceivePaper` (받은 쪽지함), `frmCommunityCustodyPaper`
    (보관함/penyimpanan), `frmCommunityPaperDetail`, `frmCommunityAddressList`;
  - tombol `btnCommunityPaperSend/Reply/Custody/Delete`, `btnOkCommunityPaperDetail`,
    `btnComPaperItemReceive`, `btnCommunityListIcon`, `btnCommFriStateBtn`
    (cek status penerima), tab `tabCommunityPaperTab`;
  - lampiran: `iconSendComItemInven` (**ArrayX=3**, "보낼 아이템 슬롯"),
    `iconSendComFlashconInven` ("보낼 플레쉬콘 슬롯"), uang
    `strSendComMoneyGold/Silver/Bronze` + `iconMoneySelectSendCom`;
    di sisi terima: `iconReceiveComItemInven` (3 slot), `iconReceiveComFlashconInven`;
  - penanda "present"/belum diklaim: `IconimgLetterPresent%d`,
    `IconCustodyLetterPresent%d` (ArrayY=13).
- `script/ui.as` memuat handler skrip `OnSendPaperBox`, `OnClickStatePaperBox`,
  `OnClickRePaper`, `OnClickChargePaper`, `OnClickDeletepaper`,
  `OnClickGiftToInven`, `OnClickPaperGift`, `OnClickShowMoneyEdit`,
  `OnDetailShowRPaper`, `OnDetailShowChargePaper`, `OnClickPaperClose`,
  `OnClickFirendList(Ok)`, `OnClickShowTip` (tips `TIP_CommunityPaper1..4`).
- `str_message.xtb` + `str_tip.xtb` (Indonesia) mengonfirmasi semantik:
  kirim/terima/hapus/simpan, biaya kirim, kotak penuh, target salah, dll
  (daftar lengkap di §4).

Native singleton UI: `JComunitPaper` pada **0x7af9e0** (RTTI
`.?AVJComunitPaper@@` 0x772b64). Window komunitas: `ClickCommuFrame` →
0x406496 → 0x592d01/0x592ccc; frame tulis ada di 0x593xxx.

## 2. Protokol: opcode `0xe3` dua arah

Dispatcher play: `0x4d1c6a`, byte-map `0x4d22f6`, tabel stub `0x4d2166`.
Rantai untuk surat: **opcode `0xe3` → byteIdx `0x58` → stub `0x4d2044` →
handler `0x4e4214`**.

Handler S2C `0x4e4214` membaca **subtipe di body+0** (`[edi+6]`), lalu:
- `0x40` → kasus khusus; `1..0x12` → jump table **0x4e46c8** (18 entri);
- di luar itu → abaikan.

### 2.1 C2S (klien → server), semuanya opcode `0xe3`

| Subtipe | Pengirim (VA) | Muatan | Arti (inferensi dari kode, label domain belum final) |
|---:|---|---|---|
| `1` / `2` | builder `0x4ef3ce`, dipakai `0x58da60` | ukuran 0x1b (subtipe 1, tanpa lampiran) / 0x2f (subtipe 2, dengan lampiran); u32 uang; 4 descriptor slot 4 B `(u8,u16,u8)`; string nama/judul/isi | **Kirim surat**; tiap slot divalidasi klien dulu (copy 24 B + cek `0x4f791b`/`0x4f7775`, assert `AItem.cpp`), gagal → batal kirim |
| `3` | `0x58e293` (dipicu `0x58e4f5`, callback konfirmasi `STRID_PAPERBOX_CHARGE_MSG` di `0x58bc21`) | indeks entri (0x40 B) list terima `[esi+0x74]` → dword ID | **simpan ke kotak simpan (보관)** dari tab terima |
| `4` | `0x58ed40` (fungsi `0x58ec30`) | indeks + dword, dari list terima | varian hapus/penanganan ber-item (dialog `STRID_PAPER_DELETE_MSG2`) |
| `6` | `0x58bbc4`, `0x58c893`, `0x58c984` | dword ID entri | **hapus surat**; entri ditandai `+0x3d=1` dan baris di-abu-abukan |
| `7` | `0x470992` | — | modul lain (kandidat memo guild/couple) |
| `8` | `0x58cbee` | dword ID entri | **klaim lampiran (item+uang) ke inventory** — dipicu tombol "Gift to inventory" |
| `0xa` | `0x58d4c9` (`ClickStatePaperBox`) | string nama target | **cek status terima target** |

Model dua tab (terverifikasi dari pemetaan list/vector): **mode 1 = tab terima**
(list `[esi+0x74]`, vector entri 0x40 B `[esi+0x134]`), **mode 2 = tab simpan**
(list `[esi+0x78]`, vector `[esi+0x14c]`).

### 2.2 Bukti runtime yang sudah ada (C2S `0xe3/7`)

Frame C2S `0xe3` **sudah terekam** di banyak run lab, contoh
`qeon/artifacts/interactive-20261018-131105/frames-1.jsonl` (conn 1, t≈15,6 s):

```text
logical_hex 1b00 e300 0000 07 0000...00   (27 byte logis, 31 byte wire)
opcode 0xe3, subtipe 0x07, sisa nol
```

Frame ini dikirim otomatis saat masuk dunia oleh fungsi setup `frmMain`
(0x470803; call site `0x470992`, argumen `(7,0,0)`), jadi ini kandidat kuat
**permintaan data komunitas/mail saat masuk dunia**. Lab saat ini belum
menjawabnya (tidak ada S2C `0xe3` di run mana pun) — langkah pertama
implementasi mail adalah menjawab permintaan ini.

Penulis C2S `0x4ef5c6` (subtipe kecil) menolak (`assert 0xbaf`) subtipe `1`/`2`;
keduanya memang lewat builder `0x4ef3ce`. Kerangka paket: `[u16 ukuran][u16 opcode=0xe3][u8 subtipe][muatan]`.

### 2.3 S2C (server → klien)

| Subtipe | Alamat case | Aksi klien | Arti |
|---:|---|---|---|
| `1` | 0x4e4252 | reset list surat (`0x58e47f`) lalu proses daftar string bertipe | sinkron penuh kotak surat |
| `2` | 0x4e4259 | proses daftar string bertipe (tanpa reset) | pembaruan/pengisian daftar |
| `3` | 0x4e4542 | suara `SND_UI_TAKEMESSAGE`, dialog `STRID_CHAT_RECEIVE_NEW_LETTER` | notifikasi surat baru |
| `4` | 0x4e443e | `0x58d36f([edi+0xc])`, 4× entri **24 B** `[edi+0x14]` stride 0x18 → `0x58bf84`, baca string → dialog/detail | detail surat + lampiran (4 entri item 24 B) |
| `5` | 0x58dbd7 | format `STRID_TRANSMISSON_LETTER` + nama | sukses kirim ("X akan menerima pesanmu") |
| `6` | default | — | — |
| `7` | 0x58ccaf(7) | dialog `STRID_WRONG_SEND_TARGET` + bersihkan nama | target salah (varian) |
| `8` | 0x4e4506 | dialog `STRID_MESSAGE_FULL` | kotak penerima penuh |
| `9`,`11`,`13` | 0x4e452d | dialog `STRID_PAPER_SEND_FAIL` | gagal kirim |
| `10` | 0x4e45a2 | dialog `STRID_SEND_WAIT_MORE` | kiriman sebelumnya masih diproses (server men-serialisasi) |
| `12` | 0x4e458a | dialog `STRID_MEMO_NEEDCOMMISSION` | gold tidak cukup untuk **biaya kirim** |
| `14` | 0x4e45ba | dialog `STRID_PAPER_NAME_CONFIRM` | konfirmasi nama penerima |
| `15` | 0x4e465e | dialog `STRID_WRONG_SEND_TARGET` | target tidak ada |
| `16` | 0x4e45d2 | `STRID_TAKE_NOT_PAPER` (+nama), set flag 0x7afb8d | target **bisa** menerima |
| `17` | 0x4e4657 → 0x58ccaf(0x11) | `STRID_CANT_SEND_PAPER` + bersihkan nama | target **tidak bisa** menerima |
| `18` | 0x4e4676 | dialog `STRID_TUTORAL_TAKE_ITEM` | surat tutorial berisi item |
| `0x40` | 0x4e468e | dialog `STRID_PAPER_RETURN` | **surat dikembalikan** (반송) |

Daftar tipe surat sistem (awalan karakter string pada subtipe 1/2, dari case
0x4e4300-0x4e4414) mencakup template `STRID_ITEM_SELL_GOLD`,
`STRID_WAREHOUSE_WEB_ITEM`, `STRID_EXCHANGE_MANAGER`,
`STRID_GUILD_MEMO_MSG01/02`, `STRID_RANKING_REWARD*`, `STRID_CHAT_SHORT_OF_MONEY`,
`STRID_BANKER_WITH_TALK`, `STRID_OFFICER_NOT_FIND_ITEM` — yaitu surat sistem
(hasil penjualan exchange, gudang web, hadiah ranking, memo guild).

## 3. Alur UI yang terverifikasi statis

| Tombol/handler | Stub | Impl | Fakta |
|---|---|---|---|
| `ClickSendPaperBox` | 0x406838 | **0x58e020** | validasi `0x58d784`; dialog konfirmasi `STRID_SEND_PAPER_CONFIRM`; OK → `0x58da60` → C2S `0xe3/1|2` |
| `ClickStatePaperBox` | 0x406842 | **0x58d3bd** | baca nama penerima; blokir diri sendiri (`STRID_DONT_SEND_ONESELF`); C2S `0xe3/0xa` |
| `ClickRePaper` | 0x40684c | **0x58d53e** | isi otomatis nama pengirim dari entri (offset +0x20) ke edit box; tidak mengirim paket |
| `ClickChargePaper` | 0x406856 | **0x58bc21** | dialog `STRID_PAPERBOX_CHARGE_MSG` ("pindah ke kotak simpan?") |
| `ClickDeletepaper` | 0x406860 | **0x58bb1d** | cek mode; dialog `STRID_PAPER_DELETE_MSG` / `_MSG2` (dari `0x58bae3`); konfirmasi → C2S `0xe3/4` atau `0xe3/6` |
| `ClickFirendList(Ok)` | 0x40686a/0x406874 | 0x58cc8c/0x58b783 | daftar alamat/friend |
| `ClickShowPaper` | 0x40689a | **0x58b7ba** | tampilkan/refresh detail |
| `OnClickGiftToInven` | 0x4068a4 | **0x58cae3** | klaim lampiran: cek cap gold `STRID_GAMEMONEY_MAXMONEY`, cek `0x58bfec` (gagal → dialog 0x715a9c), lalu C2S `0xe3/8` |
| `OnClickPaperTabChange` | 0x4068ae | 0x58bc09 | ganti tab |
| `ClickPaperGift` | 0x40688b | (→0x58f426?) | pilih item lampiran dari inventory |
| `DetailShowRPaper` | 0x4068f6 | 0x58f426 | isi detail dari tab terima |
| `DetailShowChargePaper` | 0x40691b | — | isi detail dari tab simpan |
| `ClickShowMoneyEdit` | 0x40687e | 0x5a9e13 | dialog jumlah uang |

Layout lampiran di objek `JComunitPaper` (inilah yang dikirim): slot `i`
(0..3) pada `+0x166+8*i` (`u8`, `u16`, `u8`), uang `u64` di `+0x198`.

## 4. Teks resmi (STRID terpilih, Indonesia)

| STRID | Teks Indonesia | Implikasi |
|---|---|---|
| `STRID_PAPER_SEND_FAIL` | Gagal mengirim pesan | hasil gagal |
| `STRID_MESSAGE_FULL` | Pesan tidak dapat dikirim karena mailbox si penerima penuh | ada kapasitas kotak |
| `STRID_SEND_WAIT_MORE` | Tidak dapat mengirim pesan saat ini. Silahkan coba lagi. | server memproses kiriman berurutan |
| `STRID_MEMO_NEEDCOMMISSION` | Tidak dapat mengirimkan surat karena gold tidak mencukupi | **biaya kirim** |
| `STRID_PAPER_RETURN` | Pesan di kembalikan | jalur 반송 (return) |
| `STRID_PAPER_DELETE_MSG2` | Apakah kamu yakin ingin menghapus item ini? | hapus surat berisi item |
| `STRID_PAPERBOX_CHARGE_MSG` | Apakah kamu ingin memindahkan pesan ini ke kotak pesan? | kotak simpan (보관함) |
| `STRID_POSSIBLE/IMPOSSIBLE_RECEIVE_MAIL` | Target dapat/tidak dapat menerima pesan | status terima per karakter |
| `STRID_DONT_SEND_ONESELF` | Kamu tidak dapat mengirim pesan untuk diri sendiri | cek klien |
| `STRID_TRANSMISSON_LETTER` | telah menerima pesan pribadi | sukses |
| `str_tip` | "View your saved mail. You can save up to 100 at a time." | kapasitas kotak simpan 100 |

## 5. Implikasi untuk desain server (atomisitas)

Kemampuan kirim-surat-berlampiran **ada utuh di klien Qeon** (primary dan
Dual); tidak ada penghapusan fitur di sisi klien. Klaim historis "send mail
dimatikan" (bila benar) karenanya adalah **kebijakan server**, bukan perubahan
klien.

Kerangka transfer item yang terlihat dari klien (kirim → kotak → klaim →
simpan → hapus → return) adalah pola multi-langkah yang harus dibuat atomik di
sisi server. Server Qeon tidak ada dalam arsip, jadi perilaku spesifik tidak
bisa dikonfirmasi dari artefak ini; yang bisa dilakukan adalah menulis ulang
kontrak ini di server lab **secara atomik dan idempoten** (klaim sekali per
surat, validasi lampiran lawan inventory otoritatif, rollback konsisten untuk
kotak penuh/return), bukan meniru perilaku yang tidak atomik.

## 6. Pertanyaan terbuka

1. Pembeda pasti C2S `4` vs `6` (hapus dengan/atau tanpa lampiran; dialog vs
   langsung) dan peran `7` (guild/couple memo) — perlu run interaktif atau
   pembacaan lanjut callback dialog.
2. Arti "Flashcon" (플레쉬콘) — slot lampiran ke-4; tidak ada teks di seluruh
   `.xtb` dan tidak ada item bernama demikian di katalog; kandidat fitur legacy
   atau mata uang khusus. Perlu konfirmasi runtime.
3. Bentuk byte pasti paket `0xe3/1|2` (urutan string judul/isi/nama, offset
   uang) perlu test kirim dengan lab listener.
4. Makna byte `[edi+0xb]`, `[edi+0xc]`, dan entri daftar (subtipe 1/2/4) untuk
   penulisan parser S2C.
