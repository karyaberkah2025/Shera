#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
cc -std=c11 -Wall -Wextra -Werror -I"$ROOT/native" \
  "$ROOT/native/shera_lexer.c" "$ROOT/native/shera_expr_parser.c" \
  "$ROOT/native/tests/test_expr_parser.c" -o "$BUILD/test-expr-parser"
"$BUILD/test-expr-parser"
