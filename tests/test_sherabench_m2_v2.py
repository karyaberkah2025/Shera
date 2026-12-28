"""Regression tests for the versioned SheraBench M2 v2 rubric."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "bench" / "sheraBench"

def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

class SheraBenchM2V2Tests(unittest.TestCase):
    def test_v2_strengthens_maximum_contract_without_mutating_v1(self):
        old_tasks = json.loads((BENCH / "tasks-v1-diagnostic.json").read_text(encoding="utf-8"))
        new_tasks = json.loads((BENCH / "tasks-v2.json").read_text(encoding="utf-8"))
        old = next(task for task in old_tasks if task["id"] == "M2-001")
        new = next(task for task in new_tasks if task["id"] == "M2-001")
        self.assertEqual(old["required_vows"], ["result >= a", "result >= b"])
        self.assertEqual(
            new["required_vows"],
            ["result >= a", "result >= b", "result == a || result == b"],
        )
        self.assertNotEqual(digest(old_tasks), digest(new_tasks))

    def test_v2_protocol_is_distinct_and_carries_four_tier_two_tasks(self):
        new_tasks = json.loads((BENCH / "tasks-v2.json").read_text(encoding="utf-8"))
        self.assertEqual([task["id"] for task in new_tasks],
                         ["M2-001", "M2-002", "M2-003", "M2-004"])
        self.assertEqual({task["tier"] for task in new_tasks}, {2})
        scorer = (BENCH / "score_v2.py").read_text(encoding="utf-8")
        self.assertIn('PROTOCOL_VERSION = "sherabench-m2-v2"', scorer)
        self.assertIn("protocol_version=PROTOCOL_VERSION", scorer)
        self.assertIn("tasks=TASKS", scorer)
        self.assertNotIn("engine.PROTOCOL_VERSION =", scorer)
        self.assertNotIn("engine.TASKS =", scorer)
        self.assertNotIn("_ENGINE_LOCK", scorer)
        self.assertIn('with_name("tasks-v2.json")', scorer)

if __name__ == "__main__":
    unittest.main()
