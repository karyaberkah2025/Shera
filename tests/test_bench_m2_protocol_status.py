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

    def test_official_m2_requires_ten_task_body_locked_pact_only_protocol(self):
        with tempfile.TemporaryDirectory() as directory:
            result = m2_v2_metric(Path(directory))
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["required_tasks"], 10)
        self.assertIn("body-locked", result["protocol"])
        self.assertIn("pact-only", result["protocol"])
        self.assertIn("four-task full-act", result["reason"])

    def test_legacy_four_task_full_act_bundle_is_rejected_for_official_m2(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "evaluation_bundle_v2.json").write_text(
                json.dumps({"protocol_version": "sherabench-m2-v2"}),
                encoding="utf-8",
            )
            result = m2_v2_metric(root)
        self.assertEqual(result["status"], "INVALID_EVIDENCE")
        self.assertEqual(result["required_tasks"], 10)
        self.assertIn("superseded four-task full-act protocol", result["reason"])

    def test_twenty_full_act_responses_remain_diagnostic_not_official_m2(self):
        repository_root = Path(__file__).resolve().parents[1]
        intake_source = repository_root / "bench" / "sheraBench" / "owner_grammar_informed_intake_v1.json"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            intake_path = root / "bench" / "sheraBench" / "owner_grammar_informed_intake_v1.json"
            intake_path.parent.mkdir(parents=True)
            intake_path.write_text(intake_source.read_text(encoding="utf-8"), encoding="utf-8")
            result = m2_v2_metric(root)
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["required_tasks"], 10)
        self.assertIn("20-response full-act collection", result["reason"])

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
