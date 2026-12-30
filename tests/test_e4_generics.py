from __future__ import annotations

import unittest

from src.parser.parser import parse
from src.checker.checker import check


class E4GenericSyntaxTests(unittest.TestCase):
    def test_minimal_trait_bounded_declaration_parses(self):
        program = parse("""realm e4.syntax
act same[T ~ Eq] [a ~ T, b ~ T] give Bool {
    give a == b
}
""")
        self.assertEqual(len(program.acts), 1)
        act = program.acts[0]
        self.assertEqual([(item.name, item.trait) for item in act.generic_params], [("T", "Eq")])
        self.assertEqual([str(item.type) for item in act.params], ["T", "T"])
        self.assertEqual(str(act.return_type), "Bool")

    def test_ordinary_act_parameter_syntax_is_unchanged(self):
        program = parse("""realm e4.compat
act same [a ~ Int, b ~ Int] give Bool {
    give a == b
}
""")
        self.assertEqual(program.acts[0].generic_params, [])

    def test_eq_trait_allows_equality(self):
        program = parse("""realm e4.eq
act same[T ~ Eq] [a ~ T, b ~ T] give Bool {
    give a == b
}
""")
        self.assertEqual(check(program).errors, [])

    def test_ord_trait_allows_ordering(self):
        program = parse("""realm e4.ord
act maximum[T ~ Ord] [a ~ T, b ~ T] give T {
    give flow a > b then a else b
}
""")
        self.assertEqual(check(program).errors, [])

    def test_eq_trait_does_not_authorize_ordering(self):
        program = parse("""realm e4.eq_not_ord
act invalid[T ~ Eq] [a ~ T, b ~ T] give Bool {
    give a < b
}
""")
        result = check(program)
        self.assertTrue(any("requires trait Ord" in error for error in result.errors))

    def test_generic_type_variable_without_trait_is_not_implicitly_declared(self):
        program = parse("""realm e4.missing_trait
act same [a ~ T, b ~ T] give Bool {
    give a == b
}
""")
        result = check(program)
        self.assertTrue(any("unknown type T" in error for error in result.errors))


if __name__ == "__main__":
    unittest.main()
