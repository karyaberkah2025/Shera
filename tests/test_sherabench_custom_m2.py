import unittest
from bench.sheraBench.custom_m2.evaluate import run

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

if __name__ == "__main__":
    unittest.main()
