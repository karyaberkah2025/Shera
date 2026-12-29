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

    def test_g1_negative_syntax_fixture_is_rejected_by_parser(self):
        with self.assertRaises(ParseError):
            parse((ROOT/'tests/parser/fixtures/g1_neg_syntax.sx.invalid').read_text(encoding="utf-8"))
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
    def test_assignment_and_bond_parse_under_v011(self):
        src = """realm x
bond Handle { path ~ Text, }
act f [] give Int {
    hold count = 1
    count = count + 1
    give count
}
"""
        p = parse(src)
        self.assertEqual(p.bonds[0].name, "Handle")
        self.assertEqual(p.acts[0].body[1].kind, "assign")

    def test_bounds_comparison_operators(self):
        src = """realm x
act f [n ~ Int] give Int
proof bounds { steps <= n, alloc = 0 }
{ give n }
"""
        p = parse(src)
        self.assertEqual([b.op for b in p.acts[0].proof_bounds], ["<=", "="])

    def test_flow_condition_identifier_before_block_is_not_form_literal(self):
        src = """realm x
act f [i ~ Int, n ~ Int] give Int {
    flow i < n { give i }
    give 0
}
"""
        p = parse(src)
        self.assertEqual(p.acts[0].body[0].kind, "loop")

    def test_reserved_words_are_allowed_in_dotted_realm_and_bring_paths(self):
        src = """realm syntax.result.bond
bring std.result
bring std.bond
act main [] give Int { give 0 }
"""
        p = parse(src)
        self.assertEqual(p.realm, "syntax.result.bond")
        self.assertEqual(p.brings, ["std.result", "std.bond"])

    def test_parse_shape_variant_constructor_and_payload_patterns(self):
        src="""realm variants.syntax
shape Outcome { Paid, Rejected[reason ~ Text] }
act rejected [] give Outcome { give Rejected["bad"] }
act inspect [outcome ~ Outcome] give Int {
    flow outcome
        | Paid -> { give 1 }
        | Rejected[reason] -> { give reason.len }
}
"""
        p=parse(src)
        constructor=p.acts[0].body[0].expr
        self.assertEqual(constructor.kind,"call")
        self.assertEqual(constructor.children[0].value,"Rejected")
        self.assertEqual(p.acts[1].body[0].arms[1][0].kind,"variant")
        self.assertEqual(p.acts[1].body[0].arms[1][0].children[0].kind,"binding")

    def test_duplicate_form_literal_field_is_rejected(self):
        src="""realm forms.duplicate_literal
form Account { id ~ Int, name ~ Text }
act main [] give Account {
    give Account { id = 1, id = 2, name = "Ada" }
}
"""
        with self.assertRaisesRegex(ParseError,"duplicate form literal field id"):
            parse(src)

if __name__=='__main__': unittest.main()
