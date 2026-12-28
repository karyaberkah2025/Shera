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

    def test_superseded_twenty_response_intake_is_removed_and_qwen_pack_is_canonical(self):
        repository_root = Path(__file__).resolve().parents[1]
        old_intake = repository_root / "bench" / "sheraBench" / "owner_grammar_informed_intake_v1.json"
        self.assertFalse(old_intake.exists(), "superseded 20-response raw intake must be removed")
        qwen_pack = json.loads((repository_root / "bench" / "sheraBench" / "tasks.json").read_text(encoding="utf-8"))
        self.assertEqual(
            [task["id"] for task in qwen_pack["tasks"]],
            ["max2", "min2", "absx", "clamp10", "inc8_safe", "diskon", "fee", "signx", "pick100", "add8_safe"],
        )
        with tempfile.TemporaryDirectory() as directory:
            result = m2_v2_metric(Path(directory))
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["required_tasks"], 10)
        self.assertIn("Qwen ten-task", result["reason"])
        self.assertNotIn("20-response full-act collection", result["reason"])

    def test_even_valid_legacy_v2_bundle_is_not_official_ten_task_m2(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "evaluation_bundle_v2.json").write_text("{}", encoding="utf-8")
            with patch("src.cli.bench.score_sherabench_v2.score_bundle") as scorer:
                result = m2_v2_metric(root)
        scorer.assert_not_called()
        self.assertEqual(result["status"], "INVALID_EVIDENCE")
        self.assertEqual(result["required_tasks"], 10)


if __name__ == "__main__":
    unittest.main()
