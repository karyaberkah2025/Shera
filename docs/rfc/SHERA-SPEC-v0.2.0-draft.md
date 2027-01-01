# SHERA-SPEC-v0.2.0-draft.md

**Project:** Shera  
**Language:** `.sx`  
**Draft version:** 0.2.0  
**Status:** Proposed normative concurrency extension; NOT canonical and NOT implemented  
**Base contract:** `spec/SHERA-SPEC-v0.1.2.md`  
**Design record:** `docs/concurrency/actor-model.md` (PR #65, merged)  
**Scope:** Specification-only. This draft does not authorize compiler, parser, checker, interpreter, runtime, host, test, or CI implementation in this change.

---

## 0. Authority, compatibility, and honesty

1. The canonical binding contract remains v0.1.2 until this draft is reviewed, accepted, and promoted explicitly. This file is a proposed successor delta, not an implicit replacement.
2. All v0.1.2 rules remain in force unless this draft explicitly adds or supersedes a rule.
3. The words **MUST**, **MUST NOT**, **SHOULD**, and **MAY** are normative.
4. Syntax and semantics in this document are design proposals. Their presence does not mean that the current toolchain parses, checks, executes, or verifies them.
5. The concurrency guarantee is conditional: an implementation may claim data-race freedom only after the compiler, scheduler, channel runtime, cancellation paths, and every FFI/host boundary enforce the rules below and pass adversarial acceptance tests.
6. This draft does not claim deadlock freedom, starvation freedom, bounded latency, or deterministic ordering of external events.

## 1. Source micro-audit: v0.1.2 foundations

### 1.1 A1 — `bond` and `touch`

The current canonical specification states in §8.3:

> “Nilai bertipe bond bersifat linear: setiap nilai yang dibuat atau diterima harus dikonsumsi tepat satu kali pada setiap jalur keluar.”

It further states:

> “Transfer antar-act hanya melalui argumen/return bertipe `bond`; borrowing ditunda ke v0.2.”

This is the existing sequential ownership contract. It prevents duplication, use-after-move, and an unconsumed direct bond binding on an act exit path. It does not define actor identities, concurrent ownership, channel queues, or task cancellation.

The current §12 defines the effect vocabulary:

> “Efek v0.1: `IO`, `Net`, `Alloc`, `State<T>`, `Fail<E>`.”

and requires:

> “`State<T>` wajib dinyatakan pada act yang mengubah state.”

The current `touch` mechanism declares and propagates effects. It is not, by itself, an actor boundary, a scheduler, an asynchronous I/O protocol, or proof of memory isolation.

### 1.2 A2 — `realm` and current isolation

The current canonical specification states in §7:

> “Realm adalah **batas isolasi verifikasi**: verifikasi antar-realm hanya melalui `pact` publik (ini yang memungkinkan paralelisasi dan caching).”

A `realm` is therefore a module and verification boundary. Under v0.1.2 it is **not** a runtime actor, thread, heap, process, or memory sandbox. This draft does not retroactively reinterpret existing realms as concurrent actors.

## 2. Concurrency vocabulary and safety invariant

### 2.1 Actor

An **actor** is a scheduled execution unit with:
- one private mutable state domain;
- one logical task identity;
- an associated code `realm`;
- access to channel handles explicitly made available to its body; and
- no direct mutable-memory access to another actor.

A realm may host many actors. A realm is not itself an actor.

### 2.2 Data-race freedom

For any mutable memory location `m`, at most one actor may own or access `m` at a time. A second actor MUST NOT read or write `m` while another actor can mutate it. Immutable values may be observed by multiple actors only when their complete reachable representation is immutable.

The language-level invariant is:

**No shared mutable application state between concurrently executing actors.**

The channel queue is scheduler-managed synchronization state, not user-addressable shared application memory. Programs cannot obtain a pointer or mutable reference to its internal storage.

### 2.3 Ownership states

For an ordinary linear bond, exactly one of these ownership states MUST hold:
1. owned by one actor-local binding;
2. in transit as the payload of one accepted channel send; or
3. owned by one receiver after a successful receive.

A bond MUST NOT be in two states simultaneously. A bond MUST NOT be silently discarded when an actor exits, a channel is abandoned, or cancellation occurs.

Registered host capability bonds from v0.1.2 §8.3.1 are **not transferable messages** under this draft. They remain host-minted, scope-bound, and subject to their existing read-use rules.

## 3. Syntax and primitive semantics

### 3.1 Actor creation — `spawn [realm] { ... }`

Proposed form:

```shera
hold worker = spawn [workers.indexer] {
    flow async {
        hold item = await receive[inbox]
        -- actor-local work
        send[outbox, item]
    }
}
```

Normative rules:

1. `spawn [r] { body }` creates a child actor whose code is compiled for the declared target realm `r`. The expression returns a linear task handle `Task<T>`, where `T` is the body's result type.
2. The target realm MUST exist and be linked. Cross-realm calls remain subject to the public-pact boundary in the canonical specification; `spawn` does not grant private access to another realm.
3. Actor-local mutable state is created inside the actor. No mutable local, parameter, or state reference from the parent is implicitly captured.
4. A `bond` MUST NOT be captured by a `spawn` body. An ordinary bond may enter another actor only through a successful `send`/ `receive` transfer under §4.
5. The body MAY use channel handles explicitly available in its lexical environment. A channel handle is an opaque scheduler-managed communication capability; it exposes no direct access to the queue's mutable storage.
6. Other captured values MUST be immutable and deeply immutable. Until the compiler has a sound deep-immutability analysis, the admitted capture set is restricted to immutable scalar values and channel handles.
7. A task handle is linear. It MUST be consumed by `await` or `cancel`; it cannot be copied, silently dropped, stored in an unsupported aggregate, or detached.

### 3.2 Typed FIFO channel — `channel<T>`

`channel<T>` is an opaque, scheduler-managed FIFO mailbox handle. The proposed constructor is `channel[T]`, which creates an empty channel of message type `T`.

A channel:
- preserves FIFO order according to the scheduler's successful enqueue order;
- may be used by multiple actors through its opaque handle;
- never exposes its internal queue or a mutable pointer to a queued value;
- transfers each message as a value, never as a shared mutable alias; and
- remains live while referenced by actors or pending operations.

The initial admissible message set is deliberately conservative:
- immutable scalar values and `Text`;
- direct, ordinary, non-capability `bond` values; and
- no aggregate containing a `bond` until aggregate ownership is formally supported.

A send always moves its message value. There is no implicit message copy. The language does not introduce a general `Copy` trait or implicit cloning in this draft. If copying is added later, it MUST be restricted to types proven deeply immutable and explicitly marked copyable.

A channel handle is shareable because it grants access only to the scheduler's serialized message operations. This exception does not authorize sharing application state.

### 3.3 Sending — `send[ch, value]`

`send[ch, value]` atomically enqueues `value` at the tail of channel `ch`.

1. The static type of `value` MUST equal the channel's message type `T`.
2. On successful enqueue, ownership moves from the sender to the channel queue. The sender's binding is immediately considered moved and MUST NOT be read, assigned, or sent again.
3. The queue is the sole logical owner while the message is pending.
4. Enqueue does not execute receiver code and does not call into another actor's stack.
5. The initial draft defines an unbounded logical FIFO. Memory consumption remains subject to runtime resource accounting and `budget bounds`; bounded-channel/backpressure syntax is OPEN for a later revision.
6. A channel with queued linear messages MUST NOT be destroyed or silently abandoned. Runtime teardown MUST reject a non-empty queue unless every queued bond has been transferred to a receiver or an explicitly specified recovery path.

### 3.4 Receiving — `receive[ch]`

`receive[ch]` is an awaitable operation that returns one message of type `T`.

1. If the queue is non-empty, the scheduler removes its head and transfers exclusive ownership to the receiving actor.
2. If the queue is empty, the current actor is suspended. The scheduler remains free to run other ready actors.
3. A successful receive creates one receiver-owned binding; it does not copy the message.
4. The receiving actor MUST consume a received ordinary bond exactly once under the existing linear exit-path rule.
5. No host callback may resume the actor directly; only the Shera scheduler may make a suspended actor runnable.

### 3.5 Suspension — `await expr`

`await expr` suspends the current actor/task until the awaitable expression completes, then yields its result.

- `expr` MUST have an awaitable type, such as a task handle or `receive[ch]`.
- `await` is legal only inside `flow async { ... }` or a `spawn` body.
- Suspension MUST yield the actor's scheduler slot. It MUST NOT block the scheduler thread or prevent unrelated ready actors from running.
- Awaiting a task consumes its linear `Task<T>` handle and returns the task's result.
- Awaiting a non-awaitable expression is a compile-time error.
- Cancellation is observed at defined suspension/cancellation points; the runtime MUST NOT asynchronously interrupt arbitrary instructions while a bond is in an indeterminate state.

### 3.6 Asynchronous scope — `flow async { ... }`

`flow async { ... }` introduces an asynchronous execution scope in the current actor. It permits `await`, task creation, and asynchronous orchestration. It does not create a new actor by itself.

Every child task created in the scope is structurally owned by that scope. The scope MUST NOT complete while a child remains running, unjoined, or incompletely cancelled.

## 4. Linear ownership across actors and realms

### 4.1 Sole transfer rule

An ordinary `bond` MUST NOT be accessible concurrently by two actors. **A successful channel send followed by receive is the only permitted ownership-transfer path for a bond between actors or realms.**

Direct bond capture in `spawn`, direct cross-actor calls carrying a bond, shared references to a bond, and host callback access to a bond are forbidden.

Within one actor, the existing v0.1.2 direct argument/return transfer rules remain unchanged.

### 4.2 Compiler obligations

A conforming checker MUST perform flow-sensitive ownership analysis across actor/task boundaries:

1. Assign an abstract ownership token to each direct ordinary bond binding.
2. Reject bond capture by `spawn`.
3. On `send[ch, b]`, require that `b` is live, type-compatible with `channel<T>`, and transferable; then remove the sender's live binding and record the token as channel-owned.
4. On `receive[ch]`, introduce one receiver-owned token of the channel's message type. The token cannot be duplicated or used before the receive completes.
5. Reject use-after-send, double-send, aliasing, direct cross-actor transfer, and any exit path that silently abandons a locally owned bond.
6. At control-flow joins, require ownership states to agree. Loops and async branches that cannot be analyzed soundly MUST be rejected or reported as unsupported/UNKNOWN; they MUST NOT be accepted by assuming ownership is safe.
7. Treat task handles as linear resources and require their structured completion under §5.
8. Treat registered capability bonds as non-transferable and preserve the v0.1.2 host-mint/read-use rules.

The checker proves source-level uniqueness of ownership transitions. The runtime MUST enforce atomic queue insertion/removal and exclusive delivery. Neither layer may assume the other has enforced a rule that it does not itself validate.

### 4.3 Limits of the proof

The ownership analysis establishes absence of source-level duplicate ownership for the admitted fragment. It does not prove deadlock freedom, scheduler fairness, bounded queue growth, host correctness, or safety of unverified foreign code. Any unsupported ownership shape MUST fail closed.

## 5. Structured concurrency and cancellation

### 5.1 Child-task lifetime

Every `spawn` creates a child task owned by its lexical parent scope.

Before the parent scope exits, each child MUST either:
- complete through `await task`; or
- be explicitly cancelled through `cancel[task]`.

There are no detached tasks in this model. `cancel[task]` is a cancellation-and-join operation: it requests cancellation, waits cooperatively for child cleanup to finish, and consumes the task handle. It does not kill a thread or interrupt arbitrary machine instructions.

### 5.2 Cancellation points and cleanup

Cancellation is cooperative. The scheduler records a cancellation request and delivers it at a defined cancellation point, including an `await` boundary. The child then executes its cancellation cleanup path before it is considered complete.

Proposed syntax:

```shera
hold worker = spawn [workers.indexer] {
    flow async {
        hold resource = await receive[resources]
        process[resource]
    }
} on cancel {
    -- return or consume every resource owned on this path
    send[recovery, resource]
}
```

The `on cancel` block is a proposed cancellation-exit clause, not current syntax.

1. If a child can own a non-droppable bond at cancellation, it MUST provide a cancellation path that consumes the bond or transfers it to an explicitly designated recovery channel.
2. The checker MUST analyze normal and cancellation exits separately. Every bond must be consumed exactly once on every feasible exit path.
3. Cancellation cleanup MUST be non-suspending and MUST NOT spawn new child tasks. This prevents cleanup from creating an unbounded cancellation dependency.
4. A child is not cancelled/complete until cleanup has finished and all its owned bonds have been consumed or transferred.
5. If a safe cleanup path cannot be established, the program MUST be rejected. The runtime MUST NOT silently drop the bond.
6. Cancellation does not roll back external side effects already committed by an `act`; such effects require their own compensating protocol and are outside this guarantee.

The exact grammar and type of the recovery channel, and whether cleanup may return a typed cancellation result, remain OPEN for the next spec review. The ownership obligation itself is normative in this draft.

## 6. FFI and host event boundary

1. The host MAY provide an event queue, completion queue, or registered completion handler. The host MUST NOT resume Shera actor code directly.
2. A host completion is represented as an immutable event payload or a typed message. The host enqueues the event; the Shera scheduler polls/dequeues it and decides when the suspended actor becomes runnable.
3. `await` registers a continuation with the Shera scheduler. The scheduler, not the host, owns continuation state and actor resumption.
4. A host callback MUST NOT retain a pointer, mutable reference, or alias into actor-owned Shera memory.
5. Data crossing the FFI boundary MUST be copied as an admitted immutable value or transferred through a verified channel/ownership protocol. Raw transfer of an ordinary bond is forbidden unless a future explicit FFI ownership ABI is specified and verified.
6. Registered capability bonds remain host-minted and non-transferable. Host operations continue to be constrained by their registered `touch` effect, operation allow-list, and resource scope.
7. Foreign code remains an explicit trust boundary. The language MUST record that trust and MUST NOT claim that the verifier proves foreign implementation behavior.

The scheduler may use a host event loop, epoll, or a WASM host poll mechanism as an implementation detail. Those mechanisms do not change the language-level ownership and resumption rules.

## 7. Determinism, deadlock, and performance

### 7.1 Deterministic event semantics

For the same program, initial state, and same recorded external-event trace, Shera MUST define a deterministic observable execution order. FIFO order is the successful enqueue order selected by the scheduler. The language does not promise identical wall-clock timing or ordering for different external-event traces.

### 7.2 Deadlock and liveness

The verifier defined by this draft does **not** prove deadlock freedom. It proves only the admitted ownership/data-race safety obligations. Cyclic waits, a receiver that never runs, starvation, and unbounded waiting remain possible.

Deadlock detection or proof requires a separate future analysis of wait-for graphs, channel dependencies, and scheduler fairness. Until such analysis exists, deadlock is a possible runtime/liveness failure and MUST NOT be described as statically ruled out.

### 7.3 Performance trade-off

Message passing introduces queue operations, scheduling, synchronization, and possible payload movement overhead compared with shared-memory designs. Shera accepts this cost in the initial safe-concurrency model to avoid exposing shared mutable application state between actors.

This is a deliberate safety/performance trade-off, not a claim that message passing is always faster or that the current implementation has zero-cost concurrency. Performance claims require reproducible benchmarks on implemented workloads.

## 8. Proposed EBNF delta

The following productions extend the v0.1.2 grammar. They are proposals and do not alter the current parser until a later implementation/acceptance change.

```ebnf
-- Add to stmt / flow_stmt:
async_flow       ::= "flow" "async" block ;

-- Add to primary:
spawn_expr       ::= "spawn" "[" dotted_name "]" block [ "on" "cancel" block ] ;
channel_expr     ::= "channel" "[" type "]" ;

-- Add to unary:
await_expr       ::= "await" unary ;

-- Add to type:
type             ::= ... | "channel" "<" type ">" | "Task" "<" type ">" ;

-- Existing postfix-call syntax is reused:
-- send[ch, value]
-- receive[ch]
-- cancel[task]
```

The `send`, `receive`, and `cancel` names are proposed typed intrinsics using Shera's existing square-bracket call syntax. Parentheses remain expression grouping only, consistent with v0.1.2 §5.2.

## 9. OPEN items and implementation gates

The following are deliberately not claimed as solved:

- **O1 — Cancellation grammar:** finalize the `on cancel` production, cleanup result typing, and recovery-channel declaration.
- **O2 — Channel lifecycle:** specify explicit close semantics, receiver exhaustion, and compile/runtime behavior for abandoned non-empty queues.
- **O3 — Channel capacity:** the initial proposal is an unbounded logical FIFO with runtime resource accounting; bounded capacity and backpressure need a separate design.
- **O4 — Deep immutability:** define and verify the complete `SendSafe` set before admitting user-defined aggregates or nested resources.
- **O5 — Static queue accounting:** determine which queue-drain obligations can be proven statically and which require fail-closed runtime checks.
- **O6 — Scheduler fairness:** define scheduling guarantees separately from safety and determinism.
- **O7 — WASM/native event adapters:** specify platform-specific polling and cancellation integration without changing language semantics.
- **O8 — FFI ownership ABI:** no raw bond transfer to foreign code is supported by this draft.

No compiler/runtime implementation may begin by silently assuming these items are resolved. Each gate requires a specification decision and dedicated acceptance criteria.

## 10. Acceptance boundary

This draft is accepted as a design contract only after review and explicit promotion. A future implementation must include, at minimum:

- parser/type-checker acceptance and negative syntax cases;
- bond capture, send, receive, double-send, use-after-send, and branch-join tests;
- multi-actor stress tests demonstrating exclusive ownership under adversarial scheduling;
- cancellation tests for every bond ownership state, including queued messages;
- FFI tests proving callbacks cannot directly resume or mutate actor state;
- deterministic replay tests using the same recorded event trace;
- explicit deadlock tests whose expected outcome is **not** a claim of deadlock freedom; and
- full regression suite success on the exact implementation commit.

**Current status:** specification draft only. No concurrency syntax, checker rule, runtime scheduler, channel, cancellation, or FFI event protocol is implemented or accepted by this document.
