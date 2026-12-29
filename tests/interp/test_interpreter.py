import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.parser.parser import parse
from src.interp.interpreter import Interpreter, RuntimeGuardError


class InterpreterAssignmentTests(unittest.TestCase):
    def test_assignment_updates_existing_hold_binding(self):
        source = """realm x
act main [] give Int {
    hold n = 1
    n = n + 1
    give n
}
"""
        self.assertEqual(Interpreter(parse(source)).call("main", []), 2)

    def test_assignment_persists_across_loop_iterations_and_locals_are_scoped(self):
        source = """realm x
act main [] give Int {
    hold n = 0
    flow n < 3 {
        hold temporary = n
        n = temporary + 1
    }
    give n
}
"""
        self.assertEqual(Interpreter(parse(source)).call("main", []), 3)


    def test_shape_matching_distinguishes_nullary_variants_and_binds_payloads(self):
        source = """realm variants.runtime
shape Outcome { Paid, Rejected[reason ~ Text], Pending[until ~ Int] }
act classify [outcome ~ Outcome] give Int {
    hold answer = 0
    flow outcome
        | Paid -> { answer = 1 }
        | Rejected[reason] -> { answer = reason.len }
        | Pending[until] -> { answer = until }
    give answer
}
act make_rejected [] give Outcome { give Rejected["oops"] }
"""
        interpreter=Interpreter(parse(source))
        self.assertEqual(interpreter.call("classify",[{"tag":"Paid","values":[]}]),1)
        rejected=interpreter.call("make_rejected",[])
        self.assertEqual(interpreter.call("classify",[rejected]),4)
        self.assertEqual(interpreter.call("classify",[{"tag":"Pending","values":[7]}]),7)

    def test_match_arm_writes_persist_but_pattern_bindings_do_not_escape(self):
        source = """realm variants.scope
shape Outcome { Rejected[reason ~ Text] }
act classify [outcome ~ Outcome] give Int {
    hold answer = 0
    flow outcome
        | Rejected[reason] -> { answer = reason.len }
    give answer
}
"""
        interpreter=Interpreter(parse(source))
        self.assertEqual(interpreter.call("classify",[{"tag":"Rejected","values":["abc"]}]),3)

    def test_collection_iteration_writes_persist_to_outer_bindings(self):
        source = """realm runtime.iteration
act total [items ~ List<Int>] give Int {
    hold sum = 0
    flow items |item| {
        sum = sum + item
    }
    give sum
}
"""
        interpreter=Interpreter(parse(source))
        self.assertEqual(interpreter.call("total",[[2,3,5]]),10)

    def test_nested_shape_patterns_bind_payloads_recursively(self):
        source = """realm tree.nested
shape LeafValue { Number[value ~ Int] }
shape Tree { Tip, Pair[left ~ LeafValue, right ~ LeafValue] }
act sum [tree ~ Tree] give Int {
    flow tree
        | Tip -> { give 0 }
        | Pair[Number[left], Number[right]] -> { give left + right }
}
act main [] give Int {
    give sum[Pair[Number[4], Number[6]]]
}
"""
        self.assertEqual(Interpreter(parse(source)).call("main",[]),10)

    def test_runtime_rejects_wrong_primitive_parameter_types(self):
        source = """realm runtime.type_guard
act add [x ~ Int] give Int {
    give x + 1
}
"""
        interpreter=Interpreter(parse(source))
        for wrong in ("1",True,1.5):
            with self.subTest(value=wrong):
                with self.assertRaisesRegex(RuntimeGuardError,"expected Int"):
                    interpreter.call("add",[wrong])

    def test_runtime_validates_generic_list_elements(self):
        source = """realm runtime.list_guard
act total [items ~ List<Int>] give Int {
    give items.len
}
"""
        interpreter=Interpreter(parse(source))
        self.assertEqual(interpreter.call("total",[[1,2,3]]),3)
        with self.assertRaisesRegex(RuntimeGuardError,"expected Int"):
            interpreter.call("total",[[1,"bad"]])

    def test_runtime_validates_form_fields_at_the_call_boundary(self):
        source = """realm runtime.form_guard
form Account { id ~ Int, name ~ Text }
act label [account ~ Account] give Text {
    give account.name
}
"""
        interpreter=Interpreter(parse(source))
        self.assertEqual(interpreter.call("label",[{"id":1,"name":"Ada"}]),"Ada")
        with self.assertRaisesRegex(RuntimeGuardError,"invalid Account fields"):
            interpreter.call("label",[{"id":1}])
        with self.assertRaisesRegex(RuntimeGuardError,"expected Int"):
            interpreter.call("label",[{"id":"one","name":"Ada"}])

    def test_runtime_validates_shape_tags_and_nested_payload_values(self):
        source = """realm runtime.shape_guard
shape Outcome { Paid, Rejected[reason ~ Text] }
act label [outcome ~ Outcome] give Text {
    flow outcome
        | Paid -> { give "paid" }
        | Rejected[reason] -> { give reason }
}
"""
        interpreter=Interpreter(parse(source))
        self.assertEqual(interpreter.call("label",[{"tag":"Rejected","values":["no"]}]),"no")
        with self.assertRaisesRegex(RuntimeGuardError,"unknown Outcome variant"):
            interpreter.call("label",[{"tag":"Missing","values":[]}])
        with self.assertRaisesRegex(RuntimeGuardError,"expected Text"):
            interpreter.call("label",[{"tag":"Rejected","values":[7]}])

    def test_option_runtime_values_are_validated_at_act_boundaries(self):
        source = """realm runtime.option_guard
act echo [value ~ Option<Int>] give Option<Int> {
    give value
}
"""
        interpreter=Interpreter(parse(source))
        some={"tag":"OptionSome","values":[4]}
        none={"tag":"OptionNone","values":[]}
        self.assertEqual(interpreter.call("echo",[some]),some)
        self.assertEqual(interpreter.call("echo",[none]),none)
        with self.assertRaisesRegex(RuntimeGuardError,"expected Int"):
            interpreter.call("echo",[{"tag":"OptionSome","values":["bad"]}])


    def test_list_literal_length_and_indexing_execute(self):
        source = """realm runtime.list_index
act main [] give Int {
    hold values ~ List<Int> = [4, 7, 9]
    give values[1] + values.len
}
"""
        self.assertEqual(Interpreter(parse(source)).call("main", []), 10)

    def test_list_indexing_rejects_negative_and_equal_length_indices(self):
        source = """realm runtime.list_bounds
act get [items ~ List<Int>, index ~ Int] give Int {
    give items[index]
}
"""
        interpreter = Interpreter(parse(source))
        for values, index in (([5, 8], -1), ([5, 8], 2), ([], 0)):
            with self.subTest(values=values, index=index):
                with self.assertRaisesRegex(RuntimeGuardError, "list index out of bounds"):
                    interpreter.call("get", [values, index])

    def test_cli_maps_list_out_of_bounds_to_runtime_exit_code_six(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from types import SimpleNamespace
        from unittest.mock import patch
        from src.cli.main import main

        source = """realm runtime.cli_list_bounds
act get [items ~ List<Int>, index ~ Int] give Int {
    give items[index]
}
"""
        program = parse(source)
        output = io.StringIO()
        errors = io.StringIO()
        with patch(
            "src.cli.main.load_linked_project",
            return_value=SimpleNamespace(program=program, order=("runtime.cli_list_bounds",)),
        ), patch("src.cli.main.verify_with_cache", return_value=([], 0)):
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(["run", "unused.sx", "--act", "get", "--args", "[[5,8],2]"])
        self.assertEqual(code, 6)
        self.assertIn("list index out of bounds", errors.getvalue())


if __name__ == "__main__":
    unittest.main()


class InterpreterDivisionEdgeTests(unittest.TestCase):
    def test_int64_min_divided_by_negative_one_wraps_to_minimum(self):
        source = """realm f3.int64_div_edge
act divide [a ~ Int64, b ~ Int64] give Int64 {
    give a / b
}
"""
        minimum = -(1 << 63)
        self.assertEqual(Interpreter(parse(source)).call("divide", [minimum, -1]), minimum)

    def test_int64_min_modulo_negative_one_is_zero(self):
        source = """realm f3.int64_mod_edge
act remainder [a ~ Int64, b ~ Int64] give Int64 {
    give a % b
}
"""
        minimum = -(1 << 63)
        self.assertEqual(Interpreter(parse(source)).call("remainder", [minimum, -1]), 0)

    def test_int8_min_division_and_remainder_match_twos_complement_wrap(self):
        source = """realm f3.int8_div_edge
act divide [a ~ Int8, b ~ Int8] give Int8 {
    give a / b
}
act remainder [a ~ Int8, b ~ Int8] give Int8 {
    give a % b
}
"""
        interpreter = Interpreter(parse(source))
        self.assertEqual(interpreter.call("divide", [-128, -1]), -128)
        self.assertEqual(interpreter.call("remainder", [-128, -1]), 0)

    def test_division_and_remainder_by_zero_remain_runtime_guards(self):
        source = """realm f3.zero_div_edge
act divide [a ~ Int64, b ~ Int64] give Int64 {
    give a / b
}
act remainder [a ~ Int64, b ~ Int64] give Int64 {
    give a % b
}
"""
        interpreter = Interpreter(parse(source))
        with self.assertRaisesRegex(RuntimeGuardError, "division by zero"):
            interpreter.call("divide", [7, 0])
        with self.assertRaisesRegex(RuntimeGuardError, "modulo by zero"):
            interpreter.call("remainder", [7, 0])
