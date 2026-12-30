import unittest
from pathlib import Path

from src.checker.checker import check
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.parser.parser import parse

ROOT = Path(__file__).resolve().parents[2]


class StandardLibraryReadinessTests(unittest.TestCase):
    def test_legacy_concrete_option_and_result_shapes_remain_well_formed(self):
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

    def test_generic_option_and_result_runtime_constructors_match_and_unwrap(self):
        source = """realm stdlib.readiness
act make_some [] give Option<Int> {
    give OptionSome[42]
}
act make_none [] give Option<Int> {
    give OptionNone
}
act make_ok [] give Result<Int,Text> {
    give ResultOk[7]
}
act make_err [] give Result<Int,Text> {
    give ResultErr["bad"]
}
act increment [x ~ Int] give Int {
    give x + 1
}
act map_increment [value ~ Option<Int>] give Option<Int> {
    give map[value, increment]
}
act read_option [value ~ Option<Int>] give Int {
    give unwrap_or[value, 9]
}
act read_result [value ~ Result<Int,Text>] give Int {
    hold output ~ Int = 0
    flow value | ResultOk[code] -> {
            output = code
        }
        | ResultErr[message] -> {
            output = 0
        }
    give output
}
"""
        program = parse(source)
        self.assertEqual(check(program).errors, [])
        interpreter = Interpreter(program)
        some = interpreter.call("make_some", [])
        none = interpreter.call("make_none", [])
        ok = interpreter.call("make_ok", [])
        err = interpreter.call("make_err", [])
        self.assertEqual(some, {"tag": "OptionSome", "values": [42]})
        self.assertEqual(none, {"tag": "OptionNone", "values": []})
        self.assertEqual(ok, {"tag": "ResultOk", "values": [7]})
        self.assertEqual(err, {"tag": "ResultErr", "values": ["bad"]})
        self.assertEqual(interpreter.call("read_option", [some]), 42)
        self.assertEqual(interpreter.call("read_option", [none]), 9)
        self.assertEqual(interpreter.call("map_increment", [some]), {"tag": "OptionSome", "values": [43]})
        self.assertEqual(interpreter.call("map_increment", [none]), {"tag": "OptionNone", "values": []})
        self.assertEqual(interpreter.call("read_result", [ok]), 7)
        self.assertEqual(interpreter.call("read_result", [err]), 0)

    def test_result_payload_type_and_option_variant_are_guarded(self):
        source = """realm stdlib.readiness_guard
act echo_option [value ~ Option<Int>] give Option<Int> {
    give value
}
act echo_result [value ~ Result<Int,Text>] give Result<Int,Text> {
    give value
}
"""
        interpreter = Interpreter(parse(source))
        with self.assertRaisesRegex(RuntimeGuardError, "unknown Option variant"):
            interpreter.call("echo_option", [{"tag": "Missing", "values": []}])
        with self.assertRaisesRegex(RuntimeGuardError, "expected Text"):
            interpreter.call("echo_result", [{"tag": "ResultErr", "values": [7]}])

    def test_option_match_requires_both_variants(self):
        source = """realm stdlib.readiness_non_exhaustive
act incomplete [value ~ Option<Int>] give Int {
    flow value | OptionSome[x] -> {
            give x
        }
}
"""
        errors = check(parse(source)).errors
        self.assertTrue(
            any("non-exhaustive match for Option<Int>" in error for error in errors),
            errors,
        )

    def test_map_rejects_callback_outside_total_expression_whitelist(self):
        source = """realm stdlib.readiness_map_negative
act divide [x ~ Int] give Int {
    give x / 0
}
act unsafe_map [value ~ Option<Int>] give Option<Int> {
    give map[value, divide]
}
"""
        errors = check(parse(source)).errors
        self.assertTrue(
            any("map callback must be a total pure Int -> Int act" in error for error in errors),
            errors,
        )

    def test_option_map_supports_text_and_bool_callbacks(self):
        source = """realm stdlib.readiness_map_primitives
act identity_text [x ~ Text] give Text {
    give x
}
act negate_bool [x ~ Bool] give Bool {
    give !x
}
act map_text [value ~ Option<Text>] give Option<Text> {
    give map[value, identity_text]
}
act map_bool [value ~ Option<Bool>] give Option<Bool> {
    give map[value, negate_bool]
}
"""
        program = parse(source)
        self.assertEqual(check(program).errors, [])
        interpreter = Interpreter(program)
        some_text = {"tag": "OptionSome", "values": ["shera"]}
        none_text = {"tag": "OptionNone", "values": []}
        some_bool = {"tag": "OptionSome", "values": [True]}
        self.assertEqual(
            interpreter.call("map_text", [some_text]),
            {"tag": "OptionSome", "values": ["shera"]},
        )
        self.assertEqual(
            interpreter.call("map_text", [none_text]),
            {"tag": "OptionNone", "values": []},
        )
        self.assertEqual(
            interpreter.call("map_bool", [some_bool]),
            {"tag": "OptionSome", "values": [False]},
        )

    def test_unwrap_without_is_some_guard_is_rejected(self):
        source = """realm stdlib.readiness_unguarded_unwrap
act unsafe [value ~ Option<Int>] give Int {
    give unwrap[value]
}
"""
        errors = check(parse(source)).errors
        self.assertTrue(errors, "unwrap without an explicit safe API must not type-check")
        self.assertTrue(any("unknown identifier unwrap" in error for error in errors), errors)

    def test_builtin_variant_names_cannot_be_redefined_by_user_shapes(self):
        source = """realm stdlib.readiness_reserved
shape Collision {
    OptionSome[value ~ Int],
}
"""
        errors = check(parse(source)).errors
        self.assertTrue(
            any("reserved for the built-in Option/Result types" in error for error in errors),
            errors,
        )


if __name__ == "__main__":
    unittest.main()
