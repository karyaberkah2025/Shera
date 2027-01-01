# Re-checkable Obligation Evidence (P4.0)

**Status:** implemented on the P4.0 branch; schema version remains v2.  
**Purpose:** independently re-solve the exact counterexample query produced by DSA for every embedded obligation represented as `PROVEN`, after authenticating the signed artifact manifest.

## Two verification tiers

Shera now has two intentionally separate verification paths.

### Tier 1 — normal loader verification

The normal native loader continues to authenticate the complete signed native manifest, schema-v2 payload, artifact digest, proof leaves and Merkle root, and the optional P3.1 proof-root statement when present. It verifies the query-aware act leaf digest if the additive `obligation_queries` field exists.

This path remains solver-free and unchanged in required manifest fields. Older schema-v2 manifests that omit `obligation_queries` retain the legacy act-leaf digest. A malformed or invalid query field, when present, is not ignored: it is authenticated and checked as part of the proof leaf.

Tier 1 answers: **is this artifact and its committed evidence authentic and internally consistent?**

### Tier 2 — on-demand `recheck-artifact`

Use:

```bash
shera recheck-artifact PATH --trust-key KEY
```

The command first reads the artifact through the existing no-follow, regular-file descriptor path and verifies its digest against the complete signed manifest using `verify_native_manifest`. Only after authentication succeeds does it process the embedded obligations.

For each audit-chain obligation marked `PROVEN`, the command locates its exact `{id, realm, act}` query record and solves the embedded SMT-LIB2 in a fresh Z3 context and solver. The command does not load, instantiate, or execute the native artifact, does not launch a subprocess, and does not instantiate a Wasmtime module. It has an 8-second total wall-clock budget; each individual solver timeout is bounded by both the producer setting and the remaining total budget.

Exit behavior is fail-closed:

| Exit | Meaning |
|---:|---|
| `0` | Every `PROVEN` claim was re-solved UNSAT and there are no unresolved `UNKNOWN` obligations. |
| `4` | Z3 returned SAT: a counterexample exists for a claim presented as `PROVEN`. |
| `5` | Solver returned UNKNOWN, timed out, is unavailable, the total budget expired, or an original `UNKNOWN` remains. |
| `8` | Manifest/signature, query shape, query-to-obligation identity, or query-aware digest verification failed. |

An `UNKNOWN` record is never promoted. Each query records `producer_verdict`; even if a query originally produced from an `UNKNOWN` result later solves UNSAT, recheck still returns exit 5. This prevents a later solver run from retroactively upgrading a producer's original UNKNOWN result.

## How the query is produced

The producer does not translate the human-readable `expression` field into a second formula. It exports the actual Z3 AST nodes from the existing `SMTEncoder` that performed DSA.

Each ordinary proof check has the logical form:

[
A_1 \land A_2 \land \cdots \land A_n \land \neg G
]

where the (A_i) are the exact assumptions asserted for that check and (G) is the checked goal. Captured groups are combined into one deterministic counterexample query:

[
Q = \bigvee_j \left(\bigwedge A_{j} \land \neg G_j\right)
]

Thus, SAT means at least one captured proof obligation has a counterexample; UNSAT means every captured counterexample branch is unsatisfiable. The query is rendered by Z3's own SMT-LIB2 serializer, rather than by a second Shera expression encoder.

The captured assertions include the applicable DSA asks, typed/domain constraints, text-order constraints, match-branch assumptions, result-equality constraints, and the negated postcondition or safety goal used by the original solver check. Division safety and list-index safety checks use their original DSA goals and assumptions. When symbolic match analysis proves a path infeasible, that path condition is also retained as a counterexample candidate: recheck must confirm the path remains infeasible, otherwise a newly feasible path could have been omitted from later postcondition checks.

Native Int-to-int64 range proofs use the same `SMTEncoder` and export path, with their own range-obligation identity and Tier-3 solver settings.

For the current audit-chain model, the normal act proof is represented by an aggregate act-contract obligation (one identity for the combined DSA checks in that act); native range proof, when applicable, is a separate `native-int64-range` obligation. The query record shape is:

```json
{
  "id": "realm.act.0",
  "realm": "realm",
  "act": "act",
  "smt2": "(... deterministic SMT-LIB2 ...)",
  "solver_settings": {
    "engine": "Z3",
    "timeout_ms": 5000,
    "expected": "UNSAT",
    "dsa_semantics": "...",
    "solver_version": "...",
    "format": "SMT-LIB2",
    "producer_verdict": "PROVEN"
  }
}
```

The actual timeout and semantics label are produced by the existing DSA tier; the example above is illustrative, not a fixed setting for every obligation.

## Binding queries into the proof leaves

The signed manifest contains the additive top-level `obligation_queries` array before signing. The producer's act-leaf `obligation_digest` now hashes the canonical pair of:

- the existing audit-chain obligations for the act; and
- that act's query records.

The P3.1 certificate builder and verifier both use the same `_act_obligation_digest` helper, so a standalone act certificate commits to the same expanded digest. There is no weaker certificate-specific path.

Backward compatibility is explicit: when the additive field is absent, the original schema-v2 digest calculation is preserved exactly. The loader's required schema-v2 fields are unchanged; the deep recheck is an optional, on-demand layer, not a new mandatory loader requirement.

## Runtime evidence

The repository scan used by the project's build scope contained 36 `.sx` source files, 47 `act` declarations and 49 `vow` declarations. The native acceptance fixture contains one act with two vows. On Runner #757, the R1 recheck reported one aggregate `PROVEN` act-contract obligation rechecked in **18.7 ms**. The R1 test asserts the measured operation remains below 10 seconds.

The P4.0 acceptance module contains seven tests:

- R1: a valid signed artifact is rechecked successfully;
- R2: changing an original UNKNOWN verdict to PROVEN, while leaving its query unchanged and re-signing with a valid key, is detected as SAT with a counterexample;
- R3: tampered SMT-LIB2 is rejected by the query-aware digest before the solver is called;
- R4: UNKNOWN remains UNKNOWN and is never promoted;
- R5: deterministic rebuilds produce identical query records;
- R6: recheck does not load or execute the artifact, launch a subprocess, or instantiate a Wasmtime module (the Z3 runtime is primed before the `ctypes.CDLL` prohibition is applied);
- an additional path test confirms that an infeasible match-path constraint is included in the recheck query and remains UNSAT.

Runner #757 reported all seven tests `ok` and `Ran 7 tests in 0.749s`. The measured R1 line was:

```text
P4.0 R1 measured: 1 PROVEN obligation(s) rechecked in 18.7 ms
```

The same Runner's full v0.1.1 unit suite reported `Ran 602 tests in 31.174s` and `OK`. P3, P3.1 and P4.0 acceptance steps, the adversarial trust trial, the remaining integration checks, and the final `validate` job all completed successfully.

## Honest trust boundaries

1. **Z3 remains in the trusted computing base (TCB).** P4.0 independently re-solves the signed query, but does not validate a proof object with a small proof checker such as LFSC. An LFSC-style proof-object checker is a future research phase and remains **OPEN**.
2. **The rechecker validates verdict relative to the embedded query.** The correspondence between that query and the source program is anchored by the signed `source_files_hash` and the source audit. P4.0 does not independently re-parse and re-derive the query from source during recheck.
3. **A fully malicious signer rebuilding all evidence consistently is a full signing-key compromise.** That threat is outside this mission's scope.
4. **The solver is native code; the artifact is not.** A clean process may load the Z3 shared library through `ctypes` as part of the solver TCB. R6 primes that solver runtime before patching `ctypes.CDLL` to raise, then demonstrates that the recheck path does not dynamically load the artifact. Do not interpret R6 as a claim that Z3 itself is not native code.

The trust claim is therefore specific: after signature and Merkle verification, Shera can independently ask Z3 to re-solve the exact embedded DSA counterexample query. It is not a claim that the solver has been removed from the TCB or that source-to-query correspondence is itself proof-object checked.

## P7 — Strict Policy Trust Mandate

P4.0 introduced re-checkable query capture as an opt-in producer capability. The default DSA entry points still do not capture SMT-LIB2:

```python
def verify_act(program, act, tier=2, essence=None, _validated=False, export_query=False):
```

`verify_program(..., export_queries=True)` and `verify_int_range(..., export_query=True)` are the native producer's explicit capture paths. Development builds retain opt-in behavior: when the caller does not request export, `obligation_queries` may be absent or empty. If query serialization fails in development, the already-computed DSA/range verdict remains the same; the query is simply unavailable.

### Strict policy is now mandatory-capture

For `build-native --policy strict`, P7 enforces a stronger producer contract:

1. Load the CLI policy with `load_cli_policy` and require `reject_unknown=true` plus a `critical_realms` list. The same loaded policy is passed to `check(program, policy=capability_policy)`.
2. Strict native builds reject semantic verdicts other than `PROVEN`. In particular, a foreign-boundary `UNKNOWN` is not an exception for strict WASM: the external implementation has no DSA-produced SMT query and cannot be independently re-solved. It is rejected as UNKNOWN rather than being represented as proven or given a synthetic query.
3. Before manifest emission, every audit-chain obligation whose producer verdict is `PROVEN` or producer `UNKNOWN` must have exactly one query with the same `(id, realm, act)`, non-empty SMT-LIB2 text, and `solver_settings.producer_verdict` matching that obligation.
4. Duplicate identities, malformed records, missing queries, and producer-verdict mismatches reject the build with audit exit code 8. The output contains only the diagnostic `ledger.json` with `artifact_emitted=false`; no binary or manifest is published.
5. Query-export exceptions are isolated from the underlying proof result. Strict fails closed because the required evidence is absent. Development remains optional and can still emit an artifact without that query evidence.

The strict coverage gate runs after the audit chain has been produced and before manifest construction. It does not convert `UNKNOWN` to `PROVEN`, and it does not change solver semantics.

### Query-aware proof digest and legacy compatibility

The proof-leaf digest already has two intentional forms:

```python
def _act_obligation_digest(obligations, obligation_queries=None):
    if obligation_queries is None:
        return _sha256_canonical({"obligations": obligations})
    return _sha256_canonical({
        "obligations": obligations,
        "obligation_queries": obligation_queries,
    })
```

Strict manifests always include `obligation_queries`, so their proof leaves and proof root bind the exact query evidence. The verifier/loader's required schema-v2 fields are unchanged. For a legacy schema-v2 manifest that has no `obligation_queries` field, the loader retains the legacy digest calculation and continues to authenticate it. Loading a legacy artifact is not the same as accepting it for deep Trust Boot: `deep_recheck=True` requires re-checkable queries and rejects an artifact with no query records.

### Development versus strict

| Producer policy | Query capture | Missing/failed query export |
| --- | --- | --- |
| `development` | Opt-in | Does not alter the underlying DSA/range verdict; build can proceed without the optional query evidence. |
| `strict` | Mandatory for all checked `PROVEN` and producer-`UNKNOWN` obligations | Fail closed before manifest/binary publication. |

Strict rebuild determinism is checked by comparing the complete `obligation_queries` array and `proof_root` across two builds with the same source and `SOURCE_DATE_EPOCH`.

### P7 demo boot

The reference SSSV WSGI demo no longer exposes a weaker `--deep-recheck` opt-in. `main()` always constructs `SSSVHostValidator(..., deep_recheck=True)` before application creation or socket binding. `/healthz` therefore reports `deep-verified` only after successful startup re-solving; it returns no artifact or key paths.

### P7 acceptance evidence

Runner #776 (run ID `53112646360`, tested code head `1318ad9fc45acca0806d78616cee5168286c3e49`) completed with GitHub Actions API status `completed` and conclusion `success`. The `validate` job and M2 archival diagnostics job both concluded `success`. Unified v0.1.1, P4.0, P5, P6, and P7 acceptance steps all completed successfully.

P7's six focused tests reported `Ran 6 tests in 1.150s` and `OK`; the full unit suite reported `Ran 618 tests in 36.995s` and `OK`. The exact test names and complete RED history are preserved in `HONESTY.md`.

### P7 trust limits

Z3 remains in the trusted computing base. Query re-solving is not LFSC proof-object checking; LFSC remains OPEN. The relationship between signed SMT-LIB2 and source is anchored by the signed source audit/digest, not independently re-derived by the rechecker. The WSGI sample remains single-threaded and process-local; concurrency, GC/lifetime stress and durable transactional state remain OPEN.