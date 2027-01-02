#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUTPUT_ARG="${1:-dist/shera}"
case "$OUTPUT_ARG" in
  /*) OUTPUT="$OUTPUT_ARG" ;;
  *) OUTPUT="$ROOT/$OUTPUT_ARG" ;;
esac
OUTPUT_DIR="$(dirname "$OUTPUT")"
mkdir -p "$OUTPUT_DIR"
BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT

CC="${CC:-cc}"
JSONC="$ROOT/third_party/json-c"
INCLUDE="$JSONC/json-c"
CRYPTO_ARCHIVE="$("$CC" -print-file-name=libcrypto.a)"
if [[ ! -f "$CRYPTO_ARCHIVE" || "$CRYPTO_ARCHIVE" == "libcrypto.a" ]]; then
  echo "static libcrypto.a is required (install the OpenSSL development package)" >&2
  exit 1
fi
OPENSSL_VERSION="$(openssl version 2>/dev/null | awk '{print $2}')"
case "$OPENSSL_VERSION" in
  3.5.5*) ;;
  *)
    echo "expected pinned OpenSSL 3.5.5; found ${OPENSSL_VERSION:-unknown}" >&2
    exit 1
    ;;
esac

JSON_SOURCES=(
  arraylist.c debug.c json_c_version.c json_object.c json_object_iterator.c
  json_tokener.c json_util.c json_visit.c linkhash.c printbuf.c random_seed.c
  strerror_override.c json_pointer.c json_patch.c
)
JSON_OBJECTS=()
for source in "${JSON_SOURCES[@]}"; do
  object="$BUILD_DIR/${source%.c}.o"
  "$CC" -D_GNU_SOURCE -std=c11 -Os -w -ffunction-sections -fdata-sections \
    -I"$INCLUDE" -I"$JSONC" -c "$JSONC/$source" -o "$object"
  JSON_OBJECTS+=("$object")
done

"$CC" -D_GNU_SOURCE -std=c11 -Os -Wall -Wextra -Werror \
  -ffunction-sections -fdata-sections \
  -I"$ROOT/third_party" -I"$INCLUDE" \
  "$ROOT/native/shera_main.c" \
  "$ROOT/native/shera_lexer.c" \
  "$ROOT/native/shera_expr_parser.c" \
  "$ROOT/native/shera_program_parser.c" \
  "$ROOT/native/shera_pkg_verify.c" \
  "$ROOT/native/shera_acceptance_runner.c" \
  "${JSON_OBJECTS[@]}" \
  -o "$BUILD_DIR/shera" -static -Wl,--gc-sections -lcrypto -ljitterentropy -lz -lzstd -ldl -pthread -lm

if command -v strip >/dev/null 2>&1; then
  strip --strip-all "$BUILD_DIR/shera"
fi
install -m 0755 "$BUILD_DIR/shera" "$OUTPUT"
echo "STATIC_BINARY=$OUTPUT"
file "$OUTPUT"
if ldd "$OUTPUT" >"$BUILD_DIR/ldd.txt" 2>&1; then
  cat "$BUILD_DIR/ldd.txt"
fi
if ! grep -Fq "not a dynamic executable" "$BUILD_DIR/ldd.txt"; then
  cat "$BUILD_DIR/ldd.txt" >&2
  echo "standalone build is not fully static" >&2
  exit 1
fi
stat -c 'SHERA_BINARY_SIZE_BYTES=%s' "$OUTPUT"
