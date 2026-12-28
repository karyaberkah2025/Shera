import contextlib
import io
import unittest
from pathlib import Path
from unittest.mock import patch

from src.cli.main import main
from src.dsa.solver import VerificationReport, verify_program
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import lower_act
from src.parser.parser import parse

ROOT = Path(__file__).resolve().parents[1]
BROKEN = (ROOT / "tests/golden/inc_overflow.sx").read_text(encoding="utf-8")
VALID = (ROOT / "tests/golden/max_ok.sx").read_text(encoding="utf-8")


class TierCompilerTests(unittest.TestCase):
    def test_valid_program_has_distinct_tier_verdicts_and_budgets(self):
        program = parse(VALID)
        tier1 = verify_program(program, 1)[0]
        tier2 = verify_program(program, 2)[0]
        tier3 = verify_program(program, 3)[0]
        self.assertEqual(tier1.verdict, "NOT_RUN")
        self.assertEqual(tier2.verdict, "PROVEN")
        self.assertEqual(tier3.verdict, "PROVEN")
        self.assertEqual(tier2.timeout_ms, 5000)
        self.assertEqual(tier3.timeout_ms, 30000)

    def test_tier3_solver_timeout_remains_unknown_with_30_second_budget(self):
        program = parse(VALID)

        def timed_out(encoder, realm, tier, essence=None):
            self.assertEqual(tier, 3)
            self.assertEqual(encoder.timeout_ms, 30000)
            return VerificationReport(
                "UNKNOWN", encoder.act.name, realm, tier,
                explanation="solver timeout after 30000 ms",
                essence=essence, solver="z3-timeout",
            )

        with patch("src.dsa.solver.SMTEncoder.verify", new=timed_out):
            report = verify_program(program, 3)[0]

        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertEqual(report.timeout_ms, 30000)
        self.assertIn("timeout", report.explanation)

    def test_broken_int8_breaches_in_tier2_and_tier3(self):
        program = parse(BROKEN)
        self.assertEqual(verify_program(program, 1)[0].verdict, "NOT_RUN")
        for tier in (2, 3):
            report = verify_program(program, tier)[0]
            self.assertEqual(report.verdict, "BREACH")
            self.assertEqual(report.counter_example.get("x"), 127)
            self.assertEqual(report.counter_example.get("result"), -128)
            # Replay the solver witness against the actual interpreter contract guard.
            with self.assertRaisesRegex(RuntimeGuardError, "vow guard failed"):
                Interpreter(program).call("inc", [report.counter_example["x"]])

    def test_tier1_runtime_guard_rejects_actual_bad_execution(self):
        program = parse(BROKEN)
        with self.assertRaisesRegex(RuntimeGuardError, "vow guard failed"):
            Interpreter(program).call("inc", [127])

    def test_tier_lowering_emits_structured_contract_ast_and_removes_only_proven_guards(self):
        program = parse(VALID)
        act = program.acts[0]
        tier1 = lower_act(act, 1)
        self.assertEqual(tier1["binary_label"], "unverified")
        self.assertTrue(tier1["guards"])
        self.assertTrue(all(isinstance(item["expr"], dict) for item in tier1["guards"]))
        self.assertTrue(all(item["expr"]["kind"] for item in tier1["guards"]))

        proven = verify_program(program, 2)[0].to_dict()
        tier2 = lower_act(act, 2, proven)
        self.assertEqual(tier2["binary_label"], "verified-partial")
        self.assertEqual(tier2["guards"], [])

        tier3_report = verify_program(program, 3)[0].to_dict()
        tier3_proven = lower_act(act, 3, tier3_report)
        self.assertEqual(tier3_proven["binary_label"], "verified")
        self.assertEqual(tier3_proven["guards"], [])

        tier3_unknown = lower_act(act, 3, {"verdict": "UNKNOWN"})
        self.assertEqual(tier3_unknown["binary_label"], "unknown")
        self.assertTrue(tier3_unknown["guards"])

    def invoke(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_verify_output_and_exit_codes_change_by_tier(self):
        fixture = "tests/golden/inc_overflow.sx"
        code1, out1, _ = self.invoke(["verify", "--tier=1", fixture])
        code2, out2, _ = self.invoke(["verify", "--tier=2", fixture])
        code3, out3, _ = self.invoke(["verify", "--tier=3", fixture])
        self.assertEqual(code1, 0)
        self.assertEqual(code2, 4)
        self.assertEqual(code3, 4)
        self.assertIn('"verdict": "NOT_RUN"', out1)
        self.assertIn('"verdict": "BREACH"', out2)
        self.assertIn('"verdict": "BREACH"', out3)

    def test_run_cli_tier1_executes_with_guards_tier2_blocks_static_breach(self):
        fixture = "tests/golden/inc_overflow.sx"
        code1, _, err1 = self.invoke(["run", "--tier=1", "--act", "inc", "--args", "[127]", fixture])
        code2, _, err2 = self.invoke(["run", "--tier=2", "--act", "inc", "--args", "[127]", fixture])
        self.assertEqual(code1, 6)
        self.assertIn("vow guard failed", err1)
        self.assertEqual(code2, 4)
        self.assertIn('"status": "BREACH"', err2)

    def test_tier3_verify_and_build_fail_closed_on_unknown(self):
        unknown = [{"verdict": "UNKNOWN", "act": "max", "realm": "test", "tier": 3}]
        with patch("src.cli.main.verify_with_cache", return_value=(unknown, 0)):
            verify_code, _, _ = self.invoke(["verify", "--tier=3", "tests/golden/max_ok.sx"])
        self.assertEqual(verify_code, 5)

        with patch("src.cli.main.project_files", return_value=[Path("tests/golden/max_ok.sx")]):
            with patch("src.cli.main.verify_with_cache", return_value=(unknown, 0)):
                build_code, _, _ = self.invoke(["build", "--tier=3"])
        self.assertEqual(build_code, 5)

    def test_run_cli_tier3_fails_closed_on_unknown(self):
        unknown = [{"verdict": "UNKNOWN", "act": "max", "realm": "test", "tier": 3}]
        with patch("src.cli.main.verify_with_cache", return_value=(unknown, 0)):
            code, _, err = self.invoke(["run", "--tier=3", "--act", "max", "--args", "[5, 3]", "tests/golden/max_ok.sx"])
        self.assertEqual(code, 5)
        self.assertIn('"status": "UNKNOWN"', err)


if __name__ == "__main__":
    unittest.main()
