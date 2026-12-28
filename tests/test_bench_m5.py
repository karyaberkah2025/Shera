"""M5 must fail closed when any source file is skipped by the trust inventory."""
import unittest

from src.cli.bench import m5_gate_status


class M5GateTests(unittest.TestCase):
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
