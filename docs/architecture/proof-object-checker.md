# Proof-Object Checker Design

**Status:** design proposal only; no proof exporter, checker, compiler, loader, tests, or CI changes are implemented by this document.  
**Audit base:** `main` at `8e9185254a0b29b1786451b5f1ed6883b828e907` (P7 merge, PR #63).  
**Decision:** **NOT YET FEASIBLE for the complete current DSA fragment.** A bounded integer/Boolean SSSV feasibility spike is justified. Z3 remains in the trusted computing base (TCB) until an independent checker with a non-vacuous soundness argument accepts real proof objects and adversarial rejection criteria pass.

## 1. Scope and non-goals

P7 makes strict Trust Boot require authenticated SMT-LIB2 query evidence and re-solve that evidence before the SSSV application starts. This closes the *policy* path: the loader rejects missing evidence, the manifest signature authenticates the recorded query, and deep boot fails closed when the re-check does not return success.

It does not make the solver independent. The producer and the re-checker both call the same Z3 implementation through `Z3Ctypes`. A solver defect or malicious solver that returns a false `UNSAT` result can therefore satisfy both invocations. The signed Merkle root proves the integrity and identity of the recorded evidence; it does not prove that the evidence is a sound derivation.

This document evaluates a future proof-carrying approach. It does not implement it, does not change the P7 mandate, and does not claim Z3 has been removed from the TCB.

## 2. Source micro-audit

### A1. Current Z3 C API binding and query re-check

The current binding is a deliberately small `ctypes` wrapper. Selected source excerpts from `src/dsa/solver.py`:

```python
self.ctxf=bind("Z3_mk_context",[P])
self.mk_solver=bind("Z3_mk_solver",[P])
self.solver_assert=bind("Z3_solver_assert",[P,P,P],None)
self.solver_to_string=bind("Z3_solver_to_string",[P,P],ctypes.c_char_p)
self.solver_from_string=bind("Z3_solver_from_string",[P,P,ctypes.c_char_p],None)
self.solver_check=bind("Z3_solver_check",[P,P],I)
self.solver_model=bind("Z3_solver_get_model",[P,P])
self.model_str=bind("Z3_model_to_string",[P,P],ctypes.c_char_p)
```

**Source:** `src/dsa/solver.py:77-79,111-118`.

Other bound functions construct Int, Bool, bit-vector, sequence and array sorts; Boolean and arithmetic terms; and solver parameters. The timeout helper sets only the `timeout` parameter. The current binding does **not** bind `Z3_solver_get_proof`, and the context setup does not call `Z3_set_param_value(cfg, "proof", "true")`.

This is an implementation gap, not a limitation of the entire Z3 C API. The official C API documents `Z3_solver_get_proof`; it returns the proof for the last check, but errors if proof generation was not enabled when the context was created or if the last result was not UNSAT. The same API documents setting `proof=true` on the configuration before context creation. See [Z3 C API: proof retrieval and context configuration](https://z3prover.github.io/api/html/group__capi.html).

The code's current re-check path is:

```python
self.set_timeout(ctx,solver,timeout_ms)
self.solver_from_string(ctx,solver,smt2.encode("utf-8"))
if self.get_error_code(ctx)!=0:
    raise ValueError("stored SMT-LIB2 query could not be parsed by Z3")
verdict=self.solver_check(ctx,solver)
if verdict==-1:
    return "UNSAT", None
if verdict==0:
    return "UNKNOWN", None
```

**Source:** `src/dsa/solver.py:164-186`.

Thus `recheck_smt2` creates a fresh Z3 context and solver, parses the stored SMT-LIB2 text with `Z3_solver_from_string`, checks the parsed assertions, and maps Z3's result to `UNSAT`, `UNKNOWN`, or `SAT`. It does not consume a proof object. A fresh context is useful isolation of solver state; it is not an independent implementation or independent proof check.

Query export is also important to the design. `export_counterexample_query` combines each captured check's assumptions and negated goal as a conjunction, combines those counterexample cases with a disjunction, asserts the resulting term into an export solver, and prints it with `Z3_solver_to_string` (`src/dsa/solver.py:136-162\)). The encoder constructs Z3 AST terms directly; the stored text is Z3's serialization of those terms, not an independently authored source-language translation.

The metadata recorded beside the exported query is limited to fields such as `engine`, `timeout_ms`, `expected`, `dsa_semantics`, `solver_version`, `format`, and `producer_verdict` (`src/dsa/solver.py:1964-1980\)). Those fields identify the producer and expected result; they do not enable proof generation or certify a derivation.

### A2. Actual DSA query language and theories

The query is not currently restricted to quantifier-free linear integer arithmetic (QF_LIA). The source supports a mixed, quantifier-free term fragment whose exact combination depends on the program being verified. The current code does not emit a declared `set-logic` restriction that narrows every query to one standard SMT logic.

| Shera construct / encoder path | Z3 representation in source | Consequence for proof-format coverage |
|---|---|---|
| `Int`, `Bool` | Mathematical Int sort and Bool sort (`solver.py:317-348`) | Integer and Boolean reasoning. |
| Integer arithmetic | Int add, subtract, multiply, division and remainder (`solver.py:389-395,840-854`) | Not LIA-only: multiplication may have two symbolic operands; division/remainder are also present. |
| `Int8/16/32/64` | Fixed-width bit-vectors with signed arithmetic, division, remainder and signed comparisons (`solver.py:343-348,840-848`) | Bit-vector theory is required for these types. |
| `List<Int>` | Length as Int and data as `Array(Int, Int)`; literals use constant-array/store and indexing uses select (`solver.py:442-450,688-703,788-800`) | Array theory is part of the wider DSA fragment. |
| Direct `Text` | `Seq(BitVec(8))`; UTF-8 literals become byte sequences; concat, equality, length and contains use sequence operations (`solver.py:317-325,368-384,677-679,722-728,831-834`) | Sequence theory is required; it must not be silently equated with a solver's string-theory coverage. |
| Text ordering | An uninterpreted `shera_text_ge` function over two byte sequences, with reflexivity and totality constraints (`solver.py:325-340,831-838`) | This is an abstraction, not a byte-lexicographic ordering definition. A proof checker can validate the encoded abstraction, not strengthen its semantics. |
| Records, shapes, `Option`, `Result`, branching | Field-wise terms, integer tags, equality, Boolean connectives and `ite` (`solver.py:442-506,576-598,627-635,732-783`) | Additional Boolean/EUF-style structure and combinations of the underlying field theories. |

Selected encoder excerpts make the representation concrete:

```python
self.int_sort=self.backend.mk_int_sort(ctx); self.bool_sort=self.backend.mk_bool_sort(ctx)
self.text_byte_sort=self.backend.mk_bv_sort(ctx,8)
self.text_seq_sort=self.backend.mk_seq_sort(ctx,self.text_byte_sort)
self.int_array_sort=self.backend.mk_array_sort(ctx,self.int_sort,self.int_sort)
```

**Source:** `src/dsa/solver.py:323-326`.

The arithmetic and sequence dispatch includes:

```python
if typ=="Text":
    if op=="+": return self.args(b.mk_seq_concat,[a,d])
    if op==">=": return self._text_ge(a,d)
is_bv=typ.startswith("Int") and typ!="Int"
if op=="*": return b.mk_bvmul(c,a,d) if is_bv else self.args(b.mk_mul,[a,d])
if op=="/": return self.trunc_div(a,d,typ)
if op=="%":
    if is_bv: return b.mk_bvsrem(c,a,d)
    q=self.trunc_div(a,d,typ); prod=self.args(b.mk_mul,[q,d])
    return self.args(b.mk_sub,[a,prod])
```

**Source:** `src/dsa/solver.py:831-854`. This is why the actual encoder fragment cannot be summarized as QF_LIA: type selection and operator dispatch include bit-vectors and sequences, while mathematical Int multiplication/division/remainder are also emitted.

For the P8.1 SSSV candidate, the checked-in Phase 3 fixtures are narrower. `examples/sssv_phase3/main.sx` and `strict_ledger.sx` use Int/Bool inputs, integer bounds, addition, and a tagged `Result<Int,Int>`. `examples/sssv_phase3/validator.sx` uses Int/Bool fields, addition/subtraction, comparisons, and conditional expressions. These fixtures do not exercise Text, List/Array, bit-vectors, or variable-by-variable multiplication. This is a plausible bounded integer/Boolean spike target, **not** evidence that the complete DSA fragment is QF_LIA.

### A3. Current TCB inventory

| Component | Why it is currently trusted | What a proof-object checker would and would not change |
|---|---|---|
| Shera parser, type checker, compiler and DSA encoder | They determine which source program is accepted and which SMT query represents its obligations. The source hash and semantics identifiers bind build identity; they do not independently prove the translation correct. | Remain trusted for source-to-query correspondence unless a separate translation-validation/formalization project is completed. |
| Z3 library and its proof/search implementation | The current producer derives `PROVEN` from Z3's UNSAT result; P7 deep re-check invokes Z3 again. | Could become an untrusted proof producer only after an independent checker validates every accepted proof object for the exact query. |
| Ed25519 signing key and runtime trust key | `src/ledger/native_auth.py` signs the canonical manifest payload with Ed25519 and checks it with the configured public trust key. | Remain trust anchors for manifest authenticity and signer authorization. A compromised private key can still sign false source/query/artifact bindings. |
| Hash/Merkle implementation and manifest verifier | They validate canonical hashes, query/obligation identity, proof leaves, Merkle root, and artifact digest. | Remain trusted for integrity, byte identity, and fail-closed schema enforcement; they do not validate inference rules. |
| Host adapter and artifact loader | `src/host/sssv_adapter.py` authenticates the artifact and manifest, then invokes deep re-check before the SSSV host is usable. | Remain trusted to enforce the verification result, prevent execution on failure, and bind the checked artifact bytes to the loaded artifact. |
| Future standalone proof checker and its parser/kernel | Not implemented. | Would itself be in the TCB. It must be materially smaller, auditable, deterministic, fail-closed, and free of Z3/cvc5 runtime dependencies. |

Relevant existing source:

```python
signature = key.sign(canonical_native_json(payload))
```

**Source:** `src/ledger/native_auth.py`, `sign_native_manifest`.

```python
verdict, counterexample = solver.recheck_smt2(query["smt2"], timeout_ms)
```

**Source:** `src/ledger/native_recheck.py`, `recheck_authenticated_obligations`.

```python
if result.get("exit") != "ok":
    raise TrustBootError(...)
```

**Source:** `src/host/sssv_adapter.py`, `SSSVHostValidator._trust_boot`.

P7 also records the remaining anchors explicitly in `HONESTY.md`: Z3 remains in the TCB, and query/source correspondence is not independently re-derived by the re-checker.

## 3. D1 — Threat model

### What P7 re-solve can detect

Re-solving the authenticated query can detect several classes of inconsistency:

- The signed manifest, query bytes, source hash, proof leaf, Merkle root, or artifact digest has been altered or mismatched.
- A stored query is malformed and cannot be parsed by the selected Z3 runtime.
- The re-check returns SAT, or returns UNKNOWN/timeouts, instead of UNSAT.
- Required query evidence is absent, duplicated, or not bound to the expected obligation identity.

These are meaningful integrity and consistency checks. They do not make the solver independent.

### What P7 re-solve cannot reliably detect

The producer and re-checker use the same Z3 implementation family. A common-mode bug, unsound theory lemma, compromised binary, or malicious solver can return UNSAT for a satisfiable query on both invocations. Repeating the same algorithm in a fresh context does not provide an independent proof of unsatisfiability. Matching solver versions and matching UNSAT results are not a mathematical certificate.

### What independent proof checking adds

A proof object is a finite derivation tied to a specific formula. A small checker validates each inference against a defined proof calculus and accepts only when the derivation closes the exact query to contradiction. The solver can then be treated as an untrusted proof producer: a false UNSAT claim without a valid derivation is rejected.

This guarantee depends on the soundness of the checker, parser, proof rules, theory side-condition implementations, and exact query binding. A checker that accepts a generic `trust` or `hole` step has not discharged that step and cannot be counted as an independent proof checker for that result.

**Critical boundary:** a proof object proves the SMT query embedded in the manifest. It does not prove that the compiler/encoder translated the intended Shera source into that query. A perfectly valid proof of the wrong query is still irrelevant to the source program. Source identity must remain bound by `source_files_hash`, DSA semantics identity, act/obligation identity, and the trusted producer/encoder pipeline. Removing Z3 from the solver-verification TCB does not remove the compiler/encoder from the source-to-query trust boundary.

## 4. D2 — Proof-format survey

### LFSC

cvc5 can emit LFSC proofs. LFSC is based on the Edinburgh Logical Framework plus computational side conditions; proof rules are defined in theory signature files, and a C++ checker is available. cvc5 documents support for proofs over its theories, but also explicitly documents internal proof rules that are not yet covered by LFSC signatures. Those are emitted as trust steps, which justify an arbitrary formula without a derivation. Such steps must be rejected for Shera's assurance target; a proof with any unresolved trust step is not accepted.

- **Solver support:** cvc5 proof output via `--proof-format-mode=lfsc`.
- **Checker:** the LFSC checker and the exact, versioned signature files/side-condition code.
- **Fit:** potentially broad, but exact cvc5 signatures must be checked for every theory and inference used by Shera's actual queries.
- **Risk:** unsupported rules become trust steps; signature and side-condition code remain in the checker TCB; proof size and performance are unknown for Shera.
- **Assessment:** credible research candidate, not yet demonstrated for Shera.

Reference: [cvc5 LFSC proof-output documentation](https://cvc5.github.io/docs/cvc5-1.3.2/proofs/output_lfsc.html).

### Alethe

Alethe is an SMT proof format first implemented by veriT and also emitted by cvc5. Carcara is a Rust checker/elaborator that checks an Alethe proof against the original SMT-LIB query. The cvc5 documentation inspected for this design states that its Alethe proofs currently cover equality with uninterpreted functions, linear arithmetic, bit-vectors, and parts of the theory of strings. This list does **not** establish coverage for Shera's non-linear Int multiplication, arrays, or the exact `Seq(BitVec(8))` encoding used for Text. String-theory support must not be assumed to imply support for that sequence sort or every sequence operator.

Alethe outputs can contain `hole` steps for untranslated rewrites. A checker result that reports holes/unsupported steps is not a successful proof check. The format, exporter, checker and supported rule set must be version-pinned and tested against real DSA formulas.

- **Solver support:** cvc5 (`--proof-format-mode=alethe`) and veriT for their supported fragments.
- **Checker:** Carcara; it accepts both the proof file and original SMT-LIB problem file.
- **Fit:** best initial alternative for a deliberately bounded SSSV Int/Bool fragment if every produced rule is supported and hole-free.
- **Risk:** current documented Alethe theory support does not cover the full Shera DSA combination; format/rule coverage and version compatibility require a measured spike.
- **Assessment:** strongest practical candidate for a bounded integer proof experiment; not a full-DSA solution yet.

References: [cvc5 Alethe proof-output documentation](https://cvc5.github.io/docs/cvc5-1.3.2/proofs/output_alethe.html), [Carcara checker](https://github.com/ufmg-smite/carcara), and [veriT](https://www.verit-solver.org/).

### Z3-native proofs and the upstream F* checker

The Z3 C API exposes `Z3_solver_get_proof`. Proof generation must be enabled before context creation using `Z3_set_param_value(cfg, "proof", "true")`; SMT-LIB scripts can use `:produce-proofs true` before declarations/assertions and `(get-proof)` after an UNSAT check. This confirms extraction capability, not independent proof validation. The emitted proof representation is solver-specific rather than a portable standardized certificate.

There is also an official Z3 F*/Pulse proof-checking effort in the Z3 repository. Its documented components include proof calculi, verified Pulse checkers, semantic rewrite recognizers, native proof marshaling, and a standalone OCaml executable that accepts SMT-LIB. **The verified in-memory Pulse checker developments are not linked into the standalone native CLI**; they are separate developments and must not be conflated with the native CLI's current guarantees. This is materially more relevant than assuming Shera must write a checker from scratch. It must nevertheless be treated as an upstream candidate, not an already-qualified Shera dependency.

The upstream technical report dated 2026-10-31 makes the assurance boundary unusually explicit:

- `ACCEPT` is intended to mean the proof document reaches closed `false`, every node was checked by an executable rule, and no obligation remains. `PARTIAL n` is **not** an UNSAT certificate; pending proof nodes remain undecided. `REJECT` denotes malformed or invalid proof input.
- The native adapter that reads Z3 proof ASTs is trusted code. The F* marshaler is verified, but the native/OCaml view adapter remains outside the F* proof.
- On the reported master baseline, the legacy global `model_sound` contract is uninhabited; the report demonstrates that the legacy kernel theorem is vacuous. The sort-indexed document theorem also lacks a proof that its quantifier hypotheses are inhabited on that baseline. Those are formal-assurance blockers, not minor implementation details.
- The report identifies inhabited per-node guarantees for a typed core (including canonical Boolean/equality rules, integer `+` and `*`, and bounded ground bit-vectors), but the broader legacy proof-rule families do not thereby inherit that guarantee. In particular, linear arithmetic/Farkas and LP/Gomory paths are listed against the uninhabited legacy contract; NLSAT assumptions and monomial interval/substitution steps remain pending on the legacy route. Arrays, sequences, strings, and regex do not have a general native-kernel theory branch there (binary sequence concatenation is only specially tagged).
- Consequently, the existence of the upstream checker, or a CLI `ACCEPT` from a particular build, is not sufficient evidence until the exact checker route, soundness theorem, root closure, rule coverage, and absence of pending obligations are reviewed for that pinned revision. The report itself states that the broader sort-indexed document theorem is not yet fully established on the reported master baseline.

This report is a point-in-time engineering assessment of the upstream repository baseline it identifies; it is not a Shera test result and must be rechecked against the exact upstream revision selected for any spike.

- **Solver support:** native Z3 API; official upstream F*/Pulse developments and an OCaml native bridge/checker are available as research candidates.
- **Checker:** the Z3 proof AST alone is not a checker. The F* route is promising only for the theorem-backed fragment and only when no proof obligations remain; the native adapter and exact input binding remain trusted.
- **Fit:** first candidate to evaluate against Shera's actual SSSV query corpus, because it preserves Z3 as proof producer and has a concrete independent-checking project.
- **Risk:** Shera does not bind proof retrieval; upstream formal-assurance gaps and incomplete rule/theory coverage may leave SSSV proofs `PARTIAL` or dependent on an uninhabited contract. No current Shera integration exists.
- **Assessment:** strongest Z3-preserving spike candidate, but **not yet an accepted production checker**.

References: [Z3 C API](https://z3prover.github.io/api/html/group__capi.html), [Z3 Basic Commands](https://microsoft.github.io/z3guide/docs/logic/basiccommands/), [Z3 upstream proof-checking overview](https://github.com/Z3Prover/z3/blob/master/fstar/PROOF_CHECKING.md), and [Z3 upstream technical checker report (2026-10-31)](https://github.com/Z3Prover/z3/blob/master/fstar/TECHNICAL_CHECKER_REPORT.md).

### DRAT

DRAT is a clausal proof format for propositional CNF. DRAT-trim checks a DIMACS CNF input together with a DRAT proof and verifies the proof sequence down to the empty clause. This is a mature path for SAT-level unsatisfiability certificates.

- **Solver support:** SAT solvers that emit DRAT after producing a CNF problem.
- **Checker:** DRAT-trim or another independently audited DRAT checker.
- **Fit:** useful for a propositional/bit-blasted subproblem, not a direct checker for Shera's mixed SMT formulas.
- **Risk:** the SMT-to-CNF reduction, bit-blasting, integer arithmetic reasoning, sequence/array theory lemmas, and any preprocessing must themselves be justified. A DRAT proof of an untrusted or incorrectly generated CNF does not prove the original SMT query.
- **Assessment:** auxiliary layer only unless a separately checked SMT-to-CNF/theory-proof pipeline is supplied.

References: [DRAT-trim format and checker](https://github.com/marijnheule/drat-trim) and [DRAT-trim paper](https://www.cs.cmu.edu/~mheule/publications/drat-trim.pdf).

## 5. D3 — Feasibility assessment and recommendation

### Assessment: NOT YET FEASIBLE for the complete current DSA fragment

The blocker is not that Z3 has no proof API. The official C API has `Z3_solver_get_proof`, and the Z3 repository has a concrete F*/Pulse checker effort. The blocker is that Shera has not extracted a proof or independently checked one. More importantly, the upstream technical report (baseline `8fbb275ab`, 2026-10-31) documents formal-assurance gaps in its reported master route: an uninhabited legacy `model_sound` contract makes the legacy theorem vacuous, and the sort-indexed document theorem's quantifier hypotheses are not shown inhabited on that baseline. Several relevant arithmetic/array/theory families remain pending or are backed by that legacy contract. An upstream `ACCEPT` must not be treated as an unconditional soundness guarantee until the exact pinned route's non-vacuous theorem and proof-rule coverage are independently reviewed.

The current DSA surface includes mathematical Int multiplication/division/remainder, signed bit-vectors, arrays for `List<Int>`, sequence terms for `Text`, and an uninterpreted Text-order abstraction. Existing Alethe coverage documented by cvc5 is narrower than that full combination. LFSC may cover more cvc5 theories, but unsupported rules can become trust steps, which are unacceptable for the stated goal. DRAT alone does not solve the SMT-to-CNF/theory-certificate problem. Z3's upstream checker is the most direct candidate to investigate first, but it is not currently qualified as a Shera production checker.

The checked-in SSSV Phase 3 source is a useful narrow starting point: integer bounds, addition/subtraction, comparisons, Boolean conditions, and tagged result/record terms. It avoids the current DSA Text, List/Array, bit-vector and nonlinear-multiplication paths in those fixtures. Even this narrower set is **not yet proven to fall inside a non-vacuously sound, fully closed upstream checker route**: the reported legacy arithmetic/Farkas proof families rely on the uninhabited contract, and the sort-indexed route has its own theorem-completeness caveat. A time-boxed spike must establish this rather than infer it from the fixture syntax.

### Recommended decision

1. **Keep Z3 in the TCB for now.** P7's re-solve remains the current protection. Do not relabel it proof checking.
2. **Evaluate the official Z3 F*/OCaml path first in P8.1** against the exact SSSV Phase 3 query bytes. Pin the upstream commit. Inspect which route actually produced the verdict; require zero pending obligations; review the non-vacuous theorem and root-closure guarantee for that route; and account for the trusted native/OCaml adapter. Do not equate a CLI `ACCEPT` with assurance if its theorem assumptions are not inhabited.
3. **Run an Alethe/Carcara control path** on exactly the same query bytes as an alternative-solver experiment. Alethe is useful only if Carcara fully checks the proof without holes or unsupported theory steps; this experiment does not mean Shera has changed DSA engines.
4. **Prefer the narrowest independently checkable output.** A proof is useful only when a pinned checker validates it without invoking a solver, rejects all holes/trust steps/pending obligations, and has a soundness argument applicable to the exact rules used.
5. **Do not replace the DSA engine based on a demo.** Require complete fixture coverage, adversarial rejection, theory-rule accounting, non-vacuous soundness review, and recorded size/performance data before selecting a production path.

A subprocess invocation of the Z3 binary is an operational alternative to the in-process `ctypes` binding, but it does not remove Z3 from the algorithmic TCB. Process isolation can reduce ABI/lifetime coupling; it cannot make a false UNSAT trustworthy. It helps only if the subprocess emits a proof accepted by a separate checker.

## 6. D4 — Proposed architecture after a successful spike

This architecture is conditional on P8.1 and P8.2 passing. It is not implemented in this change.

### Proof-object record

A first version should use an explicit, versioned record with at least:

```json
{
  "schema": "shera-proof-object/v1",
  "id": "exact-obligation-id",
  "realm": "exact-realm",
  "act": "exact-act",
  "query_sha256": "sha256-of-exact-smt2-bytes",
  "proof_format": "Alethe-or-approved-format",
  "proof_format_version": "pinned-version",
  "producer": "solver-name-and-version",
  "checker_profile": "approved-rule-profile",
  "proof_sha256": "sha256-of-proof-bytes",
  "proof": "embedded-proof-payload"
}
```

The proof payload should initially be embedded in the signed manifest for the simplest byte-binding story. A content-addressed sidecar is a later option only if path resolution, no-follow reads, size limits, digest binding, and artifact-directory confinement are specified. There must be exactly one unambiguous query/proof pair for every obligation claimed as PROVEN. The proof object must identify the exact SMT-LIB2 byte sequence, not a re-rendered or semantically guessed equivalent.

### Manifest and Merkle binding

Extend the existing act obligation digest from the current `{obligations, obligation_queries}` material to include canonical proof-object records, for example `{obligations, obligation_queries, proof_objects}`. The exact canonical schema and backward-compatibility rule must be frozen before implementation.

The proof object, query bytes, proof format/version, checker profile, and obligation identity must be authenticated by the existing manifest signature and included in the relevant Merkle leaf. Reject duplicate identities, missing pairs, extra objects, mismatched query hashes, unsupported formats, and inconsistent verdicts. Do not permit a PROVEN verdict to be inferred from the mere presence of a payload.

### Independent checker boundary

The checker receives only the canonical query bytes and the proof object. It must not load, link, spawn, or dynamically import Z3 or cvc5. It parses the supported proof language, validates every inference rule and theory side condition, checks the final contradiction, and returns a closed result such as `VALID` or `INVALID`. Unknown rules, missing premises, holes, trust axioms, unsupported theory terms, malformed encodings, resource-limit exhaustion, or checker errors all fail closed.

The checker itself is part of the TCB. Its source LOC, generated code, parser dependencies, cryptographic dependencies, build reproducibility, and dependency tree must be measured and reviewed. "Small checker" is an acceptance property to measure, not a size claim to make before implementation.

### Two-tier verification

- **Fast loader path:** retain signature, trusted-key, canonical digest, Merkle-root, source/artifact hash, and schema checks. This establishes authenticity and integrity; it must not be described as mathematical proof-object validation.
- **Deep verification path:** authenticate the manifest, then check every required proof object against its exact embedded query with the standalone checker and no solver. Only a fully checked set may receive a proof-checked startup state. A legacy P7 re-solve result must not be relabelled as proof-checked.

### TCB after successful adoption

Z3/cvc5 can be removed from the *proof-verification* TCB only for the theory fragment and proof format that the independent checker completely covers. The compiler/parser/type checker, DSA encoder, source/query correspondence, semantics identity, signer/private-key authorization, public trust key, manifest verifier, checker/parser/kernel, host adapter, and artifact-byte binding remain trusted. An independent proof checker does not prove that the SMT query is a faithful encoding of the Shera source.

## 7. D5 — Phased plan and measurable acceptance

### P8.1 — Proof-export feasibility spike (time-box: five engineering days)

**Scope:** the checked-in SSSV Phase 3 fixtures and the exact queries generated from them. No production code is changed by the P8 design PR.

**Work product:** a reproducible spike report containing the exact Shera commit, exact SMT-LIB2 hashes, pinned Z3 upstream commit, solver/checker versions, proof format, full proof payloads or content hashes, actual checker route, verdict (`ACCEPT`/`PARTIAL`/`REJECT` where applicable), all pending-obligation families, theorem/soundness review, proof sizes, wall-clock times, peak memory, checker source LOC, and dependency inventory.

**GO criteria:**

- 100% of the captured SSSV Phase 3 queries in the spike produce proof objects.
- The selected checker validates every proof against the exact query bytes without re-solving.
- For the upstream Z3 F* path, the exact pinned route has an applicable **non-vacuous** soundness theorem and a closed root; zero pending obligations are permitted. A `PARTIAL` result or a result backed only by the uninhabited legacy `model_sound` contract is NO-GO.
- No accepted proof contains a `trust`, `hole`, unknown, skipped, or unsupported inference/theory step.
- The checker runs without using solver re-solving as its proof validation. If a native adapter is required, its trusted code, interface, and dependencies are enumerated and reviewed.
- Negative controls (wrong query, changed proof byte, truncated proof, changed conclusion, removed premise, unsupported rule, and injected pending obligation) are rejected or reported as non-accepting.
- Proof export and checking remain within a declared, repeatable resource budget; all measurements and toolchain versions are preserved.

**NO-GO:** any missing proof, unsupported theory rule, opaque/unverified step, solver-dependent check, vacuous/inapplicable theorem, pending proof obligation, or accepted adversarial mutation stops the path. Record the blocker and reassess a smaller fragment or alternate format; do not promote the result to PROVEN.

**Proves:** only whether the bounded SSSV query fragment has a practical, independently checkable proof route with a soundness argument that applies to the exact route selected.

**Still OPEN:** the rest of DSA, general Int, arrays, bit-vectors, Text sequences, all arbitrary project programs, and source-to-query correctness.

### P8.2 — Minimal independent checker for the admitted integer fragment

**Work product:** a standalone, versioned checker for only the proof rules and theory fragment proven feasible in P8.1, with an explicit allow-list of accepted rules.

**Acceptance criteria:**

- The checker accepts every P8.1 valid proof and rejects every P8.1 adversarial control.
- Add adversarial cases for wrong query hash, wrong realm/act/obligation identity, missing or duplicated proof steps, invalid premise references, false arithmetic lemma, altered conclusion, truncation, unsupported rule, and proof payload substitution.
- Demonstrate that the checker executable and its runtime dependency graph contain no Z3/cvc5 library or subprocess dependency.
- Publish audited source LOC, dependency bill of materials, reproducible build inputs, resource limits, and the checker version/hash.
- Any unsupported term or rule returns failure/UNKNOWN; it never silently falls back to re-solving.

**Proves:** proof validation for the explicitly admitted integer/Boolean subset, not all Shera DSA.

**Still OPEN:** complete DSA coverage, larger proof stress/performance, full compiler/encoder correctness, and query-source correspondence.

### P8.3 — Manifest integration and strict proof-check mandate

**Work product:** a versioned manifest extension; proof-object/query binding in the obligation digest and Merkle leaf; loader integration; and a strict policy that requires independent proof checking for each obligation whose guard removal depends on PROVEN.

**Acceptance criteria:**

- Every required PROVEN obligation has exactly one query and one proof object with matching identity and query hash.
- Missing, duplicate, malformed, stale, tampered, unsupported, or non-checking proof objects fail closed before artifact execution.
- Deep verification checks proof objects without loading or invoking a solver.
- Fast verification remains clearly labelled as integrity/authenticity-only.
- Legacy artifact behavior is explicitly versioned and never upgraded to proof-checked by inference.
- Same-commit full regression and strict Trust Boot acceptance pass; RED history is retained.

**Proves:** integrated proof-object verification for the admitted checker profile.

**Still OPEN:** unsupported DSA theories, broader production proof performance, source-to-query independent validation, and any future semantics not covered by the approved checker.

## 8. D6 — Explicit OPEN register

1. **LFSC signatures:** exact cvc5 signatures and computational side conditions for every Shera theory/operator; detection and rejection of all trust steps.
2. **Alethe coverage:** exact rules for Shera's Int multiplication/division/remainder, arrays, bit-vectors, `Seq(BitVec(8))`, and custom `shera_text_ge`; string support is not assumed to imply sequence support.
3. **Text semantics:** byte sequence validity, UTF-8 domain constraints, concatenation/contains/length, and the current abstract Text ordering semantics.
4. **Proof object stability:** format versioning, solver-version compatibility, canonical serialization, parser hardening, and long-term archival.
5. **Proof size:** real per-obligation and aggregate sizes, storage overhead, compression, and denial-of-service limits.
6. **Performance:** generation time, checker time, memory, startup latency, and adversarial worst-case behavior.
7. **Checker assurance:** source LOC, dependencies, auditability, formal verification status, compiler/toolchain reproducibility, and vulnerability response.
8. **Query-to-source correspondence:** the source hash is an integrity anchor, not an independent proof that the compiler/encoder produced the correct query. A separate translation-validation or formal compiler argument remains OPEN.
9. **Manifest lifecycle:** schema migration, trust-key rotation/revocation, proof sidecar confinement if ever introduced, and legacy artifact policy.
10. **Alternative solver parity:** if cvc5/veriT is used for a bounded fragment, semantic equivalence with Shera's current DSA encoding and regression impact must be established before any engine replacement.

## 9. Decision record

P8 is a **design-only** result. The evidence supports the following precise conclusions:

- Current Shera `Z3Ctypes` does not retrieve proof objects; it serializes SMT-LIB2 and re-solves that text.
- Z3's C API does expose native proof retrieval when proof generation is enabled before context creation. That capability has not been wired into Shera or shown to yield proofs accepted by an independent checker for Shera's theories.
- The full DSA fragment is broader than the documented Alethe linear-arithmetic coverage and includes theories/operators whose proof support has not been established.
- A bounded SSSV Int/Bool spike is justified; a complete DSA proof-checker implementation is not yet justified by current evidence.
- **Z3 remains in the TCB. P8 does not implement a checker, does not extract proofs, and does not declare Z3 removed.**

### References

- [Z3 C API](https://z3prover.github.io/api/html/group__capi.html)
- [Z3 Basic Commands](https://microsoft.github.io/z3guide/docs/logic/basiccommands/)
- [Programming Z3 — Proofs](https://z3prover.github.io/papers/programmingz3)
- [Z3 upstream proof-checking overview](https://github.com/Z3Prover/z3/blob/master/fstar/PROOF_CHECKING.md)
- [Z3 upstream technical checker report (2026-10-31)](https://github.com/Z3Prover/z3/blob/master/fstar/TECHNICAL_CHECKER_REPORT.md)
- [cvc5 LFSC output](https://cvc5.github.io/docs/cvc5-1.3.2/proofs/output_lfsc.html)
- [cvc5 Alethe output](https://cvc5.github.io/docs/cvc5-1.3.2/proofs/output_alethe.html)
- [Carcara](https://github.com/ufmg-smite/carcara)
- [veriT](https://www.verit-solver.org/)
- [DRAT-trim](https://github.com/marijnheule/drat-trim)
- [DRAT-trim paper](https://www.cs.cmu.edu/~mheule/publications/drat-trim.pdf)
