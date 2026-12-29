import unittest
from unittest.mock import patch

from src.checker.checker import check
from src.dsa.solver import verify_program
from src.parser.parser import parse


TAG_SOURCE = """realm tests.match.tag
shape Tag {
    Red,
    Green,
    Blue,
}

act score [tag ~ Tag] give Int
    pact
        vow result >= 1
{
    hold selected = 0
    flow tag
        | Red -> {
            selected = 1
        }
        | Green -> {
            selected = 2
        }
        | Blue -> {
            selected = 3
        }
    give selected
}
"""

WILDCARD_SOURCE = """realm tests.match.wildcard
shape Tag {
    Red,
    Green,
    Blue,
}

act score [tag ~ Tag] give Int
    pact
        vow result >= 10
{
    hold selected = 0
    flow tag
        | Red -> {
            selected = 10
        }
        | _ -> {
            selected = 20
        }
    give selected
}
"""

MISSING_ARM_SOURCE = """realm tests.match.missing
shape Tag {
    Red,
    Green,
    Blue,
}

act score [tag ~ Tag] give Int
    pact
        vow result >= 1
{
    hold selected = 0
    flow tag
        | Red -> {
            selected = 1
        }
        | Green -> {
            selected = 2
        }
    give selected
}
"""

BREACH_SOURCE = """realm tests.match.breach
shape Tag {
    Red,
    Green,
    Blue,
}

act score [tag ~ Tag] give Int
    pact
        vow result >= 0
{
    hold selected = 0
    flow tag
        | Red -> {
            selected = 1
        }
        | Green -> {
            selected = -1
        }
        | Blue -> {
            selected = 3
        }
    give selected
}
"""

PAYLOAD_SOURCE = """realm tests.match.payload
shape Res {
    Ok[v ~ Int],
    Err[e ~ Int],
}

act identity [x ~ Int] give Int
    pact
        vow result == x
{
    hold value = Ok[x]
    hold selected = 0
    flow value
        | Ok[v] -> {
            selected = v
        }
        | Err[e] -> {
            selected = e
        }
    give selected
}
"""

PAYLOAD_BREACH_SOURCE = PAYLOAD_SOURCE.replace(
    "selected = v",
    "selected = v + 1",
)

OUTER_ASSIGN_SOURCE = """realm tests.match.assignment
shape Tag {
    Red,
    Green,
    Blue,
}

act choose [tag ~ Tag] give Int
    pact
        vow result > 0
{
    hold selected = -1
    flow tag
        | Red -> {
            selected = 11
        }
        | Green -> {
            selected = 22
        }
        | Blue -> {
            selected = 33
        }
    give selected
}
"""

NESTED_MATCH_SOURCE = """realm tests.match.nested
shape Inner {
    Hot,
    Cold,
}
shape Outer {
    Wrap[value ~ Inner],
    Empty,
}

act score [outer ~ Outer] give Int
    pact
        vow result >= 0
{
    hold selected = 0
    flow outer
        | Wrap[inner] -> {
            flow inner
                | Hot -> {
                    selected = 1
                }
                | Cold -> {
                    selected = 2
                }
        }
        | Empty -> {
            selected = 3
        }
    give selected
}
"""


class MatchVerificationTests(unittest.TestCase):
    def verify(self, source):
        return verify_program(parse(source), 2)[0]

    def test_closed_shape_match_splits_all_variants_and_proves(self):
        report = self.verify(TAG_SOURCE)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        self.assertIn("case-split per varian", report.explanation)

    def test_non_exhaustive_shape_match_is_rejected_by_checker_before_dsa(self):
        program = parse(MISSING_ARM_SOURCE)
        checked = check(program)
        self.assertTrue(
            any("non-exhaustive match" in error for error in checked.errors),
            checked.errors,
        )
        with patch(
            "src.dsa.solver.SMTEncoder.verify",
            side_effect=AssertionError("DSA must not run after checker rejects match"),
        ):
            report = verify_program(program, 2)[0]
        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertEqual(report.solver, "checker-gate")

    def test_wildcard_proves_remaining_closed_shape_variants(self):
        report = self.verify(WILDCARD_SOURCE)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_breaching_match_arm_reports_the_variant_counterexample(self):
        report = self.verify(BREACH_SOURCE)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertEqual(report.counter_example["shape"], "Tag")
        self.assertEqual(report.counter_example["variant"], "Green")
        self.assertTrue(report.counter_examples)
        self.assertIn(
            "Green",
            [item.get("variant") for item in report.counter_examples],
        )

    def test_payload_binding_is_available_in_the_arm_symbolic_environment(self):
        report = self.verify(PAYLOAD_SOURCE)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_incorrect_payload_arm_breaches_with_concrete_payload_value(self):
        report = self.verify(PAYLOAD_BREACH_SOURCE)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertEqual(report.counter_example["variant"], "Ok")
        self.assertIn("v", report.counter_example.get("payload_bindings", {}))
        self.assertIsInstance(
            report.counter_example["payload_bindings"]["v"], int
        )

    def test_arm_assignment_updates_outer_hold_used_after_match(self):
        report = self.verify(OUTER_ASSIGN_SOURCE)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_nested_match_is_fail_closed_as_unknown(self):
        program = parse(NESTED_MATCH_SOURCE)
        self.assertEqual(check(program).errors, [])
        report = self.verify(NESTED_MATCH_SOURCE)
        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertIn("nested match", report.explanation)


if __name__ == "__main__":
    unittest.main()
