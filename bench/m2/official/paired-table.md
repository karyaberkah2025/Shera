# Official M2 paired syntax experiment

Status: MEASURED  
Gate: FAIL  
Task-set SHA-256: 47af4759f472949b1b96862d855a09b0946f824f869491ef07ad48f8b3d1c513

## Repository scorer (official)

Aggregate: **Shera 40/50 (80%)**; **Dafny-like syntax baseline 48/50 (96%)**. Product gate: **FAIL**.

### Per-task paired outcomes

Copied from the official collector JSON emitted in GitHub Actions Runner #265 (run `52286719043`, commit `bb941c7202bf3265260531c13be90a90b78d568a`).

| Task | Shera qualified | Baseline qualified | Models | Both qualified |
|---|---:|---:|---:|---:|
| max2 | 4/5 | 5/5 | 5 | 4/5 |
| min2 | 4/5 | 5/5 | 5 | 4/5 |
| absx | 4/5 | 5/5 | 5 | 4/5 |
| clamp10 | 4/5 | 5/5 | 5 | 4/5 |
| inc8_safe | 4/5 | 4/5 | 5 | 3/5 |
| diskon | 4/5 | 5/5 | 5 | 4/5 |
| fee | 4/5 | 5/5 | 5 | 4/5 |
| signx | 4/5 | 5/5 | 5 | 4/5 |
| pick100 | 4/5 | 5/5 | 5 | 4/5 |
| add8_safe | 4/5 | 4/5 | 5 | 3/5 |

### Provider totals (repository scorer)

| Provider | Shera | Baseline |
|---|---:|---:|
| anthropic | 10/10 | 10/10 |
| google | 10/10 | 10/10 |
| deepseek | 10/10 | 10/10 |
| xai | 0/10 | 10/10 |
| alibaba | 10/10 | 8/10 |
| **Aggregate** | **40/50 (80%)** | **48/50 (96%)** |

Failure details:
- xAI Shera: all ten responses fail parsing at the `~` type annotation in `ask` (parser reports `expected {, got ~ at 4:11`).
- Alibaba baseline: `inc8_safe` and `add8_safe` pass parse/typecheck but are UNKNOWN/unqualified because the isolated Z3 scorer process exits on an Int vs BitVec8 sort mismatch. These are not counted as successes.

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
