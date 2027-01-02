from __future__ import annotations

import ctypes
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.checker.checker import check
from src.dsa.solver import DSA_SEMANTICS, verify_program
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import lower_act, lower_native_act
from src.parser.parser import parse

try:
    import wasmtime
except ImportError:
    wasmtime = None


LIST_SOURCE = """realm tests.b10.list_values
act build_check [] give Bool {
    hold source ~ List<Int> = empty_list[]
    hold first ~ List<Int> = push[source, 4]
    hold alias ~ List<Int> = first
    hold second ~ List<Int> = push[first, 7]
    hold passed ~ Bool = source.len == 0 && first.len == 1 && alias.len == 1 && second.len == 2 && first[0] == 4 && alias[0] == 4 && second[0] == 4 && second[1] == 7
    flow second |item| {
        passed = passed && item >= 0
    }
    give passed
}
"""


def overflow_source():
    items = ", ".join("0" for _ in range(1024))
    return f"""realm tests.b10.overflow
act overflow [] give Bool {{
    hold full ~ List<Int> = [{items}]
    hold too_many ~ List<Int> = push[full, 1]
    give too_many.len == 1025
}}
"""


INDEX_OOB_SOURCE = """realm tests.b10.index_oob
act index_oob [] give Bool {
    hold items ~ List<Int> = [1]
    give items[1] == 1
}
"""


DSA_LIST_SOURCE = """realm tests.b10.dsa
act append [l ~ List<Int>, v ~ Int] give List<Int>
    pact
        ask l.len < 1024
        vow result.len == l.len + 1
{
    give push[l, v]
}
act empty [] give List<Int>
    pact
        vow result.len == 0
{
    give empty_list[]
}
"""


RECURSIVE_FORM_SOURCE = """realm tests.b10.recursive_form
form Expr {
    value ~ Int,
    children ~ List<Expr>,
}
act inspect [node ~ Expr] give Bool
    pact
        vow result == true
{
    give true
}
"""


RECURSIVE_SHAPE_SOURCE = """realm tests.b10.recursive_shape
shape Expr {
    Number[value ~ Int],
    Branch[left ~ Expr, right ~ Expr],
}
act inspect_tree [node ~ Expr] give Bool
    pact
        vow result == true
{
    give true
}
"""


class B10ListBuildingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cc = shutil.which("cc") or shutil.which("clang")
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.cc:
            raise unittest.SkipTest("C compiler unavailable")

    def compile_native_shared(self, source, act_name, directory):
        program = parse(source)
        act = next(item for item in program.acts if item.name == act_name)
        generated = lower_native_act(
            act, source_files_hash="b10-list-building-test",
            dsa_semantics=DSA_SEMANTICS, program=program, target="native",
        )
        c_path = Path(directory) / f"{act_name}.c"
        so_path = Path(directory) / f"{act_name}.so"
        c_path.write_text(generated, encoding="utf-8")
        built = subprocess.run(
            [self.cc, "-std=c11", "-O2", "-fPIC", "-shared",
             str(c_path), "-o", str(so_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        library = ctypes.CDLL(str(so_path))
        function = getattr(library, "shera_" + act_name)
        function.argtypes = []
        function.restype = ctypes.c_bool
        return program, act, library, function

    def compile_native_executable(self, source, act_name, directory):
        program = parse(source)
        act = next(item for item in program.acts if item.name == act_name)
        generated = lower_native_act(
            act, source_files_hash="b10-list-building-test",
            dsa_semantics=DSA_SEMANTICS, program=program, target="native",
        )
        c_path = Path(directory) / f"{act_name}-main.c"
        exe_path = Path(directory) / act_name
        wrapper = (
            "\nint main(void) {\n"
            f"    return shera_{act_name}() ? 0 : 1;\n"
            "}\n"
        )
        c_path.write_text(generated + wrapper, encoding="utf-8")
        built = subprocess.run(
            [self.cc, "-std=c11", "-O2", str(c_path), "-o", str(exe_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        return program, exe_path

    def compile_wasm(self, source, act_name, directory):
        if wasmtime is None:
            self.skipTest("wasmtime Python runtime unavailable")
        if not self.clang:
            self.skipTest("clang unavailable")
        program = parse(source)
        act = next(item for item in program.acts if item.name == act_name)
        generated = lower_native_act(
            act, source_files_hash="b10-list-building-test",
            dsa_semantics=DSA_SEMANTICS, program=program, target="wasm32",
        )
        c_path = Path(directory) / f"{act_name}.wasm.c"
        wasm_path = Path(directory) / f"{act_name}.wasm"
        c_path.write_text(generated, encoding="utf-8")
        built = subprocess.run(
            [self.clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
             "-ffreestanding", "-fno-builtin", "-nostdlib",
             "-Wl,--no-entry", "-Wl,--export-all", "-Wl,--strip-all",
             str(c_path), "-o", str(wasm_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        engine = wasmtime.Engine()
        module = wasmtime.Module.from_file(engine, str(wasm_path))
        store = wasmtime.Store(engine)
        instance = wasmtime.Instance(store, module, [])
        return program, act, store, instance.exports(store)

    def test_l1_empty_push_chaining_index_iteration_three_backend_parity(self):
        program = parse(LIST_SOURCE)
        checked = check(program)
        self.assertEqual(checked.errors, [])
        expected = Interpreter(program).call("build_check", [])
        self.assertTrue(expected)

        with tempfile.TemporaryDirectory() as directory:
            _, _, _, native = self.compile_native_shared(
                LIST_SOURCE, "build_check", directory
            )
            self.assertEqual(native(), expected)

        with tempfile.TemporaryDirectory() as directory:
            _, _, store, exports = self.compile_wasm(
                LIST_SOURCE, "build_check", directory
            )
            self.assertEqual(bool(exports["shera_build_check"](store)), expected)

        print("B10-L1 PASS: empty_list, chained push, index read and List<Int> iteration agree across interpreter/native/WASM")

    def test_l2_capacity_overflow_is_controlled_and_cli_exit_is_six(self):
        source = overflow_source()
        program = parse(source)
        with self.assertRaisesRegex(RuntimeGuardError, "capacity 1024"):
            Interpreter(program).call("overflow", [])

        output, errors = StringIO(), StringIO()
        with patch(
            "src.cli.main.load_linked_project",
            return_value=SimpleNamespace(program=program, order=("tests.b10.overflow",)),
        ):
            from src.cli.main import main
            with redirect_stdout(output), redirect_stderr(errors):
                code = main(["run", "unused.sx", "--act", "overflow", "--args", "[]"])
        self.assertEqual(code, 6, errors.getvalue())

        with tempfile.TemporaryDirectory() as directory:
            _, executable = self.compile_native_executable(source, "overflow", directory)
            self.assertEqual(subprocess.run([str(executable)], capture_output=True).returncode, 6)

        with tempfile.TemporaryDirectory() as directory:
            _, _, store, exports = self.compile_wasm(source, "overflow", directory)
            with self.assertRaises(wasmtime.Trap):
                exports["shera_overflow"](store)

        print("B10-L2 PASS: capacity overflow is RuntimeGuardError/CLI 6/native 6/WASM trap")

    def test_l2_out_of_bounds_index_remains_controlled_breach(self):
        program = parse(INDEX_OOB_SOURCE)
        with self.assertRaisesRegex(RuntimeGuardError, "list index out of bounds"):
            Interpreter(program).call("index_oob", [])

        with tempfile.TemporaryDirectory() as directory:
            _, executable = self.compile_native_executable(
                INDEX_OOB_SOURCE, "index_oob", directory
            )
            self.assertEqual(subprocess.run([str(executable)], capture_output=True).returncode, 6)

        with tempfile.TemporaryDirectory() as directory:
            _, _, store, exports = self.compile_wasm(
                INDEX_OOB_SOURCE, "index_oob", directory
            )
            with self.assertRaises(wasmtime.Trap):
                exports["shera_index_oob"](store)

    def test_l3_push_does_not_mutate_source_or_alias_interpreter_native_wasm(self):
        program = parse(LIST_SOURCE)
        self.assertTrue(Interpreter(program).call("build_check", []))

        with tempfile.TemporaryDirectory() as directory:
            _, _, _, native = self.compile_native_shared(
                LIST_SOURCE, "build_check", directory
            )
            self.assertTrue(native())

        with tempfile.TemporaryDirectory() as directory:
            _, _, store, exports = self.compile_wasm(
                LIST_SOURCE, "build_check", directory
            )
            self.assertTrue(exports["shera_build_check"](store))

        print("B10-L3 PASS: push returns a new value; original and aliased Lists remain unchanged")

    def test_l4_list_int_dsa_proves_push_and_empty_list_vows(self):
        program = parse(DSA_LIST_SOURCE)
        self.assertEqual(check(program).errors, [])
        reports = {item.act: item for item in verify_program(program, 2)}
        self.assertEqual(reports["append"].verdict, "PROVEN", reports["append"].explanation)
        self.assertEqual(reports["empty"].verdict, "PROVEN", reports["empty"].explanation)
        self.assertEqual(Interpreter(program).call("append", [[4, 7], 9]), [4, 7, 9])
        self.assertEqual(Interpreter(program).call("empty", []), [])
        print("B10-L4 PASS: push length vow and empty_list length vow are PROVEN in DSA")

    def test_l4_recursive_form_and_shape_are_runtime_valid_but_dsa_unknown(self):
        form_program = parse(RECURSIVE_FORM_SOURCE)
        self.assertEqual(check(form_program).errors, [])
        form_value = {"value": 1, "children": [{"value": 2, "children": []}]}
        self.assertTrue(Interpreter(form_program).call("inspect", [form_value]))
        form_report = verify_program(form_program, 2)[0]
        self.assertEqual(form_report.verdict, "UNKNOWN")
        self.assertIn("recursive form Expr", form_report.explanation)
        form_lowered = lower_act(form_program.acts[0], 2, form_report.to_dict())
        self.assertTrue(form_lowered["guards"])
        self.assertEqual(form_lowered["guards"][0]["kind"], "vow")

        shape_program = parse(RECURSIVE_SHAPE_SOURCE)
        self.assertEqual(check(shape_program).errors, [])
        shape_value = {
            "tag": "Branch",
            "values": [
                {"tag": "Number", "values": [3]},
                {"tag": "Number", "values": [4]},
            ],
        }
        self.assertTrue(Interpreter(shape_program).call("inspect_tree", [shape_value]))
        shape_report = verify_program(shape_program, 2)[0]
        self.assertEqual(shape_report.verdict, "UNKNOWN")
        self.assertIn("recursive shape Expr", shape_report.explanation)
        shape_lowered = lower_act(shape_program.acts[0], 2, shape_report.to_dict())
        self.assertTrue(shape_lowered["guards"])
        self.assertEqual(shape_lowered["guards"][0]["kind"], "vow")

        print("B10-L4 PASS: recursive form/shape execute with runtime checks; DSA UNKNOWN and vows retained")


if __name__ == "__main__":
    unittest.main()
