import ctypes
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.cache.essence import essence_hash
from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import lower_native_act
from src.mutate.mutate import generate_mutants
from src.parser.parser import parse


def source_for(name):
    return {
        "byte_at": '''realm b9.byte
act byte_at_test [t ~ Text, i ~ Int] give Int
    pact
        ask i >= 0 && i < t.len
        vow result >= 0 && result <= 255
{
    give byte_at[t, i]
}''',
        "slice": '''realm b9.slice
act slice_test [t ~ Text, a ~ Int, b ~ Int] give Text
    pact
        ask a >= 0 && b <= t.len && a <= b
        vow result.len == b - a
{
    give slice[t, a, b]
}''',
        "text_from_byte": '''realm b9.from_byte
act from_byte_test [v ~ Int] give Text
    pact
        ask v >= 0 && v <= 127
        vow result.len == 1
{
    give text_from_byte[v]
}''',
    }[name]


class B9TextPrimitiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cc = shutil.which("cc") or shutil.which("clang")
        if not cls.cc:
            raise unittest.SkipTest("C compiler unavailable")

    def compile_shared(self, source, directory, target="native"):
        program = parse(source)
        act = program.acts[0]
        generated = lower_native_act(
            act, source_files_hash="b9-fixture", dsa_semantics="b9-additive",
            target=target, program=program,
        )
        c_path = Path(directory) / (act.name + ".c")
        so_path = Path(directory) / (act.name + ".so")
        c_path.write_text(generated, encoding="utf-8")
        result = subprocess.run(
            [self.cc, "-std=c11", "-O2", "-fPIC", "-shared",
             str(c_path), "-o", str(so_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return act, ctypes.CDLL(str(so_path))

    def invoke(self, act, library, values):
        fn = getattr(library, "shera_" + act.name)
        args, argtypes, buffers = [], [], []
        for param, value in zip(act.params, values):
            if str(param.type) == "Text":
                raw = value.encode("utf-8")
                buffer = ctypes.create_string_buffer(raw + b"\0", len(raw) + 1)
                buffers.append(buffer)
                args.extend([ctypes.cast(buffer, ctypes.POINTER(ctypes.c_uint8)), len(raw)])
                argtypes.extend([ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32])
            else:
                args.append(ctypes.c_int64(value))
                argtypes.append(ctypes.c_int64)
        if str(act.return_type) == "Text":
            out_ptr = ctypes.POINTER(ctypes.c_uint8)()
            out_len = ctypes.c_uint32()
            args.extend([ctypes.byref(out_ptr), ctypes.byref(out_len)])
            argtypes.extend([
                ctypes.POINTER(ctypes.POINTER(ctypes.c_uint8)),
                ctypes.POINTER(ctypes.c_uint32),
            ])
        else:
            out = ctypes.c_int64()
            args.append(ctypes.byref(out))
            argtypes.append(ctypes.POINTER(ctypes.c_int64))
        fn.argtypes, fn.restype = argtypes, ctypes.c_int32
        status = int(fn(*args))
        if status:
            return status
        if str(act.return_type) == "Text":
            return ctypes.string_at(out_ptr, out_len.value).decode("utf-8")
        return int(out.value)

    def test_interpreter_and_native_byte_at_ascii_and_multibyte(self):
        source = source_for("byte_at")
        program = parse(source)
        raw = "Aé🙂".encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            act, library = self.compile_shared(source, directory)
            for index, expected in enumerate(raw):
                self.assertEqual(Interpreter(program).call("byte_at_test", ["Aé🙂", index]), expected)
                self.assertEqual(self.invoke(act, library, ["Aé🙂", index]), expected)

    def test_interpreter_and_native_slice_and_ascii_byte(self):
        for name, args, expected in [
            ("slice", ["AéB", 1, 3], "é"),
            ("text_from_byte", [65], "A"),
        ]:
            source = source_for(name)
            program = parse(source)
            with tempfile.TemporaryDirectory() as directory:
                act, library = self.compile_shared(source, directory)
                self.assertEqual(Interpreter(program).call(act.name, args), expected)
                self.assertEqual(self.invoke(act, library, args), expected)

    def test_runtime_guards_utf8_boundary_and_arena_exhaustion(self):
        byte_program = parse(source_for("byte_at"))
        interpreter = Interpreter(byte_program)
        for index in (-1, 1):
            with self.assertRaisesRegex(RuntimeGuardError, "ask guard failed"):
                interpreter.call("byte_at_test", ["A", index])

        slice_program = parse(source_for("slice"))
        interpreter = Interpreter(slice_program)
        for args in (["A", 2, 1], ["A", 0, 2]):
            with self.assertRaisesRegex(RuntimeGuardError, "ask guard failed"):
                interpreter.call("slice_test", args)
        with self.assertRaisesRegex(RuntimeGuardError, "TEXT_INVALID_UTF8"):
            interpreter.call("slice_test", ["é", 0, 1])
        with self.assertRaisesRegex(RuntimeGuardError, "TEXT_ARENA_EXHAUSTED"):
            interpreter.call("slice_test", ["x" * 1048576, 0, 1048576])

        from_program = parse(source_for("text_from_byte"))
        interpreter = Interpreter(from_program)
        for value in (-1, 128):
            with self.assertRaises(RuntimeGuardError):
                interpreter.call("text_from_byte_test", [value])

    def test_native_guard_statuses_and_arena(self):
        with tempfile.TemporaryDirectory() as directory:
            byte_act, byte_lib = self.compile_shared(source_for("byte_at"), directory)
            self.assertEqual(self.invoke(byte_act, byte_lib, ["A", -1]), 4)
            self.assertEqual(self.invoke(byte_act, byte_lib, ["A", 1]), 4)
            slice_act, slice_lib = self.compile_shared(source_for("slice"), directory)
            self.assertEqual(self.invoke(slice_act, slice_lib, ["A", 2, 1]), 4)
            self.assertEqual(self.invoke(slice_act, slice_lib, ["A", 0, 2]), 4)
            self.assertEqual(self.invoke(slice_act, slice_lib, ["é", 0, 1]), 2)
            self.assertEqual(self.invoke(slice_act, slice_lib, ["x" * 600000, 0, 600000]), 1)
            from_act, from_lib = self.compile_shared(source_for("text_from_byte"), directory)
            self.assertEqual(self.invoke(from_act, from_lib, [128]), 4)
            self.assertEqual(self.invoke(from_act, from_lib, [-1]), 4)

    def test_scalar_executable_shape_uses_slice_len(self):
        source = '''realm b9.exe
act slice_len [t ~ Text, a ~ Int, b ~ Int] give Int
    pact
        ask a >= 0 && b <= t.len && a <= b
{
    give slice[t, a, b].len
}'''
        program = parse(source)
        generated = lower_native_act(
            program.acts[0], source_files_hash="b9-exe", dsa_semantics="b9-additive",
            target="native", program=program,
        )
        with tempfile.TemporaryDirectory() as directory:
            c_path = Path(directory) / "main.c"
            exe_path = Path(directory) / "slice-len"
            wrapper = '''
int main(void) {
    const uint8_t input[] = {65, 195, 169, 66};
    int64_t result = -1;
    int32_t status = shera_slice_len(input, 4u, 1, 3, &result);
    return status == 0 && result == 2 ? 0 : 1;
}
'''
            c_path.write_text(generated + wrapper, encoding="utf-8")
            built = subprocess.run(
                [self.cc, "-std=c11", "-O2", str(c_path), "-o", str(exe_path)],
                capture_output=True, text=True,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe_path)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_wasm32_backend_compiles_three_text_primitives(self):
        clang = shutil.which("clang-18") or shutil.which("clang")
        if not clang:
            self.skipTest("clang unavailable")
        with tempfile.TemporaryDirectory() as directory:
            for index, name in enumerate(("byte_at", "slice", "text_from_byte")):
                program = parse(source_for(name))
                generated = lower_native_act(
                    program.acts[0], source_files_hash="b9-wasm",
                    dsa_semantics="b9-additive", target="wasm32", program=program,
                )
                c_path = Path(directory) / f"b9-{index}.c"
                wasm_path = Path(directory) / f"b9-{index}.wasm"
                c_path.write_text(generated, encoding="utf-8")
                built = subprocess.run(
                    [clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
                     "-ffreestanding", "-fno-builtin", "-nostdlib",
                     "-Wl,--no-entry", "-Wl,--export-all", "-Wl,--strip-all",
                     str(c_path), "-o", str(wasm_path)],
                    capture_output=True, text=True,
                )
                self.assertEqual(built.returncode, 0, built.stderr)
                self.assertGreater(wasm_path.stat().st_size, 0)

    def test_dsa_proves_vows_with_asks_and_fails_closed_without(self):
        for name in ("byte_at", "slice", "text_from_byte"):
            program = parse(source_for(name))
            report = verify_program(program, 2)[0]
            self.assertEqual(report.verdict, "PROVEN", report.explanation)
            source = source_for(name)
            lines = [line for line in source.splitlines() if not line.strip().startswith("ask ")]
            no_ask = parse("\n".join(lines))
            report = verify_program(no_ask, 2)[0]
            self.assertEqual(report.verdict, "UNKNOWN", report.explanation)

    def test_essence_and_mutation_include_builtin_identity(self):
        import copy
        act = parse(source_for("byte_at")).acts[0]
        changed = copy.deepcopy(act)
        changed.body[0].expr.children[0].value = "slice"
        self.assertNotEqual(essence_hash(act), essence_hash(changed))
        mutants = generate_mutants(act)
        self.assertTrue(any("unknown_builtin" in item[2] for item in mutants))


if __name__ == "__main__":
    unittest.main()
