# SheraBench M2 v2 — Iterative Repair Loop

**Protocol ID:** `shera-m2-iterative-repair-v2.0`  
**Status:** PRE-REGISTERED — NO MODEL DATA COLLECTED  
**Parent experiment:** M2 v1 remains `MEASURED / FAIL`; this protocol is a separate hypothesis and dataset.

## 1. Hypothesis

> Deterministic Shera diagnostics improve the rate at which AI-generated contracts become qualified compared with the baseline after at most two retries.

The unit of analysis is one provider × arm × task. Five provider families are fixed: Anthropic (Claude), Google (Gemini), DeepSeek, xAI (Grok), and Alibaba (Qwen). Both arms receive the same fixed task body and semantically identical Natural Language Intent. Only the contract notation and corresponding syntax rules differ.

## 2. Fixed task set and Natural Language Intent

The ten task IDs, parameter types, return types, bodies, and domains are inherited without modification from `bench/sheraBench/tasks.json`. The task-pack digest and body hashes are checked by the scorer at runtime. No task body or domain may be edited for v2.

| Task | Fixed body (from canonical task pack) | Natural Language Intent — applies identically to both arms |
|---|---|---|
| `max2` | `give flow a > b then a else b` | The returned value must be the maximum of a and b, and must equal one of the two inputs. |
| `min2` | `give flow a < b then a else b` | The returned value must be the minimum of a and b, and must equal one of the two inputs. |
| `absx` | `give flow x < 0 then -x else x` | The returned value must be the absolute value of x and must be non-negative. |
| `clamp10` | `give flow x < 0 then 0 else flow x > 10 then 10 else x` | The returned value must be within [0, 10], equal 0 below 0, equal 10 above 10, and equal x inside the interval. |
| `inc8_safe` | `give x + 1` | Accept exactly Int8 inputs x < 127. For every accepted input, the returned Int8 value must be strictly greater than x. The pact must reject x = 127; wrapping to -128 is not safe increment. |
| `diskon` | `give flow x > 1000 then x - 100 else x` | Accept non-negative x. Return x when x <= 1000; otherwise return x - 100. The result must remain between zero and x. |
| `fee` | `give flow x >= 500 then 0 else 25` | Accept non-negative x. Return 0 when x >= 500 and 25 when x < 500. |
| `signx` | `give flow x > 0 then 1 else flow x < 0 then -1 else 0` | Return 1 for positive x, -1 for negative x, and 0 for zero. |
| `pick100` | `give flow x >= 100 then x else 100` | Return the greater of x and 100. |
| `add8_safe` | `give x + 27` | For every accepted Int8 input, compute the mathematical sum x + 27 without Int8 overflow; the returned Int8 value must equal that mathematical sum. The pact must exclude any input for which the mathematical sum is outside [-128, 127]. Merely bounding x without proving the operation's result is safe is insufficient. |

## 3. Syntax rules

### Shera arm
- Contract block starts with `pact`; use `ask` for preconditions and `vow` for postconditions.
- Use `result` for the returned value.
- **Forbidden:** `~` type annotations anywhere inside a pact.
- Use Shera operators `&&`, `||`, `implies`, comparisons, and arithmetic supported by the language.
- Do not rewrite or modify the supplied body.

### Baseline arm
- Use Dafny-like `requires` and `ensures` clauses and `r` as the result identifier.
- **Forbidden:** type annotations in `requires` or `ensures`.
- Do not rewrite or modify the supplied body.
- The baseline is a notation comparator, not a Dafny compiler/verifier comparison.

## 4. Qualification pipeline

Each attempt is evaluated in this order:
1. Parse and type-check using the checked-in Shera front end after arm-specific, syntax-only normalization.
2. DSA verification at tier 2 using ask-skip semantics: inputs for which asks are false are outside the contract's admitted domain.
3. Bounded mutation score must be >= 0.8, with zero untestable mutants.
4. Deterministic task-specific Intent Check over parsed AST and finite Int8 semantics where applicable. No regex, substring, token-presence, or source-text matching is permitted for intent.

A task attempt is qualified only if every stage passes. An attempt that does not qualify is eligible for diagnostic repair.

### Int8 intent rules

- `inc8_safe`: over every signed Int8 value, asks must admit every x in [-128, 126] and reject x = 127. For each admitted x, the pact must entail `result > x` for every Int8 result satisfying the vows, and the actual fixed body result must satisfy the pact.
- `add8_safe`: over every signed Int8 value admitted by asks, evaluate the fixed addition in unbounded mathematical integers before wrapping. Every admitted x must yield a mathematical sum in [-128, 127]. The pact must entail that result equals the mathematical sum, and the actual body result must satisfy the pact. The canonical task's intended input interval [-100, 100] must remain admitted in full; no vacuous or over-restrictive precondition can qualify.

## 5. Iterative repair and diagnostic symmetry

There are exactly three possible attempts per provider × arm × task:
- Attempt 1: initial answer.
- Attempt 2: first repair, only if Attempt 1 is unqualified.
- Attempt 3: second and final repair, only if Attempt 2 is unqualified.

No fourth attempt is allowed. The same retry limit, task intent, body, and stage criteria apply to both arms.

Diagnostics use a common structured envelope:
- `task_id`
- `attempt_number`
- `failed_stage` (PARSE, TYPECHECK, DSA, MUTATION, or INTENT)
- `diagnostic_code`
- `semantic_observation` (human-readable logical fact or counterexample)
- `repair_request` (ask the model to repair only the contract, not the body)

Each arm receives the same semantic observation and repair request. Syntax diagnostics may be rendered in that arm's notation, but must preserve the same logical content, counterexample values, and severity. A native Shera counterexample must be translated into equivalent baseline-language prose; baseline receives no less information. Diagnostics must not reveal a solution contract or hidden golden pact.

## 6. Raw evidence and provenance

Fresh collection starts only after TO-DO 1–3 pass CI. The previous exploratory Grok response is excluded. Raw model output is stored verbatim, without normalization or manual editing, at:

`bench/m2/v2/raw/<provider>/<arm>/attempt_1.txt`  
`bench/m2/v2/raw/<provider>/<arm>/attempt_2.txt`  
`bench/m2/v2/raw/<provider>/<arm>/attempt_3.txt`

Only attempts actually requested are stored. Each file must retain the complete raw response and be SHA-256 hashed. Scoring/normalization happens in derived artifacts and never rewrites raw files. Missing attempt files are not silently synthesized.

## 7. Aggregation and decision gate

The final result for each provider × arm × task is the qualification state of its last permitted attempt (or the last attempt actually run if an earlier attempt qualifies). The denominator is 50 tasks per arm (five providers × ten tasks). Report each provider's final qualified count/rate, aggregate counts/rates, number of attempts, repair success rate, and paired provider-task outcomes.

- `PASS` only if aggregate Final Qualified Rate for Shera is strictly greater than Baseline.
- `FAIL` if Shera is equal to or below Baseline.
- Missing or malformed required Attempt 1 evidence is `INVALID_EVIDENCE`; do not impute success or silently shrink the denominator.
- A measured product-gate FAIL is a valid experimental result and does not itself mean CI tooling failed.

## 8. Separation from M2 v1

M2 v1 raw responses, scores, reports, prompts, and verdict are immutable inputs to the historical record only. They are not v2 data, retries, or baselines. M2 v1 remains `MEASURED / FAIL`. V2 has a new protocol ID, prompt digests, raw archive, scorer, evaluation, and verdict.
