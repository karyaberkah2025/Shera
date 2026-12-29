import contextlib
import io
import json
import unittest

from src.cli.main import main


class AccessControlDogfoodingTests(unittest.TestCase):
    def invoke(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_three_file_project_links_and_runs_from_entry_cli(self):
        entry = "examples/access_control/main.sx"
        status, stdout, stderr = self.invoke(["check", entry])
        self.assertEqual(status, 0, stderr)
        checked = json.loads(stdout)
        self.assertEqual(
            checked["linked_realms"],
            [
                "examples.access_control.types",
                "examples.access_control.logic",
                "examples.access_control.main",
            ],
        )

        status, stdout, stderr = self.invoke(["run", entry])
        self.assertEqual(status, 0, stderr)
        result = json.loads(stdout)
        self.assertIs(result["result"], False)
        self.assertEqual(result["runtime_guards"], "ACTIVE")
        self.assertEqual(result["linked_realms"], checked["linked_realms"])

    def test_claim_that_every_role_can_access_admin_is_breached_for_user(self):
        status, stdout, stderr = self.invoke([
            "verify", "--tier=2", "examples/access_control/logic.sx"
        ])
        self.assertEqual(status, 4)
        reports = json.loads(stdout)
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["verdict"], "BREACH")
        counterexample = reports[0]["counter_example"] or {}
        self.assertEqual(counterexample.get("variant"), "User")


if __name__ == "__main__":
    unittest.main()
