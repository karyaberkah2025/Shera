#!/bin/sh
# Rebuild shc from the committed, deterministic gzip-compressed C seed.
# The build and its fixed-point check need only sh, gzip and a C11 compiler.
#   sh selfhost/build.sh                  build build/shc and check the fixed point
#   sh selfhost/build.sh --update-seed    refresh native/selfhost/seed.c.gz
set -eu
cd "$(dirname "$0")"
CC=${CC:-cc}
FLAGS="-std=c11 -O1 -Wall -Werror -Wno-unused-function -I../native/selfhost"
OUT=../build
mkdir -p "$OUT"
gzip -dc ../native/selfhost/seed.c.gz > "$OUT/seed.c"
$CC $FLAGS "$OUT/seed.c" -o "$OUT/stage1"
"$OUT/stage1" < shc.sx > "$OUT/stage2.c"
$CC $FLAGS "$OUT/stage2.c" -o "$OUT/stage2"
"$OUT/stage2" < shc.sx > "$OUT/stage3.c"
$CC $FLAGS "$OUT/stage3.c" -o "$OUT/shc"
"$OUT/shc" < shc.sx > "$OUT/stage4.c"
cmp "$OUT/stage3.c" "$OUT/stage4.c" || { echo "FAIL: no fixed point" >&2; exit 1; }
if [ "${1:-}" = "--update-seed" ]; then
    gzip -n -9 -c "$OUT/stage3.c" > ../native/selfhost/seed.c.gz
    echo "native/selfhost/seed.c.gz updated"
else
    cmp "$OUT/seed.c" "$OUT/stage3.c" || { echo "FAIL: seed.c.gz is stale; run with --update-seed and review the diff" >&2; exit 1; }
fi
echo "OK: shc is self-hosted (fixed point reached), binary at build/shc"
