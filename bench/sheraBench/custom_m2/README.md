# Custom M2 observation: five independent model families

This is a separate diagnostic experiment based on the owner's three pact-only prompts and the 15 responses supplied in the conversation. It does not alter the official four-task `sherabench-m2-v1` task set or its digest.

## Reproduce

```bash
python -m unittest tests.test_sherabench_custom_m2 -v
python -m bench.sheraBench.custom_m2.evaluate
```

The evaluator inserts each raw pact response into the fixed act signature/body supplied by the task, then runs the actual Shera parser, type checker, required-contract checks, tier-2 DSA verifier, and Contract Mutation Score. It never rewrites a model answer (for example, replacing `give` with `result` or `and/or` with `&&/||`). Each response now reports a separate qualification bit requiring complete required contracts, DSA `PROVEN`, and mutation score ≥ 0.8. The raw response and the older correctness tally are preserved; mutation qualification is an additional measurement, not a rewrite of the earlier result.

## Interpretation and limitations

- The denominator is 15 responses: five model families × three tasks.
- The baseline is a locally authored reference pact, not an independently measured competing system. It is a harness sanity check, not the official M2 comparator.
- Exact model IDs/versions, collection timestamps, prompt hashes, and raw-response archive URLs were not supplied. The fixture records those fields as unavailable rather than inventing them.
- Consequently this report is diagnostic and does not satisfy the official M2 evidence bundle requirements. It cannot change official M2 from `NOT_RUN`.
- The custom task set is distinct from official M2-001..004. In particular, the official M2-001 rubric currently checks only `result >= a` and `result >= b`, which does not fully specify maximum; this custom experiment correctly requires the result to equal one of the inputs as well.

Calibration controls are exercised in `tests/test_sherabench_custom_m2.py`: a `vow true` pact must receive mutation score 0, and an `inc8_safe` pact missing the `x < 127` precondition must BREACH with counterexample x=127.

Raw answer text is preserved in `responses.json`.
