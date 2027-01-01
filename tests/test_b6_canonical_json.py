import hashlib
import json
import unittest
from pathlib import Path

from src.ledger.native_auth import canonical_native_json


ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "canonical_json"


class CanonicalJSONConformanceTests(unittest.TestCase):
    def test_python_bytes_match_committed_vector(self):
        value = json.loads((ROOT / "cases.input.json").read_text(encoding="utf-8"))
        expected = (ROOT / "cases.expected.json").read_bytes()
        actual = canonical_native_json(value)
        self.assertEqual(actual, expected)
        expected_hash = (ROOT / "cases.expected.sha256").read_text().split()[0]
        self.assertEqual(hashlib.sha256(actual).hexdigest(), expected_hash)

    def test_integer_and_float_are_distinct(self):
        integer = canonical_native_json({"value": 1})
        floating = canonical_native_json({"value": 1.0})
        self.assertEqual(integer, b'{"value":1}')
        self.assertEqual(floating, b'{"value":1.0}')
        self.assertNotEqual(integer, floating)
        self.assertNotEqual(hashlib.sha256(integer).digest(),
                            hashlib.sha256(floating).digest())


if __name__ == "__main__":
    unittest.main()
