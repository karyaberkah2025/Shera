# Package Manager Progress — Jalur B

**Last updated:** 2027-01-02  
**Current milestone:** B8 — measured program artifact economy and hard CI budgets

## Completed milestones and evidence

### B5 — Native package verifier path

- Native C verifier performs Ed25519 authentication, duplicate-key rejection, source-hash validation, and trust-budget checks.
- Runner #873 (run ID `53164069871`) passed the direct native verifier cases and the full validation workflow.
- Boundary: the Python `shera pkg verify` command remains Python-orchestrated. The direct C verifier executable is a separate native path.

### B6 — Canonical JSON and native acceptance

- Native canonical JSON reproduces the Python canonical byte contract; the raw scanner rejects malformed JSON and duplicate decoded keys.
- Implementation commit: `81f68c1dfa3f318ec8c21942f22ad9158b338878`.
- Runner #908 (run ID `53173203109`) completed with `conclusion=success` and matching `head_sha`.
- The canonicalizer accepts valid JSON values at the document root, including primitive and array roots; object manifests still omit the outer `signature` field from their signed payload.

### B7 — Static standalone toolchain binary

- Merge commit: `67c995c6953adc5dca4a042ad5e1dcdec7a8dcf6` (PR #79).
- Runner #922 (run ID `53179472043`) completed with `conclusion=success`; head `34b82f1d2c574cb7528714580086bacb127feee0`.
- `dist/shera` measured **6,751,568 bytes**; `file` reports a statically linked stripped ELF x86-64 binary and `ldd` reports `not a dynamic executable`.
- Supported native commands: `version`, `pkg verify`, `pkg canonicalize`, and `test`.

### B8 — Measured artifact economy and hard gates

**Implementation commit:** `6e0123002f6a4382b1bd52a5bc858238d8f385e6`.

**Enforcing Runner #934:** [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53260709293) — run ID `53260709293`, `conclusion=success`, head `12b14765509ac40ec475b8d70193aa86f6c24e41`.

- F1 `suite/native_e4_max.sx` / `max_Int`: executable 16,272 → 14,376 bytes; startup average 0.568155 → 0.577521 ms; WASM 294 bytes.
- F2 `examples/sssv_phase3/main.sx` / `main`: executable 16,544 → 14,376 bytes; startup average 0.560737 → 0.570376 ms; WASM 323 bytes.
- `-O2` and `-Os` both produced 14,376-byte executables for both fixtures. Aggregate startup favored `-O2`; that is the selected optimization level.
- Hard byte budgets: F1/F2 `.exe` 17,408 each; F1/F2 `.wasm` 2,048 each. `tools/artifact_budget.py --enforce` is the blocking CI gate.
- F2 follows P5: temporary project, `shera build --policy=development` to create module ledger, then `build-native --exe --policy=strict`. The strict trust gate is preserved.
- W6 differential regression test passed: both native canonicalize and verify reject trailing comma, comment, `.5`, `1.`, leading `+`, NaN/Infinity, and trailing garbage.
- `examples/sssv/main.sx` remains OPEN and outside executable scope (Text/List/capability/foreign).

See [artifact-budget.md](tooling/artifact-budget.md) for the complete measured table, flags, budgets, and OPEN boundaries, and [standalone-binary.md](tooling/standalone-binary.md) for the B7 binary's exact dependencies.

## Dependency and claim correction

- The B7 `dist/shera` executable is statically linked using the **system** `libcrypto.a` from OpenSSL **3.5.5**.
- `third_party/openssl/` contains only `LICENSE.txt`; OpenSSL source is not vendored. The claim that OpenSSL 3.0.13 is vendored is incorrect and must not be repeated.
- json-c source and headers are vendored under `third_party/json-c`.
- The B7 static binary is distinct from B8 program artifacts: `.exe` remains dynamically linked, `.so` receives only `-Wl,--strip-debug`, and WASM retains its existing strip flags.

## Self-hosting boundary

The package verifier's native execution path and the B7 static toolchain binary do **not** make Shera zero-Python or self-hosting. Parser, checker, DSA/proof, lowering, and general CLI orchestration remain Python-based. No B8 change modifies DSA/checker semantics, SSSV fixtures, or the static B7 toolchain binary.