from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/sssv_phase3/validator.sx"


class ValidatorHostHarnessTests(unittest.TestCase):
    def run_case(self, balance: int, amount: int, debit: bool):
        args = json.dumps([balance, amount, debit], separators=(",", ":"))
        return subprocess.run(
            [sys.executable, "-m", "src.cli.main", "run", "--tier=1",
             str(SOURCE), "--act", "validate_transaction", "--args", args],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )

    def assert_state(self, completed, balance: int, approved: bool):
        self.assertEqual(completed.returncode, 0, completed.stderr + completed.stdout)
        payload = json.loads(completed.stdout)
        result = payload["result"]
        self.assertEqual(result["tag"], "ValidatedState", payload)
        self.assertEqual(result["values"], [balance, approved], payload)

    def test_zero_balance_zero_amount_debit_is_approved(self):
        self.assert_state(self.run_case(0, 0, True), 0, True)

    def test_zero_balance_positive_debit_is_rejected_without_underflow(self):
        self.assert_state(self.run_case(0, 1, True), 0, False)

    def test_exact_balance_debit_is_approved(self):
        self.assert_state(self.run_case(25, 25, True), 0, True)

    def test_credit_is_approved_within_cap(self):
        self.assert_state(self.run_case(25, 75, False), 100, True)

    def test_credit_over_cap_is_rejected_without_state_change(self):
        self.assert_state(self.run_case(9_999_999, 1, False), 9_999_999, False)

    def test_negative_balance_is_rejected_by_precondition(self):
        completed = self.run_case(-1, 0, True)
        self.assertNotEqual(completed.returncode, 0, completed.stdout)

    def test_negative_amount_is_rejected_by_precondition(self):
        completed = self.run_case(10, -1, True)
        self.assertNotEqual(completed.returncode, 0, completed.stdout)

    def test_amount_over_contract_bound_is_rejected(self):
        completed = self.run_case(10, 1_000_001, False)
        self.assertNotEqual(completed.returncode, 0, completed.stdout)


if __name__ == "__main__":
    unittest.main()
