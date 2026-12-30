from __future__ import annotations

import unittest

from src.checker.checker import check
from src.compiler.monomorphize import monomorphize_program
from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter
from src.parser.parser import parse


SOURCE = """realm e4.pipeline
act max[T ~ Ord] [a ~ T, b ~ T] give T
    pact
        vow result >= a
        vow result >= b
    {
        give flow a >= b then a else b
    }

act max_int [] give Int {
    give max[Int][7, 3]
}

act max_text [] give Text {
    give max[Text]["A", "B"]
}
"""


class E4PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = monomorphize_program(parse(SOURCE))

    def test_checker_receives_only_concrete_specializations(self):
        names = {act.name for act in self.program.acts}
        self.assertNotIn("max", names)
        self.assertIn("max_Int", names)
        self.assertIn("max_Text", names)
        result = check(self.program)
        self.assertEqual(result.errors, [])

    def test_dsa_reports_each_specialization_independently(self):
        reports = {r.act: r for r in verify_program(self.program, tier=2)}
        self.assertEqual(set(reports), {"max_int", "max_text", "max_Int", "max_Text"})
        self.assertEqual(reports["max_Int"].verdict, "PROVEN")
        # Text ordering is intentionally fail-closed until the SMT sequence
        # ordering encoding is implemented; UNKNOWN must never be mislabeled.
        self.assertNotEqual(reports["max_Text"].verdict, "PROVEN")

    def test_interpreter_executes_both_specializations_with_contract_guards(self):
        runtime = Interpreter(self.program)
        self.assertEqual(runtime.call("max_Int", [7, 3]), 7)
        self.assertEqual(runtime.call("max_Int", [2, 9]), 9)
        self.assertEqual(runtime.call("max_Text", ["A", "B"]), "B")
        self.assertEqual(runtime.call("max_Text", ["Z", "B"]), "Z")

    def test_source_entry_acts_reach_specialized_calls(self):
        runtime = Interpreter(self.program)
        self.assertEqual(runtime.call("max_int", []), 7)
        self.assertEqual(runtime.call("max_text", []), "B")


if __name__ == "__main__":
    unittest.main()
