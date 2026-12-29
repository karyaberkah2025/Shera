import unittest
from pathlib import Path

from src.checker.checker import check
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.parser.parser import parse

ROOT = Path(__file__).resolve().parents[2]


class StandardLibraryReadinessTests(unittest.TestCase):
    def test_concrete_option_and_result_shapes_are_well_formed(self):
        option = parse((ROOT / "stdlib" / "option.sx").read_text(encoding="utf-8"))
        result = parse((ROOT / "stdlib" / "result.sx").read_text(encoding="utf-8"))
        self.assertEqual(option.realm, "std.option")
        self.assertEqual(option.shapes[0].name, "MaybeInt")
        self.assertEqual([name for name, _ in option.shapes[0].variants], ["None", "Some"])
        self.assertEqual(result.realm, "std.result")
        self.assertEqual(result.shapes[0].name, "Outcome")
        self.assertEqual([name for name, _ in result.shapes[0].variants], ["Ok", "Err"])
        self.assertEqual(check(option).errors, [])
        self.assertEqual(check(result).errors, [])

    def test_generic_option_and_result_fail_closed_at_runtime(self):
        for wrapper in ("Option<Int>", "Result<Int,Text>"):
            with self.subTest(wrapper=wrapper):
                source = f"""realm stdlib.readiness
act echo [value ~ {wrapper}] give {wrapper} {{
    give value
}}
"""
                interpreter = Interpreter(parse(source))
                with self.assertRaisesRegex(
                    RuntimeGuardError, "runtime semantics for (Option|Result)"
                ):
                    interpreter.call("echo", [None])


if __name__ == "__main__":
    unittest.main()
