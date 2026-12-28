"""The aggregate benchmark must report the active M2 v2 evidence gate."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bench.sheraBench import score_v2
from src.cli.bench import m2_g4_status, m2_v2_metric


class ActiveM2ProtocolStatusTests(unittest.TestCase):
    def test_absent_m2_evidence_keeps_g4_incomplete(self):
        self.assertEqual(m2_g4_status({"status": "NOT_RUN"}), "INCOMPLETE")

    def test_invalid_m2_evidence_fails_g4_instead_of_being_downgraded_to_incomplete(self):
        self.assertEqual(m2_g4_status({"status": "INVALID_EVIDENCE"}), "FAIL")

    def test_measured_m2_pass_closes_g4(self):
        self.assertEqual(m2_g4_status({"status": "MEASURED", "gate": "PASS"}), "PASS")

    def test_measured_m2_below_baseline_still_completes_g4(self):
        self.assertEqual(m2_g4_status({"status": "MEASURED", "gate": "FAIL"}), "PASS")

    def test_measured_m2_pending_comparator_still_completes_g4(self):
        self.assertEqual(m2_g4_status({"status": "MEASURED", "gate": "PENDING_BASELINE"}), "PASS")

    def test_unknown_m2_state_fails_closed(self):
        self.assertEqual(m2_g4_status({"status": "UNKNOWN_STATE"}), "FAIL")

    def test_legacy_v1_submissions_never_mark_active_m2_as_measured(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "submissions.json").write_text(
                json.dumps({"protocol_version": "sherabench-m2-v1", "submissions": []}),
                encoding="utf-8",
            )
            result = m2_v2_metric(root)
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["protocol"], "sherabench-m2-v2")
        self.assertEqual(result["tasks"], 4)
        self.assertEqual(result["scorer"], "bench/sheraBench/score_v2.py")
        self.assertEqual(result["task_set_sha256"], score_v2.task_set_sha256())
        self.assertEqual(result["required_provider_count"], 5)
        self.assertEqual(
            set(result["required_provider_families"]),
            {"xai", "deepseek", "alibaba", "anthropic", "google"},
        )

    def test_invalid_v2_bundle_is_reported_as_invalid_not_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "evaluation_bundle_v2.json").write_text(
                json.dumps({"protocol_version": "sherabench-m2-v1"}),
                encoding="utf-8",
            )
            result = m2_v2_metric(root)
        self.assertEqual(result["status"], "INVALID_EVIDENCE")
        self.assertEqual(result["protocol"], "sherabench-m2-v2")
        self.assertIn("protocol_version", result["reason"])

    def test_current_owner_twenty_response_set_is_measured_without_a_comparator(self):
        repository_root = Path(__file__).resolve().parents[1]
        intake_source = repository_root / "bench" / "sheraBench" / "owner_grammar_informed_intake_v1.json"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            intake_path = root / "bench" / "sheraBench" / "owner_grammar_informed_intake_v1.json"
            intake_path.parent.mkdir(parents=True)
            intake_path.write_text(intake_source.read_text(encoding="utf-8"), encoding="utf-8")
            result = m2_v2_metric(root)
        self.assertEqual(result["status"], "MEASURED")
        self.assertEqual(result["aggregate_correct"], 9)
        self.assertEqual(result["aggregate_total"], 20)
        self.assertEqual(result["rate"], 0.45)
        self.assertEqual(result["parse_pass"], 20)
        self.assertEqual(result["typecheck_pass"], 20)
        self.assertEqual(result["required_contracts_pass"], 9)
        self.assertEqual(result["dsa_proven"], 19)
        self.assertEqual(result["comparison_status"], "PENDING_BASELINE")
        self.assertEqual(m2_g4_status(result), "PASS")

    def test_valid_v2_bundle_uses_v2_scorer(self):
        expected = {"gate": "PASS", "rate": 1.0, "protocol_version": "sherabench-m2-v2"}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "evaluation_bundle_v2.json").write_text("{}", encoding="utf-8")
            with patch("src.cli.bench.score_sherabench_v2.score_bundle", return_value=expected) as scorer:
                result = m2_v2_metric(root)
        scorer.assert_called_once_with({})
        self.assertEqual(result["status"], "MEASURED")
        self.assertEqual(result["gate"], "PASS")
        self.assertEqual(result["protocol"], "sherabench-m2-v2")
        self.assertEqual(result["rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
