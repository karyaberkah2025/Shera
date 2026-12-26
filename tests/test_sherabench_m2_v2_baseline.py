"""Tests for the authentic M2 v2 comparator baseline evaluator.

Fixtures test the evaluator mechanics only; they are not baseline evidence.
"""
import unittest

from bench.sheraBench import baseline_v2, score_v2


def valid_manifest():
    return {
        "protocol_version": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": score_v2.task_set_sha256(),
        "system": "Comparator-X",
        "version": "1.2.3",
        "method": "independent fresh-session collection using canonical prompts",
        "evaluated_by": "benchmark operator",
        "evaluated_at": "2026-12-27T00:00:00+07:00",
        "evidence_uri": "https://evidence.example/comparator-x.json",
        "answers": [
            {"id": task["id"], "raw_response": "", "source": ""}
            for task in score_v2.TASKS
        ],
    }


class BaselineV2Tests(unittest.TestCase):
    def test_measures_all_four_tasks_and_preserves_provenance(self):
        result = baseline_v2.build_baseline(valid_manifest())
        self.assertEqual(result["correct"], 0)
        self.assertEqual(result["total"], 4)
        self.assertEqual(len(result["task_results"]), 4)
        self.assertEqual(result["system"], "Comparator-X")
        self.assertEqual(result["task_set_sha256"], score_v2.task_set_sha256())
        self.assertTrue(all(item["correct"] is False for item in result["task_results"]))

    def test_missing_task_is_rejected(self):
        manifest = valid_manifest()
        manifest["answers"].pop()
        with self.assertRaisesRegex(ValueError, "exactly once"):
            baseline_v2.build_baseline(manifest)

    def test_duplicate_task_is_rejected(self):
        manifest = valid_manifest()
        manifest["answers"][-1]["id"] = manifest["answers"][0]["id"]
        with self.assertRaisesRegex(ValueError, "exactly once"):
            baseline_v2.build_baseline(manifest)

    def test_wrong_task_set_digest_is_rejected(self):
        manifest = valid_manifest()
        manifest["task_set_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "does not match"):
            baseline_v2.build_baseline(manifest)

    def test_timezone_naive_timestamp_is_rejected(self):
        manifest = valid_manifest()
        manifest["evaluated_at"] = "2026-12-27T00:00:00"
        with self.assertRaisesRegex(ValueError, "explicit UTC offset"):
            baseline_v2.build_baseline(manifest)

    def test_non_http_evidence_uri_is_rejected(self):
        manifest = valid_manifest()
        manifest["evidence_uri"] = "file:///tmp/baseline.json"
        with self.assertRaisesRegex(ValueError, "http"):
            baseline_v2.build_baseline(manifest)

    def test_missing_raw_response_is_rejected(self):
        manifest = valid_manifest()
        del manifest["answers"][0]["raw_response"]
        with self.assertRaisesRegex(ValueError, "raw_response and source"):
            baseline_v2.build_baseline(manifest)

    def test_source_not_grounded_in_raw_response_is_rejected(self):
        manifest = valid_manifest()
        manifest["answers"][0]["raw_response"] = "model returned no source"
        manifest["answers"][0]["source"] = "act fabricated() -> Int { return 0 }"
        with self.assertRaisesRegex(ValueError, "source is not present verbatim"):
            baseline_v2.build_baseline(manifest)


if __name__ == "__main__":
    unittest.main()
