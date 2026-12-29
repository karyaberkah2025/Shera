import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.cli.main import main
from src.dsa.solver import verify_program
from src.parser.parser import parse


INVARIANT_OK = """realm loops.invariant
act count_to_n [n ~ Int] give Int
    pact
        ask n >= 0
        vow result == n
{
    hold i = 0
    hold total = 0
    flow i < n {
        proof {
            assert i >= 0
            assert i <= n
            assert total == i
        }
        total = total + 1
        i = i + 1
    }
    give total
}
"""

INITIATION_BREACH = """realm loops.invariant
act bad_init [n ~ Int] give Int
    pact
        ask n >= 0
        vow result >= 0
{
    hold i = 0
    flow i < n {
        proof { assert i > 0 }
        i = i + 1
    }
    give i
}
"""

PRESERVATION_BREACH = """realm loops.invariant
act bad_step [n ~ Int] give Int
    pact
        ask n >= 0
        vow result <= n
{
    hold i = 0
    flow i < n {
        proof { assert i <= n }
        i = i + 2
    }
    give i
}
"""

POSTCONDITION_BREACH = INVARIANT_OK.replace(
    "vow result == n", "vow result == n + 1"
)

BOUNDED = """realm loops.bounded
act count_three [] give Int
    pact
        vow result == 3
{
    hold i = 0
    hold total = 0
    flow i < 3 {
        total = total + 1
        i = i + 1
    }
    give total
}
"""

UNSUPPORTED_DYNAMIC = """realm loops.unknown
act count_to_input [n ~ Int] give Int
    pact
        ask n >= 0
        vow result >= 0
{
    hold i = 0
    flow i < n {
        i = i + 1
    }
    give i
}
"""


class LoopVerificationAcceptanceTests(unittest.TestCase):
    def verify(self, source, tier=2):
        return verify_program(parse(source), tier)[0]

    def test_invariant_initiation_preservation_and_postcondition_are_proven(self):
        report = self.verify(INVARIANT_OK)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        self.assertEqual(report.proof_mode, "INVARIANT")
        self.assertEqual(report.proof_scope, "partial-correctness")
        phases = [item["phase"] for item in report.proof_obligations]
        self.assertEqual(phases.count("initiation"), 3)
        self.assertEqual(phases.count("preservation"), 3)
        self.assertEqual(phases.count("postcondition"), 1)
        self.assertTrue(all(item["verdict"] == "PROVEN" for item in report.proof_obligations))
        self.assertIn("termination is not proven", report.explanation)

    def test_invariant_initiation_failure_is_breach_with_counterexample(self):
        report = self.verify(INITIATION_BREACH)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertEqual(report.obligation, "loop invariant initiation")
        self.assertTrue(report.counter_example)
        self.assertEqual(report.proof_obligations[0]["phase"], "initiation")

    def test_invariant_preservation_failure_is_breach(self):
        report = self.verify(PRESERVATION_BREACH)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertEqual(report.obligation, "loop invariant preservation")
        self.assertEqual(
            [item["phase"] for item in report.proof_obligations],
            ["initiation", "preservation"],
        )
        self.assertEqual(report.proof_obligations[0]["verdict"], "PROVEN")
        self.assertEqual(report.proof_obligations[1]["verdict"], "BREACH")

    def test_postcondition_failure_is_breach_after_valid_initiation_and_preservation(self):
        report = self.verify(POSTCONDITION_BREACH)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertEqual(report.proof_mode, "INVARIANT")
        phases = [item["phase"] for item in report.proof_obligations]
        self.assertEqual(phases.count("initiation"), 3)
        self.assertEqual(phases.count("preservation"), 3)
        self.assertEqual(report.proof_obligations[-1]["phase"], "postcondition")
        self.assertEqual(report.proof_obligations[-1]["verdict"], "BREACH")

    def test_static_loop_unroll_is_labeled_in_manifest_as_bounded_n(self):
        report = self.verify(BOUNDED)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        self.assertEqual(report.proof_mode, "BOUNDED=3")
        self.assertEqual(report.proof_scope, "bounded-execution")
        self.assertIn("not an unbounded proof", report.explanation)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.sx").write_text(BOUNDED, encoding="utf-8")
            previous = os.getcwd()
            try:
                os.chdir(root)
                with patch("src.cli.main.project_files", return_value=[Path("main.sx")]):
                    stdout = io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        code = main(["build", "--tier=auto", "--strict"])
                self.assertEqual(code, 0, stdout.getvalue())
                manifest = json.loads(
                    (root / ".shera/build/manifest.json").read_text(encoding="utf-8")
                )
                self.assertEqual(manifest["loop_verification"][0]["mode"], "BOUNDED=3")
                self.assertEqual(
                    manifest["loop_verification"][0]["scope"], "bounded-execution"
                )
                self.assertEqual(
                    manifest["builds"][0]["reports"][0]["proof_mode"], "BOUNDED=3"
                )
            finally:
                os.chdir(previous)

    def test_dynamic_loop_without_invariant_is_fail_closed_unknown(self):
        report = self.verify(UNSUPPORTED_DYNAMIC)
        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertIn("statically determined trip count of at most 8", report.explanation)
        self.assertEqual(report.solver, "unavailable-or-unsupported")


if __name__ == "__main__":
    unittest.main()
