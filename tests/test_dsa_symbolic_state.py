import unittest
from unittest.mock import patch

from src.dsa.solver import verify_program
from src.parser.parser import parse


DIRECT = """realm research.symbolic
act identity [x ~ Int] give Int
    pact
        vow result == x
{
    give x
}
"""

HOLD = """realm research.symbolic
act add_one [x ~ Int] give Int
    pact
        vow result == x + 1
{
    hold y = x + 1
    give y
}
"""

ASSIGN = """realm research.symbolic
act increment [x ~ Int] give Int
    pact
        vow result == x + 1
{
    hold y = x
    y = y + 1
    give y
}
"""

ASSIGN_BREACH = """realm research.symbolic
act increment [x ~ Int] give Int
    pact
        vow result == x
{
    hold y = x
    y = y + 1
    give y
}
"""

OLD_SNAPSHOT = """realm research.symbolic
act increment [x ~ Int] give Int
    pact
        vow result == old(x) + 1
{
    hold y = x
    y = y + 1
    give y
}
"""

LOOP = """realm research.symbolic
act decrement [x ~ Int] give Int
    pact
        vow result >= 0
{
    hold y = x
    flow x > 0 {
        y = y - 1
    }
    give y
}
"""

IMMUTABLE_ASSIGN = """realm research.symbolic
act invalid [x ~ Int] give Int
    pact
        vow result == x
{
    x = x + 1
    give x
}
"""


class SymbolicStateDSATests(unittest.TestCase):
    def verify(self, source):
        return verify_program(parse(source), 2)[0]

    def test_existing_direct_give_remains_proven(self):
        report = self.verify(DIRECT)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_hold_binding_is_substituted_into_give_and_vow(self):
        report = self.verify(HOLD)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_assign_updates_the_symbolic_state(self):
        report = self.verify(ASSIGN)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_incorrect_assignment_is_breach_with_counterexample(self):
        report = self.verify(ASSIGN_BREACH)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertTrue(report.counter_example)

    def test_old_reads_the_act_entry_snapshot_after_local_assignment(self):
        report = self.verify(OLD_SNAPSHOT)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_loop_is_fail_closed_as_unknown(self):
        report = self.verify(LOOP)
        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertIn("control flow", report.explanation)
        self.assertIn("loop/iter/match", report.explanation)

    def test_checker_rejects_assignment_to_immutable_parameter_before_dsa(self):
        with patch(
            "src.dsa.solver.SMTEncoder.verify",
            side_effect=AssertionError("DSA must not run for a type-invalid program"),
        ):
            report = self.verify(IMMUTABLE_ASSIGN)
        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertEqual(report.solver, "checker-gate")
        self.assertIn("cannot assign to immutable binding x", report.explanation)


if __name__ == "__main__":
    unittest.main()
