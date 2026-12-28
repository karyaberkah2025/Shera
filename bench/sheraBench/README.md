# SheraBench M2 — independent evidence protocol

> **Active protocol: `sherabench-m2-v2`.** The formal evidence bundle requires exactly 20 task responses: four canonical v2 prompts from each of five provider families (xAI/Grok, DeepSeek, Alibaba/Qwen, Anthropic/Claude, Google/Gemini). The owner-submitted 20 sources archived by PR #20 are retained separately as the zero-shot prompt-condition diagnostic; they are not yet an authenticated official v2 evidence bundle because per-task provenance and a measured comparator are missing.
>
> The superseded `custom_m2/responses.json` fixture and its evaluator/tests have been removed. The v1 task set and scorer remain for historical protocol compatibility only. Do not mix old custom-M2 data, the zero-shot diagnostic and a future grammar-informed collection into one denominator.

Historical compatibility: `sherabench-m2-v1`; active measurement target: `sherabench-m2-v2`.

## What M2 measures

M2 measures whether independently prompted language-model systems can produce Shera source that:

1. parses under the pinned Shera task/spec version;
2. passes the type checker;
3. contains the task's required preconditions and postconditions; and
4. receives the required `PROVEN` result from the pinned DSA tier.

The checked-in task set currently contains four tasks. The scorer computes exact task-level correctness; it does not infer success from prose, model self-reports, or syntactic similarity alone.

## Collection requirements

Do not create or commit synthetic model answers as benchmark evidence. Collect each submission independently, without showing other model outputs or the expected source solution. Preserve:

- provider, model identifier, and exact model version;
- collection timestamp and the exact prompt-template SHA-256;
- the complete raw response archive at an HTTP(S) evidence URI;
- the generated Shera source for every task;
- the exact task-set SHA-256 returned by `task_set_sha256()`.

For active M2 v2, exactly five distinct provider/model/version identities are required: one submission from each of xAI, DeepSeek, Alibaba, Anthropic, and Google. Repeated runs of the same model/version do not count as independent systems. Record failures and malformed outputs; do not omit them from the denominator. The minimum-three rule belongs only to historical v1 compatibility.

## Comparator / Dafny-like baseline

The baseline must be executed or independently evaluated against the exact same four tasks and correctness rubric. Record system and version, method, evaluator, evaluation timestamp, correct count, total count, and an accessible evidence URI. The baseline record must carry the same protocol version and task-set digest as the model submissions.

A hand-entered percentage without task-level measurement and evidence is rejected. Prompt digests must be valid SHA-256 hex and collection timestamps must be ISO-8601. A baseline from a different task set, prompt, or rubric is not comparable and is rejected.

## Historical v1 bundle schema (compatibility only)

The following schema and the `score.py` CLI belong to historical `sherabench-m2-v1`; they are not the active v2 submission format. Do not use this legacy bundle to score the active v2 task set. Place v1 evidence at `bench/sheraBench/submissions.json` only for explicit v1 reproduction. The top-level object has:

- `protocol_version`: `sherabench-m2-v1` (historical only)
- `task_set_sha256`: exact digest of the historical v1 task set
- `submissions`: at least three records; each record contains `submission_id`, `provider`, `model`, `model_version`, `collected_at`, `prompt_sha256`, `raw_response_uri`, `task_set_sha256`, and `answers`
- `baseline`: `system`, `version`, `method`, `evaluated_by`, `evaluated_at`, task-level `task_results` (one boolean result per task), consistent `correct`/`total` aggregates, `evidence_uri`, `protocol_version`, and `task_set_sha256`

Each answer is `{"id":"M2-001","source":"<complete Shera source>"}`. IDs must match the task set exactly: missing, duplicate, and extra answers are invalid. For a refusal, malformed response, or response with no extractable Shera source, record `"source": ""`; the scorer marks that task incorrect while retaining it in the denominator. Never omit a failed task.

## Reproduction

```bash
python bench/sheraBench/score.py bench/sheraBench/submissions.json
shera bench
```

The scorer validates declared provenance metadata and compares aggregate model correctness against the measured baseline. Evidence URLs and collector declarations still require human review; the bundle format does not cryptographically authenticate the provider or archive. M2 passes only when the aggregate model rate is strictly greater than the baseline rate. The benchmark result is still bounded by the four-task corpus and does not establish general LLM superiority.

## Current evidence status

The latest owner-submitted 20-source set is archived as a technical diagnostic, but it lacks required task-level collection provenance and a same-task-set independent baseline. It is not an official evidence bundle. Therefore official M2 remains `NOT_RUN`, G4 remains `INCOMPLETE`, and release readiness remains blocked.

## Reproducible M2 v2 collection packet

Generate the model-neutral prompt packet from the checked-in task set and exact prompt template:

```bash
python -m bench.sheraBench.collect_v2 --output m2-v2-collection-packet.json
```

The packet records the v2 task-set digest, SHA-256 of the exact prompt-template bytes, and a separate `prompt_sha256` for each fully rendered prompt. In a v2 evidence bundle, keep the template digest in the submission-level `prompt_sha256` field and put each rendered prompt digest in that task's answer-level `prompt_sha256` field. Each per-task digest is computed from the exact UTF-8 prompt bytes to submit to the provider; use it only if those bytes are sent unchanged. Submit each task prompt in a separate fresh session to each participating provider, using identical prompt text. Do not show one model another model's answer. Preserve complete raw responses (including refusals, malformed output, and failures), provider/model/version, timezone-aware collection timestamp, and a stable raw-response archive URI. If no usable Shera source can be extracted from a response, record an answer with an empty `source` string so the failed task remains in the denominator.

The packet is only a prompt-generation artifact. It contains no model submissions or baseline and cannot make M2 measured or PASS. The v2 validator requires exactly five submissions, one from each provider family: xAI/Grok, DeepSeek, Alibaba/Qwen, Anthropic/Claude, and Google/Gemini. Each submission must cover all four tasks (20 task responses total), with distinct provider/model/version identities. It checks every answer-level digest against the canonical rendered prompt for that task, not merely against a valid-looking SHA-256 string. If a prompt is modified or wrapped by a provider-specific harness, that run no longer matches the canonical v2 protocol and must not be submitted as a canonical M2 v2 bundle; archive it separately or define and version a new protocol. The submission-level digest must match the checked-in template bytes.

### v2 task semantics

- `M2-001` characterizes maximum with both lower bounds and equality to one input.
- `M2-002` requires a nonzero divisor, exact divisibility, and the multiplication identity.
- `M2-003` rejects the signed Int8 maximum and proves strict increase.
- `M2-004` is an exact saturating clamp: for `0 <= x <= 10`, result must equal `x`; for `x > 10`, result must equal `10`. Merely returning any value in `0..10` is insufficient. The scorer requires both conditional postconditions in addition to the range bounds.

## Importing authentic M2 v2 responses

After collecting the four canonical prompts in separate fresh sessions for each of the five provider families, prepare an input JSON manifest. It must contain:

- `protocol_version`, `task_set_sha256`, and `prompt_template_sha256` copied from the generated collection packet;
- exactly five `submissions`, one each for `xai`, `deepseek`, `alibaba`, `anthropic`, and `google`;
- for each submission: `submission_id`, exact `model`, `model_version`, timezone-aware submission-level `collected_at`, and (once externally archived) a stable `raw_response_uri`;
- exactly four `answers` per submission. Each answer has `id`, canonical rendered `prompt_sha256`, a distinct `session_id`, timezone-aware task-level `collected_at`, the complete unmodified `raw_response`, and `source` containing the extracted Shera program.

Each task-level `session_id` must be unique within its provider submission. The task-level timestamp records when that individual fresh-session response was collected; the submission-level timestamp remains the provider collection envelope timestamp. The importer copies both task-level provenance fields into the evidence record and raw archive index. These declarations improve auditability but do not cryptographically authenticate the provider or prove session isolation. Use an empty `source` for refusal, malformed output, or no extractable program; never omit the task.

The importer preserves each raw response as a UTF-8 file under a provider/task directory and writes an `archive-index.json` containing byte counts and SHA-256 digests. It also emits the scoring record:

```bash
python -m bench.sheraBench.import_v2 collected-manifest.json \
  --output m2-v2-evidence-record.json \
  --archive-dir m2-v2-raw-responses
```

The importer does not call model providers, infer model versions, authenticate provider identity, upload archives, or fabricate evidence URLs. You may stage the local collection before uploading: omit `raw_response_uri` initially, then upload the generated raw-response directory to a durable evidence location and add its real URL to each submission before baseline scoring. The tool currently validates URI syntax, not remote availability or ownership.

A real baseline is optional at collection time. Without one, the output is marked `COLLECTED_PENDING_BASELINE`; it is not a scored M2 bundle. Once the independently measured baseline for the exact same four tasks and rubric is available, add its complete task-level record under `baseline`, rerun the importer, then score:

```bash
python -m bench.sheraBench.score_v2 m2-v2-evidence-record.json
```

Tests use fixtures only to exercise importer behavior. Fixture records are not benchmark evidence and must never be submitted as actual M2 results.


## Measuring an independent M2 v2 comparator baseline

The baseline evaluator applies the same checked-in M2 v2 scorer used for model submissions. It does not call a provider and does not establish independence: collect the comparator's four responses in separate fresh sessions, preserve each complete raw response, and archive the exact manifest before evaluation.

The manifest schema is:

```json
{
  "protocol_version": "sherabench-m2-v2",
  "task_set_sha256": "<exact digest from collect_v2>",
  "system": "<comparator system>",
  "version": "<exact model or tool version>",
  "method": "<collection and evaluation method>",
  "evaluated_by": "<evaluator>",
  "evaluated_at": "<ISO-8601 timestamp with UTC offset>",
  "evidence_uri": "https://<durable-archive>/baseline-manifest.json",
  "answers": [
    {"id": "M2-001", "raw_response": "<complete response>", "source": "<extracted Shera source>"},
    {"id": "M2-002", "raw_response": "<complete response>", "source": "<extracted Shera source>"},
    {"id": "M2-003", "raw_response": "<complete response>", "source": "<extracted Shera source>"},
    {"id": "M2-004", "raw_response": "<complete response>", "source": "<extracted Shera source>"}
  ]
}
```

Run:

```bash
python -m bench.sheraBench.baseline_v2 comparator-manifest.json --output m2-v2-baseline-record.json
```

The command reports a task-level result for all four tasks and emits the exact baseline record expected by the v2 evidence bundle. Empty source is retained as an incorrect task. The evaluator checks the canonical task-set digest and applies parse, type-check, required-contract, and DSA PROVEN checks. It does not authenticate the comparator, timestamp, evaluator, or archive URI; those remain provenance claims that must be audited. Unit-test fixtures are not empirical baseline evidence.


## Latest owner-submitted 20-source intake

The owner's latest five-model × four-task source set is preserved in
`owner_intake_m2_v2.json`. The exact source strings are evaluated by
`python -m bench.sheraBench.evaluate_owner_intake_v2` using the checked-in v2
parser, type checker, required-contract rubric, and Tier-2 DSA verifier. No
syntax is repaired before scoring. GitHub Actions stores the complete
task-by-task report as the `shera-owner-m2-v2-source-evaluation` artifact.

This intake is deliberately separate from the canonical `import_v2` evidence
bundle. The supplied message does not contain per-task fresh-session IDs,
original collection timestamps, rendered-prompt hashes, or an external raw
archive URI. Those fields remain null; the intake date is not represented as a
collection timestamp. The model/version labels are owner-reported. Therefore
the resulting 20-source score is a real technical diagnostic, not an
authenticated independent M2 measurement, and it does not change official M2
from `NOT_RUN` or G4 from `INCOMPLETE`. An independent same-task-set baseline
is also still required.


## Zero-shot baseline and grammar-informed evaluation

The 20 owner-submitted responses are retained as the frozen zero-shot diagnostic baseline. The exact sources remain unchanged. All 20 stopped at lexical parsing because the zero-shot prompt required Shera syntax without supplying the mandatory `realm` declaration or the actual act/parameter/return syntax. In particular, the responses used colon annotations that the Shera lexer does not accept. This result measures the zero-shot prompt's syntax discoverability; it does not measure contract completeness or DSA reasoning because those stages were never reached.

A separate grammar-informed prompt condition is generated by:

```bash
python -m bench.sheraBench.collect_grammar_informed_v1 --output m2-grammar-informed-v1-prompt-packet.json
```

It uses the identical `tasks-v2.json` task-set digest and the same `score_v2` parser/checker/contract/DSA pipeline, but a distinct protocol and prompt-template digest. Collect four tasks in fresh sessions for each of the same five provider families, preserve raw responses and per-task session/time/prompt-hash metadata, and do not show the zero-shot outputs to the models. Do not mix the two prompt conditions, replace the original 0/20 result, or import grammar-informed responses with the canonical `import_v2` v2 importer. This experiment is diagnostic and does not by itself change official M2/G4 status.

The reference solutions in the grammar-informed acceptance tests are engineering fixtures only. They prove the pinned toolchain can parse, type-check, and prove all four task contracts; they are not model submissions or empirical benchmark evidence.


## Grammar-informed response import and paired scoring

After the grammar-informed prompts have been answered independently by the same five model/version identities, prepare a JSON manifest with the packet metadata and five submissions. The required top-level fields are:

- `protocol_version`, `task_set_sha256`, `prompt_template_sha256`, and `grammar_reference_sha256`, copied exactly from the generated prompt packet.
- `submissions`: exactly five records, one per provider family. Each record contains `submission_id`, `provider`, `model`, `model_version`, a timezone-aware submission `collected_at`, and four task `answers`.
- Each answer contains `id`, exact rendered `prompt_sha256`, distinct `session_id`, timezone-aware task `collected_at`, full `raw_response`, and `source` containing the extracted Shera code verbatim (or an empty string for a failed/no-code answer).

Run the paired evaluator:

```bash
python -m bench.sheraBench.evaluate_grammar_informed_v1 grammar-informed-manifest.json \
  --output m2-grammar-informed-v1-evaluation.json \
  --archive-dir m2-grammar-informed-v1.raw
```

The evaluator checks the five providers, all 20 task IDs, exact task/template/reference and rendered-prompt hashes, fresh-session IDs, timezone-aware timestamps, source-to-raw-response grounding, and the same owner-reported model/version labels as the frozen zero-shot diagnostic. It scores all responses through `score_v2`, stores every raw response with SHA-256 in an archive index, and reports parser, type-checker, contract, DSA-`PROVEN`, and fully-correct counts separately for each condition. If any model/version differs, it still scores the grammar-informed condition but suppresses the paired delta instead of claiming a controlled prompt comparison.

The test fixtures use reference solutions solely to test the evaluator mechanics; they are not empirical model results. This diagnostic remains separate from official M2/G4 and does not replace the independent baseline requirement.


## Release dashboard protocol

The repository-level `shera bench` report reads only the root-level
`evaluation_bundle_v2.json` for the active M2 gate and delegates scoring to
`score_v2.py`. A legacy `bench/sheraBench/submissions.json` v1 bundle is
retained for explicit historical reproduction only; it cannot make active M2
measured or satisfy G4. With no v2 bundle, the dashboard reports protocol
`sherabench-m2-v2`, the five required provider families, and `NOT_RUN`.


## 2026-12-28 — Owner-submitted grammar-informed responses

The owner supplied 20 code-only grammar-informed responses (Grok 4.5, DeepSeek V4,
Qwen 4, Claude Sonnet 5.4, Gemini 4 Hydrogen Free), four tasks per provider.
They are stored verbatim in owner_grammar_informed_intake_v1.json; the source
strings are not normalized, rewritten, or repaired.

Run the source-level diagnostic and raw archive writer:

\`\`\`bash
python -m bench.sheraBench.evaluate_grammar_informed_owner_intake_v1 \\
  --output m2-grammar-informed-v1-owner-evaluation.json \\
  --archive-dir m2-grammar-informed-v1-owner.raw
\`\`\`

This path scores the 20 received source strings through the real score_v2
parser, type checker, required-contract rubric and Tier-2 DSA engine. It also
writes 20 raw .txt files and an SHA-256 archive index. The canonical per-task
prompt digests are checked against the generated prompt packet.

The owner message did not contain original model session IDs, per-task
collection timestamps, model-session exports, independently observed prompt
receipts, or durable external raw-response URIs. Those fields remain null.
Prompt hashes assigned from the checked-in packet do not prove which bytes were
actually sent; all 20 task-level prompt receipts remain unverified; they are distinct from the collection timestamps and must not be described as timestamps the owner failed to supply. The date received by the repository is not
substituted for the collection date. The resulting report is explicitly
DIAGNOSTIC_SCORED_PROVENANCE_INCOMPLETE; stage-count deltas against the frozen
zero-shot set are descriptive only because fresh-session independence cannot
be verified. Official M2 remains NOT_RUN, and this intake must not be imported
as an official M2 v2 evidence bundle. Synthetic reference programs remain
separate engineering fixtures and are not included in the 20-model denominator.


### DeepSeek V4 — M2-002 failure analysis

The archived DeepSeek source parses and type-checks, but its precondition is
incomplete: it declares \`ask b != 0\` and puts \`a % b == 0\` in a \`vow\`.
That vow must hold for every non-zero divisor. Runner #126's DSA report gives
the exact counterexample (a = -1, b = -2, result = 0): division truncates toward
zero, while the remainder is -1, so the divisibility vow is false.
The required task semantics instead restrict the admitted inputs with
\`ask a % b == 0\`; only then is \`give a / b\` required to satisfy
\`vow result * b == a\`.

The original DeepSeek response remains immutable in the raw archive and remains
a failed model result. Tests separately verify that the original source is
BREACH with a solver counterexample, while the corrected contract direction is
PROVEN. The corrected variant is an engineering control, not a replacement
model submission and not an addition to the model-response denominator.
The scorer now carries the DSA obligation, explanation, solver and
counterexample into each row of the JSON report for auditability.
