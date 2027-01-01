# Documentation Index

This index groups maintained documents by their role. The root [README](../README.md) is the project entry point; [HONESTY.md](../HONESTY.md) is the authoritative capability-boundary record.

## Architecture
- [Architecture overview](architecture/overview.md) — identity, trust pipeline, language vocabulary, and document authority.
- [Professional language blueprint](architecture/blueprint.md) — strategic architecture and dependency-ordered roadmap.
- [Proof-carrying artifacts](architecture/proof-carrying-artifacts.md) — artifact evidence and loader trust.
- [Proof-object checker design](architecture/proof-object-checker.md) — independent proof-checking feasibility and limits.
- [Re-checkable evidence](architecture/recheckable-evidence.md) — evidence re-verification model.
- [SSSV host adapter](architecture/sssv-host-adapter.md), [Phase 4 E2E](architecture/sssv-phase4-e2e.md), and [threat model](architecture/sssv-threat-model.md).

## Concurrency
- [Safe concurrency architecture](concurrency/actor-model.md) — actor, ownership, channel, scheduler, and host-boundary design.

## RFCs
- [Safe Concurrency Semantics v0.2.0](rfc/SHERA-SPEC-v0.2.0-draft.md) — proposed normative extension; not canonical and not implemented.

## Engineering
- [Implementation status](engineering/implementation-status.md) — compiler, verifier, runtime, and backend boundaries.
- [Engineering capability ledger](engineering/capability-ledger.md) — evidence-based capability inventory.
- [Data and error handling design](engineering/data-and-error-handling.md) — F2 technical design.

## Tooling
- [Native Text ABI](tooling/native-text-abi.md) — direct Text ABI and lifetime contract.
- [Bounded generics](tooling/bounded-generics.md) — proof-carrying trait design and accepted scope.

## Tutorials
- [Quick-start tutorial](tutorials/quick-start.md) — install, write, verify, test, and build.

## Other maintained documentation
- [Standard-library readiness](../stdlib/README.md)
- Benchmark protocols and reports live under `bench/`.
- Example-specific guidance lives beside each example under `examples/`.
- Historical source and provenance are preserved under `history/`.
- The canonical specification and historical specification archive live under `spec/`.
