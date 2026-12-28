import unittest
from bench.sheraBench import official_m2


class OfficialM2ScorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack, _, _ = official_m2.load_pack()
        cls.tasks = {task["id"]: task for task in cls.pack["tasks"]}

    def test_all_ten_strong_pacts_parse_typecheck_and_reach_dsa(self):
        for task in self.pack["tasks"]:
            with self.subTest(task=task["id"]):
                row = official_m2.score_pact(task, task["golden_strong"])
                self.assertEqual(row["parse"], "PASS")
                self.assertEqual(row["typecheck"], "PASS")
                self.assertIn(row["verdict"], ("PROVEN", "UNKNOWN"), row.get("dsa"))
                self.assertEqual(row["mutation"]["domain_label"], "BOUNDED")
                self.assertGreater(row["mutation"]["domain_points"], 0)

    def test_calibration_report_contains_each_required_control(self):
        report = official_m2.calibrate()
        self.assertEqual(len(report["tasks"]), 10)
        self.assertEqual(set(report["checks"]), {
            "strong_dsa_proven", "strong_mutation_at_least_tau",
            "max2_vow_true_zero", "weak_inc8_breach_x127"
        })
        self.assertTrue(report["checks"]["strong_dsa_proven"], report["checks"])
        self.assertTrue(report["checks"]["strong_mutation_at_least_tau"], report["checks"])
        self.assertTrue(report["checks"]["max2_vow_true_zero"], report["checks"])
        self.assertTrue(report["checks"]["weak_inc8_breach_x127"], report["checks"])
        self.assertEqual(report["status"], "PASS")

    def test_max2_trivial_vow_true_trap_scores_zero(self):
        report = official_m2.calibrate()
        self.assertEqual(report["trap_trivial"]["mutation"]["score"], 0.0)

    def test_weak_int8_increment_breaches_at_127(self):
        row = official_m2.score_pact(self.tasks["inc8_safe"], self.tasks["inc8_safe"]["golden_weak"])
        self.assertEqual(row["verdict"], "BREACH")
        self.assertEqual(row["dsa"]["counter_example"].get("x"), 127)

    def test_fixed_body_tampering_is_rejected(self):
        task = dict(self.tasks["max2"])
        task["body"] = "give a + b"
        with self.assertRaises(ValueError):
            official_m2.score_pact(task, task["golden_strong"])

    def test_model_response_must_be_pact_only(self):
        with self.assertRaises(Exception):
            official_m2.score_pact(self.tasks["max2"],
                "act max2 [a ~ Int, b ~ Int] give Int\npact\n    vow true")

    def test_domains_are_expanded_exactly(self):
        self.assertEqual(len(official_m2.domain(self.tasks["inc8_safe"])), 256)
        self.assertEqual(len(official_m2.domain(self.tasks["add8_safe"])), 201)
        self.assertEqual(len(official_m2.domain(self.tasks["max2"])), 81)

if __name__ == "__main__":
    unittest.main()
