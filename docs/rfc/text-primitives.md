# B9 — Minimal Text Primitives

## Status

B9 defines three additive builtins. List building remains OPEN for B10.

## Syntax and types

- `byte_at[t, i] give Int` returns the unsigned UTF-8 byte at zero-based byte offset `i`, in 0..255.
- `slice[t, a, b] give Text` returns the half-open byte range `[a, b)`.
- `text_from_byte[v] give Text` constructs one ASCII byte, requiring `v` in 0..127.

Builtin calls use square-bracket, comma-separated syntax, consistent with `read_text[cap, path]`. Text `.len` remains a byte length.

## Required contracts

Vows:

- `byte_at`: `result >= 0 && result <= 255`
- `slice`: `result.len == b - a`
- `text_from_byte`: `result.len == 1`

Asks:

- `byte_at`: `i >= 0 && i < t.len`
- `slice`: `a >= 0 && b <= t.len && a <= b`
- `text_from_byte`: `v >= 0 && v <= 127`

Runtime guards remain mandatory whenever the preconditions are not statically proven. Invalid bounds must be controlled pact guard breaches.

## UTF-8 runtime boundary

Indices and lengths are bytes, not Unicode scalar indexes. The existing 1 MiB Text arena remains the only allocator and validates every produced Text. A slice splitting a UTF-8 code point is rejected as `TEXT_INVALID_UTF8`; exhausted arena storage is `TEXT_ARENA_EXHAUSTED`. UTF-8 validity is a runtime invariant, deliberately not a DSA vow.

## DSA encoding

Text is represented as Z3 sequences of 8-bit bytes:

- `byte_at`: `bv2int(seq_nth(t, i), false)`
- `slice`: `seq_extract(t, a, b-a)`
- `text_from_byte`: `seq_unit(int2bv(8, v))`

Because upstream specifies `seq_nth` as underspecified out of range, the DSA fragment requires the explicit range asks above before encoding these calls. Without the asks, verification remains UNKNOWN and runtime guards remain active. Symbolic Text validity remains fail-closed UNKNOWN. The three operations are additive; existing DSA, lowering, and Text-lowering semantic identifiers are unchanged.

## Native and WASM ABI

Native shared objects and WASM use the existing Text ptr+len ABI and existing arena. Helper failures propagate through the established status return path. Text-returning operations use the Text ABI; a scalar executable expression may consume a Text result through a scalar property such as `slice[t, a, b].len`.

## OPEN

List building is B10. This RFC does not claim a completed lexer or a self-hosted compiler.
