from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.cli.main import main
from src.checker.checker import check
from src.parser.parser import parse


SOURCE = """realm dx
/// Adds two non-negative integers.
act add[a~Int,b~Int]give Int
pact
ask a>=0
vow result>=a
{
give a+b
}
"""

GOLDEN = """realm dx

/// Adds two non-negative integers.
act add[a ~ Int, b ~ Int] give Int
pact
  ask a >= 0
  vow result >= a
{
  give a + b
}
"""


class E6DeveloperExperienceTests(unittest.TestCase):
    def test_fmt_matches_golden_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "messy.sx"
            path.write_text(SOURCE, encoding="utf-8")
            self.assertEqual(main(["fmt", str(path)]), 0)
            self.assertEqual(path.read_text(encoding="utf-8"), GOLDEN)
            first = path.read_text(encoding="utf-8")
            self.assertEqual(main(["fmt", str(path)]), 0)
            self.assertEqual(path.read_text(encoding="utf-8"), first)
            self.assertEqual(main(["fmt", "--check", str(path)]), 0)

    def test_doc_extracts_act_contract_and_doc_comment(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "documented.sx"
            path.write_text(SOURCE, encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["doc", str(path)]), 0)
            payload = json.loads(output.getvalue())
            self.assertEqual(len(payload), 1)
            self.assertEqual(payload[0]["name"], "add")
            self.assertEqual(payload[0]["params"], [
                {"name": "a", "type": "Int"},
                {"name": "b", "type": "Int"},
            ])
            self.assertEqual(payload[0]["pact"], {
                "ask": ["a >= 0"],
                "vow": ["result >= a"],
            })
            self.assertEqual(payload[0]["doc_string"], "Adds two non-negative integers.")

    def test_missing_trait_diagnostic_has_location_reason_and_hint(self):
        source = """realm diagnostics
act less[T~Eq][a~T,b~T]give Bool {
give a<b
}
"""
        result = check(parse(source))
        message = "\n".join(result.errors)
        self.assertIn("3:6", message)
        self.assertIn("requires trait Ord", message)
        self.assertTrue("saran" in message.lower() or "hint" in message.lower())
        self.assertIn("T ~ Ord", message)


if __name__ == "__main__":
    unittest.main()
