import json, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.parser.parser import parse
from src.ledger.ledger import Ledger, collect_entries
from src.interp.interpreter import Interpreter, RuntimeGuardError, run_program

class LedgerInterpreterTests(unittest.TestCase):
    def test_critical_assumption_fails_production_audit(self):
        p=parse((ROOT/'tests/golden/ledger_bad.sx').read_text())
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/'ledger.json'); l.write(collect_entries([p]))
            self.assertEqual(l.audit('production')['verdict'],'FAIL')
    def test_foreign_without_guards_fails(self):
        p=parse('realm x\nact f [] give Int foreign "host" { give 1 }')
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/'ledger.json'); l.write(collect_entries([p]))
            self.assertEqual(l.audit('production')['verdict'],'FAIL')
    def test_hello_interpreter(self):
        p=parse((ROOT/'examples/hello.sx').read_text())
        self.assertEqual(run_program(p),'Hello, Shera!')
    def test_diskon_interpreter(self):
        p=parse((ROOT/'examples/diskon.sx').read_text())
        self.assertEqual(Interpreter(p).call('diskon',[1200]),1100)
    def test_runtime_ask_guard(self):
        p=parse((ROOT/'examples/safe_div.sx').read_text())
        with self.assertRaises(RuntimeGuardError): Interpreter(p).call('safe_div',[4,0])
    def test_runtime_vow_guard_catches_overflow(self):
        p=parse((ROOT/'examples/inc_overflow.sx').read_text())
        with self.assertRaises(RuntimeGuardError): Interpreter(p).call('inc',[127])
    def test_int8_wraps_intermediate_arithmetic_before_comparison(self):
        p=parse("""realm runtime
act wraps [x ~ Int8] give Bool {
    give x + 1 > x
}""")
        interpreter=Interpreter(p)
        self.assertFalse(interpreter.call('wraps',[127]))
        self.assertTrue(interpreter.call('wraps',[126]))
    def test_int8_unary_negation_uses_twos_complement_wrapping(self):
        p=parse("""realm runtime
act negates [x ~ Int8] give Bool {
    give -x > 0
}""")
        interpreter=Interpreter(p)
        self.assertFalse(interpreter.call('negates',[-128]))
        self.assertTrue(interpreter.call('negates',[-1]))
    def test_match_expression_arm_does_not_terminate_act(self):
        p=parse("""realm runtime
act after_match [x ~ Int] give Int {
    flow x
        | 1 -> 7
        | _ -> 8
    give 42
}""")
        self.assertEqual(Interpreter(p).call('after_match',[1]),42)
        self.assertEqual(Interpreter(p).call('after_match',[2]),42)

if __name__=='__main__': unittest.main()
