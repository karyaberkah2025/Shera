#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
cc -std=c11 -Wall -Wextra -Werror -I"$ROOT/native" \
  "$ROOT/native/shera_lexer.c" "$ROOT/native/shera_expr_parser.c" \
  "$ROOT/native/shera_program_parser.c" "$ROOT/native/tests/test_program_parser.c" \
  -o "$BUILD/test-program-parser"
"$BUILD/test-program-parser"
