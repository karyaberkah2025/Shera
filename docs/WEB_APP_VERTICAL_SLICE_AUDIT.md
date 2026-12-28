# Shera Web-App Vertical Slice — Engineering Audit

**Audit date:** 28 December 2026  
**Audited ref:** main at acac637857a6db02173e7ee00a282e98a90e4c5c  
**Existing CI evidence:** Runner #276, run 52318306873, SUCCESS. This validates only the existing CI steps; it is not a web-app acceptance result.

## Decision

The first product proof requested is a real web application whose domain logic and request handling are written in Shera. The current v0.1.1 implementation cannot deliver that proof. Do not create an HTML mockup or wrap Python/JavaScript business logic and call it a Shera application.

The canonical spec now records the web application as the G5-WebApp milestone. v0.1.1 remains the core language foundation; v0.2 must close module/runtime/host-capability prerequisites; v0.3 targets native/WASM backends and the first end-to-end web application.

## Evidence-based current state

| Area | Evidence in main | Audit result |
|---|---|---|
| Parser and AST | src/parser/parser.py, src/ast/nodes.py | Realm and bring paths are parsed and retained in Program.brings. |
| Module resolution | src/cli/main.py::load_project, src/checker/checker.py::Checker | Each source is parsed independently; no cross-realm linker/import resolver or exported-symbol checking exists. A parsed bring is not proof an imported function can be linked and called. |
| Host I/O | stdlib/io.sx | The file explicitly says v0.1 interpreter has no host I/O execution. It is not an executable I/O implementation. |
| Network / HTTP | Repository tree and IMPLEMENTATION.md | No HTTP server, client, routing, request/response, or network runtime is present. |
| Runtime wrappers | src/interp/interpreter.py::validate_runtime_value | Option and Result are recognized by the type system but raise a runtime guard because representations are not implemented. |
| Build output | src/cli/main.py::cmd_build | shera build writes .shera/build/manifest.json with lowering metadata. It does not produce a native executable or WASM module. |
| Backend | IMPLEMENTATION.md, src/interp/interpreter.py | Current execution is a Python tree-walking interpreter; there is no LLVM, WASM, JIT, or native backend. |
| Browser / persistence | Repository tree and standard library | No browser bindings, database adapter, HTML/template runtime, or persisted web-app state is implemented. |
| AI Capability Benchmark | bench/m2, src/cli/bench.py | M2 is an optional model-capability experiment. It does not decide language quality or web-app readiness. |

## Ordered remediation

### 1. Stabilize v0.1.1 core semantics

Keep the current grammar as the source of truth. Audit parser/checker/runtime agreement, unsupported types, function return paths, effect declarations, and build semantics. Every unsupported proof must remain UNKNOWN or fail closed; never upgrade it to PROVEN by approximation.

Required evidence: full unit suite, golden positive/negative tests, DSA positive/negative/unsupported cases, ownership negative controls, and the canonical acceptance script.

### 2. Implement actual module resolution and linking (v0.2 prerequisite)

Define and test deterministic mapping from realm names to source paths; explicit bring symbol resolution and visibility/export rules; duplicate, missing, cyclic, and ambiguous import diagnostics; cross-realm type and function signature checking; and one linked project graph used consistently by check, verify, build, run, and SGR.

A parser pass with an unresolved import must not be treated as a linked program.

### 3. Implement effect-safe host capabilities and runtime types

Give touch effects executable semantics rather than ledger-only metadata. Add real Option and Result representations and exhaustive handling. Provide bounded, testable file and network APIs plus a persistent storage boundary. Test that an act without the required effect declaration cannot silently access the host.

### 4. Deliver a deployable backend

Implement the native and/or WASM artifact contract described by the spec. shera build must produce an executable artifact for the declared target or report precisely that only a manifest was produced. Add target-specific integration tests, reproducible toolchain settings, and fail-closed handling of unsupported constructs.

### 5. Build the first actual web application

Use a small CRUD task manager as the acceptance workload: list, create, update/complete, and delete records; persistent storage across server restart; HTML browser UI and documented HTTP API; all domain validation and business rules in Shera source; output escaping, request-size bounds, safe storage access, and explicit error handling; one documented clean-checkout build/run path; HTTP end-to-end tests plus browser-driven user-flow tests.

The project qualifies only when a running server handles real HTTP requests and the browser workflow changes persistent data. Static HTML, a screenshot, mock server, or Python/JavaScript business logic does not qualify.

## Performance and memory evidence

Web-app capability and runtime performance are separate acceptance dimensions. First obtain a correct, real application. Then measure clean build time, warm/incremental build time, request latency and throughput, peak RSS/RAM, artifact size, and allocations under a pinned workload and toolchain. The current tree-walking interpreter is not a fair basis for claiming native-level performance.

## Current status

- v0.1.1 CI: PASS on Runner #276.
- Real web application built and run by Shera: NOT IMPLEMENTED.
- G5-WebApp: OPEN.
- M2: OPTIONAL / ADVISORY; this audit does not request additional model responses.