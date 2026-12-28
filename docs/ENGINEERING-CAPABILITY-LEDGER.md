# Shera Engineering Capability Ledger

**Purpose:** record what has actually been implemented and verified in the repository, separately from the normative identity and design of the Shera programming language.

This ledger is evidence-oriented. A passing application experiment does not redefine Shera as a web language, and a design statement in the language specification does not become an implemented capability without tests.

## Verified application experiment: interpreter-hosted web task manager

- **Repository:** `karyaberkah2025/Shera`
- **Branch:** `main`
- **Verified commit:** `25faba8c5a7bc664333d9904f820e589ead18057`
- **Runner:** [GitHub Actions #291](https://github.com/karyaberkah2025/Shera/actions/runs/52336390826)
- **Workflow run ID:** `52336390826`
- **Result:** SUCCESS; 30 workflow steps completed.
- **Acceptance evidence:** unified v0.1.1 acceptance reported 262 tests; real Chromium browser created/completed/deleted a task; a second process observed persisted task data after restart.

### What this experiment demonstrates

1. A Shera program can be loaded and executed by the current interpreter.
2. A multi-realm application can use the tested resolver/linker subset.
3. Shera source implements the task workflow, input validation, request routing, and HTML composition.
4. Explicit Python host adapters provide bounded HTTP transport, HTML escaping, and JSON-file persistence.
5. A browser can interact with the running application through CRUD operations.
6. Task data survives a server process restart.

### Boundaries and non-claims

- This is a **web application**, not an operating system (OS).
- It is an interpreter-hosted, loopback-only, sequential local application.
- The Python host remains responsible for transport, storage mechanics, and selected boundary helpers.
- It does not prove native/WASM compilation, concurrency, production deployment, production-grade security, or performance comparable to Rust.
- It does not prove every Shera language feature or every application domain.
- This experiment is one capability entry, not the direction or definition of the Shera language.

## Automatic Bug Detection / ABDR status

The v0.1.2 specification defines four required stages: Detect, Explain, Propose Repair, and Re-verify. Current code provides components rather than the complete pipeline:

| Component | Evidence status |
|---|---|
| Tier 2 DSA contract checking | Implemented for a limited Bool/Int/IntN expression fragment |
| Counterexample generation | Implemented for solver models in supported cases |
| Runtime pact guards | Implemented in interpreter act execution and represented in Tier 1 lowering metadata |
| Mutation-based contract-gap detection | Implemented for a bounded mutation set |
| Concrete source-span diagnostics | Incomplete |
| Safe patch generation | Not implemented end-to-end |
| Automatic re-verification of proposed repairs | Not implemented end-to-end |
| Tier 3 independent proof-certificate checker | Not implemented; Tier 3 must fail closed as UNKNOWN |
| M6 Repair Validation Rate | Not yet measured |

The user's `diskon_broken` example is a required regression target for the next ABDR implementation. Until a dedicated acceptance run proves all four stages, ABDR remains **DESIGN / PARTIAL COMPONENTS**, not DONE.

## History policy

Runner failures and their corrections remain in the repository's historical engineering records. Later GREEN results do not erase earlier RED results. This ledger records the tested commit and scope; it must be updated only with verifiable evidence.
