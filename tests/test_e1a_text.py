import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from src.parser.parser import parse
from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter, RuntimeGuardError


def verify(source):
    program=parse(source)
    return program,verify_program(program,2)[0]


def quote_text(value):
    return (
        '"' + value.replace("\\", "\\\\").replace('"', '\\"')
        .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + '"'
    )


class E1ATextSequenceTests(unittest.TestCase):
    def test_text_length_is_proven_nonnegative(self):
        _,report=verify('''realm e1a.length
act prove_len [t ~ Text] give Bool
    pact
        vow t.len >= 0
{
    give true
}''')
        self.assertEqual(report.verdict,"PROVEN",report.explanation)

    def test_equal_fixed_text_parameters_are_proven_equal(self):
        _,report=verify('''realm e1a.equal
act prove_eq [t1 ~ Text, t2 ~ Text] give Bool
    pact
        ask t1 == "A"
        ask t2 == "A"
        vow t1 == t2
{
    give true
}''')
        self.assertEqual(report.verdict,"PROVEN",report.explanation)

    def test_contains_breach_reports_concrete_fixed_text_counterexample(self):
        _,report=verify('''realm e1a.contains.breach
act breach_contains [t ~ Text] give Bool
    pact
        ask t == "Hello"
        vow t.contains["World"]
{
    give true
}''')
        self.assertEqual(report.verdict,"BREACH",report.explanation)
        self.assertEqual(report.counter_example.get("t"),"Hello")

    def test_unsupported_regex_never_becomes_proven(self):
        _,report=verify('''realm e1a.unknown
act unsupported_regex [t ~ Text] give Bool
    pact
        vow t.matches["H.*"]
{
    give true
}''')
        self.assertEqual(report.verdict,"UNKNOWN",report.explanation)
        self.assertIn("type-check failed before DSA",report.explanation)

    def test_unconstrained_text_counterexample_fails_closed_to_unknown(self):
        _,report=verify('''realm e1a.unconstrained
act unconstrained_text [t ~ Text] give Bool
    pact
        vow t == "A"
{
    give true
}''')
        self.assertEqual(report.verdict,"UNKNOWN",report.explanation)
        self.assertIsNone(report.counter_example)

    def test_utf8_byte_length_matches_interpreter_and_z3(self):
        values=["","A","é","🙂","Aé🙂","你好","line\nnext"]
        for value in values:
            expected=len(value.encode("utf-8"))
            source=f'''realm e1a.parity
act get_len [t ~ Text] give Int
    pact
        ask t == {quote_text(value)}
        vow result == {expected}
{{
    give t.len
}}'''
            program,report=verify(source)
            self.assertEqual(report.verdict,"PROVEN",f"{value!r}: {report.explanation}")
            actual=Interpreter(program).call("get_len",[value])
            self.assertEqual(actual,expected,f"{value!r}: interpreter byte length")

    def test_text_concatenation_uses_byte_sequence_semantics(self):
        _,report=verify('''realm e1a.concat
act concat_text [t ~ Text] give Text
    pact
        ask t == "A"
        vow result == t + "🙂"
{
    give t + "🙂"
}''')
        self.assertEqual(report.verdict,"PROVEN",report.explanation)

    def test_contains_proves_present_utf8_subsequence(self):
        _,report=verify('''realm e1a.contains
act prove_contains [t ~ Text] give Bool
    pact
        ask t == "Hello World"
        vow t.contains["World"]
{
    give true
}''')
        self.assertEqual(report.verdict,"PROVEN",report.explanation)

    def test_text_inside_form_aggregate_remains_unknown_until_e4(self):
        _,report=verify('''realm e1a.aggregate
form Label {
    value ~ Text
}
act aggregate_text [label ~ Label] give Bool
    pact
        vow label.value.len >= 0
{
    give true
}''')
        self.assertEqual(report.verdict,"UNKNOWN",report.explanation)
        self.assertIn("deferred to E4",report.explanation)

    def test_runtime_rejects_non_utf8_surrogate_text(self):
        program=parse('''realm e1a.invalid_utf8
act get_len [t ~ Text] give Int
{
    give t.len
}''')
        with self.assertRaisesRegex(RuntimeGuardError,"valid UTF-8"):
            Interpreter(program).call("get_len",["\ud800"])

    def test_runtime_rejects_non_utf8_surrogate_literal(self):
        program=parse('''realm e1a.invalid_literal
act invalid_literal [] give Int
{
    give "x\ud800"
}''')
        with self.assertRaisesRegex(RuntimeGuardError,"valid UTF-8"):
            Interpreter(program).call("invalid_literal",[])


if __name__=="__main__":
    unittest.main()
