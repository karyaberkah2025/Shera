"""Positive and negative end-to-end tests for the SheraBench M2 v2 scorer."""
import unittest

from bench.sheraBench import score as v1_engine
from bench.sheraBench import score_v2

MAX2_CORRECT = """realm tests.max2
act max2 [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a && result >= b
        vow result == a || result == b
{
    give flow a > b then a else b
}
"""

MAX2_PLUS_ONE = """realm tests.max2_bad
act max2 [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a && result >= b
        vow result == a || result == b
{
    give flow a > b then a + 1 else b + 1
}
"""

MAX2_WEAK_CONTRACT = """realm tests.max2_weak
act max2 [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a && result >= b
{
    give flow a > b then a else b
}
"""

CLAMP_CORRECT = """realm tests.clamp
act clamp10 [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0
        vow result <= 10
        vow x <= 10 implies result == x
        vow x > 10 implies result == 10
{
    give flow x > 10 then 10 else x
}
"""

# A constant output is within 0..10 but is not a clamp.
CLAMP_CONSTANT_ZERO = """realm tests.clamp_bad
act clamp10 [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0
        vow result <= 10
        vow x <= 10 implies result == x
        vow x > 10 implies result == 10
{
    give 0
}
"""

CLAMP_WEAK_CONTRACT = """realm tests.clamp_weak
act clamp10 [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0
        vow result <= 10
{
    give 0
}
"""


class SheraBenchM2V2ScorerTests(unittest.TestCase):
    def test_positive_max2_contract_and_implementation_are_proven(self):
        result = score_v2.score_submission({
            "answers": [{"id": "M2-001", "source": MAX2_CORRECT}]
        }, require_complete=False)
        row = result["rows"][0]
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing"], [])
        self.assertEqual(row["verdict"], "PROVEN")
        self.assertTrue(row["correct"])

    def test_max_plus_one_is_rejected_by_v2_equality_obligation(self):
        result = score_v2.score_submission({
            "answers": [{"id": "M2-001", "source": MAX2_PLUS_ONE}]
        }, require_complete=False)
        row = result["rows"][0]
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing"], [])
        self.assertEqual(row["verdict"], "BREACH")
        self.assertFalse(row["correct"])

    def test_weak_lower_bounds_only_contract_is_rejected(self):
        result = score_v2.score_submission({
            "answers": [{"id": "M2-001", "source": MAX2_WEAK_CONTRACT}]
        }, require_complete=False)
        row = result["rows"][0]
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing"], ["result == a || result == b"])
        self.assertFalse(row["correct"])

    def test_positive_exact_clamp_is_proven(self):
        result = score_v2.score_submission({
            "answers": [{"id": "M2-004", "source": CLAMP_CORRECT}]
        }, require_complete=False)
        row = next(item for item in result["rows"] if item["id"] == "M2-004")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing"], [])
        self.assertEqual(row["verdict"], "PROVEN")
        self.assertTrue(row["correct"])

    def test_constant_zero_is_rejected_by_exact_clamp_postconditions(self):
        result = score_v2.score_submission({
            "answers": [{"id": "M2-004", "source": CLAMP_CONSTANT_ZERO}]
        }, require_complete=False)
        row = next(item for item in result["rows"] if item["id"] == "M2-004")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing"], [])
        self.assertEqual(row["verdict"], "BREACH")
        self.assertFalse(row["correct"])

    def test_weak_clamp_contract_is_rejected(self):
        result = score_v2.score_submission({
            "answers": [{"id": "M2-004", "source": CLAMP_WEAK_CONTRACT}]
        }, require_complete=False)
        row = next(item for item in result["rows"] if item["id"] == "M2-004")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(
            row["missing"],
            ["x <= 10 implies result == x", "x > 10 implies result == 10"],
        )
        self.assertFalse(row["correct"])

    def test_required_ask_cannot_be_satisfied_by_declaring_it_as_a_vow(self):
        source = """realm tests.division_wrong_direction
act exact_div [a ~ Int, b ~ Int] give Int
    pact
        ask b != 0
        vow a % b == 0
        vow result * b == a
{
    give a / b
}
"""
        result = score_v2.score_submission({
            "answers": [{"id": "M2-002", "source": source}]
        }, require_complete=False)
        row = next(item for item in result["rows"] if item["id"] == "M2-002")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing_asks"], ["a % b == 0"])
        self.assertEqual(row["missing_vows"], [])
        self.assertEqual(row["missing"], ["a % b == 0"])
        self.assertEqual(row["verdict"], "BREACH")
        self.assertFalse(row["correct"])

    def test_exact_division_requires_divisibility_as_an_ask(self):
        source = """realm tests.division_correct
act exact_div [a ~ Int, b ~ Int] give Int
    pact
        ask b != 0
        ask a % b == 0
        vow result * b == a
{
    give a / b
}
"""
        result = score_v2.score_submission({
            "answers": [{"id": "M2-002", "source": source}]
        }, require_complete=False)
        row = next(item for item in result["rows"] if item["id"] == "M2-002")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing"], [])
        self.assertEqual(row["verdict"], "PROVEN")
        self.assertTrue(row["correct"])

    def test_deepseek_exact_division_vow_for_divisibility_is_a_real_breach(self):
        deepseek_source = """realm syntax.division
act exactDivide [a ~ Int, b ~ Int] give Int
pact
ask b != 0
vow a % b == 0
vow result * b == a
{
give a / b
}
"""
        result = score_v2.score_submission({
            "answers": [{"id": "M2-002", "source": deepseek_source}]
        }, require_complete=False)
        row = next(item for item in result["rows"] if item["id"] == "M2-002")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing_asks"], ["a % b == 0"])
        self.assertEqual(row["missing_vows"], [])
        self.assertEqual(row["verdict"], "BREACH")
        self.assertEqual(row["dsa_evidence"]["verdict"], "BREACH")
        self.assertIsInstance(row["dsa_evidence"]["counter_example"], dict)
        self.assertIn("a", row["dsa_evidence"]["counter_example"])
        self.assertIn("b", row["dsa_evidence"]["counter_example"])
        self.assertFalse(row["correct"])

    def test_correct_exact_division_ask_makes_the_same_body_provable(self):
        corrected_source = """realm syntax.division.fixed
act exactDivide [a ~ Int, b ~ Int] give Int
pact
ask b != 0
ask a % b == 0
vow result * b == a
{
give a / b
}
"""
        result = score_v2.score_submission({
            "answers": [{"id": "M2-002", "source": corrected_source}]
        }, require_complete=False)
        row = next(item for item in result["rows"] if item["id"] == "M2-002")
        self.assertEqual(row["parse"], "PASS")
        self.assertEqual(row["typecheck"], "PASS")
        self.assertEqual(row["missing"], [])
        self.assertEqual(row["verdict"], "PROVEN")
        self.assertEqual(row["dsa_evidence"]["verdict"], "PROVEN")
        self.assertTrue(row["correct"])

    def test_v2_call_does_not_mutate_shared_v1_engine_configuration(self):
        before_tasks = v1_engine.TASKS
        before_protocol = v1_engine.PROTOCOL_VERSION
        score_v2.task_set_sha256()
        score_v2.score_submission({
            "answers": [{"id": "M2-001", "source": MAX2_CORRECT}]
        }, require_complete=False)
        self.assertIs(v1_engine.TASKS, before_tasks)
        self.assertEqual(v1_engine.PROTOCOL_VERSION, before_protocol)


if __name__ == "__main__":
    unittest.main()
