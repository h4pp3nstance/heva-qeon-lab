# Keputusan refactor modular dan database (10 Des 2026)

Ringkasan tracked yang aman dari keputusan pemilik proyek untuk refactor
bertahap repository lab menuju arsitektur modular dengan database lokal.
Detail bukti, alamat binary, dan catatan sesi tetap berada di dokumen
lokal proyek dan sengaja tidak masuk dokumen ini.

## Keputusan

1. Database memakai SQLite stdlib tanpa ORM. Larangan lama terhadap
   SQL/ORM sebelum multi-karakter dicabut khusus untuk ini, dicatat di
   PLAN dan HANDOFF lokal.
2. Baseline golden diregenerasi sekarang sebagai waiver yang dicatat,
   bukan sebagai acceptance milestone. Baseline lama diarsipkan sebagai
   referensi forensik sebelum regen.
3. Semantik simpan dibuat transaksional per aksi pengubah state pada fase
   database. Mutasi commit sebelum balasan diserahkan ke sesi.
4. Vitals HP/MP dan status worn ikut dipersist dan dipulihkan saat relog,
   menggantikan reset dari template pada fase database.
5. Perbaikan perintah GM yang saat ini memanggil method yang tidak ada
   masuk rangkaian refactor, lengkap dengan test regresi objek asli.
6. Struktur top-level repository dipindah lebih awal dengan urutan atomik:
   resolver path dan hygiene import dulu, lalu satu commit pindah tracked,
   legacy menyusul sebagai commit sendiri, direktori lokal terakhir.
7. Seal milestone manual sebelum regen dibatalkan. Regen langsung jalan
   dengan waiver tercatat.
8. Aturan kelahiran baris world tutorial disahkan: jalur record boleh
   melahirkan baris world parsial di map tutorial, snapshot di map
   tutorial tetap no-op.
9. Bug penulisan level ke karakter pertama diperbaiki pada fase perbaikan
   progression, dengan test karakter terpilih.
10. Dokumen keputusan lengkap tetap lokal. Dokumen ini adalah ringkasan
    tracked yang aman untuk clone baru.
11. Nama direktori konten tracked adalah `data/`. File akun lokal yang
    hari ini berada di `data/` dipindah ke `var/legacy/` dan jalur launch
    legacy disetel membaca lokasi barunya.
12. Snapshot beku untuk golden dan corpus tinggal lokal di `var/`,
    tidak terpublikasi.
13. Dependency Python menjadi canonical di `pyproject.toml`. File
    requirements menjadi shim tipis atau dihapus dengan sapuan referensi.

## Batasan yang tetap berlaku

- Satu proses server lokal, client dipakai apa adanya.
- Kontrak wire dibuktikan oleh client dan golden, bukan oleh struktur folder.
- Data statis hasil ekstrak client tetap file tracked sebagai sumber
  kebenaran. Database hanya memegang state runtime.
- Multi-proses dan database server eksternal hanya dibuka oleh pengukuran
  beban dua client, bukan oleh keinginan arsitektur.
