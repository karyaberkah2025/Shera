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

The weak-spec assertion reads the actual development-build `.shera/ledger.json`
and evaluates that exact artifact/ledger pair with the existing strict policy
evaluator. It asserts the DSA verdict, mutation score, and derived policy
decision together. The rejected strict build does not overwrite or persist a
new ledger: the CLI evaluates policy before sealing/writing the final pair.
Accordingly, `policy_decision` in the test's observed JSON is derived from the
real `evaluate_policy` result, not falsely represented as a field persisted
by Shera. The CLI's actual `POLICY_REJECTED` JSON is asserted separately.

Run with:

```bash
python -m unittest tests.adversarial_trust.test_trial -v
```
