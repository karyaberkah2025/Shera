# Shera Independence Program

**Program ID:** SIP-001  
**Baseline date:** 2027-01-02  
**Status:** CHARTERED — implementation has not yet started  
**Reference branch:** `main`  
**Initial reference target:** Linux x86-64  
**Owner:** Shera core engineering

## Mission

Make Shera independently build, verify, test, and execute Shera software without requiring Python, C, or another programming-language implementation as a permanent part of the normal compiler/toolchain path.

This is an engineering program, not a claim that Shera is already self-hosted. A milestone is complete only when its implementation, tests, exact commit, and GitHub Actions Runner evidence are recorded in [the append-only history](independence-history.md).

## What "independent" means

The program distinguishes four boundaries so that a statically linked executable is not confused with a self-hosted compiler.

1. **Runtime independence:** a compiled Shera program does not require a Python, C++, Java, or other language runtime.
2. **Compiler independence:** the supported Shera compiler, verifier, CLI, and build orchestration execute without Python or another language interpreter.
3. **Self-hosting:** the compiler implementation is written in Shera and Shera compiles it.
4. **Bootstrap independence:** the normal compiler rebuild cycle no longer requires a compiler for another programming language or a foreign-language runtime/source tree.

A platform ABI, operating system, CPU architecture, linker, cryptographic primitive, and system-call interface are not themselves programming languages. They are still dependencies and must be inventoried, pinned or constrained, and minimized. The final bootstrap chain must not require a C compiler to compile Shera source. If a platform linker or assembler remains external, it must be explicitly recorded rather than described as total toolchain independence.

## Baseline confirmed from repository source

The baseline was read directly from `main` on 2027-01-02. This is a source inventory, not a fresh full test run.

| Component | Observed implementation | Independence gap |
|---|---|---|
| CLI | `src/cli/main.py`; installed entry point resolves to `src.cli.main:main` | Python execution required |
| Lexer | `src/lexer/lexer.py` | Python implementation |
| Parser / AST | `src/parser/parser.py`, `src/ast/nodes.py` | Python implementation |
| Type checker | Python compiler package | Python implementation |
| DSA | `src/dsa/solver.py`; Z3 C API loaded through Python `ctypes` | Python orchestration and system Z3 dependency |
| Lowering | Python orchestration emits C for native compilation | C compiler required for this native route |
| Runtime | Native C helpers plus interpreter/runtime paths | Foreign-language implementation remains in the build/runtime boundary |
| Standalone toolchain binary | `dist/shera`, built by `native/build.sh` | Static executable, but build requires `cc`, system OpenSSL 3.5.5 `libcrypto.a`, and other system archives |
| Package trust | Native C verifier, vendored json-c, OpenSSL EVP | Native component exists; source/build chain is not yet Shera-self-hosted |
| Standard library | Partial; see `stdlib/README.md` and implementation status | Not a complete independent runtime library |
| Build/test/CI | Python CLI and Python test orchestration | Not an independent native developer toolchain |

The current repository documentation itself states that the general CLI, parser, checker, DSA/proof, and lowering remain Python-based. The static property of `dist/shera` applies to that binary only; it does not prove compiler self-hosting.

## Non-negotiable invariants

- The active language contract remains [SHERA-SPEC v0.1.2](../../spec/SHERA-SPEC-v0.1.2.md) unless a separately reviewed specification change is approved.
- No implementation milestone may silently change existing language semantics or semantic-version identifiers.
- `UNKNOWN` is never `PROVEN`; unsupported proof fragments fail closed.
- The verifier must not become less strict to make native parity appear successful.
- Existing accepted programs and negative controls must remain covered by differential regression tests.
- Compiler/runtime complexity should not be pushed onto Shera programmers merely to simplify the bootstrap.
- No external AI model is an acceptance authority. Acceptance comes from executable tests, reproducible artifacts, and repository/Runner evidence.
- No milestone is called GREEN without a completed GitHub Actions run whose `head_sha` equals the tested commit.
- Progress history is append-only. Corrections are added as dated correction entries; old evidence is not silently rewritten.

## Program architecture and milestones

The work is staged to control risk, but all stages belong to this single program and share one architecture contract.

### SIP-0 — Baseline and architecture contract

**Status:** SIP-0 CHARTERED; SIP-1 implementation in progress.  
**Deliverables:** this program, append-only history, explicit dependency taxonomy, baseline capability matrix, acceptance protocol.  
**Exit criteria:** architecture decisions and the first bounded implementation slice are reviewed against the actual source tree; no unsupported self-hosting claims.

### SIP-1 — Native compiler core

Replace Python compiler orchestration in a bounded, parity-tested order: source loading and diagnostics, lexer, parser/AST, then static checker. Preserve the canonical grammar and AST semantics. Use the current implementation only as a temporary differential oracle, not as a permanent runtime dependency.

**Exit criteria:** native implementation passes the full accepted positive and negative corpus; differential tests establish equivalent token/AST/diagnostic behavior for the declared supported grammar; malformed input and resource limits are tested.

### SIP-2 — Native formal verification path

Move verification orchestration and proof-obligation construction into native Shera-owned code. Keep the solver boundary explicit and auditable. The solver may initially be an external library, but Python must not mediate proof acceptance. Preserve fail-closed behavior and proof provenance.

**Exit criteria:** native verifier matches the accepted DSA corpus, including PROVEN/BREACH/UNKNOWN distinctions and counterexamples; mutation and adversarial tests show no unsupported case is upgraded to PROVEN.

### SIP-3 — Native backend and runtime

Remove generated-C compilation as the required path for Shera programs. Define a stable internal representation and implement a native backend for the first declared target. Port required runtime primitives and safety checks into Shera-owned native code. Retain the existing C route only as a temporary bootstrap/reference path until parity is proven.

**Exit criteria:** native artifacts are produced without invoking a C compiler; runtime tests cover guards, memory bounds, Text validity, errors, and ABI behavior; artifact reproducibility and budgets are measured.

### SIP-4 — Native developer toolchain

Implement native CLI, build orchestration, package verification, test runner, and dependency manifest handling. Reuse the established trust policy; do not weaken package verification or artifact authentication.

**Exit criteria:** documented core commands work without Python installed; clean-environment acceptance proves this; dependency resolution and trust failures are negative-tested.

### SIP-5 — Standard library and system interfaces

Grow the standard library only against stable runtime and effect/capability contracts. Prioritize memory-safe data structures, Text, result/error handling, filesystem and process boundaries, and the already specified concurrency model. Do not start broad library expansion before the runtime ABI is stable.

**Exit criteria:** each library module has source-level tests, verification expectations, runtime tests, and explicit platform boundaries. "Complete standard library" is not claimed until a defined API inventory is implemented.

### SIP-6 — Self-hosted compiler

Port the compiler implementation into Shera source. The native compiler must compile the Shera compiler source and produce a runnable compiler artifact.

**Exit criteria:** a Shera-written compiler builds itself from the declared source set; the result passes the same compiler, language, verifier, and runtime acceptance suites.

### SIP-7 — Reproducible bootstrap and dependency closure

Run a staged bootstrap: trusted stage-0 compiler builds stage-1; stage-1 builds stage-2. Compare normalized outputs and provenance. Remove temporary Python/C compiler dependencies from the normal bootstrap path only after equivalent native replacements are accepted.

**Exit criteria:** clean-room bootstrap procedure is documented and repeatable; stage-1/stage-2 outputs meet a predeclared reproducibility rule; dependency inventory confirms no Python/C compiler is invoked in the normal cycle; all external system dependencies remain explicit.

## Measurement and evidence protocol

Every implementation PR must state, before coding:

- exact files and subsystems in scope;
- compatibility surface and semantic invariants;
- positive, negative, adversarial, and differential tests;
- expected tool invocations and forbidden dependencies;
- measurable outputs (runtime, artifact size, memory, or deterministic hashes where relevant);
- explicit non-goals and rollback conditions.

Every completed milestone must record:

- PR and final commit SHA;
- GitHub Actions run ID/URL, `status`, `conclusion`, and matching `head_sha`;
- named acceptance suites and test counts from raw logs;
- measured artifact/runtime/dependency results;
- audit findings and known limitations;
- the exact next milestone and its prerequisite.

A documentation-only change can establish a plan, but cannot mark a compiler, runtime, or self-hosting capability complete.

## Scope control

- One milestone implementation per PR unless a change is inseparable and documented.
- No opportunistic feature work inside independence milestones.
- Do not rewrite the canonical language specification as a shortcut.
- Do not remove a bootstrap dependency until its replacement has passed the same acceptance contract.
- Do not claim "zero dependency": publish a categorized dependency inventory (language runtime/compiler, libraries, OS/ABI, build tools, test-only tools, and optional tooling).
- Keep the initial reference target narrow (Linux x86-64) until its bootstrap is reproducible; add other targets only with separate acceptance evidence.

## Current decision

The SIP-1A native ASCII lexer and SIP-1B bounded expression parser/AST are merged. SIP-1C adds a native compilation-unit/declaration parser and declaration AST for `realm`, `bring`, `form`, `bond`, `shape`, `seal`, and `act` signatures. Act bodies are currently copied as opaque source spans after balanced-brace validation; their statements and inner delimiters are not parsed into AST nodes. Statement AST parsing remains a later slice. The Python parser remains the compatibility reference.

**Current program status: SIP-1 implementation in progress; native declaration parsing is a bounded slice, not full grammar parity. Compiler independence and self-hosting are not achieved.**
