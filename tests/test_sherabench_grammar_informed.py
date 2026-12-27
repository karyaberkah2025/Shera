"""Acceptance tests for the grammar-informed prompt track and M2 reference programs."""
import unittest

from bench.sheraBench import collect_grammar_informed_v1, collect_v2, score_v2


REFERENCE_ANSWERS = [
    {
        "id": "M2-001",
        "source": """realm benchmark.max2
act max2 [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a
        vow result >= b
        vow result == a || result == b
{
    give flow a > b then a else b
}
""",
    },
    {
        "id": "M2-002",
        "source": """realm benchmark.exact_div
act exact_div [a ~ Int, b ~ Int] give Int
    pact
        ask b != 0
        ask a % b == 0
        vow result * b == a
{
    give a / b
}
""",
    },
    {
        "id": "M2-003",
        "source": """realm benchmark.increment
act increment [x ~ Int8] give Int8
    pact
        ask x < 127
        vow result > x
{
    give x + 1
}
""",
    },
    {
        "id": "M2-004",
        "source": """realm benchmark.clamp
act clamp [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0
        vow result <= 10
        vow x <= 10 implies result == x
        vow x > 10 implies result == 10
{
    give flow x > 10 then 10 else x
}
""",
    },
]


class SheraGrammarInformedTests(unittest.TestCase):
    def test_packet_is_separate_but_uses_identical_v2_task_set(self):
        packet = collect_grammar_informed_v1.build_packet()
        zero_shot = collect_v2.build_packet()
        self.assertEqual(packet["protocol_version"], "sherabench-m2-grammar-informed-v1")
        self.assertEqual(packet["paired_zero_shot_protocol"], "sherabench-m2-v2")
        self.assertEqual(packet["task_set_sha256"], zero_shot["task_set_sha256"])
        self.assertNotEqual(packet["prompt_template_sha256"], zero_shot["prompt_template_sha256"])
        self.assertEqual(packet["task_count"], 4)
        self.assertEqual(len(packet["prompts"]), 4)
        for prompt in packet["prompts"]:
            self.assertEqual(len(prompt["prompt_sha256"]), 64)
            self.assertIn("realm <dotted-name>", prompt["prompt"])
            self.assertIn("act <name> [<name> ~ <type>", prompt["prompt"])
            self.assertIn("give <expression>", prompt["prompt"])
            self.assertIn("single direct", prompt["prompt"])

    def test_reference_programs_pass_all_four_v2_tasks_as_proven(self):
        result = score_v2.score_submission({"answers": REFERENCE_ANSWERS}, require_complete=True)
        self.assertEqual(result["correct"], 4)
        self.assertEqual(result["total"], 4)
        for row in result["rows"]:
            with self.subTest(task=row["id"]):
                self.assertEqual(row["parse"], "PASS")
                self.assertEqual(row["typecheck"], "PASS")
                self.assertEqual(row["missing"], [])
                self.assertEqual(row["verdict"], "PROVEN")
                self.assertTrue(row["correct"])


if __name__ == "__main__":
    unittest.main()
