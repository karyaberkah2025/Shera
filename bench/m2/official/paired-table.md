# Official M2 paired syntax experiment

Status: MEASURED
Gate: FAIL
Task-set SHA-256: 47af4759f472949b1b96862d855a09b0946f824f869491ef07ad48f8b3d1c513

## Repository scorer (official)

Per-task aggregate breakdown is omitted pending extraction of the exact scorer rows from the Runner artifact. No inferred per-task counts are published.

## Provider totals (repository scorer)

| Provider | Shera | Baseline |
|---|---:|---:|
| anthropic | 10/10 | 10/10 |
| google | 10/10 | 10/10 |
| deepseek | 10/10 | 10/10 |
| xai | 0/10 | 10/10 |
| alibaba | 10/10 | 8/10 |

Failure details:
- xAI Shera: all ten responses fail parsing at the `~` type annotation in `ask` (parser reports `expected {, got ~ at 4:11`).
- Alibaba baseline: `inc8_safe` and `add8_safe` pass parse/typecheck but isolated Z3 scoring terminates on Int vs BitVec8 sort mismatch. These two remain UNKNOWN/unqualified; they are not repaired or counted as successes.

## Independent owner calculation (separate scorer)

| Provider | Shera | Baseline |
|---|---:|---:|
| anthropic | 10/10 | 8/10 |
| xai | 0/10 | 10/10 |
| deepseek | 10/10 | 9/10 |
| google | 10/10 | 8/10 |
| alibaba | 8/10 | 10/10 |
| **Aggregate** | **38/50 (76%)** | **45/50 (90%)** |

Owner calculation provenance: independently reported bounded/ask-skip evaluation from the same raw files; not the repository Z3 scorer. Absolute scores differ, but both methods produce the same direction and verdict: Shera below baseline.

The baseline is a controlled Dafny-like syntax comparator, not a Dafny toolchain. Both arms are scored through the same Shera pipeline. The five-family sample is exploratory and small-N.
