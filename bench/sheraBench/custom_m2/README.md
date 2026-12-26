# Custom M2 observation: five independent model families

This is a separate diagnostic experiment based on the owner's three pact-only prompts and the 15 responses supplied in the conversation. It does not alter the official four-task `sherabench-m2-v1` task set or its digest.

## Reproduce

```bash
python -m unittest tests.test_sherabench_custom_m2 -v
python -m bench.sheraBench.custom_m2.evaluate
```

The evaluator inserts each raw pact response into the fixed act signature/body supplied by the task, then runs the actual Shera parser, type checker, required-contract checks, and tier-2 DSA verifier. It never rewrites a model answer (for example, replacing `give` with `result` or `and/or` with `&&/||`).

## Interpretation and limitations

- The denominator is 15 responses: five model families × three tasks.
- The baseline is a locally authored reference pact, not an independently measured competing system. It is a harness sanity check, not the official M2 comparator.
- Exact model IDs/versions, collection timestamps, prompt hashes, and raw-response archive URLs were not supplied. The fixture records those fields as unavailable rather than inventing them.
- Consequently this report is diagnostic and does not satisfy the official M2 evidence bundle requirements. It cannot change official M2 from `NOT_RUN`.
- The custom task set is distinct from official M2-001..004. In particular, the official M2-001 rubric currently checks only `result >= a` and `result >= b`, which does not fully specify maximum; this custom experiment correctly requires the result to equal one of the inputs as well.

Raw answer text is preserved in `responses.json`.
