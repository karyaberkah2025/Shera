import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CURRENT_SPEC = ROOT / "spec" / "SHERA-SPEC-v0.1.2.md"


class SpecContractTests(unittest.TestCase):
    def test_exactly_one_current_canonical_spec_is_declared(self):
        files = sorted(path.name for path in (ROOT / "spec").glob("*.md"))
        self.assertEqual(files, ["SHERA-SPEC-v0.1.1.md", "SHERA-SPEC-v0.1.2.md"])
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("spec/SHERA-SPEC-v0.1.2.md", readme)
        self.assertNotIn("binding v0.1.1 specification", readme)

    def test_grammar_file_is_exact_bab6_copy_of_current_spec(self):
        spec = CURRENT_SPEC.read_text(encoding="utf-8")
        fence = "'''"
        match = re.search(
            r"## 6[.] GRAMMAR EBNF v0[.]1[.]1.*?" + fence + r"ebnf\n(.*?)\n" + fence,
            spec,
            re.S,
        )
        self.assertIsNotNone(match)
        grammar = (ROOT / "grammar" / "shera.ebnf").read_text(encoding="utf-8").rstrip("\n")
        self.assertEqual(grammar, match.group(1))

    def test_current_spec_contains_abdr_contract(self):
        spec = CURRENT_SPEC.read_text(encoding="utf-8")
        for chapter in range(31):
            if chapter == 29:
                self.assertIn("## 29. LAMPIRAN", spec)
            elif chapter == 0:
                self.assertIn("## 0. ATURAN BACA", spec)
            elif chapter == 30:
                self.assertIn("## 30. AUTOMATIC BUG DETECTION", spec)
            else:
                self.assertRegex(spec, rf"(?m)^## {chapter}[.]")
        self.assertIn("M6 — Repair Validation Rate", spec)
        self.assertIn("Tier 1 tidak boleh menampilkan", spec)


if __name__ == "__main__":
    unittest.main()
