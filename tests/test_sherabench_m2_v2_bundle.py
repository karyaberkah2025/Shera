"""Adversarial schema tests for SheraBench M2 v2 evidence bundles.

Fixtures exercise validation mechanics only; they are not empirical model or
baseline evidence and must never be reported as an M2 measurement.
"""
import unittest

from bench.sheraBench import collect_v2
from bench.sheraBench import score as v1_score
from bench.sheraBench import score_v2

DIGEST = score_v2.task_set_sha256()
PACKET = collect_v2.build_packet()
TEMPLATE_DIGEST = PACKET["prompt_template_sha256"]
PROMPT_DIGESTS = {item["task_id"]: item["prompt_sha256"] for item in PACKET["prompts"]}
TASK_IDS = ["M2-001", "M2-002", "M2-003", "M2-004"]
PROVIDERS = ["xai", "deepseek", "alibaba", "anthropic", "google"]


def valid_bundle():
    submissions = []
    for index in range(5):
        submissions.append({
            "submission_id": f"submission-{index}",
            "provider": PROVIDERS[index],
            "model": f"model-{index}",
            "model_version": "1.0",
            "collected_at": "2026-12-26T10:00:00Z",
            "prompt_sha256": TEMPLATE_DIGEST,
            "raw_response_uri": f"https://evidence.example/submission-{index}.json",
            "task_set_sha256": DIGEST,
            "answers": [
                {
                    "id": task_id,
                    "source": "fixture source",
                    "prompt_sha256": PROMPT_DIGESTS[task_id],
                    "session_id": f"session-{index}-{task_id}",
                    "collected_at": "2026-12-26T10:01:00+00:00",
                }
                for task_id in TASK_IDS
            ],
        })
    baseline_results = [{"id": task_id, "correct": index == 0}
                        for index, task_id in enumerate(TASK_IDS)]
    return {
        "protocol_version": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": DIGEST,
        "submissions": submissions,
        "baseline": {
            "system": "baseline-system",
            "version": "1.0",
            "method": "same-task-set measured evaluation",
            "evaluated_by": "independent evaluator",
            "evaluated_at": "2026-12-26T10:00:00+00:00",
            "evidence_uri": "https://evidence.example/baseline.json",
            "protocol_version": score_v2.PROTOCOL_VERSION,
            "task_set_sha256": DIGEST,
            "task_results": baseline_results,
            "correct": 1,
            "total": 4,
        },
    }


class SheraBenchM2V2BundleValidationTests(unittest.TestCase):
    def assert_invalid(self, bundle, message):
        with self.assertRaisesRegex(ValueError, message):
            score_v2.validate_bundle(bundle)

    def test_complete_bundle_schema_is_accepted(self):
        submissions, baseline = score_v2.validate_bundle(valid_bundle())
        self.assertEqual(len(submissions), 5)
        self.assertEqual(baseline["total"], 4)

    def test_exact_five_provider_families_are_required(self):
        bundle = valid_bundle()
        bundle["submissions"][4]["provider"] = "other-provider"
        self.assert_invalid(bundle, "one submission from each provider family")

    def test_submission_digest_must_match_canonical_v2_template(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["prompt_sha256"] = "a" * 64
        self.assert_invalid(bundle, "checked-in v2 prompt template")

    def test_each_task_digest_must_match_its_exact_canonical_prompt(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["answers"][0]["prompt_sha256"] = "a" * 64
        self.assert_invalid(bundle, "does not match canonical rendered prompt")

    def test_exactly_five_independent_model_submissions_are_required(self):
        bundle = valid_bundle()
        bundle["submissions"].pop()
        self.assert_invalid(bundle, "requires exactly 5 independent model submissions")

    def test_each_task_requires_its_rendered_prompt_digest(self):
        bundle = valid_bundle()
        del bundle["submissions"][0]["answers"][0]["prompt_sha256"]
        self.assert_invalid(bundle, "does not match canonical rendered prompt")

    def test_task_session_id_is_required_on_direct_scorer_path(self):
        bundle = valid_bundle()
        del bundle["submissions"][0]["answers"][0]["session_id"]
        self.assert_invalid(bundle, "missing session_id")

    def test_task_session_ids_must_be_distinct_within_submission(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["answers"][1]["session_id"] = bundle["submissions"][0]["answers"][0]["session_id"]
        self.assert_invalid(bundle, "task sessions must be distinct")

    def test_task_timestamp_is_required_on_direct_scorer_path(self):
        bundle = valid_bundle()
        del bundle["submissions"][0]["answers"][0]["collected_at"]
        self.assert_invalid(bundle, "missing collected_at")

    def test_timezone_naive_task_timestamp_is_rejected(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["answers"][0]["collected_at"] = "2026-12-26T10:01:00"
        self.assert_invalid(bundle, "explicit UTC offset")

    def test_empty_source_records_failure_without_dropping_task(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["answers"][0]["source"] = ""
        submissions, _ = score_v2.validate_bundle(bundle)
        result = score_v2.score_submission(submissions[0])
        self.assertEqual(result["total"], len(TASK_IDS))
        self.assertEqual(result["correct"], 0)
        self.assertFalse(result["rows"][0]["correct"])
        self.assertEqual(result["rows"][0]["error"], "missing Shera source")

    def test_v1_protocol_keeps_legacy_partial_answer_bundle_compatibility(self):
        legacy = {
            "protocol_version": v1_score.PROTOCOL_VERSION,
            "task_set_sha256": v1_score.task_set_sha256(),
            "submissions": [{
                "submission_id": f"legacy-{index}",
                "provider": f"legacy-provider-{index}",
                "model": f"legacy-model-{index}",
                "model_version": "1.0",
                "collected_at": "2026-12-26T10:00:00Z",
                "prompt_sha256": "b" * 64,
                "raw_response_uri": f"https://evidence.example/legacy-{index}.json",
                "task_set_sha256": v1_score.task_set_sha256(),
                "answers": [],
            } for index in range(3)],
            "baseline": {
                "system": "legacy baseline", "version": "1.0",
                "method": "legacy compatibility test", "evaluated_by": "test",
                "evaluated_at": "2026-12-26T10:00:00Z",
                "evidence_uri": "https://evidence.example/legacy-baseline.json",
                "protocol_version": v1_score.PROTOCOL_VERSION,
                "task_set_sha256": v1_score.task_set_sha256(),
                "task_results": [
                    {"id": task["id"], "correct": False} for task in v1_score.TASKS
                ],
                "correct": 0, "total": len(v1_score.TASKS),
            },
        }
        submissions, _ = v1_score.validate_bundle(legacy)
        self.assertEqual(len(submissions), 3)

    def test_non_object_root_is_rejected_with_value_error(self):
        self.assert_invalid([], "bundle must be an object")

    def test_duplicate_submission_id_is_rejected(self):
        bundle = valid_bundle()
        bundle["submissions"][1]["submission_id"] = bundle["submissions"][0]["submission_id"]
        self.assert_invalid(bundle, "duplicate submission_id")

    def test_timezone_naive_collection_timestamp_is_rejected(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["collected_at"] = "2026-12-26T10:00:00"
        self.assert_invalid(bundle, "explicit UTC offset")

    def test_incomplete_submission_task_coverage_is_rejected_before_scoring(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["answers"].pop()
        self.assert_invalid(bundle, "cover each task exactly once")

    def test_duplicate_submission_task_answer_is_rejected(self):
        bundle = valid_bundle()
        bundle["submissions"][0]["answers"][-1]["id"] = TASK_IDS[0]
        self.assert_invalid(bundle, "duplicate task answer IDs")

    def test_duplicate_baseline_task_result_is_rejected(self):
        bundle = valid_bundle()
        bundle["baseline"]["task_results"][-1]["id"] = TASK_IDS[0]
        self.assert_invalid(bundle, "cover each task exactly once")

    def test_timezone_naive_baseline_timestamp_is_rejected(self):
        bundle = valid_bundle()
        bundle["baseline"]["evaluated_at"] = "2026-12-26T10:00:00"
        self.assert_invalid(bundle, "explicit UTC offset")

    def test_baseline_aggregate_tampering_is_rejected(self):
        bundle = valid_bundle()
        bundle["baseline"]["correct"] = 4
        self.assert_invalid(bundle, "aggregate counts do not match")


if __name__ == "__main__":
    unittest.main()
