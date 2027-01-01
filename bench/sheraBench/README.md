# Shera v0.1.1

Shera is a new contract-semantic programming language. Its canonical design, syntax, semantics, and implementation requirements are defined by [the binding v0.1.1 specification](../../spec/archive/SHERA-SPEC-v0.1.1.md). That specification is the single source of truth: when implementation or documentation conflicts with it, the implementation or documentation must be corrected.

Shera's four design requirements are **easy**, **fast**, **very safe**, and **lightweight**. "Easy" includes being understandable and learnable by both people and AI systems. "Fast" includes incremental compilation/verification and runtime without proof overhead. These are requirements to engineer and measure; they are not automatic performance claims.

## Design and scope

Shera targets critical logic: validation rules, money and price mathematics, access policies, protocol state machines, and save-state integrity. Its defining design principles are pact-first contracts, deterministic machine checking, explicit accounting of trust, a dual source/semantic view, and bounded execution. The language's vocabulary and syntax are specified in the canonical specification; they must not be replaced by an implementation-specific redesign.

The v0.1 growth path and non-goals are specified in the canonical document. Shera is not currently an end-to-end verified backend, a replacement for Python/JavaScript/Rust, a web framework, or a game engine. A dedicated comparative performance track is intended to compare Shera with Rust, JavaScript, Python, Go, Rattle, and other relevant languages. Blood remains an unverified candidate label until its exact project/language identity and toolchain are pinned using equivalent workloads and pinned toolchains. Current interpreter-only results must be labeled separately from optimized native execution; no cross-language result is claimed until measured reproducibly.

## Current implementation

The repository contains a UTF-8 lexer, handwritten recursive-descent parser aligned with the checked-in EBNF, static checker, Z3-backed DSA fragment, structural Essence Hash, tier-aware proof cache, mutation engine, trust ledger and audit gate, SGR JSON emitter, tier lowering metadata, a tree-walking interpreter, CLI, tests, and benchmark harnesses. This list describes implementation components, not a claim that every specification feature is complete. Exact implementation boundaries and verified evidence are recorded in [HONESTY.md](../../HONESTY.md) and [docs/engineering/implementation-status.md](../../docs/engineering/implementation-status.md).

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

M1–M5 definitions and targets are in the canonical specification. The active evidence tracks are:
- Official M2 is the Qwen-designed 10-task fixed-body, pact-only protocol in `tasks.json`, with mutation-qualified scoring and calibration gates. It remains NOT_RUN until the official scorer passes calibration and eligible independent model submissions are archived.
- The earlier 15-response five-model × three-task pact-only collection (`custom_m2/`) is retained as a separate historical diagnostic only; it is not official M2.

The superseded 20-response full-act intake was removed from the active repository at the owner's direction. Its historical measurements remain documented in `HONESTY.md` as past diagnostic results, not current evidence or an active dataset. The 15-response archive preserves raw answers and explicitly marks unavailable version/timestamp metadata as null.

Comparative runtime/build performance is a separate benchmark track. The planned comparison set includes Rust, JavaScript, Python, Go, Rattle, and other identified languages. “Blood” remains an unverified candidate label until its exact project identity and toolchain are pinned. Each run must pin workload, versions, optimization settings, hardware, warm-up, repetition count, correctness checks, memory/allocation, binary size, and execution mode.

## Build and test

Python 3.11+ and Z3 4.x (`libz3`) are required for the currently implemented static DSA fragment. Without Z3, unsupported verification fails closed as `UNKNOWN`.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```
