# Shera v0.1.2

Shera is a new programming language designed to be easy to understand and learn for both humans and AI. Contracts and deterministic checking are safety mechanisms within the language, not its sole purpose. Its canonical design, syntax, semantics, and implementation requirements are defined by [the binding v0.1.2 specification](spec/SHERA-SPEC-v0.1.2.md). That specification is the single source of truth: when implementation or documentation conflicts with it, the implementation or documentation must be corrected.

Shera's four design requirements are **easy**, **fast**, **very safe**, and **lightweight**. "Easy" means the language and its specification should be understandable and learnable by both people and AI systems. "Fast" includes incremental compilation/verification and runtime without proof overhead; "very safe" means machine-checkable guarantees for defined bug classes and explicit trust accounting; "lightweight" means verification work belongs in the compiler rather than adding proof overhead to runtime, with the native-binary/no-GC direction defined in the specification. These are design targets to be measured, not claims to assume.

## Design and scope

Shera is not a DSL limited to AI-generated critical logic. The v0.1 implementation prioritizes validation rules, money and price mathematics, access policies, protocol state machines, and save-state integrity as initial test domains; that priority does not cap the language's intended scope. Its design principles include readable syntax for people and AI, pact-first contracts, deterministic machine checking, explicit accounting of trust, a dual source/semantic view, and bounded execution. The language's vocabulary and syntax are specified in the canonical specification; they must not be replaced by an implementation-specific redesign.

The v0.1 growth path and non-goals are specified in the canonical document. Shera is not currently an end-to-end verified backend, a replacement for Python/JavaScript/Rust, a web framework, or a game engine. A dedicated comparative performance program is intended to measure Shera against Rust, JavaScript, Python, Go, Rattle, and other relevant languages. Only languages with a verified project identity and reproducible toolchain will enter the comparison set. The comparisons must be reproducible and separate compile/build time, execution time, memory/allocation, artifact size, and verification overhead where applicable. The current tree-walking Shera interpreter must not be presented as a fair comparison with optimized native binaries without clearly labeling execution modes and toolchain settings. No result is asserted before those benchmark runs exist.

## Current implementation

The repository contains a UTF-8 lexer, handwritten recursive-descent parser aligned with the checked-in EBNF, static checker, Z3-backed DSA fragment, structural Essence Hash, tier-aware proof cache, mutation engine, trust ledger and audit gate, SGR JSON emitter, tier lowering metadata, a tree-walking interpreter, CLI, tests, and benchmark harnesses. This list describes implementation components, not a claim that every specification feature is complete. Exact implementation boundaries and verified evidence are recorded in [HONESTY.md](HONESTY.md) and [IMPLEMENTATION.md](IMPLEMENTATION.md).

## CLI

```sh
shera parse examples/hello.sx
shera check examples/hello.sx
shera verify --tier=2 examples/max.sx
shera build --tier=2
shera run examples/hello.sx
shera run --web --data-dir .shera/data --args '[8080]' examples/web_tasks/main.sx
shera run examples/shape_match.sx
shera mutate --suggest
shera audit --policy=production
shera sgr examples/max.sx
shera bench
```

Tier labels are explicit: Tier 1 artifacts are `unverified` and retain runtime guards; Tier 2 artifacts are `verified-partial`; Tier 3 proof certificates are not yet implemented, so the current toolchain fails closed as `UNKNOWN` instead of claiming `verified`. `UNKNOWN` is never treated as `PROVEN`. Automatic Bug Detection, Explanation, Repair, and Re-verification (ABDR) is specified in v0.1.2 but is not yet implemented end-to-end. Budget bounds are runtime monitored and are labeled `RUNTIME-MONITORED`.

## Benchmarks and evidence

M1, M3, M4, and M5 measure engineering properties of the language/toolchain using repository-owned harnesses. **M2 is the optional AI Capability Benchmark**: it measures how selected models perform on a fixed Shera task protocol. It does not measure overall language quality, human learnability, compiler correctness, runtime safety, speed, memory footprint, or production readiness. A low or high M2 result cannot by itself establish that Shera is bad or good.

The archived official M2 v1 result remains **MEASURED / FAIL** (Shera 40/50; controlled Dafny-like syntax baseline 48/50), with full provenance and the independent owner cross-check preserved in [HONESTY.md](HONESTY.md). That result is not erased or rewritten, but it is no longer a product-release blocker. M2 can remain not run; new model-response collection requires an explicit owner decision. CI may evaluate archived evidence and local protocol tests, but it does not call external model APIs.

Comparative performance work is separate. Any comparison with Rust, JavaScript, Python, Go, Rattle, or other languages must pin toolchain versions, workloads, optimization flags, hardware, warm-up, repetitions, correctness, memory, artifact size, and execution mode. No performance claim is asserted before reproducible benchmark evidence exists.

## Real application target

Shera has a real interpreter-hosted web-app vertical slice: a local task manager with Shera-defined routing/domain logic, HTTP CRUD, browser-driven interaction, and persistence across process restart. The evidence and limitations are recorded in [the engineering capability ledger](docs/ENGINEERING-CAPABILITY-LEDGER.md). This is an application capability experiment, not Shera's language identity, not an OS, and not a production deployment. Native/WASM compilation and broader runtime capabilities remain separate work.

## Interpreter-hosted application evidence

The verified interpreter-hosted application slice is a persistent task manager written in Shera source. Its evidence is tracked separately from the language specification. Run it from the repository root:

```sh
shera run --web --data-dir .shera/data --args '[8080]' examples/web_tasks/main.sx
```

Open `http://127.0.0.1:8080`. The port is supplied as the `main` act's single integer argument (here `8080`). The app supports creating tasks, marking them complete/reopening them, and deleting them. Data is persisted under `.shera/data/tasks.json`. The `--web` flag explicitly enables the local HTTP and task-storage host capabilities; without it, foreign host bindings are not registered. The initial server binds to loopback and handles requests sequentially. Runner #291 (commit `25faba8c5a7bc664333d9904f820e589ead18057`) passed the 262-test unified acceptance, Chromium CRUD, and cross-process persistence checks. This is a real interpreter-hosted web application, not an OS, not a production deployment, and not a claim of concurrent/native performance.

## Build and test

Python 3.11+ and Z3 4.x (`libz3`) are required for the currently implemented static DSA fragment. Without Z3, unsupported verification fails closed as `UNKNOWN`.

```sh
python -m pip install -e '.[web-test]'
python -m playwright install chromium
python -m unittest discover -s tests -v
```
