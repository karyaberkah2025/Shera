# Shera Adversarial Trust Trial

This suite composes existing Package A-D behavior without changing compiler,
grammar, solver, or trust architecture.

- Weak specification: reuses `tests/golden/clamp_weak.sx`, builds a real
  development artifact/ledger in the critical `money` realm, checks DSA
  `PROVEN`, inspects the mutation engine's recorded score and surviving
  specification-gap mutants, then verifies strict policy rejection.
- Artifact tampering: invokes the existing strict source-mismatch integration
  regression so the Trial exercises the same preserved artifact/ledger and
  exit-code-8 check.
- Loop uncertainty: reuses the existing dynamic-loop-without-invariant case.
  Auto-Tier classifies this unsupported loop fragment as `UNKNOWN` at Tier 2
  and deliberately does not waste a Tier 3 retry; strict policy rejects it.

## Cross-layer decision evidence

The weak-spec assertion reads the actual ledger written by the strict build
attempt and checks its DSA verdict and mutation score together with the CLI's
actual `POLICY_REJECTED` JSON. The existing CLI writes its fresh audit ledger
before policy evaluation, but only seals/writes the matching artifact after
policy acceptance. On strict-policy rejection, the CLI finalizes the current
ledger with a SHA3-256 integrity checksum and an explicit `build_outcome`
record (`POLICY_REJECTED`, policy, failure reasons, candidate artifact digest,
`artifact_emitted: false`, and `execution_permitted: false`). The diagnostic
ledger is not pair-sealed and cannot authorize execution. A prior artifact may
remain on disk, but its old binding does not match the rejection ledger, so
strict loading fails closed. The rejection JSON includes a human-readable
summary and the diagnostic-ledger path. The tests assert the persisted ledger
and CLI response using actual build evidence.

Run with:

```bash
python -m unittest tests.adversarial_trust.test_trial -v
```
