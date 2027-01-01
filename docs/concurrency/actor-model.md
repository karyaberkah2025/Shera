# Shera Safe Concurrency Model

**Status:** design proposal only. No compiler, parser, checker, interpreter, runtime, host adapter, tests, or CI implementation is included in this change.  
**Design target:** a complete systems-programming language with safe, native concurrency—not a concurrency demo or an application-specific workaround.  
**Audit base:** `main` at `a3cab47bceb8475cdf5929aa4ff684b0241bb0e2` (P8 merge, PR #64).  
**Decision:** adopt an actor-oriented, ownership-transfer model as the architectural direction, but do not claim data-race freedom until the language semantics, ownership checker, runtime scheduler, FFI boundary, and adversarial acceptance suite are implemented and independently reviewed.

## 1. Scope and design principles

Concurrency is a first-class language capability required for Shera's systems-programming direction. It must not be delegated to Python, C, JavaScript, or a host framework as the only way to write concurrent programs.

The proposed invariant is **no shared mutable state between concurrently executing actors**:

1. Each actor owns its mutable state exclusively.
2. Cross-actor communication occurs only through typed messages or an explicit ownership transfer of a linear resource.
3. Immutable, deeply immutable values may be copied or shared only when their complete reachable object graph is immutable.
4. A mutable resource cannot be observed by the sender after ownership transfer and cannot be observed by two receivers at once.
5. Foreign code and host services cannot retain or mutate aliases into actor-owned Shera memory.

This is a design target, not a statement about the current implementation. The existing `bond` checker provides a useful linear-ownership foundation, but Shera currently has no `spawn`, channel, task, async, or `await` implementation.

The model separates three properties which must not be conflated:

- **Memory/data-race safety:** no two actors can concurrently access the same mutable location with at least one write.
- **Deterministic semantics:** given the same program, initial state, and recorded external-event trace, the language defines the same observable ordering and result.
- **Liveness:** actors eventually make progress. Ownership and race freedom do not prove absence of deadlock, starvation, or unbounded waiting.

## 2. Source micro-audit

### A1. Current `bond` linear ownership

The canonical v0.1.2 specification states:

> “every value that is created or received must be consumed exactly once on every exit path.”

It defines consumption as moving a value into an act argument or returning it with `give`, and explicitly forbids duplication, use after move, and leaving a live bond at act exit. The specification also says that borrowing is deferred; it is not part of the current ownership model.

**Source:** `spec/SHERA-SPEC-v0.1.2.md`, §8.3.

The checker initializes a live set from direct, non-capability bond parameters and analyzes each act:

```python
live = {p.name for p in act.params
        if str(p.type) in bond_types
        and str(p.type) not in self.capability_bonds}
outcomes = self._bond_analyze_block(act.body, [live], local_types, act.name)
for state in outcomes:
    if state:
        self.error(...)
```

**Source:** `src/checker/checker.py`, `check_bond_ownership`.

A transfer to a bond-typed parameter consumes the sender's binding:

```python
elif str(param.type) in self.bonds:
    if arg.kind != "ident" or types.get(arg.value) not in self.bonds:
        self.error(...)
    elif arg.value not in live:
        self.error(...)
    else:
        live.remove(arg.value)
```

**Source:** `src/checker/checker.py`, `_bond_consume_call`.

The checker also rejects direct bond alias/copy, assignment to a bond binding, use after move, discarded bond-bearing results, and live bonds at exit. For loops/iterators it requires the bond live-set to be unchanged because the body may execute zero times. Match arms are analyzed as separate paths. These are static ownership checks; they are not SMT proofs.

Important limits in the current source:

- Ownership tracking is for direct bond bindings. The specification and checker reject hiding bond values in forms, shape payloads, other bonds, or generic containers.
- A foreign act returns early from `check_bond_ownership`; foreign resource semantics are therefore a separate host/FFI trust boundary.
- Registered capability bonds are intentionally different: they are host-minted and use a non-moving read-use rule for matching capability parameters. They are not ordinary transferable linear resources.
- The checker has no actor identity, thread/task identity, channel transfer, send/receive, suspension, or concurrent execution model today.

Thus current `bond` is a credible ownership primitive to extend, but it does **not by itself** prove that a concurrent Shera program is race-free.

### A2. Current `act`, `realm`, and effects

The language specification defines one source file as one realm and calls a realm a **verification-isolation boundary**: cross-realm verification uses public pacts. That is a module and proof boundary, not a runtime actor or memory-isolation boundary. The parser creates a `Program(realm, ...)`; the interpreter builds an act table for that program. No separate actor heap or scheduler is created for a realm.

**Sources:** `spec/SHERA-SPEC-v0.1.2.md`, §7; `src/parser/parser.py`, `parse`; `src/interp/interpreter.py`, interpreter initialization.

The current act metadata accepts `touch [effect, ...]`. The parser stores the effect names on `ActDecl.touch`. Runtime calls propagate declared effects down the call stack:

```python
caller_effects = set(caller.touch or [])
missing = sorted(set(act.touch or []) - caller_effects)
if missing:
    raise RuntimeGuardError(...)
```

Foreign calls additionally compare the registered host binding's effects against the foreign act's declared effects before invoking the handler.

**Source:** `src/interp/interpreter.py`, `call` and `_invoke_foreign`.

The checker ties a registered capability declaration to a foreign binding, its declared effect, and a direct capability parameter. The host policy further restricts operations and resource scope. This is meaningful effect/capability enforcement at the registered host boundary. It is not a general static effect inference system for arbitrary I/O, and `touch [IO]` does not currently make an act asynchronous, isolate its state, or prevent data races.

### A3. Current FFI and host boundary

The current language has a `foreign "symbol"` act declaration. A foreign act has boundary pacts and no Shera implementation body. The interpreter resolves the symbol through `HostFunctionRegistry`, invokes the registered handler synchronously with a tuple of arguments, checks declared effects, and validates the returned value against the Shera return type.

**Sources:** `src/parser/parser.py`, `parse_act`; `src/interp/interpreter.py`, `_invoke_foreign`; `src/runtime/capabilities.py`.

The WASM host path is also synchronous in the current implementation. The authenticated executor instantiates the module and registers the admitted `env.shera_host_call` import with a callback to `WasmCapabilityBroker.invoke`. The broker validates a single-use capability handle and scalar ABI arguments before performing the host operation.

**Source:** `src/runtime/wasm_host.py`, `WasmCapabilityBroker.invoke` and `execute_authenticated_wasm_fd`.

This provides authenticated, capability-scoped host calls for the admitted operations. It is not a non-blocking I/O abstraction: there is no typed future, event queue, poll/wake protocol, cancellation model, or `await` in the current language. A blocking host handler can block the calling Shera execution. Native/WASM foreign boundaries must therefore be redesigned explicitly for asynchronous operation rather than assumed to be async already.

## 3. D1 — Actor and ownership model

### 3.1 Actor isolation

A running actor is a runtime instance with:

- one actor identity;
- one private mutable heap/state region;
- one mailbox or set of typed channel endpoints;
- one deterministic execution context;
- zero direct mutable references into another actor's heap.

A source `realm` remains a module/verification namespace. Spawning an actor instantiates an explicitly declared actor entry point from a realm; it does not turn every realm into a thread, nor does a file boundary alone establish memory isolation.

Actor-local mutation is allowed. The prohibition is on **shared mutable state across actors**, not on all mutation. A single actor may update its own state sequentially.

### 3.2 Message passing and ownership transfer

Ordinary channel messages must be immutable, deeply immutable values or values with a compiler-established safe-transfer property. A mutable resource is transferred by moving its `bond` ownership into the message. After a successful send, the sender's binding is invalid and any use is a compile-time error. A receive creates one exclusive owner at the receiving actor.

The initial design should support only a conservative payload subset:

- primitive immutable values and recursively immutable aggregates;
- a direct transferable `bond` payload, subject to an explicit ownership-transfer rule;
- no implicit copying of a bond;
- no reference, pointer, closure capture, or aggregate containing a bond unless a later ownership design explicitly proves its transfer semantics.

The current blanket rejection of bonds inside generic containers means a future typed channel cannot simply be implemented as an ordinary `List<T>` or `Option<T>`. Channel payload typing and linear transfer need dedicated checker rules and runtime representations.

### 3.3 Race-freedom argument and assumptions

The intended argument is an ownership invariant:

1. At any instant, a mutable resource has exactly one actor owner, or is in transit in a runtime-owned channel slot.
2. Only the owner can access or mutate the resource.
3. Sending consumes the sender's ownership; receiving creates the receiver's ownership.
4. No API exposes a second mutable alias.
5. Host/FFI code cannot retain a mutable alias into actor memory.

Under these assumptions, two actors cannot concurrently access the same mutable location, so a data race is excluded by construction. The verifier can check the source-level ownership and transfer rules; the runtime must enforce mailbox and host-boundary invariants.

This is **not** a theorem established by the current checker. It depends on the soundness of the ownership analysis, all compiler lowerings, memory representation, runtime scheduler, cancellation/unwind paths, and FFI contract. The theorem must be formalized against the actual memory model before Shera may claim zero data races.

## 4. D2 — Proposed language primitives

The following syntax is illustrative and not yet part of the canonical grammar. Names and surface forms require a separate language-specification decision and parser review.

### 4.1 Actor entry and `spawn`

Proposed shape:

```shera
act worker [input ~ WorkItem] give Result<Reply, WorkError>
{
    -- actor-local state is private to this spawned instance
    ...
}

act main [] give Int
{
    hold task = spawn worker[initial_work]
    hold reply = await task
    give 0
}
```

`spawn` creates an independently scheduled actor/task instance and returns a linear task handle. The handle is not a shared mutable pointer to the actor. The initial argument list is checked using the same immutable-or-move transfer rules as channel messages.

The first production scope should use **structured concurrency**: child tasks are joined or explicitly cancelled before the parent scope exits. Detached tasks are excluded initially because their lifetime, error propagation, shutdown, and resource ownership need separate semantics. A task handle is affine/linear and cannot be silently duplicated or forgotten.

### 4.2 Typed channels

Proposed shape:

```shera
hold [sender, receiver] = channel<WorkItem>()
hold sent = send[sender, item]
hold received = await receive[receiver]
```

The exact construction/destructuring syntax is open. The semantic requirements are not:

- `channel<T>` creates a typed communication path; send and receive endpoints have distinct roles.
- The initial channel profile should be bounded, single-producer/single-consumer (SPSC), with explicit capacity and back-pressure. Multi-producer/multi-consumer topologies require an additional design and proof of endpoint-sharing semantics.
- Sending a linear payload moves it. A successful send consumes the payload; the sender cannot use it afterwards.
- Receiving transfers exclusive ownership to the receiver. A message cannot be received twice.
- Endpoint close/drop behavior, queue-full behavior, cancellation, and receiver termination must be explicit and deterministic with respect to the event trace.
- Channel internals may use synchronized shared memory inside the trusted runtime, but that implementation detail must never expose shared mutable payload ownership to user actors.

A channel endpoint should itself be a capability with explicit lifetime. Whether endpoints are linear, affine, or can be split into separately owned capabilities must be decided before grammar freeze. The conservative first version uses one sender and one receiver and does not provide implicit endpoint cloning.

### 4.3 `await` and `flow async`

Proposed shape:

```shera
hold result = await receive[receiver]
```

`await` suspends the current actor continuation when a task or channel operation is not ready. It must not block the OS thread or the host event loop. The continuation resumes only when the scheduler records the corresponding completion event.

A future `flow async` form may provide structured concurrent orchestration, but it must not silently introduce parallel execution or unordered side effects. The initial design should prefer explicit `spawn` and `await` over implicit concurrency hidden inside ordinary `flow`.

Async operations must specify cancellation, timeout, error propagation, and resource cleanup. Cancellation cannot simply discard a live bond: ownership must be returned, transferred to a cancellation handler, or deterministically destroyed by an explicitly declared resource policy.

## 5. D3 — DSA and verifier integration

The verifier's responsibility is to establish the static ownership conditions that imply race freedom under the runtime contract:

- actor-local values do not escape by alias;
- immutable values crossing actor boundaries are deeply immutable;
- each transferable bond has one owner;
- send consumes ownership and receive creates exactly one owner;
- no bond is used after move, duplicated, dropped while live, or hidden in an unsupported aggregate;
- task handles and channel endpoints obey their own linear/affine lifecycle;
- FFI calls cannot retain or mutate actor-owned references.

The current DSA is not a concurrency verifier and should not be stretched into one prematurely. The first implementation can use a dedicated path-sensitive ownership/effect analysis in the compiler checker, with explicit diagnostics and proof/evidence records. DSA may later verify numeric channel bounds, capacity invariants, and contracts, but SMT UNSAT alone is not a substitute for alias/ownership analysis.

The safety theorem is conditional: if the static ownership proof is sound, the compiler preserves it, and the runtime/FFI uphold exclusive ownership, then inter-actor data races are impossible. The verifier cannot prove host scheduler correctness, OS behavior, or the correctness of arbitrary foreign code merely by checking a `bond` move.

## 6. D4 — Host, native, and WASM integration

### 6.1 Host event queue

The host must not call into a suspended actor and mutate its state. Instead it provides a narrow asynchronous event interface:

1. Shera submits an operation request with a typed request identifier and capability.
2. The host starts non-blocking I/O (for example, an epoll-backed native operation or a WASM host event registration).
3. Completion is placed into a host-to-Shera event queue as an immutable, typed event.
4. The Shera scheduler polls/drains events at defined scheduling points, validates the request identity and capability, and resumes the owning actor.
5. The actor processes the event in its own execution context; the host never writes directly into its mutable heap.

The host adapter must not silently reorder, duplicate, or drop completion events. Request IDs, per-source sequence numbers, explicit cancellation acknowledgements, and a documented queue overflow policy are required.

### 6.2 Determinism boundary

External I/O completion time is inherently environment-dependent. Shera cannot promise identical results across different network timing or OS scheduling merely by using an event queue.

The achievable contract is **deterministic replay relative to a recorded external-event trace**: given the same initial state, program, scheduler policy, and ordered event trace, actor scheduling and observable effects follow a specified deterministic order. Where multiple actors are runnable, the scheduler must define a stable policy (for example, FIFO ready queue with actor sequence IDs and deterministic yield points). Wall-clock time, random values, and external completion order remain explicit nondeterministic inputs and must be represented as such in the effect/trust model.

For native targets, an epoll/kqueue/io_uring adapter may drive readiness/completion events. For WASM, the embedding host or browser event loop may drive the same abstract queue. These are host implementations of one language-level protocol, not separate Shera concurrency semantics.

### 6.3 FFI rules

A foreign function may not receive a raw mutable pointer or reference into another actor's heap. It may receive copied immutable data, an opaque host capability, or an explicitly transferred resource with a documented lifetime. A synchronous foreign call must be marked as potentially blocking and must not run on the scheduler thread if it can block. Async foreign operations return a typed pending request that completes through the event queue.

The host adapter, broker, event queue, and native/WASM ABI become part of the concurrency TCB. They require their own memory-safety, ordering, cancellation, and adversarial tests. The existing synchronous `HostFunctionRegistry` and `WasmCapabilityBroker` are not sufficient implementations of this proposal.

## 7. D5 — Boundaries, risks, and open decisions

### 7.1 Deadlock and liveness

Race freedom does not imply deadlock freedom. A pair of actors can wait forever on each other's channels without sharing memory.

**Initial policy:** deadlock detection is not a proof obligation of the first ownership verifier. The runtime must provide deterministic cancellation/timeout outcomes and diagnostics for waits that exceed declared bounds. Static wait-for analysis may be added later for restricted structured-concurrency scopes. No claim of general deadlock freedom is made.

Open decisions include whether bounded channel capacities and structured task joins permit a useful conservative wait-for analysis, and how cancellation unwinds live linear resources.

### 7.2 Performance and memory model

Message passing adds queue operations, scheduling, payload validation, and possibly copying. For large payloads, copying may be expensive. Ownership transfer can avoid copies, but only if the runtime can move a uniquely owned allocation without leaving aliases. Zero-copy transfer is an optimization, not a semantic requirement, and must preserve the same ownership rules.

The design does not assume the overhead is “small” or acceptable without measurement. Benchmarks must compare representative CPU-bound, I/O-bound, small-message, and large-payload workloads against a sequential baseline and relevant native alternatives. Performance may justify optimized queues or batched messages, but not shared mutable user state or weakened safety invariants.

The memory model, atomic primitives, memory ordering, and interaction with foreign threads remain unspecified. They must be designed before low-level lock-free APIs or user-visible atomics are admitted.

### 7.3 Explicit OPEN items

- Final grammar and surface syntax for actor declarations, `spawn`, channels, `await`, and any `flow async` form.
- Whether actors are realm instances, act instances, or a separately declared construct. This document recommends actor instances of explicit entry acts while preserving `realm` as a module/verification boundary.
- Ownership rules for channel endpoints, task handles, closure captures, recursive data, and aggregates containing bonds.
- Cancellation, panic/unwind, actor termination, channel closure, queue capacity, back-pressure, fairness, and resource cleanup.
- Deadlock diagnostics and any static wait-for analysis.
- Native scheduler implementation and event-loop integration; WASM/browser host event integration.
- FFI pointer/handle lifetime, callback restrictions, foreign-thread interaction, and host event queue TCB.
- Memory model, atomics, memory ordering, and unsafe/low-level escape hatches.
- Performance, memory footprint, queue throughput, latency, and deterministic replay overhead.
- Compiler lowering, runtime implementation, verifier evidence, and adversarial acceptance are all future phases—not delivered by this design document.

## 8. Proposed implementation and acceptance phases

### C1 — Semantic specification and ownership model

**Proves:** the canonical spec defines actor identity, actor-local mutable state, immutable message eligibility, bond transfer, channel/task handle lifecycle, structured concurrency, cancellation, and the host boundary without contradictions.

**Acceptance:** grammar examples parse in a reference grammar; a normative transition model defines send/receive/spawn/await/close/cancel; ownership rules cover all control-flow exits; negative examples cover duplicate send, use-after-move, lost task handle, bond drop, alias capture, and illegal foreign escape. Spec and CHANGELOG are updated through their own review.

**Still OPEN:** compiler enforcement, runtime scheduler, and performance.

### C2 — Sequential ownership checker extension

**Proves:** the checker rejects invalid ownership transfers and accepts valid move/receive paths before any concurrent runtime is introduced.

**Acceptance:** path-sensitive positive/negative tests cover direct bonds, channel payloads, match/loop paths, task handles, endpoint closure, and cancellation cleanup; no unsupported aggregate ownership is silently accepted; existing bond and capability semantics remain intact.

**Still OPEN:** concurrent scheduling and host event integration.

### C3 — Deterministic single-thread actor runtime

**Proves:** multiple actors can interleave cooperatively on one scheduler thread with private actor state and typed FIFO mailboxes, without shared mutable user state.

**Acceptance:** deterministic replay of a fixed event trace; actor isolation tests; FIFO and back-pressure tests; cancellation and resource-cleanup tests; adversarial tests for duplicate, stale, forged, and out-of-order events.

**Still OPEN:** OS-thread parallel execution, native async I/O, and WASM event integration.

### C4 — Native and WASM async host adapters

**Proves:** non-blocking host I/O completes through the same typed event protocol on each supported target, without host mutation of actor state.

**Acceptance:** native event-loop integration and WASM host integration; capability/scope checks; request sequencing; cancellation; queue overflow; replay; malformed and adversarial host event tests.

**Still OPEN:** broader platform portability and performance tuning.

### C5 — Parallel execution and production acceptance

**Proves:** the same ownership semantics hold when actors execute on multiple OS threads/cores and the runtime memory model is enforced.

**Acceptance:** race detector and stress tests as supporting evidence; model-based scheduler tests; adversarial FFI tests; deterministic replay under a recorded schedule; performance and memory benchmarks; independent review of the ownership soundness argument and runtime TCB.

**Still OPEN:** any guarantee not covered by the supported memory model, host platform, and audited FFI subset.

## 9. Non-claims

This document does not add concurrency to Shera today. It does not claim that current `bond` proves race freedom, that `realm` is a runtime sandbox, that `touch [IO]` is asynchronous, or that the current host FFI is non-blocking. It does not claim deadlock freedom, deterministic wall-clock I/O, lock-free performance, or production readiness.

The architectural recommendation is to make actor isolation plus typed message passing and verified linear transfer the default concurrency model, with structured concurrency and deterministic event-trace semantics. Implementation and acceptance remain separate, measurable work.
