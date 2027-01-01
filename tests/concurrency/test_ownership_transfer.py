import sys, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

from src.ast.nodes import Program
from src.parser.parser import parse
from src.checker.checker import check


class ConcurrencyOwnershipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=(ROOT/"tests/concurrency/test_ownership_transfer.sx").read_text(encoding="utf-8")
        cls.program=parse(cls.source)

    def _only_acts(self,*names):
        p=self.program
        return Program(
            p.realm,p.brings,
            forms=p.forms,bonds=p.bonds,shapes=p.shapes,seals=p.seals,
            acts=[act for act in p.acts if act.name in names],
        )

    def test_parser_builds_explicit_concurrency_nodes(self):
        by_name={act.name:act for act in self.program.acts}
        sender=by_name["sender"].body[0].expr
        receiver=by_name["receiver"].body[0].expr
        spawned=by_name["spawned_owner"].body[0]
        awaited=by_name["cancel_safe"].body[0].expr
        self.assertEqual(sender.kind,"send")
        self.assertEqual(receiver.kind,"receive")
        self.assertEqual(spawned.kind,"spawn")
        self.assertEqual(spawned.moves,["h"])
        self.assertEqual(awaited.kind,"await")
        self.assertEqual(awaited.children[0].kind,"receive")
        self.assertIsNotNone(awaited.value)

    def test_send_receive_and_spawn_linear_transfer_are_accepted(self):
        result=check(self._only_acts(
            "relay_handle","close_handle","sender","receiver","spawned_owner"
        ))
        self.assertEqual(result.errors,[])

    def test_use_after_send_is_rejected_with_specific_diagnostic(self):
        result=check(self._only_acts("use_after_send"))
        self.assertTrue(
            any("E-CONC-USE-AFTER-MOVE" in error and "use of moved bond h after send" in error
                for error in result.errors),
            result.errors,
        )

    def test_bond_receive_requires_cancellation_fallback(self):
        result=check(self._only_acts("cancel_unsafe"))
        self.assertTrue(
            any("E-CONC-CANCEL-BOND" in error for error in result.errors),
            result.errors,
        )

    def test_explicit_cancellation_fallback_is_accepted(self):
        result=check(self._only_acts("cancel_safe"))
        self.assertEqual(result.errors,[])

    def test_channel_rejects_mutable_or_nested_bond_payloads(self):
        mutable=parse("""realm concurrency.mutable
act invalid [ch ~ channel<List<Int>>] give Int { give 0 }
""")
        nested_bond=parse("""realm concurrency.nested_bond
bond Handle { fd ~ Int }
act invalid [ch ~ channel<Option<Handle>>] give Int { give 0 }
""")
        self.assertTrue(any("not transferable" in error for error in check(mutable).errors))
        self.assertTrue(any("not transferable" in error for error in check(nested_bond).errors))

    def test_channel_accepts_deeply_immutable_nested_payload(self):
        immutable=parse("""realm concurrency.immutable
form Point { x ~ Int, y ~ Int }
act valid [ch ~ channel<Option<Point>>] give Int { give 0 }
""")
        self.assertEqual(check(immutable).errors,[])


if __name__=="__main__":
    unittest.main()
