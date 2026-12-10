#!/bin/bash
# Ambil backtrace semua thread dari Hevaid-Dual.exe Wine saat client freeze.
# Pemakaian: qeon/tools/gdb_freeze_dump.sh [outfile]
#  - mencari semua PID proses client (wine memfork 1 proses per thread Windows)
#  - attach gdb batch ke setiap PID, dump "thread apply all bt" + register utama
# Aman untuk freeze: setelah dump client tetap berjalan (detach), boleh ditutup manual.
set -u
OUT="${1:-/tmp/qeon-lab/freeze-bt-$(date +%H%M%S).txt}"

mapfile -t PIDS < <(pgrep -f "Hevaid-Dual.exe" | sort -u)
if [ "${#PIDS[@]}" -eq 0 ]; then
    echo "TIDAK ADA proses Hevaid-Dual.exe — client sudah mati/ditutup? (wineserver masih hidup = client crash exit)" >&2
    exit 1
fi

echo "PROSES: ${PIDS[*]}" | tee "$OUT"
for pid in "${PIDS[@]}"; do
    comm=$(cat "/proc/$pid/comm" 2>/dev/null || echo "?")
    threads=$(ls /proc/"$pid"/task 2>/dev/null | wc -l)
    echo "==== PID $pid comm=$comm threads=$threads t=$(date +%H:%M:%S) ====" >> "$OUT"
    timeout 25 gdb -p "$pid" -batch \
        -ex "set pagination off" \
        -ex "echo ===INFO===\n" \
        -ex "info threads" \
        -ex "echo ===BT-ALL===\n" \
        -ex "thread apply all bt 25" \
        >> "$OUT" 2>&1
    if [ $? -ne 0 ]; then
        echo "---- gdb attach PID $pid gagal/timeout (lanjut PID berikut) ----" >> "$OUT"
    fi
done
echo "selesai -> $OUT"
