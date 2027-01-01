# Shera Architecture Overview

## Identity

Shera is a Formally Verified Systems Programming Language. Its defining engineering direction is **Trust as a Verified Resource**: trust evidence is checked by the compiler/toolchain, bound to the artifacts it describes, and enforced at the applicable build and execution boundaries.

Shera is intended to be easy to learn, fast, very safe, and lightweight. The compiler and runtime should absorb complexity where possible; source code should expose the guarantees and authority boundaries that matter without forcing programmers to manually manage verification machinery.

## The language vocabulary

Shera's source language uses a compact, deliberate vocabulary:

| Construct | Role in the language |
|---|---|
| `realm` | Names a module and verification boundary. It is not, in v0.1.2, a runtime actor or memory sandbox. |
| `act` | Declares an executable unit of behavior. |
| `pact` | Associates a contract with behavior. |
| `ask` | States a precondition. |
| `vow` | States a postcondition. |
| `bond` | Represents a linear resource with checked ownership/consumption rules. |
| `touch` | Declares effects and capability requirements. |
| `spawn` | Proposed actor-creation primitive in the v0.2.0 concurrency RFC; not implemented. |
| `channel<T>` | Proposed typed FIFO message channel in the v0.2.0 concurrency RFC; not implemented. |

The combination of these terms, their defined semantics, and their integration with trust accounting is a distinctive Shera design. The concepts underneath have prior art: contracts, linear ownership, and effect systems are established areas of programming-language research. Shera's canonical specification itself distinguishes adaptation of prior art from the particular synthesis it proposes. Do not claim that every individual concept is unprecedented.

## Trust pipeline

At a high level, Shera connects:

1. **Source contracts and types** — explicit behavior, data, effects, and resource ownership.
2. **Static checking and verification** — supported obligations are checked; unsupported obligations remain `UNKNOWN`.
3. **Evidence and ledger** — source, compiler, specification, policy, verification, and artifact identities are recorded.
4. **Build and distribution** — artifacts carry metadata and, where supported, authenticated evidence.
5. **Execution boundary** — strict loaders enforce the policy and trust evidence supported by the selected target.

The exact guarantees differ by feature and backend. See [implementation status](../engineering/implementation-status.md), [proof-carrying artifacts](proof-carrying-artifacts.md), and [HONESTY.md](../../HONESTY.md).

## Concurrency direction

The current v0.1.2 contract defines `bond` linearity for existing sequential act flows and `realm` as a verification/module boundary. It does not yet define concurrent actors or data-race freedom.

The proposed v0.2.0 RFC adds actors, `spawn`, typed FIFO `channel<T>`, `send`, `receive`, `await`, and `flow async`. Its core direction is actor-local mutable state plus explicit message passing and linear ownership transfer. This is a specification proposal only: no concurrency implementation or data-race-freedom claim is made. Deadlock freedom is explicitly outside the proposed verifier guarantee.

## Authority and document hierarchy

- The active binding language contract is [SHERA-SPEC v0.1.2](../../spec/SHERA-SPEC-v0.1.2.md).
- The v0.2.0 concurrency document is a reviewable RFC draft, not a second canonical specification.
- Implementation status and honesty records describe what is actually implemented and tested.
- Architecture documents explain design decisions; they do not override the canonical specification.

When documents disagree, the active canonical specification governs language semantics. When an implementation or design document overstates implementation status, the code and reproducible acceptance evidence govern capability claims.
