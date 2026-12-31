# SSSV Phase 4-C / 4-D — E2E Error Taxonomy, Quarantine & Breach Hunter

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

The CLI exit taxonomy is authoritative: `EXIT["runtime"] = 6` and `EXIT["audit"] = 8`. The WASM broker's existing DENIED reasons are `invalid_or_missing_capability_handle`, `invalid_or_consumed_capability_handle`, `capability_operation_mismatch`, and `scalar_abi_range_violation`; runtime overflow is recorded as `Int32_result_overflow` with status `RUNTIME_FAILURE`, not relabeled as DENIED. Text ABI status values 1–4 retain their established categories. Fuzz assertions must use these source-defined signals; no new denial reason is introduced.

The Phase 4-D host-integer corpus calls `parse_host_integer`, the same explicit host-normalization helper used by the Phase 3 and Phase 4-C acceptance harnesses. This is test-harness evidence, not a claim that the Shera CLI itself ingests arbitrary text as SSSV state. It enforces ASCII decimal syntax before dispatch and preserves the Phase 3 ASCII-whitespace compatibility control. Broader production host-parser integration remains outside this campaign's accepted scope.

| Boundary / failure | Expected behavior | Phase 4-C / 4-D evidence |
|---|---|---|
| Malformed host integer syntax | The host-boundary harness rejects non-ASCII decimal forms with ValueError before dispatch; no state commit. The Phase 3 compatibility control " 417\n" remains accepted after ASCII whitespace stripping. | test_host_rejects_malformed_int_before_shera_dispatch; parse_host_integer; test_a_host_integer_boundary_deterministic_corpus |
| ASK domain breach (balance=-1 or balance=1000, with permitted=true) | Interpreter raises RuntimeGuardError; native executable exits 6 with runtime-guard diagnostic; WASM traps; rejected state remains uncommitted | test_int_guard_breach_is_quarantined_by_interpreter_native_and_wasm; test_b_int_domain_boundary_interpreter_native_and_wasm |
| FileReadCap traversal or symlink escape | Broker raises PermissionError with the existing "FileReadCap scope escape rejected" signal; no bytes outside root are read | test_broker_rejects_parent_traversal; test_broker_rejects_symlink_escape; test_c_file_read_cap_traversal_symlink_and_forgery_corpus |
| FileReadCap JSON-shaped forgery | RuntimeGuardError with the existing "FileReadCap must be host-minted" signal; CLI runtime denial uses EXIT["runtime"]=6 | test_runtime_rejects_json_shaped_capability; test_cli_rejects_json_forgery_for_main_capability; test_cli_rejects_json_forgery_for_non_entry_act; test_c_file_read_cap_traversal_symlink_and_forgery_corpus |
| WASM capability replay or forged handle (including bool) | Broker records DENIED with exactly invalid_or_consumed_capability_handle or invalid_or_missing_capability_handle; event is appended to runtime_events | test_wasm_capability_replay_is_denied_and_quarantined_in_ledger; test_d_wasm_capability_forgery_replay_and_ledger_corpus |
| Text ABI rejection | WASM status 1/2/3/4 maps to TEXT_ARENA_EXHAUSTED/TEXT_INVALID_UTF8/TEXT_ABI_INVALID/PACT_GUARD_BREACH respectively | test_f_text_abi_category_corpus; TextArenaContractTests; TextLoweringParityTests |
| Tampered signed WASM bytes | Authentication raises NativeAuthenticationError; execution rejects before module instantiation | test_tampered_signed_wasm_is_rejected_before_instantiation; test_e_signed_wasm_byte_mutation_authentication_before_instantiation |
| Weak transitive bring under strict policy | Audit failure exit 8; no output artifact/directory is emitted | test_strict_weak_bring_build_returns_audit_exit_and_emits_no_artifact |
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

## SSSV Phase 4-D — Breach Hunter host-boundary campaign

**Status: ACCEPTED within the tested scope.** Code/test commit `84f2bfb9dc640b345dbfd3422c59dea3f18469b5` was validated by GitHub Actions Runner #715 (run ID `53007898564`, conclusion `SUCCESS`). This acceptance is bounded to the deterministic host-boundary corpus below; it is not a blanket production-readiness claim.

- Fixed deterministic seed family: `20270101` through `20270106`; each generated subtest reports its seed and index.
- Host integer boundary: 100 malformed ASCII-decimal cases rejected before dispatch and no state commit; one compatibility control `" 417\n"` remains accepted as in Phase 3.
- Integer domain: 100 out-of-domain values, including Int64 minimum/maximum, rejected consistently by Interpreter `RuntimeGuardError`, native executable exact exit 6 (not signal death), and CLI-built WASM `wasmtime.Trap`.
- FileReadCap: 100 traversal variants, 20 symlink escapes, and 20 JSON-shaped capability forgeries; no outside-root content was read.
- WASM capability: one consumed-handle replay plus 100 forged/bool handles; exact existing DENIED reasons were recorded in `runtime_events`.
- Signed WASM: 100 deterministic byte mutations; every case raised `NativeAuthenticationError` before `wasmtime.Module` instantiation.
- Text ABI: 23 invalid UTF-8 payloads, 20 arena-exhaustion cases, 20 pointer-range cases, and a real WASM ASK breach returning status 4 (`PACT_GUARD_BREACH`). Status categories 1–4 were checked against the established mapping.
- Campaign test pack: six unittest methods; observed execution was 0.900 seconds inside the unified acceptance run. The unified acceptance pack reported `Ran 574 tests in 23.858s — OK`; the dedicated Phase 4-D CI step also completed successfully.

### Phase 4-D RED history — preserved

- Runner #706 (commit `faefa179bedaa7bc3f6fb0a440cb78c5e80290f7`) was RED: generated traversal paths sometimes escaped too many parent levels and produced `FileNotFoundError` rather than the targeted scope-escape signal; the ledger assertion incorrectly classified the initial successful capability use as DENIED. No product defect was inferred.
- Runner #707 (commit `3a590d8e98ba5ca0d120af97f6a21376521826b5`) was RED only on the same ledger assertion; the traversal corpus correction had removed the path-resolution errors.
- Runner #714 (commit `69712ea232db37e7c4e51211e7554143ff377037`) was RED: the newly shared host parser used a double-escaped whitespace strip set, so the accepted ASCII-whitespace control raised ValueError in both Phase 3 and Phase 4-D. The helper was corrected to use the intended Python whitespace escapes; no assertion was weakened.
- Corrections were test-only and evidence-driven: keep traversal targets resolvable outside the root; classify the initial `RETURNED` event separately and require every subsequent rejected attempt to be `DENIED`. A deterministic handle corpus excludes broker-minted handles to avoid random collision flakiness.
- Runner #708/#709 validated the intermediate corrections; Runner #710 validated the Text ABI status-4 campaign; Runner #715 validated the final shared Phase 3/4-D host parser integration. No product runtime, DSA, lowering, mutation gate, or trust-budget changes were required.

### Residual OPEN work

Concurrency and garbage-collection/lifetime stress remain OPEN. Broader production host-parser integration and fuzzing outside the exact adapter corpus above remain OPEN. No production-readiness claim beyond the tested boundaries is made.

## Residual OPEN work

Phase 4-C closes only the tested error-taxonomy and quarantine scope. The following remain OPEN and must not be represented as accepted by this phase:

- Phase 4-D concurrency and garbage-collection/lifetime stress.
- Broader production host-parser integration and fuzzing outside the explicit host-adapter corpus tested in Phase 4-D.
- Any additional production-readiness claim outside the exact cases and boundaries tested above.

The Phase 4-C result is therefore **accepted within tested scope**, not a blanket production-ready certification of SSSV.
