# Shera Concurrency Security Guarantees — Phase 1

**Status:** A5/A6 hardening record; bounded native concurrency subset only. This document does not claim production-runtime completeness.

## Proven within the admitted Phase 1 subset

- The checker rejects the supported use-after-send and invalid direct-bond transfer patterns before lowering.
- The runtime SPSC channel claims one sender actor identity and one receiver actor identity. A second actor attempting to use an already-claimed endpoint is rejected.
- The native channel stores bounded payload bytes in a fixed-capacity FIFO. A successful bond send copies the bond representation into channel storage and then zeroes the sender's local C slot. Receive copies the payload to the receiver and zeroes the consumed queue slot.
- These properties establish exclusive endpoint access and single-owner transfer for the admitted sequential/cooperative actor execution paths. They are not a universal proof of zero data races across arbitrary FFI, host threads, unsupported control flow, or future backends.

## Explicitly OPEN / not guaranteed

- **Deadlock freedom:** not guaranteed. A cooperative scheduler cannot infer or break arbitrary wait-for cycles. A stalled await is reported as a defined deadlock/pending failure in the supported native path; this is detection of no progress, not a proof that all cycles are detected.
- **Starvation freedom:** not guaranteed. The current bounded FIFO ready queue has no formal fairness or scheduling-time bound.
- **MPMC:** not implemented. Channels are SPSC only. No multi-producer or multi-consumer semantics are claimed.
- **General suspension/resumption:** native lowering admits a restricted straight-line actor subset. It does not provide general continuation capture, arbitrary await points, or complete cancellation continuation semantics.
- **Overflow:** native bounded-channel send does not silently overwrite or corrupt queue contents. A full queue is surfaced as exit code 70 in the current restricted lowering rather than resumed as a general send continuation.
- **Invalid state:** malformed payload size, endpoint-owner mismatch, or inconsistent queue state is fail-closed with exit code 71.

## FFI and host capability boundary

A Shera bond that represents a host capability (for example, a file handle) must be treated as an opaque, uniquely owned capability token. A transfer is valid only if the sender relinquishes its usable reference before the receiver can use the transferred reference. Host adapters must not retain a mutable alias or concurrently invoke the same underlying capability while it is Shera-owned by an actor.

The current native lowering zeroes the sender's C value slot after a successful channel enqueue. **Zeroing a C struct is not, by itself, proof that the host resource has been revoked or that the host has no alias.** Therefore, FFI capability transfer is only safe under an adapter contract that guarantees unique ownership and no concurrent host access. General host alias revocation, asynchronous host callbacks, and cross-thread host access remain OPEN and must be audited before any broader FFI safety claim.

## Runtime exit contract

| Condition | Native result |
|---|---:|
| Channel full during an admitted send | exit 70 (SHERA_EXIT_CHANNEL_FULL) |
| Invalid endpoint/payload/runtime state | exit 71 (SHERA_EXIT_INVALID_STATE) |
| Await cannot make progress | exit 72 (SHERA_EXIT_DEADLOCK) |

These codes describe the restricted native implementation, not a general async task API.

## Acceptance boundary

A passing test suite validates only the exact tested compiler/runtime paths and commit. It does not prove universal race freedom, deadlock freedom, starvation freedom, FFI alias revocation, or MPMC correctness.
