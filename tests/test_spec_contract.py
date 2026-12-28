import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class SpecContractTests(unittest.TestCase):
    def test_only_canonical_spec_is_present(self):
        files = sorted(path.name for path in (ROOT / "spec").glob("*.md"))
        self.assertEqual(files, ["SHERA-SPEC-v0.1.1.md"])

    def test_grammar_file_is_exact_bab6_copy(self):
        spec = (ROOT / "spec" / "SHERA-SPEC-v0.1.1.md").read_text(encoding="utf-8")
        match = re.search(r"## 6\. GRAMMAR EBNF v0\.1\.1.*?```ebnf\n(.*?)\n```", spec, re.S)
        self.assertIsNotNone(match)
        grammar = (ROOT / "grammar" / "shera.ebnf").read_text(encoding="utf-8").rstrip("\n")
        self.assertEqual(grammar, match.group(1))

    def test_spec_snapshot_contains_all_contract_chapters(self):
        spec = (ROOT / "spec" / "SHERA-SPEC-v0.1.1.md").read_text(encoding="utf-8")
        for chapter in range(30):
            if chapter == 29:
                self.assertIn("## 29. LAMPIRAN", spec)
            elif chapter == 0:
                self.assertIn("## 0. ATURAN BACA", spec)
            else:
                self.assertRegex(spec, rf"(?m)^## {chapter}\.")

if __name__ == "__main__":
    unittest.main()
