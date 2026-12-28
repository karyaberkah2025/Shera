import unittest

from bench.m2.v2 import scorer
from bench.sheraBench import official_m2
from src.parser.parser import parse


def _act(task_id, pact):
    tasks = official_m2.load_pack()[0]["tasks"]
    task = next(item for item in tasks if item["id"] == task_id)
    program = parse(official_m2.make_source(task, pact))
    return program.acts[0]


class M2V2IntentTests(unittest.TestCase):
    def test_inc8_safe_positive_ast_contract(self):
        act = _act("inc8_safe", "pact\n    ask x < 127\n    vow result > x")
        self.assertTrue(scorer.check_inc8_intent(act)["passed"])

    def test_inc8_safe_negative_allows_overflow_input(self):
        act = _act("inc8_safe", "pact\n    vow result > x")
        result = scorer.check_inc8_intent(act)
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "INC8_DOMAIN_MISMATCH")

    def test_add8_safe_positive_checks_mathematical_sum(self):
        act = _act("add8_safe", "pact\n    ask x <= 100\n    vow result == x + 27")
        self.assertTrue(scorer.check_add8_intent(act)["passed"])

    def test_add8_safe_negative_operand_bound_still_admits_overflow(self):
        act = _act("add8_safe", "pact\n    vow result == x + 27")
        result = scorer.check_add8_intent(act)
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "ADD8_OVERFLOW_ADMITTED")


if __name__ == "__main__":
    unittest.main()
