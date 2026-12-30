import unittest

from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter
from src.parser.parser import parse


SOURCE = """realm tests.f2.differential
act increment [x ~ Int] give Int {
    give x + 1
}
act map_some [] give Option<Int>
    pact
        vow result == OptionSome[42]
{
    give map[OptionSome[41], increment]
}
act map_none [] give Option<Int>
    pact
        vow result == OptionNone
{
    give map[OptionNone, increment]
}
act first [items ~ List<Int>] give Int
    pact
        ask items.len > 0
        vow result == items[0]
{
    give items[0]
}
act read_result [value ~ Result<Int,Int>] give Int
    pact
        vow result == 0
{
    flow value | ResultOk[x] -> 0
        | ResultErr[e] -> 0
    give 0
}
"""


class F2DBoundedDifferentialTests(unittest.TestCase):
    def setUp(self):
        self.program = parse(SOURCE)
        self.interpreter = Interpreter(self.program)
        self.reports = {report.act: report for report in verify_program(self.program, 2)}

    def assert_proven(self, act_name):
        report = self.reports[act_name]
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        return report

    def test_option_map_some_has_matching_interpreter_and_dsa_result(self):
        report = self.assert_proven("map_some")
        actual = self.interpreter.call("map_some", [])
        expected = {"tag": "OptionSome", "values": [42]}
        self.assertEqual(actual, expected)
        print({"f2d_fixture": "map_some", "dsa": report.verdict, "interpreter": actual})

    def test_option_map_none_preserves_none_and_matches_dsa(self):
        report = self.assert_proven("map_none")
        actual = self.interpreter.call("map_none", [])
        expected = {"tag": "OptionNone", "values": []}
        self.assertEqual(actual, expected)
        print({"f2d_fixture": "map_none", "dsa": report.verdict, "interpreter": actual})

    def test_list_int_index_proof_matches_interpreter(self):
        report = self.assert_proven("first")
        actual = self.interpreter.call("first", [[13, 7]])
        self.assertEqual(actual, 13)
        print({"f2d_fixture": "list_first", "dsa": report.verdict, "interpreter": actual})

    def test_result_int_match_proof_matches_both_runtime_variants(self):
        report = self.assert_proven("read_result")
        ok = self.interpreter.call("read_result", [{"tag": "ResultOk", "values": [7]}])
        err = self.interpreter.call("read_result", [{"tag": "ResultErr", "values": [9]}])
        self.assertEqual(ok, 0)
        self.assertEqual(err, 0)
        print({
            "f2d_fixture": "result_exhaustive_match",
            "dsa": report.verdict,
            "interpreter_ok": ok,
            "interpreter_err": err,
        })

    def test_unsupported_payloads_used_by_pact_fail_closed(self):
        source = """realm tests.f2d.unsupported
act option_text [value ~ Option<Text>] give Bool
    pact
        vow result == false
{
    hold output ~ Bool = false
    flow value | OptionSome[text] -> {
            output = text == "yes"
        }
        | OptionNone -> {
            output = false
        }
    give output
}
act result_text [value ~ Result<Int,Text>] give Bool
    pact
        vow result == false
{
    hold output ~ Bool = false
    flow value | ResultOk[code] -> {
            output = false
        }
        | ResultErr[message] -> {
            output = message == "bad"
        }
    give output
}
act list_text [items ~ List<Text>] give Bool
    pact
        vow result == false
{
    give items[0] == "yes"
}
"""
        program = parse(source)
        reports = {report.act: report for report in verify_program(program, 2)}
        interpreter = Interpreter(program)
        runtime_cases = {
            "option_text": interpreter.call("option_text", [{"tag": "OptionSome", "values": ["no"]}]),
            "result_text": interpreter.call("result_text", [{"tag": "ResultErr", "values": ["other"]}]),
            "list_text": interpreter.call("list_text", [["no"]]),
        }
        self.assertEqual(runtime_cases, {
            "option_text": False,
            "result_text": False,
            "list_text": False,
        })
        for name in ("option_text", "result_text", "list_text"):
            with self.subTest(act=name):
                report = reports[name]
                self.assertEqual(report.verdict, "UNKNOWN", report.explanation)
                self.assertNotIn("act has no vow", report.explanation or "")
                if name == "list_text":
                    self.assertTrue(
                        any(
                            marker in (report.explanation or "").lower()
                            for marker in ("unsupported", "outside", "closed shape")
                        ),
                        report.explanation,
                    )
                else:
                    self.assertIn("jalur", (report.explanation or "").lower())
                print({
                    "f2d_fixture": name,
                    "dsa": report.verdict,
                    "interpreter": runtime_cases[name],
                    "reason": report.explanation,
                })


if __name__ == "__main__":
    unittest.main()
