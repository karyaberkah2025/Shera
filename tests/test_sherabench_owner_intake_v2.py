import unittest

from bench.sheraBench import evaluate_owner_intake_v2


class OwnerSubmittedM2V2IntakeTests(unittest.TestCase):
    def test_exactly_twenty_latest_owner_sources_are_present(self):
        data = evaluate_owner_intake_v2.load_intake()
        self.assertEqual(data["protocol_target"], "sherabench-m2-v2")
        self.assertEqual(len(data["submissions"]), 5)
        self.assertEqual(
            {item["provider"] for item in data["submissions"]},
            {"xai", "deepseek", "alibaba", "anthropic", "google"},
        )
        self.assertEqual(sum(len(item["answers"]) for item in data["submissions"]), 20)

    def test_all_raw_sources_are_preserved_verbatim_and_not_repaired(self):
        data = evaluate_owner_intake_v2.load_intake()
        for submission in data["submissions"]:
            self.assertEqual(
                {answer["id"] for answer in submission["answers"]},
                {"M2-001", "M2-002", "M2-003", "M2-004"},
            )
            for answer in submission["answers"]:
                self.assertEqual(answer["raw_response"], answer["source"])
                self.assertIsNone(answer["session_id"])
                self.assertIsNone(answer["collected_at"])
                self.assertIsNone(answer["prompt_sha256"])

    def test_real_v2_scorer_evaluates_all_twenty_without_claiming_official_m2(self):
        report = evaluate_owner_intake_v2.build_report(evaluate_owner_intake_v2.load_intake())
        self.assertEqual(report["summary"]["models"], 5)
        self.assertEqual(report["summary"]["responses"], 20)
        self.assertEqual(report["summary"]["total"], 20)
        self.assertEqual(len(report["models"]), 5)
        self.assertEqual(sum(len(item["results"]) for item in report["models"]), 20)
        self.assertFalse(report["official_m2"]["eligible_for_official_bundle"])
        self.assertEqual(report["official_m2"]["status"], "NOT_RUN")
        self.assertFalse(report["provenance"]["complete"])


if __name__ == "__main__":
    unittest.main()
