# Package Manager Progress — Jalur B

**Last updated:** 2027-01-01  
**Current phase:** B5 — Prebuilt Native Verifier & Zero-Python Package Path  
**B4 merge base:** `ff6d2ba21ef876543f74cc388d27002486f54f5a`  
**B5 branch:** `b5-prebuilt-zero-python-package`  
**B5 PR:** [#77](https://github.com/karyaberkah2025/Shera/pull/77) — OPEN, not merged.

## Verified baseline

- B4 is merged into `main` at `ff6d2ba21ef876543f74cc388d27002486f54f5a`.
- B4 introduced native duplicate-key rejection, source-hash verification, Ed25519 manifest authentication, and the supplied-local-manifest `shera build` trust gate.
- B4 Runner #868 (run ID `53160946820`) completed with GitHub Actions API conclusion `success`.

## B5 implementation

**Final B5 implementation commit:** `3fbdb7c47515347fcd520edc52045b85bbda386e`.

### W1 — Native verifier cache

- `cmd_pkg_verify` computes SHA-256 from the bytes of `native/shera_pkg_verify.c`.
- The executable is cached at `.shera/cache/native/shera-pkg-verify-<sha256>`.
- Compilation runs only when the hash-specific executable is absent or not executable. A temporary output is atomically renamed into the cache after a successful compile.
- The compile command includes `-Wall -Wextra -Werror`.
- `tests/test_b5_pkg_cache.py` patches subprocess execution and proves two verifier invocations cause exactly one compiler invocation and two executable invocations. Runner #873 reports `test_second_pkg_verify_call_does_not_recompile ... ok`.

### W2 — Zero-warning native compile

- The duplicate-key scanner and source-hash verifier were reformatted to remove misleading one-line control flow.
- The dedicated CI compile uses `-std=c11 -O2 -Wall -Wextra -Werror`.
- Runner #873 passed this compile step. A warning would fail the step.

### W3 — Direct zero-Python verification proof

The B5 CI step compiles the native verifier once to `./shera-pkg-verify`, then invokes that executable directly from `tests/native_package_trust/run_native_shell.sh`. The shell step uses shell, jq, OpenSSL, and the native binary; it does not invoke Python.

Raw Runner #873 output:

```text
PASS direct-native valid.json exit=0
PASS direct-native duplicate-key.json exit=1 (TRUST REJECTED: duplicate keys in manifest)
PASS direct-native low-mutation.json exit=1 (mutation_score)
PASS direct-native tampered.json exit=1 (TRUST REJECTED: invalid signature)
PASS direct-native source-mismatch.json exit=1 (TRUST REJECTED: source_hash mismatch)
B5 ZERO-PYTHON PACKAGE VERIFICATION: 5/5 cases passed
```

**Claim boundary:** the native package-verification executable has a zero-Python invocation path. The Python `shera pkg verify` wrapper, broader CLI, parser, checker, DSA, lowering, and test orchestration remain Python-based. This is not a zero-Python toolchain and not self-hosting.

### W4 — Honest toolchain inventory

The layer-by-layer native/Python inventory, B6 roadmap, v1.0 self-hosting/bootstrap outline, and OPEN debt are recorded in [TOOLCHAIN-STATUS.md](TOOLCHAIN-STATUS.md).

### W5 — Full CI acceptance

- Runner #873, run ID `53164069871`: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53164069871).
- GitHub Actions API: `status=completed`, `conclusion=success`.
- The unified acceptance pack reported `Ran 649 tests` and `OK` twice.
- The complete `validate` job and the non-blocking M2 diagnostics job completed successfully.

## Engineering feedback loop — B5 RED to GREEN

- **Runner #870** (run ID `53163222431`) was RED. The strict native compile succeeded, and the existing B4 E2E remained 6/6, but the new shell-only valid fixture was rejected as an invalid signature.
- **Runner #871** (run ID `53163573848`) was also RED. Normalizing the fixture score to an integer did not fix the failure; the initial decimal-canonicalization hypothesis was insufficient.
- The final diagnosis was that jq's compact JSON output retained a trailing newline, while the verifier authenticates the canonical JSON bytes without that newline. The signer now removes the newline before signing, self-verifies the generated Ed25519 signature with OpenSSL, and asserts the manifest key ID matches the derived public-key ID.
- **Runner #873** then passed all five direct-native cases and the complete validation workflow.

## OPEN debt retained

- Dynamic runtime dependencies on json-c and OpenSSL libcrypto remain; static linking / vendored crypto is not complete.
- Differential fuzzing between the raw-byte duplicate-key scanner and json-c remains OPEN.
- No registry, downloader, or dependency resolver was added.
- No DSA, lowering, checker, or SSSV fixture changes were part of B5.


## B6 — Canonical JSON and native acceptance

- The Python `canonical_native_json` producer remains authoritative; the C verifier must reproduce its exact UTF-8 bytes.
- `canonical_copy` returns an explicit success status and writes the copied value through an output pointer. JSON null may therefore be represented by a NULL json-c pointer without being confused with allocation failure; object and array recursion, signature verification, and canonicalization use the status result.
- The raw scanner validates JSON number grammar and rejects duplicate decoded keys before canonicalization. The deterministic differential suite compares numeric output and parser acceptance, including the `1.` regression.
- The canonical corpus includes integer-looking floats, exponent boundaries, subnormal, DBL_MAX, escaping, Unicode, nested containers, and null in object and array positions. Python and native output are compared byte-for-byte and checked against SHA-256.
- Signed payload bytes come from native `--canonicalize`; jq does not define the bytes being signed.
- B6 completion is recorded only against a successful Actions run for the exact final commit. Static linking / vendored crypto remains OPEN; the toolchain is not zero-Python and is not self-hosting.


## B6 — final implementation evidence

**Implementation commit:** `81f68c1dfa3f318ec8c21942f22ad9158b338878`  
**Runner #908:** [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53173203109) — API `conclusion=success`, `head_sha=81f68c1dfa3f318ec8c21942f22ad9158b338878`.

- **Canonical corpus:** every JSON fixture in `tests/fixtures/canonical_json/` is an object-shaped manifest. Duplicate-key rejection is isolated at `tests/fixtures/canonical_json/rejection/duplicate-key.json`. The object corpus covers integral floats, exponent boundaries, subnormal, DBL_MAX, positive/negative zero, null in object and array positions, nested containers, escaping, Unicode, and key order.
- **Python/native parity:** the Python producer's canonical bytes match the committed expected byte vector and SHA-256; the native `--canonicalize` output matches the same bytes. The null-containing nested corpus passed byte-for-byte comparison.
- **Collision control:** canonical integer `1` is `{"value":1}`; floating-point `1.0` is `{"value":1.0}`. The native Ed25519 test signs the integer payload and rejects the float-mutated manifest with `TRUST REJECTED: Ed25519 signature mismatch`.
- **Null-safe copy:** `canonical_copy(value, out)` returns an explicit status. Success may set `*out=NULL` for JSON null; recursive object/array paths and signature/canonicalization callers use the status and do not treat the NULL value as allocation failure.
- **Native acceptance:** `shera_acceptance_runner.c` compiled under `-Wall -Wextra -Werror`; Runner output: `PASS native-case-01 exit=0`, `PASS native-case-02 exit=1`, `NATIVE ACCEPTANCE: 2 passed, 0 failed, 2 total`. The duplicate-key suite control was rejected.
- **Differential fuzz:** fixed seed `0xB6C0FFEE`, 512 finite random doubles plus explicit numeric edge vectors; syntax acceptance compared against Python's strict JSON parser, and duplicate policy checked raw and decoded-equivalent keys including nested objects. The test's five-second upper bound passed.
- **Shell-only CI:** the B6 native acceptance/conformance step runs after B5 and invokes no Python. The unified v0.1.1 acceptance pack reported `Ran 652 tests` and `OK` twice on Runner #908. The full validate job and non-blocking M2 diagnostics job both completed successfully.

**Scope boundary:** static linking / vendored crypto remains OPEN. Shera is not a zero-Python toolchain and is not self-hosting. No registry/downloader, DSA, checker, lowering, or SSSV fixture changes were made for B6.
