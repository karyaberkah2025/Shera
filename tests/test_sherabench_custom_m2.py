import json
import unittest
from pathlib import Path
from bench.sheraBench.custom_m2.evaluate import evaluate, run

class CustomM2FiveModelTests(unittest.TestCase):
    def test_all_five_owner_supplied_models_are_evaluated(self):
        report = run()
        self.assertEqual(len(report["models"]), 5)
        self.assertEqual(sum(len(x["results"]) for x in report["models"]), 15)
        self.assertEqual(report["evidence_status"], "DIAGNOSTIC_ONLY_METADATA_INCOMPLETE")

    def test_reference_contracts_are_proven_by_shera(self):
        report = run()
        baseline = report["reference_baseline"]
        self.assertEqual(baseline["correct"], 3)
        self.assertEqual(baseline["total"], 3)
        self.assertTrue(all(x["dsa"] == "PROVEN" for x in baseline["results"]))

    def test_model_answers_are_not_silently_repaired(self):
        report = run()
        by_name = {x["model"]: x for x in report["models"]}
        self.assertEqual(by_name["Grok"]["correct"], 0)
        self.assertEqual(by_name["Qwen"]["correct"], 0)
        self.assertEqual(by_name["DeepSeek"]["correct"], 1)
        self.assertEqual(by_name["Claude"]["correct"], 2)
        self.assertEqual(by_name["Gemini"]["correct"], 2)

    def test_vow_true_trap_has_zero_mutation_score_and_is_not_qualified(self):
        fixture = Path(__file__).resolve().parents[1] / "bench" / "sheraBench" / "custom_m2" / "responses.json"
        data = json.loads(fixture.read_text(encoding="utf-8"))
        task = data["tasks"][2]
        result = evaluate(task, "pact vow true")
        self.assertEqual(result["dsa"], "PROVEN")
        self.assertEqual(result["mutation_score"], 0.0)
        self.assertFalse(result["qualified"])

    def test_weak_inc8_pact_breaches_at_signed_int8_maximum(self):
        fixture = Path(__file__).resolve().parents[1] / "bench" / "sheraBench" / "custom_m2" / "responses.json"
        data = json.loads(fixture.read_text(encoding="utf-8"))
        task = data["tasks"][2]
        result = evaluate(task, "pact vow result > x")
        self.assertEqual(result["dsa"], "BREACH")
        self.assertEqual(result["counter_example"].get("x"), 127)
        self.assertFalse(result["qualified"])

    def test_fixed_task_body_hash_rejects_body_drift(self):
        fixture = Path(__file__).resolve().parents[1] / "bench" / "sheraBench" / "custom_m2" / "responses.json"
        data = json.loads(fixture.read_text(encoding="utf-8"))
        task = dict(data["tasks"][0])
        task["body"] = "give 0"
        with self.assertRaisesRegex(ValueError, "body hash mismatch"):
            evaluate(task, "pact ask x >= 0; vow result == x")

if __name__ == "__main__":
    unittest.main()
