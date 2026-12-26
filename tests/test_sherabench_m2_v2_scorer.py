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

# This implementation is strictly greater than max(a, b), so it violates
# the v2 equality-to-one-input obligation even though it satisfies both bounds.
MAX2_PLUS_ONE = """realm tests.max2_bad
act max2 [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a && result >= b
        vow result == a || result == b
{
    give flow a > b then a + 1 else b + 1
}
"""

# Deliberately weak contract: lower bounds alone do not characterize max.
MAX2_WEAK_CONTRACT = """realm tests.max2_weak
act max2 [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a && result >= b
{
    give flow a > b then a else b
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
