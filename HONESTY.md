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
| Shera source test runner | Implemented | Manifest-driven .sx cases support Python-interpreter/verifier modes and selected native standalone-executable acceptance cases; native mode checks process exit, guard diagnostics, and exact scalar results |
| File read/write capabilities | Implemented for bounded operations | Host-minted, scoped capabilities with path and file-type restrictions |

Mekanisme integritas ini mendeteksi inkonsistensi antara sumber daya dan artefak yang tercatat.

Validasi tanda tangan dan manifest mengikat artefak pada kunci yang dipercaya, tetapi tidak membuktikan identitas pembuat. Pemeriksaan deteksi saja dapat melaporkan inkonsistensi tanpa memperbarui ledger.


### Native acceptance execution

The E4 bounded-generic runtime acceptance path includes native standalone-executable cases driven by \`shera test\`. For each native case, the runner creates an ephemeral Ed25519 private key, invokes \`build-native --exe\`, and launches the emitted executable with \`subprocess.run(shell=False)\` under a timeout. Exit code 0 is checked against the exact JSON scalar result; an expected exit code 6 is accepted only when the native runtime reports its guard failure diagnostic. Other exit codes, missing diagnostics, timeouts, build failures, or result mismatches fail the suite.

This native path currently covers the bounded E4 integer specialization and a runtime guard negative control. The negative control exercises an ask guard: a statically established vow BREACH is rejected by the native build before an executable is emitted (exit 4), so this phase does not claim a runtime vow-failure control. Text generic specialization remains covered by the existing WASM/interpreter acceptance path; the standalone executable argv wrapper does not claim Text ABI support. Compiler-internal and verifier tests remain Python-based.


## Current technical boundaries

### Verification and trusted computing base

The supported DSA path uses Z3 through the toolchain's solver bridge. **Z3 is part of the trusted computing base (TCB)** for solver-backed verification: the current production path does not independently validate a general proof certificate from a separate small checker. Solver verdicts are scoped to the supported encoding, source identity, DSA semantics, and configured resource limits.

Tier 3 is the highest-effort Z3 verification tier in the current phase. It uses a bounded solver timeout and rejects UNKNOWN; it does not imply an independently checkable proof-certificate architecture. CVC5 fallback and a standalone independent Tier-3 certificate checker are not implemented.

UNKNOWN is never equivalent to PROVEN. A BREACH verdict is not overridden by a permissive build policy. Unsupported constructs are rejected or remain UNKNOWN; they are not silently approximated.

### Execution and concurrency

Cooperative SPSC concurrency with linear ownership transfer is implemented and natively executable (Phase 1). The admitted native subset uses a deterministic cooperative scheduler, bounded channels, runtime endpoint-owner claims, and explicit sender-slot invalidation after successful bond transfer. Native full-channel sends and invalid states use defined nonzero exit codes rather than queue overwrite. This is a restricted Proof of Execution, not a production-complete concurrency runtime.

Deadlock freedom, starvation freedom, MPMC, general continuation/cancellation semantics, and arbitrary FFI alias revocation remain OPEN. The security boundary and exact claims are recorded in [SECURITY-GUARANTEE.md](docs/concurrency/SECURITY-GUARANTEE.md).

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
