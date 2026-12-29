import unittest

from src.checker.checker import check
from src.dsa.solver import verify_program
from src.parser.parser import parse


TRANSFER = """realm finance.transfer
form Account {
    id ~ Text,
    balance ~ Int,
}
form TransferOutcome {
    success ~ Bool,
    new_sender_balance ~ Int,
    new_receiver_balance ~ Int,
}
act transfer [sender ~ Account, receiver ~ Account, amount ~ Int] give TransferOutcome
    pact
        ask amount > 0
        ask sender.balance >= amount
        vow sender.balance + receiver.balance == result.new_sender_balance + result.new_receiver_balance
        vow result.new_sender_balance == sender.balance - amount
        vow result.new_receiver_balance == receiver.balance + amount
        vow result.success == true
{
    hold outcome = TransferOutcome {
        success = true,
        new_sender_balance = sender.balance - amount,
        new_receiver_balance = receiver.balance + amount
    }
    give outcome
}
"""

BROKEN_TRANSFER = TRANSFER.replace(
    "new_receiver_balance = receiver.balance + amount",
    "new_receiver_balance = receiver.balance - amount",
)


class DSARecordTests(unittest.TestCase):
    def test_form_fields_are_symbolically_verified(self):
        program=parse(TRANSFER)
        self.assertEqual(check(program).errors,[])
        report=verify_program(program,2)[0]
        self.assertEqual(report.verdict,"PROVEN",report.explanation)

    def test_incorrect_record_field_is_a_breach(self):
        program=parse(BROKEN_TRANSFER)
        self.assertEqual(check(program).errors,[])
        report=verify_program(program,2)[0]
        self.assertEqual(report.verdict,"BREACH",report.explanation)
        self.assertTrue(report.counter_example)


if __name__=="__main__":
    unittest.main()
