import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bench.m2.v2.collect_data import render_prompt, collect_one, INTENTS
from bench.sheraBench import official_m2


class M2V2LiveCollectorTests(unittest.TestCase):
    def test_prompt_fills_every_fixed_task_field_without_leftover_markers(self):
        task = {"id": "inc8_safe", "params": [{"name": "x", "type": "Int8"}],
                "return": "Int8", "body": "give x + 1"}
        template = "{{TASK_ID}}|{{SIGNATURE}}|{{BODY}}|{{NATURAL_LANGUAGE_INTENT}}|{{DIAGNOSTIC_FEEDBACK}}"
        rendered = render_prompt(template, task)
        self.assertIn("inc8_safe", rendered)
        self.assertIn("x: Int8 -> Int8", rendered)
        self.assertIn("give x + 1", rendered)
        self.assertIn(INTENTS["inc8_safe"], rendered)
        self.assertNotIn("{{", rendered)

    def test_raw_attempt_is_saved_exactly_and_never_overwritten(self):
        task = {"id": "inc8_safe", "params": [{"name": "x", "type": "Int8"}],
                "return": "Int8", "body": "give x + 1"}
        with tempfile.TemporaryDirectory() as tmp:
            raw_root = Path(tmp)
            with patch("bench.m2.v2.collect_data.provider_text", return_value="pact\n    ask x < 127\n    vow result > x"):
                # The scorer is patched here to isolate persistence behavior from the API.
                with patch("bench.m2.v2.collect_data.score_raw_contract",
                           return_value={"qualified": True, "stage": "QUALIFIED"}):
                    result = collect_one("anthropic", "test-model", "shera", task,
                                         "{{TASK_ID}} {{SIGNATURE}} {{BODY}} {{NATURAL_LANGUAGE_INTENT}} {{DIAGNOSTIC_FEEDBACK}}",
                                         raw_root, False)
            path = raw_root / "anthropic" / "shera" / "attempt_1.txt"
            self.assertEqual(path.read_text(encoding="utf-8"), "pact\n    ask x < 127\n    vow result > x")
            self.assertEqual(result["status"], "QUALIFIED")
            with self.assertRaises(FileExistsError):
                collect_one("anthropic", "test-model", "shera", task,
                            "{{TASK_ID}} {{SIGNATURE}} {{BODY}} {{NATURAL_LANGUAGE_INTENT}} {{DIAGNOSTIC_FEEDBACK}}",
                            raw_root, False)


if __name__ == "__main__":
    unittest.main()
