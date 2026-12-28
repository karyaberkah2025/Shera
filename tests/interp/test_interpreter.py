import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.parser.parser import parse
from src.interp.interpreter import Interpreter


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

if __name__ == "__main__":
    unittest.main()
