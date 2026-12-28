import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.parser.parser import parse


def make_registry(handler, effects=("IO",)):
    from src.runtime.capabilities import HostFunctionRegistry
    registry = HostFunctionRegistry()
    registry.register("test.read", handler, effects)
    return registry


class HostCapabilityTests(unittest.TestCase):
    def test_registered_foreign_binding_runs_instead_of_stub_body(self):
        program = parse("""realm host.dispatch
act read [path ~ Text] give Text
    touch [IO]
    foreign "test.read"
{
    give "stub must not run"
}
""")
        runtime = Interpreter(program, host_functions=make_registry(lambda args, vm: "value:" + args[0]))
        self.assertEqual(runtime.call("read", ["config.txt"]), "value:config.txt")

    def test_unregistered_foreign_binding_fails_closed(self):
        program = parse("""realm host.unregistered
act read [] give Text
    touch [IO]
    foreign "test.read"
{
    give "stub"
}
""")
        with self.assertRaisesRegex(RuntimeGuardError, "is not registered"):
            Interpreter(program).call("read", [])

    def test_binding_effect_must_be_declared_on_foreign_act(self):
        program = parse("""realm host.effect_missing
act read [] give Text
    foreign "test.read"
{
    give "stub"
}
""")
        runtime = Interpreter(program, host_functions=make_registry(lambda args, vm: "unexpected"))
        with self.assertRaisesRegex(RuntimeGuardError, "requires declared touch effect.*IO"):
            runtime.call("read", [])

    def test_effects_must_propagate_to_calling_act(self):
        program = parse("""realm host.effect_propagation
act read [] give Text
    touch [IO]
    foreign "test.read"
{
    give "stub"
}
act main [] give Text {
    give read[]
}
""")
        runtime = Interpreter(program, host_functions=make_registry(lambda args, vm: "secret"))
        with self.assertRaisesRegex(RuntimeGuardError, "propagated touch effect.*IO"):
            runtime.call("main", [])

    def test_declared_effect_propagates_and_host_value_is_type_checked(self):
        program = parse("""realm host.effect_ok
act read [] give Text
    touch [IO]
    foreign "test.read"
{
    give "stub"
}
act main [] give Text
    touch [IO]
{
    give read[]
}
""")
        runtime = Interpreter(program, host_functions=make_registry(lambda args, vm: "available"))
        self.assertEqual(runtime.call("main", []), "available")

    def test_host_return_value_must_match_shera_return_type(self):
        program = parse("""realm host.return_guard
act read [] give Text
    touch [IO]
    foreign "test.read"
{
    give "stub"
}
""")
        runtime = Interpreter(program, host_functions=make_registry(lambda args, vm: 42))
        with self.assertRaisesRegex(RuntimeGuardError, "foreign return: expected Text"):
            runtime.call("read", [])

    def test_host_arguments_are_validated_before_dispatch(self):
        program = parse("""realm host.argument_guard
act read [path ~ Text] give Text
    touch [IO]
    foreign "test.read"
{
    give "stub"
}
""")
        called = []
        runtime = Interpreter(
            program,
            host_functions=make_registry(lambda args, vm: called.append(args) or "ok"),
        )
        with self.assertRaisesRegex(RuntimeGuardError, "expected Text"):
            runtime.call("read", [123])
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
