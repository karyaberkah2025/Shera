# Shera Web-App Vertical Slice — Engineering Audit

**Audit date:** 28 December 2026  
**Audited ref:** main after commit a8937a6022f50004219e1ab8a35010d4a2f77d85  
**Core CI evidence:** Runner #277, run 52327894391, SUCCESS. This validates the M2-policy/code checks and the existing core acceptance steps; it is not a web-app acceptance result.

## Decision

The first product proof will be a real web application launched through `shera run` using the existing interpreter architecture extended with explicit host capabilities. This is a genuine application only when all domain rules, validation, and request handlers are Shera source; host-language adapters provide bounded I/O/network/storage mechanics, not the business logic.

Native/WASM code generation is separated into G6-NativeWASM. It is important for the speed and deployment targets, but requiring it before the first application would delay the more immediate proof that Shera source can implement a useful product.

## Evidence-based current state

| Area | Evidence in main | Audit result |
|---|---|---|
| Parser and AST | src/parser/parser.py, src/ast/nodes.py | Realm and bring paths are parsed and retained in Program.brings. |
| Module resolution | src/modules/loader.py; CLI `check` and `run` | Initial resolver/linker follows `bring` recursively, maps project paths and `stdlib` realms, checks selected symbols, rejects cycles/ambiguity, and assembles declarations for interpreter execution. Realm-local visibility enforcement and modular DSA remain incomplete. |
| Host I/O | stdlib/io.sx | The file explicitly states that v0.1 interpreter has no host I/O execution. |
| HTTP / Net | Repository tree and IMPLEMENTATION.md | No HTTP server, routing, request/response runtime, or network host API is present. |
| Runtime wrappers | src/interp/interpreter.py::validate_runtime_value | Option and Result are recognized by the type system but currently raise a runtime guard because their representations are not implemented. |
| Build output | src/cli/main.py::cmd_build | shera build writes .shera/build/manifest.json with lowering metadata, not a native executable or WASM module. |
| Execution model | IMPLEMENTATION.md, src/interp/interpreter.py | Current execution is a Python tree-walking interpreter. This can be used for the first app only after real host capabilities are implemented and bounded. |
| Browser / persistence | Repository tree and standard library | No browser bindings, database adapter, or persisted web-app state is implemented. |
| AI Capability Benchmark | bench/m2, src/cli/bench.py | M2 is optional/advisory; it does not decide language quality or app readiness. |

## Ordered remediation

### 1. Stabilize v0.1.1 core semantics

Keep the current grammar as source of truth. Audit parser/checker/runtime agreement, unsupported types, return-path checks, ownership, effect declarations, and build semantics. Unsupported proofs must remain UNKNOWN or fail closed, never be upgraded to PROVEN by approximation.

Evidence: canonical acceptance script, full unit suite, golden positive/negative tests, DSA positive/negative/unsupported fixtures, and ownership negative controls.

### 2. Implement module resolution and linking

Define deterministic realm-to-path mapping; bring symbol resolution and visibility/export rules; duplicate, missing, cyclic, and ambiguous import diagnostics; cross-realm type/signature checks; and a linked project graph shared by check, verify, run, and SGR.

### 3. Implement effect-safe runtime types and host capabilities

Add actual Option and Result runtime representations. Give touch effects executable semantics. Introduce narrow, bounded host interfaces for file I/O, HTTP/Net, and persistent key/value or database storage. An act must not access a host capability unless its declared effect permits it. Test missing capability, path traversal, request-size limits, output escaping, malformed input, and storage failures.

### 4. Deliver G5-WebApp on the interpreter

Use a CRUD task manager as the first acceptance app: list, create, update/complete, and delete records; persistent state across server restart; a real HTTP API and browser UI; business rules and request handlers in Shera; runtime adapters limited to I/O, HTTP, and persistence. A clean checkout must launch the app using the documented `shera run` command.

Acceptance requires real requests against a running server plus browser-driven CRUD flows and persistence checks. Static HTML, a screenshot, mocked server, or Python/JavaScript business logic does not qualify.

### 5. Deliver G6-NativeWASM

Implement the native and/or WASM backend after the interpreter-hosted app is real. Build output must be executable for the declared target. Run the same web-app workload through both interpreters and compiled output; add differential correctness, toolchain pinning, and reproducible integration tests.

## Performance and memory evidence

First capture the interpreter-hosted app's startup time, request latency/throughput, peak RSS, and storage footprint. Label those measurements as interpreter/runtime-hosted. Then compare native/WASM builds using the same workload, hardware, input data, and correctness checks. No speed or lightweight claim before that evidence exists.

## Current status

- Runner #277 core CI: PASS.
- `bring` resolution and interpreter linking: IMPLEMENTED for the tested subset; see `tests/modules/test_loader.py`.
- Full realm visibility/effect isolation and modular DSA: NOT IMPLEMENTED.
- Real web application built and run by Shera: NOT IMPLEMENTED.
- G5-WebApp: OPEN.
- G6-NativeWASM: OPEN.
- M2: OPTIONAL / ADVISORY; no additional model responses are requested.

## Implemented interpreter-hosted vertical slice — awaiting CI acceptance

The repository now includes `examples/web_tasks/main.sx` and `stdlib/{http,tasks,html,text}.sx`. `shera run --web --data-dir .shera/data examples/web_tasks/main.sx` explicitly enables a loopback HTTP server and bounded persistent task-store adapter. Routing, input validation, HTML composition, and task workflows are Shera source; the host adapter provides HTTP transport, HTML escaping, integer formatting, and durable task-record reads/writes. Tests cover multi-realm linking/type-checking, Shera handler execution, create/complete/delete persistence, real HTTP GET/POST requests, HTML escaping, and oversized-body rejection. G5-WebApp remains OPEN until the code passes CI and browser-driven acceptance is added; this server is sequential and local-only.


## First web app execution proof — CI attempt #282 RED

The first CI attempt to validate `examples/web_tasks/main.sx` failed at parsing before type-check or runtime. The route handler's nested `flow` expression placed each `else` on a new line, but the v0.1.1 parser does not skip newline tokens inside expressions. The app source was corrected to keep that nested expression on one line, preserving the existing grammar. The entry act now accepts a port argument so CI can launch the full CLI on an ephemeral local port and send real HTTP requests. The next Runner must prove this exact path before the web vertical slice is claimed working.


## G5 browser and restart acceptance extension

The next acceptance layer adds two proofs beyond HTTP-library tests: a second `shera run --web` process must read tasks persisted by the first process after shutdown, and a real headless Chromium session must create, complete, and delete a task through the rendered form controls. Playwright is a development-only extra (`.[web-test]`); it is not a runtime dependency of Shera or the application. G5 remains OPEN until this browser-enabled workflow passes.
