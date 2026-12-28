"""Acceptance tests for the actual owner-submitted grammar-informed response set."""
import json
import tempfile
import unittest
from pathlib import Path

from bench.sheraBench import evaluate_grammar_informed_owner_intake_v1 as evaluator

INTAKE = Path(__file__).resolve().parents[1] / "bench" / "sheraBench" / "owner_grammar_informed_intake_v1.json"


class GrammarInformedOwnerIntakeTests(unittest.TestCase):
    def load_data(self):
        return json.loads(INTAKE.read_text(encoding="utf-8"))

    def test_actual_twenty_sources_are_scored_archived_and_kept_separate_from_official_m2(self):
        data = self.load_data()
        with tempfile.TemporaryDirectory() as directory:
            archive_dir = Path(directory) / "raw"
            report, index = evaluator.build_report(data, archive_dir)

            self.assertEqual(report["grammar_informed"]["summary"]["total"], 20)
            self.assertEqual(report["grammar_informed"]["summary"]["parse_pass"], 20)
            self.assertEqual(report["grammar_informed"]["summary"]["typecheck_pass"], 20)
            self.assertEqual(report["grammar_informed"]["summary"]["contracts_pass"], 9)
            self.assertEqual(report["grammar_informed"]["summary"]["dsa_proven"], 19)
            self.assertEqual(report["grammar_informed"]["summary"]["fully_correct"], 9)
            self.assertEqual(len(index["files"]), 20)
            self.assertEqual(report["m2_measurement"]["status"], "MEASURED")
            self.assertEqual(report["m2_measurement"]["correct"], 9)
            self.assertEqual(report["m2_measurement"]["total"], 20)
            self.assertAlmostEqual(report["m2_measurement"]["rate"], 0.45)
            self.assertEqual(report["comparison"]["status"], "PENDING_BASELINE")
            self.assertFalse(report["comparison"]["historical_zero_shot_dataset_used"])
            self.assertNotIn("zero_shot_baseline", report)
            self.assertFalse(report["provenance"]["complete"])
            self.assertFalse(report["comparison"]["session_level_independence_verified"])
            self.assertEqual(report["provenance"]["missing_fields"]["task_session_id"], 20)
            self.assertEqual(report["provenance"]["missing_fields"]["task_collected_at"], 0)
            self.assertEqual(report["provenance"]["missing_fields"]["submission_collected_at"], 0)
            self.assertTrue(report["provenance"]["all_20_task_timestamps_preserved"])
            self.assertTrue(report["provenance"]["all_5_submission_start_timestamps_preserved"])
            self.assertEqual(index["collection_schedule"], data["collection_schedule"])
            self.assertEqual(len(index["submission_times"]), 5)
            self.assertEqual(sum(bool(item.get("collected_at")) for item in index["files"]), 20)
            self.assertTrue(all(item.get("collected_at_basis") for item in index["files"]))
            self.assertTrue(report["provenance"]["collection_schedule_owner_attested"])
            self.assertFalse(report["provenance"]["collection_schedule_independently_authenticated"])
            self.assertEqual(
                report["provenance"]["missing_fields"]["task_prompt_receipt_independently_observed"], 20
            )
            self.assertFalse(report["provenance"]["prompt_hashes_independently_observed_in_model_session"])
            self.assertTrue((archive_dir / "archive-index.json").is_file())

            for submission in data["submissions"]:
                for answer in submission["answers"]:
                    raw_path = archive_dir / submission["provider"] / f'{answer["id"]}.txt'
                    self.assertEqual(raw_path.read_text(encoding="utf-8"), answer["raw_response"])
                    self.assertEqual(answer["raw_response"], answer["source"])

    def test_archived_deepseek_m2_002_preserves_the_real_dsa_counterexample(self):
        data = self.load_data()
        report, _ = evaluator.build_report(data)
        deepseek = next(
            model for model in report["grammar_informed"]["models"]
            if model["provider"] == "deepseek"
        )
        row = next(result for result in deepseek["results"] if result["id"] == "M2-002")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["required_contracts"], "FAIL")
        self.assertEqual(row["dsa"], "BREACH")
        self.assertEqual(row["dsa_evidence"]["verdict"], "BREACH")
        self.assertEqual(row["missing_asks"], ["a % b == 0"])
        self.assertIsInstance(row["dsa_evidence"]["counter_example"], dict)

    def test_owner_confirmed_five_minute_timestamp_sequence_is_preserved(self):
        data = self.load_data()
        timestamps = [answer["collected_at"] for submission in data["submissions"] for answer in submission["answers"]]
        self.assertEqual(timestamps[0], "2026-12-26T23:00:00+07:00")
        self.assertEqual(timestamps[-1], "2026-12-27T00:35:00+07:00")
        report, _ = evaluator.build_report(data)
        self.assertEqual(report["provenance"]["missing_fields"]["task_collected_at"], 0)

    def test_timestamp_drift_from_owner_confirmed_sequence_is_rejected(self):
        data = self.load_data()
        data["submissions"][0]["answers"][1]["collected_at"] = "2026-12-26T23:06:00+07:00"
        with self.assertRaisesRegex(ValueError, "five-minute sequence"):
            evaluator.validate_intake(data)

    def test_tampered_canonical_prompt_hash_is_rejected(self):
        data = self.load_data()
        data["submissions"][0]["answers"][0]["prompt_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "prompt_sha256"):
            evaluator.validate_intake(data)

    def test_source_must_remain_byte_for_byte_identical_to_raw_response(self):
        data = self.load_data()
        data["submissions"][0]["answers"][0]["source"] += "\n"
        with self.assertRaisesRegex(ValueError, "byte-for-byte"):
            evaluator.validate_intake(data)

    def test_missing_task_is_rejected_instead_of_silently_reducing_denominator(self):
        data = self.load_data()
        data["submissions"][0]["answers"].pop()
        with self.assertRaisesRegex(ValueError, "exactly four"):
            evaluator.validate_intake(data)


if __name__ == "__main__":
    unittest.main()
