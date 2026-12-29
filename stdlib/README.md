# Standard-library readiness: Option and Result

Status: **concrete tagged-shape foundations only; generic Option/Result runtime support is not ready**.

- `option.sx` declares `MaybeInt = None | Some[Int]`.
- `result.sx` declares `Outcome = Ok[Int] | Err[Text]`.
- These are closed `shape` declarations, not generic `Option<T>` or `Result<T,E>` aliases.
- The interpreter supports tagged shape values, payload validation, and exhaustive matching. The checker rejects non-exhaustive matches.
- The DSA does not prove arbitrary shape-valued function contracts or opaque Text payloads. Such obligations must remain `UNKNOWN`; exhaustive checker acceptance is not a substitute for a Tier 2 semantic proof.
- Generic `Option<T>` and `Result<T,E>` are recognized by the parser/checker, but the interpreter intentionally fails closed with `RuntimeGuardError`. Do not use them as executable runtime types yet.
- No `unwrap` helper is shipped: an unchecked unwrap would be misleading while generic runtime semantics and DSA coverage are absent.

Readiness gate for a future standard-library release: define generic runtime representation and constructor semantics, implement safe elimination APIs, add positive/negative runtime tests, and extend DSA or explicitly retain runtime guards for unsupported values. Only then can these names be advertised as verified generic standard-library types.
