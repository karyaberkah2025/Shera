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

    def test_result_with_text_payload_is_proven_for_identity(self):
        source = """realm tests.e5.result.text
act inspect [value ~ Result<Int,Text>] give Result<Int,Text>
    pact
        vow result == value
{
    give value
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_option_text_unwrap_or_is_proven(self):
        source = """realm tests.e5.option.text
act read [value ~ Option<Text>, fallback ~ Text] give Text
    pact
        vow result == unwrap_or[value, fallback]
{
    give unwrap_or[value, fallback]
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_option_bool_unwrap_or_is_proven(self):
        source = """realm tests.e5.option.bool
act read [value ~ Option<Bool>, fallback ~ Bool] give Bool
    pact
        vow result == unwrap_or[value, fallback]
{
    give unwrap_or[value, fallback]
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_map_is_proven_independently_for_text_and_bool_instances(self):
        for item_type, callback_body in (("Text", "give x"), ("Bool", "give !x")):
            source = f"""realm tests.e5.option.map.{item_type.lower()}
act transform [x ~ {item_type}] give {item_type} {{
    {callback_body}
}}
act map_value [value ~ Option<{item_type}>] give Option<{item_type}>
    pact
        vow result == map[value, transform]
{{
    give map[value, transform]
}}
"""
            reports = verify_program(parse(source), 2)
            report = next(item for item in reports if item.act == "map_value")
            self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_result_int_text_safe_division_is_proven(self):
        source = """realm tests.e5.result.safe_div
act safe_div [a ~ Int, b ~ Int] give Result<Int,Text>
    pact
        ask b != 0
        vow result == flow b != 0 then ResultOk[a / b] else ResultErr["division by zero"]
{
    give flow b != 0 then ResultOk[a / b] else ResultErr["division by zero"]
}
"""
        report = self.verify(source)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)


if __name__ == "__main__":
    unittest.main()
