# F2 — Verified Data and Error Handling: Technical Design

Status: F2-A GREEN; F2-B GREEN; F2-C GREEN; F2-D GREEN. F2 is closed on Runner #365.
Target branch: `main`.
Constraints: no EBNF changes; Packages A–D remain closed; no native backend in F2.
F2 closes only when every gate has its own passing CI acceptance and its limitations are recorded in `HONESTY.md`.

## Audit baseline

The audit of the current `main` revision found:

- The parser already accepts list literals and postfix indexing.
- The checker already infers `List<T>`, validates integer list indices, and recognizes `.len`.
- The interpreter already validates list element types at act boundaries, evaluates `.len`, evaluates indexing, and raises `RuntimeGuardError` for negative or out-of-range indices. The CLI maps runtime guards to exit code 6.
- Existing interpreter tests cover list element validation and length, but did not cover successful indexing, negative/out-of-range indexing, or the CLI exit code.
- DSA has no symbolic List representation. Its SMT type encoder supports Bool, Int, and signed Int8/16/32/64 only. `translate` treats `.member` as a record field and rejects non-variant calls, so List length/indexing cannot be proved.
- Generic `Option<T>` and `Result<T,E>` pass type-arity validation but are explicitly rejected by runtime validation. Existing `stdlib/option.sx` and `stdlib/result.sx` are concrete shapes (`MaybeInt` and `Outcome`), not generic wrappers.
- Closed-shape matching exists in the interpreter and a bounded single top-level match fragment exists in DSA. Nested/multiple matches and opaque Text payload proof remain unsupported.
- The grammar has no generic function declarations, lambda expressions, or first-class function type syntax. Generic user-defined types are also unsupported.

## F2-A — Runtime Collections

Scope:
- Preserve the existing `List<T>` runtime implementation.
- Lock down `List<Int>` literal construction, `.len`, valid indexing, and element validation with regression tests.
- Negative indices and indices equal to or greater than length must raise `RuntimeGuardError`; CLI execution must return exit code 6.
- No list mutation, append, slicing, nested lists, or arbitrary generic collection claim is included in this gate.

Acceptance:
1. A List literal returns the expected element through indexing.
2. `.len` returns the exact runtime length.
3. Negative index, index == length, and indexing an empty list at zero raise the runtime guard.
4. CLI reports exit code 6 for an out-of-bounds access.
5. Wrong element types remain rejected at the act boundary.

F2-A evidence: Runner #347 (GitHub Actions run 52477367886) completed SUCCESS on commit 4093ad3c6f3ab43795cd0a44822b81ccc908c377. The unified acceptance pack ran 338 tests successfully, including the new valid-index, out-of-bounds, and CLI-exit-code-6 regression tests.

F2-B evidence: Runner #352 (GitHub Actions run 52478998055) completed SUCCESS on commit 72b169e9896582a71291b6d99f2c9af3a457eb70. The unified acceptance pack ran 343 tests; the dedicated F2-A and F2-B CI steps passed; the five DSA List controls passed; and core engineering readiness reported PASS. This closes F2-B within the explicit List<Int> proof scope below.

## F2-B — Sound DSA Collections

Initial proof domain: immutable `List<Int>` parameters and expressions, integer indices, and the existing straight-line symbolic body fragment. No list mutation, nested lists, symbolic list equality, or arbitrary element types.

Proposed symbolic representation:
- Model each symbolic list as a pair: a non-negative mathematical integer length and an SMT array from mathematical integer indices to mathematical integer elements.
- A list parameter receives a symbolic length and symbolic array. A list literal receives its exact length and an array populated with its literal elements.
- `items.len` translates to the symbolic length.
- `items[index]` translates to array select.
- Each indexing operation creates an independent safety obligation: `0 <= index && index < items.len`. The obligation must be implied by the act's asks and the path constraints at that program point. It must not be assumed merely because the expression is being evaluated.
- An unproved safety obligation is BREACH with a concrete index/length counterexample. Unsupported list forms remain UNKNOWN.
- Extend the DSA semantics version and bind the new version into artifact/ledger metadata. Old artifacts must not be treated as if they used the new semantics.

Acceptance:
1. Guarded `safe_get` over `List<Int>` proves PROVEN at Tier 2.
2. An index equal to length and an unguarded index each produce BREACH with concrete index and length.
3. Runtime guard behavior agrees with DSA counterexamples for concrete reproductions.
4. Valid concrete indices execute and return the same selected element represented by the symbolic expression.
5. Unsupported element/container expressions return UNKNOWN, never PROVEN.
6. Negative controls ensure the safety obligation cannot be discharged by a postcondition unrelated to index bounds.

Implementation note: the current Z3 C API bridge does not expose array sorts/select/store. F2-B must add and test those bindings (or another formally equivalent encoding) rather than approximating a list with a fixed number of scalar slots. If an alternative bounded encoding is chosen, its length bound must be explicit in the proof scope and cannot silently restrict arbitrary runtime lists.

## F2-C — Option/Result Runtime and Matching

Runtime representation:
- `Option<T>`: tagged `None` with no payload, or `Some` with exactly one payload of T.
- `Result<T,E>`: tagged `Ok` with one T payload, or `Err` with one E payload.
- Source constructors/patterns are `OptionNone`, `OptionSome[x]`, `ResultOk[x]`, and `ResultErr[e]`. The prefixed names are reserved; unqualified `None`/`Some`/`Ok`/`Err` remain available to existing user-defined shapes for backward compatibility.
- Validate tag, payload arity, and recursively validate payload types at act boundaries.
- Matching must be exhaustive for the built-in variants; malformed values and non-exhaustive runtime matches fail closed.
- `unwrap_or[option, default]` is a built-in Option operation. It returns the Some payload or the default for None and must never panic.
- Runtime supports generic payload types that the existing type parser can describe. DSA proof support is deliberately narrower: `Option<Int>` and `Result<Int,Int>` use tagged symbolic values; `unwrap_or` is encoded for `Option<Int>`. Text payloads and unsupported nested shapes remain UNKNOWN in DSA.
- The DSA semantics version is `f2-list-option-result-map-1`; proof-cache context fingerprints include this version.
- Bounded `map[option, callback]` is accepted only for `Option<Int>` and a named act callback with exactly one `Int` parameter, `Int` return, no asks/vows/foreign/touch/budget/proof bounds, and exactly one `give` expression. The expression whitelist is literals, that parameter, unary minus, and `+`, `-`, `*`. Division, modulo, calls, branches, mutation, and captures are excluded.
- The checker rejects callbacks outside this contract. The interpreter executes the callback only for `OptionSome` and preserves `OptionNone`. DSA inlines the whitelisted callback expression into the Some payload and preserves the symbolic tag; the inactive Some payload for `None` is deliberately irrelevant. This is bounded first-order callback composition, not higher-order functions, lambda support, or generic `map<T,U>`.
- Bounded `map[option, callback]` is included only for `Option<Int>` and a named act callback with exactly one `Int` parameter, `Int` return, no asks/vows/foreign/touch/budget/proof bounds, and exactly one `give` expression. The expression whitelist is literals, that parameter, unary minus, and `+`, `-`, `*`. Division, modulo, calls, branches, mutation, and captures are excluded.
- The checker rejects callbacks outside this contract. The interpreter executes the named callback only for `OptionSome` and preserves `OptionNone`. DSA inlines the whitelisted callback expression into the Some payload and preserves the symbolic tag. Tagged Option equality is encoded field-wise. This is bounded first-order callback composition, not higher-order functions, lambda support, or generic `map<T,U>`.

Acceptance:
1. Runtime constructs, transports, validates, and matches Option and Result values.
2. Exhaustive Some/None and Ok/Err matches execute correctly.
3. Missing/malformed variants are rejected.
4. `unwrap_or` behaves correctly for both variants and is proven only in supported DSA cases.
5. Unguarded unwrap is not introduced. Any future unwrap must be rejected or produce a statically checked safety obligation.
6. Unsupported payload proof remains UNKNOWN.
7. The bounded `map` positive case is PROVEN and its out-of-whitelist callback is rejected before DSA.

## F2-D — Bounded Built-in Generic Instantiation and Differential Interpreter Tests

The current language does not declare generic functions or generic user-defined types. Thus this gate is limited to a documented whitelist of built-in instantiations (initially `List<Int>`, `Option<Int>`, and concrete `Result` payload combinations selected by F2-C). It is not full generic-function monomorphization.

F2-D evidence: Runner #365 (GitHub Actions run 52485132209) completed SUCCESS on commit `f7c931ce0f2c2f0e8cbfdac95521fac4b3fc140b`. The dedicated F2-D differential acceptance ran 5 tests successfully. The unified acceptance pack ran 357 tests and reported OK; the full workflow completed successfully.

Acceptance:
1. Each whitelisted built-in instantiation passes parser, checker, runtime, and applicable DSA tests.
2. A pact that actually reads an unsupported payload (e.g. `Option<Text>`, `Result<Int,Text>`, or `List<Text>`) fails closed as UNKNOWN. A proof independent of an opaque payload may still be PROVEN; that is not a claim that the payload itself is modeled.
3. The same fixture corpus runs through interpreter execution and DSA; the report records both outcomes and their relationship.
4. DSA BREACH counterexamples are replayed against the interpreter and produce the corresponding runtime guard failure where the obligation is a runtime safety guard.
5. No native backend, concurrency, registry, or EBNF change is part of F2.

## Gate and stop policy

- F2-A, F2-B, F2-C, and F2-D each require a separate CI-visible acceptance result.
- A gate is GREEN only when its positive tests, negative controls, and relevant regression suite pass on the exact main commit.
- F2 closes only after all four gates are GREEN on CI and `HONESTY.md` documents the implemented proof/runtime boundary. F2-A through F2-D are now GREEN on Runner #365.
- F3 remains closed until a separate engineering design and explicit next-phase direction; F2 completion does not automatically authorize F3.
