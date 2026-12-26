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


if __name__ == "__main__":
    unittest.main()
