# Changelog

This changelog records notable language, compiler, architecture, and documentation milestones. The active language contract is **SHERA-SPEC v0.1.2**; package/compiler releases use an independent version.

## 0.3.1 — 2026-12-30

- Added the bounded FileWriteCap host capability and UTF-8 write_text operation with scoped path handling and atomic replacement.
- Advanced the capability model with explicit read/write capability forwarding and host-boundary validation.
- Updated package/compiler identity to 0.3.1. Evidence and signed manifests remain bound to the compiler identity under which they were produced.
- Preserved the historical Task Manager source snapshot under history/web_tasks_7b69d3ea/ as an archival artifact, separate from active runtime code.

## 0.3.0 — 2026-12-30

- Added bounded direct UTF-8 Text operations to the DSA model using byte-sequence semantics.
- Added the manifest-driven Shera source test runner with run, prove, breach, and unknown expectations.
- Updated compiler/package identity to 0.3.0 and documented evidence invalidation across compiler identity changes.
- Clarified the dependency-ordered E1–E6 engineering roadmap and the bounded scope of the accepted Text and source-testing capabilities.

## 0.2.0 — 2026-12-30

- Consolidated the B1 project-root read capability, bounded Option/Result operations, and the freestanding WebAssembly target into the implementation documentation.
- Documented strict trust-ledger checks and the explicit capability/import/ABI limits of the admitted backend targets.
- Updated package metadata and compiler identity to 0.2.0. The canonical language contract remained v0.1.2.

## Architecture and capability milestones

- Defined the E1-C direct-Text ABI, UTF-8 validation, arena budget, and borrowed-view lifetime contract.
- Implemented bounded interpreter/native/WASM Text handling for the admitted direct-Text ABI.
- Established Shera Secure State Validator (SSSV) as the reference application direction, with explicit host capabilities, validation, and quarantine boundaries.
- Accepted bounded SSSV native and WebAssembly Result ABI paths and documented their target-specific constraints.
- Added proof-carrying artifact metadata, re-checkable obligation evidence, and a proof-object checker design.
- Defined the v0.2.0 actor-oriented concurrency proposal using actor-local mutable state, typed FIFO channels, and explicit linear ownership transfer. This remains an RFC design; it is not implemented in the active language/runtime.

## Repository documentation — P9

- Consolidated documentation into architecture, concurrency, engineering, RFC, tooling, and tutorial sections.
- Kept SHERA-SPEC v0.1.2 as the sole active canonical language specification and moved the v0.2.0 concurrency proposal into docs/rfc/.
- Added a repository contribution guide, documentation index, and architecture overview.
- Updated internal Markdown references and removed obsolete duplicate document locations.
