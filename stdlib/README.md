# Standard-library readiness

## Concrete safe primitives

`safe_primitives.sx` currently provides:

- `safe_div(a, b)`: scalar integer division with `ask b != 0` and a postcondition matching Shera's truncating integer division.
- `safe_div_exact(a, b)`: integer division guarded by both a non-zero divisor and an exact-divisibility precondition.

These are deliberately concrete scalar acts, not generic abstractions. Their Tier 2 status is gated by CI tests that require PROVEN results and exercise runtime rejection of invalid inputs.

## Option and Result

Status: **concrete tagged-shape foundations only; generic Option/Result runtime support is not ready**.

- `option.sx` declares `MaybeInt = None | Some[Int]`.
- `result.sx` declares `Outcome = Ok[Int] | Err[Text]`.
- These are closed `shape` declarations, not generic `Option<T>` or `Result<T,E>` aliases.
- The interpreter supports tagged shape values, payload validation, and exhaustive matching. The checker rejects non-exhaustive matches.
- DSA supports a bounded single top-level match over a closed shape, but does not prove arbitrary shape-valued contracts or opaque Text payloads. Unsupported obligations must remain `UNKNOWN`; exhaustive checker acceptance is not a substitute for Tier 2 semantic proof.
- Generic `Option<T>` and `Result<T,E>` are recognized by the parser/checker, but the interpreter intentionally fails closed with `RuntimeGuardError`. Do not use them as executable runtime types yet.
- No `unwrap` helper is shipped.

## Explicit limitation

The interpreter supports list values and runtime indexing guards, but DSA does not model general lists, `List.len`, or symbolic list indexing. Therefore a generic or concrete `safe_get` cannot currently be advertised as statically proven free of out-of-bounds access. That capability remains outside the v0.2 verified standard-library boundary.

Readiness gate for a future standard-library release: define generic runtime representation and constructor semantics, implement safe elimination APIs, extend DSA or explicitly retain runtime guards for unsupported values, and add positive/negative tests. Only then can generic wrappers or list-indexing safety be advertised as statically verified.
