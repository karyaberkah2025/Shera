# Package Manager Progress — Jalur B

**Last updated:** 2027-01-01  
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
- **Native verification PoC implemented and tested** is not yet claimed: the first Runner caught a repository file-domain violation. The C source has been moved to `native/` and the workflow will re-run the executable cases. The claim becomes factual only after all three binary exit-code cases and the full workflow pass.
- Full-suite status is determined by the complete GitHub Actions run, not by this PoC step alone.

## Path to Zero Python

The native C binary is the trust-decision engine in this PoC. Python is used only to compile/launch the executable and assert its process exit codes, analogous to a temporary harness. The next migration removes even that harness from the product path: add a native `shera pkg verify` command that invokes the compiled verifier directly, then move the test orchestration into the already-native `shera test` execution model or a small C/WASM acceptance runner. Python may remain in CI for unrelated legacy suites, but it must not parse the package, calculate trust, authenticate signatures, or decide whether a package may build.

## Security boundary

This PoC proves native JSON reading and the two specified trust-budget rejection predicates only. It does not yet prove package authenticity. Until Ed25519 verification, canonical payload binding, source-hash recomputation, strict duplicate-key handling, and authenticated policy selection are implemented, a successful PoC result is not sufficient to authorize a production build.
