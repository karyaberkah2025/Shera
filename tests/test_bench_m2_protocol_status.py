"""The aggregate benchmark must report the active M2 v2 evidence gate."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bench.sheraBench import score_v2
from src.cli.bench import m2_ai_capability_status, record_optional_m2, m2_v2_metric


class ActiveM2ProtocolStatusTests(unittest.TestCase):
    def test_absent_m2_evidence_is_optional_not_a_product_blocker(self):
        self.assertEqual(m2_ai_capability_status({"status": "NOT_RUN"}), "NOT_RUN")

    def test_invalid_m2_evidence_is_reported_without_becoming_a_release_gate(self):
        self.assertEqual(m2_ai_capability_status({"status": "INVALID_EVIDENCE"}), "INVALID_EVIDENCE")

    def test_measured_m2_pass_is_reported_as_a_measurement(self):
        self.assertEqual(m2_ai_capability_status({"status": "MEASURED", "gate": "PASS"}), "MEASURED")

    def test_measured_m2_fail_is_a_measurement_not_product_failure(self):
        self.assertEqual(m2_ai_capability_status({"status": "MEASURED", "gate": "FAIL"}), "MEASURED")

    def test_unknown_m2_state_is_labeled_unknown_without_product_gate_semantics(self):
        self.assertEqual(m2_ai_capability_status({"status": "UNKNOWN_STATE"}), "UNKNOWN_STATE")

    def test_m2_fail_does_not_change_core_gate_status(self):
        report={"gate_status":"PASS", "metrics":{}, "optional_benchmarks":{}}
        record_optional_m2(report, {"status":"MEASURED", "gate":"FAIL", "shera_rate":0.80})
        self.assertEqual(report["gate_status"], "PASS")
        self.assertFalse(report["metrics"]["M2"]["blocks_core_gate"])
        self.assertFalse(report["optional_benchmarks"]["M2"]["blocks_core_gate"])

    def test_official_m2_requires_ten_task_body_locked_pact_only_protocol(self):
        with tempfile.TemporaryDirectory() as directory:
            result = m2_v2_metric(Path(directory))
        self.assertEqual(result["status"], "NOT_RUN")
        self.assertEqual(result["required_tasks"], 10)
        self.assertIn("body-locked", result["protocol"])
        self.assertIn("pact-only", result["protocol"])
        self.assertIn("Qwen ten-task", result["reason"])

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
