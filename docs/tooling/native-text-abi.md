# E1-C — Direct Text ABI and lifetime contract

Status: **design locked; implementation OPEN**. This document defines only the direct-Text fragment already admitted by E1-A. It does not enable Text in forms, shapes, lists, Option/Result, or other aggregates; those remain E4 work. The canonical EBNF and SHERA-SPEC v0.1.2 remain unchanged.

## 1. Semantic invariants

- Text is a valid UTF-8 byte sequence at every public ABI boundary.
- `len` is the number of UTF-8 bytes, not Unicode scalar values or grapheme clusters.
- Equality/inequality, concatenation, and `contains` are byte-wise and preserve the exact input bytes. No normalization or locale behavior is implied.
- Interpreter, native C, and WASM must agree on results and failure categories for the same byte corpus.
- Unsupported Text contexts/operations remain rejected or UNKNOWN; E1-C does not widen E1-A's semantic fragment.

## 2. ABI representation

The internal C representation is a non-owning view:

```c
struct shera_text {
    const uint8_t *ptr;
    uint32_t len;
};
```

At the exported act boundary, every Text parameter is flattened to a pointer/length pair; the compiler must not rely on target-specific C struct argument or return conventions. A Text-returning act writes one `shera_text` view through an explicit out-parameter and returns a status code. The same logical ABI is used on native and wasm32: pointer values are native pointers on native builds and 32-bit linear-memory offsets on wasm32. The host owns the input bytes and out-parameter storage; the act owns only its per-invocation arena allocations.

The exported boundary is restricted to direct Text parameters/return values. Mixed aggregate/Text payloads, Text nested in aggregates, callbacks, and escaping Text references are explicitly rejected. Existing non-Text scalar lowering remains unchanged.

## 3. Per-invocation arena and bounded allocation

- Each loaded native library instance or WASM module instance has one isolated Text arena of at most **1 MiB**. No process-global arena is shared between distinct loaded instances.
- At the beginning of each exported act invocation, the arena cursor is reset. Incoming Text bytes are validated as UTF-8 and copied into the arena before act evaluation. Text literals and concatenation results are also materialized in that arena.
- Every allocation checks integer overflow and remaining capacity before writing. No partial result is exposed after allocation failure.
- Every Text allocation reserves `len + 1` bytes (with checked addition), copies exactly the `len` payload bytes, and writes one explicit `0x00` byte at offset `len`. The logical Shera length remains `len`; the terminator is outside the Text payload and is never included in `len`, equality, concatenation, or `contains`. This applies to incoming Text copies, literals, and concatenation results stored in the arena.
- The `ptr + len` pair remains authoritative. The trailing NUL is an interoperability sentinel, not a replacement for length-aware access. A C API that treats the pointer as a NUL-terminated string must not be used on payloads containing an embedded NUL unless that API's truncation semantics are explicitly intended; length-aware C APIs are preferred. Shera must not silently pass arbitrary Text to a C-string API and assume the sentinel makes embedded NUL safe.
- Arena exhaustion is a deterministic runtime guard failure with category `TEXT_ARENA_EXHAUSTED`; invalid input is rejected with category `TEXT_INVALID_UTF8`; malformed/null pointer-length pairs are rejected with category `TEXT_ABI_INVALID`; failed ask/vow guards retain the existing pact-guard category.
- Runtime-monitored arena usage and failures are recorded by the host execution adapter in the runtime ledger. A build-time DSA proof does not remove these runtime checks.

## 4. Return-view lifetime

A Text value returned from an act is a borrowed view into that instance's arena. **It is valid only until the next act invocation on the same loaded instance.** The host must copy the returned bytes before making that next invocation. A call on a different loaded instance does not invalidate the view. The host must never retain or dereference an old view after the next call on its owning instance.

The acceptance test must call the same act twice on one instance: copy the first result into host-owned memory, perform the second call (which resets/reuses the arena), then verify that the first host copy is unchanged and the second result is correct. This is an explicit FFI lifetime rule, not a general source-language ownership system.

## 5. WASM memory contract

WASM uses the same pointer/length and status semantics, with all pointers represented as wasm32 linear-memory offsets. The host validates every offset/length range against the current memory size before reading or writing. Returned bytes must be copied by the host before the next call on that module instance. Memory growth must not be used to disguise an arena-budget violation; the Text arena remains capped at 1 MiB per instance. Out-of-bounds pointers, invalid UTF-8, and exhausted arena fail closed.

## 6. Proof, trust, and cache binding

- Bump `LOWERING_SEMANTICS` when this ABI is implemented; old native/WASM proof artifacts and generated code must not be reused under the new identity.
- Keep DSA semantics identity distinct from lowering identity. A new ABI does not upgrade UNKNOWN or BREACH to PROVEN.
- Strict policy rejects BREACH and rejects UNKNOWN unless the exact admitted runtime-guard policy explicitly allows retained guards. No artifact is emitted after BREACH.
- The signed Ed25519 manifest/sidecar binds the generated artifact digest, source-tree hash, DSA semantics, lowering semantics, target, toolchain identity, and policy as it does for existing targets.
- Existing transitive bring gates remain mandatory for native and WASM builds.

## 7. Acceptance required for E1-C closure

1. Differential parity across interpreter, native, and WASM for Text byte length, equality, contains, and concatenation over ASCII, accented UTF-8, emoji, CJK, and mixed strings.
2. Same-instance consecutive-call lifetime test; host copy of call 1 remains unchanged after call 2 resets/reuses the arena.
3. Arena allocation beyond 1 MiB produces `TEXT_ARENA_EXHAUSTED` with no partial output on all three execution paths.
4. Invalid UTF-8 and malformed pointer/length pairs are rejected at the native and WASM ABI boundaries with the specified categories; interpreter boundary uses the corresponding category.
5. Unsupported aggregate/nested Text cases remain explicitly rejected; no E4 scope leaks into E1-C.
6. Existing E1-A, E2-A, E1-B, native scalar, WASM B3, capability, strict-trust, and full regression suites pass.
7. All implementation, tests, generated ABI documentation, tutorial, HONESTY, CHANGELOG, and version/semantics identity updates are included in the same accepted implementation commit. E1-C closes only on one exact Runner commit where every acceptance item passes.


## Runtime groundwork recorded in this commit

The interpreter now charges each Text materialization against a per-top-level-call 1 MiB arena budget, reserves the trailing NUL byte, rejects invalid UTF-8 with the stable `TEXT_INVALID_UTF8` category, and rejects exhaustion with `TEXT_ARENA_EXHAUSTED`. A reusable runtime contract module also models borrowed-view invalidation and validates WASM32 pointer/length ranges.

**This is not the complete E1-C ABI implementation.** The C compiler lowering, native shared-library ptr+len marshaling, authenticated WASM execution integration, and cross-target parity/lifetime acceptance are still OPEN. The runtime helper tests are not evidence of native/WASM execution parity.


## Implemented direct ABI subset (checkpoint)

The current implementation checkpoint emits a status-returning C ABI for acts whose parameters are all direct Text values and whose return is Text, Bool, or Int. Each Text argument is flattened to const uint8_t pointer plus uint32_t length; Text results use pointer and length out-parameters. Scalar results use an out-value pointer because the function return is reserved for the stable status category. Shera Int results are represented as signed 64-bit values; Text.len is bounded by the 1 MiB arena and therefore fits this ABI representation.

Status values are fixed: 0 success, 1 TEXT_ARENA_EXHAUSTED, 2 TEXT_INVALID_UTF8, 3 TEXT_ABI_INVALID, and 4 PACT_GUARD_BREACH. The native host marshals UTF-8 bytes with an explicit length and copies Text output before returning it. The WASM host writes arguments into a host-owned scratch region in linear memory, passes wasm32 offsets, checks the returned view against the module's Text arena, and copies the bytes before returning.

The accepted expression subset currently includes direct identifiers, Text literals, Text.len, Text equality/inequality, Text.contains, Text concatenation, Boolean composition, and Int comparisons. Only a single give expression is admitted. Mixed Text/non-Text parameters, foreign acts, effects, proof/runtime budgets, local bindings, loops, matches, nested aggregate Text, and other unsupported forms fail closed.

This is a bounded E1-C implementation slice, not closure. The Runner must compile and execute the new native/WASM tests, the authenticated exec-native/exec-wasm paths, and all existing regressions on one exact commit before E1-C can be accepted.


The E1-C Text lowering version is tracked separately as e1c-text-ptr-len-arena-v1. The pre-existing scalar/aggregate lowering identity remains f3-a2-dsa-parity-c-v2; this avoids invalidating unrelated scalar proof fixtures while binding Text artifacts to the new ABI identity in their per-act manifest record and the signed text_abi_semantics field.


Native C uses a thread-local 1 MiB arena per loaded library image, so concurrent host threads do not share or race over a borrowed Text view. The native host copies the result synchronously on the invoking thread before returning. WASM uses one arena in each module instance. This thread isolation is stricter than a single shared native arena: calls on another native thread do not invalidate the first thread's view, while the next invocation on the same thread resets it.
