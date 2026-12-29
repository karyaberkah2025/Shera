# F3 Design — Native Backend with Verifiable Trust

Status: DESIGN BASELINE — implementation not started.
Baseline main commit: 5108c5f733d07670e1e6793fbbf3a5e1c5434b14
Scope: F3-A through F3-D only. F2 and Packages A–D remain closed.

## 1. Purpose and non-goals

F3 introduces a bounded Shera-to-C native backend while preserving Shera's contract and trust semantics. A native executable is eligible only when every included act has a valid lowering decision, runtime obligations are preserved, and its trust metadata can be authenticated and checked before execution.

F3 does not claim compiler correctness. Differential tests establish agreement over their tested corpus and fuzz domain only.

Explicit non-goals: EBNF changes; full generic functions; GC; concurrency; FFI; capability expansion; mutable shared heap; cyclic object graphs; cross-environment reproducibility; OS/kernel or game-engine readiness; PKI, CA, transparency log, SLSA, or global signer identity.

## 2. Audited baseline

The following are repository observations at the baseline commit, not proposed future capabilities:

- `src/interp/interpreter.py` is the executable language runtime. It implements IntN wrapping modulo 2^N and maps values into the signed range. It has List, Option, Result, match, and bounded Option<Int> map behavior from F2.
- `src/dsa/solver.py` exposes `DSA_SEMANTICS = "f2-list-option-result-map-1"`. The solver supports mathematical Int and bounded symbolic fragments, including List/Option/Result shapes from F2.
- `src/lower/lower.py` currently serializes act guard expressions and emits a lowering metadata dictionary. It does not emit C source or a native executable.
- `src/cache/proof_cache.py` supports caller-supplied options in cache keys, but no lowering-semantics identity is currently supplied by the lowerer.
- `src/ledger/trust.py` binds canonical artifact/ledger payloads with SHA-256 and validates source-file hashes. It does not implement Ed25519 signatures or fd-safe native execution.
- `.github/workflows/ci.yml` currently exercises interpreter, DSA, SGR, trust ledger, and existing build acceptance. It has no native backend gates.

Therefore F3 is a new native code-generation and execution path. No existing CLI build result is to be described as a native executable.

## 3. Gate-wide invariants

### 3.1 Verdict handling

| DSA verdict | Native artifact rule | Runtime obligation |
|---|---|---|
| PROVEN | May be lowered. A guard may be elided only when proof identity matches the exact source, DSA semantics, and lowering semantics. | Elided obligation is covered by the matching proof record. |
| UNKNOWN | May be lowered only when the target representation is sound and every unresolved runtime-checkable obligation retains an equivalent runtime guard. Strict execution policy rejects UNKNOWN. | Guard retained and represented in the signed trust manifest. |
| BREACH | No native artifact is produced under any policy. | Debug/replay through interpreter and verifier; do not publish a binary known to violate a contract. |

A missing or stale proof is not PROVEN. It must never cause guard elision. If a required guard cannot be emitted with equivalent semantics, lowering fails closed.

### 3.2 Proof/lowering identity

Introduce a versioned `lowering_semantics` identifier. Every proof-cache key, lowering decision, obligation ledger entry, native manifest, and signature payload must bind all of:

- canonical `source_files_hash`;
- `dsa_semantics`;
- `lowering_semantics`;
- act/obligation identity and proof verdict/tier;
- compiler version and target-relevant configuration where applicable.

A change to lowering rules increments `lowering_semantics`. Any proof or guard-elision record made under a different value is stale and unusable; the default is to retain guards and recompute proofs. No compatibility fallback may silently reuse an older lowering identity.

### 3.3 Source scope

The first backend supports only an explicitly enumerated AST subset already understood by parser, checker, interpreter, and DSA. Unsupported syntax or types cause a deterministic lowering rejection; no silent coercion, omitted statement, or placeholder native behavior is permitted.

Initial candidate subset for audit/acceptance: Bool; Int8/16/32/64; Int only when representability is proven; List<Int>; Option<Int>; Result<Int,Int>; local immutable values; supported arithmetic/comparisons; straight-line control flow; supported match; and bounded loops only if the actual AST/runtime/DSA semantics can be preserved. Bounded loop inclusion is not assumed until audited and tested. Text, user-defined payload layouts, host capabilities, foreign acts, and unsupported generic instantiations remain excluded unless separately justified by concrete tests.

## 4. F3-A — C lowering and guard elision

### 4.1 Lowering pipeline

1. Parse and type-check the exact project source set.
2. Verify acts and obligations using the current DSA semantics.
3. Reject the build if any act/obligation is BREACH.
4. Resolve every source type and expression against the bounded native subset.
5. For UNKNOWN, retain semantically equivalent runtime guards; strict policy later rejects such an artifact.
6. For PROVEN, elide only guards whose proof record matches source hash, obligation, DSA semantics, and lowering semantics.
7. Emit deterministic C plus an intermediate lowering report. Compile with a pinned Clang version, target triple, C language mode, and explicit flags.
8. Record source, proof, lowering, and toolchain identities for F3-C.

A failed parse, type check, unsupported lowering, compiler error, BREACH, or unrepresentable Int must not leave a publishable native artifact. Temporary output is removed on failure.

### 4.2 Integer semantics

Shera `IntN` follows the interpreter's fixed-width two's-complement wrap semantics for N in the supported set (initially 8, 16, 32, 64). Native lowering must not invoke C signed-overflow undefined behavior.

- Perform +, -, and * in the corresponding unsigned N-bit type, where modulo 2^N behavior is defined.
- Convert the resulting bit pattern to Shera's signed value with an explicit, tested conversion routine. Do not rely on an out-of-range unsigned-to-signed cast, whose result is implementation-defined in relevant C language modes.
- Signed comparisons use the corresponding Shera signed interpretation, not unsigned ordering.
- Pin the target/compiler assumptions and add compile-time assertions for the required widths and two's-complement target representation. If the target cannot satisfy them, reject the build.
- Division and remainder use truncation toward zero. Emit guards for divisor != 0 and the signed minimum divided/remaindered by -1 case. The exact Shera result for the overflow case must be taken from the interpreter/spec and tested; it must not be inherited accidentally from C UB.

Shera `Int` is mathematical/unbounded integer. It must never be silently lowered to int64. Lowering to int64 is permitted only when DSA proves the range of every relevant value and intermediate expression fits the signed 64-bit range. If the range is UNKNOWN or cannot be established, reject native lowering for that act/program; do not emit a truncated or wrapping int64 implementation. This representability rejection is distinct from an UNKNOWN contract obligation that can safely retain a runtime guard.

### 4.3 Guard equivalence

Runtime guards emitted in C must implement the same predicate, evaluation order, and observable failure category as interpreter guards for the supported subset. A guard must not be removed merely because an enclosing act is PROVEN if its own obligation is absent, stale, or has a different identity.

### 4.4 F3-A acceptance matrix

| ID | Class | Scenario | Required result |
|---|---|---|---|
| A-P1 | Positive | Supported IntN arithmetic and Bool result | C compiles; native result equals interpreter |
| A-P2 | Positive | PROVEN obligation with matching identities | Guard elided; ledger records exact proof and lowering identities |
| A-P3 | Positive | UNKNOWN runtime-checkable obligation, non-strict build | Guard retained; native rejects violating input consistently |
| A-N1 | Negative | Any BREACH obligation | No artifact under any policy |
| A-N2 | Negative | Int range not proven to fit int64 | Lowering rejected; no artifact |
| A-N3 | Negative | Unsupported AST/type/foreign boundary | Explicit lowering rejection; no placeholder output |
| A-N4 | Negative | Stale proof from different lowering_semantics | Guard retained or proof recomputed; never elided |
| A-X1 | Adversarial | Mutate lowering_semantics after proof cache population | Old proof cannot authorize guard removal |
| A-X2 | Adversarial | Signed overflow edge cases for every supported IntN | No C UB; exact interpreter semantics preserved |
| A-X3 | Adversarial | Division by zero and MIN/-1 | Equivalent deterministic guard/failure behavior |
| A-D1 | Differential | Same supported fixture in interpreter and native | Equal values, guard outcomes, and failure categories |

## 5. F3-B — Differential testing and deterministic fuzzing

The interpreter is the semantic oracle for the supported subset, not a proof that either implementation is universally correct.

- Run the same serialized input corpus against interpreter and native executable.
- Compare returned values, runtime guard outcomes, failure categories, and relevant exit codes.
- Fuzz with fixed, recorded seeds and bounded deterministic execution budgets. Store seed, generator version, corpus entry, and target subset in CI artifacts.
- Generate valid-input cases satisfying `ask` preconditions separately from invalid-input cases that violate them. For invalid cases, require equivalent rejection behavior on both engines.
- Shrink every divergence to a minimal reproducer. Preserve each divergence as a permanent regression fixture with classification: interpreter defect, backend defect, verifier/proof defect, or specification ambiguity.
- A PROVEN act whose corresponding native guard is elided receives a dedicated soundness campaign: generated inputs satisfying asks must not cause interpreter guard failure or native crash. Any such result blocks the gate and is investigated as a proof/lowering defect, not dismissed as random fuzz noise.
- A zero-divergence result is reported only as agreement over the named corpus, seeds, and tested domain. It is not a proof of compiler correctness.

### F3-B acceptance matrix

| ID | Class | Scenario | Required result |
|---|---|---|---|
| B-P1 | Positive | Fixed regression corpus | Interpreter/native observations match |
| B-P2 | Positive | Deterministic seed replay | Same generated corpus and outcomes on repeated CI runs |
| B-P3 | Positive | Ask-valid generated inputs for PROVEN guard-elided acts | No interpreter guard failure and no native crash |
| B-N1 | Negative | Input violates ask | Both engines reject equivalently for supported cases |
| B-X1 | Adversarial | Boundary values around IntN min/max and arithmetic wrap | No divergence |
| B-X2 | Adversarial | Fuzz finds a mismatch | CI fails; minimized case and classification become permanent fixture before gate closure |
| B-X3 | Adversarial | Seed/corpus metadata altered or omitted | Fuzz acceptance fails as non-reproducible |
| B-D1 | Differential | Return, guard, overflow, and runtime-error comparison | Zero unexplained divergence in the recorded test domain |

## 6. F3-C — Signed trust manifest and fd-safe execution

### 6.1 Manifest

Emit a canonical, versioned `trust.json` sidecar containing at minimum:

- schema/version and artifact kind;
- `artifact_sha256`;
- `source_files_hash` and canonical relative source path/hash map;
- per-act and per-obligation verdict, tier, guard decision, obligation identity, and proof reference;
- `dsa_semantics` and `lowering_semantics`;
- mutation score and policy-relevant evidence;
- compiler identity, pinned Clang version, target triple, language mode, and exact flags;
- runtime/memory budget and native ABI/runtime version;
- deterministic build metadata.

The signature covers the canonical manifest payload including artifact hash, source hash, obligations/verdict/tier, mutation score, DSA/lowering semantics, compiler identity, target and flags. Signature fields themselves are excluded from the signed payload to avoid circularity.

### 6.2 Ed25519 trust model

Use Ed25519. The private signing key is never committed to the repository and is not embedded in the executable. The trusted public-key anchor is configured outside the repository and supplied explicitly to strict execution.

The trust claim is deliberately limited: authenticity relative to the locally configured trust anchor. It does not assert globally verified author identity, trusted build infrastructure, transparency, revocation, or cross-organization provenance. CI may use ephemeral test keys for positive/negative verification tests; production use requires an operator-managed local anchor.

Tampering with the executable, manifest, signature, source binding, or required semantics/toolchain fields must be rejected.

### 6.3 fd-safe verification and execution

Never implement strict execution as “hash a path, then exec that path.” The verifier must open the executable once, obtain metadata with fstat, hash bytes read from that same open file description, verify the signed manifest against that digest, and execute the same file object.

On the supported Linux target, use a carefully tested fd-based execution path (prefer fexecve where supported, or an equivalent descriptor-backed mechanism). Handle close-on-exec semantics explicitly. If the platform cannot guarantee same-object verification and execution, strict execution fails closed. Do not silently fall back to path-based exec. The verified descriptor must not be replaceable by a symlink/path swap between verification and execution.

Strict policy rejects UNKNOWN obligations. BREACH has already prevented artifact production and cannot be overridden by policy.

### F3-C acceptance matrix

| ID | Class | Scenario | Required result |
|---|---|---|---|
| C-P1 | Positive | Valid artifact, manifest, Ed25519 signature, configured anchor | Strict loader accepts and executes |
| C-P2 | Positive | Artifact and manifest bind exact source/proof/toolchain/lowering identities | All bindings verify |
| C-N1 | Negative | Missing/invalid signature or unknown anchor | Reject before execution |
| C-N2 | Negative | UNKNOWN obligation under strict policy | Reject before execution |
| C-N3 | Negative | BREACH build request | No artifact; no policy override |
| C-X1 | Adversarial | Modify binary after signing | Hash/signature mismatch; reject |
| C-X2 | Adversarial | Modify manifest and recompute unsigned hashes | Ed25519 verification fails |
| C-X3 | Adversarial | Swap path/symlink after descriptor open | Executed object remains the verified descriptor or execution fails |
| C-X4 | Adversarial | Close/reuse descriptor or race descriptor flags | No unverified object can execute; fail closed |
| C-D1 | Differential | Strict and non-strict handling of UNKNOWN | Non-strict retains guards; strict rejects; neither treats UNKNOWN as PROVEN |

## 7. F3-D — Same-environment reproducibility

Pin the CI image/toolchain, Clang version, target, C standard, linker, and exact flags. Set `SOURCE_DATE_EPOCH`; use relative source/build paths; normalize or eliminate timestamps, absolute paths, random identifiers, nondeterministic symbol ordering, and other uncontrolled build inputs.

Build the same source twice in clean output directories under the same environment and compare executable SHA-256 and canonical manifest payloads. Any difference fails the gate and must be diagnosed. The signing envelope may be tested separately if key/signature encoding introduces nondeterministic metadata; the unsigned canonical payload and executable must be reproducible.

Claim only same-environment reproducibility. Do not claim cross-environment or bit-for-bit reproducibility across different toolchains/platforms.

### F3-D acceptance matrix

| ID | Class | Scenario | Required result |
|---|---|---|---|
| D-P1 | Positive | Two clean builds, same pinned environment and SOURCE_DATE_EPOCH | Executable hashes and canonical build metadata match |
| D-N1 | Negative | Unpinned compiler or missing required reproducibility input | Gate rejects configuration |
| D-X1 | Adversarial | Inject timestamp, absolute path, or unstable symbol ordering | Reproducibility test detects mismatch |
| D-X2 | Adversarial | Build outputs differ while source is unchanged | Gate fails; no reproducibility claim |
| D-D1 | Differential | Compare two independently created build directories | Identical executable bytes and canonical manifest payload |

## 8. Memory and runtime model

Initial native memory model is deliberately constrained:

- Arena per act invocation, implemented as a bounded bump allocator.
- Invocation arena is released when the act returns.
- Values are immutable; values crossing invocation boundaries are copied into the caller's arena according to a documented return-value ABI.
- Initial `List<Int>` representation is a length plus pointer into the owning invocation arena.
- No GC, cycles, mutable shared heap, or object lifetime escaping an invocation except by the explicit copy rule.
- Arena capacity is bounded and recorded as a runtime budget in the trust ledger/manifest.
- Allocation exhaustion produces one deterministic runtime failure category and fixed exit code; it must never become undefined behavior or silent truncation.

This model does not provide long-lived mutable heap objects, shared mutable state, concurrency, or general-purpose resource management. Those are out of F3 scope and must be stated in `HONESTY.md` before the gate is closed.

## 9. F3-DONE criteria and execution order

1. Commit this design and its acceptance matrix after repository audit.
2. Implement F3-A and obtain CI GREEN for its positive, negative, adversarial, and differential acceptance.
3. Implement F3-B and obtain CI GREEN, including deterministic seeds, stored corpus, shrinking, and regression fixtures for every discovered divergence.
4. Implement F3-C and obtain CI GREEN for signatures, trust-anchor verification, tamper rejection, strict UNKNOWN rejection, and fd-safe execution.
5. Implement F3-D and obtain CI GREEN for two clean same-environment builds.
6. Update `HONESTY.md` with the exact supported subset, integer semantics, memory limits, trust assumptions, and evidence links.

Each gate must run on the exact main commit. Preserve all RED history and explain whether a RED represents a product defect, test defect, or infrastructure defect. F3 is CLOSED only when all four gates are GREEN. F4 remains closed until then. F2 and Packages A–D are not reopened by this work.

## 10. Explicit open questions that block implementation details, not the design baseline

The F3-A audit must resolve from the actual interpreter/AST/spec before emitting C:

1. Exact observable interpreter behavior for IntN division/remainder at MIN/-1 and division by zero.
2. Whether bounded loops are represented and executed in the current AST/runtime, and whether DSA proves their relevant bounds.
3. Exact CLI/project compilation boundary and whether one unsupported act rejects the whole project or can be excluded without changing linkage semantics. Default: reject the whole artifact.
4. Exact return-value ABI for List/Option/Result under the per-invocation arena model.
5. Supported Clang target and C standard; default initial target is the CI Linux x86_64 environment, not a portability claim.

No implementation may guess these answers. Resolve them with source inspection and acceptance fixtures; if the current language does not define a behavior, specify the smallest compatible rule without changing EBNF and add interpreter tests first.
