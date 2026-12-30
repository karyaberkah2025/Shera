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
            "foreign_binding": "fs.read_text",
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
    def test_registered_foreign_io_without_matching_capability_is_rejected(self):
        program = parse("""realm tests.cap_missing
bond FileReadCap { root ~ Text }
act read_file [path ~ Text] give Text
    pact
        ask path != ""
        vow result != ""
    touch [IO]
    foreign "fs.read_text"
{
}
""")
        result = check(program, policy=POLICY)
        self.assertTrue(any("E-CAP-001" in error and "FileReadCap" in error for error in result.errors), result.errors)

    def test_same_io_effect_uses_the_capability_bound_to_each_foreign_operation(self):
        policy = {
            **POLICY,
            "capabilities": {
                **POLICY["capabilities"],
                "FileWriteCap": {
                    "effect": "IO",
                    "operations": ["write_text"],
                    "foreign_binding": "fs.write_text",
                    "scope": {"kind": "filesystem-root", "source": "host-bootstrap"},
                },
            },
        }
        program = parse("""realm tests.cap_read_write
bond FileReadCap { root ~ Text }
bond FileWriteCap { root ~ Text }
act read_text [read_cap ~ FileReadCap, path ~ Text] give Text
    pact
        ask path != ""
        vow result != ""
    touch [IO]
    foreign "fs.read_text"
{
}
act write_text [write_cap ~ FileWriteCap, path ~ Text, content ~ Text] give Bool
    pact
        ask path != ""
        vow result == true
    touch [IO]
    foreign "fs.write_text"
{
}
act main [read_cap ~ FileReadCap, write_cap ~ FileWriteCap] give Bool
    touch [IO]
{
    hold source = read_text[read_cap, "one.txt"]
    give write_text[write_cap, "copy.txt", source]
}
""")
        result = check(program, policy=policy)
        self.assertEqual(result.errors, [])

    def test_write_foreign_binding_rejects_read_capability_substitution(self):
        policy = {
            **POLICY,
            "capabilities": {
                **POLICY["capabilities"],
                "FileWriteCap": {
                    "effect": "IO",
                    "operations": ["write_text"],
                    "foreign_binding": "fs.write_text",
                    "scope": {"kind": "filesystem-root", "source": "host-bootstrap"},
                },
            },
        }
        program = parse("""realm tests.cap_wrong_write_cap
bond FileReadCap { root ~ Text }
bond FileWriteCap { root ~ Text }
act write_text [cap ~ FileReadCap, path ~ Text, content ~ Text] give Bool
    pact
        ask path != ""
        vow result == true
    touch [IO]
    foreign "fs.write_text"
{
}
""")
        result = check(program, policy=policy)
        self.assertTrue(any("FileWriteCap" in error and "fs.write_text" in error for error in result.errors), result.errors)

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
