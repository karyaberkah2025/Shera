import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CURRENT_SPEC = ROOT / "spec" / "SHERA-SPEC-v0.1.2.md"


class SpecContractTests(unittest.TestCase):
    def test_exactly_one_current_canonical_spec_is_declared(self):
        # Engineering design documents may live beside the canonical language
        # specification. Only SHERA-SPEC*.md files participate in this check.
        files = sorted(path.name for path in (ROOT / "spec").glob("SHERA-SPEC*.md"))
        self.assertEqual(files, ["SHERA-SPEC-v0.1.2.md"])
        archived_spec = ROOT / "spec" / "archive" / "SHERA-SPEC-v0.1.1.md"
        self.assertTrue(archived_spec.is_file())
        self.assertIn("Kontrak Implementasi Kanonik v0.1.1", archived_spec.read_text(encoding="utf-8"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("spec/SHERA-SPEC-v0.1.2.md", readme)
        self.assertNotIn("binding v0.1.1 specification", readme)

    def test_benchmark_gate_uses_v012_as_canonical_and_v011_as_archive(self):
        bench = (ROOT / "src" / "cli" / "bench.py").read_text(encoding="utf-8")
        self.assertIn('out={"spec_version":"0.1.2"', bench)
        self.assertIn('ROOT/"spec"/"SHERA-SPEC-v0.1.2.md"', bench)
        self.assertIn('ROOT/"spec"/"archive"/"SHERA-SPEC-v0.1.1.md"', bench)
        self.assertNotIn('ROOT/"spec"/"SHERA-SPEC-v0.1.1.md"', bench)

    def test_grammar_file_is_exact_bab6_copy_of_current_spec(self):
        spec = CURRENT_SPEC.read_text(encoding="utf-8")
        grammar = (ROOT / "grammar" / "shera.ebnf").read_text(encoding="utf-8").rstrip("\n")
        self.assertIn(grammar, spec)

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
                self.assertIn(f"## {chapter}.", spec)
        honesty = (ROOT / "HONESTY.md").read_text(encoding="utf-8")
        self.assertIn("Mekanisme integritas ini mendeteksi inkonsistensi antara sumber daya dan artefak yang tercatat.", honesty)
        self.assertIn("tidak membuktikan identitas pembuat", honesty)
        self.assertIn("tanpa memperbarui ledger", honesty)
        self.assertIn("M6 — Repair Validation Rate", spec)
        self.assertIn("Tier 1 tidak boleh menampilkan", spec)
        self.assertIn("Tier 3 adalah tier verifikasi highest-effort", spec)
        self.assertNotIn("Tier 3 dan proof certificate yang diperiksa checker independen belum tersedia", spec)
        self.assertIn("### 11.1 Semantik verifikasi pola", spec)
        self.assertIn("### 15.2 Auto-Tier", spec)
        self.assertIn("partial correctness", spec)
        self.assertIn("BOUNDED=N", spec)
        self.assertIn("### 16.6 Closed-shape proof boundary", spec)
        self.assertIn("### 18.5 Konsistensi source–artifact", spec)
        self.assertIn("VIR (Verifiable Intermediate Representation)", spec)
        self.assertIn("source_files_hash", spec)
        self.assertIn("## 30. AUTOMATIC BUG DETECTION", spec)


if __name__ == "__main__":
    unittest.main()
