# Package Manager Progress — Jalur B

**Last updated:** 2027-01-01  
**Phase:** B4 — Strict Manifest Canonicalization & Build Gate  
**Branch:** b3-native-package-verify-ed25519-cli
**Phase:** B2 — Native Trust Verification Binary PoC  
**Branch:** b2-native-package-verify-poc  
**Base:** main at e6b5f46fbdbd80788ef0c04001d0ed1982f9374e (B1 merge)

## Verified repository baseline

- B1 is merged into main at [e6b5f46](https://github.com/karyaberkah2025/Shera/commit/e6b5f46fbdbd80788ef0c04001d0ed1982f9374e).
- B1's .sx tests prove native execution of policy predicates, not native JSON parsing or package signature verification.
- `src/ledger/package_trust.py` remains a Python reference implementation. It is not the runtime engine of the B2 C executable.

## Native Verification PoC

### Implemented in this branch

- `native/shera_pkg_verify.c` is a standalone C program. It receives exactly two arguments: a manifest path and a public-key PEM path.
- The C binary reads the manifest itself (maximum 1 MiB), parses JSON with the native `json-c` library, checks `mutation_score >= 0.80`, and rejects `UNKNOWN` or `BREACH` counts in listed realms.
- For this PoC, every listed realm is treated as critical. This is intentionally fail-closed and conservative because the current manifest contract does not yet carry an authenticated critical-realm policy.
- Exit contract: 0 means the implemented native policy predicates passed; 1 means malformed/rejected manifest or trust-budget failure; 2 means invocation or input-file failure.
- `tests/native_package_trust/run_native_poc.py` is only a thin orchestrator: it compiles the C source, launches the resulting executable against three JSON fixtures, and asserts the executable's actual exit code and output. Python does not evaluate the trust decision.
- CI installs `libjson-c-dev` and runs this binary PoC separately from the existing Shera .sx policy suite.

### Explicit limits — not yet implemented

- **Ed25519 is NOT verified by this PoC.** The PEM file is checked for readability only. The fixture signature is test data, not authenticated evidence. Do not use this executable as a production package-authentication gate.
- Source-hash recomputation, complete schema/canonical-JSON validation, aggregate-versus-per-realm count consistency, authenticated policy loading, and signature binding are not yet implemented in the C binary.
- `json-c` is an external native C dependency; this PoC removes Python/JavaScript from the verification decision, but it is not yet a self-contained toolchain with zero external libraries.
- Duplicate JSON object-key rejection is not guaranteed by this PoC's current json-c parsing path and remains a hardening item.
- The public-key argument is reserved for the next Ed25519 integration step; it must not be interpreted as proof that the signature has been checked.

## Test evidence

- The B2 executable test is wired into GitHub Actions as `B2 native package manifest verifier PoC`.
- Runner #856, run ID `53154107530`: [GitHub Actions API conclusion SUCCESS](https://github.com/karyaberkah2025/Shera/actions/runs/53154107530). Both `validate` and the separate non-blocking M2 archival diagnostics job completed successfully.
- Native executable output from that run: `valid.json` exit 0; `low_mutation.json` exit 1 with `mutation_score 0.420000 is below 0.80`; `critical_unknown.json` exit 1 with `UNKNOWN obligation in realm 'demo.unknown'`. Final harness line: `NATIVE PACKAGE VERIFY POC: 3/3 executable cases passed`.
- The same Runner's repository hygiene test `test_h2_repo_file_domains_and_every_sx_source_parse` passed after the C source was moved to `native/`.
- **Native verification PoC implemented and tested.** Runner #856 compiled and executed the standalone C binary: valid manifest returned exit 0; low mutation score returned exit 1; critical-realm UNKNOWN returned exit 1. The same Runner completed the full `validate` job with conclusion SUCCESS. The first Runner's file-domain failure was corrected by placing the handwritten C implementation under `native/`.
- Full-suite status is determined by the complete GitHub Actions run, not by this PoC step alone.

## Path to Zero Python

The native C binary is the trust-decision engine in this PoC. Python is used only to compile/launch the executable and assert its process exit codes, analogous to a temporary harness. The next migration removes even that harness from the product path: add a native `shera pkg verify` command that invokes the compiled verifier directly, then move the test orchestration into the already-native `shera test` execution model or a small C/WASM acceptance runner. Python may remain in CI for unrelated legacy suites, but it must not parse the package, calculate trust, authenticate signatures, or decide whether a package may build.

## Security boundary

This B3 implementation proves Ed25519 authentication of the canonical manifest payload before native trust-budget evaluation. It does not yet recompute source_hash, fully enforce the closed schema and aggregate/per-realm count consistency, reject duplicate JSON keys, or load a separately authenticated policy. Those gaps mean this is not yet a production package-build gate.


## B3 — CLI integration and Ed25519 hardening

### Implemented and verified by Runner #863

- `shera pkg verify <manifest> --public-key <key.pem>` dispatches directly to a compiled C verifier. The Python CLI wrapper only compiles and launches the executable, then returns its exit status; it does not inspect trust fields or decide acceptance.
- `native/shera_pkg_verify.c` uses OpenSSL EVP Ed25519 verification and PEM public-key loading. It checks the public-key `key_id` as SHA-256 of the raw 32-byte Ed25519 key.
- Signature authentication is performed before `mutation_score` or `obligations_summary` is evaluated. The signed payload is the complete manifest with `signature` omitted and recursively lexicographically ordered JSON keys, compact UTF-8 JSON.
- The E2E harness creates ephemeral Ed25519 keys, signs valid/low-score/critical-UNKNOWN manifests, then mutates a signed manifest and expects `TRUST REJECTED: invalid signature`.
- CI installs `libssl-dev` for OpenSSL headers and `libjson-c-dev` for bounded JSON parsing. Runtime/link dependencies: OpenSSL `libcrypto` and json-c.

### Security limitations — do not overclaim

- This implementation authenticates the Ed25519 signature and checks trust-budget predicates. It does not yet recompute `source_hash`, fully enforce the closed manifest schema/count consistency, reject duplicate JSON keys, or load a separately authenticated policy file. All realms continue to be treated as critical (fail-closed).
- Canonical JSON interoperability must remain covered by cross-implementation fixtures. JSON number formatting and Unicode escaping must match SheraCanonicalJSON; do not call this production-ready until those edge cases and malformed-input cases are tested.
- The public key is an external trust anchor supplied by the caller. No registry, downloader, or dependency resolver is included.
- Runner #863 (run ID `53156473149`) completed with API conclusion `success`; both `validate` and the non-blocking M2 archival diagnostics jobs succeeded.

### Path to Zero Python

`shera pkg verify` invokes the native executable directly after compiling it when needed. Python is only CLI process orchestration and a temporary E2E fixture/harness tool; it is not the verifier. The next step is to make `shera test` execute native package-verifier fixtures itself (or add a C/WASM acceptance runner), then remove Python from this feature's test path. The production verification decision remains in C/OpenSSL EVP.


### Runner #863 executable evidence

- Native CLI valid signed manifest: exit 0 — `TRUST ACCEPTED: Ed25519 signature and native trust budget passed`.
- Signed low-mutation manifest: exit 1 — `TRUST REJECTED: mutation_score 0.420000 is below 0.80`.
- Signed critical-UNKNOWN manifest: exit 1 — `TRUST REJECTED: UNKNOWN obligation in realm 'demo.unknown'`.
- Tampered signed manifest: exit 1 — `TRUST REJECTED: invalid signature`.
- E2E harness: `NATIVE PACKAGE VERIFY E2E: 4/4 cases passed (including tampered signature)`.
- Native `.sx` policy suite: `Summary: 5/5 passed; 0 failed.`
- Runner #863: https://github.com/karyaberkah2025/Shera/actions/runs/53156473149 (API conclusion SUCCESS; full `validate` job and M2 archival diagnostics both succeeded).


## B4 — Strict manifest canonicalization, source hash, and build gate

Strict canonical JSON (duplicate keys rejected) and source_hash verification are now enforced natively. Package verification is a hard gate for `shera build`.

- Native `native/shera_pkg_verify.c` scans original JSON bytes recursively before trust evaluation and rejects duplicate object keys, including escaped-equivalent key strings, with `TRUST REJECTED: duplicate keys in manifest`.
- The native verifier accepts an optional third argument containing the package source file. It computes SHA-256 over source bytes and compares the digest with the signed `source_hash`; mismatch fails closed with `TRUST REJECTED: source_hash mismatch`.
- `shera pkg verify` exposes `--source` and passes it directly to the native binary. Python remains a process launcher only; duplicate-key and source-digest decisions occur in C.
- `shera build` accepts repeated `--dependency-manifest` inputs and verifies each through `cmd_pkg_verify` before loading or compiling project source. It requires `--package-public-key` or `SHERA_PACKAGE_TRUST_PUBLIC_KEY`; any verifier failure aborts with `Build aborted: dependency failed strict trust verification`.
- No registry, downloader, or DSA solver/proof-logic changes are part of B4.
- The hard gate applies to local dependency manifests explicitly supplied to `shera build`; automatic registry discovery/resolution remains out of scope.
- B4 CI evidence will be recorded only after GitHub Actions reports the final validation workflow conclusion as `success`.


## B5 — Prebuilt native verifier and zero-Python package path

The B5 implementation commit is recorded in Git history; its GitHub Actions run is the acceptance authority. The CLI hashes `native/shera_pkg_verify.c` and caches the executable at `.shera/cache/native/shera-pkg-verify-<sha256>`. A second invocation reuses the executable without starting the compiler. Native compilation uses `-Wall -Wextra -Werror`.

The dedicated B5 shell acceptance step compiles the executable once and invokes it directly as `./shera-pkg-verify manifest public-key [source]` for valid signature, duplicate-key rejection, low mutation score, tampered signature, and source-hash mismatch. The step uses shell, jq, OpenSSL, and the native executable; it does not invoke Python.

**Claim boundary:** zero-Python package verification path only. The Shera CLI and broader toolchain remain Python-orchestrated. This is not self-hosting and is not a zero-Python toolchain.
