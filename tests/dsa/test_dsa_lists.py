import unittest

from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.parser.parser import parse


SAFE_GET = """realm tests.f2.list.safe
act safe_get [items ~ List<Int>, i ~ Int] give Int
    pact
        ask i >= 0
        ask i < items.len
        vow result == items[i]
{
    give items[i]
}
"""

AT_END = """realm tests.f2.list.at_end
act get_at_end [items ~ List<Int>, i ~ Int] give Int
    pact
        ask i == items.len
        vow result == items[i]
{
    give items[i]
}
"""

UNCHECKED = """realm tests.f2.list.unchecked
act get_unchecked [items ~ List<Int>, i ~ Int] give Int
    pact
        vow result == result
{
    give items[i]
}
"""


class DSAListVerificationTests(unittest.TestCase):
    def verify(self, source):
        return verify_program(parse(source), 2)[0]

    def test_guarded_safe_get_is_proven(self):
        report = self.verify(SAFE_GET)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        self.assertEqual(Interpreter(parse(SAFE_GET)).call("safe_get", [[10, 20, 30], 1]), 20)

    def test_index_equal_to_length_breaches_with_concrete_counterexample(self):
        report = self.verify(AT_END)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        cx = report.counter_example or {}
        self.assertEqual(cx.get("index"), cx.get("list_length"))
        self.assertIsInstance(cx.get("index"), int)
        self.assertIsInstance(cx.get("list_length"), int)

    def test_unchecked_index_breaches_even_with_unrelated_tautological_vow(self):
        report = self.verify(UNCHECKED)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertIn("index", report.obligation or "")

    def test_dsa_out_of_bounds_counterexample_replays_as_runtime_guard(self):
        report = self.verify(AT_END)
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        cx = report.counter_example or {}
        length = cx["list_length"]
        index = cx["index"]
        self.assertGreaterEqual(length, 0)
        with self.assertRaisesRegex(RuntimeGuardError, "list index out of bounds"):
            Interpreter(parse(AT_END)).call("get_at_end", [list(range(length)), index])

    def test_unsupported_list_element_type_fails_closed(self):
        source = """realm tests.f2.list.unsupported
act get [items ~ List<Int8>, i ~ Int] give Int8 {
    give items[i]
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "UNKNOWN", report.explanation)


if __name__ == "__main__":
    unittest.main()
