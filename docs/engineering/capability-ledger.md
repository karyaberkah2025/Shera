# Shera Engineering Capability Ledger

**Purpose:** distinguish implemented and tested compiler/runtime capabilities from design goals. This ledger does not promote specification text, a manifest, or a test fixture into a demonstrated product capability.

## Language and compiler foundations

| Capability | Current evidence status | Boundary |
|---|---|---|
| Lexer and parser | Implemented; exercised by unit and golden tests | Only the grammar represented by the current implementation is supported |
| Static type checker | Implemented for a documented subset | Unsupported or invalid constructs must not be treated as verified |
| Tier 1 runtime pact guards | Implemented in interpreter act execution; `shera run --tier=1` selects this path | Guards execute at runtime; this is not static proof |
| Tier 2 DSA | Implemented for a limited Bool/Int/IntN direct-return expression fragment using Z3; `shera run --tier=2` verifies before execution | 5-second solver budget; unsupported bodies, invalid types, external implementations, and unsupported proof bounds return `UNKNOWN` and retain interpreter guards |
| Tier 2 counterexamples | Generated for supported solver models | A counterexample must be replayed against actual interpreter semantics before a repair is accepted |
| Tier-aware lowering metadata | Implemented as a manifest representation; exact ask/vow expressions are retained as guard entries and only Tier 2 `PROVEN` obligations lose guards | The current build command does not emit a native executable or proof-carrying binary |
| Tier 3 | 30-second solver budget; replayable SAT counterexamples can report `BREACH`; UNSAT results remain `UNKNOWN` | No independent proof-certificate checker exists; longer timeout is not exhaustive proof and Tier 3 cannot claim `PROVEN` |
| Realm linking | Implemented for explicit `bring` graphs | Visibility/export semantics and full cross-realm verification remain incomplete |
| Host capability boundary | Implemented as an explicit allow-list with declared-effect checks | No default host capability is enabled; OS/device capabilities are not implemented |

## ABDR — Automatic Bug Detection, Explanation, Repair, and Re-verification

The specification requires four compiler/toolchain stages. Current code has partial components, not a completed end-to-end ABDR pipeline.

| Stage | Current status |
|---|---|
| Detect | Partial: type checking, Tier 2 DSA, runtime guards, and bounded mutation analysis detect selected bug classes |
| Explain | Partial: verifier reports include obligation, verdict, explanation, and counterexample for supported cases; source-span diagnostics are incomplete |
| Propose repair | Partial: mutation-based contract-gap suggestions exist; safe source patch generation is not implemented end-to-end |
| Re-verify | Not implemented end-to-end as an automatic repair loop |
| Tier 3 certificate generation and independent checking | Not implemented; fail closed as `UNKNOWN` |
| M6 Repair Validation Rate | Not yet measured |

The owner's `diskon_broken` case is a required positive/negative regression target. ABDR must not be marked complete until the four stages are connected and acceptance tests prove detection, evidence quality, safe patching, and re-verification.

## Operating-system target

**Status: DESIGN GOAL — NOT IMPLEMENTED.**

The long-term objective is a real, bootable operating system with the kernel and system software implemented in Shera. The current repository does not demonstrate:

- a bootloader or bootable image;
- a kernel entry point or interrupt/exception handling;
- physical or virtual memory management;
- process/thread lifecycle or scheduling;
- device drivers and hardware abstraction;
- filesystem and storage stack;
- system-call ABI, isolation, or user-space process execution;
- reproducible boot and system-level acceptance tests.

A future OS capability claim requires a reproducible bootable artifact, a declared emulator or hardware target, automated tests for the implemented subsystems, and explicit accounting of any non-Shera host/firmware components. Until then, OS readiness is **NOT IMPLEMENTED**, not partial proof.

## Evidence policy

- A design is not an implementation.
- A parser or unit test is not proof of a working OS.
- A lowering manifest is not an executable binary.
- `UNKNOWN` is never `PROVEN`.
- Runner RED results and their corrections remain part of engineering history; later GREEN results do not erase earlier failures.
- Update this ledger only when a reproducible test or artifact demonstrates a capability.
