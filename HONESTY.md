# HONESTY

## Project identity and governing contract

Shera is a **Formally Verified Systems Programming Language** built around the principle **Trust as a Verified Resource**. Its design combines readable source constructs, explicit contracts, linear-resource checking, effect/capability declarations, static verification, evidence ledgers, and authenticated build artifacts.

The active language contract is [SHERA-SPEC v0.1.2](spec/SHERA-SPEC-v0.1.2.md). The package/compiler implementation version is 0.3.1; it is independent of the language-specification version. A design document or RFC does not change the active language contract unless it is explicitly reviewed and promoted.

Shera is in an early core-implementation phase. It is a real, executable language and toolchain, but production readiness is capability-specific. A feature is considered implemented only within the exact scope supported by its code and reproducible acceptance evidence.

## Current capability status

| Area | Current status | Verified boundary |
|---|---|---|
| Lexer, parser, checker, CLI, interpreter | Implemented | Python-based toolchain for the admitted .sx language subset |
| Contracts and pact guards | Implemented | ask/vow checks are enforced for supported static and runtime paths |
| Deterministic Static Analysis (DSA) | Implemented for a bounded fragment | Z3-backed Bool, integer, selected collection/result, and direct UTF-8 Text obligations |
| Verification verdicts | Implemented | PROVEN, BREACH, and UNKNOWN remain distinct; unsupported or unresolved obligations fail closed |
| Linear bond ownership | Implemented for direct sequential bindings | Checker rejects copying, use-after-move, and unconsumed direct bonds on supported paths |
| touch effects and registered capabilities | Implemented for admitted host boundaries | Declared effects and host-minted capability scopes are checked for supported operations |
| Trust Ledger and strict policy | Implemented for bounded module/artifact flows | Evidence binds source, toolchain, verification, policy, and supported artifact identities |
| Native shared objects and executables | Implemented for restricted subsets | Scalar ABI and authenticated manifest paths; strict executable loading currently relies on Linux /proc/self/fd |
| WebAssembly | Implemented for admitted freestanding targets | Bounded scalar and selected Result ABI; only explicitly registered host imports are supported |
| E4 bounded generics | Accepted for bounded Phase 1 | The admitted max[T ~ Ord] fixture has concrete Int and direct-Text specializations; this is not unrestricted generic programming |
| Shera source test runner | Implemented | Manifest-driven .sx test cases with run, prove, breach, and unknown expectations |
| File read/write capabilities | Implemented for bounded operations | Host-minted, scoped capabilities with path and file-type restrictions |

Mekanisme integritas ini mendeteksi inkonsistensi antara sumber daya dan artefak yang tercatat.

Validasi tanda tangan dan manifest mengikat artefak pada kunci yang dipercaya, tetapi tidak membuktikan identitas pembuat. Pemeriksaan deteksi saja dapat melaporkan inkonsistensi tanpa memperbarui ledger.

## Current technical boundaries

### Verification and trusted computing base

The supported DSA path uses Z3 through the toolchain's solver bridge. **Z3 is part of the trusted computing base (TCB)** for solver-backed verification: the current production path does not independently validate a general proof certificate from a separate small checker. Solver verdicts are scoped to the supported encoding, source identity, DSA semantics, and configured resource limits.

Tier 3 is the highest-effort Z3 verification tier in the current phase. It uses a bounded solver timeout and rejects UNKNOWN; it does not imply an independently checkable proof-certificate architecture. CVC5 fallback and a standalone independent Tier-3 certificate checker are not implemented.

UNKNOWN is never equivalent to PROVEN. A BREACH verdict is not overridden by a permissive build policy. Unsupported constructs are rejected or remain UNKNOWN; they are not silently approximated.

### Execution and concurrency

The current language/runtime execution model is synchronous and single-threaded. There is no production task scheduler, thread runtime, async executor, actor runtime, cancellation protocol, or channel implementation.

The concurrency vocabulary **spawn** and **channel<T>** appears in the v0.2.0 RFC draft only. It is not part of the active v0.1.2 contract and cannot be used as an implemented language feature. The current realm is a module/verification boundary, not a runtime actor or memory sandbox. Current bond checking is sequential ownership analysis; it does not establish concurrent data-race freedom.

### Native, WebAssembly, and foreign interfaces

Native executable output is restricted to the admitted scalar ABI and supported host environment. Cross-platform executable portability and aggregate CLI ABI are not claimed. The WebAssembly backend is freestanding for its admitted target and does not imply WASI or unrestricted host API access.

Foreign functions and host adapters remain explicit trust boundaries. A foreign implementation is not proven merely because its declaration has a pact. Host results, external side effects, key provisioning, and operating-system behavior must be treated according to their separately documented assumptions and policy checks.

### Language and ecosystem scope

The standard library is incomplete. bring links source modules; it is not a package manager or public registry. User-defined generics are limited to the accepted bounded specialization scope. General aggregate ABI lowering, broad platform portability, a bootable OS/kernel, and end-to-end automatic repair with patch generation and re-verification are not implemented.

## Concurrency and architecture references

- [Concurrency architecture](docs/concurrency/actor-model.md) describes the proposed actor and ownership-transfer model.
- [v0.2.0 concurrency RFC](docs/rfc/SHERA-SPEC-v0.2.0-draft.md) is a draft only.
- [Architecture overview](docs/architecture/overview.md) explains the trust pipeline and current boundaries.
- [Implementation status](docs/engineering/implementation-status.md) records implementation scope by subsystem.

## Evidence and change policy

A design is not an implementation. A parser accepting syntax is not proof of runtime safety. A successful workflow validates only the exact commit and workflow it executed. Every public capability claim must identify its supported scope and must not exceed the corresponding implementation and acceptance evidence.
