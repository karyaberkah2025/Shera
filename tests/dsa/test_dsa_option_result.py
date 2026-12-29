import unittest

from src.dsa.solver import verify_program
from src.parser.parser import parse


class DSAOptionResultTests(unittest.TestCase):
    def verify(self, source):
        return verify_program(parse(source), 2)[0]

    def test_option_unwrap_or_is_proven_for_supported_instance(self):
        source = """realm tests.f2.option.unwrap
act unwrap_value [value ~ Option<Int>, fallback ~ Int] give Int
    pact
        vow result == unwrap_or[value, fallback]
{
    give unwrap_or[value, fallback]
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_map_inlines_total_callback_and_proves_tagged_option_result(self):
        source = """realm tests.f2.option.map
act increment [x ~ Int] give Int {
    give x + 1
}
act map_increment [value ~ Option<Int>] give Option<Int>
    pact
        vow result == map[value, increment]
{
    give map[value, increment]
}
"""
        reports = verify_program(parse(source), 2)
        report = next(item for item in reports if item.act == "map_increment")
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_option_exhaustive_match_is_proven(self):
        source = """realm tests.f2.option.match
act match_option [value ~ Option<Int>] give Int
    pact
        vow result == 0
{
    flow value | OptionSome[x] -> 0
        | OptionNone -> 0
    give 0
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_result_exhaustive_match_is_proven_for_int_payloads(self):
        source = """realm tests.f2.result.match
act match_result [value ~ Result<Int,Int>] give Int
    pact
        vow result == 0
{
    flow value | ResultOk[x] -> 0
        | ResultErr[e] -> 0
    give 0
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_result_with_text_payload_fails_closed_in_dsa(self):
        source = """realm tests.f2.result.text_unknown
act inspect [value ~ Result<Int,Text>] give Int {
    give 0
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "UNKNOWN", report.explanation)


if __name__ == "__main__":
    unittest.main()
