# SSSV Phase 4-C — End-to-End Error Taxonomy & Quarantine

**Status: ACCEPTED within the tested scope.** The exact code/test commit was validated by GitHub Actions Runner #703 (run ID 53003310616, conclusion SUCCESS). This is not a claim that all SSSV production requirements are complete.

## Scope and trust boundaries

Phase 4-C validates the failure boundaries around the existing SSSV Phase 3 host harness and the Phase 4 native/WASM execution paths. The assets in scope are untrusted state values, the Shera pact's accepted domain, signed executable artifacts, host-minted capabilities, and the strict-build evidence/output boundary.

Trust boundaries:

1. **Untrusted host input → host normalization.** The host accepts only a normalized integer representation. Malformed values are rejected before invoking Shera; the host must not coerce malformed text into a plausible integer.
2. **Normalized ABI values → Shera ASK pact.** ASK predicates define the input trust boundary. They must execute at runtime even when DSA has proved the act's semantic obligations. A proof about an act's body/vows does not authorize eliding a precondition that constrains untrusted host input.
3. **Shera source/build → native or WASM artifact.** A signed artifact is authenticated against the bytes actually opened/read. A mismatch is rejected before execution/instantiation.
4. **WASM host boundary → capability broker.** Opaque capability handles are single-use. A consumed handle cannot be replayed to repeat an authorized operation.
5. **Transitive module graph → strict policy/build output.** Weak or insufficient transitive evidence is rejected before artifact emission.

## Error taxonomy and tested quarantine behavior

| Boundary / failure | Expected behavior | Phase 4-C evidence |
|---|---|---|
| Malformed host integer (abc, empty input, decimal input, or out-of-range host representation) | Host rejects before Shera dispatch; no state commit | test_host_rejects_malformed_int_before_shera_dispatch |
| ASK domain breach (balance=-1 or balance=1000, with permitted=true) | Interpreter raises RuntimeGuardError; native executable exits 6 with runtime-guard diagnostic; WASM traps; rejected state remains uncommitted | test_int_guard_breach_is_quarantined_by_interpreter_native_and_wasm |
| Tampered signed WASM bytes | Authentication raises NativeAuthenticationError; execution rejects before module instantiation | test_tampered_signed_wasm_is_rejected_before_instantiation |
| Replay of a consumed WASM capability handle | Broker returns DENIED with invalid_or_consumed_capability_handle; event is recorded in the ledger | Covered by the Phase 4-C capability replay case and existing B3 broker acceptance |
| Weak transitive bring under strict policy | Audit failure exit 8; no output artifact/directory is emitted | test_strict_weak_bring_build_returns_audit_exit_and_emits_no_artifact |

## Security correction: ASK is never elided

The Phase 4-C RED result exposed a latent fail-closed defect: CLI PROVEN builds previously elided ASK domain guards. The scalar emitter in src/lower/lower.py and the aggregate/parity emitter in src/lower/parity.py both gated ASK emission on not elide_guards. That was incorrect: ASK constrains untrusted input at the trust boundary and cannot be discharged by a proof whose scope is below that boundary.

The corrected contract is:

- ASK checks are always emitted in both scalar and parity native/WASM lowering paths.
- elide_guards can elide VOW checks only when a valid DSA PROVEN semantic proof authorizes that optimization.
- The CLI elide_guards decision rule, DSA verifier, monomorphizer, broker, and Phase 4-C fixture are unchanged by this correction.
- The scalar lowering semantic identity is now f3-a2-dsa-parity-c-v3. The identity is included in generated artifacts and checked by semantic/range proof validation; changing emitted-code semantics therefore requires a new identity so stale proof evidence cannot be reused under the changed lowering contract.

Regression coverage includes a scalar PROVEN act with both an ASK and a VOW: generated C retains the ASK panic guard and omits the proven VOW guard. The F3-B generated-source test was corrected to assert the same ASK-retained/VOW-elided contract instead of requiring all runtime guards to disappear. The Phase 4-C WASM tests retain their original trap assertions for both out-of-domain inputs.

## Evidence and history

- Phase 4-C v2 preserved the required WASM Result<Int,Int> DSA range-certificate issuance path, initializes the clang toolchain in the test harness, and verifies tampered signed bytes before WASM instantiation. See PR #55 and v2 commit 44ff7a9b88d20de34d69acdc45344f3e3fa264a1.
- Runner #699 remains RED in the historical record. Its two Trap not raised failures were the signal that the CLI-built WASM artifact lacked the ASK guards; they were not dismissed as a harness defect.
- Runner #700 remains RED in the historical record: the new tests initially had a missing proof-verifier import and an assertion that did not match the emitter's parenthesized C expression.
- Runner #701 remains RED in the historical record: the scalar regression counted panic helpers outside the act body. The assertion was scoped to the generated act body, not weakened.
- Runner #702 remains RED in the historical record: the test used a literal escaped newline delimiter instead of the generated C function terminator. The delimiter was corrected.
- Runner #703 validated the corrected code/test tree successfully. The unified acceptance pack reported Ran 568 tests and OK; the dedicated Phase 4-C suite and the scalar ASK-retention regression also passed.

## Residual OPEN work

Phase 4-C closes only the tested error-taxonomy and quarantine scope. The following remain OPEN and must not be represented as accepted by this phase:

- Phase 4-D concurrency and garbage-collection/lifetime stress.
- Host parser fuzzing and broader malformed-input corpus coverage.
- Breach Hunter / adversarial end-to-end campaign.
- Any additional production-readiness claim outside the exact cases and boundaries tested above.

The Phase 4-C result is therefore **accepted within tested scope**, not a blanket production-ready certification of SSSV.
