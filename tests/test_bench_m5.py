"""M5 must fail closed when any source file is skipped by the trust inventory."""
import unittest

from src.cli.bench import M5_SOURCE_ROOTS, m5_gate_status, m5_source_paths


class M5GateTests(unittest.TestCase):
    def test_inventory_includes_all_g2_dsa_source_fixtures(self):
        paths={path.relative_to(__import__("src.cli.bench",fromlist=["ROOT"]).ROOT).as_posix()
               for path in m5_source_paths()}
        expected={
            "tests/dsa/fixtures/g2_duplicate_seal.sx",
            "tests/dsa/fixtures/g2_foreign.sx",
            "tests/dsa/fixtures/g2_invalid_types.sx",
            "tests/dsa/fixtures/g2_seal_shadow.sx",
        }
        self.assertTrue(expected.issubset(paths))
        self.assertIn("tests/dsa/fixtures",M5_SOURCE_ROOTS)

    def test_clean_complete_inventory_passes(self):
        self.assertEqual(m5_gate_status([],17,17,{}),"PASS")

    def test_any_unparseable_source_fails_even_if_recorded_counts_match(self):
        skipped=[{"file":"examples/broken.sx","reason":"parse error"}]
        self.assertEqual(m5_gate_status(skipped,17,17,{}),"FAIL")

    def test_missing_or_extra_ledger_entries_fail(self):
        self.assertEqual(m5_gate_status([],17,16,{}),"FAIL")
        self.assertEqual(m5_gate_status([],17,18,{}),"FAIL")

    def test_per_kind_mismatch_fails(self):
        mismatches={"unknown":{"expected":1,"actual":0}}
        self.assertEqual(m5_gate_status([],17,17,mismatches),"FAIL")


if __name__ == "__main__":
    unittest.main()
