# SSSV Production Host Adapter and Reference Web Demo (P5)

**Status:** implemented and validated within the reference-demo scope. This is not a blanket production-readiness certification.

## 1. Purpose and scope

P5 demonstrates an application-facing integration of the existing SSSV Phase 3 Shera validator. The host owns untrusted text input parsing and the small HTTP protocol; Shera owns the semantic state decision through its signed WASM artifact. A host-domain breach is quarantined and is not committed to the demo's in-memory state.

The implementation is intentionally limited to:

- Product host adapter: `src/host/sssv_adapter.py`.
- Existing authenticated execution path: `src/runtime/wasm_host.py::execute_authenticated_wasm_fd`, called directly by the adapter.
- Standard-library WSGI example: `examples/sssv_web_demo/app.py`.
- No compiler, DSA, lowering, broker, or SSSV source fixture changes.

The authenticated executor was extended only to decode the existing Phase 4-B `Result<Int,Int>` WASM ABI layouts (sret and multi-value). It remains the same open-file-descriptor authentication and execution path; no second loader or executor was introduced.

## 2. End-to-end architecture

```text
HTTP JSON body (untrusted strings)
          |
          v
SSSV reference WSGI host
          |
          v
SSSVHostValidator.validate(raw_balance, raw_permitted)
          |
          +-- ASCII input normalization
          |      malformed -> REJECTED_HOST (no Shera call)
          |
          v
execute_authenticated_wasm_fd(...)
          |
          +-- open exact artifact bytes with no-follow fd
          +-- verify signed manifest, artifact digest and WASM act binding
          +-- instantiate authenticated WASM module
          +-- invoke Shera's ASK / body / Result<Int,Int> ABI
          |
          +-- WASM trap / runtime guard -> QUARANTINED
          +-- authenticated Result<Int,Int> -> VALIDATED
          |
          v
HTTP mapping and state commit
          +-- 400 REJECTED_HOST
          +-- 422 QUARANTINED (do not commit proposed state)
          +-- 200 VALIDATED (commit ResultOk value; ResultErr leaves balance unchanged)
```

### Host normalization

`parse_host_integer` is now product code and is imported by the Phase 3, Phase 4-C, and Phase 4-D test harnesses. Its contract is intentionally unchanged:

- Input must be text.
- Strip only ASCII space, tab, carriage-return and line-feed characters.
- Accept only `[+-]?[0-9]+` ASCII decimal digits.
- Convert base 10 and enforce signed Int64 range.
- Reject Unicode digits, decimal points, separators, malformed signs, and out-of-range values.

`parse_host_boolean` accepts only ASCII `true` or `false`, with the same ASCII whitespace trimming. Malformed values are rejected before `execute_authenticated_wasm_fd` is called.

Phase 4-D's deterministic 100-case malformed integer corpus is shared through `tests/sssv_phase3/host_integer_corpus.py`; it is not independently re-created in the P5 tests. The original seeded inputs and ASCII-whitespace compatibility control remain in the older regression suite.

### Authenticated WASM execution

The adapter calls the existing authenticated executor with `[balance, permitted]`, the external Ed25519 public trust key, and the requested act name. The executor authenticates the bytes read from the opened artifact fd against the signed manifest before Wasmtime module construction. The P5 tamper test changes the signed module bytes and asserts `NativeAuthenticationError` occurs before `wasmtime.Module` is called.

The SSSV fixture uses `Int`, `Bool` parameters and returns `Result<Int,Int>`. The authenticated executor now decodes the already-tested Phase 4-B ABI alternatives:

- sret: leading `i32` result pointer, no Wasm return values; 16-byte result structure, tag at offset 0 and signed Int64 payload at offset 8;
- multi-value: direct `(i32, i64)` return, interpreted as the same Result tag and payload.

Invalid signatures, malformed result tags, missing memory for sret, or malformed payloads fail closed. The accepted tag values are 0 (`ResultOk`) and 1 (`ResultErr`).

## 3. Outcome and error taxonomy

The adapter reuses existing runtime and authentication signals. It does not add a new compiler verdict or weaken an existing failure classification.

| Product adapter outcome | Originating signal | HTTP | State effect |
|---|---|---:|---|
| `REJECTED_HOST` | Host `ValueError` during ASCII integer / boolean normalization or malformed HTTP JSON | 400 | No Shera dispatch; state unchanged |
| `QUARANTINED` | Existing WASM `Trap` from an ASK/runtime-guard breach, `RuntimeGuardError`, or established `TextABIError` category | 422 | Do not commit proposed state |
| `VALIDATED` | Authenticated `Result<Int,Int>` decoded from the Shera WASM export | 200 | `ResultOk` commits its returned balance; `ResultErr` is valid but leaves balance unchanged |
| Authentication error | `NativeAuthenticationError` or authenticated-executor trust failure | 500 in the reference WSGI wrapper | Error; no fallback |

Existing CLI exit codes remain unchanged: `EXIT["breach"] = 4`, `EXIT["unknown"] = 5`, `EXIT["runtime"] = 6`, and `EXIT["audit"] = 8`. Existing broker denial reasons and Phase 4-C Text ABI categories are not relabeled as new adapter-specific error classes. The WASM capability broker itself is unchanged.

## 4. Reference web application

`examples/sssv_web_demo/app.py` exposes:

- `handle_validate_request(body, validator, state)`: a pure request/decision function returning HTTP status, response payload and proposed state. It does not mutate its input state mapping.
- `make_application(validator, state)`: a WSGI callable. It reads a bounded request body, calls the pure handler, and commits proposed state only for HTTP 200 with `VALIDATED`.
- `main()`: starts the standard-library `wsgiref.simple_server` only when the module is run as an application.

The core HTTP handler is testable directly using byte strings; the WSGI wrapper is tested with `io.BytesIO` and a fake `start_response`. The tests do not open a listening socket.

### Build and run

Generate and store the Ed25519 signing key outside the repository. Keep the private key out of source control:

```bash
KEY_DIR="$(mktemp -d)"
openssl genpkey -algorithm ED25519 -out "$KEY_DIR/sssv-private.pem"
openssl pkey -in "$KEY_DIR/sssv-private.pem" -pubout -out "$KEY_DIR/sssv-public.pem"

OUT=".shera/sssv-web-demo"
shera build examples/sssv_phase3/main.sx --tier=2 --policy=development --policy-file examples/sssv_phase3/sssv.policy
shera build-native examples/sssv_phase3/main.sx \
  --target wasm32 \
  --policy strict \
  --policy-file examples/sssv_phase3/sssv.policy \
  --signing-key "$KEY_DIR/sssv-private.pem" \
  --output "$OUT"

WASM_NAME="$(python -c 'import json,sys; m=json.load(open(sys.argv[1])); print(next(x["binary"] for x in m["artifacts"] if x["kind"] == "wasm-module" and x["act"] == "main"))' "$OUT/manifest.json")"

python -m examples.sssv_web_demo.app \
  --artifact "$OUT/$WASM_NAME" \
  --trust-key "$KEY_DIR/sssv-public.pem" \
  --host 127.0.0.1 --port 8080
```

Example request:

```bash
curl -sS -X POST http://127.0.0.1:8080/validate \
  -H 'Content-Type: application/json' \
  -d '{"raw_balance":"417","raw_permitted":"true"}'
```

The preliminary `shera build` creates the module trust ledger required by the existing strict bring-mutation policy. The follow-on strict `build-native` reuses that evidence; it does not bypass the module trust gate.

## 5. Acceptance evidence

The P5 acceptance tests cover:

1. The shared Phase 4-D malformed integer corpus is rejected before authenticated WASM dispatch; malformed boolean input is also rejected.
2. Every `PARITY_VECTORS` case is checked against the authenticated WASM result tag and value; domain breaches become `QUARANTINED`.
3. A tampered signed WASM module raises `NativeAuthenticationError` before Wasmtime module creation.
4. The pure HTTP handler maps malformed/domain-breach/valid outcomes to 400/422/200 and returns proposed state without mutating the caller's state.
5. The WSGI application is tested without networking; a 422 leaves in-memory balance unchanged and a 200 `ResultOk` commits the new balance.

Final P5 dedicated Runner step:

```text
test_http_handler_maps_400_422_200_without_socket_and_commits_only_validated ... ok
test_malformed_host_corpus_is_rejected_before_wasm_dispatch ... ok
test_parity_vectors_match_authenticated_wasm_result_tags_and_values ... ok
test_tampered_signed_wasm_is_rejected_before_wasmtime_module_creation ... ok
test_wsgi_application_uses_same_http_mapping_without_network ... ok
Ran 5 tests in 0.596s
OK
```

The same final Runner's full unit suite reported `Ran 607 tests in 36.355s` and `OK`. The P5 step and the complete GitHub Actions `validate` job concluded successfully.

## 6. Honest limitations

This demo proves the tested end-to-end path for the existing SSSV Phase 3 integer/boolean fixture: untrusted host text is normalized, Shera executes from an authenticated WASM artifact, guard traps are quarantined, and the reference host commits state only after a validated result.

It does **not** establish blanket production readiness. Specifically:

- The standard-library WSGI server is single-threaded; concurrent request scheduling and state consistency are not addressed.
- State is process-local in-memory data, not durable transactional storage.
- Authentication/authorization of HTTP callers, CSRF controls, rate limiting, TLS termination, observability, secret rotation, deployment hardening, and multi-process coordination are outside scope.
- Garbage-collection and lifetime stress remain OPEN in the SSSV program.
- The demo exercises one checked-in SSSV Phase 3 integer/boolean fixture and the existing `Result<Int,Int>` ABI, not arbitrary Shera programs or all WASM ABI types.
- Z3, the compiler/toolchain, the signed manifest and trust-key handling retain their previously documented trust boundaries; P5 does not expand the formal claims of P3/P3.1/P4.0.

Use this package as a reference integration pattern and a testable milestone answering when Shera can be used as an application component—not as a production certification.

## 7. P6 — Startup Trust Boot

**Status:** implemented and validated on the P6 branch. This is a startup trust check for the checked-in SSSV integration, not a blanket production certification.

### Baseline audit (A1–A2)

Before P6, `SSSVHostValidator.__init__` only recorded the input paths and act name:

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

Manifest signature and artifact digest authentication therefore happened only when `validate()` called the authenticated executor. P6 adds an explicit constructor-time check before the validator can be passed to the WSGI application.

The P4.0 `cmd_recheck_artifact` already authenticated the manifest and re-solved every signed `PROVEN` obligation query without loading or executing the artifact. P6 extracted that re-solve logic into `src/ledger/native_recheck.py::recheck_authenticated_obligations`; the CLI remains a wrapper around the same authentication and recheck operations. Its JSON output, stderr classifications, `EXIT` mapping, and 8-second wall-clock deadline semantics are retained. The deadline still starts before trust-key/artifact/manifest reads and signature verification.

### Startup sequence

`SSSVHostValidator(artifact_path, trust_key_path, act_name="main", deep_recheck=False)` now performs Trust Boot during construction:

1. Read the artifact and sibling `manifest.json` through no-follow file descriptors. Each opened descriptor must refer to a regular file; the bytes are read from that descriptor.
2. Hash the artifact bytes and call `verify_native_manifest` with the external Ed25519 public trust key, binary name, and actual SHA-256 digest. This checks the signed manifest/proof-carrying evidence and the artifact digest. The requested WASM act is also required to resolve uniquely and is rejected for a signed `BREACH` or `UNKNOWN` without retained runtime guards.
3. With `deep_recheck=False`, successful startup records `trust_status="verified"`. The signed manifest/proof chain and artifact digest are verified, but no independent Z3 re-solve is claimed.
4. With `deep_recheck=True`, the shared P4.0 recheck helper re-solves the embedded queries for every obligation whose signed verdict is `PROVEN`, under the existing total 8-second budget. Only a complete recheck with no preserved producer `UNKNOWN` returns `trust_status="deep-verified"`.

Any signature/digest/authentication error, malformed evidence, SAT/BREACH result, solver UNKNOWN, producer UNKNOWN, timeout, or unavailable solver causes construction to raise `TrustBootError`. This is a product startup signal, deliberately separate from the runtime EXIT/error taxonomy. The WSGI application is not created and the listening server is not opened when Trust Boot fails.

Per-request authentication remains in place: `validate()` still invokes `execute_authenticated_wasm_fd`. Thus the startup check is not used as a substitute for authenticating the exact artifact bytes that a later request will use; post-startup artifact replacement is still checked by the existing request executor.

### WSGI health endpoint

The demo runs the validator constructor before constructing the WSGI application or opening a socket. `make_application` also refuses a validator that does not carry a successful `verified` or `deep-verified` state. `GET /healthz` returns only one of these non-sensitive payloads:

```json
{"status":"ok","trust":"verified"}
```

or

```json
{"status":"ok","trust":"deep-verified"}
```

No trust-key value, key path, artifact path, or manifest path is returned. The demo exposes `--deep-recheck` to select the stronger startup re-solve mode.

### P6 acceptance evidence

Runner #770 (run ID `53108536472`, tested head `9b59c966deeff00b1b5079e027d920f4d52bf8c7`) completed with GitHub Actions API status `completed` and conclusion `success`. Both `validate` and the non-blocking archival diagnostics job completed successfully. The P4.0, P5, and P6 dedicated steps were `completed/success`.

Dedicated P6 step (`python -m unittest tests.host.test_sssv_trust_boot -v`):

```text
test_binary_or_manifest_tamper_rejects_boot_before_app_can_serve (tests.host.test_sssv_trust_boot.TrustBootTests.test_binary_or_manifest_tamper_rejects_boot_before_app_can_serve) ... ok
test_deep_recheck_refuses_original_unknown_and_never_promotes_it (tests.host.test_sssv_trust_boot.TrustBootTests.test_deep_recheck_refuses_original_unknown_and_never_promotes_it) ... ok
test_deep_verified_boot_rechecks_without_loading_or_executing_artifact (tests.host.test_sssv_trust_boot.TrustBootTests.test_deep_verified_boot_rechecks_without_loading_or_executing_artifact) ... ok
test_tampered_embedded_query_is_rejected_before_solver_helper (tests.host.test_sssv_trust_boot.TrustBootTests.test_tampered_embedded_query_is_rejected_before_solver_helper) ... ok
test_valid_artifact_boots_and_healthz_reports_only_trust_status (tests.host.test_sssv_trust_boot.TrustBootTests.test_valid_artifact_boots_and_healthz_reports_only_trust_status) ... ok

Ran 5 tests in 0.646s
OK
```

Full unit-suite result from the same Runner:

```text
Ran 612 tests in 25.852s
OK
```

### P6 limits

`verified` means the signed manifest/proof evidence and artifact digest were authenticated; it does not mean every embedded obligation was independently re-solved. Use `deep_recheck=True` when startup must also re-solve all signed `PROVEN` obligations. Z3 remains in the trusted computing base; this is not an LFSC proof-object checker.

The reference WSGI server remains single-threaded and state remains process-local/in-memory. Durable transactional state, concurrent/multi-process coordination, and GC/lifetime stress remain OPEN. The P6 result validates the checked-in SSSV Phase 3 integration path only; it is not blanket production certification.

## 8. P7 — Strict Policy Trust Mandate

P7 makes the demo's startup recheck mandatory. The `--deep-recheck` CLI switch has been removed from the reference web demo, and its `main()` function always constructs the validator as follows:

```python
validator = SSSVHostValidator(
    args.artifact, args.trust_key, act_name=args.act,
    deep_recheck=True,
)
```

The validator is constructed before `make_application()` and before `make_server()` opens the listening socket. An artifact without re-checkable obligation queries raises `TrustBootError`; the WSGI application is never created and no request is served.

`GET /healthz` now reports only:

```json
{"status":"ok","trust":"deep-verified"}
```

The response contains no trust-key path, artifact path, manifest path, or key bytes. The integration test starts the demo with a socket-free server stub, inspects the generated application and confirms `deep-verified`.

### Relationship to strict producer policy

P7 strict native builds must capture query evidence for every checked `PROVEN` or producer-`UNKNOWN` obligation. A strict build with failed/missing query capture is rejected before artifact/manifest publication. Strict foreign-boundary `UNKNOWN` is also rejected because its external body has no DSA-recheckable query. Development builds retain optional capture.

Legacy schema-v2 manifests without `obligation_queries` remain valid inputs to the existing manifest loader and legacy digest path. They are not bootable through this demo's mandatory deep Trust Boot: missing query evidence results in `TrustBootError`. This keeps loader compatibility separate from the stronger application startup mandate.

### P7 verified outcome and limits

Runner #776 (run ID `53112646360`) tested code head `1318ad9fc45acca0806d78616cee5168286c3e49`; GitHub Actions API reported `completed/success` for the whole `validate` job. P7's six focused tests and the 618-test unit suite both passed. Full raw RED and GREEN details are maintained in `HONESTY.md`.

Z3 remains in the trusted computing base; LFSC proof-object checking remains OPEN. The WSGI sample remains single-threaded and state remains in-memory; concurrency, GC/lifetime stress and durable state remain OPEN.