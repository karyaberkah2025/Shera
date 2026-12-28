import tempfile
import unittest
from pathlib import Path

from bench.m2.v2.collector import generate_diagnostic, run_task_repair_loop


class M2V2DiagnosticTests(unittest.TestCase):
    def test_parse_error_preserves_parser_message_and_maps_result_name(self):
        result = {"stage": "PARSE", "diagnostic": "Line 3: '~' tidak diizinkan dalam ekspresi Boolean; result expected"}
        sher = generate_diagnostic("inc8_safe", "", result, arm="shera")
        base = generate_diagnostic("inc8_safe", "", result, arm="baseline")
        self.assertEqual(sher["semantic_observation"], result["diagnostic"])
        self.assertIn("r expected", base["semantic_observation"])

    def test_dsa_breach_translates_result_identifier_without_changing_counterexample(self):
        result = {"stage": "DSA", "verdict": "BREACH",
                  "diagnostic": {"counterexample": {"x": 127, "result": -128}}}
        sher = generate_diagnostic("inc8_safe", "", result, arm="shera")
        base = generate_diagnostic("inc8_safe", "", result, arm="baseline")
        self.assertIn("result=-128", sher["semantic_observation"])
        self.assertIn("r=-128", base["semantic_observation"])
        self.assertIn("x=127", base["semantic_observation"])

    def test_always_parse_failing_model_gets_exactly_three_attempts_and_raw_files(self):
        calls = []
        def model(prompt):
            calls.append(prompt)
            return f"not a pact: response {len(calls)}"
        def scorer(task, raw, arm):
            return {"qualified": False, "stage": "PARSE", "diagnostic": "Line 1: expected pact"}
        with tempfile.TemporaryDirectory() as tmp:
            result = run_task_repair_loop(
                task={"id": "inc8_safe"}, provider="xai", arm="shera",
                initial_prompt="write contract", model_call=model,
                output_dir=Path(tmp), scorer_fn=scorer)
            self.assertEqual(result["status"], "FAILED")
            self.assertEqual(result["attempt_count"], 3)
            self.assertEqual(len(calls), 3)
            for number in range(1, 4):
                path = Path(tmp) / "xai" / "shera" / f"attempt_{number}.txt"
                self.assertTrue(path.is_file())
                self.assertEqual(path.read_text(encoding="utf-8"), f"not a pact: response {number}")

    def test_breach_then_repair_qualifies_and_stops_at_attempt_two(self):
        calls = []
        def model(prompt):
            calls.append(prompt)
            return "unsafe contract" if len(calls) == 1 else "repaired contract"
        def scorer(task, raw, arm):
            if raw == "unsafe contract":
                return {"qualified": False, "stage": "DSA", "verdict": "BREACH",
                        "diagnostic": {"counterexample": {"x": 127, "result": -128}}}
            return {"qualified": True, "stage": "QUALIFIED"}
        with tempfile.TemporaryDirectory() as tmp:
            result = run_task_repair_loop(
                task={"id": "inc8_safe"}, provider="anthropic", arm="baseline",
                initial_prompt="write contract", model_call=model,
                output_dir=Path(tmp), scorer_fn=scorer)
            self.assertEqual(result["status"], "QUALIFIED")
            self.assertEqual(result["attempt_count"], 2)
            self.assertEqual(len(calls), 2)
            self.assertIn("r=-128", calls[1])
            self.assertTrue((Path(tmp) / "anthropic" / "baseline" / "attempt_1.txt").is_file())
            self.assertTrue((Path(tmp) / "anthropic" / "baseline" / "attempt_2.txt").is_file())
            self.assertFalse((Path(tmp) / "anthropic" / "baseline" / "attempt_3.txt").exists())


if __name__ == "__main__":
    unittest.main()
