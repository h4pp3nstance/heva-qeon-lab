# Tutorial gap map — pemetaan mekanis sumber vs lab vs live

Dibangun 9 Des 2026 dari katalog `tutorial-driver.json`/`tutorial-events.json`/`tutorial-spawns.json`, distil capture live `heva-live-20261020-061441`, dan jalur delivery di `labserver/tutorial.py`. Klasifikasi per aksi: `gate-0x3d` (pasangan patung), `entry-0x3d-*` (device entry-burst), `creature/other-0x6a`, `box-wire-cosmetic` (frame lab untuk box yang tidak pernah di-spawn client; live tidak mengirim frame — divergensi kosmetik tanpa efek visual), `DEAD-KEY` (key tidak ada di katalog spawn maupun entry live), `BLOCKED-*` (encoding belum diketahui). Kolom bukti live adalah cluster `0x3d` pada milidetik script/tip terkait (state 3=on, 1=off, flags 32768=0x8000).

## Handler zone-script (36)

| Handler | Pemicu | Aksi lab | Bukti live (cluster) |
|---|---|---|---|
| `EF_ARROW7` | Key_Dev_M1_ColBox2 | Dev_M1_ColBox2(off:box-wire-cosmetic); Eff_M1_Arrow7(off:entry-0x3d-on3/off1); Eff_M1_Arrow3(on:entry-0x3d-on3/off1) | — |
| `EF_M1_HUGEBOX1` | Key_Dev_M1_HUGEBox1 | Dev_M1_HUGEBox1(off:box-wire-cosmetic); event:TIP_CONRTOL | — |
| `EF_M2_HUGEBOX1` | Key_Dev_M2_HUGEBox1 | Dev_M2_HUGEBox1(off:box-wire-cosmetic); event:TIP_CONRTOL | — |
| `EF_M3_HUGEBOX1` | Key_Dev_M3_HUGEBox1 | Dev_M3_HUGEBox1(off:box-wire-cosmetic) | — |
| `EF_M4_HUGEBOX1` | Key_Dev_M4_HUGEBox1 | Dev_M4_HUGEBox1(off:box-wire-cosmetic); event:TIP_CONRTOL | — |
| `EF_Scene02` | Key_Dev_M1_SCEBox1 | Dev_M1_SCEBox1(off:box-wire-cosmetic); Eff_M1_Arrow3(off:entry-0x3d-on3/off1); Eff_M1_Arrow1(on:entry-0x3d-on3/off1); script:Z36_Event002@10.174; pause:1 | Arrow3=s1, Arrow1=s3 |
| `EF_Scene06` | Key_Dev_M2_ColBox2 | Dev_M2_ColBox2(off:box-wire-cosmetic); Dev_M2_ColBox5(on:entry-0x3d-on3/off1); script:Z36_Event006@111.783; pause:1 | ColBox5=s3 |
| `EF_Scene07` | Key_Dev_M1_ColBox8 | Dev_M1_ColBox8(off:box-wire-cosmetic); Dev_M1_ColBox7(on:entry-0x3d-on3/off1); Dev_M1_TipBox3(on:box-wire-cosmetic); script:Z36_Event007@241.072; pause:1; BOSS(on:creature/other-0x6a) | ColBox7=s3 |
| `EF_SceneInfo02` | Key_Dev_M1_ColBox6 | Dev_M1_ColBox6(off:box-wire-cosmetic); Eff_M1_Arrow10(off:entry-0x3d-on3/off1); Eff_M1_Arrow11(on:entry-0x3d-on3/off1) | — |
| `EF_SceneInfo03` | Key_Dev_M2_ColBox3 | Dev_M2_ColBox3(off:box-wire-cosmetic) | — |
| `EF_SceneInfo04` | Key_Dev_M3_ColBox2 | Dev_M3_ColBox2(off:box-wire-cosmetic); event:TIP_CRYSTAL; DVC_ENDGATE_ELE_01(on:creature/other-0x6a); DVC_ENDGATE_ELE_02(on:creature/other-0x6a) | — |
| `EF_SceneInfo05` | Key_Dev_M3_ColBox3 | Dev_M3_ColBox3(off:box-wire-cosmetic); event:TIP_LEVER; script:Z36_Inform005@159.692; pause:1 | — |
| `EF_SceneInfo06` | Key_Dev_M4_ColBox3 | Dev_M4_ColBox3(off:box-wire-cosmetic); Dev_M4_ColBox2(on:entry-0x3d-on3/off1); script:Z36_Inform006@192.324; pause:1; event:ON_GOLEM | ColBox2=s3 |
| `EF_TIP_ATTACK` | Key_Dev_M1_TipBox5 | Dev_M1_TipBox5(off:box-wire-cosmetic); event:TIP_ATTACK2 | — |
| `EF_TIP_BLOOD` | Key_Dev_M1_TipBox3 | Dev_M1_TipBox3(off:box-wire-cosmetic); event:ON_BLOOD | — |
| `EF_TIP_CANNON` | Key_Dev_M4_TipBox1 | Dev_M4_TipBox1(off:box-wire-cosmetic) | — |
| `EF_TIP_CONTROL` | Key_Dev_M1_TipBox1 | Dev_M1_TipBox1(off:box-wire-cosmetic); Eff_M1_Arrow2(on:entry-0x3d-on3/off1); timer:TF_DELAY_TIP_CONTROL+1s | — |
| `EF_TIP_CONTROL3` | Key_Dev_M3_TipBox3 | Dev_M3_TipBox3(off:box-wire-cosmetic); event:TIP_CONRTOL | — |
| `EF_TIP_CONVERSATION` | Key_Dev_M1_TipBox2 | Dev_M1_TipBox2(off:box-wire-cosmetic); event:TIP_CONVERSATION | — |
| `EF_TIP_JUMP` | Key_Dev_M1_ColBox11 | Dev_M1_ColBox11(off:box-wire-cosmetic); Eff_M1_Arrow2(off:entry-0x3d-on3/off1); Eff_M1_Arrow7(on:entry-0x3d-on3/off1); event:TIP_JUMP | — |
| `EF_TIP_JUMP2` | Key_Dev_M1_TipBox4 | Dev_M1_TipBox4(off:box-wire-cosmetic); event:TIP_JUMP2 | — |
| `EF_TIP_LEVER` | Key_Dev_M3_TipBox2 | Dev_M3_TipBox2(off:box-wire-cosmetic); event:TIP_LEVER | — |
| `EF_TIP_SKIP` | Key_Dev_M1_TipBoxSKIP | Dev_M1_TipBoxSKIP(off:box-wire-cosmetic); event:TIP_SKIP | — |
| `EF_TIP_SWAP` | Key_Dev_M3_TipBox1 | Dev_M3_TipBox1(off:box-wire-cosmetic); event:TIP_CANNON | — |
| `EF_TIP_WIVERN` | Key_Dev_M2_ColBox4 | Dev_M2_ColBox4(off:box-wire-cosmetic); event:MSG_M2_3 | — |
| `EF_WARP` | Key_Dev_M1_Portal | event:WarpTown | — |
| `ON_SCENE03` | timer/event | script:Z36_Event003@44.825; pause:1; Mon_M1_Kasias1(on:creature/other-0x6a); Mon_M1_Kasias2(on:creature/other-0x6a); Mon_M1_Kasias3(on:creature/other-0x6a); Dev_M1_TipBox5(on:box-wire-cosmetic) | Arrow1=s1 |
| `ON_SCENE04` | timer/event | script:Z36_Event004@76.719; pause:1 | Arrow1=s1, Arrow9=s3 |
| `ON_SCENE05` | timer/event | script:Z36_Event005@80.687; pause:1 | ColBox1=s3, Gate=s3, Arrow10=s3, Arrow16=s3, Arrow9=s1, DemonGateLeft=s1/f32768 |
| `ON_SCENE05_2` | timer/event | script:Z36_Event005_2@131.101; pause:1 | ColBox1=s3, Gate=s3, DemonGateRight=s1/f32768, Arrow2=s1, Arrow3=s3, Arrow4=s3 |
| `ON_SCENE05_3` | timer/event | script:Z36_Event005_3@155.999; pause:1 | DemonGateTop=s1/f32768, Warp=s3 |
| `ON_SCENE05_4` | timer/event | script:Z36_Event005_4@227.995; pause:1 | ColBox1=s3, Gate=s3, DemonGate=s1/f32768, Arrow1=s1, ColBox1=s1, Gate=s1 |
| `ON_SCENE08` | timer/event | script:Z36_Event008@275.828; pause:1; timer:TF_WARP+103s | ColBox4=s3, Portal=s3, Arrow15=s3 |
| `On_EventEnd` | timer/event | pause:0 | — |
| `TF_DELAY_TIP_CONTROL` | timer/event | event:TIP_CONRTOL2 | — |
| `TF_WARP` | timer/event | event:WarpTown | — |

## Record event table (56)

| Record | Aksi lab | Bukti live (cluster) |
|---|---|---|
| `CL_Tu_M1_Cai` | trigger:TUTORIAL_MSG_M2_1 | — |
| `CL_Tu_M1_Irise` | spawn:NPC_Tu_Crystal_N_1; spawn:MON_Tu_Crystal_N_1; handler:On_Scene04; Eff_M1_Arrow1(on:entry-0x3d-override(1, 0)); Eff_M1_Arrow9(on:entry-0x3d-on3/off1); Dev_M1_TipBox5(on:box-wire-cosmetic) | Arrow1=s1, Arrow9=s3 |
| `CL_Tu_M1_Irise-0` | BLOCKED-item-0x52sub15; tip:TIP_Tutorial018@34.918 | — |
| `CL_Tu_M1_Irise-1` | BLOCKED-item-0x52sub15; Eff_M1_Arrow1(on:entry-0x3d-override(1, 0)); handler:On_Scene03 | Arrow1=s1 |
| `CL_Tu_M1_Irise-2` | Eff_M1_Arrow1(on:entry-0x3d-override(1, 0)); Mon_M1_PotDesperate1(on:creature/other-0x6a); Mon_M1_PotDesperate2(on:creature/other-0x6a); Mon_M1_PotDesperate3(on:creature/other-0x6a); Eff_M1_Arrow4(on:entry-0x3d-on3/off1); Eff_M1_Arrow5(on:entry-0x3d-on3/off1); Eff_M1_Arrow6(on:entry-0x3d-on3/off1); trigger:TIP_ATTACK | — |
| `MSG_M2_3` | tip:TIP_Tutorial014@— | — |
| `Mon_Crystal1_Dead` | Dev_M1_ColBox1(on:gate-0x3d); Dev_M1_Gate(on:gate-0x3d); handler:On_Scene05; Eff_M1_Arrow10(on:entry-0x3d-on3/off1); Eff_M1_Arrow16(on:entry-0x3d-on3/off1); Eff_M1_Arrow9(on:entry-0x3d-override(1, 0)); Eff_M1_DemonGateLeft(on:entry-0x3d-break(1,32768)); Dev_M1_HUGEBox1(on:box-wire-cosmetic) | ColBox1=s3, Gate=s3, Arrow10=s3, Arrow16=s3, Arrow9=s1, DemonGateLeft=s1/f32768 |
| `Mon_Crystal2_Dead` | Dev_M2_ColBox1(on:gate-0x3d); Dev_M2_Gate(on:gate-0x3d); handler:On_Scene05_2; Eff_M1_DemonGateRight(on:entry-0x3d-break(1,32768)); Eff_M2_Arrow2(on:entry-0x3d-override(1, 0)); Eff_M2_Arrow3(on:entry-0x3d-on3/off1); Eff_M2_Arrow4(on:entry-0x3d-on3/off1); Dev_M2_HUGEBox1(on:box-wire-cosmetic) | ColBox1=s3, Gate=s3, DemonGateRight=s1/f32768, Arrow2=s1, Arrow3=s3, Arrow4=s3 |
| `Mon_Crystal3_Dead` | handler:On_Scene05_3; Eff_M1_DemonGateTop(on:entry-0x3d-break(1,32768)); Eff_M3_Arrow4(on:entry-0x3d-on3/off1); Eff_M3_Arrow5(on:DEAD-KEY); BLOCKED-text; Eff_M3_Warp(on:entry-0x3d-on3/off1); Dev_M3_HUGEBox1(on:box-wire-cosmetic) | DemonGateTop=s1/f32768, Warp=s3 |
| `Mon_Crystal4_Dead` | Dev_M4_ColBox1(on:gate-0x3d); Dev_M4_Gate(on:gate-0x3d); handler:On_Scene05_4; Eff_M1_DemonGate(on:entry-0x3d-break(1,32768)); Eff_M4_Arrow4(on:entry-0x3d-on3/off1); Eff_M4_Arrow5(on:entry-0x3d-on3/off1); Eff_M4_Arrow1(on:entry-0x3d-override(1, 0)); Dev_M1_ColBox1(on:gate-0x3d); Dev_M1_Gate(on:gate-0x3d); Dev_M4_HUGEBox1(on:box-wire-cosmetic) | ColBox1=s3, Gate=s3, DemonGate=s1/f32768, Arrow1=s1, ColBox1=s1, Gate=s1 |
| `Mon_HeadStone1_Dead` | (delegasi ke record anak) | — |
| `Mon_HeadStone1_Dead-0` | (delegasi ke record anak) | — |
| `Mon_HeadStone2_Dead` | (delegasi ke record anak) | — |
| `Mon_HeadStone2_Dead-0` | (delegasi ke record anak) | — |
| `Mon_HeadStone3_Dead` | (delegasi ke record anak) | — |
| `Mon_HeadStone3_Dead-0` | Eff_M3_Arrow1(on:DEAD-KEY); Eff_M3_Arrow2(on:DEAD-KEY); Eff_M3_Arrow3(on:DEAD-KEY) | — |
| `Mon_M1_BloodKnight_Dead` | handler:ON_SCENE08; Dev_M1_ColBox4(on:entry-0x3d-on3/off1); Eff_M1_Portal(on:entry-0x3d-on3/off1); Eff_M1_Arrow10(on:entry-0x3d-on3/off1); Eff_M1_Arrow15(on:entry-0x3d-on3/off1); tip:TIP_Tutorial021@83.424 | ColBox4=s3, Portal=s3, Arrow15=s3 |
| `Mon_M1_Kasias_Dead` | (delegasi ke record anak) | — |
| `Mon_M1_Kasias_Dead_1` | Eff_M1_Arrow1(on:entry-0x3d-on3/off1); trigger:TIP_CONVERSATION2 | — |
| `Mon_M1_StateDemon_Dead` | (delegasi ke record anak) | — |
| `Mon_M1_StateDesperate1_Dead` | Eff_M1_Arrow5(on:entry-0x3d-override(1, 0)); trigger:TIP_GETTING | — |
| `Mon_M1_StateDesperate1_Dead-0` | Eff_M1_Arrow4(on:entry-0x3d-on3/off1); Eff_M1_Arrow5(on:entry-0x3d-on3/off1); Eff_M1_Arrow6(on:entry-0x3d-on3/off1); Mon_M1_PotPalor(on:creature/other-0x6a); Eff_M1_Arrow8(on:entry-0x3d-on3/off1); trigger:TIP_SKILLCOMBO | — |
| `Mon_M1_StateDesperate2_Dead` | Eff_M1_Arrow4(on:entry-0x3d-override(1, 0)); trigger:TIP_GETTING | — |
| `Mon_M1_StateDesperate2_Dead-0` | Eff_M1_Arrow4(on:entry-0x3d-on3/off1); Eff_M1_Arrow5(on:entry-0x3d-on3/off1); Eff_M1_Arrow6(on:entry-0x3d-on3/off1); Mon_M1_PotPalor(on:creature/other-0x6a); Eff_M1_Arrow8(on:entry-0x3d-on3/off1); trigger:TIP_SKILLCOMBO | — |
| `Mon_M1_StateDesperate3_Dead` | Eff_M1_Arrow6(on:entry-0x3d-override(1, 0)); trigger:TIP_GETTING | — |
| `Mon_M1_StateDesperate3_Dead-0` | Eff_M1_Arrow4(on:entry-0x3d-override(1, 0)); Eff_M1_Arrow5(on:entry-0x3d-override(1, 0)); Eff_M1_Arrow6(on:entry-0x3d-override(1, 0)); Mon_M1_PotPalor(on:creature/other-0x6a); Eff_M1_Arrow8(on:entry-0x3d-override(1, 0)); trigger:TIP_SKILLCOMBO | — |
| `Mon_M1_StatePalor_Dead` | Eff_M1_Arrow8(on:entry-0x3d-on3/off1); Eff_M1_Arrow1(on:entry-0x3d-on3/off1); trigger:TIP_ITEMUSE | — |
| `Mon_M2_WivernKing_Dead` | spawn:NPC_Tu_Crystal_N_2; spawn:MON_Tu_Crystal_N_2; Dev_M2_Window(on:creature/other-0x6a); Dev_M2_WindowBox(on:creature/other-0x6a); Eff_M2_Arrow2(on:entry-0x3d-on3/off1); trigger:TIP_CRYSTAL | — |
| `Mon_M3_Arken_Dead` | (delegasi ke record anak) | — |
| `Mon_M4_AncientGolem_Dead` | spawn:NPC_Tu_Crystal_N_4; spawn:MON_Tu_Crystal_N_4; Eff_M4_Arrow1(on:entry-0x3d-on3/off1); Eff_M4_Arrow2(on:entry-0x3d-on3/off1); Eff_M4_Arrow3(on:entry-0x3d-on3/off1); tip:TIP_Tutorial012@76.72; Eff_M1_Arrow16(on:entry-0x3d-on3/off1); Eff_M1_Arrow10(on:entry-0x3d-on3/off1); Eff_M1_Arrow7(on:entry-0x3d-on3/off1) | Arrow1=s1, Arrow9=s3 |
| `ON_BLOOD` | tip:TIP_Tutorial017@— | — |
| `ON_GOLEM` | tip:TIP_Tutorial016@192.324 | ColBox2=s3 |
| `Off_Eff_M4_Arrow2` | Eff_M4_Arrow2(off:entry-0x3d-on3/off1) | — |
| `Off_Eff_M4_Arrow3` | Eff_M4_Arrow3(off:entry-0x3d-on3/off1) | — |
| `On_Eff_M4_Arrow2` | Eff_M4_Arrow2(on:entry-0x3d-on3/off1) | — |
| `On_Eff_M4_Arrow3` | Eff_M4_Arrow3(on:entry-0x3d-on3/off1) | — |
| `TIP_ATTACK` | tip:TIP_Tutorial004@15.124 | Arrow1=s1, Arrow4=s3, Arrow5=s3, Arrow6=s3 |
| `TIP_ATTACK2` | tip:TIP_Tutorial013@50.293 | — |
| `TIP_CANNON` | tip:TIP_Tutorial011@147.959 | — |
| `TIP_CONRTOL` | tip:TIP_Tutorial021@83.424 | — |
| `TIP_CONRTOL2` | tip:TIP_Tutorial001@7.146 | — |
| `TIP_CONVERSATION` | tip:TIP_Tutorial003@10.176 | Arrow3=s1, Arrow1=s3 |
| `TIP_CONVERSATION2` | tip:TIP_Tutorial023@74.345 | Arrow1=s3 |
| `TIP_CRYSTAL` | tip:TIP_Tutorial012@76.72 | Arrow1=s1, Arrow9=s3 |
| `TIP_GETTING` | tip:TIP_Tutorial005@17.822 | Arrow4=s1 |
| `TIP_ITEMUSE` | tip:TIP_Tutorial007@30.328 | Arrow8=s1, Arrow1=s3 |
| `TIP_JUMP` | tip:TIP_Tutorial002@— | — |
| `TIP_JUMP2` | tip:TIP_Tutorial008@87.624 | — |
| `TIP_LEVER` | tip:TIP_Tutorial010@159.692 | — |
| `TIP_SKILL` | tip:TIP_Tutorial006@25.643; trigger:TUTORIAL_MSG_M1_7 | Arrow6=s1, Arrow8=s3 |
| `TIP_SKILLCOMBO` | tip:TIP_Tutorial006@25.643 | Arrow6=s1, Arrow8=s3 |
| `TIP_SKIP` | tip:TIP_Tutorial019@— | — |
| `TIP_SWAP` | tip:TIP_Tutorial009@— | — |
| `TIP_WARP` | tip:TIP_Tutorial015@— | — |
| `WarpTown` | startpoint:Chico_Beach03 | — |
| `WarpTown_01` | startpoint:T_Chico; unknown:ach03 | — |

## Gap terverifikasi mekanis

- `item cu_HPPotion_Deluxe` (CL_Tu_M1_Irise-0/-1): BLOCKED. Carrier live adalah S2C `0x52` subtype 15 (handler `0x4e7668`: count + array dword item; decompile 9 Des). Entry dword adalah kunci penuh 32-bit pada map item client (`0x4a21bd` membandingkan dword utuh, bucket dari 16 bit rendah) — bukan hash nama sederhana (crc32/fnv1a/fnv1/djb2/sdbm untuk `cu_HPPotion_Deluxe` semua tidak cocok dengan dword teramati) dan tidak statis antar-frame untuk item yang sama (Irise-0 `50fa9b86` vs Irise-1 `a6029b86`, 16 bit tinggi sama). Rumus packing kunci oleh loader item belum terlacak sampai fungsi insert-nya. Dampak gameplay rendah: template tas awal lab sudah membawa potion.
- `text @Tutorial_W_D2@` (Mon_Crystal3_Dead): BLOCKED, keluarga frame `0x52` yang sama pada cluster t=156,012.
- `box-wire-cosmetic` SELESAI 9 Des: aktivasi trigger box BBox sekarang tanpa wire frame (hanya state armed server-side), sama seperti live yang tidak pernah men-spawn/mem-frame box itu. Test yang mengunci urutan lama diperbarui ke urutan status live.
- `Key_Dev_M3_Lever` (Switch_lever_01, row 830) SELESAI 9 Des: laporan pengguna "tuas tidak terlihat" sesudah warp. Lever tidak ada di InitZone-off sehingga lab menganggapnya sudah ter-spawn padahal fixture tidak pernah membawanya. Sekarang masuk entry states (fieldC 0/tail 0, sama seperti burst live t=1,289) dan pemakaian lewat C2S `0x3d` (body id u16, live t=162,998) dijawab status state 1. Entry-device dikeluarkan dari set spawned awal supaya tidak ada device entry yang hilang dengan pola yang sama.
- `Key_Dev_M3_Bridge` (TU_Bridge, row 587): UNKNOWN. Tidak ada frame spawn device di entry burst live untuk row ini, tetapi ada frame status berkala (state 3 di t=129,427 dan t=163,002). Lab tidak men-spawn-nya; belum ada laporan visual bridge hilang, jadi dibiarkan dan dicatat di sini.
- Action bar SELESAI 9 Des: bar adalah data server — tabel 60-slot per halaman diisi frame `0x16` sub0xe2, dan skill hanya tampil bila ada di owned list sub0xe0. Entry hasil generate (warp) sebelumnya tidak mengirim learned block di body spawn, frame owned, maupun frame bar, jadi karakter hasil rebuild mulai dengan bar kosong. Sekarang jalur tutorial mengirim `quickSlots:true` bersama `stats:true` dan worker menerapkan blok learned + bitmap + frame owned/bar yang sama seperti jalur createFixture. Spec bar lab (`quick-slots.json`): A=2334 Windspin_TU, S=49 Quickmove, D/F potion HP/MP deluxe; learned `[201,244,246,37,31,49,13]`, owned `[2334,49,13]`. Atas permintaan pengguna (9 Des), empat skill warrior ditambahkan sesudah potion (slot G..): Sword Crash 547, Sword Blast 521, Earthquake 534, Shadow Strike 267 (baris level-1 dari `skill_list.xtb`, job JG_W5/JG_W_ALL) — masuk bar + owned, sengaja tidak masuk learned block body karena jalur itu yang terbukti crash di client SE (§11.21–11.25). Tidak ada grant skill selama tutorial di sumber mana pun (script `.gm`/`.evt` nol action skill; capture nol C2S learn, frame `0x61` hanya sinkron SP) — ingatan "banyak skill diberikan" cocok dengan owned list karakter template Lv70 milik live, bukan progresi di dalam tutorial. Koreksi lanjutan 9 Des: trio TU live 2331/2332/2333 juga ditambahkan ke bar+owned sesudah Shadow Strike retail, dan penempatan akhir yang terbukti tampil di client SE adalah sekuensial dari slot 0 di blok pertama — run dengan offset slot 60 tampil kosong total, jadi halaman huruf pada contoh retail adalah susunan build lain.
- DEAD-KEY: `Key_Eff_M3_Arrow5` (Mon_Crystal3_Dead), `Key_Eff_M3_Arrow1/2/3` (Mon_HeadStone3_Dead-0). Tidak ada placement di katalog spawn Qeon maupun entry burst live; lab `pending` dan live tidak mengirim frame — berperilaku sama, bukan bug yang terlihat.
- `box-wire-cosmetic`: aksi object pada binding BBox (TipBox/ColBox/HUGEBox) lab kirim `0x6a`/`0x68` untuk object yang tidak pernah di-spawn ke client; live hanya memakai state server. Tanpa efek visual karena lookup client gagal diam-diam (terbukti di run lab). Kandidat fix batch wire-fidelity terpisah, bukan sekarang.
- `unknown ach03` (WarpTown_01): dikecualikan dengan sengaja, varian KR di luar client ini.
- Aksi entry-device tanpa frame di capture (Arrow11 on di EF_SceneInfo02, M3 Arrow4/5, M4 Arrow4/5): lab mengirim default `0x3d` on; capture Clonia tidak punya frame-nya. Divergensi mungkin ada di server Clonia, bukan di sumber Qeon; efek visualnya kecil karena device-nya sudah entry-spawn terlihat.

## Konstanta: terukur langsung vs bracket

Diukur langsung dari capture/tabel (9 Des 2026): kecepatan jalan client 600 unit/dtk (296 laporan posisi, plafon sampel 598,5), interval sync TU_Step/fire 4,5 dtk (79 frame, median 4,512), dimensi box dari nama row MIF, timer dari script `.gm`, fieldC/tail/state dari entry burst dan cluster status.

Masih bracket atau tuning lab yang disengaja: radius warp gerbang 120 (di antara laporan hidup 67 dan tidak-hidup 204; bounds mesh teleport hanya 0,5 unit lokal tanpa skala di MIF), slack vertikal box 150 (y MIF belum terbukti base vs centre), cooldown fountain 1,0 dtk (sengaja menyimpang dari live 2,0-2,6 demi rasa, didokumentasikan di HANDOFF). Radius HUGEBox sudah eksak 10000: MIF membawa bounds placement -10000..10000 dan mesh `BG_ground_weather.PBM` terverifikasi kubus 20000 (parser mesh emu dipakai sebagai metode, bounds dihitung dari vertex aslinya).
