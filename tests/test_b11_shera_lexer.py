from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.checker.checker import check
from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter
from src.lower.lower import lower_act
from src.parser.parser import parse


LEXER_PATH = Path(__file__).resolve().parents[1] / "examples" / "compiler" / "lexer.sx"
SAMPLE = "act main [] give Int { hold x = 1; give x }"
EXPECTED = [
    ("KEYWORD", "act"),
    ("IDENT", "main"),
    ("LBRACKET", "["),
    ("RBRACKET", "]"),
    ("KEYWORD", "give"),
    ("IDENT", "Int"),
    ("LBRACE", "{"),
    ("KEYWORD", "hold"),
    ("IDENT", "x"),
    ("EQUAL", "="),
    ("NUMBER", "1"),
    ("SEMICOLON", ";"),
    ("KEYWORD", "give"),
    ("IDENT", "x"),
    ("RBRACE", "}"),
]
EXPECTED_COLUMNS = [1, 5, 10, 11, 13, 18, 22, 24, 29, 31, 33, 34, 36, 41, 43]


class B11SheraLexerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = parse(LEXER_PATH.read_text(encoding="utf-8"))
        checked = check(cls.program)
        if checked.errors:
            raise AssertionError("B11 Shera lexer must type-check: " + "; ".join(checked.errors))

    def tokenize(self, source):
        return Interpreter(self.program).call("tokenize", [source])

    def test_sample_act_token_stream_is_exact(self):
        tokens = self.tokenize(SAMPLE)
        actual = [(item["kind"], item["value"]) for item in tokens]
        self.assertEqual(len(tokens), 15)
        self.assertEqual(actual, EXPECTED)
        self.assertEqual([item["line"] for item in tokens], [1] * 15)
        self.assertEqual([item["col"] for item in tokens], EXPECTED_COLUMNS)
        print("B11 SAMPLE TOKENS: " + json.dumps(actual, ensure_ascii=False))
        print("B11 SAMPLE TOKEN COUNT: 15; kinds, values, line and columns PASS")

    def test_invalid_numeric_identifier_and_unterminated_string(self):
        numeric = self.tokenize("act 123invalid")
        self.assertEqual(
            [(item["kind"], item["value"]) for item in numeric],
            [("KEYWORD", "act"), ("ERROR", "123invalid")],
        )
        unterminated = self.tokenize('act "unterminated')
        self.assertEqual(
            [(item["kind"], item["value"]) for item in unterminated],
            [("KEYWORD", "act"), ("ERROR", '"unterminated')],
        )
        print("B11 NEGATIVE PASS: numeric identifier and unterminated string emit ERROR")

    def test_columns_advance_by_utf8_codepoint_not_byte(self):
        tokens = self.tokenize("é act")
        self.assertEqual(tokens[0]["kind"], "ERROR")
        self.assertEqual(tokens[0]["value"], "é")
        self.assertEqual(tokens[0]["col"], 1)
        self.assertEqual(tokens[1]["value"], "act")
        self.assertEqual(tokens[1]["col"], 3)

        after_string = self.tokenize('"é" act')
        self.assertEqual(after_string[0]["kind"], "STRING")
        self.assertEqual(after_string[0]["value"], "é")
        self.assertEqual(after_string[1]["value"], "act")
        self.assertEqual(after_string[1]["col"], 5)
        print("B11 UTF8 COLUMN PASS: multibyte codepoints outside and inside strings consume one column")

    def test_generic_list_token_push_is_copy_on_write(self):
        self.assertTrue(Interpreter(self.program).call("token_list_cow", []))
        print("B11 GENERIC LIST PASS: List<Token> push preserves source and aliases")

    def test_dsa_reports_unknown_for_non_int_and_retains_guards(self):
        reports = {item.act: item for item in verify_program(self.program, 2)}
        report = reports["generic_list_unknown"]
        self.assertEqual(report.verdict, "UNKNOWN", report.explanation)
        self.assertIn("List<Token>", report.explanation or "")
        act = next(item for item in self.program.acts if item.name == "generic_list_unknown")
        lowered = lower_act(act, 2, report.to_dict())
        self.assertTrue(any(item["kind"] == "vow" for item in lowered["guards"]))
        print("B11 DSA PASS: List<Token> is UNKNOWN and the vow guard is retained")


if __name__ == "__main__":
    unittest.main()
