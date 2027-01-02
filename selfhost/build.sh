#!/bin/sh
# Rebuild shc from the committed C seed. Needs only a C11 compiler and sh.
#   sh selfhost/build.sh                  build build/shc and check the fixed point
#   sh selfhost/build.sh --update-seed    after editing shc.sx: refresh seed.c
set -eu
cd "$(dirname "$0")"
CC=${CC:-cc}
FLAGS="-std=c11 -O1 -Wall -Werror -Wno-unused-function -I../native/selfhost"
OUT=../build
mkdir -p "$OUT"
$CC $FLAGS ../native/selfhost/seed.c -o "$OUT/stage1"
"$OUT/stage1" < shc.sx > "$OUT/stage2.c"
$CC $FLAGS "$OUT/stage2.c" -o "$OUT/stage2"
"$OUT/stage2" < shc.sx > "$OUT/stage3.c"
$CC $FLAGS "$OUT/stage3.c" -o "$OUT/shc"
"$OUT/shc" < shc.sx > "$OUT/stage4.c"
cmp "$OUT/stage3.c" "$OUT/stage4.c" || { echo "FAIL: no fixed point" >&2; exit 1; }
if [ "${1:-}" = "--update-seed" ]; then
    cp "$OUT/stage3.c" ../native/selfhost/seed.c
    echo "native/selfhost/seed.c updated"
else
    cmp ../native/selfhost/seed.c "$OUT/stage3.c" || { echo "FAIL: seed.c is stale; run with --update-seed and review the diff" >&2; exit 1; }
fi
echo "OK: shc is self-hosted (fixed point reached), binary at build/shc"
