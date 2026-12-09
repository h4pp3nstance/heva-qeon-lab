# Menjalankan lab di Windows (native, tanpa Wine)

Status: terverifikasi 1 Nov 2026 di Windows 11, Python 3.14.0, Node 20.19.6.

Dokumen ini hanya membahas server lab dan test suite. Client game tetap
dijalankan sendiri oleh pengguna; repo tidak menyertakan client, DLL, atau
panel in-game.

**Aturan yang dipegang: tidak ada file lab yang ditimpa.** Semua tambahan ada di
`qeon/tools/windows/`, `qeon/tests/conftest.py`, dan
`qeon/tests/test_mcp_qeon_logs_win.py`. `labserver/*.py`, `codec_peer.py`,
`interactive_server.py`, dan `mcp_qeon_logs.py` tetap byte-identik dengan versi
Linux; shim bekerja dari luar lewat monkeypatch yang terdokumentasi.

## 1. Prasyarat

| Kebutuhan | Versi terbukti | Catatan |
|---|---|---|
| Python | 3.14.0 (`python`, bukan `python3`) | `python3.exe` di mesin uji hanya stub Microsoft Store |
| Node | **≥ 18** (dipakai 20.19.6) | Node 14 tidak punya `parseArgs`; decoder gagal start |
| capstone | 5.0.9 (`pip install capstone`) | hanya untuk `image_query.py` |

Node di mesin uji dikelola `nvm4w`: `nvm use 20.19.6` sebelum menjalankan
decoder (`session_digest`, `golden_baseline`, worker lab).

## 2. Menjalankan server lab

```powershell
nvm use 20.19.6
python qeon/tools/windows/lab_server_win.py --start pirke --port 50000 `
    --client-exe 'C:\Games\Heva\HevaID.exe'
```

`lab_server_win.py` menambahkan `--server-only` (client tidak diluncurkan
sendiri), lalu meneruskan sisa argumen ke CLI asli (`--start`, `--fixture`,
`--item-delivery`, `--no-portals`, `--practice-dummy`, `--replay`, ...).

Dua hal disiapkan otomatis karena `labserver/app.py` mengeceknya sebelum melihat
`--server-only`:

* `qeon/work/client/<exe>`: `--client-exe` menyalin client ke sini supaya run
  mencatat sha256 yang bermakna;
* `$QEON_WINE`: file penanda `qeon/work/windows/no-wine-native-windows`. Tidak
  ada proses yang mengeksekusinya pada mode server-only.

Client dijalankan terpisah dari folder client:

```
HevaID.exe 127.0.0.1 50000
```

## 3. Toolkit riset

| Tool | Hasil di Windows |
|---|---|
| `session_digest.py --latest` | OK; `--write` menulis `digest.md` + `digest.json` |
| `session_digest.py` + decode S2C | frame S2C ter-decode penuh, `undecodable_at: null` |
| `image_query.py disasm 0x4f7546` | `call 0x43cc00` (sama dengan baseline Linux) |
| `image_query.py refs 0x4f0f76` | 65 referensi (angka dokumen sama) |
| `qeon/tests/test_image_query.py` | 19/19 lulus |
| `mcp_qeon_logs.py` | jalankan lewat `qeon/tools/windows/mcp_qeon_logs_win.py` |

Registrasi MCP pada MCP client Anda di Windows harus memakai
path Windows dan wrapper UTF-8:

```jsonc
"qeon-logs": {
  "type": "local",
  "command": ["python", "-B",
              "C:\\path\\to\\repo\\qeon\\tools\\windows\\mcp_qeon_logs_win.py"],
  "enabled": true
}
```

## 4. Gate refactor

```powershell
python qeon/tools/windows/golden_baseline_win.py --check
python qeon/tools/windows/golden_baseline_win.py --check --no-streams
```

Wrapper hanya memasang `pipe_compat` lalu menjalankan `golden_baseline.main()`
yang asli, jadi kontrak byte yang dibandingkan tetap
`qeon/tests/golden_baseline.json`. Jalankan di checkout yang punya
`qeon/artifacts`.

## 5. Tiga bug portabilitas

Tanpa perbaikan ini, lab di Windows tidak mengirim satu pun balasan generate.

1. **`select.select` pada pipe.** `labserver/worker.py` dan `codec_peer.py`
   menunggu balasan Node lewat `select`; di Windows `select` hanya menerima
   socket. Perbaikan: `qeon/tools/windows/pipe_compat.py` (`PumpedPipe` + patch
   `select.select`, dipasang dari `lab_server_win.py`, `golden_baseline_win.py`,
   dan `conftest.py`).
2. **Encoding teks = code page ANSI (cp1252).** `Path.read_text()` tanpa
   `encoding` membuat test gagal collect pada file JSON non-ASCII. Perbaikan:
   `conftest.py` mem-patch `io.text_encoding`, jalur yang dipakai
   `Path.read_text()`.
3. **MCP stdio bukan UTF-8.** Stream stdout di Windows memakai cp1252, sedangkan
   client MCP membaca UTF-8. Perbaikan: wrapper
   `mcp_qeon_logs_win.py` (`reconfigure(encoding="utf-8")`) sebelum menjalankan
   server asli.

## 6. Hasil ukur

| Perintah | Hasil |
|---|---|
| `python -m pytest qeon/tests -q` | lulus; jumlah skip tergantung tabel lokal |
| `golden_baseline_win.py --check` | berjalan tanpa `WinError` |
| `session_digest` pada run nyata | header, timeline, koneksi, dan S2C tampil normal |
| `test_mcp_qeon_logs_win.py` | 8/8 lulus lewat wrapper UTF-8 |

Empat modul di-skip karena harness-nya POSIX-only: `test_boot_probe.py`,
`test_mif_spawns.py`, `test_tutorial_driver_spec.py`, dan
`test_mcp_qeon_logs.py`. Produknya tidak terpengaruh; versi Windows ada di
`test_mcp_qeon_logs_win.py`.

## 7. Bagian yang tetap Linux-only

| Bagian | Alasan |
|---|---|
| `boot_probe.py` | butuh `Xvfb` + `xdotool` untuk menggerakkan window client |
| `lab_startup.py` (penyesuaian startup di memori) | membaca `/proc/<pid>/maps`; di Windows perlu API proses native |
| `reap_wine_clients()` | scan `/proc` + `SIGKILL`; di Windows cukup Job Object / `taskkill /T` |

Konsekuensi: pada mode server-only, client tidak di-patch di RAM dan input tidak
diotomasi. Input manual lewat keyboard/mouse.
