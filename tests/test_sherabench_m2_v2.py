"""Regression tests for the versioned SheraBench M2 v2 rubric."""
import json
import unittest
from pathlib import Path
from bench.sheraBench import score as v1
from bench.sheraBench import score_v2 as v2

class SheraBenchM2V2Tests(unittest.TestCase):
    def test_v2_strengthens_maximum_contract_without_mutating_v1(self):
        old = next(task for task in v1.TASKS if task["id"] == "M2-001")
        new = next(task for task in v2.engine.TASKS if task["id"] == "M2-001")
        self.assertEqual(old["required_vows"], ["result >= a", "result >= b"])
        self.assertEqual(
            new["required_vows"],
            ["result >= a", "result >= b", "result == a || result == b"],
        )
        self.assertNotEqual(v1.task_set_sha256(), v2.task_set_sha256())

    def test_v2_protocol_is_distinct_and_carries_four_tasks(self):
        self.assertEqual(v2.engine.PROTOCOL_VERSION, "sherabench-m2-v2")
        self.assertEqual([task["id"] for task in v2.engine.TASKS],
                         ["M2-001", "M2-002", "M2-003", "M2-004"])
        self.assertEqual({task["tier"] for task in v2.engine.TASKS}, {2})

if __name__ == "__main__":
    unittest.main()
