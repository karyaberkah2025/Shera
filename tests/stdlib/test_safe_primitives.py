import contextlib
import io
import json
import unittest

from src.cli.main import main


class SafePrimitivesTests(unittest.TestCase):
    def invoke(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_both_division_primitives_are_proven_at_tier2(self):
        status, stdout, stderr = self.invoke([
            "verify", "--tier=2", "stdlib/safe_primitives.sx"
        ])
        self.assertEqual(status, 0, stderr)
        reports = json.loads(stdout)
        self.assertEqual(
            {item["act"]: item["verdict"] for item in reports},
            {"safe_div": "PROVEN", "safe_div_exact": "PROVEN"},
        )

    def test_division_by_zero_is_rejected_by_runtime_pact_guard(self):
        status, stdout, stderr = self.invoke([
            "run", "stdlib/safe_primitives.sx",
            "--act", "safe_div", "--args", "[5,0]",
        ])
        self.assertEqual(status, 6)
        self.assertIn("runtime guard", stderr)

    def test_exact_division_rejects_non_exact_input_at_runtime(self):
        status, stdout, stderr = self.invoke([
            "run", "stdlib/safe_primitives.sx",
            "--act", "safe_div_exact", "--args", "[5,2]",
        ])
        self.assertEqual(status, 6)
        self.assertIn("runtime guard", stderr)


if __name__ == "__main__":
    unittest.main()
