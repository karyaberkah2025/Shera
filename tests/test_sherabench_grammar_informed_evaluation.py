"""Acceptance tests for the paired grammar-informed diagnostic evaluator.

Reference programs are synthetic engineering fixtures only, never model evidence.
"""
import tempfile
import unittest
from pathlib import Path

from bench.sheraBench import (
    collect_grammar_informed_v1,
    evaluate_grammar_informed_v1,
    evaluate_owner_intake_v2,
)


REFERENCE_SOURCES = {
    "M2-001": """realm benchmark.max2
act max2 [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a
        vow result >= b
        vow result == a || result == b
{
    give flow a > b then a else b
}
""",
    "M2-002": """realm benchmark.exact_div
act exact_div [a ~ Int, b ~ Int] give Int
    pact
        ask b != 0
        ask a % b == 0
        vow result * b == a
{
    give a / b
}
""",
    "M2-003": """realm benchmark.increment
act increment [x ~ Int8] give Int8
    pact
        ask x < 127
        vow result > x
{
    give x + 1
}
""",
    "M2-004": """realm benchmark.clamp
act clamp [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0
        vow result <= 10
        vow x <= 10 implies result == x
        vow x > 10 implies result == 10
{
    give flow x > 10 then 10 else x
}
""",
}


def valid_manifest():
    packet = collect_grammar_informed_v1.build_packet()
    baseline = evaluate_owner_intake_v2.load_intake()
    baseline_models = {item["provider"]: item for item in baseline["submissions"]}
    submissions = []
    for provider in ("xai", "deepseek", "alibaba", "anthropic", "google"):
        old = baseline_models[provider]
        answers = []
        for prompt in packet["prompts"]:
            task_id = prompt["task_id"]
            source = REFERENCE_SOURCES[task_id]
            answers.append({
                "id": task_id,
                "prompt_sha256": prompt["prompt_sha256"],
                "session_id": f"grammar-{provider}-{task_id}",
                "collected_at": "2026-12-27T13:32:00+07:00",
                "raw_response": source,
                "source": source,
            })
        submissions.append({
            "submission_id": f"grammar-{provider}",
            "provider": provider,
            "model": old["model"],
            "model_version": old["model_version"],
            "collected_at": "2026-12-27T13:32:00+07:00",
            "answers": answers,
        })
    return {
        "protocol_version": packet["protocol_version"],
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "grammar_reference_sha256": packet["grammar_reference_sha256"],
        "submissions": submissions,
    }


class GrammarInformedEvaluationTests(unittest.TestCase):
    def test_twenty_responses_score_and_compare_without_mixing_denominators(self):
        manifest = valid_manifest()
        with tempfile.TemporaryDirectory() as directory:
            report, index = evaluate_grammar_informed_v1.build_report(
                manifest, Path(directory) / "raw"
            )
            self.assertEqual(len(index["files"]), 20)
            self.assertEqual(report["zero_shot_baseline"]["summary"]["total"], 20)
            self.assertEqual(report["zero_shot_baseline"]["summary"]["correct"], 0)
            grammar = report["grammar_informed"]["summary"]
            self.assertEqual(grammar["total"], 20)
            self.assertEqual(grammar["parse_pass"], 20)
            self.assertEqual(grammar["typecheck_pass"], 20)
            self.assertEqual(grammar["contracts_pass"], 20)
            self.assertEqual(grammar["dsa_proven"], 20)
            self.assertEqual(grammar["fully_correct"], 20)
            self.assertTrue(report["comparison"]["paired_by_same_owner_reported_model_version"])
            self.assertEqual(
                report["comparison"]["stage_count_delta_grammar_minus_zero_shot"]["fully_correct"],
                20,
            )
            self.assertEqual(report["official_m2"]["status"], "NOT_RUN")
            self.assertTrue((Path(directory) / "raw" / "archive-index.json").is_file())

    def test_wrong_rendered_prompt_digest_is_rejected(self):
        manifest = valid_manifest()
        manifest["submissions"][0]["answers"][0]["prompt_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "prompt_sha256"):
            evaluate_grammar_informed_v1.validate_manifest(manifest)

    def test_different_model_version_is_scored_but_not_called_paired(self):
        manifest = valid_manifest()
        manifest["submissions"][2]["model_version"] = "different-version"
        report, _ = evaluate_grammar_informed_v1.build_report(manifest)
        self.assertFalse(report["comparison"]["paired_by_same_owner_reported_model_version"])
        self.assertIsNone(report["comparison"]["stage_count_delta_grammar_minus_zero_shot"])


if __name__ == "__main__":
    unittest.main()
