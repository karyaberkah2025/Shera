import unittest

from src.parser.parser import parse
from src.dsa.solver import verify_program
from src.lower.lower import lower_act


BROKEN_DISKON = """realm money.pricing
act diskon_broken [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0 && result <= x
{
    give x + 100
}
"""

VALID_DISKON = """realm money.pricing
act diskon [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0 && result <= x
        vow x <= 1000 implies result == x
        vow x > 1000 implies result == x - 100
{
    give flow x > 1000 then x - 100 else x
}
"""


class BugDetectionPipelineTests(unittest.TestCase):
    def test_tier2_detects_diskon_bug_with_replayable_counterexample(self):
        program = parse(BROKEN_DISKON)
        report = verify_program(program, 2)[0]

        self.assertEqual(report.verdict, "BREACH")
        self.assertIn("result", report.counter_example)
        self.assertIn("x", report.counter_example)
        self.assertGreater(
            report.counter_example["result"],
            report.counter_example["x"],
        )
        self.assertIn("vow", report.explanation.lower())

    def test_tier2_accepts_valid_diskon_positive_control(self):
        program = parse(VALID_DISKON)
        report = verify_program(program, 2)[0]
        self.assertEqual(report.verdict, "PROVEN")

    def test_tier3_fails_closed_without_independent_certificate(self):
        program = parse(VALID_DISKON)
        report = verify_program(program, 3)[0]
        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertIn("certificate", report.explanation.lower())

    def test_tier1_lowering_keeps_runtime_guards_and_unverified_label(self):
        program = parse(BROKEN_DISKON)
        act = program.acts[0]
        lowered = lower_act(act, 1)
        self.assertEqual(lowered["binary_label"], "unverified")
        self.assertEqual(
            [guard["kind"] for guard in lowered["guards"]],
            ["ask", "vow"],
        )


if __name__ == "__main__":
    unittest.main()
