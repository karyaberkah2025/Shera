# Shera Concurrency Semantics — A1/A2

**Status:** normative design specification for concurrency Phase 1; not part of canonical language grammar yet.  
**Authority:** additive to `spec/SHERA-SPEC-v0.1.2.md`; §7 and §8.3 of v0.1.2 remain unchanged.  
**Scope:** formal semantics and ownership-transfer contract only. No parser, checker, compiler, runtime, test, or CI implementation is included.  
**Design basis:** `docs/concurrency/actor-model.md` (P8 actor/ownership proposal), reconciled with the actual v0.1.2 specification and current source audit.

## 1. Normative status and compatibility

This document defines the intended Phase 1 concurrency contract. It does not retroactively make `spawn`, `channel<T>`, `send`, `receive`, or `await` valid Shera syntax today. The canonical v0.1.2 grammar and implementation remain unchanged.

The existing meaning of `realm` is retained: a source/module and verification-isolation namespace. A realm is **not** an actor, thread, task, heap, or scheduler. Spawning an actor in a realm creates a runtime actor instance whose entry code belongs to that realm; it does not convert the realm itself into an execution unit.

The existing §8.3 `bond` rules remain the base rule: direct bond bindings are linear, cannot be copied or aliased, must be consumed exactly once on every exit path, and may currently cross act boundaries only as direct bond arguments or returns. Concurrency extends this ownership discipline with an explicit in-transit state; it does not weaken linearity or introduce borrowing.

## 2. Semantic domains and ownership invariant

Let:

- \\(A\\) be the set of actor identities;
- \\(R\\) be the set of source realms;
- \\(B\\) be the set of runtime bond resources;
- \\(C\\) be the set of channel identities;
- \\(M\\) be the set of messages;
- \\(Loc\\) be the set of mutable memory locations.

For every live mutable bond resource (b \in B), its ownership state is exactly one of:

\\[
Own(b) \in Actor(a) \mid InTransit(c,m) \mid HostOwned(h) \mid Destroyed
\\]

The first three states are mutually exclusive. A bond must never have two owners. A value in `InTransit` is owned by the channel runtime, not by the sender or receiver. A message can be delivered at most once.

For each source program state \(\sigma\), define \(Live_a(\sigma)\) as the direct bond bindings owned by actor \(a\). The linearity invariant is:

\\[
\forall b \in B:\quad
\#\{a \in A \mid b \in Live_a(\sigma)\}
+ \mathbf{1}[Own(b)=InTransit(c,m)]
+ \mathbf{1}[Own(b)=HostOwned(h)]
\leq 1
\\]

A live, non-destroyed bond must additionally have exactly one ownership location. No actor may read or mutate a bond unless it is the unique owner. Host-owned capability bonds governed by §8.3.1 are a separate authority class and do not become transferable message payloads by implication.

## 3. Transferability and channel type rule

Define the Phase 1 transferability predicate \\(Transferable(T)\\):

\\[
Transferable(T) \iff DeepImmutable(T) \lor DirectBond(T)
\\]

where:

- \\(DeepImmutable(T)\\) means every value and every transitively reachable component is immutable, contains no mutable reference, pointer, mutable closure capture, or host alias, and can therefore be copied without creating shared mutable state;
- \\(DirectBond(T)\\) means \\(T\\) is one declared bond type represented as a direct payload, not hidden in a user aggregate or generic container.

The typing rule for channel construction is:

\\[
\frac{Transferable(T) \quad Capacity(n) \quad n \geq 1}
{\Gamma \vdash channel<T,n> : Sender<T> \times Receiver<T>}
\]

The surface shorthand `channel<T>` selects a documented default bounded capacity; the capacity must be explicit in the elaborated program and bounded in Phase 1. The initial topology is **single-producer/single-consumer (SPSC)**. Sender and receiver endpoints are distinct, non-copyable, actor-owned endpoint capabilities. Endpoint cloning, implicit sharing, and MPMC topology are excluded from Phase 1.

The following payloads are rejected:

1. shared mutable references or pointers;
2. mutable aliases into another actor's heap;
3. closures that capture mutable state or a bond without an explicit move;
4. a `form`, `shape`, `bond`, or generic/container value that hides a bond;
5. a registered host capability bond from §8.3.1, unless a future capability-transfer design explicitly authorizes it.

An aggregate containing a bond is not transferable in Phase 1. The v0.1.2 aggregate restriction remains in force.

## 4. `spawn [realm] { ... }` — actor creation

### 4.1 Initial actor state

A spawn operation creates a fresh actor identity (a_{new}\), with:

\\[
State_0(a_{new}) =
\langle id=a_{new}, realm=r, heap=\varnothing,
mailbox=\varnothing, continuation=entry, status=Runnable \rangle
\\]

The initial actor state is not a clone of the parent's stack, heap, local environment, or mutable references. In particular, lexical closure capture is not an implicit transfer mechanism.

The actor may receive only:

- explicitly copied deeply immutable values; and
- direct bond values listed in the spawn's explicit move set.

Every moved bond must be owned and live in the parent immediately before spawn. At the spawn linearization point, each moved bond leaves the parent's live set and becomes owned by the new actor. A bond not listed in the move set is not visible in the child. A use of a moved binding by the parent after spawn is a static ownership error.

Illustrative elaboration (the capture/move clause is a proposed semantic marker, not frozen EBNF):

```shera
spawn [workers.image] move [file_handle] {
    -- actor body; file_handle is now owned by this actor
}
```

The target `realm` names the module namespace containing the actor entry/body. It does not confer access to private declarations from another realm. Cross-realm calls and data access continue to obey explicit `bring` and public `pact` boundaries.

### 4.2 Spawn typing and lifecycle

\\[
\frac{
  r \in R \quad Entry(r) \quad
  MoveSet=\{b_1,\ldots,b_n\} \quad
  \forall b_i: OwnedBy(\Gamma,b_i,parent)
}{
  \Gamma \vdash spawn[r]\{body\} : Task<Result>
  \quad\text{and}\quad
  \Gamma' = \Gamma \setminus MoveSet
}
\\]

A task handle is a single-use linear resource. It cannot be copied, silently discarded, or awaited more than once. Phase 1 uses structured concurrency: a parent scope must join or explicitly cancel every child task before that scope exits. Detached tasks are excluded.

## 5. `send[ch, value]` — transfer to channel

Let `ch` be the uniquely owned open sender endpoint and `value` be a live payload of channel type (T). Sending is a move, never a copy.

\\[
\frac{
  OwnEndpoint(ch,a) \quad Open(ch) \quad
  \Gamma(a)(x)=T \quad Transferable(T) \quad x\in Live_a
}{
  \langle \Gamma, send[ch,x] \rangle
  \longrightarrow
  \langle \Gamma\setminus\{x\},
  ChannelOwns(ch,x) \rangle
}
\\]

**Linearization point:** ownership is revoked from the sender atomically when the send operation is accepted by the channel runtime (or placed in its scheduler-managed pending-send slot while back-pressure is applied). From that point onward the sender cannot read, mutate, alias, return, or send the original binding. The sender's binding is marked moved.

A successful send changes the resource state from (Actor(sender)) to (InTransit(channel,message)). The channel runtime is the sole temporary owner until a successful receive. It may not duplicate, inspect as user data, or expose the mutable payload to another actor while in transit.

The send operation is awaitable. If bounded capacity is exhausted, the sender continuation is suspended and the scheduler may run other actors; the pending operation retains sole in-transit ownership. If the channel is already statically known to be closed, the checker rejects the send (diagnostic class `E-CONC-CH-CLOSED`). If closure is discovered dynamically after submission, the operation completes with a typed send error that returns the payload as a new owned result; it must never silently destroy or duplicate the bond.

## 6. `receive[ch]` — exclusive delivery

A successful receive removes exactly one message from the channel and creates exactly one owned binding in the receiving actor:

\\[
\frac{
  OwnEndpoint(ch,a_r) \quad Queue(ch)=m::Q \quad Payload(m)=x:T
}{
  \langle \Gamma, receive[ch] \rangle
  \longrightarrow
  \langle \Gamma[x\mapsto T], Queue(ch)=Q \rangle
}
\\]

The channel relinquishes ownership at the receive linearization point. The receiving actor becomes the sole owner. For every message identifier (m):

\\[
SuccessfulReceiveCount(m) \leq 1
\\]

A second receive cannot return the same message. If the queue is empty, receive produces a pending awaitable and suspends the actor continuation; it does not block the scheduler thread. If the sender has closed and the queue is empty, receive completes with an end-of-stream result. A received bond must itself be consumed exactly once on every exit path under the ordinary linearity rule.

## 7. `await expr` — suspension and linearity

`await` consumes one awaitable/task handle exactly once. It does **not** consume the sender or receiver endpoint from which an operation was initiated.

\\[
\frac{
  \Gamma \vdash e : Task<T> \;\text{or}\; Future<T>
  \quad UniqueOwned(\Gamma,e)
}{
  \Gamma \vdash await\ e : T
  \quad\text{and}\quad
  \Gamma' = \Gamma \setminus \{e\}
}
\\]

If the operation is not ready, the current actor continuation is recorded as suspended. The Shera scheduler runs another runnable actor or waits for a host event; it does not synchronously block the host thread/event loop on behalf of the suspended actor. On completion, the scheduler resumes the continuation and transfers the result's ownership to the awaiting actor. A bond returned by a task or send-error result is introduced as a new linear binding and must be consumed exactly once.

Cancellation is not permission to discard live bonds. Before a task can become cancelled, every bond it owns must be returned to the parent, transferred to a declared cancellation handler, or destroyed under an explicit resource policy. The precise cancellation API is outside the initial primitive surface and must be specified before implementation.

## 8. Channel and actor lifecycle errors

The checker must maintain path-sensitive states for task handles, channel endpoints, and bond payloads. At minimum it rejects:

- use of a bond after it has been moved by `spawn` or `send` (`E-CONC-USE-AFTER-MOVE`);
- duplicate move/send/receive ownership (`E-CONC-DUP-MOVE`);
- a send through a sender endpoint that is statically closed or already consumed (`E-CONC-CH-CLOSED`);
- a receive endpoint used after close/consumption (`E-CONC-CH-CLOSED`);
- a non-transferable payload or any shared mutable reference crossing an actor boundary (`E-CONC-NOT-TRANSFERABLE`);
- a task handle awaited or consumed more than once (`E-CONC-TASK-USE-AFTER-MOVE`);
- a live bond abandoned on any actor/task exit path.

Dynamic host/runtime closure races must additionally fail safely with a typed error/runtime guard and must preserve the payload's linear ownership. Static rejection applies wherever the closed state is established in the program's control-flow state; the runtime check is defense in depth, not a replacement for static checking.

## 9. Security claims and non-claims

**Zero Data Race by Construction** is a conditional claim only. It may be made only after the checker verifies 100% of the defined ownership-transfer rules across spawn, send, receive, task completion, cancellation, all control-flow paths, and all supported payload representations, and after compiler lowering, scheduler, runtime, native/WASM adapters, and FFI preserve the same invariant. A documentation-only design or a green documentation CI run does not establish this theorem.

This Phase 1 design does **not** claim deadlock freedom, starvation freedom, fairness, bounded completion time, or global progress. Deadlock is a liveness property involving actor wait-for relationships, channel capacity, and scheduler policy; it requires separate analysis and runtime acceptance. No deadlock-free claim is permitted at this stage.

Host/FFI code may provide non-blocking I/O and enqueue immutable completion events only. It must not mutate actor-owned Shera memory, retain a mutable alias into actor state, or choose which actor executes next. The Shera scheduler owns actor scheduling, continuation resumption, and message delivery order.

## 10. Phase boundary

This document freezes the Phase 1 semantic direction, not the final grammar or implementation. Before A3, the team must derive grammar productions, diagnostic taxonomy, path-sensitive state transitions, cancellation/resource-drop semantics, and a proof-obligation matrix from these rules. Any incompatibility with v0.1.2 must be resolved through a separately authorized canonical-spec revision; this document does not edit v0.1.2.
