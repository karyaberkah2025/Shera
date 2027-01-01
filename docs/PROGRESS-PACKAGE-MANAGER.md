# Package Manager Progress — Jalur B

**Last updated:** 2027-01-01  
**Phase:** B1 — Native Package Trust Verification foundation  
**Branch:** b1-native-package-trust-verification  
**Base:** main at 32285eb09bd4b636f20c117885267ab871e0f95a (A5/A6 merge)

## Facts established from repository inspection

- A5/A6 concurrency work is already merged into main at [32285eb](https://github.com/karyaberkah2025/Shera/commit/32285eb09bd4b636f20c117885267ab871e0f95a).
- Existing native artifact authentication is implemented in [src/ledger/native_auth.py](https://github.com/karyaberkah2025/Shera/blob/main/src/ledger/native_auth.py): it checks an Ed25519 envelope, trusted key identity, the signed manifest payload, proof leaves/root, and the selected binary digest.
- Existing shera test supports a native suite mode that builds and executes the exact standalone native executable selected from its manifest. The suite driver itself is currently Python-hosted; [docs/tooling/testing.md](https://github.com/karyaberkah2025/Shera/blob/main/docs/tooling/testing.md) explicitly records that compiler-internal/verifier tests remain Python-based.
- B1 adds a closed schema-v1 package manifest contract and a dependency-free Python reference policy gate. The reference gate requires the caller to authenticate Ed25519 first; it does not claim signature cryptography is complete in this B1 slice.
- B1 adds native-executable .sx acceptance vectors for the mutation threshold and critical-realm UNKNOWN decision. These exercise equivalent policy predicates in generated native binaries; they do not yet exercise a native JSON parser or Ed25519 package-signature verifier.

## Implemented in this branch

- docs/rfc/package-manifest-spec.md: canonical manifest, Ed25519 envelope, source hash, obligation summary, mutation score, and fail-closed policy.
- src/ledger/package_trust.py: standard-library-only manifest validation and trust-budget decision.
- tests/ledger/test_package_trust.py: reference-policy edge-case tests.
- tests/native_package_trust/: native .sx policy-gate suite, invoked with shera test.
- CI step for the native policy-gate suite.

## Verified acceptance evidence

- Implementation commit: [aa8f065949666d98280169e9a9af2dce57bc6a2b](https://github.com/karyaberkah2025/Shera/commit/aa8f065949666d98280169e9a9af2dce57bc6a2b).
- GitHub Actions Runner #851, run ID `53151860453`: [API conclusion SUCCESS](https://github.com/karyaberkah2025/Shera/actions/runs/53151860453). The `validate` job and the separate non-blocking M2 archival diagnostics job both completed successfully.
- The CI step `shera test tests/native_package_trust` reported **5/5 native executable cases passed**: mutation threshold accepted/rejected, critical UNKNOWN rejected without explicit allowance, UNKNOWN accepted only with explicit allowance, and the no-UNKNOWN control.
- The full unittest discovery acceptance reported **648 tests passed**, repeated twice with `OK`. The nine `PackageTrustTests` reference-policy cases are included in the full discovery output and each reported `ok`.
- No claim is made that the entire package manager is native yet: the current suite orchestration is Python-hosted, and package JSON/Ed25519 authentication plus the `shera pkg verify` build choke-point remain OPEN as documented below.

## Path to Zero Python

The immediate acceptance vector is written in Shera .sx and run in native mode by shera test. Each case is compiled to a standalone executable and the test asserts the executable's real exit/result, so the trust predicates are not validated only by a Python mock. The Python policy module uses only the standard library and is a temporary reference implementation.

There is an important boundary: the current shera test command still uses the Python CLI as its suite orchestrator, and package JSON/signature handling is not yet native. The next zero-Python step is to move the complete package path—strict JSON parsing, canonical serialization, Ed25519 verification against an external trust anchor, trust-budget evaluation, and the shera pkg verify / build gate—into a native C/WASM implementation or compiled Shera module. Then run the same positive and adversarial manifest corpus directly against that native verifier, without importing Python or JavaScript at runtime. The .sx suite remains the language-level behavioral contract while the runner is migrated.

## Explicitly not claimed

- No package registry, network download, or dependency resolver exists in B1.
- No production shera pkg verify command or build-blocking package-manager integration is claimed yet.
- The Python reference gate checks Ed25519 envelope shape only; cryptographic authentication remains a required caller precondition and must be implemented in the native package path before end-to-end release.
- src/dsa/solver.py, DSA proof logic, checker rules, and mutation engine are unchanged.

## Native acceptance boundary

The five native suite cases pass real generated standalone executables, but their inputs are deliberately reduced policy values (mutation score in basis points; critical UNKNOWN count plus explicit allow flag). They prove the native decision-table branches and fail/pass outcomes—not JSON parsing, source-hash recomputation, obligation-summary aggregation, or Ed25519 signature verification. Those remain required components of the future native `shera pkg verify` path. The current result is therefore a native policy-semantics proof, not an end-to-end package-authentication proof.
