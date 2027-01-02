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

try:
    import wasmtime
except ImportError:
    wasmtime = None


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

    @unittest.skipIf(wasmtime is None, "wasmtime Python runtime is unavailable")
    def test_wasm32_executes_three_text_primitives(self):
        clang = shutil.which("clang-18") or shutil.which("clang")
        if not clang:
            self.skipTest("clang unavailable")
        modules = {}
        with tempfile.TemporaryDirectory() as directory:
            for name in ("byte_at", "slice", "text_from_byte"):
                program = parse(source_for(name))
                act = program.acts[0]
                generated = lower_native_act(
                    act, source_files_hash="b9-wasm",
                    dsa_semantics="b9-additive", target="wasm32", program=program,
                )
                c_path = Path(directory) / f"{name}.c"
                wasm_path = Path(directory) / f"{name}.wasm"
                c_path.write_text(generated, encoding="utf-8")
                built = subprocess.run(
                    [clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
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
                modules[name] = (store, instance.exports(store), act)

            def invoke(name, values):
                store, exports, act = modules[name]
                memory = exports["memory"]
                base = memory.data_len(store)
                scratch = bytearray()
                args = []
                for param, value in zip(act.params, values):
                    if str(param.type) == "Text":
                        payload = value.encode("utf-8")
                        pointer = base + len(scratch)
                        scratch.extend(payload)
                        scratch.append(0)
                        args.extend([pointer, len(payload)])
                    else:
                        args.append(int(value))
                scratch.extend(b"\0" * ((-len(scratch)) % 8))
                if str(act.return_type) == "Text":
                    out_ptr_slot = base + len(scratch)
                    scratch.extend(b"\0" * 8)
                    out_len_slot = out_ptr_slot + 4
                    args.extend([out_ptr_slot, out_len_slot])
                else:
                    out_slot = base + len(scratch)
                    scratch.extend(b"\0" * 8)
                    args.append(out_slot)
                pages = (len(scratch) + 65535) // 65536
                if pages:
                    memory.grow(store, pages)
                memory.write(store, bytes(scratch), base)
                status = int(exports["shera_" + act.name](store, *args))
                if status:
                    return status
                if str(act.return_type) == "Text":
                    pointer = int.from_bytes(memory.read(store, out_ptr_slot, out_ptr_slot + 4), "little")
                    length = int.from_bytes(memory.read(store, out_len_slot, out_len_slot + 4), "little")
                    copied = bytes(memory.read(store, pointer, pointer + length))
                    return copied.decode("utf-8")
                return int.from_bytes(memory.read(store, out_slot, out_slot + 8), "little", signed=True)

            raw = "Aé🙂".encode("utf-8")
            for index, expected in enumerate(raw):
                self.assertEqual(invoke("byte_at", ["Aé🙂", index]), expected)
            self.assertEqual(invoke("slice", ["AéB", 1, 3]), "é")
            self.assertEqual(invoke("text_from_byte", [65]), "A")
            self.assertEqual(invoke("byte_at", ["A", 1]), 4)
            self.assertEqual(invoke("byte_at", ["A", -1]), 4)
            self.assertEqual(invoke("slice", ["A", 2, 1]), 4)
            self.assertEqual(invoke("slice", ["A", 0, 2]), 4)
            self.assertEqual(invoke("slice", ["é", 0, 1]), 2)
            self.assertEqual(invoke("slice", ["x" * 600000, 0, 600000]), 1)
            self.assertEqual(invoke("text_from_byte", [128]), 4)
            self.assertEqual(invoke("text_from_byte", [-1]), 4)

if __name__ == "__main__":
    unittest.main()
