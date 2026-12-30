from __future__ import annotations

import unittest

from src.parser.parser import parse
from src.compiler.monomorphize import GenericInstantiationError, monomorphize_program


MAX_SOURCE = """realm e4.max
act max[T ~ Ord] [a ~ T, b ~ T] give T
    pact
        vow result >= a
        vow result >= b
    {
        give flow a >= b then a else b
    }

act run_int [] give Int {
    give max[Int][7, 3]
}

act run_text [] give Text {
    give max[Text]["A", "B"]
}
"""


class E4MonomorphizationTests(unittest.TestCase):
    def test_explicit_calls_create_deterministic_concrete_acts(self):
        program = monomorphize_program(parse(MAX_SOURCE))
        by_name = {act.name: act for act in program.acts}
        self.assertIn("max_Int", by_name)
        self.assertIn("max_Text", by_name)
        self.assertEqual(str(by_name["max_Int"].params[0].type), "Int")
        self.assertEqual(str(by_name["max_Text"].params[0].type), "Text")
        self.assertEqual(str(by_name["max_Int"].return_type), "Int")
        self.assertEqual(str(by_name["max_Text"].return_type), "Text")
        self.assertEqual(by_name["max_Int"].generic_params, [])
        self.assertEqual(by_name["max_Text"].generic_params, [])

    def test_calls_are_rewritten_to_concrete_act_names(self):
        program = monomorphize_program(parse(MAX_SOURCE))
        by_name = {act.name: act for act in program.acts}
        self.assertEqual(by_name["run_int"].body[0].expr.children[0].value, "max_Int")
        self.assertEqual(by_name["run_text"].body[0].expr.children[0].value, "max_Text")

    def test_repeated_same_type_counts_as_one_instantiation(self):
        source = MAX_SOURCE + """
act run_again [] give Int {
    give max[Int][1, 2]
}
"""
        program = monomorphize_program(parse(source))
        self.assertEqual(sum(act.name == "max_Int" for act in program.acts), 1)

    def test_ninth_unique_instantiation_is_rejected(self):
        names = [f"Kind{i}" for i in range(9)]
        forms = "\n".join(f"form {name} {{}}" for name in names)
        generic = """act identity[T ~ Eq] [value ~ T] give T {
    give value
}
"""
        calls = "\n".join(
            f"act use{i} [] give {name} {{ give identity[{name}][{name}{{}}] }}"
            for i, name in enumerate(names)
        )
        source = "realm e4.limit\n" + forms + "\n" + generic + calls
        with self.assertRaisesRegex(GenericInstantiationError, "generic instantiation limit exceeded"):
            monomorphize_program(parse(source))

    def test_explicit_type_must_match_all_argument_types(self):
        source = MAX_SOURCE.replace("max[Int][7, 3]", 'max[Int][7, "wrong"]')
        with self.assertRaisesRegex(GenericInstantiationError, "do not match"):
            monomorphize_program(parse(source))


if __name__ == "__main__":
    unittest.main()
