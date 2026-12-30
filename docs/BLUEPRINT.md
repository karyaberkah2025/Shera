# Shera Professional Language Blueprint v0.3

Status: **strategic contract adopted; roadmap items below are NOT claims of implementation**.
Baseline: `main` at `8855ff2944cfcb841c0ee4588ab0a2e549739cae` (PR #27 / v0.2 reconciliation).
Canonical language contract remains `spec/SHERA-SPEC-v0.1.2.md`. This blueprint does not silently change the grammar or canonical specification.

## 1. Identity

> Shera is a language in which trust is a resource checked across development, build, distribution, and execution. Artifacts whose evidence is insufficient, whose specification is weak under the selected policy, or whose capabilities are unauthorized are rejected with an explainable trace.

Shera's design is systems-first; delivery is applications-first. Its four design goals remain **easy, fast, very safe, and lightweight**. Shera is not defined merely as a proof language: its product identity is capability-secure programming plus trust-bearing, re-verifiable software artifacts.

## 2. Binding architecture decisions

### 2.1 Trust Continuum

Trust evidence follows the artifact lifecycle:

- **Development:** pact obligations, static types, capability/effect checks, and mutation-qualified contracts.
- **Build and distribution:** content-addressed attestations bind the exact source tree, dependency graph, compiler/toolchain identity, language/spec version, DSA semantics and solver identity, mutation evidence, target, policy identity, and produced artifact digest. Consumers can independently re-verify the chain.
- **Execution:** the strict loader authenticates the exact artifact bytes and verifies the signed attestation and applicable execution policy before launch.

Each transformation creates a new attestation linked to its immutable inputs and output. Evidence is stale when any bound input changes. Rebuild/re-verification must mark dependent evidence STALE and invalidate derived cache entries. **Cache invalidation must never erase the append-only audit/ledger history.** A runtime loader cannot compare source files that are absent from a deployed artifact; it validates the signed build attestation, artifact digest, compiler/policy identities, and revocation/freshness metadata actually available at load time. Source/compiler drift is detected when rebuilding or re-verifying the source package, not by pretending the loader can see unavailable files.

### 2.2 Trust Constraint Graph

The trust graph is a deterministic policy evaluation over the transitive dependency graph. The compiler owns semantic evaluation; the strict loader enforces the resulting signed policy/attestation at execution; package tooling may expose dependency explanations and remediation.

- **UNKNOWN propagation:** an UNKNOWN dependency propagates UNKNOWN to the root under strict policy. A root-level, explicit `assume` may authorize a documented risk only if policy permits it; it does not rewrite UNKNOWN evidence into PROVEN.
- **WEAK rejection:** any node below the configured mutation-evidence threshold is rejected in strict mode. No averaging across dependencies is permitted.
- **Capability union:** required capabilities are accumulated over the reachable graph. The application boundary must supply an authorized host-minted capability for every required capability. Missing grants identify the dependency and effect that require them.
- **Explainable rejection:** diagnostics include dependency path, node, source location where available, failed constraint, evidence identity, and a safe remediation. A display trace is not itself proof.

No arbitrary scalar trust score or fungible "budget" is used. Policy thresholds and evidence categories are explicit and versioned.

### 2.3 Capability ergonomics: explicit boundary, no ambient authority

The accepted B1 model is preserved: capabilities are host-minted values, cannot be forged by source code or JSON, and are passed/forwarded according to the existing checked parameter rules. Entry-point injection remains narrowly scoped to the accepted CLI contract.

The phrase **Implicit Local, Explicit Boundary** is adopted only as a DX objective, not as permission to create ambient module authority. The compiler may infer and display effect summaries inside a module, but it must not silently mint authority, widen a capability, or bypass B1 forwarding rules. Any future source-level capability elision is deferred until a separate design proves that compiler-lowered value flow is observationally equivalent to explicit B1 and retains forgery/escape rejection.

### 2.4 Backend and language scope

- Keep the shared C emitter and pinned Clang backend for native and WASM. No direct LLVM API integration in this roadmap.
- Do not introduce ambient module capability declarations.
- No crypto/security claim requiring constant-time guarantees without dedicated analysis and evidence.
- No production concurrency before ownership/resource-lifetime foundations support data-race freedom.
- Keep the canonical grammar stable for E1; no new syntax is required for Text.

## 3. Dependency-ordered roadmap

A gate opens only after its dependencies are accepted. Work outside the active gate is not started.

| Gate | Scope | Exit criteria |
|---|---|---|
| E1-A | Text runtime + DSA sequence model | Defined byte semantics; runtime operations; solver encoding with matching semantics; PROVEN/BREACH/UNKNOWN tests; no EBNF change. |
| E2-A | Pure-Shera test pack and shera test | Versioned suite.json; .sx test programs; run/prove/breach/unknown modes; human + JSON reports; non-zero on any unexpected result; five golden fixtures and all five E1-A scenarios migrated; negative control proves the runner rejects a failing test. Python remains the toolchain/test-harness implementation language. |
| E1-B | write_text capability | Starts only after E2-A is CLOSED; separate host-minted write capability; broker path confinement; traversal/symlink/forgery denial; safe write/replace semantics; explicit forwarding; read capability unchanged. |
| E1-C | Text ABI: interpreter/native/WASM | Pointer+length ABI, per-act bounded arena/lifetime; differential parity across all three targets; reject unsupported ABI cases. |
| E2-B | Remaining core DX | Deterministic AST-based shera fmt; generated-C #line diagnostics mapped to .sx locations. |
| E3 | Flagship application | A real config validator/file processor using Text and capability I/O, with strict policy and reproducible tests across interpreter/native/WASM; external developer usability test. |
| E4 | User-defined generics | Bounded monomorphization; Text in aggregates such as List<Text> and form/shape payloads; soundness, resource, and code-size limits tested. |
| E5 | Registry + Trust Constraint Graph | Minimal package manager/registry; signed, content-addressed attestations; transitive re-verification; deterministic graph constraints and dependency trace. |
| E6 | Concurrency (deferred) | Data-race freedom demonstrated from ownership/resource rules, negative tests, and runtime evidence. No concurrency implementation before E1–E5 and ownership prerequisites. |


### 3.1 Owner-approved sequencing amendment (30 December 2026)

After E1-A was accepted on main, the owner advanced only the test-runner portion of E2 as **E2-A**. This is an explicit dependency reorder: E2-A runs before E1-B. It does not open E1-B in parallel. **E1-B is the next implementation gate after E2-A is CLOSED and merged.** The remaining E2 work (formatter and source-mapped native diagnostics) is E2-B and remains later in the roadmap.

### 3.2 E2-A test-runner contract

- A suite is a directory containing suite.json (schema version 1) and its referenced .sx tests. Every .sx source below the suite directory must be declared in the manifest; source paths must remain inside that directory.
- Each manifest record names an id, file, act, and one mode: run, prove, breach, or unknown. Run records also carry a concrete JSON args array and may carry expected.
- Run passes only when the act executes with runtime pact guards intact and an optional expected result matches. Prove requires Tier 2 PROVEN. Breach requires BREACH plus a concrete counterexample. Unknown passes only when the verifier returns UNKNOWN; it never upgrades UNKNOWN to success outside this explicitly declared negative control.
- The command prints one human-readable line per test and writes a structured JSON report. Any unexpected result returns non-zero (exit 10). Invalid/malformed manifests return syntax exit 2.
- The tests being exercised are Shera .sx programs. The runner is part of the Python toolchain, and suite.json is declarative routing/expectation metadata; E2-A does not claim a self-hosted compiler or a Python-free toolchain. Python tests remain appropriate for parser, checker, signature, CLI, manifest-validation, and test-runner internals.
- The default suite migrates five existing golden programs (max_ok, max_bug, unknown_case, inc_safe, inc_overflow) and all five E1-A scenarios (length, equality, contains BREACH, unsupported-regex UNKNOWN, and UTF-8 parity including multi-byte text). A separate deliberately failing .sx fixture must make the command return non-zero; it is invoked only by the runner's negative-control test, not by the default passing suite.
- E2-A may close only when all suite cases, runner internals, negative control, existing Python regression suites, and the complete CI workflow pass on one exact commit.

Task Manager provenance check: the current repository tree and the searched path history/code-search scope contain no recoverable Task Manager source. No restoration or historical commit is claimed. A bounded rebuild using Text and Option/Result may be considered as an E3 flagship candidate, with a new provenance record, only after E2-A/E1-B/E1-C prerequisites are met.

## 4. E1-A normative design contract

### 4.1 Text representation and operations

- Text is a valid UTF-8 byte sequence. Invalid UTF-8 is rejected at every external-input boundary; internal Text values preserve the invariant.
- E1-A uses **byte-wise semantics**: `len` returns UTF-8 byte length; `eq` compares bytes exactly (no implicit Unicode normalization); `concat` concatenates byte sequences; `contains` tests for a byte-subsequence.
- No implicit normalization, locale-sensitive comparison, grapheme indexing, or Unicode collation is included in E1-A. Those require separately specified APIs and semantics.
- Concatenation must be checked for length overflow and allocation failure. Runtime ownership/lifetime rules must prevent use-after-free; the implementation must not claim a complete ownership model where one does not exist.
- Runtime Text operations are concrete execution behavior. Z3 is used only to discharge supported verification obligations; it is not the runtime string engine.

### 4.2 DSA model and fail-closed behavior

The DSA encoding must model the same byte-sequence semantics as the runtime. The implementation must demonstrate that its selected Z3 sequence/bit-vector representation preserves byte values and operation meaning; a Unicode-string abstraction that changes byte length/equality semantics is not an acceptable substitute.

Supported obligations in E1-A are limited to direct Text values in the documented bounded act fragment: `len`, `concat`, `eq`, and `contains`. Text fields nested in forms/shapes and Text collections are deferred to E4, where aggregate representation and ownership constraints are addressed. Unsupported constructs, solver timeout, resource exhaustion, or undecided obligations produce **UNKNOWN**, never PROVEN. Counterexamples produce BREACH. Only a solver proof in the admitted fragment produces PROVEN.

### 4.3 Required acceptance matrix

| Case | Runtime expectation | DSA expectation |
|---|---|---|
| ASCII and multi-byte UTF-8 length | Exact byte count | PROVEN for supported bounded obligation |
| Concatenation and equality | Byte-preserving, exact equality | PROVEN when entailed |
| Contains: present/absent | Exact byte-subsequence result | PROVEN or BREACH with counterexample |
| Canonically equivalent but byte-distinct UTF-8 | Not equal absent explicit normalization | Same byte semantics in solver |
| Invalid UTF-8 external input | Rejected | No PROVEN value admitted |
| Unsupported/large/timeout obligation | Runtime still follows defined semantics | UNKNOWN, fail-closed under strict policy |
| Runtime vs solver disagreement | Acceptance failure | Gate RED; no waiver |

E1-A is CLOSED only when tests cover positive, negative, and UNKNOWN outcomes; runtime/DSA semantic parity; deterministic solver identity/configuration; and no grammar change. A GREEN unrelated suite is not E1-A evidence.

## 5. Production-readiness criteria

Shera is not called production-ready until all are demonstrated with reproducible evidence:

1. An external developer builds a useful real application using only the maintained tutorial and documented toolchain.
2. The same application's behavior has differential parity across interpreter, native, and WASM targets for its admitted features.
3. Strict policy rejects a weak dependency and a tampered artifact, with explainable diagnostics and no unauthorized output/execution.
4. Same-environment builds are reproducible with compiler, dependency, policy, and artifact identities recorded.
5. Performance is measured by a reproducible harness against named baselines; no unsupported speed claims.
6. No known soundness hole remains in the explicitly declared supported fragment, with negative controls and fail-closed UNKNOWN behavior green.

## 6. Explicit non-goals for v0.3

- Direct LLVM backend/API.
- Ambient authority or module-level capability declarations.
- Unanalysed constant-time cryptographic claims or a crypto flagship.
- Early production concurrency.
- General Unicode normalization/grapheme semantics in E1-A.
- Public registry before the trust-attestation and dependency-graph prerequisites.
- Claims that roadmap items are implemented merely because they appear here.

## 7. Version and evidence policy

The current package/compiler implementation version is 0.3.0; the canonical language contract is SHERA-SPEC v0.1.2. This blueprint is a roadmap/architecture document and does not by itself change the language grammar or spec version. Implementation version changes must follow the repository's evidence invalidation rules. Every gate's code, acceptance tests, implementation status, changelog, and same-commit Runner evidence must agree before it is marked CLOSED.
