import contextlib
import io
import json
import unittest

from src.cli.main import main


class RealWorldModuleDemoTests(unittest.TestCase):
    def invoke(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_entry_resolves_three_realms_and_runs_imported_act(self):
        entry = "examples/real_world_demo/main.sx"
        status, stdout, stderr = self.invoke(["check", entry])
        self.assertEqual(status, 0, stderr)
        checked = json.loads(stdout)
        self.assertEqual(
            checked["linked_realms"],
            [
                "examples.real_world_demo.types",
                "examples.real_world_demo.logic",
                "examples.real_world_demo.main",
            ],
        )

        status, stdout, stderr = self.invoke([
            "run", "--tier=1", entry,
            "--act", "discounted_total",
            "--args", "[10000,15]",
        ])
        self.assertEqual(status, 0, stderr)
        result = json.loads(stdout)
        self.assertEqual(result["result"], 8500)
        self.assertEqual(result["runtime_guards"], "ACTIVE")
        self.assertEqual(result["linked_realms"], checked["linked_realms"])

    def test_proof_bearing_demo_modules_are_proven_at_tier2(self):
        for relative in (
            "examples/real_world_demo/types.sx",
            "examples/real_world_demo/logic.sx",
        ):
            with self.subTest(path=relative):
                status, stdout, stderr = self.invoke(["verify", "--tier=2", relative])
                self.assertEqual(status, 0, stderr)
                reports = json.loads(stdout)
                self.assertTrue(reports, "proof-bearing module must not pass vacuously")
                self.assertTrue(
                    all(item["verdict"] == "PROVEN" for item in reports),
                    reports,
                )

    def test_entry_verification_includes_the_imported_logic_act(self):
        status, stdout, stderr = self.invoke([
            "verify", "--tier=2", "examples/real_world_demo/main.sx"
        ])
        self.assertEqual(status, 0, stderr)
        reports = json.loads(stdout)
        self.assertEqual([item["act"] for item in reports], ["discounted_total"])
        self.assertEqual(reports[0]["verdict"], "PROVEN")

        status, stdout, stderr = self.invoke([
            "check", "examples/real_world_demo/main.sx"
        ])
        self.assertEqual(status, 0, stderr)
        self.assertIn("examples.real_world_demo.logic", stdout)


if __name__ == "__main__":
    unittest.main()
