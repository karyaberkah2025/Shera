# Changelog

## 0.2.0 — 2026-12-30

This is the package/compiler implementation version. The canonical language contract remains SHERA-SPEC v0.1.2.

- Reconciled B1 and B3 acceptance status with same-commit Runner evidence.
- Documented accepted B1-G2 project-root std.io.read_text capability and bounded F2-C Option/Result map.
- Documented the accepted freestanding WASM backend and its explicit capability/import/ABI limits.
- Rewrote implementation documentation to match compiler, interpreter, native, WASM, and trust-ledger code on main.
- Added a real end-to-end strict WASM weak-transitive-bring rejection test.
- Updated package metadata and COMPILER_VERSION to 0.2.0. This intentionally changes compiler identity: module trust evidence and signed build manifests bound to the previous compiler version become stale and must be regenerated before strict reuse. The language contract/specification version does not change.
- Recorded the process Definition of Done: code, tests, documentation, gate status, and version metadata must be updated together in the same commit.

