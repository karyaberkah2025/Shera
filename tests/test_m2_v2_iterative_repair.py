import unittest

from bench.m2.v2 import scorer
from bench.sheraBench import official_m2
from src.parser.parser import parse


def _task(task_id):
    tasks = official_m2.load_pack()[0]["tasks"]
    return next(item for item in tasks if item["id"] == task_id)


def _act(task_id, pact):
    task = _task(task_id)
    program = parse(official_m2.make_source(task, pact))
    return program.acts[0]


class M2V2IntentTests(unittest.TestCase):
    def test_inc8_safe_positive_full_scorer(self):
        task = _task("inc8_safe")
        pact = "pact\n    ask x < 127\n    vow result > x\n    vow result == x + 1"
        result = scorer.score_attempt(task, pact)
        self.assertTrue(result["qualified"], result)

    def test_inc8_safe_negative_input_arithmetic_does_not_constrain_result(self):
        act = _act("inc8_safe", "pact\n    ask x < 127\n    vow x + 1 > x")
        result = scorer.check_inc8_intent(act)
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "INC8_VOW_DOES_NOT_ENTAIL_STRICT_INCREASE")

    def test_add8_safe_positive_full_scorer(self):
        task = _task("add8_safe")
        pact = "pact\n    ask x <= 100\n    vow result == x + 27"
        result = scorer.score_attempt(task, pact)
        self.assertTrue(result["qualified"], result)

    def test_add8_safe_negative_operand_bound_still_admits_overflow(self):
        act = _act("add8_safe", "pact\n    vow result == x + 27")
        result = scorer.check_add8_intent(act)
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "ADD8_OVERFLOW_ADMITTED")


if __name__ == "__main__":
    unittest.main()
