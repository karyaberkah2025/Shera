# Changelog

## 0.3.0 — 2026-12-30

- Added an E1-A implementation candidate for valid UTF-8 runtime values, byte-wise length/equality/concatenation/contains, and matching Z3 sequence semantics over 8-bit bytes; acceptance is pending the exact-commit Runner.
- Added a dedicated E1-A acceptance suite for PROVEN, BREACH with a concrete fixed-input witness, UNKNOWN/fail-closed cases, UTF-8 multi-byte parity, invalid-UTF-8 runtime rejection, and explicit E4 deferral for Text nested in aggregates.
- Changed the DSA semantics identity so proof-cache entries from the previous Text-blind verifier cannot be reused.
- Updated compiler/package identity to 0.3.0; evidence and signed manifests bound to compiler 0.2.0 become stale and must be regenerated before strict reuse. The canonical language specification remains v0.1.2.
- E1-A is not CLOSED until its full acceptance suite passes on the exact commit and the gate is merged.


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
