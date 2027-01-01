# HONESTY

## Project identity and implementation stage

Shera is a **Formally Verified Systems Programming Language**: a real systems programming language designed for mathematical safety, secure and dependable systems, and deployable software, with formal verification integrated into its compiler/toolchain. Shera is in its **early core-implementation phase (v0.3 roadmap)**; this describes implementation maturity, while the binding language specification currently remains v0.1.2. The engineering target is production systems software. Production readiness is earned per capability through implementation and reproducible acceptance—not asserted from the project identity.

A complete standard library, production-grade concurrency, package/registry ecosystem, and broad platform/runtime support remain roadmap work (v0.3+ or later). Standalone native executable output is now implemented and accepted for scalar CLI parameters and scalar returns: `build-native --exe` emits a real `main()`, signs the executable digest in the Ed25519 manifest, and strict execution launches the authenticated open descriptor through `/proc/self/fd`. The wrapper retains pact guards and maps guard failure to interpreter runtime exit code 6. Aggregate CLI ABI, foreign acts, and cross-platform portability are not claimed. Unsupported constructs remain explicit rejections, never placeholders.

## Current capability matrix — 31 December 2026

This is the current implementation boundary. Historical audit entries below remain project history and are not current status. In particular, historical statements that M2/G4 made the overall release BLOCKED are superseded: M2 is an optional AI-model experiment, never a Shera language acceptance gate, quality verdict, or release blocker. Missing, incomplete, or low-scoring M2 evidence must never be reported as a Shera language deficiency.

| Capability | Current status | Boundary |
|---|---|---|
| Installable CLI / interpreter | Implemented | Python package; runtime pact guards |
| Shera source test runner (E2-A) | CLOSED — manifest-driven Shera source test suite | Python CLI executes manifest-selected .sx acts in run/prove/breach/unknown modes; 19-case suite, JSON report, path confinement, and negative control accepted on exact commit fcb1c38c; Runner #509 GREEN (53/53). Toolchain remains Python; no self-hosting claim. |
| Pact verification | Implemented for a bounded fragment | Z3-backed DSA; PROVEN, BREACH, UNKNOWN remain distinct and fail-closed |
| Text runtime + DSA (E1-A) | CLOSED — bounded direct-Text fragment | Runner #504 GREEN on exact commit; 11 dedicated tests plus full regression suite. Aggregate Text remains deferred to E4; native/WASM Text ABI remains E1-C. |
| Tier 3 | Implemented for current phase | Highest-effort Z3 tier, 30,000 ms timeout; UNKNOWN rejected. Independent certificate checker is v1.0+ research, not a v0.3 blocker |
| Trust Ledger / Packages-as-Proofs | Implemented for bounded module flows | Source/spec/compiler/mutation evidence and artifact binding; weak transitive evidence rejected by strict policy |
| B1 capability checker + runtime filesystem read | CLOSED | Host-minted project-root FileReadCap; repeated read_text and explicit forwarding; traversal/symlink escape and JSON forgery rejected |
| Native shared object | Implemented | .so output; foreign C integration remains an explicit trust boundary |
| Standalone native executable | Implemented for restricted scalar ABI | Ed25519 manifest and authenticated open-fd execution; aggregate ABI and cross-platform execution excluded |
| WASM B3 | CLOSED for admitted scope | Freestanding scalar wasm32 plus one capability-gated host operation; no WASI, aggregate ABI, or general host API |
| Bounded Option/Result map | Implemented in interpreter/DSA fragment | F2-C bounded scope; not general higher-order functions or native aggregate lowering |
| Complete standard library | Not implemented | Current std.io.read_text is bounded broker-backed capability, not general I/O |
| User-defined generics (E4) | CLOSED — bounded Phase 1 Int/Text specialization acceptance | Native generated C/shared-object symbols and WASM exports for the unchanged `max[T ~ Ord]` fixture are concrete and mangled; WASM `max_Int` is proven through the existing DSA-issued `native-int64-abi` range-certificate path (the audit confirmed this path already existed for ordinary Int; the separate WASM Result exception remains unchanged), and `max_Text` executes through the existing E1-C ptr+len arena ABI. All six E4 criteria passed on the same full-validate commit `81be674c40fddec9f9a4ba50ffd5ca8f79f50b96`, Runner #694 SUCCESS. This does not close unrestricted generics or aggregate generic lowering. |
| Production concurrency | Not implemented | No production-grade task/thread/async runtime |
| Package manager and public registry | Not implemented | bring is source-module linking, not package installation |
| Broad platform portability | Not implemented | Strict native executable relies on Linux /proc/self/fd; WASM is freestanding wasm32 |
| ABDR end-to-end automatic repair | Not implemented | Detection/explanation and mutation suggestions exist; automatic patch + regression + re-verification incomplete |
| SSSV Phase 3 Core | ACCEPTED — bounded 100% PROVEN integer/boolean core | PR #45 is merged. Core DSA obligations are PROVEN with zero UNKNOWN mutations and mutation score ≥0.8; dedicated host validator harness passed 8 tests. [Post-merge Runner #668](https://github.com/karyaberkah2025/Shera/actions/runs/52940010859) completed SUCCESS. This is core acceptance, not proof of complete production deployment readiness. |
| SSSV Phase 4-B bounded WASM Result ABI | ACCEPTED — DSA-certified bounded Result<Int,Int> | WASM32 `shera_main` export empirically confirmed sret ABI `(i32, i64, i32) -> ()`; 16-byte struct layout is statically asserted. Five interpreter parity vectors, two Wasmtime guard traps, and fail-closed unbounded Result test passed. E4 WASM generic binding remains OPEN; Option/map/List and other aggregate types remain excluded. [Runner #687](https://github.com/karyaberkah2025/Shera/actions/runs/52984450348) completed SUCCESS. |
| Bootable OS/kernel | Not implemented | Long-term design goal only |

## E4 bounded generics — CLOSED for bounded Phase 1 Int/Text specializations

The binding design and exact admitted limits are recorded in `docs/E4-BOUNDED-GENERICS.md`. PR #44's native acceptance remains in force: the fixture verifies concrete generated C and native shared-object symbols for `Int` and `Text`; merged-main Runner #666 passed.

PR #53 adds the WASM specialization acceptance without changing the E4 fixture, checker, monomorphizer, DSA implementation, or lowering. The source audit confirmed that the existing CLI branch already routes ordinary WASM Int specializations through `verify_int_range(..., native_abi_inputs=True)`; only the separately accepted WASM `Result<Int,Int>` path is excluded. PR #53 adds regression coverage proving that `max_Int` receives an actual `PROVEN` certificate with input domain `native-int64-abi`, bound to the same aggregate source hash, DSA semantics, and lowering semantics recorded in the artifact manifest. `max_Text` is supported by the existing E1-C direct-Text lowering: ptr+len inputs, 1 MiB arena, and status/out-parameter result ABI. Wasmtime introspection and execution match the Interpreter for the two Int vectors and two Text vectors; a forced UNKNOWN range verdict is rejected before any WASM artifact or manifest is emitted.

All six E4 acceptance criteria passed together on commit `81be674c40fddec9f9a4ba50ffd5ca8f79f50b96`, [Runner #694](https://github.com/karyaberkah2025/Shera/actions/runs/52991992970) SUCCESS. This closes E4 only for the existing `max[T ~ Ord]` fixture with concrete `Int` and direct-`Text` specializations. It does not claim unrestricted generic arguments, mixed Text ABI, aggregate generic lowering, or closure of E1-C as a whole.

### Runner #693 — RED, preserved (test harness instrumentation)

Runner #693 tested commit `77c6b47645d4723b4f4f19183a9858ade51d74dd` and failed only in the new E4 test harness: `TypeError: cannot unpack non-iterable _SentinelObject object` at the attempt to read `Mock.return_value` from a wrapping mock. The actual WASM build and earlier assertions had passed; the failure was the test's incorrect use of the mock API, not a compiler, DSA, or WASM semantic failure. The harness now captures the real issuer return tuple through an explicit `side_effect` wrapper and asserts its source-hash/semantics binding. Runner #693 remains RED in the audit history; it is not erased by the corrected GREEN run #694.

## SSSV Phase 2 boundary and Phase 3 Core acceptance — 31 December 2026

SSSV Phase 2 remains a **Bounded Prototype with Documented Limits**. Its host-side structural parser and simplified Text/Result paths can leave residual DSA mutants as `UNKNOWN`; that limitation remains explicit and is not reclassified as a Phase 3 result.

SSSV Phase 3 Core is integrated and accepted for its bounded integer/boolean transaction-validation scope. The core acceptance verifies that the entrypoint and imported strict-ledger obligations are `PROVEN`, with zero UNKNOWN mutations and mutation score at least 0.8. The dedicated transaction-validator host harness passes all 8 positive/negative boundary cases. PR #45 merged as `b66dedb668f1da1d2c6eab4ddaff4714ce6992d0`; the exact post-merge main workflow [Runner #668](https://github.com/karyaberkah2025/Shera/actions/runs/52940010859) completed SUCCESS.

This status means **SSSV Phase 3 Core acceptance is GREEN / 100% PROVEN for the admitted core obligations**. It does not claim that the complete SSSV application, external storage integration, deployment hardening, operational monitoring, or all production threat scenarios have been accepted. Phase 2's documented limitation remains historically and technically distinct from Phase 3's accepted core.

## SSSV Phase 4-A — Native bounded Result ABI

native bounded Result<Int,Int> ABI verified with DSA payload range certificate; WASM Result lowering remains OPEN.

P2-A v2 extends the existing DSA range-proof issuer to prove every payload in both canonical Result variants fits signed Int64 under successful asks. Native lowering requires that certificate and emits the deterministic `int32_t tag; int64_t value` ABI; the standalone executable wrapper preserves interpreter-compatible tagged JSON and the existing guard-failure exit code 6. The original SSSV Phase 3 fixture passed interpreter/native success and boundary parity, exact guard-breach exit-code checks, and fail-closed rejection of an unbounded Result payload. [Implementation commit `8c42a9ed7f2f3f7e325e8a37495401636d1d318f`](https://github.com/karyaberkah2025/Shera/commit/8c42a9ed7f2f3f7e325e8a37495401636d1d318f) and [Runner #681](https://github.com/karyaberkah2025/Shera/actions/runs/52977392707) completed SUCCESS. WASM Result lowering remains OPEN; Option/map remain excluded. E4 remains OPEN.

## SSSV Phase 4-B — WASM bounded Result ABI

WASM bounded Result<Int,Int> ABI verified with DSA payload range certificate. WASM execution correctly traps on guard breach via C abort() translation.

The P2-B implementation threads the target through the parity emitter and keeps its C preamble target-specific: native emission retains the libc/setjmp panic path, while freestanding wasm32 uses only the freestanding headers and `__builtin_trap()`. The WASM export was inspected through Wasmtime and empirically reported `params=['i32', 'i64', 'i32'], results=[]`, confirming the wasm32 C ABI's hidden sret pointer. The host acceptance test allocates 16 bytes in exported linear memory, passes the scratch pointer as the first argument, and reads the tag at offset 0 and Int64 payload at offset 8. Compile-time assertions enforce a 16-byte struct and payload offset 8.

Acceptance covers five interpreter/WASM parity vectors: `(417,true)`, `(417,false)`, `(0,true)`, `(999,true)`, and `(999,false)`; ask-guard breaches at `(-1,true)` and `(1000,true)` trap in Wasmtime; and unbounded Result lowering without a DSA range certificate remains rejected. The full validate workflow ran 555 regression tests successfully, and the dedicated P2-B test ran all 3 tests successfully.

P2-A native implementation: commit [`d9437b01658cac3397864bc0641fa2de99ed111d`](https://github.com/karyaberkah2025/Shera/commit/d9437b01658cac3397864bc0641fa2de99ed111d), [Runner #682](https://github.com/karyaberkah2025/Shera/actions/runs/52977806987) SUCCESS. P2-B WASM implementation: commit [`4207455eca7198a1329c60d022469e13945710f7`](https://github.com/karyaberkah2025/Shera/commit/4207455eca7198a1329c60d022469e13945710f7), [Runner #687](https://github.com/karyaberkah2025/Shera/actions/runs/52984450348) SUCCESS.

This acceptance is limited to the DSA-certified bounded `Result<Int,Int>` ABI. E4 bounded generics WASM binding remains OPEN. Option, map, List, and all other aggregate types remain excluded from wasm32 lowering. E4 remains OPEN.

## E1-A Text runtime and DSA sequence model — CLOSED (bounded direct-Text scope)

E1-A is accepted on exact commit `2f8a5ce23b20e8f328d3db64b556fd2eabe107db`; [Runner #504](https://github.com/karyaberkah2025/Shera/actions/runs/52705487829) completed **SUCCESS**, with all 51/51 steps green. The dedicated `tests/test_e1a_text.py` step passed all 11 tests, and the same run passed the complete regression suite.

Text runtime values/literals are validated as UTF-8. `Text.len` counts UTF-8 bytes; equality/inequality are byte-wise; concatenation preserves byte sequences; `Text.contains[...]` tests byte-subsequence membership. Direct Text values map to Z3 `Seq(BitVec(8))`; supported DSA operations are byte length, equality/inequality, concatenation, and contains. Unsupported Text operations and solver timeouts remain fail-closed. Because `Seq(BitVec(8))` admits invalid UTF-8 byte strings, a BREACH model involving an unconstrained Text symbol is downgraded to UNKNOWN until valid-UTF-8 constraints are modeled; fixed literal asks can still yield concrete Text counterexamples.

Text nested in forms/shapes and collections is deliberately deferred to E4. Native/WASM Text ABI is deferred to E1-C. E1-A does not claim Unicode normalization, grapheme indexing, regex, or Unicode collation. EBNF and canonical language specification v0.1.2 were not changed.

### Runner #502 — RED, preserved (30 December 2026)

- Exact tested commit: `64047b55192a85a5840d4e05c9d376f85f00b635`; [GitHub Actions run #502](https://github.com/karyaberkah2025/Shera/actions/runs/52704779959).
- The first three acceptance steps (B3, B1, B1-G2) passed. The unified v0.1.1 acceptance pack ran 470 tests and failed 3 assertions; E1-A's dedicated CI step was skipped and therefore was **not executed**.
- Failure 1: an assistant-authored change rewrote the existing PROVEN explanation and broke the closed-shape test's established diagnostic contract.
- Failures 2–3: the DSA semantics identity was intentionally bumped for proof-cache invalidation, but the F3-A1 test fixture still passed a hard-coded previous identity. This caused the native-lowering checks to reject the proof as stale before their intended obligation-identity/lowering-semantics assertions.
- Correction: restore the backward-compatible PROVEN explanation and make the native test fixture consume the imported current `DSA_SEMANTICS` constant. The RED run remains historical evidence; it is not erased or counted as a pass.

## E2-A Shera source test runner — CLOSED

The E2-A branch candidate adds shera test [directory]. The source tests are Shera .sx programs; suite.json is declarative metadata that selects a file/act, expected mode, and concrete runtime arguments. The runner itself is implemented in the existing Python CLI/toolchain and does not claim self-hosting.

Modes are deliberately distinct: run executes the act with interpreter ask/vow guards and checks an optional expected result; prove requires Tier 2 PROVEN; breach requires BREACH with a non-empty concrete counterexample; unknown requires UNKNOWN. One unexpected outcome makes the command exit 10. Invalid manifests, unlisted .sx files, and suite path escapes are rejected with syntax exit 2. The default JSON report is written to .shera-test-report.json inside the suite; --report selects another destination.

The branch suite migrates five golden fixtures verbatim (max_ok, max_bug, unknown_case, inc_safe, inc_overflow) and the five E1-A scenarios (Text length, equality, contains BREACH, regex UNKNOWN, and UTF-8 parity across ASCII/accent/emoji/CJK/mixed strings). A separate intentionally failing Shera .sx fixture is used only by the Python runner regression test to prove the command returns non-zero; it is not included in the default passing suite. Tests of the parser, checker, CLI, signatures, manifest/path security, and test runner remain Python because they test the toolchain rather than Shera user programs.

**E2-A is CLOSED** on exact commit `fcb1c38c715d3a3f8869c530426b9aa50f23805f`; [Runner #509](https://github.com/karyaberkah2025/Shera/actions/runs/52709975327) completed **SUCCESS, 53/53 steps**. Both dedicated E2-A CI steps passed: the 19-case pure-Shera suite and runner-internal/negative-control acceptance. The same run passed the full existing regression suite and backend/trust acceptance. The suite contains five byte-identical copies of existing golden fixtures and all five E1-A source-test scenarios. E1-B is now unblocked as the next gate; it is not implemented in this PR.

## Task Manager source provenance search — 30 December 2026

No Task Manager source was recovered or restored. The main tree was inspected at commit 1f714507605bd100450d1656e898cf64544092db. GitHub code searches for task_manager, task manager, and todo returned no source matches. Path-specific commit history queries for examples/task_manager, examples/task_manager/main.sx, examples/task-manager, examples/task-manager/main.sx, task_manager.sx, and examples/task_manager.sx each returned zero commits. No source file or originating commit can therefore be cited from this search scope; no historical provenance is invented.

A limited rebuild using the accepted direct-Text semantics and the implemented Option/Result fragment is a possible E3 config/file-processing or task-list flagship candidate. It is not part of E2-A, and should not begin before the E2-A → E1-B → E1-C sequence is accepted. A rebuilt application would have new provenance, not a claim of historical restoration.

## B1 capability checker and runtime filesystem capability — CLOSED

B1 is CLOSED against owner acceptance criteria and same-commit Runner evidence.

The policy-aware checker is wired into CLI compiler and analysis paths. It rejects registered capability literals (E-CAP-002), requires matching capability parameters for registered touch effects (E-CAP-001), permits direct repeated forwarding, and rejects local aliasing/return.

B1-G2 adds a host-minted FileReadCap scoped to the project root and broker-backed std.io.read_text. The CLI injects the capability only into the first parameter of entry act main; downstream acts receive it only through explicit forwarding. Path traversal, symlink escape, missing capability, non-entry injection, and JSON-shaped capability forgery are rejected. This is not general filesystem access: the admitted operation is UTF-8 read_text within the project root.

**Acceptance evidence:**
- PR #25 head 51ba6b911ece179d77c33e842973dd2213bc509d: Runner #455, [run 52577066886](https://github.com/karyaberkah2025/Shera/actions/runs/52577066886), GREEN.
- Merged main commit 54732a04e4b3aab1fb4b36f18c34fe0d5819abb4: Runner #456, [run 52577451398](https://github.com/karyaberkah2025/Shera/actions/runs/52577451398), GREEN.
- Acceptance covers two distinct reads using one capability, explicit downstream forwarding, no injection without a capability parameter, parent traversal and symlink escape rejection, and entry/non-entry JSON forgery rejection.

### Example/backend compatibility

The source examples demonstrate different capabilities and are not all valid inputs to every backend. `examples/native_exe/verified_algorithm.sx` is the scalar executable example. `examples/interpreter/state_machine.sx` uses a shape-typed parameter and match construct, which are outside the standalone executable ABI. `examples/shared_object/ffi_demo.sx` is a foreign act and is intentionally built through the shared-object FFI path; the `--exe` backend explicitly rejects foreign acts. Therefore, no claim is made that every current example can be built with `--exe`. CI must test each example against the backend it is designed for and must retain negative tests for unsupported backend combinations.

## B3 WASM target — CLOSED for the accepted scope

B3 is CLOSED for the capability set explicitly admitted below. Closure does not imply a general WASM runtime or unrestricted foreign-function interface.

The build-native --target=wasm32 path reuses the scalar C emitter and compiles freestanding wasm32-unknown-unknown modules with pinned CI Clang 18.1.8. Pact failures lower to __builtin_trap(); no WASI runtime or libc is linked. Scalar F3-A1 modules retain the bounded ABI. One foreign operation is admitted: shera_host_add, imported as env.shera_host_call(i32 handle, i32 left, i32 right) -> i32.

The WASM host capability handle is **SINGLE-USE**. The broker consumes it when presented to the host import, including when that call fails (for example, a scalar ABI violation, result overflow, or a later in-module vow failure); replay is denied with reason `invalid_or_consumed_capability_handle`. `mint()` never reissues a handle that has already been consumed, even if the random handle source collides. These are broker-level runtime enforcement properties, **not evidence of linear ownership in Shera's type system**.

This authority is distinct from B1-G2's `FileReadCap`: that capability intentionally remains a project-root-scoped, multi-read authority, as documented for repeated `read_text` calls and explicit forwarding. Do not infer single-use semantics for FileReadCap.

Foreign asks/vows remain in the module. A host result is an assumption, never DSA-PROVEN; post-import vow failure is recorded as UNKNOWN in the runtime ledger. E4 remains **OPEN**; WASM generic binding remains **OPEN**.

Strict exec-wasm opens the artifact once, hashes and verifies the signature against bytes read from that descriptor, then constructs wasmtime.Module from those exact bytes. It does not reopen the pathname for module loading.

Explicit exclusions remain: other foreign symbols, non-empty touch effects, additional imports, aggregate/F3-A2 lowering, mathematical Int without a matching DSA range certificate, WASI, and hand-written C link sources.

**Acceptance evidence:**
- PR #47 (single-use broker enforcement): merged commit [`0cd40c8`](https://github.com/karyaberkah2025/Shera/commit/0cd40c8332d24dc4703c363b082f6c8e161d5b03); PR Runner #673 ([run 52951429007](https://github.com/karyaberkah2025/Shera/actions/runs/52951429007)) and post-merge Runner #674 ([run 52951964727](https://github.com/karyaberkah2025/Shera/actions/runs/52951964727)) completed SUCCESS.
- PR #26 head b2e8717d2beb8b2317271c1bfc98161e5a510412: Runner #491, [run 52682732991](https://github.com/karyaberkah2025/Shera/actions/runs/52682732991), GREEN.
- Merged main commit cf92a600626dd3514e61f34e21be101e4c4df449: Runner #492, [run 52683153606](https://github.com/karyaberkah2025/Shera/actions/runs/52683153606), GREEN.
- Runner #491 and #492 have identical tree ID 31d37cc05f6b2ebc8d9fb10188e0e28c5dcfab53; the pre-merge tree tested is exactly the tree landed on main.
- The suite covers scalar interpreter/Wasmtime parity, guard traps, signed-artifact tamper rejection, capability handle denial/success, host-result vow failure with UNKNOWN assumption ledger, strict weak-bring rejection (exit 8/no output), BREACH/no artifact, and strict exec-wasm through authenticated open-fd bytes.

## Engineering Definition of Done — mandatory for every gate

A gate is complete only when **implementation code, acceptance tests, documentation, gate status/evidence, and version metadata** are updated together in the same commit. The same commit must be validated by its designated Runner acceptance. A gate may not be declared CLOSED from implementation presence, a partial test, or a GREEN result on a different tree. Historical RED runs remain in the record. If a capability is explicitly out of scope, its boundary and exclusion must be documented rather than represented as implemented.

Compiler/package version changes invalidate evidence whose trust binding includes the compiler identity. Such module ledgers and signed build manifests must be regenerated before strict reuse. The language contract version changes only when the canonical language specification changes.

## F3-A2 native parity: current implementation boundary

The F3-A2 lowerer now has a separately versioned native semantics identity. Its admitted parity candidates are `List<Int>` literals, length and indexing when the real DSA Int64 range proof covers every relevant value, plus one top-level exhaustive match over a declared closed shape whose payloads are limited to `Bool` and `IntN` (`Int8/16/32/64`). List indexing keeps an explicit native bounds guard. Shape payload bindings are local to their arm. These candidates passed the F3-A2 differential acceptance on Runner #419, commit `9d3e006eb3ce3c6c0e8c6a74ab2d0d29397d0b32`; implementation code alone is not acceptance evidence.

The following are deliberately excluded from native lowering at this point: (1) loop lowering in both `INVARIANT` and `BOUNDED=N` modes, because the current mathematical-Int-to-Int64 range certificate does not cover loop-carried values and intermediates; a DSA loop proof alone cannot authorize narrowing; (2) `Option<Int>`, `Result<Int,Int>`, and bounded `map`, because their DSA payload model uses mathematical `Int` but the current native ABI has no aggregate-payload range certificate; (3) shape payloads of `Text` or mathematical `Int`, nested patterns, nested/multiple match constructs, and iterator loops. Each is rejected explicitly, not stubbed. Aggregate strict-CLI marshalling is also not claimed until the signed executor can decode and encode those ABI types. F3-A2 is closed by Runner #419 on the exact commit above. F3-EXE subsequently passed its signed executable, differential-output, guard-failure, and tamper checks on Runner #424, commit `e3d4d52d540e12d1b1b5f6741a066f2358abadb0`.

## Normative specification and evidence separation

The canonical language contract is `spec/SHERA-SPEC-v0.1.2.md`. The former v0.1.1 specification is archived at `spec/archive/SHERA-SPEC-v0.1.1.md` as an immutable historical snapshot; it is not an active contract. v0.1.2 is the sole canonical specification for current changes. Application prototypes, including the interpreter-hosted web task manager, are tracked separately in `docs/ENGINEERING-CAPABILITY-LEDGER.md`; they are evidence of a use case, not definitions of Shera's language identity. No OS capability is claimed.


## Current product-quality policy — 28 December 2026

**M2 is an optional AI Capability Benchmark, not a product-quality verdict or release gate.** The official M2 v1 result remains MEASURED / FAIL (Shera 40/50 versus the controlled Dafny-like syntax baseline 48/50); historical raw files, scorer outputs, per-task rows, owner calculation, and provenance remain preserved exactly as recorded below. This policy does not alter that result and does not authorize new model-response collection.

The repository may re-evaluate archived responses as a reproducible diagnostic, but CI and shera bench must not call external model APIs. An M2 result of NOT_RUN, MEASURED/PASS, or MEASURED/FAIL does not change core gate status. M2 describes model performance on a limited task set, not compiler correctness, runtime safety, human usability, speed, memory efficiency, or application readiness.

**OS capability is not implemented.** The long-term target is a bootable operating system whose kernel and system software are written in Shera. The current repository does not yet provide a boot path, kernel, scheduler, memory manager, device drivers, filesystem, or bootable image. The former web-app experiment is not evidence for this goal and is not part of the current project scope.

**Automatic Bug Detection, Explanation, Repair, and Re-verification (ABDR) is specified but not implemented end-to-end.** Existing DSA can find some contract violations and produce counterexamples for its supported fragment; runtime pact guards and mutation-based contract-gap suggestions also exist. The current implementation does not yet provide a complete automatic patch-generation and re-verification pipeline.

**Tier 3 verification policy (v0.1/v0.2):** Tier 3 is the highest-effort fail-closed Z3 verification tier, using a 30,000 ms solver timeout (Tier 2: 5,000 ms). A solver result of `PROVEN` is accepted for the supported DSA fragment; a satisfiable counterexample is `BREACH`; timeout, unsupported input, or an undecided solver result is `UNKNOWN`. Tier 3 build/run/verify must reject `UNKNOWN` with a non-zero exit code; only all-`PROVEN` builds receive the `verified` label. This is bounded solver verification, not a claim of exhaustive mathematical certainty. An independent proof-certificate checker is future research for v1.0+, not a current Tier 3 completion blocker.

---

# HONESTY

## Current reconciliation state — 30 December 2026

**Current accepted main baseline:** commit cf92a600626dd3514e61f34e21be101e4c4df449 is validated by Runner #492 ([run 52683153606](https://github.com/karyaberkah2025/Shera/actions/runs/52683153606), push to main, completed/success). Runner #491 and #492 have identical tree ID 31d37cc05f6b2ebc8d9fb10188e0e28c5dcfab53. Earlier RED runs remain historical evidence and are not erased.

## Reconciliation validation history — 30 December 2026

- Runner #493 (run 52687834698, commit 30ecce4bdf72bfd79f6155b1bb7d287b5aed5ba8) and Runner #494 (run 52687934343, commit ba47b17ac824d06b2722e60bc0db10debfc77e76) were RED for the same fixture defect: the end-to-end test wrote literal backslash-n characters into its entry module. This was a test-fixture defect, not a compiler or WASM gate failure. The fixture was corrected in the final replacement commit; retain both RED runs as historical evidence.

### M2 correction: three different tracks were conflated

The repository previously promoted the 20-response full-act collection to official M2. That was incorrect. It is a four-task, model-writes-the-whole-act diagnostic and does not implement the Qwen-designed 10-task fixed-body, pact-only, mutation-qualified protocol. It cannot be used to close official M2 or G4.

The evidence is now separated explicitly:

1. **Former 20-response full-act diagnostic (superseded and deleted):** five owner-reported model families × four tasks (max, exact_div, increment, clamp). At the time it was evaluated, it measured 20/20 parse, 20/20 type-check, 9/20 complete required contracts, 19/20 DSA PROVEN, and 9/20 fully correct (45%). The owner later directed that the raw 20-answer intake be removed and replaced by Qwen's canonical ten-task fixed-body pack. The raw JSON, evaluator and intake test are deleted; these numbers are historical audit results only.
2. **15-response pact-only diagnostic:** five model families × three tasks (diskon, max2, inc8_safe). The original raw answers, fixed act bodies, evaluator and tests have been restored under `bench/sheraBench/custom_m2/` from historical commit `d85657b063a4d337bf260431cf985d99b0d3f80`. The source strings are preserved verbatim. The original archive has null model versions and timestamps because those were not supplied with that collection; no metadata was fabricated.
3. **Official M2 target:** the previously agreed 10-task, fixed-body, pact-only protocol. Each model must supply only its pact; the harness owns the immutable body and task/domain. Qualification requires a PROVEN result and Contract Mutation Score ≥ 0.8; the trivial `vow true` trap must score 0; the weak `inc8_safe` pact must BREACH at x=127. The 10-task pack's previously agreed task identifiers are now recovered from prior project context: `max2`, `min2`, `absx`, `clamp10`, `inc8_safe`, `diskon`, `fee`, `signx`, `pick100`, and `add8_safe`. The agreed qualification rule is DSA `PROVEN` plus Contract Mutation Score ≥ 0.8; the `max2` `vow true` trap must score 0; weak `inc8_safe` must BREACH at x=127. A prior assistant conversation summary explicitly records that the complete original ten-task JSON artifact was supplied in the 26 December conversation, including signatures, fixed bodies, domains, boundary vectors, strong/weak pact goldens, mutation classes/configuration, tau=0.8, and calibration rules. The literal artifact itself has not been recovered into the current accessible conversation context, Library files, or repository. This is an assistant preservation/retrieval failure; it is not evidence that the owner never supplied the design. The exact body bytes and hashes must be recovered from that original artifact before official scoring. Do not fabricate replacements or claim the source was never provided. Consequently official M2 is **NOT_RUN**, G4 is **INCOMPLETE**, and release remains **BLOCKED**.

The M2 gate implementation was corrected so the 15-response diagnostic cannot be promoted into official M2. The superseded four-task full-act intake, evaluator and intake test have now been removed at the owner's explicit direction. The official ten-task Qwen pack is canonical; the 15-response evaluator remains a separate historical diagnostic.

### Timestamp and model-label provenance

Historical provenance note: the deleted 20-response intake had an owner-attested schedule (Asia/Jakarta, first response 26 December 2026 at 23:00 WIB, then five-minute intervals through 00:35 WIB) and owner-reported model/version labels. These were not provider telemetry or independently authenticated metadata. The raw response file has been deleted under the owner's later instruction. The separate 15-response archive retains its incomplete metadata and null values.

### Qwen architecture audit findings and corrections

- **D-1 — protocol/body-lock drift:** confirmed. The active four-task full-act path lacked fixed body hashes and mutation-qualified scoring. It is now classified as diagnostic, not official M2. The 10-task official protocol still requires exact task definitions and body hashes; these are not fabricated.
- **D-2 — dataset mismatch:** confirmed. The 20 full-act intake was not equivalent to Qwen's official protocol and has now been deleted at the owner's direction. The 15 pact-only responses remain a separate historical diagnostic; Qwen's ten-task fixed-body pact-only specification is the active official task set.
- **D-3 — provenance:** the deleted 20-response archive's model/version labels and schedule were owner-reported/owner-attested, not independently authenticated. The older 15-response set retains null metadata.
- **D-4 — G1 parser controls:** `g1_bond_decl.sx` and malformed `g1_neg_syntax.sx` are present; `tools/accept_v011.sh` checks positive bond parsing/checking, assignment runtime value 10, and parser rejection. Unified acceptance passed in Runner #211, #212, and #213.
- **D-5 — acceptance pack/calibration:** `tools/accept_v011.sh` executes the full suite, Python compilation, positive/negative G1 checks, assignment output, strong-contract mutation threshold, trivial-`vow true` trap, and Int8 overflow counterexample. CI invokes this script in its single job; the script passed in Runner #211, #212, and #213. The official 10-task calibration protocol remains incomplete until its canonical task/body set is restored.
- **D-6 — comparator identity:** no comparator without a verified project identity and reproducible toolchain may enter the comparison set. The unverified “Blood” label has been removed from active README comparator language; no benchmark may use it without a pinned, independently verified identity.
- **D-7 — disclosed implementation debt:** imported symbol/type resolution, visibility/export and complete effect enforcement, Option/Result runtime representation, aggregate/borrowing bond ownership, broad DSA over flow/collections/shape, CVC5 fallback, internal verifier, and independent Tier-3 certificate checking remain incomplete. They are not represented as complete.

### Diagnostic measurements (not official M2)

| Collection | Parse | Type check | Complete contracts | DSA PROVEN | Fully correct |
|---|---:|---:|---:|---:|---:|
| Former 20 full-act responses (raw dataset deleted) | 20/20 | 20/20 | 9/20 | 19/20 | 9/20 (45%) |
| 15 pact-only responses | Evaluated separately by restored historical harness; see its report | — | — | — | Grok 0/3; DeepSeek 1/3; Qwen 0/3; Claude 2/3; Gemini 2/3 |

The owner subsequently instructed deletion of the 20-response raw answers and replacement of the active benchmark set with Qwen's ten-task pack. The table above is retained only as a historical audit of results measured before deletion; no 20-answer raw intake remains active in the repository. The 15-response collection remains distinct and neither diagnostic closes official M2.

### Current gates

| Gate / metric | Current status | Meaning |
|---|---|---|
| G1 | Previous baseline PASS; new negative parser and runtime controls await Runner | Do not claim new controls passed until CI verifies them |
| G2 | Previous baseline PASS | DSA fail-closed acceptance remains fixture-scoped |
| G3 | Previous baseline PASS | M3 and trust diagnostics remain fixture/corpus-scoped |
| M1 | 86.67% on prior golden mutation suite | PASS on that suite only |
| Official M2 | **NOT_RUN** | 10-task fixed-body pact-only protocol is not yet fully restored/implemented/collected |
| Former M2 diagnostic 20 | **HISTORICAL: 9/20 fully correct** | Raw response dataset deleted at owner direction; not active evidence |
| M2 diagnostic 15 | **MEASURED: see custom_m2 evaluator** | Three-task pact-only diagnostic only |
| G4 | **INCOMPLETE** | Official M2 not yet measured |
| Release | **BLOCKED** | Official M2 remains incomplete |

### Current specification limits

Runner #166's full unit suite ran 207 tests. The v0.1.1 parser/checker/interpreter cover closed `shape` variant construction, nullary and payload constructors, exhaustive and nested pattern matching, immutable arm bindings, and write-back of outer assignments from match/iteration scopes. Runtime act boundaries validate primitive, list, form, bond, and shape parameter/return values; malformed host-provided JSON values fail with runtime guards. `Option<T>` and `Result<T,E>` have type-arity recognition but no runtime representation and fail closed. The checker rejects unresolved type names, malformed built-in generic arities, form-literal duplicate/missing fields, bond hiding inside aggregates or discarded expressions, and ambiguous variant namespace collisions. `tests/interp` is included in CI discovery; Runner #145 ran 209 unit tests, and `examples/shape_match.sx` is parsed, checked, and executed in CI. DSA does not model tagged shape values and returns `UNKNOWN` for proof obligations that depend on them.

The v0.1.1 grammar still has no visibility/export declaration, so public/private act status and export-based `touch` enforcement are not implementable as written. `bring` paths parse, but module loading and imported symbol/type resolution are not implemented. The implemented solver is Z3 4.x via C API; CVC5 fallback, the internal verifier, and Tier-3 independent proof-certificate checking are not implemented. DSA remains limited to Bool/Int/IntN direct-return expressions; flow, collections, forms, shapes, inter-realm obligations and full effect checking return `UNKNOWN`. The `bond` checker fails closed for nested aggregate/generic values and discarded bond-bearing expressions; borrowing and complete runtime foreign-resource execution remain outside that subset.

### Recent engineering audit trail — 28 December 2026

The failures below are retained as engineering evidence rather than erased by later green runs.

| Runner | Result | Finding and correction |
|---|---|---|
| #130–#133 | RED, RED, RED, then GREEN | Initial pattern tests used reserved words in realm identifiers; interpreter tests were not discovered because `tests/interp/__init__.py` was missing; one diagnostic assertion also disagreed with the checker message. Test realms, discovery package, and assertion were corrected. #133 passed with 179 tests. |
| #137–#138 | RED, then GREEN | A duplicate `def check_act` line introduced during checker-helper insertion caused one import-time indentation error and 45 cascading test errors. The duplicate was removed; #138 passed with 192 tests. |
| #139–#140 | RED, then GREEN | A duplicate `def _type_carries_bond` line caused another import-time indentation error and cascading failures. The duplicate was removed; #140 passed with 196 tests. |
| #142–#143 | RED, then GREEN | The new bond-bearing match-arm analysis block had incorrect indentation. It was corrected; #143 passed with 203 tests. |
| #144 | GREEN | M5 inventory was expanded to include all four G2 DSA source fixtures. Report: 35 source files, 22 expected trust events, 22 ledger entries, zero skipped files, zero mismatches. |
| #145 | GREEN | Runtime argument/return type guards were added. Full suite: 209 tests; all CI steps succeeded. |
| #150 | GREEN | README/spec alignment and M2 timestamp archive corrections remained compatible with CI; 209 tests passed. |
| #159 | GREEN | The latest 20 grammar-informed owner responses were scored; raw archive contains 20 task files. Stage results: 20 parse, 20 typecheck, 9 complete contracts, 19 DSA PROVEN, 9 fully correct. |
| #160–#161 | RED, RED | First attempt to replace the old M2 intake and separate G4 measurement from comparator outcome had incomplete evaluator/test wiring. The failures were not accepted as valid implementation. |
| #162 | GREEN | Intermediate M2 evaluator metadata repair passed; 211 tests. It did not yet include the final G4/status correction. |
| #164 | RED | Two unit-test errors because the active owner evaluator still imported the paired zero-shot module after that superseded module was deleted. The stale import was removed. |
| #165 | RED | Four unit-test errors because the active evaluator still called the deleted module's row-normalizer helper. The helper was reimplemented locally so the active evaluator no longer depends on the old evaluator. |
| #166 | GREEN | Final M2/G4 correction passed. Full unit suite: 207 tests; all dedicated acceptance and release-readiness steps succeeded. Report: M2 MEASURED 9/20 (45%), G4 PASS, same-task-set Dafny-like comparison PENDING_BASELINE, overall release BLOCKED. M1 86.67%, M3 1%/3% fixture rework, M4 4/4, M5 35 files and 22/22 trust events. |

These corrections were implemented directly on `main`. The latest green run does not erase the failed attempts; it records that their diagnosed causes were corrected and re-tested.


The dated records below are retained as engineering history. Where a historical snapshot conflicts with this current section, the current section and its cited Runner artifact are authoritative for the current state.


## Status pemilik visi (Bab 27; dipertahankan apa adanya)

| Klaim | Status |
|---|---|
| Parser subset Shera berfungsi | **TERBUKTI** (sandbox) |
| DSA menangkap bug tersembunyi + counter-example | **TERBUKTI** (sandbox) |
| Essence hash tahan rename & komutatif | **TERBUKTI** (sandbox) |
| Essence hash ≠ ekuivalensi semantik | **TERBUKTI (batas)** |
| Proof cache inkremental 3% kerja ulang | **TERBUKTI** (skala mainan) |
| Contract mutation score + loop penguatan | **TERBUKTI** (skala mainan) |
| Trust ledger gate PASS/FAIL | **TERBUKTI** (sandbox) |
| Shera lebih ringkas dari bahasa lain | **TERBANTAH** (30 vs 27 token) |
| Shera lebih cepat/aman dari Rust | **BELUM ADA BUKTI**; comparative track not yet run |
| Shera ramah AI (LLM sukses lebih tinggi) | **HIPOTESIS**, uji M2 |
| Backend secepat C | **BELUM**, v0.1 interpreter |

## Historical snapshot — status implementasi repo ini (26 Desember 2026; superseded by current state above)

| Area | Status implementasi | Bukti lokal / batas |
|---|---|---|
| Lexer + parser | **IMPLEMENTED v0.1.1** | EBNF Bab 6, bond declaration, assignment, bounds operators, flow block disambiguation; GitHub Actions #25 lulus. |
| Type checker | **IMPLEMENTED v0.1.1 SUBSET** | Primitive, list, form, bond field typing, assignment compatibility, mutable hold, immutable params/seals, linear bond transfer/leak/use-after-move checks; GitHub Actions #25 lulus. Shape/effect coverage remains incomplete. |
| DSA | **IMPLEMENTED v0.1.1 SUBSET** | Native Z3 C API for Int and signed Int8/16/32/64; direct-return expression fragment only. Type checker is mandatory before DSA; unsupported bodies, invalid types, proof bounds and Tier 3 certificates return `UNKNOWN`. Division/modulo require nonzero-divisor proof. Foreign implementations are never `PROVEN` from declaration bodies. No CVC5 fallback or independent certificate checker. |
| Tier lowering | **DESAIN / IMPLEMENTASI AWAL** | Metadata tier, guard manifest dan label artefak; belum ada biner native atau proof-carrying binary. |
| Interpreter | **IMPLEMENTED SUBSET** | Tree walker, pact runtime guards, IntN wrapping, list/form, assignment persistence and loop-local scope; not all flow/shape/effect and host IO/Net forms execute. |
| Essence hash | **TERBUKTI, batas struktural** | SHA3-256; alpha-renaming dan operator komutatif yang ditentukan. Seal value masuk ke hash. Bukan ekuivalensi semantik. |
| Proof cache | **TERBUKTI PADA FIXTURE** | Kunci essence/tier/solver/spec/options + `dsa_semantics`; invalid source tidak boleh memakai cache, foreign verdicts bypass cache. M3 tetap workload fixture terkontrol. |
| Mutation | **TERBUKTI PADA GOLDEN SUITE** | Single-point operator/constant/branch mutation; skor non-mutatable act tidak diperlakukan sebagai skor 100%. Klasifikasi ekuivalensi terbatas pada fragmen DSA. |
| Trust ledger | **TERBUKTI PADA KORPUS TERPARSING** | `assumed`, `foreign`, `budget`, `weak_pact`, `unknown`, `unverified` dan production policy diuji; bukan bukti formal bahwa semua sumber eksternal mungkin ter-cover. |
| SGR | **DESAIN / IMPLEMENTASI AWAL** | JSON turunan untuk act, tanpa LSP dan tanpa round-trip AI tervalidasi. |
| Bond | **IMPLEMENTED CHECKER SUBSET v0.1.1** | Linear checker rejects unconsumed bonds, duplicate transfer, use-after-move, aliases/copies, and incomplete boolean match paths. Transfer to foreign acts is an explicit ownership boundary. Runtime foreign execution and borrowing remain outside this subset. |
| Assignment / mutable local | **IMPLEMENTED v0.1.1** | `assign_stmt` parsed; checker allows assignment only to `hold` locals with type compatibility; interpreter updates existing bindings and preserves outer loop-local state. |

## Historical benchmark snapshot — hasil `shera bench` (26 Desember 2026; superseded by Runner #126)

| Metrik | Hasil aktual | Interpretasi |
|---|---:|---|
| M1 | 16 `KILLED`, 3 `SURVIVED_SPEC_GAP`; skor 84,21% | **PASS** pada golden mutation suite yang tercantum di harness. |
| M2 | NOT RUN; 4 tugas, tidak ada submission LLM independen | **BELUM DIUKUR**. Tidak ada angka keberhasilan LLM atau klaim melampaui baseline. |
| M3 | 2/200 act berubah: 198 cache-hit, 2 verifier call (1% kerja ulang). Fixture 6/200: 194 cache-hit, 6 verifier call (3%). | **PASS** pada benchmark source-edit 200 act terkontrol; belum mewakili workload repositori produksi. |
| M4 | 4/4 bug tertanam tertangkap | **PASS** pada empat fixture representatif (`max_bug`, `inc_overflow`, `safe_div`, `div_zero_unchecked`), bukan klaim atas semua kelas bug. |
| M5 | 26 file `.sx` berhasil diparse; 9 event trust diharapkan dan 9 tercatat; 0 mismatch | **PASS** pada korpus yang dipindai. `bond_leak.sx` sengaja tidak dapat diparse karena konflik grammar dan dicatat sebagai pengecualian. |

**Validasi lokal 26 Desember 2026:** 44/44 unit test lulus; `compileall` lulus; sembilan subcommand CLI terdaftar; enam contoh di `examples/` lulus parse/check; tiga proof fixture positif menghasilkan `PROVEN`; empat fixture negatif menghasilkan `BREACH` (exit 4); Tier 3 yang belum memiliki certificate tetap `UNKNOWN` (exit 5); interpreter, SGR JSON, mutation, build Tier 1, production audit (FAIL yang diharapkan, exit 8), dan `shera bench` berhasil dieksekusi. Hasil tersebut adalah bukti lokal, bukan hasil GitHub Actions.

**Status keseluruhan gate: BLOCKED pada G4/M2.** G1 acceptance kini diuji terhadap kontrak v0.1.1 melalui fixture bond transfer, bond leak, assignment, dan bounds. M2 belum dijalankan karena tidak ada submission LLM independen dan baseline Dafny-like. M1/M3/M4/M5 tetap dibatasi pada fixture/harness yang dijelaskan. `shera bench` tidak mengarang hasilnya. Exit code CLI `bench` tetap 0 sesuai tabel Bab 20; pipeline CI secara terpisah menahan gate sampai `gate_status` menjadi `PASS`.

Tidak ada angka kinerja atau klaim keunggulan umum yang dipublikasikan di README. `UNKNOWN` tetap berbeda dari `PROVEN`.

## Bukti GitHub Actions — 26 Desember 2026

- **Source bootstrap:** commit `b271633b5c33ca8a378c5da377c9efeeece4f610` pada `main` memuat 108 file perubahan (3.366 insertions, 65 deletions). Run #3 `51921619046` memverifikasi 25/25 chunk dan mengekstrak 114 entri arsip.
- **Validasi Runner:** instalasi Z3/Shera, unit tests, kompilasi Python, parse/check seluruh contoh, positive/negative DSA golden cases, interpreter, SGR JSON, mutation, build Tier 1, dan audit policy berjalan sukses. Langkah release-gate berikutnya memeriksa metrik aktual lalu menghentikan job dengan status gagal yang disengaja karena G1 masih `BLOCKED` dan G4 `INCOMPLETE`. Ini bukan klaim bahwa gate rilis lulus.
- **Benchmark Runner:** M1/M3/M4/M5 berstatus PASS hanya pada fixture yang dijelaskan di atas; M2 tetap `NOT_RUN`. Kesimpulan benchmark `BLOCKED` sesuai kontrak.
- **Bootstrap satu-kali:** run #4 `51921785500` sempat terpicu lagi ketika workflow bootstrap masih terpasang setelah arsip sumber sudah diekstrak dan dihapus. Run tersebut gagal karena manifest bootstrap sudah tidak ada; workflow satu-kali kemudian dihapus pada commit `0106e5d24dd5fedb00a2638af09c34742427bc3b`. Workflow permanen `.github/workflows/ci.yml` menggantikannya dan hanya berjalan pada `main`.

Kesimpulan yang boleh diambil: source tree kini terpasang dan pemeriksaan implementasi yang dijalankan Runner lulus; **release Shera v0.1 tetap BLOCKED**, bukan GREEN, sampai konflik grammar Bab 6 diselesaikan melalui revisi spesifikasi eksplisit dan bukti G4 tersedia.


## Audit hardening — 26 Desember 2026

- Interpreter kini menerapkan wrapping two's-complement pada setiap operasi aritmetika Int8/16/32/64, termasuk hasil antara dan unary minus. Sebelumnya wrapping hanya dijamin pada beberapa titik penyimpanan/pengembalian.
- DSA kini memakai Z3_mk_bvneg untuk unary minus pada bit-vector. Binding sebelumnya memanggil operasi sort Int terhadap BitVec, yang menghasilkan Z3 sort mismatch pada kasus unary minus Int8.
- Expression arm pada statement flow match kini dievaluasi dalam scope arm dan tidak menghentikan eksekusi act secara tidak sengaja.

Bukti lokal sesudah perbaikan: 44/44 unit tests lulus; compileall bersih. Perbaikan ini menunggu validasi Runner pada commit setelah perubahan ini. Gate rilis tetap BLOCKED oleh konflik grammar G1 dan bukti G4 yang belum tersedia.

## Runner validation after IntN hardening — 26 Desember 2026

- Commit: `df4a06f55d90e351c1d9ca9aa8979b2adfae2e45` pada `main`.
- GitHub Actions run #7 (`51922670635`) mengeksekusi **44 tests**; seluruh test lulus dalam 1.415 detik. `compileall`, parse/check semua contoh, positive/negative DSA golden cases, interpreter/SGR/mutation/ledger/build, dan benchmark harness juga selesai sukses.
- Regression coverage baru yang lulus Runner: Int8 unary negation pada solver bit-vector, wrapping Int8 di ekspresi antara, wrapping unary negation Int8, serta kelanjutan act setelah expression arm pada match.
- Langkah `Enforce truthful release gate` tetap gagal secara disengaja dan benar: G1 `BLOCKED`, G4 `INCOMPLETE`, M2 `NOT_RUN`, keseluruhan `gate_status=BLOCKED`. Run ini bukan release PASS.


## Revisi kontrak SHERA v0.1.1 — 26 Desember 2026

- Kontrak v0.1.1 diterbitkan di `spec/SHERA-SPEC-v0.1.1.md`; dokumen v0.1.0 dipertahankan sebagai sejarah dan tidak ditimpa.
- G1 grammar-level authorization: bond declaration, assignment statement, comparison operators for bounds, and flow-statement brace disambiguation are now specified.
- **Implementation status remains INCOMPLETE.** Parser, checker, interpreter, DSA/bounds handling, acceptance fixtures, SheraBench expansion, CLI acceptance orchestration, and CI integration still require code changes and local verification. This spec revision alone does not clear G1/G4 and does not change M2 from NOT_RUN.


## Bukti G1 Bond Linear Ownership — 26 Desember 2026

- Branch `feat/v0.1.1-g1-runtime`, commit `cb8ac03ea1246fba2f3e1983752859bb88fd7c20` (sebelum acceptance gate update): GitHub Actions #25 SUCCESS, 56 unit tests passed, parse/check examples, DSA golden cases, interpreter, SGR, mutation, build, audit, and benchmark steps passed.
- CI #23 dan #24 RED selama pengembangan ownership checker; keduanya menghasilkan dua kegagalan yang ditelusuri ke pemodelan act penerima dan diperbaiki dengan explicit foreign ownership boundary.
- CI #25 PASS tidak berarti release ready: M2/G4 masih incomplete. G1 acceptance gate sudah lulus pada Runner #29 dengan fixture v0.1.1; G4/M2 tetap incomplete.


## Bukti G1 Acceptance — GitHub Actions #29

- Commit: `aa50227f207c1583376ce6d1ec61d6bd390f1053` pada `feat/v0.1.1-g1-runtime`.
- Run #29: `51959849199` — **SUCCESS**. 56 unit tests lulus; Python compileall, parse/check examples, DSA positive/negative golden cases, interpreter, SGR, mutation, build, audit, benchmark, dan report checks lulus.
- G1 acceptance: **PASS** berdasarkan pemeriksaan executable `bond_transfer.sx`, `bond_leak.sx` (harus ditolak checker), `g1_assignment.sx`, dan `g1_steps_bound.sx` terhadap kontrak v0.1.1.
- G4/M2: **INCOMPLETE / NOT_RUN** karena belum ada submission LLM independen dan baseline Dafny-like. Overall release status tetap **BLOCKED**; CI SUCCESS bukan release approval.
- Pull request #1 tetap terbuka, belum di-merge. `main` tidak diubah oleh pekerjaan branch ini.


## Bukti G2 DSA Semantic Integrity — 26 Desember 2026

- Branch: `feat/v0.1.1-g2-dsa-integrity`; tested commit: `41a5c13c91b614e6d4d2571a742253e313ffa9fa`.
- GitHub Actions #36 / run `51961292132`: **SUCCESS**. Unit suite: **63 tests passed**; compileall, examples parse/check, positive/negative DSA golden cases, interpreter/SGR/mutation/ledger/build, benchmark, and release-readiness assertions all passed.
- G2 acceptance: **PASS**. Exact verdict fixtures cover `PROVEN` (`max_ok`), `BREACH` (`max_bug`), and `UNKNOWN` (unsupported fragment, ill-typed pact, foreign implementation, parameter/seal collision, duplicate seal). M4 planted-bug corpus: **4/4 caught (100%)**.
- Fail-closed changes: type-check before DSA; type-check before proof-cache lookup; invalid programs cannot reuse cached `PROVEN`; foreign acts return `UNKNOWN` and bypass cached verdicts; cache key includes `dsa_semantics=g2-integrity-1`.
- Namespace fixes: parameters cannot shadow seals; duplicate seal declarations are rejected; SMT identifier resolution prefers a parameter binding over a same-named constant (and the checker rejects that collision).
- Runner #32–#35 exposed integration defects in fixture placement, reserved realm identifiers, and the proof-cache test sentinel / acceptance fixture path. Those were corrected before #36. No failed run is represented as a pass.
- G1 remains PASS. G4/M2 remains INCOMPLETE because independent LLM submissions and a comparable Dafny-like baseline have not been collected. Overall release remains BLOCKED.


## G3 — Incremental Verification & Trust Integrity (implementasi branch)

- `program_context_hash` menghitung SHA3-256 atas konteks semantik program: realm, daftar `bring`, deklarasi, seal, serta seluruh act yang dinormalisasi secara alpha. Source-location dan nama deklarasi act/parameter/local tidak mengubah fingerprint jika semantik act tetap sama.
- Proof-cache key mengikat fingerprint konteks act bersama essence act, tier, versi solver, spec, dan semantik G2. Perubahan realm atau deklarasi program membatalkan reuse verdict sebelumnya; strategi ini sengaja konservatif dan dapat menginvalidasi act yang sebenarnya tidak terpengaruh.
- Fingerprint mencakup referensi `bring`, tetapi parser/CLI saat ini belum memuat dan mengikat isi file dependency eksternal. Tidak ada klaim bahwa perubahan isi modul eksternal sudah terdeteksi.
- Ledger schema v2 menyimpan SHA3-256 checksum atas project, spec version, dan entries. Production/development audit menolak ledger lama tanpa metadata, checksum mismatch, serta struktur root/entries yang malformed.
- **Batas trust:** checksum bukan tanda tangan digital atau autentikasi. Pihak yang dapat mengubah ledger sekaligus menghitung ulang checksum masih dapat memalsukan ledger. Authenticity memerlukan trust anchor/signature atau MAC yang dikelola terpisah; fitur itu belum diimplementasikan.
- Regression tests G3 ditambahkan untuk perubahan realm/seal/import, stabilitas terhadap source-location, cache key lintas realm, ledger tampering, legacy ledger, dan malformed ledger.
- Status acceptance G3 menunggu hasil GitHub Actions pada branch ini. G1/G2 PASS tidak berubah menjadi klaim release-ready; G4/M2 tetap INCOMPLETE dan release tetap BLOCKED.


### Bukti Runner G3 — GitHub Actions #52

- Tested head: `c541ef12ff3b2430e6cb70eff7bf09462fd405ea`; run `51962647660` — **SUCCESS**.
- Full unit suite: **75 tests passed**. Dedicated G3 acceptance suite: **12 tests passed**. Python compileall, examples parse/check, positive/negative DSA, interpreter/SGR/mutation/ledger/build, benchmark, truthful release-readiness checks, and artifact upload all succeeded.
- M3 incremental cache evidence: baseline 200/200 verifier calls; 2 changed acts caused 198 cache hits and 2 re-verifications (**1% rework**); 6 changed acts caused 194 cache hits and 6 re-verifications (**3% rework**). Both are below the 5% fixture target; M3 gate **PASS**.
- Runner #39 was RED on a legacy alpha-renaming cache expectation. Runner #44 passed unit/G3 tests but was RED because whole-program fingerprinting forced 100% re-verification. The implementation was narrowed to per-act context; Runner #52 confirms M3 returned to 1%/3% rework while retaining realm isolation.
- G3 acceptance: **PASS** on this tested head. G4/M2 remains **INCOMPLETE**; overall release remains **BLOCKED**. CI success is not release approval.


## G4 — Independent Verification & Comparative Evidence (engineering implementation)

- G4 work is scoped to M2/SheraBench evidence integrity. The scorer now requires at least three distinct provider/model/version submissions, each carrying a prompt SHA-256, collection timestamp, raw-response evidence URI, exact task-set digest, and source answers for every task.
- The comparator is no longer an arbitrary `baseline_rate` scalar. It must include system/version, method, evaluator, evaluation timestamp, task-level correct/total counts, evidence URI, protocol version, and the same task-set digest.
- The scorer rejects missing/duplicate/extra task answers, duplicate model identities, task-set drift, incomplete task-level baseline coverage, invalid prompt digests/timestamps, and missing/non-HTTP evidence references. The aggregate model correctness rate must strictly exceed the measured baseline rate for M2 PASS.
- Provenance fields and evidence URLs are declared metadata, not cryptographic authentication. Human review must inspect the archived raw responses and baseline execution; this implementation does not verify provider identity or independently fetch/attest external evidence.
- Protocol and collection instructions are in `bench/sheraBench/README.md`; regression coverage is in `tests/test_sherabench_g4.py`; CI runs a dedicated G4 evidence-protocol acceptance step.
- **No independent model submissions or comparator results were collected or fabricated during this implementation.** There is no `submissions.json` evidence bundle in the repository. M2 remains `NOT_RUN`; G4 remains `INCOMPLETE`; release remains `BLOCKED`.
- The four-task corpus is small and measures only the declared task rubric. Even a future PASS would not establish general superiority, broad LLM usability, or performance against all verified-programming languages.


### Runner evidence — G4 protocol implementation

- GitHub Actions #58 (51963676345) on tested head 0d901b67a49316a84e1d6a369851ead8ff68b55b: **SUCCESS**.
- Full unit suite: **86 tests passed**. Dedicated G4 evidence-protocol suite: **11 tests passed**. G3 acceptance, compileall, examples parse/check, DSA positive/negative cases, interpreter/SGR/mutation/ledger/build, benchmark harness, truthful release-readiness assertions, and benchmark artifact upload all succeeded.
- Existing SheraBench single-submission API compatibility is preserved. The M2 aggregate path exclusively uses the strict evidence-bundle validator.
- Benchmark report still correctly records M2 NOT_RUN, G4 INCOMPLETE, and release BLOCKED; this Runner proves the evidence protocol implementation, not the empirical comparison.
- M3 remained at 1% rework for 2/200 changed acts and 3% for 6/200 changed acts on the controlled fixture.


## Reconciliation work after Qwen's architecture audit — 28 December 2026

This section records the corrective work and its actual validation boundary. It does not overwrite earlier runner history.

### Confirmed implementation mistakes

1. The four-task full-act owner diagnostic was previously described too close to the official M2 track. It is not the Qwen-designed official protocol. The 15-response three-task pact-only collection is also distinct. Official M2 remains the 10-task fixed-body pact-only protocol with mutation qualification and calibration.
2. The initial fixed-body hash test did not actually raise when the body changed. Runner #196 exposed this. The evaluator was changed so body integrity is checked before parsing/scoring, and the regression test now exercises the exception path.
3. The first G1 malformed parser fixture was placed under `tests/golden/`, which M5 intentionally inventories as valid Shera source. Runner #198 correctly failed M5 because it found the intentionally malformed file among valid source files. The fixture has now been moved to `tests/parser/fixtures/g1_neg_syntax.sx`; parser tests, G1 acceptance and the shell acceptance pack reference that dedicated negative-fixture location. It is no longer part of the M5 source corpus.
4. The acceptance and calibration script was introduced before every CLI assumption had been independently validated. Runner #198 shows the script step passed, but that does not make the overall workflow pass: the release-readiness assertion failed on M5. This distinction is retained.
5. README contained an unverified "Blood" comparator candidate. It has been removed from the runnable candidate list; the README now requires verified project identity and reproducible toolchains.

### Corrective changes made directly on main

- Added G1 positive bond declaration fixture and a dedicated malformed parser fixture outside the M5 source inventory.
- G1 acceptance checks the bond declaration, assignment runtime output 10, and rejection of malformed syntax.
- Added `tools/accept_v011.sh` and wired it into the single CI job. It runs unit tests, compile checks, G1 positive/negative controls, mutation calibration, the `vow true` zero-score trap, and the Int8 overflow negative case.
- Restored/retained the 15-response pact-only diagnostic separately from the 20-response full-act diagnostic. Its evaluator now reports mutation score and a separate qualification field; raw model answers are not rewritten.
- Added fixed-body hashes for the three pact-only diagnostic tasks and a regression test for body tampering. These hashes protect that diagnostic task body; they do **not** constitute the missing official 10-task M2 body set.
- Corrected the 20-response intake note: the owner-attested schedule is 26 December 2026 23:00 WIB, then five-minute increments through 27 December 2026 00:35 WIB. These are explicitly reconstructed from the owner's confirmation, not provider telemetry. Model/version labels remain owner-reported and unauthenticated.
- Model-version provenance is now validated and propagated into evaluation reports. This is descriptive provenance, not model authentication.

### Runner evidence and remaining validation

- Runner #196 failed on the fixed-body tamper regression: the exception was swallowed as a model parse result. This was an implementation bug and was corrected.
- Runner #198 completed with **FAIL**. Its unified acceptance-pack step passed, but M5 failed because `tests/golden/g1_neg_syntax.sx` was counted as an unparseable source. The release-readiness step therefore failed. This was an integration error introduced by the assistant.
- The fixture was moved to `tests/parser/fixtures/g1_neg_syntax.sx`; parser regression, G1 gate, and shell acceptance references were updated. The malformed fixture is now outside M5's valid-source roots.
- Runner #205 completed **SUCCESS** on the fixture relocation: unified acceptance passed; 214 unit tests passed; M1 mutation score was 86.67% (13 killed, 2 survived spec gaps); M5 inventoried 37 source files, skipped 0, and reconciled 26/26 trust events with no mismatches. Release correctly remained BLOCKED because official M2 is NOT_RUN.
- Runner #210 completed **SUCCESS** after the Shera identity/spec/README corrections. It repeated the 214-test acceptance, mutation calibration (86.67%, `vow true` trap 0.0), M5 37/37 with zero skipped and 26/26 trust events. The report still correctly says official 10-task M2 NOT_RUN, G4 INCOMPLETE, release BLOCKED.
- Official M2 remains NOT_RUN; G4 remains INCOMPLETE; release remains BLOCKED. Neither the 20-response full-act diagnostic nor the 15-response pact-only diagnostic is promoted into official M2.
- The complete canonical 10-task fixed-body protocol and its exact body hashes must be recovered from the original Qwen/owner specification or historical project records. Do not invent substitute tasks or infer that the three-task diagnostic is the official 10-task suite.


### Explicit accountability for Runner #176–#202

The RED outcomes in Runner #176 through #202 belong to the assistant-authored engineering/workflow changes and their integration failures. They are not failures caused by Qwen's design or audit. Qwen's audit identified requirements and deviations; responsibility for the failing implementations, regressions, and rework remains with the assistant. Later successful runs validate only the corrected state covered by those runs; they do not erase the RED history. Runner #205, #210, and #211 provide later acceptance evidence, but official ten-task M2 remains NOT_RUN until the original Qwen task pack is restored and scored.

The run-log review groups the repeated failures by root cause rather than treating every commit title as a separate defect:

| Runner range | Assistant-owned failure | Corrective disposition |
|---|---|---|
| #176–#193 | The intentionally malformed parser-negative fixture was placed under `tests/golden/`, while the all-valid checker fixture sweep treated that directory as parseable input. Repeated commits added acceptance logic and M2 work without first isolating that fixture, so the same parser error kept failing CI. | Fixture was moved to `tests/parser/fixtures/`; parser-negative test and acceptance-script references were updated. |
| #192–#195 | The fixed-body tampering regression was initially ineffective: the evaluator did not raise the expected protocol-integrity error when a task body was changed. | Hash validation was moved ahead of parsing/scoring; the regression now checks fail-closed behavior. |
| #196–#199 | The malformed parser fixture still entered the M5 valid-source inventory, causing the release-readiness step to fail on M5 even when the main acceptance step advanced. | The fixture was moved out of the M5 source roots. |
| #200–#202 | The fixture relocation left stale references to the old `tests/golden/g1_neg_syntax.sx` path, producing `FileNotFoundError` in the parser regression. | Test and CLI/acceptance references were corrected; Runner #205 passed the integrated fix. |

This is a record of assistant integration mistakes and repeated incomplete fixes. Qwen did not cause these RED runs. The later GREEN runs are evidence of the corrected tree only, not retroactive validation of the failed commits.


## Official Qwen M2 pack restoration — 28 December 2026

The owner has now re-supplied the complete original artifact verbatim from `SHERA-AGENT-PACK-v0.1.1.md` §4 in this conversation. The earlier assistant statement that the literal artifact could not be recovered was superseded by this direct source. The previous absence of the artifact from the repository and the assistant's failure to preserve it were assistant-owned errors; they are not Qwen errors.

- Canonical official task pack restored at `bench/sheraBench/tasks.json`: ten tasks `max2`, `min2`, `absx`, `clamp10`, `inc8_safe`, `diskon`, `fee`, `signx`, `pick100`, `add8_safe`.
- The original task JSON retains `suite_version=0.1`, `tau=0.8`, the five specified mutant classes, bounded equivalence labeling, all exact fixed bodies/domains/golden weak+strong pacts, the Int8 trap note, and the `max2 vow true` trap. No body hashes or precomputed prompt hashes were inserted into the source artifact.
- Derived-only manifest: `bench/sheraBench/official_m2/manifest.json`. It documents canonical task-set SHA-256 `d1f8ab9f334708af8a6283699bd4a7b069a756dbcd535461a0c1eeaf39f66f17`, per-body SHA3-256 values, and the provenance that these are harness-derived.
- The former four-task full-act diagnostic task file was preserved separately as `bench/sheraBench/tasks-v1-diagnostic.json`; the legacy `score.py` and its v2 regression test now read that separate diagnostic file. The existing v2 diagnostic continues to use its own `tasks-v2.json`. At the time of the Qwen pack restoration, the 20-response and 15-response raw collections had not been overwritten. The owner later explicitly directed deletion of the 20-response raw intake; that later instruction supersedes this earlier state. The 15-response historical diagnostic remains separate.
- Added `tests/test_official_m2_pack.py` and wired it into `tools/accept_v011.sh`. These tests check the exact ten-task inventory, canonical task hash, all fixed-body hashes, domain sentinels, explicit trap, and the DSA Int8 ask-skip behavior: strong `inc8_safe` proves under `ask x < 127`; weak `inc8_safe` breaches with counterexample `x=127`.

**Important incomplete work:** this restoration and its acceptance tests do not yet constitute a completed official M2 scorer or official model evidence. The current DSA encoder supports a direct-return expression fragment and does not model the flow bodies used by most official tasks; those tasks must fail closed as UNKNOWN until the verifier/evaluator supports their semantics. The five official mutation classes must also be implemented and tested against the bounded task domains, including ask-skip handling, before golden calibration can be claimed. No owner/model pact-only submissions against this canonical ten-task pack are currently archived. Official M2 therefore remains **NOT_RUN**, G4 remains **INCOMPLETE**, and release remains **BLOCKED**. Do not claim all ten golden strong scores, the max2 trap score, or task qualification have been independently reproduced by the repository harness until the official scorer actually runs them.

The four-task diagnostic being placed in `tasks.json` and then treated as if it were the intended benchmark was an assistant implementation/process error. The 20-response diagnostic (five models × four prompts) was also wrongly allowed to dominate the official M2 workflow. Qwen's ten-task specification was the source of truth; GPT's deviation and resulting confusion are GPT's responsibility.


## Superseding accountability record — Runner #217–#227 (28 December 2026)

This section supersedes stale statements above that say the ten-task Qwen artifact is not recovered or that the reconciliation commits have not yet been validated. The owner re-supplied the original artifact in this conversation; it is restored in `bench/sheraBench/tasks.json`. Its verified canonical SHA-256 is `47af4759f472949b1b96862d855a09b0946f824f869491ef07ad48f8b3d1c513`. The earlier manifest value `d1f8ab9f334708af8a6283699bd4a7b069a756dbcd535461a0c1eeaf39f66f17` was wrong and was corrected.

### Exact Runner evidence

| Runner | GitHub run ID | Result | Observed failure / evidence |
|---|---:|---|---|
| #217 | 52273939500 | RED | 214-test suite: 14 errors, `TypeError: string indices must be integers, not 'str'`. Legacy SheraBench/G4 tests were still interpreting the newly restored ten-task `tasks.json` as their old diagnostic schema. |
| #218 | 52273970351 | RED | Same 14 schema-compatibility errors; the initial separation had not yet reached every consumer. |
| #219 | 52274011796 | RED | Same 14 errors remained. The first preservation change was incomplete; merely copying the old task file did not fix all legacy test/scorer references. |
| #220 | 52274046873 | RED | 219 tests: 14 compatibility errors plus a manifest digest mismatch. The task-pack split was still incomplete and the derived hash was incorrect. |
| #221 | 52274061829 | RED | 219 tests: one remaining legacy v2 test raised the same TypeError, and the manifest digest still mismatched. |
| #222 | 52274067008 | RED | 219 tests: remaining failure was the incorrect canonical task-set digest. |
| #223 | 52274086751 | RED | Same canonical digest mismatch remained. |
| #224 | 52274113604 | RED | Same canonical digest mismatch remained. |
| #225 | 52274128850 | RED | Two failures: canonical digest mismatch and the diagnostic-status regression requiring the exact phrase `20-response full-act collection`. |
| #226 | 52274194458 | RED | One failure remained: diagnostic-status wording did not satisfy the regression assertion. |
| #227 | 52274283191 | GREEN | Commit `bd6d3660ab8bd54133c801eae6147a5a56d7b0b9`. The single `validate` job completed SUCCESS. Full unit suite: 219 tests passed; official pack acceptance: 5 tests passed; G3: 12; G4: 11; M2 v2 adversarial bundle: 20; reproducible collection: 4; authentic importer: 14; grammar-informed prompt/reference: 2; owner intake: 7; 20-response scoring: 10; 15-response diagnostic: 10. Unified acceptance printed `ACCEPTANCE: PASS`. All 26 workflow steps completed successfully.

### Root-cause ownership and disposition

1. **Assistant-owned integration failure — task schema migration (#217–#221).** I restored the canonical Qwen ten-task file before tracing every existing consumer of the old four-task diagnostic schema. That caused 14 repeated TypeErrors, then one residual TypeError. The old diagnostic was separated into `tasks-v1-diagnostic.json`; the legacy scorer and v2 regression test were redirected to their own task file. These were my integration omissions, not Qwen errors.
2. **Assistant-owned manifest error (#220–#225).** I wrote an incorrect derived canonical digest. CI recomputation exposed the discrepancy; I corrected the manifest to `47af4759...`. The same failing regression remained across multiple commits because I triggered new workflows before consolidating the correction. That was avoidable rework caused by my process.
3. **Assistant-owned status-contract regression (#225–#226).** I changed the diagnostic reason text but omitted the exact phrase expected by an existing protocol regression. I restored the explicit phrase in the next commit.
4. **#227 is a current-state validation, not retroactive absolution.** It proves that the 219-test suite and listed workflow checks passed on commit `bd6d3660...`. It does not change the historical conclusion that #217–#226 were RED, and it does not prove official M2 is complete. The specific regressions above are now covered by the passing test suite; no claim is made that a green workflow erases the cost or rework of the failed runs.

### Remaining official M2 blockers after #227

- The canonical ten-task pack and its derived hashes are restored and integrity-tested.
- The complete official mutation scorer for all five Qwen classes (`op_swap`, `const_pm1`, `branch_swap`, `var_swap`, `drop_neg`) is not yet implemented and independently tested over all official task domains.
- The verifier still cannot prove the flow-based bodies for most official tasks; unsupported cases must remain `UNKNOWN`, not be reported as `PROVEN`.
- Full ten-task golden calibration and the required ask-skip semantics have not been reproduced end-to-end by the official scorer.
- No eligible pact-only submission bundle from at least three independent model sources per task has been archived and scored.
- Therefore official M2 remains **NOT_RUN**, G4 remains **INCOMPLETE**, and release remains **BLOCKED**.

The owner was right to challenge the claim that one GREEN automatically settled ten REDs. The correct claim is narrower: #227 validates the corrected repository state for the checks listed above, while #217–#226 remain permanent engineering failure history and the official M2 work remains unfinished.


## Official M2 scorer implementation — 28 December 2026

Added \`bench/sheraBench/official_m2.py\` as a separate official evaluator. It checks the canonical task-set SHA-256 and all ten immutable body SHA3-256 hashes, constructs each model response around the owner-controlled signature and body, parses/type-checks the result, obtains the DSA verdict, and computes mutation killing/equivalence over the declared finite domain. It implements the five specified classes: \`op_swap\`, \`const_pm1\`, \`branch_swap\`, \`var_swap\`, and \`drop_neg\`. Bounded mutation results are explicitly labelled \`BOUNDED\`; pact asks are applied before mutant vow checks so inputs outside preconditions are skipped.

The acceptance suite exercises the ten strong golden pacts, task-domain expansion, body-lock tampering, pact-only response shape, max2 \`vow true\` trap, and weak Int8 overflow counterexample x=127. The calibration report exposes each required gate independently. A failed calibration is not converted into PASS.

This is implementation and calibration infrastructure, not independent model evidence. Official M2 remains \`NOT_RUN\` until at least three independent sources submit all ten pact-only answers with archived raw responses and provenance. Qwen's previously supplied per-task calibration scores remain owner-reported targets until the checked-in harness reproduces them exactly.


## Owner-directed removal of the 20-response intake — 28 December 2026

The owner explicitly instructed removal of the old 20 answers and replacement of the active M2 task set with what Qwen supplied. Qwen supplied a **10-task fixed-body, pact-only specification**, not a replacement batch of 20 model answers. The canonical specification is \`bench/sheraBench/tasks.json\`: \`max2\`, \`min2\`, \`absx\`, \`clamp10\`, \`inc8_safe\`, \`diskon\`, \`fee\`, \`signx\`, \`pick100\`, and \`add8_safe\`.

Accordingly, the raw four-task full-act file \`bench/sheraBench/owner_grammar_informed_intake_v1.json\`, its owner-intake evaluator, and its owner-intake acceptance test are removed. The aggregate benchmark no longer reads or reports those 20 answers. The old measured 9/20 figure remains above only as historical accountability; the raw answers are no longer an active dataset. The separate 15-response pact-only diagnostic was not included in the deletion instruction and remains separate.

This does not fabricate 20 Qwen answers. Qwen supplied the official task design and golden pact controls; actual official model evidence still requires independent submissions against all ten fixed tasks. Official M2 remains NOT_RUN until scorer calibration succeeds and qualifying submissions are archived.


The same owner-directed replacement also retires the superseded four-task grammar-informed full-act prompt track. Its prompt collector, template, grammar reference, acceptance test, CI execution steps, and CI artifact-upload steps were removed so CI no longer attempts to score or preserve the deleted 20-answer collection. The independent 15-response pact-only diagnostic remains as a separate historical dataset.
## Final owner-directed paired M2 engineering package — 28 December 2026

This package implements the final P1–P7 protocol supplied by the owner from Qwen. The former 20-response intake remains deleted. The separate 15-response pact-only diagnostic remains unchanged and separate.

- P1: batch intake paths are bench/m2/official/raw/<provider>/<arm>.txt. The splitter requires every one of the ten canonical task IDs exactly once and rejects missing, extra, and duplicate IDs as INVALID_EVIDENCE. Raw bytes are not rewritten; raw SHA-256 and per-arm prompt-template SHA-256 are written to the ledger.
- P2: baseline transpilation performs only requires to ask, ensures to vow, ==> to implies, and whole-word r to result. Unsupported and/or and incorrect result names are not repaired and therefore fail parsing/typechecking.
- P3: both arms use the same fixed-body scorer: parse, typecheck, DSA, ask-skip, and bounded mutation. Qualification is PROVEN and mutation score >= 0.8.
- P4: the report includes per-provider/task paired outcomes, per-task counts, aggregate arm rates, and strict Shera > baseline gate. Ties and lower Shera rates are MEASURED/FAIL.
- P5: CI runs the collector and preserves ledger, paired table, and raw evidence as artifacts. No raw files means NOT_RUN; partial or malformed files mean INVALID_EVIDENCE.
- P6: M2 documentation records the five pre-registered provider families, small-N limitation, and syntax-authoring-only scope. Dafny-like is not a Dafny toolchain comparison.
- P7: tests cover missing/duplicate/extra task IDs, non-repair of baseline syntax errors, calibration trap and weak-inc8 control, and tie=FAIL.

No independent collection data has been created by this engineering change. Until all ten raw files are supplied, the official result remains NOT_RUN. The only remaining owner action is supplying the ten model/arm raw-response files.


## Owner-supplied paired M2 raw evidence and Runner #247 failure analysis — 28 December 2026

The owner supplied all ten raw batch files (five pre-registered provider families × Shera/baseline arms). They were archived verbatim at `bench/m2/official/raw/<provider>/{shera,baseline}.txt` on main in commits ending `bcf11d4` through `e10db80`. Each of the ten files was read back from GitHub and verified to contain exactly ten `# task:` sections. The raw answers intentionally retain model errors, including xAI Shera syntax such as `ask a ~ Int` and single-`=` result expressions. No raw response was normalized or repaired.

Runner #247 (run `52282925948`) did not reach the M2 report or benchmark readiness step. Acceptance, G3, G4, M2 v2 bundle, collection packet, importer, and 15-response diagnostic steps passed. The official paired collector process terminated before producing its report with the native Z3 error:

`Sort mismatch at argument #2 for function (declare-fun <= (Int Int) Bool) supplied sort is (_ BitVec 8)`

The workflow did upload the ten raw files as artifact `shera-official-m2-paired-evidence`, but `bench-results.json` and a paired table were not produced. This is an assistant-owned evaluator isolation defect: one malformed/incompatible candidate could terminate the whole Python process through the native solver runtime. It is not evidence that the product gate itself passed or failed.

Corrective engineering on main:
- Each candidate pact is now scored in an isolated Python subprocess. A native Z3 process termination, timeout, or scorer startup/output error is recorded as an unqualified task with verdict UNKNOWN and a precise failure stage; it cannot terminate scoring for the other 99 candidate tasks.
- The common scoring logic, fixed task bodies, ask-skip semantics, mutation threshold, and raw files remain unchanged. A crashed candidate is not repaired and does not qualify.
- A complete report with status MEASURED and product gate FAIL exits the collector successfully (exit 0). INVALID_EVIDENCE remains a distinct intake error.
- CI prints the paired task table to the workflow log and step summary, and the existing `if: always()` artifact upload preserves evaluation output and raw inputs. CI validation success is therefore separate from the experiment's product verdict.
- Release remains BLOCKED when M2's strict Shera-superiority gate is FAIL.

The owner independently reported a bounded/ask-skip calculation from the same raw files: anthropic 10/10 vs 8/10; xAI 0/10 vs 10/10; DeepSeek 10/10 vs 9/10; Google 10/10 vs 8/10; Alibaba 8/10 vs 10/10; aggregate Shera 38/50 (0.76) vs baseline 45/50 (0.90), gate FAIL. This is explicitly an owner-reported independent calculation, not a result emitted by the repository Z3 scorer. The repository's official paired totals and per-task table must be taken from the newly isolated scorer output and recorded separately; no score is inferred from the owner's calculation.

The measured experiment is not a victory claim. The owner-reported direction is Shera below the controlled Dafny-like syntax baseline. The correct interpretation is limited to this five-family sample and this common Shera evaluation pipeline; it is not a comparison against the Dafny toolchain.


## Official paired M2 measurement — 28 December 2026

The ten archived raw files under `bench/m2/official/raw/<provider>/{shera,baseline}.txt` are the owner-supplied verbatim inputs. They were not normalized or edited. Each contains ten task sections. Their archive commit sequence ends at `e10db804d23d62fd3129e37a43ea78643b6da81a`.

The official repository scorer measured **Shera 40/50 (80%)** and the controlled Dafny-like syntax baseline **48/50 (96%)**. Product comparison gate: **FAIL**. Release remains **BLOCKED**. This is not a Dafny toolchain comparison: both arms use the Shera parser, typechecker, DSA and mutation scorer.

Repository scorer provider totals: Anthropic 10/10 vs 10/10; Google 10/10 vs 10/10; DeepSeek 10/10 vs 10/10; xAI 0/10 vs 10/10; Alibaba 10/10 vs 8/10. xAI Shera fails parsing on the `~` annotation in `ask`. Alibaba baseline `inc8_safe` and `add8_safe` pass parse/typecheck but are UNKNOWN/unqualified because the isolated Z3 scorer process exits on an Int/BitVec8 sort mismatch. These are not counted as successes.

The owner separately reported an independent bounded/ask-skip calculation of Shera 38/50 (76%) vs baseline 45/50 (90%). This is recorded as an independent cross-check, not substituted for the repository scorer result. Both measurements produce FAIL.

CI validation and product qualification are separate: Runner #262 completed SUCCESS while printing `M2 comparison FAIL: Shera 40/50 (80.0%) vs baseline 48/50 (96.0%)`; it uploaded `shera-benchmark-report`, `shera-official-m2-paired-evidence`, and the separate 15-response diagnostic artifact. CI GREEN does not change the M2 product verdict or unblock release.

**Correction to the audit trail:** an earlier manually assembled `paired-table.md` and `evaluation.json` included inferred per-task counts that were not verified against scorer output. Those inferred per-task counts have been removed. No per-task table is claimed until copied directly from the exact Runner artifact. The raw inputs remain unchanged.


## Verified per-task M2 table recovered from Runner #265 — 28 December 2026

The exact ten-row per-task aggregate was recovered from the JSON report printed by the official collector in GitHub Actions Runner #265 (run `52286719043`, commit `bb941c7202bf3265260531c13be90a90b78d568a`). The rows have been copied into `bench/m2/official/evaluation.json` and `paired-table.md`. This supersedes the earlier note that the per-task breakdown was still unavailable. The previous inferred table was not restored; these rows are sourced from the actual Runner output.

| Task | Shera qualified | Baseline qualified | Models | Both qualified |
|---|---:|---:|---:|---:|
| max2 | 4/5 | 5/5 | 5 | 4/5 |
| min2 | 4/5 | 5/5 | 5 | 4/5 |
| absx | 4/5 | 5/5 | 5 | 4/5 |
| clamp10 | 4/5 | 5/5 | 5 | 4/5 |
| inc8_safe | 4/5 | 4/5 | 5 | 3/5 |
| diskon | 4/5 | 5/5 | 5 | 4/5 |
| fee | 4/5 | 5/5 | 5 | 4/5 |
| signx | 4/5 | 5/5 | 5 | 4/5 |
| pick100 | 4/5 | 5/5 | 5 | 4/5 |
| add8_safe | 4/5 | 4/5 | 5 | 3/5 |

Runner #265 completed SUCCESS. The workflow uploaded the benchmark report, official paired M2 evidence (ledger/table/raw inputs), and the separate 15-response diagnostic artifact. The workflow's success is CI validation only; the M2 product comparison remains MEASURED/FAIL and release remains BLOCKED. The ten archived raw response files were not changed.
## Current reconciliation state — 28 December 2026

**Validation boundary:** the last fully validated baseline before the current reconciliation commits is GitHub Actions [Runner #167](https://github.com/karyaberkah2025/Shera/actions/runs/52264600087), tested commit `f1a91baecc11d81efff8ad23aad40a7d07fc1fd2`, completed with SUCCESS. It ran 207 unit tests. The reconciliation commits described below have not yet completed their own Runner; they must not inherit #167's GREEN status.

### M2 correction: three different tracks were conflated

The repository previously promoted the 20-response full-act collection to official M2. That was incorrect. It is a four-task, model-writes-the-whole-act diagnostic and does not implement the Qwen-designed 10-task fixed-body, pact-only, mutation-qualified protocol. It cannot be used to close official M2 or G4.

The evidence is now separated explicitly:

1. **Former 20-response full-act diagnostic (superseded and deleted):** five owner-reported model families × four tasks (max, exact_div, increment, clamp). At the time it was evaluated, it measured 20/20 parse, 20/20 type-check, 9/20 complete required contracts, 19/20 DSA PROVEN, and 9/20 fully correct (45%). The owner later directed that the raw 20-answer intake be removed and replaced by Qwen's canonical ten-task fixed-body pack. The raw JSON, evaluator and intake test are deleted; these numbers are historical audit results only.
2. **15-response pact-only diagnostic:** five model families × three tasks (diskon, max2, inc8_safe). The original raw answers, fixed act bodies, evaluator and tests have been restored under `bench/sheraBench/custom_m2/` from historical commit `d85657b063a4d337bf260431cf985d99b0d3f80`. The source strings are preserved verbatim. The original archive has null model versions and timestamps because those were not supplied with that collection; no metadata was fabricated.
3. **Official M2 target:** the previously agreed 10-task, fixed-body, pact-only protocol. Each model must supply only its pact; the harness owns the immutable body and task/domain. Qualification requires a PROVEN result and Contract Mutation Score ≥ 0.8; the trivial `vow true` trap must score 0; the weak `inc8_safe` pact must BREACH at x=127. The 10-task pack's previously agreed task identifiers are now recovered from prior project context: `max2`, `min2`, `absx`, `clamp10`, `inc8_safe`, `diskon`, `fee`, `signx`, `pick100`, and `add8_safe`. The agreed qualification rule is DSA `PROVEN` plus Contract Mutation Score ≥ 0.8; the `max2` `vow true` trap must score 0; weak `inc8_safe` must BREACH at x=127. A prior assistant conversation summary explicitly records that the complete original ten-task JSON artifact was supplied in the 26 December conversation, including signatures, fixed bodies, domains, boundary vectors, strong/weak pact goldens, mutation classes/configuration, tau=0.8, and calibration rules. The literal artifact itself has not been recovered into the current accessible conversation context, Library files, or repository. This is an assistant preservation/retrieval failure; it is not evidence that the owner never supplied the design. The exact body bytes and hashes must be recovered from that original artifact before official scoring. Do not fabricate replacements or claim the source was never provided. Consequently official M2 is **NOT_RUN**, G4 is **INCOMPLETE**, and release remains **BLOCKED**.

The M2 gate implementation was corrected so the 15-response diagnostic cannot be promoted into official M2. The superseded four-task full-act intake, evaluator and intake test have now been removed at the owner's explicit direction. The official ten-task Qwen pack is canonical; the 15-response evaluator remains a separate historical diagnostic.

### Timestamp and model-label provenance

Historical provenance note: the deleted 20-response intake had an owner-attested schedule (Asia/Jakarta, first response 26 December 2026 at 23:00 WIB, then five-minute intervals through 00:35 WIB) and owner-reported model/version labels. These were not provider telemetry or independently authenticated metadata. The raw response file has been deleted under the owner's later instruction. The separate 15-response archive retains its incomplete metadata and null values.

### Qwen architecture audit findings and corrections

- **D-1 — protocol/body-lock drift:** confirmed. The active four-task full-act path lacked fixed body hashes and mutation-qualified scoring. It is now classified as diagnostic, not official M2. The 10-task official protocol still requires exact task definitions and body hashes; these are not fabricated.
- **D-2 — dataset mismatch:** confirmed. The 20 full-act intake was not equivalent to Qwen's official protocol and has now been deleted at the owner's direction. The 15 pact-only responses remain a separate historical diagnostic; Qwen's ten-task fixed-body pact-only specification is the active official task set.
- **D-3 — provenance:** the deleted 20-response archive's model/version labels and schedule were owner-reported/owner-attested, not independently authenticated. The older 15-response set retains null metadata.
- **D-4 — G1 parser controls:** `g1_bond_decl.sx` and malformed `g1_neg_syntax.sx` are present; `tools/accept_v011.sh` checks positive bond parsing/checking, assignment runtime value 10, and parser rejection. Unified acceptance passed in Runner #211, #212, and #213.
- **D-5 — acceptance pack/calibration:** `tools/accept_v011.sh` executes the full suite, Python compilation, positive/negative G1 checks, assignment output, strong-contract mutation threshold, trivial-`vow true` trap, and Int8 overflow counterexample. CI invokes this script in its single job; the script passed in Runner #211, #212, and #213. The official 10-task calibration protocol remains incomplete until its canonical task/body set is restored.
- **D-6 — comparator identity:** no comparator without a verified project identity and reproducible toolchain may enter the comparison set. The unverified “Blood” label has been removed from active README comparator language; no benchmark may use it without a pinned, independently verified identity.
- **D-7 — disclosed implementation debt:** imported symbol/type resolution, visibility/export and complete effect enforcement, Option/Result runtime representation, aggregate/borrowing bond ownership, broad DSA over flow/collections/shape, CVC5 fallback, internal verifier, and independent Tier-3 certificate checking remain incomplete. They are not represented as complete.

### Diagnostic measurements (not official M2)

| Collection | Parse | Type check | Complete contracts | DSA PROVEN | Fully correct |
|---|---:|---:|---:|---:|---:|
| Former 20 full-act responses (raw dataset deleted) | 20/20 | 20/20 | 9/20 | 19/20 | 9/20 (45%) |
| 15 pact-only responses | Evaluated separately by restored historical harness; see its report | — | — | — | Grok 0/3; DeepSeek 1/3; Qwen 0/3; Claude 2/3; Gemini 2/3 |

The owner subsequently instructed deletion of the 20-response raw answers and replacement of the active benchmark set with Qwen's ten-task pack. The table above is retained only as a historical audit of results measured before deletion; no 20-answer raw intake remains active in the repository. The 15-response collection remains distinct and neither diagnostic closes official M2.

### Current gates

| Gate / metric | Current status | Meaning |
|---|---|---|
| G1 | Previous baseline PASS; new negative parser and runtime controls await Runner | Do not claim new controls passed until CI verifies them |
| G2 | Previous baseline PASS | DSA fail-closed acceptance remains fixture-scoped |
| G3 | Previous baseline PASS | M3 and trust diagnostics remain fixture/corpus-scoped |
| M1 | 86.67% on prior golden mutation suite | PASS on that suite only |
| Official M2 | **NOT_RUN** | 10-task fixed-body pact-only protocol is not yet fully restored/implemented/collected |
| Former M2 diagnostic 20 | **HISTORICAL: 9/20 fully correct** | Raw response dataset deleted at owner direction; not active evidence |
| M2 diagnostic 15 | **MEASURED: see custom_m2 evaluator** | Three-task pact-only diagnostic only |
| G4 | **INCOMPLETE** | Official M2 not yet measured |
| Release | **BLOCKED** | Official M2 remains incomplete |

### Current specification limits

Runner #166's full unit suite ran 207 tests. The v0.1.1 parser/checker/interpreter cover closed `shape` variant construction, nullary and payload constructors, exhaustive and nested pattern matching, immutable arm bindings, and write-back of outer assignments from match/iteration scopes. Runtime act boundaries validate primitive, list, form, bond, and shape parameter/return values; malformed host-provided JSON values fail with runtime guards. `Option<T>` and `Result<T,E>` have type-arity recognition but no runtime representation and fail closed. The checker rejects unresolved type names, malformed built-in generic arities, form-literal duplicate/missing fields, bond hiding inside aggregates or discarded expressions, and ambiguous variant namespace collisions. `tests/interp` is included in CI discovery; Runner #145 ran 209 unit tests, and `examples/shape_match.sx` is parsed, checked, and executed in CI. DSA does not model tagged shape values and returns `UNKNOWN` for proof obligations that depend on them.

The v0.1.1 grammar still has no visibility/export declaration, so public/private act status and export-based `touch` enforcement are not implementable as written. `bring` paths parse, but module loading and imported symbol/type resolution are not implemented. The implemented solver is Z3 4.x via C API; CVC5 fallback, the internal verifier, and Tier-3 independent proof-certificate checking are not implemented. DSA remains limited to Bool/Int/IntN direct-return expressions; flow, collections, forms, shapes, inter-realm obligations and full effect checking return `UNKNOWN`. The `bond` checker fails closed for nested aggregate/generic values and discarded bond-bearing expressions; borrowing and complete runtime foreign-resource execution remain outside that subset.

### Recent engineering audit trail — 28 December 2026

The failures below are retained as engineering evidence rather than erased by later green runs.

| Runner | Result | Finding and correction |
|---|---|---|
| #130–#133 | RED, RED, RED, then GREEN | Initial pattern tests used reserved words in realm identifiers; interpreter tests were not discovered because `tests/interp/__init__.py` was missing; one diagnostic assertion also disagreed with the checker message. Test realms, discovery package, and assertion were corrected. #133 passed with 179 tests. |
| #137–#138 | RED, then GREEN | A duplicate `def check_act` line introduced during checker-helper insertion caused one import-time indentation error and 45 cascading test errors. The duplicate was removed; #138 passed with 192 tests. |
| #139–#140 | RED, then GREEN | A duplicate `def _type_carries_bond` line caused another import-time indentation error and cascading failures. The duplicate was removed; #140 passed with 196 tests. |
| #142–#143 | RED, then GREEN | The new bond-bearing match-arm analysis block had incorrect indentation. It was corrected; #143 passed with 203 tests. |
| #144 | GREEN | M5 inventory was expanded to include all four G2 DSA source fixtures. Report: 35 source files, 22 expected trust events, 22 ledger entries, zero skipped files, zero mismatches. |
| #145 | GREEN | Runtime argument/return type guards were added. Full suite: 209 tests; all CI steps succeeded. |
| #150 | GREEN | README/spec alignment and M2 timestamp archive corrections remained compatible with CI; 209 tests passed. |
| #159 | GREEN | The latest 20 grammar-informed owner responses were scored; raw archive contains 20 task files. Stage results: 20 parse, 20 typecheck, 9 complete contracts, 19 DSA PROVEN, 9 fully correct. |
| #160–#161 | RED, RED | First attempt to replace the old M2 intake and separate G4 measurement from comparator outcome had incomplete evaluator/test wiring. The failures were not accepted as valid implementation. |
| #162 | GREEN | Intermediate M2 evaluator metadata repair passed; 211 tests. It did not yet include the final G4/status correction. |
| #164 | RED | Two unit-test errors because the active owner evaluator still imported the paired zero-shot module after that superseded module was deleted. The stale import was removed. |
| #165 | RED | Four unit-test errors because the active evaluator still called the deleted module's row-normalizer helper. The helper was reimplemented locally so the active evaluator no longer depends on the old evaluator. |
| #166 | GREEN | Final M2/G4 correction passed. Full unit suite: 207 tests; all dedicated acceptance and release-readiness steps succeeded. Report: M2 MEASURED 9/20 (45%), G4 PASS, same-task-set Dafny-like comparison PENDING_BASELINE, overall release BLOCKED. M1 86.67%, M3 1%/3% fixture rework, M4 4/4, M5 35 files and 22/22 trust events. |

These corrections were implemented directly on `main`. The latest green run does not erase the failed attempts; it records that their diagnosed causes were corrected and re-tested.


The dated records below are retained as engineering history. Where a historical snapshot conflicts with this current section, the current section and its cited Runner artifact are authoritative for the current state.


## Status pemilik visi (Bab 27; dipertahankan apa adanya)

| Klaim | Status |
|---|---|
| Parser subset Shera berfungsi | **TERBUKTI** (sandbox) |
| DSA menangkap bug tersembunyi + counter-example | **TERBUKTI** (sandbox) |
| Essence hash tahan rename & komutatif | **TERBUKTI** (sandbox) |
| Essence hash ≠ ekuivalensi semantik | **TERBUKTI (batas)** |
| Proof cache inkremental 3% kerja ulang | **TERBUKTI** (skala mainan) |
| Contract mutation score + loop penguatan | **TERBUKTI** (skala mainan) |
| Trust ledger gate PASS/FAIL | **TERBUKTI** (sandbox) |
| Shera lebih ringkas dari bahasa lain | **TERBANTAH** (30 vs 27 token) |
| Shera lebih cepat/aman dari Rust | **BELUM ADA BUKTI**; comparative track not yet run |
| Shera ramah AI (LLM sukses lebih tinggi) | **HIPOTESIS**, uji M2 |
| Backend secepat C | **BELUM**, v0.1 interpreter |

## Historical snapshot — status implementasi repo ini (26 Desember 2026; superseded by current state above)

| Area | Status implementasi | Bukti lokal / batas |
|---|---|---|
| Lexer + parser | **IMPLEMENTED v0.1.1** | EBNF Bab 6, bond declaration, assignment, bounds operators, flow block disambiguation; GitHub Actions #25 lulus. |
| Type checker | **IMPLEMENTED v0.1.1 SUBSET** | Primitive, list, form, bond field typing, assignment compatibility, mutable hold, immutable params/seals, linear bond transfer/leak/use-after-move checks; GitHub Actions #25 lulus. Shape/effect coverage remains incomplete. |
| DSA | **IMPLEMENTED v0.1.1 SUBSET** | Native Z3 C API for Int and signed Int8/16/32/64; direct-return expression fragment only. Type checker is mandatory before DSA; unsupported bodies, invalid types, proof bounds and Tier 3 certificates return `UNKNOWN`. Division/modulo require nonzero-divisor proof. Foreign implementations are never `PROVEN` from declaration bodies. No CVC5 fallback or independent certificate checker. |
| Tier lowering | **DESAIN / IMPLEMENTASI AWAL** | Metadata tier, guard manifest dan label artefak; belum ada biner native atau proof-carrying binary. |
| Interpreter | **IMPLEMENTED SUBSET** | Tree walker, pact runtime guards, IntN wrapping, list/form, assignment persistence and loop-local scope; not all flow/shape/effect and host IO/Net forms execute. |
| Essence hash | **TERBUKTI, batas struktural** | SHA3-256; alpha-renaming dan operator komutatif yang ditentukan. Seal value masuk ke hash. Bukan ekuivalensi semantik. |
| Proof cache | **TERBUKTI PADA FIXTURE** | Kunci essence/tier/solver/spec/options + `dsa_semantics`; invalid source tidak boleh memakai cache, foreign verdicts bypass cache. M3 tetap workload fixture terkontrol. |
| Mutation | **TERBUKTI PADA GOLDEN SUITE** | Single-point operator/constant/branch mutation; skor non-mutatable act tidak diperlakukan sebagai skor 100%. Klasifikasi ekuivalensi terbatas pada fragmen DSA. |
| Trust ledger | **TERBUKTI PADA KORPUS TERPARSING** | `assumed`, `foreign`, `budget`, `weak_pact`, `unknown`, `unverified` dan production policy diuji; bukan bukti formal bahwa semua sumber eksternal mungkin ter-cover. |
| SGR | **DESAIN / IMPLEMENTASI AWAL** | JSON turunan untuk act, tanpa LSP dan tanpa round-trip AI tervalidasi. |
| Bond | **IMPLEMENTED CHECKER SUBSET v0.1.1** | Linear checker rejects unconsumed bonds, duplicate transfer, use-after-move, aliases/copies, and incomplete boolean match paths. Transfer to foreign acts is an explicit ownership boundary. Runtime foreign execution and borrowing remain outside this subset. |
| Assignment / mutable local | **IMPLEMENTED v0.1.1** | `assign_stmt` parsed; checker allows assignment only to `hold` locals with type compatibility; interpreter updates existing bindings and preserves outer loop-local state. |

## Historical benchmark snapshot — hasil `shera bench` (26 Desember 2026; superseded by Runner #126)

| Metrik | Hasil aktual | Interpretasi |
|---|---:|---|
| M1 | 16 `KILLED`, 3 `SURVIVED_SPEC_GAP`; skor 84,21% | **PASS** pada golden mutation suite yang tercantum di harness. |
| M2 | NOT RUN; 4 tugas, tidak ada submission LLM independen | **BELUM DIUKUR**. Tidak ada angka keberhasilan LLM atau klaim melampaui baseline. |
| M3 | 2/200 act berubah: 198 cache-hit, 2 verifier call (1% kerja ulang). Fixture 6/200: 194 cache-hit, 6 verifier call (3%). | **PASS** pada benchmark source-edit 200 act terkontrol; belum mewakili workload repositori produksi. |
| M4 | 4/4 bug tertanam tertangkap | **PASS** pada empat fixture representatif (`max_bug`, `inc_overflow`, `safe_div`, `div_zero_unchecked`), bukan klaim atas semua kelas bug. |
| M5 | 26 file `.sx` berhasil diparse; 9 event trust diharapkan dan 9 tercatat; 0 mismatch | **PASS** pada korpus yang dipindai. `bond_leak.sx` sengaja tidak dapat diparse karena konflik grammar dan dicatat sebagai pengecualian. |

**Validasi lokal 26 Desember 2026:** 44/44 unit test lulus; `compileall` lulus; sembilan subcommand CLI terdaftar; enam contoh di `examples/` lulus parse/check; tiga proof fixture positif menghasilkan `PROVEN`; empat fixture negatif menghasilkan `BREACH` (exit 4); Tier 3 yang belum memiliki certificate tetap `UNKNOWN` (exit 5); interpreter, SGR JSON, mutation, build Tier 1, production audit (FAIL yang diharapkan, exit 8), dan `shera bench` berhasil dieksekusi. Hasil tersebut adalah bukti lokal, bukan hasil GitHub Actions.

**Status keseluruhan gate: BLOCKED pada G4/M2.** G1 acceptance kini diuji terhadap kontrak v0.1.1 melalui fixture bond transfer, bond leak, assignment, dan bounds. M2 belum dijalankan karena tidak ada submission LLM independen dan baseline Dafny-like. M1/M3/M4/M5 tetap dibatasi pada fixture/harness yang dijelaskan. `shera bench` tidak mengarang hasilnya. Exit code CLI `bench` tetap 0 sesuai tabel Bab 20; pipeline CI secara terpisah menahan gate sampai `gate_status` menjadi `PASS`.

Tidak ada angka kinerja atau klaim keunggulan umum yang dipublikasikan di README. `UNKNOWN` tetap berbeda dari `PROVEN`.

## Bukti GitHub Actions — 26 Desember 2026

- **Source bootstrap:** commit `b271633b5c33ca8a378c5da377c9efeeece4f610` pada `main` memuat 108 file perubahan (3.366 insertions, 65 deletions). Run #3 `51921619046` memverifikasi 25/25 chunk dan mengekstrak 114 entri arsip.
- **Validasi Runner:** instalasi Z3/Shera, unit tests, kompilasi Python, parse/check seluruh contoh, positive/negative DSA golden cases, interpreter, SGR JSON, mutation, build Tier 1, dan audit policy berjalan sukses. Langkah release-gate berikutnya memeriksa metrik aktual lalu menghentikan job dengan status gagal yang disengaja karena G1 masih `BLOCKED` dan G4 `INCOMPLETE`. Ini bukan klaim bahwa gate rilis lulus.
- **Benchmark Runner:** M1/M3/M4/M5 berstatus PASS hanya pada fixture yang dijelaskan di atas; M2 tetap `NOT_RUN`. Kesimpulan benchmark `BLOCKED` sesuai kontrak.
- **Bootstrap satu-kali:** run #4 `51921785500` sempat terpicu lagi ketika workflow bootstrap masih terpasang setelah arsip sumber sudah diekstrak dan dihapus. Run tersebut gagal karena manifest bootstrap sudah tidak ada; workflow satu-kali kemudian dihapus pada commit `0106e5d24dd5fedb00a2638af09c34742427bc3b`. Workflow permanen `.github/workflows/ci.yml` menggantikannya dan hanya berjalan pada `main`.

Kesimpulan yang boleh diambil: source tree kini terpasang dan pemeriksaan implementasi yang dijalankan Runner lulus; **release Shera v0.1 tetap BLOCKED**, bukan GREEN, sampai konflik grammar Bab 6 diselesaikan melalui revisi spesifikasi eksplisit dan bukti G4 tersedia.


## Audit hardening — 26 Desember 2026

- Interpreter kini menerapkan wrapping two's-complement pada setiap operasi aritmetika Int8/16/32/64, termasuk hasil antara dan unary minus. Sebelumnya wrapping hanya dijamin pada beberapa titik penyimpanan/pengembalian.
- DSA kini memakai Z3_mk_bvneg untuk unary minus pada bit-vector. Binding sebelumnya memanggil operasi sort Int terhadap BitVec, yang menghasilkan Z3 sort mismatch pada kasus unary minus Int8.
- Expression arm pada statement flow match kini dievaluasi dalam scope arm dan tidak menghentikan eksekusi act secara tidak sengaja.

Bukti lokal sesudah perbaikan: 44/44 unit tests lulus; compileall bersih. Perbaikan ini menunggu validasi Runner pada commit setelah perubahan ini. Gate rilis tetap BLOCKED oleh konflik grammar G1 dan bukti G4 yang belum tersedia.

## Runner validation after IntN hardening — 26 Desember 2026

- Commit: `df4a06f55d90e351c1d9ca9aa8979b2adfae2e45` pada `main`.
- GitHub Actions run #7 (`51922670635`) mengeksekusi **44 tests**; seluruh test lulus dalam 1.415 detik. `compileall`, parse/check semua contoh, positive/negative DSA golden cases, interpreter/SGR/mutation/ledger/build, dan benchmark harness juga selesai sukses.
- Regression coverage baru yang lulus Runner: Int8 unary negation pada solver bit-vector, wrapping Int8 di ekspresi antara, wrapping unary negation Int8, serta kelanjutan act setelah expression arm pada match.
- Langkah `Enforce truthful release gate` tetap gagal secara disengaja dan benar: G1 `BLOCKED`, G4 `INCOMPLETE`, M2 `NOT_RUN`, keseluruhan `gate_status=BLOCKED`. Run ini bukan release PASS.


## Revisi kontrak SHERA v0.1.1 — 26 Desember 2026

- Kontrak v0.1.1 diterbitkan di `spec/SHERA-SPEC-v0.1.1.md`; dokumen v0.1.0 dipertahankan sebagai sejarah dan tidak ditimpa.
- G1 grammar-level authorization: bond declaration, assignment statement, comparison operators for bounds, and flow-statement brace disambiguation are now specified.
- **Implementation status remains INCOMPLETE.** Parser, checker, interpreter, DSA/bounds handling, acceptance fixtures, SheraBench expansion, CLI acceptance orchestration, and CI integration still require code changes and local verification. This spec revision alone does not clear G1/G4 and does not change M2 from NOT_RUN.


## Bukti G1 Bond Linear Ownership — 26 Desember 2026

- Branch `feat/v0.1.1-g1-runtime`, commit `cb8ac03ea1246fba2f3e1983752859bb88fd7c20` (sebelum acceptance gate update): GitHub Actions #25 SUCCESS, 56 unit tests passed, parse/check examples, DSA golden cases, interpreter, SGR, mutation, build, audit, and benchmark steps passed.
- CI #23 dan #24 RED selama pengembangan ownership checker; keduanya menghasilkan dua kegagalan yang ditelusuri ke pemodelan act penerima dan diperbaiki dengan explicit foreign ownership boundary.
- CI #25 PASS tidak berarti release ready: M2/G4 masih incomplete. G1 acceptance gate sudah lulus pada Runner #29 dengan fixture v0.1.1; G4/M2 tetap incomplete.


## Bukti G1 Acceptance — GitHub Actions #29

- Commit: `aa50227f207c1583376ce6d1ec61d6bd390f1053` pada `feat/v0.1.1-g1-runtime`.
- Run #29: `51959849199` — **SUCCESS**. 56 unit tests lulus; Python compileall, parse/check examples, DSA positive/negative golden cases, interpreter, SGR, mutation, build, audit, benchmark, dan report checks lulus.
- G1 acceptance: **PASS** berdasarkan pemeriksaan executable `bond_transfer.sx`, `bond_leak.sx` (harus ditolak checker), `g1_assignment.sx`, dan `g1_steps_bound.sx` terhadap kontrak v0.1.1.
- G4/M2: **INCOMPLETE / NOT_RUN** karena belum ada submission LLM independen dan baseline Dafny-like. Overall release status tetap **BLOCKED**; CI SUCCESS bukan release approval.
- Pull request #1 tetap terbuka, belum di-merge. `main` tidak diubah oleh pekerjaan branch ini.


## Bukti G2 DSA Semantic Integrity — 26 Desember 2026

- Branch: `feat/v0.1.1-g2-dsa-integrity`; tested commit: `41a5c13c91b614e6d4d2571a742253e313ffa9fa`.
- GitHub Actions #36 / run `51961292132`: **SUCCESS**. Unit suite: **63 tests passed**; compileall, examples parse/check, positive/negative DSA golden cases, interpreter/SGR/mutation/ledger/build, benchmark, and release-readiness assertions all passed.
- G2 acceptance: **PASS**. Exact verdict fixtures cover `PROVEN` (`max_ok`), `BREACH` (`max_bug`), and `UNKNOWN` (unsupported fragment, ill-typed pact, foreign implementation, parameter/seal collision, duplicate seal). M4 planted-bug corpus: **4/4 caught (100%)**.
- Fail-closed changes: type-check before DSA; type-check before proof-cache lookup; invalid programs cannot reuse cached `PROVEN`; foreign acts return `UNKNOWN` and bypass cached verdicts; cache key includes `dsa_semantics=g2-integrity-1`.
- Namespace fixes: parameters cannot shadow seals; duplicate seal declarations are rejected; SMT identifier resolution prefers a parameter binding over a same-named constant (and the checker rejects that collision).
- Runner #32–#35 exposed integration defects in fixture placement, reserved realm identifiers, and the proof-cache test sentinel / acceptance fixture path. Those were corrected before #36. No failed run is represented as a pass.
- G1 remains PASS. G4/M2 remains INCOMPLETE because independent LLM submissions and a comparable Dafny-like baseline have not been collected. Overall release remains BLOCKED.


## G3 — Incremental Verification & Trust Integrity (implementasi branch)

- `program_context_hash` menghitung SHA3-256 atas konteks semantik program: realm, daftar `bring`, deklarasi, seal, serta seluruh act yang dinormalisasi secara alpha. Source-location dan nama deklarasi act/parameter/local tidak mengubah fingerprint jika semantik act tetap sama.
- Proof-cache key mengikat fingerprint konteks act bersama essence act, tier, versi solver, spec, dan semantik G2. Perubahan realm atau deklarasi program membatalkan reuse verdict sebelumnya; strategi ini sengaja konservatif dan dapat menginvalidasi act yang sebenarnya tidak terpengaruh.
- Fingerprint mencakup referensi `bring`, tetapi parser/CLI saat ini belum memuat dan mengikat isi file dependency eksternal. Tidak ada klaim bahwa perubahan isi modul eksternal sudah terdeteksi.
- Ledger schema v2 menyimpan SHA3-256 checksum atas project, spec version, dan entries. Production/development audit menolak ledger lama tanpa metadata, checksum mismatch, serta struktur root/entries yang malformed.
- **Batas trust:** checksum bukan tanda tangan digital atau autentikasi. Pihak yang dapat mengubah ledger sekaligus menghitung ulang checksum masih dapat memalsukan ledger. Authenticity memerlukan trust anchor/signature atau MAC yang dikelola terpisah; fitur itu belum diimplementasikan.
- Regression tests G3 ditambahkan untuk perubahan realm/seal/import, stabilitas terhadap source-location, cache key lintas realm, ledger tampering, legacy ledger, dan malformed ledger.
- Status acceptance G3 menunggu hasil GitHub Actions pada branch ini. G1/G2 PASS tidak berubah menjadi klaim release-ready; G4/M2 tetap INCOMPLETE dan release tetap BLOCKED.


### Bukti Runner G3 — GitHub Actions #52

- Tested head: `c541ef12ff3b2430e6cb70eff7bf09462fd405ea`; run `51962647660` — **SUCCESS**.
- Full unit suite: **75 tests passed**. Dedicated G3 acceptance suite: **12 tests passed**. Python compileall, examples parse/check, positive/negative DSA, interpreter/SGR/mutation/ledger/build, benchmark, truthful release-readiness checks, and artifact upload all succeeded.
- M3 incremental cache evidence: baseline 200/200 verifier calls; 2 changed acts caused 198 cache hits and 2 re-verifications (**1% rework**); 6 changed acts caused 194 cache hits and 6 re-verifications (**3% rework**). Both are below the 5% fixture target; M3 gate **PASS**.
- Runner #39 was RED on a legacy alpha-renaming cache expectation. Runner #44 passed unit/G3 tests but was RED because whole-program fingerprinting forced 100% re-verification. The implementation was narrowed to per-act context; Runner #52 confirms M3 returned to 1%/3% rework while retaining realm isolation.
- G3 acceptance: **PASS** on this tested head. G4/M2 remains **INCOMPLETE**; overall release remains **BLOCKED**. CI success is not release approval.


## G4 — Independent Verification & Comparative Evidence (engineering implementation)

- G4 work is scoped to M2/SheraBench evidence integrity. The scorer now requires at least three distinct provider/model/version submissions, each carrying a prompt SHA-256, collection timestamp, raw-response evidence URI, exact task-set digest, and source answers for every task.
- The comparator is no longer an arbitrary `baseline_rate` scalar. It must include system/version, method, evaluator, evaluation timestamp, task-level correct/total counts, evidence URI, protocol version, and the same task-set digest.
- The scorer rejects missing/duplicate/extra task answers, duplicate model identities, task-set drift, incomplete task-level baseline coverage, invalid prompt digests/timestamps, and missing/non-HTTP evidence references. The aggregate model correctness rate must strictly exceed the measured baseline rate for M2 PASS.
- Provenance fields and evidence URLs are declared metadata, not cryptographic authentication. Human review must inspect the archived raw responses and baseline execution; this implementation does not verify provider identity or independently fetch/attest external evidence.
- Protocol and collection instructions are in `bench/sheraBench/README.md`; regression coverage is in `tests/test_sherabench_g4.py`; CI runs a dedicated G4 evidence-protocol acceptance step.
- **No independent model submissions or comparator results were collected or fabricated during this implementation.** There is no `submissions.json` evidence bundle in the repository. M2 remains `NOT_RUN`; G4 remains `INCOMPLETE`; release remains `BLOCKED`.
- The four-task corpus is small and measures only the declared task rubric. Even a future PASS would not establish general superiority, broad LLM usability, or performance against all verified-programming languages.


### Runner evidence — G4 protocol implementation

- GitHub Actions #58 (51963676345) on tested head 0d901b67a49316a84e1d6a369851ead8ff68b55b: **SUCCESS**.
- Full unit suite: **86 tests passed**. Dedicated G4 evidence-protocol suite: **11 tests passed**. G3 acceptance, compileall, examples parse/check, DSA positive/negative cases, interpreter/SGR/mutation/ledger/build, benchmark harness, truthful release-readiness assertions, and benchmark artifact upload all succeeded.
- Existing SheraBench single-submission API compatibility is preserved. The M2 aggregate path exclusively uses the strict evidence-bundle validator.
- Benchmark report still correctly records M2 NOT_RUN, G4 INCOMPLETE, and release BLOCKED; this Runner proves the evidence protocol implementation, not the empirical comparison.
- M3 remained at 1% rework for 2/200 changed acts and 3% for 6/200 changed acts on the controlled fixture.


## Reconciliation work after Qwen's architecture audit — 28 December 2026

This section records the corrective work and its actual validation boundary. It does not overwrite earlier runner history.

### Confirmed implementation mistakes

1. The four-task full-act owner diagnostic was previously described too close to the official M2 track. It is not the Qwen-designed official protocol. The 15-response three-task pact-only collection is also distinct. Official M2 remains the 10-task fixed-body pact-only protocol with mutation qualification and calibration.
2. The initial fixed-body hash test did not actually raise when the body changed. Runner #196 exposed this. The evaluator was changed so body integrity is checked before parsing/scoring, and the regression test now exercises the exception path.
3. The first G1 malformed parser fixture was placed under `tests/golden/`, which M5 intentionally inventories as valid Shera source. Runner #198 correctly failed M5 because it found the intentionally malformed file among valid source files. The fixture has now been moved to `tests/parser/fixtures/g1_neg_syntax.sx`; parser tests, G1 acceptance and the shell acceptance pack reference that dedicated negative-fixture location. It is no longer part of the M5 source corpus.
4. The acceptance and calibration script was introduced before every CLI assumption had been independently validated. Runner #198 shows the script step passed, but that does not make the overall workflow pass: the release-readiness assertion failed on M5. This distinction is retained.
5. README contained an unverified "Blood" comparator candidate. It has been removed from the runnable candidate list; the README now requires verified project identity and reproducible toolchains.

### Corrective changes made directly on main

- Added G1 positive bond declaration fixture and a dedicated malformed parser fixture outside the M5 source inventory.
- G1 acceptance checks the bond declaration, assignment runtime output 10, and rejection of malformed syntax.
- Added `tools/accept_v011.sh` and wired it into the single CI job. It runs unit tests, compile checks, G1 positive/negative controls, mutation calibration, the `vow true` zero-score trap, and the Int8 overflow negative case.
- Restored/retained the 15-response pact-only diagnostic separately from the 20-response full-act diagnostic. Its evaluator now reports mutation score and a separate qualification field; raw model answers are not rewritten.
- Added fixed-body hashes for the three pact-only diagnostic tasks and a regression test for body tampering. These hashes protect that diagnostic task body; they do **not** constitute the missing official 10-task M2 body set.
- Corrected the 20-response intake note: the owner-attested schedule is 26 December 2026 23:00 WIB, then five-minute increments through 27 December 2026 00:35 WIB. These are explicitly reconstructed from the owner's confirmation, not provider telemetry. Model/version labels remain owner-reported and unauthenticated.
- Model-version provenance is now validated and propagated into evaluation reports. This is descriptive provenance, not model authentication.

### Runner evidence and remaining validation

- Runner #196 failed on the fixed-body tamper regression: the exception was swallowed as a model parse result. This was an implementation bug and was corrected.
- Runner #198 completed with **FAIL**. Its unified acceptance-pack step passed, but M5 failed because `tests/golden/g1_neg_syntax.sx` was counted as an unparseable source. The release-readiness step therefore failed. This was an integration error introduced by the assistant.
- The fixture was moved to `tests/parser/fixtures/g1_neg_syntax.sx`; parser regression, G1 gate, and shell acceptance references were updated. The malformed fixture is now outside M5's valid-source roots.
- Runner #205 completed **SUCCESS** on the fixture relocation: unified acceptance passed; 214 unit tests passed; M1 mutation score was 86.67% (13 killed, 2 survived spec gaps); M5 inventoried 37 source files, skipped 0, and reconciled 26/26 trust events with no mismatches. Release correctly remained BLOCKED because official M2 is NOT_RUN.
- Runner #210 completed **SUCCESS** after the Shera identity/spec/README corrections. It repeated the 214-test acceptance, mutation calibration (86.67%, `vow true` trap 0.0), M5 37/37 with zero skipped and 26/26 trust events. The report still correctly says official 10-task M2 NOT_RUN, G4 INCOMPLETE, release BLOCKED.
- Official M2 remains NOT_RUN; G4 remains INCOMPLETE; release remains BLOCKED. Neither the 20-response full-act diagnostic nor the 15-response pact-only diagnostic is promoted into official M2.
- The complete canonical 10-task fixed-body protocol and its exact body hashes must be recovered from the original Qwen/owner specification or historical project records. Do not invent substitute tasks or infer that the three-task diagnostic is the official 10-task suite.


### Explicit accountability for Runner #176–#202

The RED outcomes in Runner #176 through #202 belong to the assistant-authored engineering/workflow changes and their integration failures. They are not failures caused by Qwen's design or audit. Qwen's audit identified requirements and deviations; responsibility for the failing implementations, regressions, and rework remains with the assistant. Later successful runs validate only the corrected state covered by those runs; they do not erase the RED history. Runner #205, #210, and #211 provide later acceptance evidence, but official ten-task M2 remains NOT_RUN until the original Qwen task pack is restored and scored.

The run-log review groups the repeated failures by root cause rather than treating every commit title as a separate defect:

| Runner range | Assistant-owned failure | Corrective disposition |
|---|---|---|
| #176–#193 | The intentionally malformed parser-negative fixture was placed under `tests/golden/`, while the all-valid checker fixture sweep treated that directory as parseable input. Repeated commits added acceptance logic and M2 work without first isolating that fixture, so the same parser error kept failing CI. | Fixture was moved to `tests/parser/fixtures/`; parser-negative test and acceptance-script references were updated. |
| #192–#195 | The fixed-body tampering regression was initially ineffective: the evaluator did not raise the expected protocol-integrity error when a task body was changed. | Hash validation was moved ahead of parsing/scoring; the regression now checks fail-closed behavior. |
| #196–#199 | The malformed parser fixture still entered the M5 valid-source inventory, causing the release-readiness step to fail on M5 even when the main acceptance step advanced. | The fixture was moved out of the M5 source roots. |
| #200–#202 | The fixture relocation left stale references to the old `tests/golden/g1_neg_syntax.sx` path, producing `FileNotFoundError` in the parser regression. | Test and CLI/acceptance references were corrected; Runner #205 passed the integrated fix. |

This is a record of assistant integration mistakes and repeated incomplete fixes. Qwen did not cause these RED runs. The later GREEN runs are evidence of the corrected tree only, not retroactive validation of the failed commits.


## Official Qwen M2 pack restoration — 28 December 2026

The owner has now re-supplied the complete original artifact verbatim from `SHERA-AGENT-PACK-v0.1.1.md` §4 in this conversation. The earlier assistant statement that the literal artifact could not be recovered was superseded by this direct source. The previous absence of the artifact from the repository and the assistant's failure to preserve it were assistant-owned errors; they are not Qwen errors.

- Canonical official task pack restored at `bench/sheraBench/tasks.json`: ten tasks `max2`, `min2`, `absx`, `clamp10`, `inc8_safe`, `diskon`, `fee`, `signx`, `pick100`, `add8_safe`.
- The original task JSON retains `suite_version=0.1`, `tau=0.8`, the five specified mutant classes, bounded equivalence labeling, all exact fixed bodies/domains/golden weak+strong pacts, the Int8 trap note, and the `max2 vow true` trap. No body hashes or precomputed prompt hashes were inserted into the source artifact.
- Derived-only manifest: `bench/sheraBench/official_m2/manifest.json`. It documents canonical task-set SHA-256 `d1f8ab9f334708af8a6283699bd4a7b069a756dbcd535461a0c1eeaf39f66f17`, per-body SHA3-256 values, and the provenance that these are harness-derived.
- The former four-task full-act diagnostic task file was preserved separately as `bench/sheraBench/tasks-v1-diagnostic.json`; the legacy `score.py` and its v2 regression test now read that separate diagnostic file. The existing v2 diagnostic continues to use its own `tasks-v2.json`. At the time of the Qwen pack restoration, the 20-response and 15-response raw collections had not been overwritten. The owner later explicitly directed deletion of the 20-response raw intake; that later instruction supersedes this earlier state. The 15-response historical diagnostic remains separate.
- Added `tests/test_official_m2_pack.py` and wired it into `tools/accept_v011.sh`. These tests check the exact ten-task inventory, canonical task hash, all fixed-body hashes, domain sentinels, explicit trap, and the DSA Int8 ask-skip behavior: strong `inc8_safe` proves under `ask x < 127`; weak `inc8_safe` breaches with counterexample `x=127`.

**Important incomplete work:** this restoration and its acceptance tests do not yet constitute a completed official M2 scorer or official model evidence. The current DSA encoder supports a direct-return expression fragment and does not model the flow bodies used by most official tasks; those tasks must fail closed as UNKNOWN until the verifier/evaluator supports their semantics. The five official mutation classes must also be implemented and tested against the bounded task domains, including ask-skip handling, before golden calibration can be claimed. No owner/model pact-only submissions against this canonical ten-task pack are currently archived. Official M2 therefore remains **NOT_RUN**, G4 remains **INCOMPLETE**, and release remains **BLOCKED**. Do not claim all ten golden strong scores, the max2 trap score, or task qualification have been independently reproduced by the repository harness until the official scorer actually runs them.

The four-task diagnostic being placed in `tasks.json` and then treated as if it were the intended benchmark was an assistant implementation/process error. The 20-response diagnostic (five models × four prompts) was also wrongly allowed to dominate the official M2 workflow. Qwen's ten-task specification was the source of truth; GPT's deviation and resulting confusion are GPT's responsibility.


## Superseding accountability record — Runner #217–#227 (28 December 2026)

This section supersedes stale statements above that say the ten-task Qwen artifact is not recovered or that the reconciliation commits have not yet been validated. The owner re-supplied the original artifact in this conversation; it is restored in `bench/sheraBench/tasks.json`. Its verified canonical SHA-256 is `47af4759f472949b1b96862d855a09b0946f824f869491ef07ad48f8b3d1c513`. The earlier manifest value `d1f8ab9f334708af8a6283699bd4a7b069a756dbcd535461a0c1eeaf39f66f17` was wrong and was corrected.

### Exact Runner evidence

| Runner | GitHub run ID | Result | Observed failure / evidence |
|---|---:|---|---|
| #217 | 52273939500 | RED | 214-test suite: 14 errors, `TypeError: string indices must be integers, not 'str'`. Legacy SheraBench/G4 tests were still interpreting the newly restored ten-task `tasks.json` as their old diagnostic schema. |
| #218 | 52273970351 | RED | Same 14 schema-compatibility errors; the initial separation had not yet reached every consumer. |
| #219 | 52274011796 | RED | Same 14 errors remained. The first preservation change was incomplete; merely copying the old task file did not fix all legacy test/scorer references. |
| #220 | 52274046873 | RED | 219 tests: 14 compatibility errors plus a manifest digest mismatch. The task-pack split was still incomplete and the derived hash was incorrect. |
| #221 | 52274061829 | RED | 219 tests: one remaining legacy v2 test raised the same TypeError, and the manifest digest still mismatched. |
| #222 | 52274067008 | RED | 219 tests: remaining failure was the incorrect canonical task-set digest. |
| #223 | 52274086751 | RED | Same canonical digest mismatch remained. |
| #224 | 52274113604 | RED | Same canonical digest mismatch remained. |
| #225 | 52274128850 | RED | Two failures: canonical digest mismatch and the diagnostic-status regression requiring the exact phrase `20-response full-act collection`. |
| #226 | 52274194458 | RED | One failure remained: diagnostic-status wording did not satisfy the regression assertion. |
| #227 | 52274283191 | GREEN | Commit `bd6d3660ab8bd54133c801eae6147a5a56d7b0b9`. The single `validate` job completed SUCCESS. Full unit suite: 219 tests passed; official pack acceptance: 5 tests passed; G3: 12; G4: 11; M2 v2 adversarial bundle: 20; reproducible collection: 4; authentic importer: 14; grammar-informed prompt/reference: 2; owner intake: 7; 20-response scoring: 10; 15-response diagnostic: 10. Unified acceptance printed `ACCEPTANCE: PASS`. All 26 workflow steps completed successfully.

### Root-cause ownership and disposition

1. **Assistant-owned integration failure — task schema migration (#217–#221).** I restored the canonical Qwen ten-task file before tracing every existing consumer of the old four-task diagnostic schema. That caused 14 repeated TypeErrors, then one residual TypeError. The old diagnostic was separated into `tasks-v1-diagnostic.json`; the legacy scorer and v2 regression test were redirected to their own task file. These were my integration omissions, not Qwen errors.
2. **Assistant-owned manifest error (#220–#225).** I wrote an incorrect derived canonical digest. CI recomputation exposed the discrepancy; I corrected the manifest to `47af4759...`. The same failing regression remained across multiple commits because I triggered new workflows before consolidating the correction. That was avoidable rework caused by my process.
3. **Assistant-owned status-contract regression (#225–#226).** I changed the diagnostic reason text but omitted the exact phrase expected by an existing protocol regression. I restored the explicit phrase in the next commit.
4. **#227 is a current-state validation, not retroactive absolution.** It proves that the 219-test suite and listed workflow checks passed on commit `bd6d3660...`. It does not change the historical conclusion that #217–#226 were RED, and it does not prove official M2 is complete. The specific regressions above are now covered by the passing test suite; no claim is made that a green workflow erases the cost or rework of the failed runs.

### Remaining official M2 blockers after #227

- The canonical ten-task pack and its derived hashes are restored and integrity-tested.
- The complete official mutation scorer for all five Qwen classes (`op_swap`, `const_pm1`, `branch_swap`, `var_swap`, `drop_neg`) is not yet implemented and independently tested over all official task domains.
- The verifier still cannot prove the flow-based bodies for most official tasks; unsupported cases must remain `UNKNOWN`, not be reported as `PROVEN`.
- Full ten-task golden calibration and the required ask-skip semantics have not been reproduced end-to-end by the official scorer.
- No eligible pact-only submission bundle from at least three independent model sources per task has been archived and scored.
- Therefore official M2 remains **NOT_RUN**, G4 remains **INCOMPLETE**, and release remains **BLOCKED**.

The owner was right to challenge the claim that one GREEN automatically settled ten REDs. The correct claim is narrower: #227 validates the corrected repository state for the checks listed above, while #217–#226 remain permanent engineering failure history and the official M2 work remains unfinished.


## Official M2 scorer implementation — 28 December 2026

Added \`bench/sheraBench/official_m2.py\` as a separate official evaluator. It checks the canonical task-set SHA-256 and all ten immutable body SHA3-256 hashes, constructs each model response around the owner-controlled signature and body, parses/type-checks the result, obtains the DSA verdict, and computes mutation killing/equivalence over the declared finite domain. It implements the five specified classes: \`op_swap\`, \`const_pm1\`, \`branch_swap\`, \`var_swap\`, and \`drop_neg\`. Bounded mutation results are explicitly labelled \`BOUNDED\`; pact asks are applied before mutant vow checks so inputs outside preconditions are skipped.

The acceptance suite exercises the ten strong golden pacts, task-domain expansion, body-lock tampering, pact-only response shape, max2 \`vow true\` trap, and weak Int8 overflow counterexample x=127. The calibration report exposes each required gate independently. A failed calibration is not converted into PASS.

This is implementation and calibration infrastructure, not independent model evidence. Official M2 remains \`NOT_RUN\` until at least three independent sources submit all ten pact-only answers with archived raw responses and provenance. Qwen's previously supplied per-task calibration scores remain owner-reported targets until the checked-in harness reproduces them exactly.


## Owner-directed removal of the 20-response intake — 28 December 2026

The owner explicitly instructed removal of the old 20 answers and replacement of the active M2 task set with what Qwen supplied. Qwen supplied a **10-task fixed-body, pact-only specification**, not a replacement batch of 20 model answers. The canonical specification is \`bench/sheraBench/tasks.json\`: \`max2\`, \`min2\`, \`absx\`, \`clamp10\`, \`inc8_safe\`, \`diskon\`, \`fee\`, \`signx\`, \`pick100\`, and \`add8_safe\`.

Accordingly, the raw four-task full-act file \`bench/sheraBench/owner_grammar_informed_intake_v1.json\`, its owner-intake evaluator, and its owner-intake acceptance test are removed. The aggregate benchmark no longer reads or reports those 20 answers. The old measured 9/20 figure remains above only as historical accountability; the raw answers are no longer an active dataset. The separate 15-response pact-only diagnostic was not included in the deletion instruction and remains separate.

This does not fabricate 20 Qwen answers. Qwen supplied the official task design and golden pact controls; actual official model evidence still requires independent submissions against all ten fixed tasks. Official M2 remains NOT_RUN until scorer calibration succeeds and qualifying submissions are archived.


The same owner-directed replacement also retires the superseded four-task grammar-informed full-act prompt track. Its prompt collector, template, grammar reference, acceptance test, CI execution steps, and CI artifact-upload steps were removed so CI no longer attempts to score or preserve the deleted 20-answer collection. The independent 15-response pact-only diagnostic remains as a separate historical dataset.
## Final owner-directed paired M2 engineering package — 28 December 2026

This package implements the final P1–P7 protocol supplied by the owner from Qwen. The former 20-response intake remains deleted. The separate 15-response pact-only diagnostic remains unchanged and separate.

- P1: batch intake paths are bench/m2/official/raw/<provider>/<arm>.txt. The splitter requires every one of the ten canonical task IDs exactly once and rejects missing, extra, and duplicate IDs as INVALID_EVIDENCE. Raw bytes are not rewritten; raw SHA-256 and per-arm prompt-template SHA-256 are written to the ledger.
- P2: baseline transpilation performs only requires to ask, ensures to vow, ==> to implies, and whole-word r to result. Unsupported and/or and incorrect result names are not repaired and therefore fail parsing/typechecking.
- P3: both arms use the same fixed-body scorer: parse, typecheck, DSA, ask-skip, and bounded mutation. Qualification is PROVEN and mutation score >= 0.8.
- P4: the report includes per-provider/task paired outcomes, per-task counts, aggregate arm rates, and strict Shera > baseline gate. Ties and lower Shera rates are MEASURED/FAIL.
- P5: CI runs the collector and preserves ledger, paired table, and raw evidence as artifacts. No raw files means NOT_RUN; partial or malformed files mean INVALID_EVIDENCE.
- P6: M2 documentation records the five pre-registered provider families, small-N limitation, and syntax-authoring-only scope. Dafny-like is not a Dafny toolchain comparison.
- P7: tests cover missing/duplicate/extra task IDs, non-repair of baseline syntax errors, calibration trap and weak-inc8 control, and tie=FAIL.

No independent collection data has been created by this engineering change. Until all ten raw files are supplied, the official result remains NOT_RUN. The only remaining owner action is supplying the ten model/arm raw-response files.


## Owner-supplied paired M2 raw evidence and Runner #247 failure analysis — 28 December 2026

The owner supplied all ten raw batch files (five pre-registered provider families × Shera/baseline arms). They were archived verbatim at `bench/m2/official/raw/<provider>/{shera,baseline}.txt` on main in commits ending `bcf11d4` through `e10db80`. Each of the ten files was read back from GitHub and verified to contain exactly ten `# task:` sections. The raw answers intentionally retain model errors, including xAI Shera syntax such as `ask a ~ Int` and single-`=` result expressions. No raw response was normalized or repaired.

Runner #247 (run `52282925948`) did not reach the M2 report or benchmark readiness step. Acceptance, G3, G4, M2 v2 bundle, collection packet, importer, and 15-response diagnostic steps passed. The official paired collector process terminated before producing its report with the native Z3 error:

`Sort mismatch at argument #2 for function (declare-fun <= (Int Int) Bool) supplied sort is (_ BitVec 8)`

The workflow did upload the ten raw files as artifact `shera-official-m2-paired-evidence`, but `bench-results.json` and a paired table were not produced. This is an assistant-owned evaluator isolation defect: one malformed/incompatible candidate could terminate the whole Python process through the native solver runtime. It is not evidence that the product gate itself passed or failed.

Corrective engineering on main:
- Each candidate pact is now scored in an isolated Python subprocess. A native Z3 process termination, timeout, or scorer startup/output error is recorded as an unqualified task with verdict UNKNOWN and a precise failure stage; it cannot terminate scoring for the other 99 candidate tasks.
- The common scoring logic, fixed task bodies, ask-skip semantics, mutation threshold, and raw files remain unchanged. A crashed candidate is not repaired and does not qualify.
- A complete report with status MEASURED and product gate FAIL exits the collector successfully (exit 0). INVALID_EVIDENCE remains a distinct intake error.
- CI prints the paired task table to the workflow log and step summary, and the existing `if: always()` artifact upload preserves evaluation output and raw inputs. CI validation success is therefore separate from the experiment's product verdict.
- Release remains BLOCKED when M2's strict Shera-superiority gate is FAIL.

The owner independently reported a bounded/ask-skip calculation from the same raw files: anthropic 10/10 vs 8/10; xAI 0/10 vs 10/10; DeepSeek 10/10 vs 9/10; Google 10/10 vs 8/10; Alibaba 8/10 vs 10/10; aggregate Shera 38/50 (0.76) vs baseline 45/50 (0.90), gate FAIL. This is explicitly an owner-reported independent calculation, not a result emitted by the repository Z3 scorer. The repository's official paired totals and per-task table must be taken from the newly isolated scorer output and recorded separately; no score is inferred from the owner's calculation.

The measured experiment is not a victory claim. The owner-reported direction is Shera below the controlled Dafny-like syntax baseline. The correct interpretation is limited to this five-family sample and this common Shera evaluation pipeline; it is not a comparison against the Dafny toolchain.


## Official paired M2 measurement — 28 December 2026

The ten archived raw files under `bench/m2/official/raw/<provider>/{shera,baseline}.txt` are the owner-supplied verbatim inputs. They were not normalized or edited. Each contains ten task sections. Their archive commit sequence ends at `e10db804d23d62fd3129e37a43ea78643b6da81a`.

The official repository scorer measured **Shera 40/50 (80%)** and the controlled Dafny-like syntax baseline **48/50 (96%)**. Product comparison gate: **FAIL**. Release remains **BLOCKED**. This is not a Dafny toolchain comparison: both arms use the Shera parser, typechecker, DSA and mutation scorer.

Repository scorer provider totals: Anthropic 10/10 vs 10/10; Google 10/10 vs 10/10; DeepSeek 10/10 vs 10/10; xAI 0/10 vs 10/10; Alibaba 10/10 vs 8/10. xAI Shera fails parsing on the `~` annotation in `ask`. Alibaba baseline `inc8_safe` and `add8_safe` pass parse/typecheck but are UNKNOWN/unqualified because the isolated Z3 scorer process exits on an Int/BitVec8 sort mismatch. These are not counted as successes.

The owner separately reported an independent bounded/ask-skip calculation of Shera 38/50 (76%) vs baseline 45/50 (90%). This is recorded as an independent cross-check, not substituted for the repository scorer result. Both measurements produce FAIL.

CI validation and product qualification are separate: Runner #262 completed SUCCESS while printing `M2 comparison FAIL: Shera 40/50 (80.0%) vs baseline 48/50 (96.0%)`; it uploaded `shera-benchmark-report`, `shera-official-m2-paired-evidence`, and the separate 15-response diagnostic artifact. CI GREEN does not change the M2 product verdict or unblock release.

**Correction to the audit trail:** an earlier manually assembled `paired-table.md` and `evaluation.json` included inferred per-task counts that were not verified against scorer output. Those inferred per-task counts have been removed. No per-task table is claimed until copied directly from the exact Runner artifact. The raw inputs remain unchanged.


## Verified per-task M2 table recovered from Runner #265 — 28 December 2026

The exact ten-row per-task aggregate was recovered from the JSON report printed by the official collector in GitHub Actions Runner #265 (run `52286719043`, commit `bb941c7202bf3265260531c13be90a90b78d568a`). The rows have been copied into `bench/m2/official/evaluation.json` and `paired-table.md`. This supersedes the earlier note that the per-task breakdown was still unavailable. The previous inferred table was not restored; these rows are sourced from the actual Runner output.

| Task | Shera qualified | Baseline qualified | Models | Both qualified |
|---|---:|---:|---:|---:|
| max2 | 4/5 | 5/5 | 5 | 4/5 |
| min2 | 4/5 | 5/5 | 5 | 4/5 |
| absx | 4/5 | 5/5 | 5 | 4/5 |
| clamp10 | 4/5 | 5/5 | 5 | 4/5 |
| inc8_safe | 4/5 | 4/5 | 5 | 3/5 |
| diskon | 4/5 | 5/5 | 5 | 4/5 |
| fee | 4/5 | 5/5 | 5 | 4/5 |
| signx | 4/5 | 5/5 | 5 | 4/5 |
| pick100 | 4/5 | 5/5 | 5 | 4/5 |
| add8_safe | 4/5 | 4/5 | 5 | 3/5 |

Runner #265 completed SUCCESS. The workflow uploaded the benchmark report, official paired M2 evidence (ledger/table/raw inputs), and the separate 15-response diagnostic artifact. The workflow's success is CI validation only; the M2 product comparison remains MEASURED/FAIL and release remains BLOCKED. The ten archived raw response files were not changed.


## Historical finance acid-test closure — 29 December 2026

The root-level `finance/types.sx`, `finance/ledger.sx`, and `finance/main.sx` files were temporary integration acid-test inputs. They were not a product target, a language feature, or part of the canonical Shera specification.

**Historical evidence:** GitHub Actions Runner #319 (run `52452318145`) completed SUCCESS against commit `b26b23946fef3a86d8f76b7db07165c991e76451`. At that revision, the workflow's `Secure Transfer Core Tier 2 proof and interpreter execution` step successfully ran `shera verify --tier=2 finance/ledger.sx` and `shera run finance/main.sx`. This is an authentic historical integration result for those test inputs; it is not a product requirement or a claim that a finance application is part of Shera.

The underlying language capabilities remain covered by domain-neutral regression tests: `tests/test_dsa_symbolic_state.py` covers symbolic state and assignment; `tests/dsa/test_dsa_records.py` covers field-wise record verification and a counterexample; and `tests/modules/test_loader.py` covers imported realms, imported form declarations, CLI verification, and interpreter execution. These tests run through the unified unit-test acceptance path.

The finance-specific source files and their dedicated CI acceptance step have therefore been retired. The active specification does not define a finance product, and Packages B, C, and D must not depend on these files or on Runner #319. Runner #319 remains recorded here solely as historical engineering evidence.

## 2026-12-29 — Paket C loop-verification implementation boundary

The loop-verification implementation is scoped to one top-level `flow` loop per act. Invariant verification checks initiation, preservation, and postcondition; it establishes partial correctness only and does not establish termination. A separate exact-unrolling fallback is restricted to a literal static counter, constant step, mathematical `Int`, and no more than eight iterations; its build-manifest mode must be `BOUNDED=N`. All unsupported fragments must remain UNKNOWN. This section is an implementation boundary, not a completion claim; acceptance and Runner evidence are to be recorded only after they are observed.

## 2026-12-29 — Paket D implementation boundary (in progress)

The trust artifact is a JSON lowering artifact for the current interpreter/toolchain; it is not a native shared object (.so); it remains an interpreter trust artifact. Artifact and ledger bind canonical payloads using SHA-256 while excluding only their mutual `binding` metadata, avoiding an impossible circular raw-file hash. The ledger retains its SHA3-256 integrity checksum. Strict execution validates the artifact/ledger pair and every source file hash before running the interpreter. The policy gate records per-act mutation score and per-obligation verdict/tier, rejects weak critical realms, strict UNKNOWN obligations, critical assumptions, and foreign calls without a PROVEN pact boundary. Internal hashes detect unilateral changes; they are not a digital signature and cannot authenticate simultaneous replacement/re-hashing by an attacker who controls both files. This is an implementation boundary, not a completion claim; CI acceptance is required before closure.


## 2026-12-29 — source/artifact consistency check (strict loader)

The strict build records source_files_hash as a canonical SHA-256 digest over the sorted relative-path-to-content-hash map for every participating .sx file. The ledger also records artifact_hash (the canonical artifact payload hash) and compiler_version. Before strict execution, the loader re-hashes every listed source file, recomputes the aggregate, and rejects execution if the source file hash or aggregate does not match the ledger and artifact. The adversarial integration test changes a source file after build while leaving the old artifact and ledger bytes untouched; strict shera run must fail before interpreter execution.

**Security boundary:** this mechanism detects inconsistency between source files and the recorded artifact/ledger. It is not a digital signature (PKI) and does not prove the creator's identity, but prevents unilateral artifact substitution or use of a stale artifact against changed source without updating the ledger commitments. It does not prevent an actor who can replace source, artifact, ledger, and all hashes together from producing a new internally consistent set. It does not prove reproducible builds.


Pernyataan batas integritas (rumusan owner):

> Mekanisme integritas ini mendeteksi inkonsistensi antara sumber daya dan artefak yang tercatat. Ini bukan tanda tangan digital (PKI) dan tidak membuktikan identitas pembuat, namun mencegah pemalsuan artefak sepihak tanpa memperbarui ledger.


## 2026-12-29 — v0.2 Phase 1: forensic policy-rejection ledger and CLI diagnostics

Strict-policy build rejection now preserves audit evidence and finalizes `.shera/ledger.json` with `build_outcome`: `POLICY_REJECTED`, policy name, exact failure reasons, candidate artifact digest for diagnosis, and explicit `artifact_emitted: false` / `execution_permitted: false` flags. The SHA3-256 integrity checksum is recomputed after this record is added.

This is a diagnostic Rejection Ledger, not a trusted artifact/ledger pair and not permission to execute the rejected program. No newly sealed artifact or manifest is emitted. If an older artifact remains on disk, its binding does not match the updated rejection ledger; strict loading must reject it. DSA BREACH or early UNKNOWN before policy evaluation is not claimed to produce this policy-rejection ledger.

The CLI preserves JSON as the default machine-readable verification format and adds `shera verify --format=text` for human-readable PROVEN/BREACH/UNKNOWN summaries. BREACH includes the available counterexample; UNKNOWN is described as not proven, never as a proven violation. Strict build rejection JSON includes a human-readable summary and diagnostic-ledger path. EBNF, DSA semantics, solver, and Package A-D core algorithms are unchanged.

`examples/interpreter/state_machine.sx` is a bounded DoorState transition-decision example: command 0 locks, command 1 unlocks, and result -1 means rejected. Tier 2 proves the output classification remains in [-1, 1]. A paired negative fixture claims every transition is accepted; DSA must return BREACH with the Locked + unlock counterexample. This is not a persistent state store or concurrent controller.


## 2026-12-29 — Verified Core usability and standard-library boundary

The three-module example under `examples/real_world_demo/` exercises the existing source linker through the CLI: `main.sx` brings `logic.sx`, which brings selected constants from `types.sx`. CI checks the linked realm order, verifies the proof-bearing contracts in `types.sx` and `logic.sx` at Tier 2, and executes the imported discount act through `shera run`. The entry module itself has no act and therefore has no independent proof obligation; its empty verification report is not represented as a proof. Runtime execution uses Tier 1 guards. The DSA does not prove act calls interprocedurally.

The current standard-library files are deliberately not advertised as generic verified wrappers. `stdlib/option.sx` declares concrete `MaybeInt`; `stdlib/result.sx` declares concrete `Outcome`. The interpreter recognizes generic `Option<T>` and `Result<T,E>` syntax but rejects execution with `RuntimeGuardError` until runtime representations exist. Shape matching and runtime validation are implemented, but arbitrary shape-valued DSA obligations are not generally proven; unsupported cases remain `UNKNOWN`. No `unwrap` helper is shipped. See `stdlib/README.md` and `IMPLEMENTATION.md`.

`docs/TUTORIAL.md` documents the tested install/run/verify path and distinguishes PROVEN, BREACH, and UNKNOWN. This usability work does not change EBNF, DSA solver semantics, or the closed A-D architecture packages.


## Verified Core usability phase — engineering correction, 29 December 2026

The prior current-state prose above contains stale statements that have been superseded by later code. The following is the current boundary for this phase and takes precedence over older descriptions:

- The module loader exists at `src/modules/loader.py`, is integrated into CLI `check`, `verify`, and `run`, and resolves transitive `bring` dependencies. It is not accurate to say module loading is unimplemented.
- DSA supports a bounded path-sensitive proof for one top-level match over a closed shape. This is not general shape/collection verification; nested/multiple matches and unsupported payloads still fail closed.
- DSA does not currently encode general `List<T>`, `List.len`, or symbolic list indexing. The interpreter has runtime list length/index behavior, but that does not establish a static no-out-of-bounds proof. No `safe_get` claim is made in v0.2.
- Generic `Option<T>` and `Result<T,E>` still have no runtime representation and are not advertised as executable generic standard-library types.
- The three-file discount demo is a module-loader/runtime dogfood example. Its CLI verification includes imported acts; it is not valid to describe the entry verification result as an empty report.
- `stdlib/safe_primitives.sx` contains scalar integer division examples only. Their Tier 2 status is determined by the dedicated CI acceptance tests; do not infer PASS before the matching Runner completes.
- `examples/access_control/` is an adversarial shape-match demo. The intentionally false universal authorization vow must BREACH on `Role.User`; that negative result is the expected test, not a failure of the policy implementation.

### Runner #344 — RED, preserved

Runner #344 tested commit `9e44b32602d1ec767e19c0c08e63a12965763d4d` and failed in `tests.modules.test_real_world_demo.RealWorldModuleDemoTests.test_entry_module_has_no_vacuous_proof_claim`. The test expected the entry module's verification output to be empty, but the real loader correctly linked the imported `discounted_total` act and the verifier returned a `PROVEN` report. The test expectation and accompanying README claim were wrong; the implementation's imported-act verification behavior was not the cause. The run executed 330 tests and reported one failure. This RED is retained; the corrected test now asserts that the imported act is present and PROVEN.

The following constraints remain: no EBNF, solver, or A–D architecture changes are part of this usability phase. A feature outside the current DSA fragment must be documented as a limitation, not approximated as a proof.


### Runner #345 — RED, preserved

Runner #345 tested commit `813441cdf8db17794722d85e8c445c87274500f4` and failed in `test_three_file_project_links_and_runs_from_entry_cli`: the entry demo called `authorize_admin(User)`, but that same act carried the intentionally false universal vow `result == true`. The interpreter correctly enforced the pact and rejected the runtime call with exit code 6. The test had conflated a deliberately false verifier negative-control with the executable policy path. The correction separates the executable `authorize_admin` act from `claim_every_role_is_admin`, which retains the false vow solely for Tier 2 negative testing. The runtime demo invokes only the real policy act; the verifier test invokes the negative-control act. This is a fixture/design correction; no runtime guard is weakened.


## F2-A Runtime Collections — GREEN, 29 December 2026

Runner #347 (GitHub Actions run `52477367886`) completed SUCCESS against commit `4093ad3c6f3ab43795cd0a44822b81ccc908c377`. The unified acceptance pack ran 338 tests and reported OK. New regression coverage proves that List literal length/indexing execute, negative and out-of-range indices raise `RuntimeGuardError`, and the CLI returns runtime exit code 6 for an out-of-bounds access.

This closes F2-A only. The interpreter's existing List behavior is now regression-tested; no claim is made that DSA can statically prove List indexing. F2-B remains open until symbolic List semantics, negative controls, and model-runtime counterexample replay pass CI.


### Runner #348 — RED, preserved

Runner #348 tested commit `2f3f4f82f904818834339b30e4eb4886a5f8c568` and failed because `tests/dsa/test_dsa.py::test_unsupported_fragment_is_unknown` still expected `UNKNOWN` for `tests/golden/unknown_case.sx`. That fixture has `ask items.len >= 0` and reads `items[0]`; the ask permits an empty list and does not prove `0 < items.len`. With F2-B symbolic List semantics, the correct result is BREACH with the concrete empty-list counterexample. This is a stale expected verdict exposed by the new soundness obligation, not a reason to weaken the index guard. The test expectation is corrected to assert BREACH and list length zero. Runner #348 remains RED in the audit history.


### Runner #349 — RED, preserved

Runner #349 tested commit `9461751d31dcec90daf646d15bbee4ac297e36b1` and repeated the same stale unit-test expectation as Runner #348: `unknown_case.sx` was now correctly BREACH, while the old test still expected UNKNOWN. The repeated RED is retained; the corrected expectation was committed immediately afterward.

### Runner #350 — RED, preserved

Runner #350 tested commit `a4a6c6145e30fda327f8f9d9cde4e94c9a11a9ed`. The unified acceptance pack passed, including all five new F2-B DSA List tests and the corrected BREACH expectation. The workflow then failed in the older shell-level “Positive and negative DSA golden cases” step because it still expected `unknown_case.sx` at Tier 3 to exit 5 (UNKNOWN). Under the new sound List semantics the correct result is Tier 2 BREACH, exit 4, with `list_length == 0`. The workflow expectation is being corrected to assert that concrete negative result. Runner #350 remains RED in the audit history.


### Runner #351 — RED, preserved

Runner #351 tested commit `c11b0ea1c7067c39ef23fc0791729052f9a3100a`. The unified v0.1.1 acceptance pack, dedicated F2-A runtime gate, dedicated F2-B symbolic List gate, and positive/negative DSA golden step all passed. The overall workflow then failed in the core readiness report because `src/cli/bench.py` still classified `unknown_case.sx` as UNKNOWN. The fixture is now a valid List-index safety negative control and correctly returns BREACH (empty-list counterexample). The readiness expectation is stale and must be changed to BREACH; the DSA result must not be weakened. Runner #351 remains RED in the audit history.


## F2-B Symbolic Collections — GREEN, Runner #352

Runner #352 (GitHub Actions run `52478998055`) completed SUCCESS against commit `72b169e9896582a71291b6d99f2c9af3a457eb70`. The unified acceptance pack ran 343 tests and reported OK. Dedicated F2-A Runtime Collections and F2-B Symbolic List bounds/runtime-agreement CI steps both passed. The core engineering readiness report returned `CORE ENGINEERING GATES: PASS`.

F2-B implementation:
- `List<Int>` symbolic values are a pair of non-negative mathematical length and SMT array `Int -> Int`.
- `.len` translates to the length term; indexing translates to array select.
- Each index expression has a separate safety obligation `0 <= index && index < length`, checked against pact asks and path constraints.
- Missing or insufficient guards produce BREACH with concrete index/length counterexamples.
- The DSA counterexample replay test reproduces the failing access as an interpreter `RuntimeGuardError`.
- DSA semantics version `f2-list-array-1` is included in the trust artifact metadata and proof-cache context fingerprint.

F2-B proof boundary: only immutable `List<Int>`, Int indices, and the encoded bounded expression/control-flow fragment are proven. Other List element types, nested/mutable Lists, List equality, and List-valued returns are not claimed; unsupported cases fail closed as UNKNOWN. F2-C has not yet passed CI.


### Runner #353 — RED, preserved

Runner #353 tested commit `ac99aeaec224a7407617da2db654060cdc1b73a9`. The F2-C implementation reserved the unqualified variant names `None`, `Some`, `Ok`, and `Err` globally. This broke existing user-defined `Outcome` shapes and changed established checker diagnostics for local/parameter shadowing. The unified suite reported 350 tests with 4 failures and 7 errors; in particular, the existing DSA shape-match tests using `Ok`/`Err` failed before reaching DSA. This was an assistant-authored backward-compatibility/design mistake. No Package A-D test or shape definition will be removed or rewritten. The correction uses prefixed built-in constructors (`OptionNone`, `OptionSome`, `ResultOk`, `ResultErr`) and leaves unqualified variant names available to user shapes. Runner #353 remains RED in the audit history.


### Runner #354 — RED, preserved

Runner #354 tested commit `a70f03c19cdc640a2215b999211fcf6b3758f0cf`. The F2-C runtime and DSA tests used a `match value { ... }` form that is not Shera syntax. The existing grammar uses `flow value | pattern -> arm`; the parser correctly rejected the invalid fixtures before type checking or runtime execution. This was an assistant-authored acceptance-fixture mistake, not evidence that the parser or runtime regressed. The tests are corrected to use the existing `flow` syntax; no EBNF change is made. Runner #354 remains RED in the audit history.


### Runner #355 — RED, preserved

Runner #355 tested commit `f88654fd089a230f23286476b81add5f337123fc`. The F2-C fixtures were changed from the invalid `match` statement to Shera's actual `flow` match construct, but placed the first pattern on the line after the opening `|`. The parser requires the first pattern immediately after that delimiter (for example, `flow value | OptionSome[x] -> ...`); it correctly rejected the newline-separated fixture. This is another assistant-authored fixture formatting error, not a reason to change the parser or EBNF. The fixtures are corrected in place. Runner #355 remains RED in the audit history.


### Runner #356 — RED, preserved

Runner #356 tested commit `0af2b2915d2006c4623ea0684819be0c38585143`. The parser fixtures now used valid `flow` syntax, and the unified suite narrowed to one runtime failure: `Interpreter.match_pattern()` expects shape field metadata as a list of `(field_name, field_type)` tuples, while the new built-in Option/Result helper supplied a dictionary. This is an assistant-authored runtime representation mismatch. The fix makes built-in variant metadata use the interpreter's existing tuple-list contract; checker and DSA retain their own dictionary representation. Runner #356 remains RED in the audit history.


### Runner #358 — RED, preserved

Runner #358 tested commit `5f57f3dcd4a068c2a4da5af18ab3e35dcc2029a5`. The unified acceptance suite ran 352 tests and had one failure in the new bounded-map DSA test. The test helper returned the first report from `verify_program`, which corresponds to the earlier callback act `increment`, then incorrectly asserted that the report belonged to `map_increment`. This is an acceptance-test selection defect; it does not establish a failure or success of the map proof itself. The test is corrected to select the report by act name. Runner #358 remains RED in the audit history.


### Runner #359 — GREEN

Runner #359 tested commit `8e20d73e41f414b88e38167e265190818b2d776f` and completed SUCCESS: https://github.com/karyaberkah2025/Shera/actions/runs/52483593197. The unified acceptance pack ran 352 tests and reported OK. The dedicated F2-A Runtime Collections, F2-B Symbolic List bounds/runtime agreement, F2-C Runtime Option/Result, and F2-C DSA Option/Result steps all completed successfully. The new bounded `map` runtime positive cases, callback-whitelist negative control, and DSA proof test passed. The full workflow also completed all remaining engineering, benchmark, and usability steps successfully. This closes F2-C within its documented `Option<Int>` callback whitelist; it does not close F2-D or F2 as a whole.


### Runner #360 — RED, preserved

Runner #360 tested commit `2c9cfa57f49927ffea6fce475122fbce1f5093be`. The new F2-D differential suite exposed a checker inference gap for the literal `OptionNone`: its standalone inferred type is `Option<Unknown>`, so the bounded `map` checker rejected `map[OptionNone, increment]` before DSA. The other F2-D assertions were also short-circuited by this shared checker error. This is a real, narrowly scoped type-inference gap: a bare None has no payload type, and the callback contract determines the mapped Option payload as Int. The correction accepts `Option<Unknown>` only when the source expression is exactly the reserved `OptionNone` literal; arbitrary unknown Option expressions remain rejected. Runner #360 remains RED in the audit history.


### Runner #361 — RED, preserved

Runner #361 tested commit `c92eac008a096ba48b40ed4d8f86a41075d1d1d9`. The unified suite ran 357 tests and reported one failure in the new F2-D Result differential fixture. The fixture used block-bodied `give` statements inside Result match arms, but the current bounded DSA match fragment supports expression arms (and its existing linear-statement rules do not accept `give` nested inside a match arm). The interpreter supports the runtime block form, but F2-D must use a common subset accepted by both engines. The fixture is changed to expression arms followed by a single outer `give 0`; no DSA scope or grammar expansion is made. Runner #361 remains RED in the audit history.


### Runner #362 — GREEN, F2-D negative-control strengthening remains open

Runner #362 tested commit `190947319e5299ef80826ccea96d8e94c8b22e23` and completed SUCCESS: https://github.com/karyaberkah2025/Shera/actions/runs/52484457031. The unified acceptance pack ran 357 tests and reported OK; F2-A, F2-B, F2-C Runtime, F2-C DSA, and the new F2-D differential acceptance step all passed. Concrete F2-D reports showed `map_some` and `map_none` as PROVEN with matching interpreter outputs, `List<Int>` indexing as PROVEN with matching interpreter output, and exhaustive `Result<Int,Int>` matching as PROVEN with both runtime variants executing correctly. The initial unsupported-generic checks returned UNKNOWN, but the audit found those fixtures lacked pacts, so they could return UNKNOWN merely because no proof was requested. The negative controls are strengthened to include actual pacts/vows and assert the UNKNOWN reason is not "act has no vow". F2-D is not closed until that stronger negative control passes CI.


### Runner #363 — RED, preserved

Runner #363 tested commit `8a2db4e7e516aa9fb598acd67e7d7b2f7895e4cd`. The unified suite ran 357 tests and failed two strengthened F2-D negative controls: `Option<Text>` and `Result<Int,Text>` returned PROVEN for a constant-zero act even though the payload was never read. This is valid abstraction: a proof independent of an opaque payload may still be established without modeling that payload. The test's assumption that every use of an unsupported generic instantiation must force UNKNOWN was incorrect. The control is revised so each pact actually reads the unsupported Text payload (or List<Text> element), while the interpreter executes the same fixture; those payload-dependent proofs must return UNKNOWN. Runner #363 remains RED in the audit history.


### Runner #364 — RED, preserved

Runner #364 tested commit `09e0d4096db145ff87b3435038a819d6db3703f4`. The unified suite ran 357 tests and failed two assertions only because the negative-control test's accepted reason strings omitted the actual fail-closed diagnostic `DSA match requires a closed shape scrutinee`. Both unsupported payload-dependent acts returned UNKNOWN, as required; the test rejected the wording rather than the verdict. The assertion now recognizes the explicit closed-shape limitation alongside unsupported/outside-fragment diagnostics. Runner #364 remains RED in the audit history.


### Runner #365 — GREEN; F2 closed

Runner #365 tested commit `f7c931ce0f2c2f0e8cbfdac95521fac4b3fc140b` and completed SUCCESS: https://github.com/karyaberkah2025/Shera/actions/runs/52485132209. The unified acceptance pack ran 357 tests and reported OK; the workflow's `ACCEPTANCE: PASS` and `CORE ENGINEERING GATES: PASS` checks succeeded. Dedicated F2-A, F2-B, F2-C Runtime, F2-C DSA, and F2-D acceptance steps all completed successfully. The F2-D suite ran 5 tests and recorded paired interpreter/DSA outcomes:
- `map_some`: PROVEN; interpreter returns `OptionSome[42]`.
- `map_none`: PROVEN; interpreter preserves `OptionNone`.
- `List<Int>` first-index access: PROVEN; interpreter returns 13.
- `Result<Int,Int>` exhaustive match: PROVEN; both variants execute and return 0.
- Payload-dependent `Option<Text>`, `Result<Int,Text>`, and `List<Text>` cases: UNKNOWN with explicit unsupported/closed-shape diagnostics; their interpreter fixtures execute and return false.

This closes F2-A, F2-B, F2-C, and F2-D within the exact documented bounds. It does not imply full generic functions, arbitrary collection proofs, native compilation, concurrency, or OS/game readiness. F3 remains a separate phase and is not opened by this result.


## Native authenticity and reproducibility boundary — F3-C / F3-D

The native sidecar can be authenticated with Ed25519. The build private key is
provided through `SHERA_NATIVE_SIGNING_KEY` or `build-native --signing-key`;
the runtime trust anchor is a public key supplied outside the repository through
`SHERA_NATIVE_TRUST_PUBLIC_KEY` or `exec-native --trust-key`. Strict native
execution rejects unsigned artifacts, changed binaries, changed sidecars, and
signatures from an untrusted key. The executor hashes an already-open file
descriptor, verifies the sidecar against that digest, and loads the shared
object through `/proc/self/fd/<fd>`; it does not reopen the original artifact
pathname after verification.

**Native artifact boundary — corrected 29 December 2026:** Shera emits both native shared objects (`.so`) and standalone native executables (`.exe`) for the admitted scalar ABI. The standalone executable has a `main()` entry point and is authenticated by its signed manifest. Strict execution authenticates the artifact through an already-open file descriptor and launches it via `/proc/self/fd/<fd>`. Shared-object execution authenticates and loads the shared object through the same descriptor-based boundary. Custom shapes and foreign acts remain shared-object/interpreter territory, not standalone `--exe`.

The reproducibility claim is **same-environment reproducibility only**:
repeated builds with the same compiler/toolchain identity, flags, source bytes,
relative paths, sorted inputs, and `SOURCE_DATE_EPOCH` are expected to produce
identical artifact hashes. This is **not cross-environment reproducibility**.
No claim is made that different operating systems, compiler versions, linkers,
architectures, or system libraries produce identical binaries.


## Example directory and backend contract — 29 December 2026

- `examples/native_exe/` is the standalone scalar executable set; `verified_algorithm.sx` is the current accepted example.
- `examples/interpreter/` contains interpreter-first examples such as `state_machine.sx`, which uses a custom shape.
- `examples/shared_object/` contains foreign integration examples such as `ffi_demo.sx`, which is linked with the explicit C implementation.
- Every example source is parsed, type-checked, and sent through Tier 2 verification in CI. Semantic negative controls may correctly return BREACH (exit 4) or UNKNOWN (exit 5); these are reported statuses, not silently treated as PROVEN.
- Interpreter smoke tests cover runnable acts. Type-only modules are consumed by importing examples. A foreign act without a registered interpreter host binding is expected to fail its runtime guard; the actual foreign implementation is exercised through the shared-object build and FFI acceptance tests.

## Gate B2 — Bring Mutation Gate (implementation record)

The B2 implementation adds a local module trust sidecar for every realm imported by a project build. The sidecar is generated only by the development build path using the real `src.mutate.mutate.mutation_report` engine. A strict build recomputes current mutation evidence before accepting the stored record. No hand-authored mutation-score fixture is accepted as build evidence.

| Component | Implementation status | Evidence and boundary |
|---|---|---|
| Transitive `bring` graph | Implemented | Resolved through the module loader; root-to-dependency import chains are retained. |
| Per-module trust sidecar | Implemented | Stored under `.shera/modules/` with a realm-derived opaque filename. |
| Source binding | Implemented | SHA-256 of exact module source path and bytes; strict build rejects stale evidence. |
| Canonical spec binding | Implemented | SHA-256 of `spec/SHERA-SPEC-v0.1.2.md`; missing/changed spec invalidates evidence. |
| Semantic essence binding | Implemented | Aggregate of act essence hashes; source hash also binds declarations/imports. |
| Mutation engine identity | Implemented | Explicit `MUTATION_ENGINE_VERSION`; strict build requires an exact version match. |
| Mutation corpus binding | Implemented | Hash of generated mutant identities for each act and the aggregate module corpus. |
| Mutation score provenance | Implemented | Computed by the actual mutation engine; unresolved mutants or no measurable surface are UNKNOWN. |
| Module artifact identity | Implemented | SHA-256 binds the module source/spec/essence/engine/corpus/mutation evidence record. This is a module build-evidence artifact identity, not a native binary hash. |
| Sidecar integrity | Implemented | SHA3-256 integrity digest detects edits that do not preserve the checksum. It is not a publisher authentication signature. |
| Strict mutation threshold | Implemented | `strict.policy` requires every imported module in the transitive graph to meet `mutation_score >= 0.80`. |
| Missing/stale/tampered evidence | Implemented | Missing/stale evidence is UNKNOWN; checksum/artifact mismatches fail. Diagnostics include the import chain. |
| Development build label | Implemented | Development outputs are limited to `unverified` or `verified-partial`; never `verified`. |
| Public package registry/signatures | Not implemented | B2 applies to local project modules; registry publisher identity remains future work. |
| Runner acceptance | Pending | The gate is not accepted until the exact commit's GitHub Actions run is GREEN. |

The top-level build artifact embeds validated imported-module ledger snapshots. Its existing artifact/ledger binding therefore includes those snapshots. Strict execution rechecks the top-level pair, policy, and source hashes. Sidecar SHA3 is an integrity checksum, not an authentication signature; do not describe it as protection against an attacker who can rewrite and recompute the sidecar.

## Gate B2-G1 — Native bring parity

- `shera build-native --policy=strict` now runs the same transitive imported-module ledger preflight as `shera build`, before compiler invocation, temporary output creation, or binary emission.
- Native strict preflight uses `strict.policy` and rejects missing, stale, tampered, UNKNOWN, unresolved, or below-threshold module evidence with exit code 8 and the root-to-module import chain.
- Native development builds generate module sidecars through the real mutation engine. The strict phase must be run after development evidence generation and after every source/spec change.
- The native source aggregate includes source files from the resolved transitive `bring` graph, including when the user selects only the entry file.
- Both native `manifest.json` and `ledger.json` embed imported module ledger snapshots and import chains. When a signing key is supplied, the Ed25519 signature covers the manifest snapshots.
- Native development outputs are labelled `verified-partial` (or `unverified` for Tier 1); they are never labelled `verified`.

### Remaining B2 native debt

- Strict native builds re-run mutation analysis for every imported dependency on each build; there is no mutation-evidence cache yet. This is a performance debt, not a trust bypass.
- Per-act mutation-threshold enforcement for native root acts is not yet at parity with `evaluate_policy` in `shera build`. Native strict still checks DSA semantic proof for root acts, but does not yet apply the strict policy's per-act mutation threshold to those root acts. This separate gate must be completed before a public package registry is introduced.
- These limitations are not hidden by the imported-module gate; the native binary label remains `verified-partial`.




## B1 — CLOSED; B1-G2 runtime capability accepted

B1-G2 adds an opaque host-minted `FileReadCap`, a filesystem broker rooted at the process project directory, and one registered foreign operation: UTF-8 `fs.read_text`. The broker canonicalizes the target path before checking root containment. Parent traversal and symlink escapes fail closed with runtime exit 6. No other filesystem operation is registered.

The CLI injects the capability only into the first parameter of the entry act `main`. It does not inject into a non-entry act. A downstream act receives the capability only when the caller explicitly forwards its capability parameter. If `main` has no capability parameter, no capability is injected. JSON-shaped values cannot satisfy the runtime capability type; JSON forgery against the entry or a non-entry capability parameter is rejected.

**Same-commit acceptance evidence:**
- PR #25 head commit `51ba6b911ece179d77c33e842973dd2213bc509d`: Runner #455, GitHub Actions run [52577066886](https://github.com/karyaberkah2025/Shera/actions/runs/52577066886), GREEN.
- Merged main commit `54732a04e4b3aab1fb4b36f18c34fe0d5819abb4`: Runner #456, GitHub Actions run [52577451398](https://github.com/karyaberkah2025/Shera/actions/runs/52577451398), GREEN.
- On Runner #455, B1 capability checker acceptance, B1-G2 runtime filesystem capability acceptance, unified v0.1.1 acceptance, and the complete CI workflow all passed.
- Runtime acceptance covers two distinct file reads using one capability (including explicit downstream forwarding), no injection without a capability parameter, parent traversal rejection, symlink escape rejection, entry JSON forgery rejection, and non-entry JSON forgery rejection.

B1 is CLOSED against owner acceptance criteria with #455/#456 evidence. B3 is CLOSED for the admitted scope with #491/#492 evidence and identical tested/merged tree. B1 filesystem authority remains limited to project-root read_text.


## Strategic architecture decisions — Blueprint v0.3 (30 December 2026)

The adopted roadmap and normative design boundaries are recorded in [docs/BLUEPRINT.md](docs/BLUEPRINT.md). These decisions are not implementation evidence and do not close any gate.

- Identity: trust is treated as a resource carried by content-addressed attestations across development, build/distribution, and execution. Re-verifiable evidence is bound to source tree, dependency graph, compiler/toolchain, spec, DSA/solver semantics, mutation evidence, target, policy, and artifact digest.
- Stale evidence: changed bound inputs make dependent evidence STALE and invalidate derived cache entries. Cache deletion must not erase append-only ledger/audit history. A deployed loader cannot inspect source files that are not present; source drift is detected during rebuild/re-verification, while the loader authenticates artifact bytes and available signed attestation/policy identities.
- Trust Constraint Graph: UNKNOWN propagates under strict policy; an explicit permitted assumption remains ASSUMED/UNKNOWN and never becomes PROVEN. WEAK evidence below policy threshold is a hard strict-mode rejection. Required capabilities are accumulated transitively and must be authorized at the application boundary. No averaging/scalar score.
- Capability ergonomics: effect summaries may be inferred for diagnostics, but B1 host-minted capability values and explicit forwarding rules remain binding. No ambient authority or silent capability minting is introduced.
- E1-A: Text uses valid UTF-8 with byte-wise length/equality/concatenation/contains semantics. Z3 is verification-only and must preserve the runtime byte semantics; unsupported or timed-out obligations remain UNKNOWN. No EBNF change.
- Deferred: direct LLVM integration, early production concurrency, crypto claims without constant-time analysis, and public registry before attestation prerequisites.

The baseline for this blueprint is main commit 8855ff2944cfcb841c0ee4588ab0a2e549739cae. Roadmap entries remain NOT IMPLEMENTED until code and same-commit acceptance evidence establish otherwise.

### Runner #503 — RED, preserved (30 December 2026)

- Exact tested commit: `992e9752f0524d3e0171c44231689d5c728c855f`; [GitHub Actions run #503](https://github.com/karyaberkah2025/Shera/actions/runs/52705178555).
- The first three acceptance steps (B3, B1, B1-G2) passed. The unified v0.1.1 acceptance pack ran 470 tests and stopped on one error; E1-A's dedicated CI step was skipped and **not executed**.
- The remaining failure was an assistant-authored incomplete fixture migration: one assertion still referenced the old unqualified `DSA_SEMANTICS` symbol after its import was aliased to `CURRENT_DSA_SEMANTICS`. The assertion now uses `self.DSA_SEMANTICS`, which resolves to the active DSA semantics identity.
- Runner #503 remains RED in the historical record; no E1-A pass is inferred from it.


### Runner #515 — RED, preserved (30 December 2026)

- Exact tested archive PR head: `ccfab480f962d5e97b7534211fc9c060a315bdab`; [GitHub Actions run #515](https://github.com/karyaberkah2025/Shera/actions/runs/52712954221).
- The workflow reached the unified acceptance pack; 476 tests ran and one error occurred. The failing case was `test_h2_repo_file_domains_and_every_sx_source_parse` because it attempted to parse the preserved historical source `history/web_tasks_7b69d3ea/examples/web_tasks/main.sx` using the current parser.
- Root cause: the hygiene test treated archived historical `.sx` snapshots as active source inputs. The archive intentionally preserves pre-current-language syntax byte-for-byte and must not be rewritten to satisfy the current parser.
- Corrective action: scope the active-source parser scan to tracked `.sx` files outside `history/`; retain the historical files and their original blob identities unchanged. This is a test-domain correction, not a parser or archived-source change.
- Runner #515 remains RED; no GREEN is inferred from it.


### Runner #516 — RED, preserved (30 December 2026)

- Exact tested archive PR head: `5b0ae584a5f1d55af90148be866176536687ad50`; [GitHub Actions run #516](https://github.com/karyaberkah2025/Shera/actions/runs/52713313320).
- The active-source hygiene test was corrected and the unified v0.1.1 acceptance pack passed. The later `Interpreter, SGR, mutation, ledger and build` workflow step failed when `shera mutate --suggest` scanned `history/web_tasks_7b69d3ea/examples/web_tasks/main.sx` through the default `project_files()` discovery path; the current parser rejected that historical syntax.
- Root cause: the CLI's general project-file discovery also treated archived `.sx` snapshots as active project sources. Excluding history only from the hygiene test was insufficient.
- Corrective action: exclude the `history/` tree from `project_files()` and add a regression asserting historical `.sx` files never enter active project discovery. The archive blob objects remain unchanged.
- Runner #516 remains RED; no GREEN is inferred from its passing earlier steps.


## R1 — Historical Task Manager preservation (30 December 2026)

- Recovered source commit [7b69d3eaa1698aa9541ff6265b1860441229cd6f](https://github.com/karyaberkah2025/Shera/commit/7b69d3eaa1698aa9541ff6265b1860441229cd6f), dated 2026-12-28T16:01:39Z.
- Preserved all 12 changed file blobs under `history/web_tasks_7b69d3ea/` without rewriting their blob contents. `PROVENANCE.md` records each original blob SHA. The source commit is unsigned.
- PR #32 merged as `5f99dbff5d1a0da2f0435e85e4ba9d477cee5ec5`. PR Runner #517 [GREEN, 53/53](https://github.com/karyaberkah2025/Shera/actions/runs/52713725697); post-merge Runner #518 [GREEN, 53/53](https://github.com/karyaberkah2025/Shera/actions/runs/52714012229).
- The archive is excluded from active project discovery and active-source syntax hygiene. It is not wired into the CLI/runtime/CI as a runnable feature. Historical `--web` used a pre-B1 host registry and is not evidence of strict capability compliance.
- Owner decision: modern Task Manager replaces config validator/file processor as the E3 flagship candidate, gated on E1-B/E1-C.

## E1-B — FileWriteCap implementation candidate

- Added a separate host-minted FileWriteCap and scoped UTF-8 `write_text` broker operation. The intended boundary is a maximum 1 MiB write, no traversal/symlink following, existing directories only, regular-file destination only, and atomic same-directory replacement.
- Entry bootstrap accepts unique leading FileReadCap/FileWriteCap parameters only on `main`; the capability objects are injected by the host and forwarded explicitly. JSON forgery and non-entry bootstrap are denied.
- E1-B CLOSED for the bounded scope on commit `3eb87a031b97209e3511be218003181faca888ed`; [Runner #521](https://github.com/karyaberkah2025/Shera/actions/runs/52716202565) completed successfully (54/54 job steps; no failed steps). The dedicated suite passed all 12 tests, including UTF-8 byte bounds, symlink/traversal denial, atomic replacement cleanup, cross-broker/JSON forgery rejection, explicit forwarding, and simultaneous read/write capability injection.


### Runner #519 — RED, preserved (30 December 2026)

- Exact tested E1-B candidate commit: `34fc6253dd40a387b0363c9c64c5f4c8cfe1c070`; [GitHub Actions run #519](https://github.com/karyaberkah2025/Shera/actions/runs/52715641605).
- The existing B1-G2 runtime acceptance step failed five CLI tests before runtime dispatch. The static checker required every capability type with effect `IO` on every act declaring `touch [IO]`; adding FileWriteCap therefore made read_text require FileWriteCap and write_text require FileReadCap.
- Root cause: capability authorization was keyed only by broad effect name, not by the specific foreign host binding. Two distinct capabilities legitimately share the IO effect.
- Corrective action: bind each policy capability to its exact foreign binding (`fs.read_text` or `fs.write_text`) and require the matching capability type only on that foreign act. User acts continue to forward capability values explicitly through typed parameters; generic IO effects alone no longer imply unrelated filesystem authority.
- Runner #519 remains RED; no E1-B acceptance is inferred from the other passing steps.


## Owner correction — E3 flagship selection (30 December 2026)

The historical web application at commit `7b69d3eaa1698aa9541ff6265b1860441229cd6f` is the Task Manager vertical slice. It was recovered and preserved as an archive; its historical success is not erased by later removal. The owner has explicitly said not to assume that Task Manager is the professional E3 flagship and has requested a more professional application. The exact replacement product has not yet been specified, so E3 product selection is OPEN. No alternative product is invented in this record. The historical Task Manager remains evidence only and is not reconnected to the active runtime.

## E1-C design status — OPEN

The E1-C ABI/lifetime contract is recorded in `docs/E1C-TEXT-ABI.md`. This is a design baseline, not implementation or acceptance evidence. No native/WASM Text parity or E1-C closure is claimed on this documentation commit.


## E1-C ABI safety refinement — 2026-12-30

The owner selected **Shera Secure State Validator (SSSV)** as the E3 professional flagship direction. SSSV is a planned application, not an implemented or accepted product: it is intended to validate untrusted state/configuration/build-manifest inputs against Shera pact invariants, write only validated output through explicit filesystem capabilities, and retain auditable verification evidence. Its parser, threat model, file format, quarantine policy, ledger schema, and acceptance tests still require a separate E3 design.

E1-C remains **implementation OPEN**. The ABI design now requires every arena Text materialization to reserve checked `len + 1` bytes, copy the exact payload, and write a trailing NUL at offset `len`. This sentinel is excluded from Shera's logical byte length and all Text operations. The pointer-plus-length pair remains authoritative. The sentinel does not make embedded-NUL payloads safe for arbitrary C string APIs; such APIs must be avoided for those payloads or guarded by an explicit embedded-NUL policy. No native/WASM implementation or E1-C acceptance is claimed by this documentation update.


## E1-C implementation checkpoint — 2026-12-30

A first runtime-contract implementation is present on `feat/e1c-text-abi`: interpreter Text allocations are charged to a per-top-level-call 1 MiB budget with len+1/NUL accounting; invalid UTF-8 and arena exhaustion have stable categories; a reusable arena/view helper checks expiry after reset; and a WASM32 memory-snapshot helper validates ptr+len bounds and UTF-8. These changes are groundwork only. Native C Text lowering and host marshaling, WASM module Text execution integration, and the complete interpreter/native/WASM acceptance matrix have NOT been implemented or verified. E1-C remains OPEN.


The E1-C branch now contains a direct Text lowering subset and host ABI wiring in addition to the interpreter arena. The ABI flattens each Text input to ptr+len and uses status/out-parameters; the native host validates arena-owned results and copies them, while the WASM host uses linear-memory scratch offsets and copies the returned bytes. Supported lowering is deliberately narrow (all parameters Text; return Text/Bool/Int; single give expression). Mixed types, effects, foreign calls, local bindings/control-flow, and aggregate Text remain rejected. Native/WASM compilation and full Runner acceptance are still required; no GREEN or closure is claimed.


The E1-C ABI version is separate from the existing scalar lowering identity: Text artifacts carry e1c-text-ptr-len-arena-v1 in their generated C and per-act signed manifest metadata; scalar artifacts retain f3-a2-dsa-parity-c-v2. This preserves existing scalar proof identities while making Text ABI changes independently versioned.


Native arena isolation is implemented as thread-local storage per loaded library image (one 1 MiB arena per calling thread); the host copies returned Text on the same thread before returning. WASM uses per-module-instance linear memory. This prevents concurrent native calls from racing on one arena and gives a borrowed view a lifetime no shorter than the documented same-thread next-call boundary.


## E3 SSSV Phase 1 — bounded prototype (implementation in progress)

The initial Shera Secure State Validator prototype is limited to a three-field UTF-8 key/value fixture format (gold, inventory, player_name). It is not a general JSON parser and is not a production-ready ingestion service. The SaveState form and validate_state pact express non-negative gold, inventory length at most 32, and player-name UTF-8 byte length from 1 through 64. The host uses the existing FileReadCap/FileWriteCap brokers, a bounded parser behind explicit foreign bindings, per-input Z3 proof specialization, and quarantine records. Strict source authentication and build-pinned fixture hashes are distinct checks; the strict loader does not directly hash arbitrary data files. E3 Phase 1 is not CLOSED until the same-commit E2E suite and full Runner acceptance are GREEN.

## SSSV Phase 2 — documented prototype limitation

SSSV Phase 2 Prototype Limitation: Even with host-side structural parsing and radical simplification, the current DSA fragment leaves residual UNKNOWN mutants in specific Text/Result patterns. This is a documented boundary of the current verifier. The prototype is merged as a 'Bounded Prototype with Documented Limits'.


## SSSV Phase 4-C — ASK trust boundary and E2E quarantine (2026-12-31)

Security finding: CLI PROVEN builds previously elided ASK domain guards (latent fail-closed defect surfaced by Phase 4-C); ASK is now never elided; VOW-only elision remains.

The defect existed in both scalar lowering (src/lower/lower.py) and parity/aggregate lowering (src/lower/parity.py): ASK emission was conditional on not elide_guards. This allowed a PROVEN CLI build to remove the runtime precondition that constrained untrusted host input. DSA evidence about the act body/vows does not authorize removing this input trust boundary. Both emitters now always emit ASK checks; elide_guards controls VOW checks only.

Because generated-code behavior is proof-bound, LOWERING_SEMANTICS was advanced from f3-a2-dsa-parity-c-v2 to f3-a2-dsa-parity-c-v3. require_native_semantic_proof and require_int_range_proof bind validation to the lowering identity; stale evidence for the prior emission semantics must not be reused. The CLI elide_guards decision rule itself was not changed. The Phase 4-C v2 DSA certificate correction, clang initialization, and signed-WASM tamper test were preserved.

### Phase 4-C Runner history — RED results preserved

- Runner #699, commit 44ff7a9b88d20de34d69acdc45344f3e3fa264a1, remains RED. The two Trap not raised failures were caused by ASK guard elision in CLI-built WASM output. This is the security defect Phase 4-C surfaced, not a harness failure.
- Runner #700 remains RED. Test defects: missing verify_native_semantics import and an overly literal C-expression assertion. No production assertion was weakened.
- Runner #701 remains RED. The scalar regression counted generic panic helpers outside the generated act body. The assertion was scoped to the act body while retaining the requirement for exactly the ASK guard and no VOW guard.
- Runner #702 remains RED. The test used a literal escaped-newline delimiter instead of the generated C function terminator. The delimiter was corrected.

### Phase 4-C acceptance evidence

Runner #703 tested commit 93187345d1774bd4013c271d5bed9fb45ddd7310 and completed with conclusion SUCCESS (GitHub Actions run ID 53003310616). The unified acceptance pack reported Ran 568 tests in 32.180s and OK. The dedicated Phase 4-C tests passed, including the unchanged interpreter/native/WASM ASK-breach assertions for balance=-1 and balance=1000; the new scalar PROVEN regression passed and confirmed that ASK remains emitted while VOW may be elided.

SSSV Phase 4-C is accepted within the tested scope only. Phase 4-D concurrency/GC/lifetime stress, host parser fuzzing, and the Breach Hunter campaign remain OPEN. No broader SSSV production-readiness claim is made by this acceptance.


## SSSV Phase 4-D — Breach Hunter host-boundary campaign (2027-01-01)

Accepted within the tested scope. Code/test commit `0ce018eaff7800ab3f8f8d8f42046a33bfb459e1` passed GitHub Actions Runner #720 (run ID `53009290168`, conclusion SUCCESS). The dedicated campaign uses fixed seeds 20270101–20270106 and deterministic seed/index reproduction. Phase 4-D calls the same `parse_host_integer` helper exercised by the Phase 3 host-normalization acceptance test.

Coverage: 100 malformed host-integer cases rejected before dispatch (with the Phase 3 ASCII-whitespace compatibility control preserved); 100 out-of-domain Int values across Interpreter/native/WASM; 100 FileReadCap traversal variants, 20 symlink escapes, 20 JSON-shaped forgeries; one capability replay plus 100 forged/bool handles, producing 101 DENIED events and one legitimate RETURNED event with exact existing reasons and ledger recording; 100 signed-WASM byte mutations rejected as NativeAuthenticationError before module instantiation; Text ABI categories 1–4 including a real WASM ASK breach returning PACT_GUARD_BREACH. No out-of-root read or unexpected process death was observed. The unified acceptance pack reported 574 tests, 27.182s, OK; the dedicated six-test campaign reported 1.041s and OK. the dedicated Phase 4-D step was GREEN.

### Phase 4-D Runner history — RED preserved

- Runner #706, commit `faefa179bedaa7bc3f6fb0a440cb78c5e80290f7`, RED: test corpus path generator sometimes resolved to a nonexistent path outside the temp root, producing FileNotFoundError instead of the targeted scope-escape PermissionError; ledger assertion mistakenly required the initial legitimate RETURNED event to be DENIED.
- Runner #707, commit `3a590d8e98ba5ca0d120af97f6a21376521826b5`, RED: traversal corpus passed; remaining failure was the same incorrect ledger assertion.
- Runner #714, commit `69712ea232db37e7c4e51211e7554143ff377037`, RED: the shared host parser's whitespace strip set was double-escaped, so the existing ASCII-whitespace control raised ValueError in both Phase 3 and Phase 4-D. The string literal was corrected to the intended Python escapes; assertions remained unchanged.
- Test-only corrections: constrain generated traversal variants to an existing outside target; distinguish the initial RETURNED event from subsequent DENIED attempts; exclude all minted handles from the deterministic forged-handle corpus to eliminate collision flakiness. Assertions were not weakened.
- Runner #708 and #709 validated intermediate test corrections; Runner #710 validated the Text ABI status-4 campaign; Runner #715 validated the shared Phase 3/4-D host parser; Runner #718 validated Phase 4-C sharing that helper; Runner #720 validated the final campaign tree and exact broker event counts. No product defect was demonstrated, so no production code was changed.

Concurrency/GC/lifetime stress and broader production host-parser integration remain OPEN. This result is not a blanket production-readiness certification.


## P3 — Merkle-backed proof-carrying native artifacts (2027-01-01)

P3 implements schema-v2 proof-carrying native manifests. The native producer now embeds a project-shaped \`audit_chain\` with act verdict, obligations, mutation score/unknown evidence, source hash, DSA semantics, and transitive module summary. Native act records carry their realm so evidence is joined by exact \`realm.act\` identity. Transitive module leaves hash the canonical embedded sidecar ledger payload; the surrounding wrapper and import-chain metadata remain covered by the Ed25519-signed manifest.

The proof object uses the existing \`canonical_native_json\` serialization and SHA-256. Act leaves are sorted by \`realm.act\`; module leaves use \`module:realm\`. Merkle parent nodes hash the concatenation of two raw 32-byte child hashes. An odd final node is duplicated at each level. \`proof_leaves\` and \`proof_root\` are inserted before Ed25519 signing. The shared \`verify_native_manifest\` verifier now requires schema version 2 and recomputes the embedded evidence leaves and root after signature verification. Native shared-object, executable, and WASM execution all pass through this verifier before loading/instantiation. Missing proof fields, inconsistent evidence, or mismatched leaves/root are fail-closed \`NativeAuthenticationError\` conditions. Schema-v1 artifacts are intentionally not accepted as proven; rebuild and re-sign them.

P3 acceptance evidence: commit \`1659fba9529107d951196e708a18423789cc3444\`, [Runner #732](https://github.com/karyaberkah2025/Shera/actions/runs/53014067439), GitHub Actions API conclusion **SUCCESS**. The full regression discovery step reported \`Ran 580 tests in 36.569s\` and \`OK\`. The dedicated P3 step reported all six tests \`ok\`, \`Ran 6 tests in 0.604s\`, and \`OK\`. Existing B3, SSSV Phase 4-C/4-D, F3 authenticity, and strict-loader acceptance steps also passed in the same workflow run.

### P3 Runner history — RED preserved

- Runner #723, tested head \`1487183f5e4063de6ecac5b5fd443cd0f4d1ec07\`, RED: \`KeyError: 'signature'\` in T1 because the test expected \`verify_native_manifest\` to return the signature envelope. The verifier correctly returns the authenticated payload without the envelope. The test was corrected to inspect the signed manifest envelope separately and assert the verifier's returned schema.
- Runner #724 and #725, tested heads \`036613b3a27d7e3827fd0a4dc720f029d6f09316\` and \`15acbdc35d40fe344a8105a1cc7f3ba215fea3f8\`, RED: the same T1 assertion remained in those in-flight revisions; #725 also exposed T4's overly narrow expected error. Once source identity consistency was added, the verifier correctly rejected the inconsistent audit/source hash before reaching leaf-set comparison.
- Runner #726, tested head \`15162a4968c1aa1918aa9f99593a5dc758d70f7b\`, RED: T1 was corrected; T4 still expected only a leaf-set mismatch while the fixture changed the audit hash but not the manifest's \`shera_source_files_hash\`. The fixture now models a second internally consistent source identity while replaying the old leaves, isolating the intended Merkle mismatch.
- Subsequent evidence-driven refinements: module leaves hash only the canonical sidecar ledger payload (not its wrapper); tests assert this exact digest; verifier additionally checks native/audit verdict agreement and audit-chain/module-ledger summary consistency. No assertion, mutation threshold, trust budget, or SSSV fixture was weakened.

At the P3 stage, per-act inclusion certificates were **OPEN**. P3.1 closes that item within the membership/authenticity scope described below; it does not claim independent mathematical DSA/Z3 re-verification.


## P3.1 — per-act Merkle inclusion certificates and offline verification (2027-01-01)

P3.1 implements the previously OPEN per-act inclusion certificate capability and offline third-party verification. It preserves schema version 2, the P3 leaf format, the existing full-set Merkle root, and the loader verification order.

The producer adds an optional \`proof_root_statement\` before the primary manifest signature. Its exact statement fields are \`schema_version\`, \`proof_root\`, \`source_files_hash\`, \`dsa_semantics\`, and \`lowering_semantics\`. The statement is signed over \`canonical_native_json(statement)\` using the same Ed25519 signing key as the primary manifest. Its \`key_id\` is SHA-256 of \`_raw_public_key\`. Ed25519 determinism is covered by a rebuild test, and the root-statement key ID is asserted equal to the manifest signature key ID.

Schema-v2 artifacts created before P3.1 may omit \`proof_root_statement\` and remain valid. When present, the statement is mandatory-to-verify: malformed structure, untrusted key, invalid signature, root mismatch, or build-identity mismatch raises \`NativeAuthenticationError\`. The loader does not silently ignore a broken statement.

Standalone certificates cover both \`realm.act\` leaves and \`module:realm\` leaves. In addition to the P3 reference fields, certificates carry \`leaf_payload\`: the canonical act proof preimage or canonical module sidecar ledger payload. This is a deliberate identity-binding safeguard. The offline verifier recomputes its SHA-256 and checks that its embedded act/module identity equals the certificate \`key\`; therefore a valid Merkle hash cannot be relabelled as a different act. It then verifies the signed root statement and folds the path with SHA-256(left bytes || right bytes). Odd-width duplication and single-leaf empty paths are covered. Empty trees cannot issue certificates.

The new CLI commands are:
- \`shera verify-artifact PATH --trust-key KEY [--act NAME|realm.act] [--emit-proof FILE]\`
- \`shera verify-proof FILE --trust-key KEY\`

Artifact verification reads the artifact through a no-follow, close-on-exec regular-file descriptor, verifies the full signed P3 manifest and artifact digest, and never executes the artifact. The dedicated test patches \`ctypes.CDLL\`, \`subprocess.run\`, and \`wasmtime.Module\` to raise if called. Standalone proof verification requires only the certificate and trust key, not the manifest, artifact, or audit chain. Ambiguous unqualified act names fail closed.

The claim is limited to Merkle membership and root authenticity. It is not a mathematical DSA/PCC re-verification and does not re-run Z3; that remains a separate P4 scope.

### P3.1 acceptance evidence

Final documentation-and-code commit \`872fd453e8111d3a528b938047a3aca36f3ccab3\` passed GitHub Actions Runner #750 (run ID \`53019975398\`, API conclusion **SUCCESS**). The dedicated P3.1 step reported \`Ran 15 tests in 0.535s\` and \`OK\`. Full regression discovery reported \`Ran 595 tests in 33.639s\` and \`OK\`, then repeated with \`Ran 595 tests in 31.994s\` and \`OK\`. The P3 step and all existing CI validation steps in that workflow also passed.

### P3.1 RED history — preserved

- Runner #736 (run ID \`53018782353\`, tested head \`4c76cdfc1f209d6d044f672ddc92c56c12d8c445\`) — raw failure: \`AssertionError: [] is not true\` at \`self.assertTrue(certificate["path"])\`; \`Ran 590 tests in 35.108s\`; \`FAILED (failures=1)\`. Diagnosis: the selected example artifact had one leaf, for which an empty path is correct. Fix: test path tampering against a synthetic two-leaf tree; preserve the single-leaf empty-path acceptance.
- Runner #737 (run ID \`53018820742\`, tested head \`b09b7f6dde16b6a88de6baa63503bbcc22af384d\`) — same raw assertion \`AssertionError: [] is not true\`; \`Ran 592 tests in 26.027s\`; \`FAILED (failures=1)\`. Same diagnosis and measured test-fixture correction.
- Runner #738 (run ID \`53018869896\`, tested head \`313233c4417d3a29856e5af106a8c96147a42b57\`) — same raw assertion \`AssertionError: [] is not true\`; \`Ran 592 tests in 32.558s\`; \`FAILED (failures=1)\`. Same diagnosis; the two-leaf path fixture was corrected.
- Runner #739 (run ID \`53018916008\`, tested head \`7ce1d27a90ac2f58c136042f8ca5409b4993745e\`) — same raw assertion \`AssertionError: [] is not true\`; \`Ran 593 tests in 28.024s\`; \`FAILED (failures=1)\`. Same diagnosis; no production assertion or security gate was weakened.
- Runner #741 (run ID \`53019129049\`, tested head \`c6236a008b91d69f05c4bca9244608ac81af36a8\`) — raw error: \`NativeAuthenticationError: inclusion certificate act key does not match leaf payload\` in \`test_i6_odd_width_and_single_leaf_paths_verify\`; \`Ran 594 tests in 25.750s\`; \`FAILED (errors=1)\`. Diagnosis: synthetic test payloads did not contain the realm/act identity now required by the verifier. Fix: include canonical identity in each synthetic leaf payload and compute the leaf hash from that payload. The verifier's identity-binding check was retained.

Subsequent Runner #742–#749 revisions passed the P3.1 acceptance step; Runner #749 is the final code-and-full-suite evidence above. No DSA, lowering, emitter, broker, or SSSV fixture was modified. No assertion, mutation gate, or trust budget was weakened.


## P4.0 — Re-checkable Obligation Evidence (2027-01-01)

P4.0 adds an on-demand mathematical recheck tier for native proof-carrying artifacts. The producer exports deterministic SMT-LIB2 counterexample queries from the **same Z3 ASTs used by the DSA encoder**. It does not reconstruct a second formula from human-readable obligation expressions. The signed schema-v2 manifest adds the top-level `obligation_queries` array before signing; each act's `obligation_digest` binds its audit obligation records and query records. P3.1 certificate generation and verification use the same expanded digest helper. Schema version and required loader fields are unchanged; legacy schema-v2 artifacts without the additive field retain their old digest calculation.

`shera recheck-artifact PATH --trust-key KEY` verifies the complete signed manifest and artifact digest before starting solver work. It then re-solves the embedded query for each `PROVEN` obligation in a fresh Z3 context and solver. Exit 4 means SAT/counterexample, exit 5 means UNKNOWN/timeout/solver unavailable/original UNKNOWN, and exit 8 means audit or digest mismatch. The total recheck budget is 8 seconds. The regular loader remains solver-free and unchanged; recheck is a deeper, on-demand tier.

The aggregate act query captures the actual DSA assumptions and negated proof goals, including asks, relevant domain and branch conditions, result equalities, and safety checks. Infeasible match-path constraints are captured as counterexample candidates, so a path omitted from symbolic execution must remain infeasible under recheck. Native integer range checks use the same encoder family and their own audit identity. Query capture is opt-in for native manifest production; ordinary DSA verification does not export query payloads.

### P4.0 acceptance evidence

The final code commit for P4.0 was `53657ff826884e2273f8320e86e97abdb006fc02`, validated by GitHub Actions Runner #757 (run ID `53102057027`, API conclusion **SUCCESS**). The dedicated P4.0 step reported the six R1–R6 tests plus the additional match-path test:

```text
test_r1_valid_artifact_rechecks_every_proven_obligation ... ok
test_r2_signed_unknown_to_proven_flip_is_caught_by_sat_counterexample ... ok
test_r3_tampered_smt2_fails_audit_before_solver ... ok
test_r4_unknown_verdict_remains_unknown_and_is_not_promoted ... ok
test_r5_obligation_queries_are_deterministic_across_rebuilds ... ok
test_r6_recheck_never_loads_or_executes_the_artifact ... ok
test_recheck_query_retains_unsatisfiable_match_path_constraints ... ok
Ran 7 tests in 0.749s
```

The R1 fixture contained one PROVEN aggregate act-contract obligation for an act with two vows. The measured recheck time was `18.7 ms`, below the asserted 10-second limit. The same Runner's complete v0.1.1 unit suite reported `Ran 602 tests in 31.174s` and `OK`. The P3, P3.1, and P4.0 acceptance steps, the cross-layer adversarial trust trial, subsequent integration/compatibility checks, and the complete `validate` job all concluded successfully. M2 archival diagnostics were also successful and non-blocking.

### P4.0 RED history — preserved

- **Runner #753**, run ID `53100820955`, tested commit `420f1454acf73efd34580ada1a8905ac56c1185f`, RED. Raw log:
  ```text
  ERROR: test_r1_valid_artifact_rechecks_every_proven_obligation
    File "src/cli/main.py", line 2134, in cmd_recheck_artifact
      remaining_ms = int((deadline - time.monotonic()) * 1000)
  NameError: name 'deadline' is not defined

  ERROR: test_r2_signed_unknown_to_proven_flip_is_caught_by_sat_counterexample
    ... same NameError: name 'deadline' is not defined

  ERROR: test_r6_recheck_never_loads_or_executes_the_artifact
    ... same NameError: name 'deadline' is not defined

  Ran 601 tests in 35.058s
  FAILED (errors=3)
  ```
  Diagnosis: the 8-second deadline was referenced in the recheck loop but had not been initialized in the committed `cmd_recheck_artifact` try block. Fix: initialize `deadline = time.monotonic() + 8.0` before trust-key and file validation in that same block. The fix was commit `aa72d80a933efbaa0c36bbe333394719e5a13d32`. Runner #754 then completed with API conclusion **SUCCESS**.

- **Runner #756**, run ID `53101831254`, tested commit `5c795e81fa91c27cec42ba69100cf2d3d25dd7ab`, RED. Raw log:
  ```text
  ERROR: test_recheck_query_retains_unsatisfiable_match_path_constraints
  Traceback (most recent call last):
    File "tests/ledger/test_recheck_artifact.py", line 239, in test_recheck_query_retains_unsatisfiable_match_path_constraints
      SMTEncoder._path_feasibility(encoder, [impossible_path]),
    File "src/dsa/solver.py", line 917, in _path_feasibility
      self.ctx,solver,constraints+self.text_order_constraints,self.backend.mk_true(self.ctx),[],
  AttributeError: 'SMTEncoder' object has no attribute 'text_order_constraints'

  Ran 602 tests in 26.896s
  FAILED (errors=1)
  ```
  Diagnosis: the targeted test constructed a minimal encoder with `__new__`, bypassing the normal constructor that initializes `text_order_constraints`. Fix: initialize `encoder.text_order_constraints = []` in the test fixture. The path-UNSAT assertion and query recheck were retained; no solver behavior or acceptance gate was weakened. The fix was commit `53657ff826884e2273f8320e86e97abdb006fc02`. Runner #757 completed with API conclusion **SUCCESS**.

### Explicit trust limits

Z3 remains in the trusted computing base. P4.0 re-solves the query independently but does not check an LFSC proof object; a small proof-object checker remains future research and **OPEN**. Recheck verifies the verdict relative to the embedded query; the query/source correspondence remains anchored by the signed `source_files_hash` and source audit, not independently re-derived during recheck. A signer who maliciously rebuilds all evidence consistently represents a full signing-key compromise and is outside scope. R6 primes the Z3 runtime before forbidding `ctypes.CDLL`; it demonstrates that the artifact itself is not loaded or executed, not that the native Z3 solver is outside the TCB.

No lowering, emitter, broker, or SSSV fixture was changed. No assertion, mutation gate, trust budget, or UNKNOWN/PROVEN rule was weakened.


## P5 — SSSV Production Host Adapter + Reference Web Demo (2027-01-01)

P5 integrates the checked-in SSSV Phase 3 integer/boolean validator into a reference host application. Product host parsing now lives in `src/host/sssv_adapter.py`; Phase 3, Phase 4-C and Phase 4-D harnesses import that single parser. The Phase 4-D malformed integer corpus is factored into a shared deterministic test helper, retaining its original seed, malformed input set, random generation and ASCII-whitespace compatibility control.

`SSSVHostValidator` normalizes the host input before dispatch and calls the existing `execute_authenticated_wasm_fd` function. It does not add a second WASM executor or fall back to an interpreter. Authentication failures propagate as errors. Existing runtime guard failures and WASM traps become `QUARANTINED`; host parsing failures become `REJECTED_HOST`; authenticated `Result<Int,Int>` values become `VALIDATED`.

The existing authenticated WASM executor was extended to support the exact Phase 4-B `Result<Int,Int>` sret and multi-value ABI layouts and signed Int argument values required by the checked-in fixture. This is a runtime adapter/decoder change in the existing authenticated path only. No compiler, DSA, lowering, broker implementation, or SSSV source fixture was changed.

The standard-library WSGI reference demo in `examples/sssv_web_demo/` exposes `POST /validate`: REJECTED_HOST maps to HTTP 400, QUARANTINED to HTTP 422 without state commit, and VALIDATED to HTTP 200. The pure request handler returns proposed state without mutating caller state; the WSGI wrapper commits only a VALIDATED ResultOk. Authentication failures are errors and have no fallback path.

### P5 RED history — preserved

- **Runner #760**, run ID `53104903822`, tested commit `cf09f11f2a8f006c32cc093178e93cf08267b734`, RED. Raw failure from the unified v0.1.1 unit suite:
  ```text
  ERROR: setUpClass (host.test_sssv_host_adapter.SSSVHostAdapterTests)
  Traceback (most recent call last):
    File "/home/runner/work/Shera/Shera/tests/host/test_sssv_host_adapter.py", line 77, in setUpClass
      raise AssertionError(
  AssertionError: strict signed WASM build failed (8)
  stdout:

  stderr:
  {
    "status": "POLICY_REJECTED",
    "policy": "sssv-phase3-integer-boolean",
    "failures": [
      {
        "module": "examples.sssv_phase3.strict_ledger",
        "import_chain": "examples.sssv_phase3.main -> examples.sssv_phase3.strict_ledger",
        "reason": "UNKNOWN: module trust ledger is missing: /home/runner/work/Shera/Shera/.shera/modules/d0f99a8afa3a03dc5b9d26ae8beead4f195fa7431d5ae9dd3657964badef54b1.ledger.json"
      }
    ],
    "summary": "Native build ditolak: bukti mutation untuk graf bring tidak valid.",
    "artifact_emitted": false
  }

  Ran 602 tests in 25.813s
  FAILED (errors=1)
  ```
  Diagnosis: the P5 test attempted a strict native/WASM build of `examples/sssv_phase3/main.sx` in the repository checkout without first creating the bring module trust ledger for `examples.sssv_phase3.strict_ledger`. The existing strict bring-mutation gate correctly rejected the build and emitted no artifact. This was a P5 test setup/order defect, not a reason to weaken or bypass the gate.
  Fix: isolate a temporary SSSV project, copy the existing main/strict_ledger/policy/spec inputs, run `shera build --tier=2 --policy=development` in that project to create its normal module trust ledger, then run the signed strict `build-native --target wasm32` in the same project. The strict module trust gate remains active. Fix commit: `8736ec1ef9150b75865307ab1c03080538e81f8b`.

Runner #761 then completed with GitHub Actions API status `completed` and conclusion **SUCCESS**. Both the `validate` job and the M2 archival diagnostics (non-blocking) job concluded `success`.

### P5 final acceptance evidence

Runner #761 (run ID `53105247034`, tested head `8736ec1ef9150b75865307ab1c03080538e81f8b`) ran the dedicated CI command `python -m unittest tests.host.test_sssv_host_adapter -v` and reported:

```text
test_http_handler_maps_400_422_200_without_socket_and_commits_only_validated ... ok
test_malformed_host_corpus_is_rejected_before_wasm_dispatch ... ok
test_parity_vectors_match_authenticated_wasm_result_tags_and_values ... ok
test_tampered_signed_wasm_is_rejected_before_wasmtime_module_creation ... ok
test_wsgi_application_uses_same_http_mapping_without_network ... ok
Ran 5 tests in 0.596s
OK
```

The final run's full v0.1.1 unit suite reported `Ran 607 tests in 36.355s` and `OK`. The same run passed P3, P3.1, P4.0, Phase 3, Phase 4-C, Phase 4-D, the cross-layer adversarial trust trial, and the final build/integration steps. The new P5 acceptance step was placed immediately after P4.0 as requested.

### Explicit P5 limits

The reference web app uses the standard-library WSGI server and process-local in-memory state; it is single-threaded. It does not prove durable transactions, multi-process concurrency, HTTP caller authentication/authorization, deployment hardening, or GC/lifetime safety. Concurrency and GC/lifetime stress remain OPEN. The demonstration covers the checked-in Phase 3 integer/boolean SSSV fixture and existing `Result<Int,Int>` WASM ABI, not arbitrary Shera applications or all WASM ABI types. It is an end-to-end reference integration milestone, not a production-readiness certification.

No assertions, mutation gates, trust budgets, broker behavior, compiler/DSA/lowering behavior, or SSSV source fixtures were weakened or changed. RED #760 remains preserved above with its exact trust-gate rejection and measured correction.

## P6 — SSSV Startup Trust Boot

**Scope:** add load-time trust verification to the P5 SSSV host adapter and reference WSGI demo. Changes are confined to the host adapter, shared P4.0 recheck helper/CLI wrapper, WSGI demo, tests, CI and these documents. No compiler, DSA, lowering, broker or SSSV source fixture was changed.

### Implemented behavior

- `SSSVHostValidator.__init__(..., deep_recheck: bool = False)` performs Trust Boot before exposing a validator.
- Artifact and sibling manifest are read through no-follow file descriptors, `fstat` regular-file checks and `pread`; SHA-256 is computed over the opened artifact bytes.
- `verify_native_manifest` authenticates the Ed25519-signed manifest/proof evidence and binds the requested artifact name and actual digest. The requested WASM act must be uniquely identified and cannot be a signed `BREACH` or `UNKNOWN` without retained guards.
- `deep_recheck=False` records `verified` after manifest/digest/proof authentication. `deep_recheck=True` calls the extracted P4.0 helper, re-solving every embedded query for a signed `PROVEN` obligation with the existing total 8-second wall-clock budget. Producer UNKNOWN is never promoted; any SAT, UNKNOWN, timeout, unavailable solver, malformed evidence or authentication failure raises `TrustBootError`.
- `TrustBootError` is a startup/product signal, not a new runtime verdict or EXIT taxonomy entry. The WSGI app requires a successful validator before it can be created; startup failure occurs before the listening server starts.
- `GET /healthz` returns only `{"status":"ok","trust":"verified"}` or `{"status":"ok","trust":"deep-verified"}`. It does not expose key or artifact paths.
- The per-request `execute_authenticated_wasm_fd` authentication is retained, so replacing files after startup is still detected at request time.
- P4.0 CLI output and EXIT behavior were retained. The absolute 8-second deadline still begins before file/key reads and manifest authentication.

### A1–A2 micro-audit evidence

Pre-P6 A1 constructor (the previous constructor had no startup trust operation):

```python
def __init__(
    self,
    artifact_path: str | Path,
    trust_key_path: str | Path,
    *,
    act_name: str = "main",
):
    self.artifact_path = Path(artifact_path)
    self.trust_key_path = Path(trust_key_path)
    self.act_name = act_name
    if not isinstance(act_name, str) or not act_name:
        raise ValueError("SSSV act name must be non-empty text")
```

A2 P4.0 original recheck entry and timing (the re-solve body was moved to a shared helper; CLI calls it after the same fd-safe authentication):

```python
def cmd_recheck_artifact(args):
    """Deeply re-solve signed PROVEN obligation queries without executing the artifact."""
    from src.ledger.native_auth import verify_native_manifest
    from src.dsa.solver import Z3Ctypes, SolverUnavailable

    try:
        deadline = time.monotonic() + 8.0
        trust_key = _external_key_path(args.trust_key, "Ed25519 public trust anchor")
        artifact_bytes = _read_regular_file_bytes(args.artifact, "artifact")
        artifact_hash = hashlib.sha256(artifact_bytes).hexdigest()
        artifact_path = Path(args.artifact)
        manifest_path = artifact_path.parent / "manifest.json"
        manifest = json.loads(
            _read_regular_file_bytes(manifest_path, "manifest").decode("utf-8")
        )
        payload = verify_native_manifest(
            manifest, trust_key, artifact_path.name, artifact_hash
        )
```

The shared helper does not open, instantiate, or execute the artifact. The recheck is over the authenticated SMT-LIB2 queries. `UNKNOWN` remains UNKNOWN. CLI outputs and exit-code mapping remain unchanged; the helper maps internal outcome labels to the same CLI exits (SAT/BREACH 4, UNKNOWN/timeout/unavailable solver 5, audit/input/evidence error 8, successful recheck 0).

### P6 RED history (preserved)

#### Runner #764 — incomplete Git tree in first P6 push

- Run ID: `53107782457`; tested head: `036c03d0b7815393914f1f54e0861d6c3e6808c6`; API conclusion: `failure`.
- Raw log excerpt:

```text
ImportError: cannot import name 'TrustBootError' from 'src.host.sssv_adapter'
ModuleNotFoundError: No module named 'src.ledger.native_recheck'
Ran 608 tests in 27.128s
FAILED (errors=6)
```

- Diagnosis: my first Git tree assembly included the CLI, test and CI changes but omitted the new Trust Boot adapter/helper/WSGI blobs. The source imports correctly reflected the intended change, but the committed tree did not contain those files.
- Measured fix: added `src/host/sssv_adapter.py`, `src/ledger/native_recheck.py` and `examples/sssv_web_demo/app.py` to the branch tree. Fix commit: `e9b4a4458102631536e332087817e13100f7b1c3`.

#### Runner #765 — CLI success label and UNKNOWN fixture act

- Run ID: `53107843523`; tested head: `e9b4a4458102631536e332087817e13100f7b1c3`; API conclusion: `failure`.
- Raw log excerpts:

```text
KeyError: 'ok'
AssertionError: "UNKNOWN" does not match "Trust Boot rejected the signed artifact: signed manifest does not identify exactly one requested WASM act"
Ran 612 tests in 24.123s
FAILED (failures=1, errors=3)
```

- Diagnosis: the shared helper's successful result label `ok` was incorrectly passed to `EXIT[...]`, which has no `ok` entry; the UNKNOWN fixture act is `uncertain`, not the default `main`. The P5 tampered-WASM test also still expected authentication to happen at request time rather than construction time.
- Measured fix: map helper `ok` to CLI exit `0`; set the UNKNOWN test's `act_name="uncertain"`. Follow-on compatibility fix moved the P5 tamper assertion to constructor-time `TrustBootError`, without reducing its requirement that Wasmtime module construction never happens. Initial correction commit: `f42b977dc08bf0f0664f39f44cf1bb503f1f7119`; P5 timing test correction commit: `726bd42be3d44b327e2b8adf02667f51460c4bad`.

#### Runner #766 — P5 tamper test still expected request-time failure

- Run ID: `53107969884`; tested head: `f42b977dc08bf0f0664f39f44cf1bb503f1f7119`; API conclusion: `failure`.
- Raw log excerpt:

```text
ERROR: test_tampered_signed_wasm_is_rejected_before_wasmtime_module_creation
TrustBootError: Trust Boot rejected the signed artifact: native binary SHA-256 mismatch
Ran 612 tests in 28.312s
FAILED (errors=1)
```

- Diagnosis: the P5 regression test constructed the validator outside its `assertRaises`, so the new required startup check correctly raised before the old request-time assertion was entered.
- Measured fix: assert `TrustBootError` around `SSSVHostValidator(...)` construction; retain the assertion that `wasmtime.Module` was not called. Commit: `726bd42be3d44b327e2b8adf02667f51460c4bad`.

#### Runner #768 — source-generation newline defect

- Run ID: `53108206183`; tested head: `01938178ab0c425929728ca679b5add072ce0327`; API conclusion: `failure`.
- Raw log excerpt:

```text
SyntaxError: unexpected character after line continuation character
Ran 593 tests in 30.821s
FAILED (errors=10)
```

- Diagnosis: my generated `native_recheck.py` source contained literal backslash-n characters in the function signature and deadline initialization instead of actual line breaks, preventing imports across P4/P5/P6 dependent tests.
- Measured fix: correct the source layout and preserve an absolute deadline passed by the CLI, so the 8-second budget still includes key/file reads and manifest verification. Commit: `623af76b4a9fc6e7036f5ef8b8d1371e4f68f68f`.

### Subsequent GREEN evidence

- Runner #767 (run ID `53108087310`) completed/success on commit `726bd42be3d44b327e2b8adf02667f51460c4bad`; P4.0, P5, P6 and the 612-test suite passed. This was an intermediate green before the deadline helper syntax correction.
- Runner #769 (run ID `53108373731`) completed/success on commit `623af76b4a9fc6e7036f5ef8b8d1371e4f68f68f`; the full validate job and both P4.0/P5/P6 steps passed.
- Final code Runner #770 (run ID `53108536472`) completed/success on exact code head `9b59c966deeff00b1b5079e027d920f4d52bf8c7`. GitHub Actions API reported `status=completed`, `conclusion=success`; `validate` and the non-blocking archival diagnostics job both succeeded. Unified v0.1.1, P4.0, P5 and P6 steps were each `completed/success`.

P6 dedicated unittest log from Runner #770:

```text
test_binary_or_manifest_tamper_rejects_boot_before_app_can_serve (tests.host.test_sssv_trust_boot.TrustBootTests.test_binary_or_manifest_tamper_rejects_boot_before_app_can_serve) ... ok
test_deep_recheck_refuses_original_unknown_and_never_promotes_it (tests.host.test_sssv_trust_boot.TrustBootTests.test_deep_recheck_refuses_original_unknown_and_never_promotes_it) ... ok
test_deep_verified_boot_rechecks_without_loading_or_executing_artifact (tests.host.test_sssv_trust_boot.TrustBootTests.test_deep_verified_boot_rechecks_without_loading_or_executing_artifact) ... ok
test_tampered_embedded_query_is_rejected_before_solver_helper (tests.host.test_sssv_trust_boot.TrustBootTests.test_tampered_embedded_query_is_rejected_before_solver_helper) ... ok
test_valid_artifact_boots_and_healthz_reports_only_trust_status (tests.host.test_sssv_trust_boot.TrustBootTests.test_valid_artifact_boots_and_healthz_reports_only_trust_status) ... ok

Ran 5 tests in 0.646s
OK
```

Full unit suite on Runner #770:

```text
Ran 612 tests in 25.852s
OK
```

### Explicit limits

- The default `verified` mode authenticates the signed manifest/proof chain and actual artifact digest at startup; it does not independently re-solve obligations. `deep-verified` means the signed PROVEN obligation queries were re-solved successfully within the 8-second total budget.
- Z3 remains in the trusted computing base; this implementation is not an LFSC proof-object checker and does not independently re-derive the SMT query/source correspondence.
- The WSGI reference server remains single-threaded and uses process-local in-memory state. Durable state/transactions and concurrency or multi-process consistency remain OPEN.
- GC/lifetime stress remains OPEN. The adapter and demo cover only the checked-in SSSV Phase 3 integer/boolean fixture and its existing `Result<Int,Int>` ABI. No general arbitrary-program or all-ABI claim is made.
- No compiler, DSA, lowering, broker, or SSSV fixture was changed. No assertion, mutation gate, trust budget, or UNKNOWN/PROVEN rule was weakened.
## P7 — Strict Policy Trust Mandate (2027-01-01)

**Mission:** strict native builds must include authenticated, re-checkable query evidence for every checked PROVEN or producer-UNKNOWN obligation; the reference SSSV demo must always use deep Trust Boot. Legacy manifest loading remains compatible. Development query capture remains optional.

### A1–A3 audit

**A1 — Existing query capture was opt-in.** The public DSA entry point exposes `export_query=False` by default:

```python
def verify_act(program, act, tier=2, essence=None, _validated=False, export_query=False):
```

The native audit producer explicitly opts in:

```python
reports = [
    report.to_dict()
    for report in verify_program(program, tier, export_queries=True)
]
```

Native Int range proof also explicitly opts in:

```python
range_report, range_proof = verify_int_range(
    program, act, aggregate_hash,
    tier=3, native_abi_inputs=True,
    export_query=True,
)
```

The strict CLI path is identified with:

```python
strict_policy = bool(
    getattr(args, "strict", False)
    or getattr(args, "policy", "development") == "strict"
)
```

It loads the policy using `load_cli_policy(args.policy_file)`, passes that same `capability_policy` to `check(program, policy=capability_policy)`, and P7 requires `reject_unknown is True` and `critical_realms` to be a list. The checked-in strict policy already specifies `reject_unknown: true`, `critical_realms`, assumption rejection, foreign boundary guard requirements and the bring mutation gate.

Before P7, strict WASM permitted a foreign act with `UNKNOWN` if runtime guards were retained. `verify_act` returns early for `act.foreign` with `solver="foreign-boundary"`; no SMT solver is invoked and no query is available. This exception conflicts with mandatory deep startup rechecking. P7 removes this strict-build exception: strict `UNKNOWN` is rejected with exit 5. There is no fabricated query and no UNKNOWN promotion.

**A2 — Query-aware digest and loader compatibility.** `_act_obligation_digest` already binds query bytes when the additive field is supplied and retains the legacy digest if the field is absent:

```python
def _act_obligation_digest(obligations, obligation_queries=None):
    if obligation_queries is None:
        return _sha256_canonical({"obligations": obligations})
    return _sha256_canonical({
        "obligations": obligations,
        "obligation_queries": obligation_queries,
    })
```

P7 does not change `verify_native_manifest`, the loader's required fields, or its legacy digest path. Strict producer manifests always include the query field, so proof leaves and root are query-aware. Legacy manifests without the field still pass loader authentication under the old digest, but fail mandatory deep Trust Boot due missing re-checkable queries.

**A3 — P6 demo startup before P7.** The old WSGI startup propagated an optional command-line boolean:

```python
validator = SSSVHostValidator(
    args.artifact, args.trust_key, act_name=args.act,
    deep_recheck=args.deep_recheck,
)
```

`--deep-recheck` was `store_true`; default was false. P7 removes that toggle and hardcodes `deep_recheck=True` before application creation/listen. Healthz can only report `deep-verified` for an application created by that boot path.

### P7 implementation

- Strict `build-native` checks every audit-chain obligation with verdict `PROVEN` or producer `UNKNOWN`. Each requires exactly one query with matching `(id, realm, act)`, non-empty SMT-LIB2 text, and matching `solver_settings.producer_verdict`.
- Duplicate identities, malformed records, missing query records or verdict mismatch fail closed with audit exit 8 before manifest/binary publication. The rejected output has diagnostic `ledger.json` only, with `artifact_emitted=false`.
- Strict policy requires `reject_unknown=true` and a `critical_realms` list. Strict semantic UNKNOWN, including foreign boundary UNKNOWN without a DSA query, is rejected with exit 5.
- Query serialization failure is distinguished from a solver verdict. In DSA and range-proof exporters, an export exception leaves `report.smt2=None` but does not rewrite the already computed proof/range verdict. Strict then rejects the absent evidence; development can continue with optional capture.
- The WSGI app always starts with `deep_recheck=True`; `/healthz` emits only `{"status":"ok","trust":"deep-verified"}`.
- S1–S5 acceptance tests cover query completeness/recheck exit zero, forced exporter failure under strict versus development, legacy loader compatibility versus deep boot rejection, deep demo startup/healthz sanitization, and deterministic queries/proof_root.
- Additional S6 coverage asserts strict build rejects foreign-boundary UNKNOWN with no binary/manifest.
- CI includes exactly one P7 acceptance step after P6: `python -m unittest tests.ledger.test_strict_trust_mandate -v`.
- No compiler, lowering, broker or checked-in SSSV source fixture was changed. The DSA solver semantics/verdict calculation and proof assertions were not changed; only exporter serialization failure is separated from the computed verdict. Verifier/loader required fields and legacy digest path are unchanged.

### P7 RED history (preserved)

#### Runner #773 — foreign-boundary UNKNOWN had no solver query

- Run ID `53111399462`; tested head `333cf259e3f305582546c2b179c17e2cb4b2a717`; GitHub API conclusion `failure`.
- Raw log:

```text
FAIL: test_exec_wasm_authenticates_open_fd_bytes_and_records_vow_failure (tests.test_b3_wasm.B3WasmScalarAcceptance)
AssertionError: 8 != 0
"status": "REJECTED"
"artifact_emitted": false
"rejection": {
  "act": "obligation-query-capture",
  "reason": "strict policy requires an authenticated SMT-LIB2 query for every PROVEN and producer-UNKNOWN obligation: {\"duplicate_queries\": [], \"malformed_records\": [], \"missing_queries\": [\"b3.host.host_add.0::b3.host::host_add\"], \"producer_verdict_mismatches\": []}"
}
Ran 17 tests in 0.938s
FAILED (failures=1)
```

- Diagnosis: `host_add` is a foreign act. `verify_act` returns `UNKNOWN` with solver `foreign-boundary` before creating/running Z3, so no query can exist. The first P7 implementation treated every audit `UNKNOWN` as producer-UNKNOWN needing an SMT query, while the old strict WASM exception still allowed this foreign boundary through semantic policy.
- Fix: strict build now rejects every semantic verdict other than `PROVEN`, including foreign-boundary UNKNOWN, using the existing UNKNOWN exit 5. The B3 open-fd execution test now builds its foreign-boundary artifact under development policy (query capture optional) while still exercising the strict `exec-wasm` authenticated runtime command. A separate P7 test asserts the strict builder rejects foreign UNKNOWN and emits no artifact. Commit `7afd1c5de27e6fd145307a5cb4966afeb7f61ce1`.

#### Runner #774 — S2 exporter did not run; S6 signing key was not outside the test project

- Run ID `53112054869`; tested head `7afd1c5de27e6fd145307a5cb4966afeb7f61ce1`; GitHub API conclusion `failure`.
- Raw log:

```text
FAIL: test_s2_capture_failure_rejects_strict_but_remains_optional_in_development
AssertionError: False is not true : test must exercise the real query exporter

FAIL: test_s6_strict_build_rejects_foreign_unknown_without_recheckable_query
AssertionError: 8 != 5 : private signing key must be stored outside the repository: /tmp/shera-p7-strict-trust-atbppzso/p7-signing-private.pem
Ran 618 tests in 40.158s
FAILED (failures=2)
```

- Diagnosis: S6 ran the subprocess from its temporary project root while storing the signing key inside that same root; `_repository_root()` therefore correctly treated the key as project-internal and rejected it before build. S2's initial assertion reported only that the patched exporter had not been called; its missing status/stderr made the early-exit reason opaque.
- Fix: place test signing keys in a second temporary directory outside the project; make the S2 fixture use Int32 to isolate act-query capture from the Int64 range-proof path; include status/stdout/stderr in the exporter-called assertion. Commit `fc9ac9e8c4c8cf90eb523c57354204e8c29db7ca`.

#### Runner #775 — S2 source was outside the CLI project root

- Run ID `53112419311`; tested head `fc9ac9e8c4c8cf90eb523c57354204e8c29db7ca`; GitHub API conclusion `failure`.
- Raw log:

```text
AssertionError: False is not true : test must exercise the real query exporter; status=9, stdout=, stderr=native source binding error: source is outside project root: /tmp/shera-p7-strict-trust-9jhck8h3/capture_failure.sx
Ran 618 tests in 32.955s
FAILED (failures=1)
```

- Diagnosis: `cli_main()` was invoked in-process while the source remained outside the current project root. The CLI rejected the source with syntax/domain exit 9 before any DSA exporter call; the P7 exporter assertion was correctly not satisfied.
- Fix: create a dedicated `capture-project`, place `capture_failure.sx` inside it, change working directory to that temp project around the patched `cli_main()` invocation, and restore the caller working directory in `finally`. The signing key stays in a sibling temp directory outside the project. Commit `1318ad9fc45acca0806d78616cee5168286c3e49`.

### P7 GREEN acceptance evidence

Runner #776 (run ID `53112646360`) tested exact code head `1318ad9fc45acca0806d78616cee5168286c3e49`. The GitHub Actions API reported `status=completed`, `conclusion=success`; both `validate` and the non-blocking M2 archival diagnostics job completed successfully. Unified v0.1.1, P4.0, P5, P6 and P7 dedicated acceptance steps each completed successfully.

P7 dedicated unittest output:

```text
test_s1_strict_build_captures_every_obligation_and_rechecks_exit_zero (tests.ledger.test_strict_trust_mandate.StrictTrustMandateTests) ... ok
test_s2_capture_failure_rejects_strict_but_remains_optional_in_development (tests.ledger.test_strict_trust_mandate.StrictTrustMandateTests) ... ok
test_s3_legacy_manifest_loads_but_deep_trust_boot_rejects_missing_queries (tests.ledger.test_strict_trust_mandate.StrictTrustMandateTests) ... ok
test_s4_demo_always_uses_deep_boot_and_healthz_is_sanitized (tests.ledger.test_strict_trust_mandate.StrictTrustMandateTests) ... ok
test_s5_strict_rebuild_queries_and_proof_root_are_deterministic (tests.ledger.test_strict_trust_mandate.StrictTrustMandateTests) ... ok
test_s6_strict_build_rejects_foreign_unknown_without_recheckable_query (tests.ledger.test_strict_trust_mandate.StrictTrustMandateTests) ... ok

Ran 6 tests in 1.150s
OK
```

Final full unit suite in Runner #776:

```text
Ran 618 tests in 36.995s
OK
```

### Explicit limits

- Z3 remains in the trusted computing base. The rechecker re-solves the exact signed SMT-LIB2 query; it is not an LFSC proof-object checker. LFSC remains OPEN.
- Query/source correspondence remains anchored by signed source hashes and producer audit; it is not independently re-derived by the rechecker.
- Strict foreign-boundary UNKNOWN is rejected because no SMT query can independently recheck the external implementation. Development builds retain optional query capture and explicit runtime assumptions.
- The reference WSGI server is still single-threaded and uses process-local state. Concurrency, GC/lifetime stress and durable transactional state remain OPEN.
- The mandate does not claim general production certification or recheck support for arbitrary programs/ABIs. It validates the checked-in Shera native build/SSSV integration path.

## P8 — Proof-Object Checker Design (2027-01-01)

- Design document: `docs/PROOF-OBJECT-CHECKER-DESIGN.md`. This is a design proposal only; no proof extraction or checker implementation was added. Z3 remains in the TCB.
- Design commit: `c237dbd0b98f2b2727f759480996ffef8e18f8f5`; Runner #781 (run ID `53118068894`) tested that exact commit. GitHub Actions API: `status=completed`, `conclusion=success`. Full discovery: `Ran 618 tests in 37.364s — OK`.

## Safe Concurrency Model — design proposal (2027-01-01)

- Design document: `docs/CONCURRENCY-DESIGN.md`. Documentation only; no concurrency compiler, checker, runtime, host adapter, tests, or CI implementation was added. Current `bond` remains a sequential direct-binding ownership check; `realm` remains a verification/module boundary; current host FFI remains synchronous. No zero-data-race, deadlock-freedom, or async-I/O implementation claim is made.
- Design commit: `b98fa25a4f868206cd25284a0dbbe7a9c04f1c56`; Runner #784 (run ID `53121203121`) tested that exact commit. GitHub Actions API: `status=completed`, `conclusion=success`; validate job: 61 successful steps, zero failed steps. Full regression discovery: `Ran 618 tests in 41.978s — OK` and a second full discovery: `Ran 618 tests in 41.023s — OK`.


## 2027-01-01 — Safe Concurrency Semantics v0.2.0 draft (specification only)

- Added the proposed concurrency contract at `spec/drafts/SHERA-SPEC-v0.2.0-draft.md`; `spec/SHERA-SPEC-v0.1.2.md` remains the sole canonical specification. `CHANGELOG-SPEC.md` records the scope and preserves the first validation failure.
- Exact spec/changelog commit validated: `d7dea9f5b4c8086c5368c2abc39812bb016953c9`; [Runner #789](https://github.com/karyaberkah2025/Shera/actions/runs/53123469723) completed with API conclusion `success`: validate 61/61 steps, zero failures, and the full 618-test regression suite passed twice (35.002s and 33.057s).
- [Runner #787](https://github.com/karyaberkah2025/Shera/actions/runs/53123285378) remains RED in the record: the draft was initially placed in the top-level canonical-spec directory, violating the repository's single-canonical-spec invariant. The draft was moved to `spec/drafts/`; the correction was independently validated by Runner #789.
- Scope remained documentation-only: no product code, tests, or `.github/workflows/ci.yml` changes. No concurrency implementation or data-race-freedom claim is made.
