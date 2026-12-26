import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.lexer.lexer import Lexer, LexError
from src.parser.parser import parse, ParseError

class LexerParserTests(unittest.TestCase):
    def test_comments_strings_and_operators(self):
        tokens=Lexer('realm x -- comment\n--[[ block ]]\nact f [] give Text { give "a\\n\\\"b" }').tokenize()
        self.assertTrue(any(t.kind=='TEXT' and t.value=='a\n"b' for t in tokens))
    def test_parse_minimal_program(self):
        p=parse((ROOT/'examples/hello.sx').read_text())
        self.assertEqual(p.realm,'examples.hello')
        self.assertEqual(p.acts[0].name,'main')
    def test_parse_record_shape_seal_and_bring(self):
        src='''realm money.pricing
bring std.result
form Account { id ~ Text, balance ~ Int, }
shape Outcome { Paid, Rejected[reason ~ Text], }
seal LIMIT ~ Int = 100
act price [x ~ Int] give Int { give x }
'''
        p=parse(src)
        self.assertEqual(p.brings,['std.result'])
        self.assertEqual(p.forms[0].fields[1].name,'balance')
        self.assertEqual(p.shapes[0].variants[1][0],'Rejected')
        self.assertEqual(p.seals[0].name,'LIMIT')
    def test_parse_flow_expression(self):
        p=parse('realm x\nact f [a ~ Int, b ~ Int] give Int { give flow a > b then a else b }')
        self.assertEqual(p.acts[0].body[0].expr.kind,'ite')
    def test_assignment_is_not_in_v01_ebnf(self):
        src='realm x\nact f [x ~ Int] give Int { x = x + 1\n give x }'
        with self.assertRaises(ParseError): parse(src)
    def test_bond_declaration_is_missing_from_v01_ebnf(self):
        with self.assertRaises(ParseError): parse((ROOT/'tests/golden/bond_leak.sx').read_text())

if __name__=='__main__': unittest.main()
