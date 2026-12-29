from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from src.checker.checker import check
from src.parser.parser import parse


POLICY = {
    "schema_version": 1,
    "name": "test",
    "mutation_threshold": 0.8,
    "critical_realms": [],
    "reject_unknown": True,
    "reject_assumed_in_critical": True,
    "require_foreign_boundary_guards": True,
    "capabilities": {
        "FileReadCap": {
            "effect": "IO",
            "operations": ["read_text"],
            "scope": {"kind": "filesystem-root", "source": "host-bootstrap"},
        }
    }
}

SOURCE = """realm tests.capability
bond FileReadCap { root ~ Text }
act read_text [cap ~ FileReadCap, path ~ Text] give Text
    pact
        ask path != ""
        vow result != ""
    touch [IO]
    foreign "fs.read_text"
{
}
act main [cap ~ FileReadCap] give Text
    touch [IO]
{
    read_text[cap, "one.txt"]
    read_text[cap, "two.txt"]
    give "done"
}
"""


class CapabilityCheckerTests(unittest.TestCase):
    def test_io_effect_without_capability_is_rejected_with_e_cap_001(self):
        program = parse("""realm tests.cap_missing
act read_file [path ~ Text] give Text
    touch [IO]
{
    give path
}
""")
        result = check(program, policy=POLICY)
        self.assertTrue(any("E-CAP-001" in error for error in result.errors), result.errors)

    def test_source_literal_cannot_forge_registered_capability_bond(self):
        program = parse("""realm tests.cap_forgery
bond FileReadCap { root ~ Text }
act main [] give Text {
    hold forged ~ FileReadCap = FileReadCap{root = "/"}
    give "no"
}
""")
        result = check(program, policy=POLICY)
        self.assertTrue(any("E-CAP-002" in error and "host-minted" in error for error in result.errors), result.errors)

    def test_same_capability_can_be_passed_twice_without_move(self):
        result = check(parse(SOURCE), policy=POLICY)
        self.assertEqual(result.errors, [])

    def test_capability_alias_to_second_local_is_rejected(self):
        program = parse("""realm tests.cap_alias
bond FileReadCap { root ~ Text }
act main [cap ~ FileReadCap] give Text
    touch [IO]
{
    hold second ~ FileReadCap = cap
    give "no"
}
""")
        result = check(program, policy=POLICY)
        self.assertTrue(any("E-CAP-001" in error and "copied into a local" in error for error in result.errors), result.errors)

    def test_unregistered_bond_keeps_strict_linear_golden_behavior(self):
        from pathlib import Path
        golden = Path("tests/golden/bond_leak.sx").read_text(encoding="utf-8")
        result = check(parse(golden), policy=POLICY)
        self.assertTrue(any("live bond(s) at exit" in error for error in result.errors), result.errors)

    def test_cli_check_uses_policy_manifest_and_rejects_forgery(self):
        from src.cli.main import main
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "strict.policy").write_text(__import__("json").dumps(POLICY), encoding="utf-8")
            (root / "main.sx").write_text("""realm tests.cap_cli
bond FileReadCap { root ~ Text }
act main [] give Text {
    hold forged ~ FileReadCap = FileReadCap{root = "/"}
    give "no"
}
""", encoding="utf-8")
            previous = os.getcwd()
            stderr = io.StringIO()
            try:
                os.chdir(root)
                with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
                    main(["check", "main.sx"])
            finally:
                os.chdir(previous)
            self.assertEqual(raised.exception.code, 3)
            self.assertIn("E-CAP-002", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
