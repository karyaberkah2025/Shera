# Shera v0.1.1

Shera is a new programming language designed to be easy to understand and learn for both humans and AI. Contracts and deterministic checking are safety mechanisms within the language, not its sole purpose. Its canonical design, syntax, semantics, and implementation requirements are defined by [the binding v0.1.1 specification](spec/SHERA-SPEC-v0.1.1.md). That specification is the single source of truth: when implementation or documentation conflicts with it, the implementation or documentation must be corrected.

Shera's four design requirements are **easy**, **fast**, **very safe**, and **lightweight**. "Easy" means the language and its specification should be understandable and learnable by both people and AI systems. "Fast" includes incremental compilation/verification and runtime without proof overhead; "very safe" means machine-checkable guarantees for defined bug classes and explicit trust accounting; "lightweight" means verification work belongs in the compiler rather than adding proof overhead to runtime, with the native-binary/no-GC direction defined in the specification. These are design targets to be measured, not claims to assume.

## Design and scope

Shera is not a DSL limited to AI-generated critical logic. The v0.1 implementation prioritizes validation rules, money and price mathematics, access policies, protocol state machines, and save-state integrity as initial test domains; that priority does not cap the language's intended scope. Its design principles include readable syntax for people and AI, pact-first contracts, deterministic machine checking, explicit accounting of trust, a dual source/semantic view, and bounded execution. The language's vocabulary and syntax are specified in the canonical specification; they must not be replaced by an implementation-specific redesign.

The v0.1 growth path and non-goals are specified in the canonical document. Shera is not currently an end-to-end verified backend, a replacement for Python/JavaScript/Rust, a web framework, or a game engine. A dedicated comparative performance program is intended to measure Shera against Rust, JavaScript, Python, Go, Rattle, and other relevant languages. Blood remains an unverified candidate label until its exact project/language identity and toolchain are pinned on equivalent workloads. The comparisons must be reproducible and separate compile/build time, execution time, memory/allocation, artifact size, and verification overhead where applicable. The current tree-walking Shera interpreter must not be presented as a fair comparison with optimized native binaries without clearly labeling execution modes and toolchain settings. No result is asserted before those benchmark runs exist.

## Current implementation

The repository contains a UTF-8 lexer, handwritten recursive-descent parser aligned with the checked-in EBNF, static checker, Z3-backed DSA fragment, structural Essence Hash, tier-aware proof cache, mutation engine, trust ledger and audit gate, SGR JSON emitter, tier lowering metadata, a tree-walking interpreter, CLI, tests, and benchmark harnesses. This list describes implementation components, not a claim that every specification feature is complete. Exact implementation boundaries and verified evidence are recorded in [HONESTY.md](HONESTY.md) and [IMPLEMENTATION.md](IMPLEMENTATION.md).

## CLI

```sh
shera parse examples/hello.sx
shera check examples/hello.sx
shera verify --tier=2 examples/max.sx
shera build --tier=2
shera run examples/hello.sx
shera run examples/shape_match.sx
shera mutate --suggest
shera audit --policy=production
shera sgr examples/max.sx
shera bench
```

Tier labels are explicit: Tier 1 artifacts are `unverified`; Tier 2 artifacts are `verified-partial`; Tier 3 proof certificates are not yet implemented, so the current toolchain fails closed as `UNKNOWN` instead of claiming `verified`. `UNKNOWN` is never treated as `PROVEN`. Budget bounds are runtime monitored and are labeled `RUNTIME-MONITORED`.

## Benchmarks and evidence

M1–M5 definitions and targets are in the canonical specification. Comparative performance work is a separate benchmark track, not a substitute for M1–M5. The planned comparison set includes Rust, JavaScript, Python, Go, Rattle, and other implementations with verified identities and reproducible toolchains. Blood is excluded until its exact language/project identity is established. Workloads, versions, optimization flags, hardware, warm-up, repetitions, correctness checks, memory measurements, and execution modes must be pinned before interpreting results. Three distinct evidence tracks are retained: (1) the 20-response, five-model × four-task full-act owner collection; (2) the earlier 15-response, five-model × three-task pact-only collection; and (3) official M2, whose agreed target is a 10-task fixed-body, pact-only protocol with mutation-qualified scoring. The first two are diagnostic collections and must never be promoted into official M2. Official M2 remains NOT_RUN until the 10-task protocol, body locks, calibration gates, and eligible submissions are implemented and collected. The 20-response schedule is owner-attested at 23:00 WIB on 26 December 2026, advancing every five minutes; model/version labels remain owner-reported and unauthenticated.

## Build and test

Python 3.11+ and Z3 4.x (`libz3`) are required for the currently implemented static DSA fragment. Without Z3, unsupported verification fails closed as `UNKNOWN`.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```
