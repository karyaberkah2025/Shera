# Shera Concurrency Implementation Map — A1/A2

**Status:** A3 parser and static ownership-checker extension implemented; runtime and lowering remain future work.  
**Base:** current `main`, canonical `spec/SHERA-SPEC-v0.1.2.md`, and `docs/concurrency/actor-model.md`.  
**Companion contract:** `docs/concurrency/semantics-spec.md`.  
**Scope:** identifies likely source modules for later A3–A5 and records hard exclusions.

## 1. Current source facts

The current checker registers bond declarations and calls `check_bond_ownership(act)` once for each act. That pass initializes a per-act `live` set from direct, non-capability bond parameters and walks the act's body. Calls to bond-typed act parameters remove the corresponding caller binding from that set. It rejects alias/copy, use-after-move, duplicate transfer, and live bonds at exits. It has no actor identity, task state, channel state, message queue, or inter-actor ownership graph.

The current AST in `src/ast/nodes.py` contains generic `Expr` and `Stmt` nodes plus `Program(realm, ...)`; it has no dedicated spawn/channel/send/receive/await nodes. The parser in `src/parser/parser.py` reads the current realm and declarations; the lexer in `src/lexer/lexer.py` tokenizes the current keyword set. The interpreter in `src/interp/interpreter.py` executes acts synchronously and has no actor scheduler. Existing `src/runtime/wasm_host.py` and `src/runtime/capabilities.py` implement synchronous host capability boundaries, not an async event protocol.

These observations are the current baseline, not a claim that the modules cannot evolve.

## 2. Source mapping and delivery status (A3–A5)

| Source path | Future responsibility | Planned change class |
|---|---|---|
| `src/lexer/lexer.py` | Recognizes `spawn`, `channel`, `send`, `receive`, `await`, `move`, and `on_cancel`. | **A3 implemented** |
| `src/ast/nodes.py` | Statement nodes carry explicit spawn move sets; expression nodes distinguish channel construction, send, receive, and await. | **A3 implemented** |
| `src/parser/parser.py` | Parses spawn/move blocks, `channel<T>`, `send[ch, value]`, `receive[ch]`, `await`, and `on_cancel` blocks. | **A3 implemented** |
| `src/checker/checker.py` | Validates channel payload transferability recursively; consumes direct bond bindings at send/spawn; rejects use-after-send; validates receive ownership and bond-channel cancellation fallback. | **A3 implemented (bounded scope)** |
| `src/interp/interpreter.py` | Later interpreter semantics for actor/task operations, suspension, continuation resumption, and parity with the formal rules. | Interpreter integration |
| `src/runtime/scheduler.py` *(new)* | Shera-owned deterministic ready queue, actor identities, task lifecycle, continuation scheduling, and event ingestion. | New runtime module |
| `src/runtime/channels.py` *(new)* | Bounded SPSC channel state, in-transit payload ownership, single-delivery receive, close/back-pressure outcomes. | New runtime module |
| `src/runtime/events.py` *(new)* | Typed immutable event records and request/sequence identity used to wake suspended actors. | New runtime module |
| `src/runtime/wasm_host.py` | Adapt WASM host completion notifications into the narrow event-queue protocol; no actor scheduling in the host. | Host adapter integration |
| `src/host/sssv_adapter.py` | Keep host-facing effects/capability checks intact while exposing only approved asynchronous event submission/completion. | Host adapter integration |
| `src/lower/lower.py` | Lower approved concurrency AST to scheduler/channel runtime operations for supported targets. | Lowering integration |
| `src/lower/parity.py` | Add cross-backend semantic parity checks for supported concurrency operations. | Acceptance/parity integration |
| `src/compiler/monomorphize.py` | Specialize supported `channel<T>` payloads only if generic lowering requires monomorphization; no unsafe erasure of ownership metadata. | Conditional compiler integration |
| `src/cli/main.py` | Expose only finalized diagnostics/inspection or execution options when the language feature is ready. | CLI integration |

New files listed as `(new)` do not exist in the current source tree. Their names are proposed module boundaries, not existing implementation claims.

## 3. A3 delivered checker rules and remaining obligations

A3 now models direct bond movement at send and spawn and received bond bindings. The complete future checker must model each bond payload as exactly one of:

[
ActorOwned(actor,bond) \mid ChannelOwned(channel,message,bond)
\mid HostOwned(host,bond) \mid Destroyed(bond)
]

It must prove that every control-flow path preserves uniqueness and that every transfer has one source and at most one destination. In particular:

1. `spawn` removes every explicitly moved bond from the parent's live set and introduces it only in the child actor's initial state.
2. `send` removes the payload from the sender and records it as channel-owned/in-transit.
3. `receive` removes exactly one message from the channel and introduces one receiver-owned binding.
4. `await` consumes one task/future handle; a task result containing a bond creates one new owned binding at the await site.
5. Channel/task endpoints cannot be duplicated, used after move, or abandoned in a live state.
6. Branch joins must agree on ownership state; loops must account for zero, one, and repeated iterations.
7. Cancellation, exceptional exits, and dynamic channel closure must preserve or explicitly resolve every live bond.

The checker must reject known-closed endpoint use and any use-after-move with stable, actionable diagnostics. Runtime checks are defense in depth, not substitutes for static ownership validation.

## 4. Runtime / FFI division of responsibility

The **host supplies an event queue and non-blocking event source only**. It may initiate OS/browser/WASM I/O and enqueue immutable completion events carrying request identity, source sequence, and typed result. It must not run Shera actor code, mutate actor heaps, own the ready queue, or decide actor scheduling order.

The **Shera scheduler controls execution**: it owns the ready queue, chooses the next runnable actor according to a documented deterministic policy, validates event/request identity, delivers messages, and resumes suspended continuations. The runtime must define queue overflow, cancellation acknowledgement, shutdown, and replay behavior before production claims.

The FFI boundary may receive immutable copied values, opaque capabilities, or explicitly transferred resources under a separately audited contract. It may not retain mutable aliases into actor-owned memory. Existing synchronous FFI behavior must remain unchanged until the async contract is implemented and accepted.

## 5. Hard exclusions and compatibility constraints

### Explicitly not changed in A3

- `src/dsa/solver.py`: **must not be modified** in Phase 1. The first concurrency safety gate is a dedicated linear ownership/data-flow checker, not an SMT proof of new state properties.
- `spec/SHERA-SPEC-v0.1.2.md`: canonical v0.1.2 remains byte-for-byte unchanged. This document is additive only.
- `src/interp/`, `src/runtime/`, `src/host/`, `src/lower/`, native/WASM backend code: no implementation in A3.
- Any tests, fixtures, golden files, benchmarks, generated artifacts, or dependency manifests.
- `.github/workflows/ci.yml`: must remain unchanged. The existing full validation workflow is the gate; this PR adds no special reduced workflow and no test bypass.

### Future implementation guardrails

- Do not weaken or bypass the existing per-act bond checker; extend it with inter-actor ownership state and preserve all existing diagnostics/semantics.
- Do not treat a realm as an actor or infer runtime isolation from module boundaries.
- Do not move scheduler policy into Python/C/JavaScript/WASM host glue. The host only provides event ingress/egress.
- Do not modify DSA/SMT solver to stand in for alias analysis or linear ownership checking.
- Do not claim zero data races until the complete transfer proof and runtime/FFI invariants pass adversarial acceptance.
- Do not claim deadlock freedom in Phase 1.

## 6. Future acceptance map (not executed in A1/A2)

A3: **implemented** lexer/parser/AST support and static checks for direct bond transfer, use-after-send, deep-immutable channel payloads, spawn move sets, receive ownership, and cancellation fallback. Positive/negative source fixtures are under `tests/concurrency/`.  
A4: remaining checker matrix: duplicate receive, closed endpoint, endpoint/task linearity, branch joins, loops, cancellation resource resolution, and all exceptional exits.  
A5: runtime/native/WASM acceptance for actual scheduling, SPSC delivery, suspension without host-thread blocking, event replay, closure/back-pressure, and FFI alias prevention.

The existing full CI suite must remain green on every docs-only PR. A successful docs-only run proves regression compatibility for the existing suite; it does not prove the future concurrency implementation or the zero-data-race theorem.
