# E4 — Bounded Generics with Proof-Carrying Traits

**Status: implementation in progress. E4 is OPEN.** The repository now has a dedicated native backend fixture that exercises a concrete generic call and checks the emitted native symbol in CI. This is additional evidence for native monomorphization only; it does not close the full E4 gate.

## 1. Minimal syntax

The only generic declaration form is:

```shera
act name[T ~ Trait] [param ~ T] give T
```

Only one type parameter is admitted in E4 Phase 1. The only traits are:

- `Eq`: `==`, `!=`
- `Ord`: `<`, `>`, `<=`, `>=`

`Ord` includes the equality operations of the admitted concrete type. No user-defined trait declarations, trait implementations, trait inheritance, or trait bounds beyond this syntax are admitted.

## 2. Bounded monomorphization

Generic acts are specialized at compile time for each concrete type application. The intended emitted symbols are deterministic and type-mangled, for example `shera_max_Int` and `shera_max_Text`. There is no type erasure, dictionary dispatch, or runtime generic dispatch. Every emitted specialization must have concrete parameter and return types before C/WASM lowering.

The implementation must reject unresolved generic acts at a backend boundary; it must never silently emit a generic runtime representation.

## 3. Fail-closed limits

- Only `Int`, `Bool`, and `Text` may be concrete generic arguments, and only after the relevant type has complete DSA support for the operations used by the specialization.
- At most eight distinct concrete instantiations of one generic act are allowed in a program. The ninth must fail compilation with the exact diagnostic `generic instantiation limit exceeded`.
- Nested generic arguments are rejected. In particular, `List<List<Text>>` is not admitted. The only collection form reserved for later work is `List<T>` where `T` is a supported primitive; it does not imply aggregate generic acts are currently accepted.
- Custom forms, shapes, bonds, `Option`, and `Result` are not generic arguments in this phase.
- Unsupported syntax, types, trait/operator combinations, and proof obligations fail closed.

## 4. Proof-carrying trait contract

Each concrete specialization is checked and verified independently. A specialization is successful only when its own DSA result is `PROVEN`. `BREACH` and `UNKNOWN` are failures for that specialization and cannot be upgraded by another specialization's result. The aggregate generic acceptance gate passes only when every requested specialization is independently `PROVEN`.

A trait declaration is not itself a proof. It is a static operator constraint; the DSA obligation for each specialized act remains the evidence that its pact holds for that concrete type.

## 5. Required acceptance

The E4 acceptance gate must run on one exact commit and cover:

1. `max[Int]` and `max[Text]` type-check and independently return DSA `PROVEN`.
2. Equality on a type variable without `Eq` is rejected by the checker.
3. A custom form used as a generic argument is rejected.
4. A ninth distinct instantiation is rejected with the exact limit diagnostic.
5. The generated C and native shared-object symbols are concrete and mangled; no runtime generic dispatch is emitted. WASM specialization remains a separate required proof and is not claimed by the native fixture.
6. All E1–E3 regression tests remain green on the same Runner run.

Until all six conditions pass on one Runner commit, E4 remains OPEN.
