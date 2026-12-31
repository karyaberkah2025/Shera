# Changelog

## 0.3.1 CI governance and acceptance follow-up — 2026-12-31

- Isolated archived M2 protocol/scoring steps in the independent, non-blocking `m2-benchmark-archive` job. The blocking `validate` job no longer runs M2 steps or asserts an M2 status; archived raw evidence remains publishable.
- Corrected the README compiler header to 0.3.1, matching `pyproject.toml` and `IMPLEMENTATION.md`.
- Added a native generic-call fixture and a CI check for concrete native symbol emission. E4 remains OPEN until the full binding acceptance scope, including WASM and same-commit regression evidence, is satisfied.
- Raised SSSV Phase 3's existing strict policy and acceptance assertion to a 1.0 mutation score with zero mutation UNKNOWN. Added a separate bond-based transaction-validator source and host edge-case harness; their actual parser, DSA, runtime, and mutation outcomes are pending CI and are not claimed as accepted.
- The transaction-validator proposal is an extension beyond the existing pure Int/Bool Phase 3 core; no change to the accepted core's scope is implied.


## 0.3.1 — 2026-12-30

- Added the E1-B FileWriteCap implementation candidate: a distinct host-minted capability and bounded UTF-8 `write_text` operation with traversal/symlink denial, existing-directory-only paths, regular-file-only atomic replacement, explicit forwarding, and JSON/non-entry bootstrap rejection.
- Added 12 dedicated E1-B broker/runtime/CLI tests covering UTF-8 writes, byte limits, traversal and symlink rejection, atomic replacement and cleanup, capability issuer isolation, JSON forgery, non-entry denial, and explicit read/write capability forwarding. All 12 passed.
- E1-B CLOSED on exact commit `3eb87a031b97209e3511be218003181faca888ed`; [Runner #521 — SUCCESS, 54/54 job steps](https://github.com/karyaberkah2025/Shera/actions/runs/52716202565). The full workflow passed, including B1-G2 regression, capability checker, E1-B dedicated tests, unified acceptance, all examples, backend, trust, and usability gates.
- Preserved Runner #519 RED: the first FileWriteCap attempt exposed the checker’s effect-only mapping, which cross-required read/write capabilities. The correction binds each capability to its exact foreign operation (`fs.read_text` or `fs.write_text`) while both retain the IO effect; see HONESTY.md.
- Bumped package/compiler identity from 0.3.0 to 0.3.1; build evidence and manifests bound to 0.3.0 must be regenerated before strict reuse. The canonical language contract remains SHERA-SPEC v0.1.2.
- Preserved historical Task Manager source commit `7b69d3eaa1698aa9541ff6265b1860441229cd6f` byte-identically under `history/web_tasks_7b69d3ea/` (PR #32, merge `5f99dbff5d1a0da2f0435e85e4ba9d477cee5ec5`); the archive is not active runtime code.
- Owner correction: Task Manager is not the assumed E3 flagship. E3 product selection is OPEN pending the owner's choice of a more professional application; the historical app remains archival evidence only.

## 0.3.0 — 2026-12-30

- Implemented and accepted E1-A for direct valid UTF-8 Text values: byte-wise length/equality/concatenation/contains backed by Z3 `Seq(BitVec(8))`.
- Added 11 dedicated E1-A acceptance tests covering PROVEN, BREACH with a concrete fixed-input witness, UNKNOWN/fail-closed cases, UTF-8 multi-byte parity, invalid-UTF-8 rejection, and E4 aggregate deferral. All 11 passed on Runner #504.
- Changed the DSA semantics identity so proof-cache entries from the previous Text-blind verifier cannot be reused.
- Updated compiler/package identity to 0.3.0; evidence and signed manifests bound to compiler 0.2.0 become stale and must be regenerated before strict reuse. The canonical language specification remains v0.1.2.
- E1-A acceptance evidence: commit `2f8a5ce23b20e8f328d3db64b556fd2eabe107db`; [Runner #504 — SUCCESS, 51/51 steps](https://github.com/karyaberkah2025/Shera/actions/runs/52705487829). Aggregate Text remains deferred to E4; native/WASM Text ABI remains E1-C.
- Owner-approved sequence change: split E2 into E2-A (Shera source test runner) and E2-B (formatter plus source-mapped native diagnostics). E2-A is advanced ahead of E1-B; E1-B remains next after E2-A closes.
- Implemented and CLOSED E2-A: manifest-driven `shera test`, four expected modes, suite-local source validation, JSON report, five verbatim golden fixture copies, five E1-A source-test scenarios, and a deliberate failing negative control. Exact commit `fcb1c38c715d3a3f8869c530426b9aa50f23805f` passed Runner #509 (53/53 steps); the pure-Shera suite and runner-internal/negative-control CI steps both passed.
- Preserved the E2-A RED iterations: Runner #507 failed because the empty-list golden fixture was incorrectly expected to be UNKNOWN and the run-mode schema accidentally required optional `expected`; Runner #508 confirmed the schema failure remained after the fixture classification fix. Both defects were corrected before the accepted Runner #509. These RED runs remain historical evidence.
- Searched repository paths and Git history for a Task Manager source. No source or originating commit was found in the checked scope; no restoration is claimed. A limited Text + Option/Result rebuild is recorded only as a possible E3 candidate after E2-A/E1-B/E1-C.


## 0.2.0 — 2026-12-30

This is the package/compiler implementation version. The canonical language contract remains SHERA-SPEC v0.1.2.

- Reconciled B1 and B3 acceptance status with same-commit Runner evidence.
- Documented accepted B1-G2 project-root std.io.read_text capability and bounded F2-C Option/Result map.
- Documented the accepted freestanding WASM backend and its explicit capability/import/ABI limits.
- Rewrote implementation documentation to match compiler, interpreter, native, WASM, and trust-ledger code on main.
- Added a real end-to-end strict WASM weak-transitive-bring rejection test.
- Updated package metadata and COMPILER_VERSION to 0.2.0. This intentionally changes compiler identity: module trust evidence and signed build manifests bound to the previous compiler version become stale and must be regenerated before strict reuse. The language contract/specification version does not change.
- Recorded the process Definition of Done: code, tests, documentation, gate status, and version metadata must be updated together in the same commit.



## Unreleased — Shera Professional Language Blueprint v0.3

- Adopted the dependency-ordered E1–E6 roadmap and trust-as-resource identity in `docs/BLUEPRINT.md`.
- Recorded Trust Continuum attestations, stale-evidence/cache invalidation rules, Trust Constraint Graph semantics, explicit capability-boundary constraints, and E1-A byte-wise UTF-8 Text/DSA acceptance contract.
- This is a strategic contract only; no roadmap feature is claimed implemented by this documentation change. The canonical language specification remains v0.1.2.

## E1-A validation history

- Runner #502 (commit `64047b55192a85a5840d4e05c9d376f85f00b635`) is preserved as RED: 470 tests in the unified v0.1.1 pack, 3 failures. The dedicated E1-A step was skipped. The failures were traced to the assistant changing an established PROVEN diagnostic and leaving an F3-A1 fixture on the prior DSA semantics identity; see HONESTY.md for the exact failure record. No E1-A pass is claimed from this run.

- Runner #503 (commit `992e9752f0524d3e0171c44231689d5c728c855f`) is preserved as RED: the unified pack stopped on one NameError from a stale unqualified DSA semantics fixture reference. The dedicated E1-A step was skipped. See HONESTY.md for the failure details.


## E1-C design baseline — 2026-12-30

- Added `docs/E1C-TEXT-ABI.md` to lock the bounded direct-Text ABI, byte semantics, 1 MiB per-invocation arena budget, invalid-UTF-8 and allocation failure categories, and per-instance return-view lifetime before implementation.
- The ABI design commit is not E1-C implementation evidence. E1-C remains OPEN until interpreter/native/WASM parity, lifetime, invalid-UTF-8, budget-exhaustion, and full regression acceptance pass on one exact Runner commit.
- Corrected the E3 roadmap: the owner withdrew Task Manager as the assumed flagship and requested a more professional application. Product selection is pending; no substitute is invented.


## E1-C ABI safety refinement — 2026-12-30

- Owner selected Shera Secure State Validator (SSSV) as the intended E3 professional flagship. This is a product direction only; implementation and the separate E3 threat-model/design gate remain OPEN.
- Tightened the E1-C Text arena contract: every materialized payload reserves checked `len + 1` bytes and receives an explicit trailing NUL at offset `len`. Shera continues to use ptr+len as the authoritative representation; embedded NUL must be handled explicitly at any NUL-terminated C API boundary.
- Updated the tutorial with the borrowed-view lifetime and host-copy rule. This documentation-only commit does not implement E1-C or claim acceptance.


## E1-C runtime groundwork — 2026-12-30

- Added the reusable Text arena contract with checked len+1 allocation, explicit NUL sentinel, UTF-8 validation, stable failure categories, and borrowed-view generation invalidation.
- Interpreter Text materialization now consumes a per-top-level-call 1 MiB budget.
- Added WASM32 ptr+len snapshot validation helper and focused runtime contract tests.
- Native C lowering, native host ABI integration, authenticated WASM Text integration, and cross-target acceptance remain OPEN.


## E1-C direct Text ABI implementation slice — 2026-12-30

- Added bounded C lowering for direct Text ptr+len parameters, 1 MiB per-instance arena, explicit trailing NUL, strict UTF-8 validation, and status categories.
- Added native host ptr+len marshaling and copy-out validation; added WASM linear-memory scratch marshaling, result-range checks, and copy-out.
- Added interpreter/native/WASM UTF-8 corpus parity tests, sequential-call host-copy lifetime tests, and arena guard tests.
- Supported lowering remains intentionally narrow; mixed ABI, effects, foreign calls, local bindings/control flow, and aggregate Text remain fail-closed. Runner acceptance is pending.


- Added explicit negative coverage for invalid UTF-8 at the interpreter boundary and fail-closed rejection of mixed/effectful direct Text ABI shapes.
- Clarified that native arenas are thread-local per library image, while WASM arenas are per module instance.


## E3 SSSV Phase 1 bounded prototype

- Added the Shera Secure State Validator example with a canonical three-field key/value input format, a Shera SaveState form, and a PROVEN validator pact for gold, inventory length, and player-name UTF-8 byte length.
- Added a host bootstrap that injects only scoped FileReadCap/FileWriteCap brokers, runs a per-input Z3 proof, writes validated output only for PROVEN inputs, and quarantines BREACH/UNKNOWN or integrity-mismatched inputs.
- Added strict source-artifact verification and build-pinned fixture SHA-256 checks. The strict loader authenticates .sx source; the data fixture digest is checked separately against seals in the authenticated schema.
- Added E2E coverage for valid PROVEN output, invalid BREACH quarantine, post-build data tampering, and strict-loader rejection of post-build source tampering.
