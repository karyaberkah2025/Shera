# Shera Toolchain Status

**Snapshot:** 2027-01-01  
**B4 base:** `ff6d2ba21ef876543f74cc388d27002486f54f5a` (merged)  
**B5 implementation:** `3fbdb7c47515347fcd520edc52045b85bbda386e`  
**B5 validation:** Runner #873, run ID `53164069871`, GitHub Actions API conclusion `success`.

This inventory describes the current implementation, not the intended end-state.

## Implementation inventory

| Layer | Current implementation | Boundary |
|---|---|---|
| Package trust engine | Native C verifier using json-c and OpenSSL EVP | Signature, duplicate-key, source-hash, and trust-budget decisions execute in C. |
| Package verifier launcher/cache | Python CLI in `src/cli/main.py` | Hashes the C source, compiles on cache miss, then dispatches the executable. This wrapper itself still requires Python. |
| Zero-Python package verification | Direct native executable: `./shera-pkg-verify manifest public-key [source]` | The verifier executable runs without Python; it still dynamically links json-c and libcrypto. |
| Runtime | Native C artifacts/runtime for admitted native builds; Python interpreter remains available | Native execution is real, but not every Shera program or CLI execution path is native. |
| `.sx` test execution | `shera test` is Python-orchestrated; its `native` test mode invokes compiled native executables | Ordinary interpreter/proof test modes still use Python components. |
| Parser | Python | Not self-hosted. |
| Type checker | Python | Not self-hosted. |
| DSA / proof solver | Python with Z3 integration | Not a native Shera implementation. |
| Lowering / code generation | Python orchestration emits C for external native compilation | The generated native program executes as native code; the lowering implementation is not written in Shera. |
| CLI and build orchestration | Python | The command-line toolchain is not zero-Python. |
| Package registry / downloader | Not implemented | Explicitly outside B5 scope. |

## Roadmap

### B6 — Native acceptance and canonical JSON parity

The B6 branch adds a native fork/exec acceptance runner with per-case expected exit code, expected stderr substring, timeout, and aggregate exit status. Canonical output is checked byte-for-byte against the authoritative Python producer, including JSON null in nested objects and arrays, numeric edge classes, escaping, Unicode, and key ordering. A deterministic differential suite checks parser acceptance, decoded duplicate-key policy, and numeric canonicalization. The verifier's canonical deep-copy API uses an explicit success status so json-c's NULL representation for JSON null is not confused with allocation failure. The raw scanner validates JSON number grammar and duplicate decoded keys before canonicalization.

B6 is not complete until GitHub Actions reports success for the exact final branch head. Static linking / vendored crypto remains OPEN; this work does not make the parser, checker, DSA solver, or CLI self-hosted and does not claim a zero-Python toolchain.

### v1.0 — Self-hosting

Target a compiler implementation written in Shera, with a documented bootstrap sequence:

1. Maintain a trusted seed compiler/toolchain that can compile the first Shera compiler.
2. Build the Shera-written compiler with that seed.
3. Rebuild the compiler using the newly built compiler.
4. Compare reproducible outputs and verify the resulting compiler artifacts.
5. Define how the seed compiler is audited, versioned, and replaced.

This is a roadmap only. Shera is **not self-hosting** today.

## Open engineering debt

- **Static linking / vendored crypto:** the verifier currently depends on dynamically linked json-c and OpenSSL libcrypto. Static linking or a deliberately vendored crypto/dependency strategy remains OPEN.
- **Differential parser fuzzing:** the custom raw-byte duplicate-key scanner and json-c parser must be fuzzed together. Escaped-key equivalence, malformed nesting, Unicode, truncation, and parser disagreement remain OPEN.
- **Python orchestration:** CLI, parser, checker, DSA, lowering, and much of the test orchestration remain Python. B5 does not claim a zero-Python toolchain.
- **Registry / downloader:** not implemented and not part of B5.

## B6 evidence boundary

The B6 CI layout retains a shell-only native acceptance step after B5 and a separate seeded Python differential test. The shell-only step compiles and invokes the native verifier and acceptance runner without Python. The complete workflow must also pass the existing unified acceptance pack.

## B5 evidence boundary

Runner #873 compiled `native/shera_pkg_verify.c` using `-std=c11 -O2 -Wall -Wextra -Werror`, then ran five direct native cases from a shell-only step. The shell step did not invoke Python. The full validation workflow also completed successfully, including the 649-test acceptance suite run twice. See [Runner #873](https://github.com/karyaberkah2025/Shera/actions/runs/53164069871).


## B6 evidence — canonical JSON and native acceptance

**Implementation commit:** `81f68c1dfa3f318ec8c21942f22ad9158b338878`  
**Runner #908:** [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53173203109) — `conclusion=success`; the run's `head_sha` exactly matches the implementation commit.

The native verifier preserves the Python `canonical_native_json` contract (UTF-8, sorted keys, compact separators, non-ASCII preserved, non-finite values rejected). Its double formatter retains `put_zeros`, Python's `decpt <= -4 || decpt > 16` notation boundary, explicit `0.0/-0.0`, and fail-closed `isfinite` handling. `canonical_copy` has an explicit status/out-parameter contract so JSON null is valid data, not an allocation failure.

The canonical manifest corpus is object-shaped; duplicate-key rejection is kept in a separate `rejection/` fixture. Native canonical bytes equal the Python expected bytes and SHA-256, including nested object/array nulls. The integer-versus-float Ed25519 collision control rejects signature transfer. The native runner reports 2/2 cases passed, and deterministic differential fuzz passes its under-five-second bound. Runner #908's shell-only B6 step passed after B5; the unified acceptance pack passed 652 tests twice.

Static linking / vendored crypto remains OPEN. The package verifier's direct native path does not make the overall CLI, parser, checker, DSA, or lowering zero-Python, and Shera is not self-hosting.
