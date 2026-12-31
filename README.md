# Shera — language contract v0.1.2 / compiler 0.3.1

Shera is a **Formally Verified Systems Programming Language**: a systems programming language designed for mathematical safety, secure and dependable software, and deployability, with formal verification integrated into its compiler and development toolchain. Shera is a real, actively implemented programming language in its **early core-implementation phase (v0.3)**, with production systems software as its engineering target. This phase describes implementation maturity, not a change in the language's identity or ambition. Its design targets mathematical safety, deployability, readability, performance, and a lightweight runtime; each capability is claimed only when implementation and reproducible acceptance support it. Contracts and deterministic checking are foundational safety mechanisms, not the language's sole purpose. Its canonical design, syntax, semantics, and implementation requirements are defined by [the binding v0.1.2 specification](spec/SHERA-SPEC-v0.1.2.md). That specification is the single source of truth: when implementation or documentation conflicts with it, the implementation or documentation must be corrected.

Shera's four design requirements are **easy**, **fast**, **very safe**, and **lightweight**. "Easy" means the language and its specification should be understandable and learnable by both people and AI systems. "Fast" includes incremental compilation/verification and runtime without proof overhead; "very safe" means machine-checkable guarantees for defined bug classes and explicit trust accounting; "lightweight" means verification work belongs in the compiler rather than adding proof overhead to runtime, with the native-binary/no-GC direction defined in the specification. These are design targets to be measured, not claims to assume.

## Design and scope

Shera is not a DSL limited to AI-generated critical logic. The current core implementation uses validation rules, money and price mathematics, access policies, protocol state machines, and save-state integrity as initial test domains; that priority does not cap the language's intended scope. Shera is intended for real systems software and deployable applications as its compiler, runtime, native backend, and platform support mature. Its design principles include readable syntax for people and AI, pact-first contracts, deterministic machine checking, explicit accounting of trust, a dual source/semantic view, and bounded execution. The language's vocabulary and syntax are specified in the canonical specification; they must not be replaced by an implementation-specific redesign.

The current v0.3 core-implementation roadmap and non-goals are specified in the canonical document and implementation ledger. A complete standard library, production-grade concurrency, package/registry ecosystem, and broad platform/runtime support are roadmap targets (v0.3+), not features claimed as complete today. Shera is not currently an end-to-end verified backend, a replacement for Python/JavaScript/Rust, a web framework, or a game engine. A dedicated comparative performance program is intended to measure Shera against Rust, JavaScript, Python, Go, Rattle, and other relevant languages. Only languages with a verified project identity and reproducible toolchain will enter the comparison set. The comparisons must be reproducible and separate compile/build time, execution time, memory/allocation, artifact size, and verification overhead where applicable. The current tree-walking Shera interpreter must not be presented as a fair comparison with optimized native binaries without clearly labeling execution modes and toolchain settings. No result is asserted before those benchmark runs exist.

### Developer workflow and shipped capabilities

The current developer workflow is: install the CLI, write a `.sx` source file, run it with interpreter pact guards, verify supported obligations, test `.sx` programs with `shera test` (E2-A CLOSED), build a native artifact, and retain its trust metadata.

- **Interpreter:** `shera run` executes Shera acts with runtime `ask`/`vow` guards; B1-G2 provides broker-backed `std.io.read_text` only when a host-minted project-root `FileReadCap` is supplied to entry `main`.
- **Text + DSA (E1-A):** direct Text values use valid UTF-8 and byte-wise `len`, equality, concatenation, and `contains`; the supported direct-Text obligations are accepted by the Z3 sequence verifier. Text aggregates remain E4 work, and native/WASM Text ABI remains E1-C.
- **Shera source tests (E2-A CLOSED):** `shera test suite` executes a 19-case manifest-selected `.sx` suite in run/prove/breach/unknown modes and writes a JSON report. It includes five verbatim golden fixtures, E1-A Text cases, UTF-8 interpreter/DSA parity, and a negative control. The test runner is Python; the program tests are Shera, not a self-hosted toolchain. [Runner #511 passed 53/53 steps](https://github.com/karyaberkah2025/Shera/actions/runs/52710428325); merged to `main` as `54a945ce997d28b5f1c32a146bca40bddc1a2c13` via PR #30.
- **Native artifacts:** `shera build-native` emits signed-manifest shared objects (`.so`) by default; `shera build-native --exe` emits standalone executables (`.exe`) for the currently admitted scalar ABI.
- **Auto-Tier:** `shera verify --tier=auto` and `shera build --tier=auto` apply the bounded Tier 2 → Tier 3 escalation policy. Unsupported semantics remain `UNKNOWN`; escalation does not manufacture support.
- **Trust Ledger:** native manifests and ledger records bind source, compiler/toolchain, lowering semantics, verification verdicts, and artifact digests. Signed native artifacts use an external Ed25519 key.

**Post-integration evidence (31 December 2026):** SSSV Phase 3 Core and E4 Native Monomorphization have been integrated into `main`. SSSV Phase 3's integer/boolean core obligations are independently recorded as `PROVEN`, with the dedicated validator host harness passing 8 cases; the E4 native acceptance verifies concrete generic symbol generation. The exact post-merge CI runs are [Runner #668](https://github.com/karyaberkah2025/Shera/actions/runs/52940010859) and [Runner #666](https://github.com/karyaberkah2025/Shera/actions/runs/52939010344), respectively. These are bounded acceptance results, not a claim that all SSSV deployment concerns or all E4 targets are complete.

These capabilities have deliberately different boundaries. Standalone `.exe` output does not currently admit foreign acts or aggregate CLI parameters/returns. The complete standard library, package manager/registry, production concurrency, and broad platform support remain roadmap work (v0.3+). See [HONESTY.md](HONESTY.md) for the exact boundary and [docs/TUTORIAL.md](docs/TUTORIAL.md) for a reproducible first build.

### Accepted WASM backend (B3)

- **WASM:** shera build-native --target=wasm32 reuses the scalar C emitter and pinned Clang 18.1.8 to produce freestanding wasm32-unknown-unknown modules (no WASI/libc). Strict shera exec-wasm authenticates bytes read from one open file descriptor before passing those same bytes to Wasmtime.
- **Host boundary:** only registered shera_host_add is admitted through env.shera_host_call and requires a host-minted opaque capability handle. Host results are assumptions, never DSA-PROVEN; post-import vow failures are recorded as UNKNOWN.
- **Scope:** scalar ABI only. Other imports, general host I/O, WASI, aggregate/F3-A2 lowering, and unsupported mathematical-Int ranges are rejected. B3 is CLOSED for this accepted scope; see HONESTY.md for Runner #491/#492 evidence.

## Current implementation

Shera already has a real lexer, parser, checker, DSA verification path, interpreter, CLI, native shared-object backend, signed sidecars, and CI acceptance. `shera build-native --exe` now emits a standalone `.exe` with a real `main()` for acts whose CLI parameters and return type are scalar. The executable digest is covered by the Ed25519-signed manifest, and strict `exec-native` authenticates an already-open file descriptor before launching through `/proc/self/fd`. Executable pact guards remain active so runtime guard failures preserve the interpreter's exit-code category. Aggregate CLI ABI, foreign acts, and cross-platform executable portability are not claimed; unsupported cases are rejected explicitly.


The repository contains a UTF-8 lexer, handwritten recursive-descent parser aligned with the checked-in EBNF, static checker, Z3-backed DSA fragment, structural Essence Hash, tier-aware proof cache, mutation engine, trust ledger and audit gate, SGR JSON emitter, tier lowering metadata, a tree-walking interpreter, CLI, tests, and benchmark harnesses. This list describes implementation components, not a claim that every specification feature is complete. Exact implementation boundaries and verified evidence are recorded in [HONESTY.md](HONESTY.md) and [IMPLEMENTATION.md](IMPLEMENTATION.md).

### Example layout and backend compatibility

Shera examples are organized by the backend they demonstrate:

- `examples/native_exe/`: scalar-ABI examples intended for standalone `shera build-native --exe`. The current accepted executable example is `verified_algorithm.sx`.
- `examples/interpreter/`: interpreter-first examples, including custom-shape state-machine behavior. These are not standalone executables under the current scalar ABI.
- `examples/shared_object/`: foreign/native integration examples intended for the shared-object (`.so`) backend. Foreign acts are not admitted by `--exe`; the interpreter requires an explicitly registered host binding.

CI parses, type-checks, and requests Tier 2 verification for every `.sx` example. Runtime smoke tests cover runnable acts and deliberate negative controls. Type-only modules are exercised through importing entry programs. A foreign act without a registered interpreter host binding is expected to fail its runtime guard, while its actual C integration is tested through the shared-object backend.

## Getting started

See [the five-minute tutorial](docs/TUTORIAL.md) for installation, pact verification, error interpretation, and a three-module `bring` example. The current `Option`/`Result` boundary is documented in [stdlib readiness](stdlib/README.md).

## CLI

```sh
shera parse examples/hello.sx
shera check examples/hello.sx
shera verify --tier=2 examples/max.sx
shera build --tier=2
shera build --tier=auto --policy=strict
shera run --tier=1 examples/hello.sx
shera run --policy=strict examples/hello.sx
shera run --tier=2 examples/hello.sx
shera run examples/shape_match.sx
shera build-native --exe --signing-key /outside/repo/signing-private.pem examples/native_exe/verified_algorithm.sx
shera exec-native .shera/native/<artifact>.exe --policy strict --trust-key /outside/repo/trust-public.pem --args '[15]'
shera mutate --suggest
shera audit --policy=production
shera sgr examples/max.sx
shera bench
```

Tier is a compiler/toolchain policy, not a chatbot mode. `shera run --tier=1` executes under interpreter pact guards; `--tier=2` runs the supported Z3 DSA fragment first and blocks a proven counterexample while retaining runtime guards for unsupported `UNKNOWN` obligations; `--tier=3` uses the highest-effort Z3 budget (30,000 ms) for the supported DSA fragment and fails closed on `UNKNOWN`; an independent proof-certificate checker is v1.0+ research, not a current Tier 3 completion requirement. Tier 1 artifacts are `unverified`; Tier 2 artifacts are `verified-partial`. `UNKNOWN` is never treated as `PROVEN`. `shera build` continues to emit its lowering manifest and JSON lowering artifact. `shera build-native` emits a shared object by default or a standalone scalar-ABI executable with `--exe`. Strict interpreter execution requires a current `.shera/build/artifact.json`, `.shera/ledger.json`, and `strict.policy`; the loader verifies their canonical SHA-256 binding, every source-file SHA-256, per-obligation verdict/tier, mutation score, and trust entries before the interpreter runs. Internal hashes detect one-sided artifact or ledger modification, but without external signatures or a trusted secret they do not authenticate an attacker who can replace and recompute both files. Automatic Bug Detection, Explanation, Repair, and Re-verification (ABDR) is specified in v0.1.2 but is not yet implemented end-to-end. Budget bounds are runtime monitored and are labeled `RUNTIME-MONITORED`.

## Benchmarks and evidence

M1, M3, M4, and M5 measure engineering properties of the language/toolchain using repository-owned harnesses. **M2 is the optional AI Capability Benchmark**: it measures how selected models perform on a fixed Shera task protocol. It does not measure overall language quality, human learnability, compiler correctness, runtime safety, speed, memory footprint, or production readiness. A low or high M2 result cannot by itself establish that Shera is bad or good.

The archived official M2 v1 experiment records **MEASURED / FAIL** (Shera 40/50; controlled Dafny-like syntax baseline 48/50), with its historical provenance preserved in [HONESTY.md](HONESTY.md). This is a result about a limited AI-model task experiment—not a verdict on Shera, not a language defect, not an acceptance criterion, and not a release blocker. M2 may remain unrun or archived indefinitely without changing Shera's language status. New model-response collection requires an explicit owner decision. CI may evaluate archived evidence and local protocol tests in an isolated, non-blocking job; it does not call external model APIs.

Comparative performance work is separate. Any comparison with Rust, JavaScript, Python, Go, Rattle, or other languages must pin toolchain versions, workloads, optimization flags, hardware, warm-up, repetitions, correctness, memory, artifact size, and execution mode. No performance claim is asserted before reproducible benchmark evidence exists.

## Long-term system goal

Shera's long-term target is a real operating system whose kernel and system software are implemented in Shera. This is a design goal, not an existing capability: the repository does not yet contain a bootable kernel, process scheduler, memory manager, device-driver stack, filesystem, or OS image. No OS capability is claimed until a reproducible build boots and passes system-level tests.

## Build and test

Python 3.11+ and Z3 4.x (`libz3`) are required for the currently implemented static DSA fragment. Without Z3, unsupported verification fails closed as `UNKNOWN`.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```
