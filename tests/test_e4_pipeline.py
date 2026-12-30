from __future__ import annotations

import json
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

seal example_int ~ Int = max[Int][7, 3]
seal example_text ~ Text = max[Text]["A", "B"]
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
        self.assertEqual(set(reports), {"max_Int", "max_Text"})
        self.assertEqual(reports["max_Int"].verdict, "PROVEN")
        self.assertEqual(reports["max_Text"].verdict, "PROVEN")

    def test_interpreter_executes_both_specializations_with_contract_guards(self):
        runtime = Interpreter(self.program)
        self.assertEqual(runtime.call("max_Int", [7, 3]), 7)
        self.assertEqual(runtime.call("max_Int", [2, 9]), 9)
        self.assertEqual(runtime.call("max_Text", ["A", "B"]), "B")
        self.assertEqual(runtime.call("max_Text", ["Z", "B"]), "Z")

    def test_mutation_cli_receives_concrete_specializations(self):
        from argparse import Namespace
        from pathlib import Path
        from unittest.mock import patch
        from src.cli.main import cmd_mutate

        seen = []
        def fake_mutation(program, act, tier):
            seen.append(act.name)
            return {"act": act.name, "killed": 1, "survived_spec_gap": 0}

        with patch("src.cli.main.load_project", return_value=[(Path("max.sx"), parse(SOURCE))]), \
             patch("src.cli.main.mutation_report", side_effect=fake_mutation):
            result = cmd_mutate(Namespace(file=None, policy_file="strict.policy", tier=2))

        self.assertEqual(result, 0)
        self.assertEqual(set(seen), {"max_Int", "max_Text"})

    def test_sgr_cli_receives_concrete_specializations(self):
        import contextlib
        import io
        from argparse import Namespace
        from unittest.mock import patch
        from src.cli.main import cmd_sgr

        with patch("src.cli.main.read_program", return_value=parse(SOURCE)), \
             patch("src.cli.main.verify_with_cache", return_value=([{"verdict": "NOT_RUN"}, {"verdict": "NOT_RUN"}], 0)), \
             patch("src.cli.main.act_sgr", side_effect=lambda program, act, tier, trust, report: {"act": act.name}):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = cmd_sgr(Namespace(file="max.sx", policy_file="strict.policy", tier=1, output=False))

        self.assertEqual(result, 0)
        names = {item["act"] for item in json.loads(output.getvalue())}
        self.assertEqual(names, {"max_Int", "max_Text"})



if __name__ == "__main__":
    unittest.main()
