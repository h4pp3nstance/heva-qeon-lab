# Build client Qeon dan disiplin VA/offset

Dokumen ini hanya berlaku untuk client arsip Qeon yang dipakai lab:
`HevaID.exe`, dan `Hevaid-Dual.exe` yang merupakan build sama dengan
patch multi-client. Tabel alamat versi lengkap dan dokumen
pembanding build disimpan sebagai arsip lokal lab dan sengaja
tidak masuk repo.

Aturan yang mengikat semua pekerjaan native:

1. Alamat dan offset hanya sah untuk build yang hash file atau
   dump-nya cocok dengan yang tercatat di sesi yang menemukannya.
   Jangan pernah memakai ulang VA dari build lain.
2. Sebelum memakai VA atau offset baru, verifikasi identitas build
   dari hash artefak yang sedang dibedah. Beda hash berarti semua
   alamat lama tidak berlaku sampai dibuktikan ulang.
3. Kontrak wire yang sudah terbukti di client Qeon adalah sumber
   kebenaran untuk lab. Bukti dari build lain hanya hipotesis dan
   wajib lolos uji terima di client Qeon sebelum dipakai.
4. Catat hash build, alamat, dan cara verifikasi pada setiap
   temuan native baru di `NATIVE-*.md` atau HANDOFF arsip lokal.

Rujukan cepat:

- Daftar kontrak wire per fitur: `NATIVE-*.md` di folder ini.
- Cara query dump primary: `tools/research/image_query.py`.
- Status milestone dan gerbang: `PLAN.md` §3 dan §6.
