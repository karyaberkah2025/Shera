#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cc -std=c11 -Wall -Wextra -Werror -pedantic -I"$ROOT/native" "$ROOT/native/shera_lexer.c" "$ROOT/tests/native_lexer/test_lexer.c" -o "$TMP/test-lexer"
"$TMP/test-lexer"
echo "SIP-1 NATIVE LEXER ACCEPTANCE: PASS"
