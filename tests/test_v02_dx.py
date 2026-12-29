import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from src.cli.main import main
from src.dsa.solver import verify_program
from src.parser.parser import parse

ROOT = Path(__file__).resolve().parent.parent


class V02DeveloperExperienceTests(unittest.TestCase):
    def invoke(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_state_machine_example_is_typechecked_and_proven_at_tier2(self):
        from src.checker.checker import check
        path = ROOT / "examples" / "interpreter" / "state_machine.sx"
        program = parse(path.read_text(encoding="utf-8"))
        self.assertEqual(check(program).errors, [])
        reports = verify_program(program, 2)
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0].verdict, "PROVEN", reports[0].explanation)

    def test_illegal_transition_claim_breaches_with_locked_counterexample(self):
        path = ROOT / "tests" / "golden" / "state_machine_illegal.sx"
        program = parse(path.read_text(encoding="utf-8"))
        report = verify_program(program, 2)[0]
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        witness = report.counter_example or {}
        self.assertEqual(witness.get("shape"), "DoorState")
        self.assertEqual(witness.get("variant"), "Locked")
        self.assertEqual(witness.get("command"), 1)
        self.assertEqual(witness.get("result"), -1)

    def test_tier2_cli_proves_valid_and_breaches_illegal_state_machine(self):
        valid = str(ROOT / "examples" / "interpreter" / "state_machine.sx")
        code, stdout, stderr = self.invoke(["verify", "--tier=2", valid])
        self.assertEqual(code, 0, stderr)
        self.assertEqual(json.loads(stdout)[0]["verdict"], "PROVEN")

        illegal = str(ROOT / "tests" / "golden" / "state_machine_illegal.sx")
        code, stdout, stderr = self.invoke(["verify", "--tier=2", illegal])
        self.assertEqual(code, 4, stderr)
        report = json.loads(stdout)[0]
        self.assertEqual(report["verdict"], "BREACH")
        self.assertEqual(report["counter_example"]["variant"], "Locked")
        self.assertEqual(report["counter_example"]["command"], 1)
        self.assertEqual(report["counter_example"]["result"], -1)

    def test_verify_text_format_explains_solver_counterexample(self):
        fixture = str(ROOT / "tests" / "golden" / "inc_overflow.sx")
        code, stdout, _ = self.invoke(["verify", "--tier=2", "--format=text", fixture])
        self.assertEqual(code, 4)
        self.assertIn("BREACH pada", stdout)
        self.assertIn("x = 127", stdout)
        self.assertIn("result = -128", stdout)
        self.assertIn("vow", stdout)

    def test_verify_text_format_explains_unknown_without_calling_it_breach(self):
        fixture = str(ROOT / "tests" / "golden" / "max_ok.sx")
        unknown = [{
            "verdict": "UNKNOWN", "act": "max", "realm": "tests.max",
            "explanation": "nested match is outside the supported DSA fragment",
        }]
        with patch("src.cli.main.verify_with_cache", return_value=(unknown, 0)):
            code, stdout, _ = self.invoke(["verify", "--tier=2", "--format=text", fixture])
        self.assertEqual(code, 5)
        self.assertIn("UNKNOWN pada tests.max.max", stdout)
        self.assertIn("belum terbukti", stdout)
        self.assertNotIn("BREACH", stdout)


if __name__ == "__main__":
    unittest.main()
