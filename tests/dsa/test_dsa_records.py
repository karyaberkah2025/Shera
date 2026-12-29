import unittest

from src.checker.checker import check
from src.dsa.solver import verify_program
from src.parser.parser import parse


POINT = """realm research.geometry
form Point {
    x ~ Int,
    y ~ Int,
}
act translate [point ~ Point, amount ~ Int] give Point
    pact
        ask amount >= 0
        vow result.x == point.x + amount
        vow result.y == point.y + amount
{
    hold output = Point { x = point.x + amount, y = point.y + amount }
    give output
}
"""

BROKEN_POINT = POINT.replace(
    "y = point.y + amount",
    "y = point.y - amount",
)


class DSARecordTests(unittest.TestCase):
    def test_point_fields_are_symbolically_verified(self):
        program = parse(POINT)
        self.assertEqual(check(program).errors, [])
        report = verify_program(program, 2)[0]
        self.assertEqual(report.verdict, "PROVEN", report.explanation)

    def test_incorrect_point_field_is_a_breach(self):
        program = parse(BROKEN_POINT)
        self.assertEqual(check(program).errors, [])
        report = verify_program(program, 2)[0]
        self.assertEqual(report.verdict, "BREACH", report.explanation)
        self.assertTrue(report.counter_example)


if __name__ == "__main__":
    unittest.main()
