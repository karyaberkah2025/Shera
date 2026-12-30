import unittest
import ctypes
import shutil
import subprocess
import tempfile
from pathlib import Path

from src.ast.nodes import Expr, Param, Stmt, TypeRef
from src.parser.parser import parse
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import lower_native_act\n\ntry:\n    import wasmtime\nexcept ImportError:\n    wasmtime = None

from src.runtime.text_abi import (
    BorrowedTextView, TextABIError, TextArena, read_wasm_text,
)


class TextArenaContractTests(unittest.TestCase):
    def test_allocates_len_plus_one_and_writes_terminator(self):
        arena = TextArena(32)
        offset, length = arena.allocate("é🙂".encode("utf-8"))
        self.assertEqual(length, 6)
        self.assertEqual(arena._storage[offset:offset + length], "é🙂".encode("utf-8"))
        self.assertEqual(arena._storage[offset + length], 0)
        self.assertEqual(arena.used, 7)

    def test_arena_overflow_has_stable_category(self):
        arena = TextArena(4)
        arena.allocate(b"abc")
        with self.assertRaises(TextABIError) as caught:
            arena.allocate(b"")
        self.assertEqual(caught.exception.category, "TEXT_ARENA_EXHAUSTED")

    def test_invalid_utf8_has_stable_category(self):
        with self.assertRaises(TextABIError) as caught:
            TextArena().allocate(b"\xc0\xaf")
        self.assertEqual(caught.exception.category, "TEXT_INVALID_UTF8")

    def test_host_copy_survives_next_call_but_borrowed_view_expires(self):
        arena = TextArena(64)
        offset, length = arena.allocate("पहला🙂".encode("utf-8"))
        view = arena.borrowed_view(offset, length)
        host_copy = view.copy_bytes()
        arena.reset()
        arena.allocate("दूसरा".encode("utf-8"))
        self.assertEqual(host_copy.decode("utf-8"), "पहला🙂")
        with self.assertRaises(TextABIError) as caught:
            view.copy_bytes()
        self.assertEqual(caught.exception.category, "TEXT_ABI_INVALID")

    def test_wasm_pointer_range_and_utf8_are_checked(self):
        memory = b"prefixé🙂suffix"
        self.assertEqual(read_wasm_text(memory, 6, len("é🙂".encode("utf-8"))), "é🙂")
        with self.assertRaises(TextABIError) as caught:
            read_wasm_text(memory, len(memory) - 1, 9)
        self.assertEqual(caught.exception.category, "TEXT_ABI_INVALID")
        with self.assertRaises(TextABIError) as caught:
            read_wasm_text(b"\xff", 0, 1)
        self.assertEqual(caught.exception.category, "TEXT_INVALID_UTF8")


class TextLoweringParityTests(unittest.TestCase):
    SOURCE_HASH = "e1c-test-source"
    DSA = "e1c-test-dsa"

    @classmethod
    def setUpClass(cls):
        cls.cc = shutil.which("cc") or shutil.which("clang")
        if not cls.cc:
            raise unittest.SkipTest("C compiler is unavailable")

    def _compile(self, source, directory, target="native"):
        program = parse(source)
        act = program.acts[0]
        generated = lower_native_act(
            act, source_files_hash=self.SOURCE_HASH,
            dsa_semantics=self.DSA, target=target, program=program,
        )
        c_path = Path(directory) / f"{act.name}.c"
        so_path = Path(directory) / f"{act.name}.so"
        c_path.write_text(generated, encoding="utf-8")
        built = subprocess.run(
            [self.cc, "-std=c11", "-O2", "-fPIC", "-shared", str(c_path), "-o", str(so_path)],
            capture_output=True, text=True,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        return program, act, ctypes.CDLL(str(so_path))

    @staticmethod
    def _text_buffer(value):
        payload = value.encode("utf-8")
        buffer = ctypes.create_string_buffer(payload + b"\\0", len(payload) + 1)
        return buffer, ctypes.cast(buffer, ctypes.POINTER(ctypes.c_uint8)), len(payload)

    def _native_call(self, library, act_name, values, return_type):
        function = getattr(library, f"shera_{act_name}")
        buffers = []
        args = []
        argtypes = []
        for value in values:
            buffer, pointer, length = self._text_buffer(value)
            buffers.append(buffer)
            args.extend([pointer, length])
            argtypes.extend([ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32])
        if return_type == "Text":
            out_ptr = ctypes.POINTER(ctypes.c_uint8)()
            out_len = ctypes.c_uint32()
            args.extend([ctypes.byref(out_ptr), ctypes.byref(out_len)])
            argtypes.extend([ctypes.POINTER(ctypes.POINTER(ctypes.c_uint8)), ctypes.POINTER(ctypes.c_uint32)])
        elif return_type == "Bool":
            out_value = ctypes.c_bool()
            args.append(ctypes.byref(out_value))
            argtypes.append(ctypes.POINTER(ctypes.c_bool))
        else:
            out_value = ctypes.c_int64()
            args.append(ctypes.byref(out_value))
            argtypes.append(ctypes.POINTER(ctypes.c_int64))
        function.argtypes = argtypes
        function.restype = ctypes.c_int32
        status = int(function(*args))
        if status:
            return status
        if return_type == "Text":
            base_fn = library.shera_text_arena_base
            base_fn.restype = ctypes.c_void_p
            cap_fn = library.shera_text_arena_capacity
            cap_fn.restype = ctypes.c_uint32
            base = int(base_fn())
            pointer = ctypes.cast(out_ptr, ctypes.c_void_p).value or 0
            self.assertGreaterEqual(pointer, base)
            self.assertLessEqual(pointer + out_len.value + 1, base + cap_fn())
            return (pointer, int(out_len.value), ctypes.string_at(pointer, out_len.value))
        return bool(out_value.value) if return_type == "Bool" else int(out_value.value)

    def test_native_interpreter_parity_for_utf8_text_operations(self):
        fixtures = [
            ("", "x"),
            ("ASCII", "SC"),
            ("café", "é"),
            ("🙂🚀", "🚀"),
            ("你好世界", "好世"),
            ("Aé🙂你好", "🙂你"),
        ]
        sources = {
            "length": '''realm e1c.length
act length [t ~ Text] give Int64
{ give t.len }''',
            "equal": '''realm e1c.equal
act equal [a ~ Text, b ~ Text] give Bool
{ give a == b }''',
            "contains": '''realm e1c.contains
act contains [a ~ Text, b ~ Text] give Bool
{ give a.contains[b] }''',
            "concat": '''realm e1c.concat
act concat [a ~ Text, b ~ Text] give Text
{ give a + b }''',
        }
        with tempfile.TemporaryDirectory() as directory:
            built = {}
            for name, source in sources.items():
                program, act, library = self._compile(source, directory)
                built[name] = (program, library)
            for left, right in fixtures:
                program, library = built["length"]
                expected = len(left.encode("utf-8"))
                self.assertEqual(Interpreter(program).call("length", [left]), expected)
                self.assertEqual(self._native_call(library, "length", [left], "Int64"), expected)

                program, library = built["equal"]
                expected_bool = left == right
                self.assertEqual(Interpreter(program).call("equal", [left, right]), expected_bool)
                self.assertEqual(self._native_call(library, "equal", [left, right], "Bool"), expected_bool)

                program, library = built["contains"]
                expected_contains = right.encode("utf-8") in left.encode("utf-8")
                self.assertEqual(Interpreter(program).call("contains", [left, right]), expected_contains)
                self.assertEqual(self._native_call(library, "contains", [left, right], "Bool"), expected_contains)

                program, library = built["concat"]
                expected_text = left + right
                self.assertEqual(Interpreter(program).call("concat", [left, right]), expected_text)
                native_result = self._native_call(library, "concat", [left, right], "Text")
                self.assertEqual(native_result[2].decode("utf-8"), expected_text)

    def test_native_host_copy_survives_next_invocation_and_borrow_expires(self):
        source = '''realm e1c.lifetime
act concat [a ~ Text, b ~ Text] give Text
{ give a + b }'''
        with tempfile.TemporaryDirectory() as directory:
            _, _, library = self._compile(source, directory)
            first = self._native_call(library, "concat", ["old", ""], "Text")
            host_copy = first[2]
            first_pointer = first[0]
            second = self._native_call(library, "concat", ["replacement", ""], "Text")
            self.assertEqual(host_copy, b"old")
            self.assertEqual(second[2], b"replacement")
            # The first pointer is borrowed and now aliases the arena region
            # reused by invocation two; only the host-owned copy is durable.
            self.assertNotEqual(ctypes.string_at(first_pointer, 3), host_copy)

    def test_native_invalid_utf8_and_arena_overflow_have_categories(self):
        one = '''realm e1c.invalid
act identity [a ~ Text] give Text
{ give a }'''
        two = '''realm e1c.overflow
act concat [a ~ Text, b ~ Text] give Text
{ give a + b }'''
        with tempfile.TemporaryDirectory() as directory:
            _, _, library = self._compile(one, directory)
            function = library.shera_identity
            function.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32,
                                 ctypes.POINTER(ctypes.POINTER(ctypes.c_uint8)), ctypes.POINTER(ctypes.c_uint32)]
            function.restype = ctypes.c_int32
            invalid = (ctypes.c_uint8 * 2)(0xC0, 0xAF)
            out_ptr = ctypes.POINTER(ctypes.c_uint8)()
            out_len = ctypes.c_uint32()
            self.assertEqual(function(invalid, 2, ctypes.byref(out_ptr), ctypes.byref(out_len)), 2)

            _, _, library = self._compile(two, directory)
            function = library.shera_concat
            function.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32,
                                 ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32,
                                 ctypes.POINTER(ctypes.POINTER(ctypes.c_uint8)), ctypes.POINTER(ctypes.c_uint32)]
            function.restype = ctypes.c_int32
            a = ctypes.create_string_buffer(b"a" * 600000 + b"\\0")
            b = ctypes.create_string_buffer(b"b" * 600000 + b"\\0")
            self.assertEqual(function(ctypes.cast(a, ctypes.POINTER(ctypes.c_uint8)), 600000,
                                      ctypes.cast(b, ctypes.POINTER(ctypes.c_uint8)), 600000,
                                      ctypes.byref(out_ptr), ctypes.byref(out_len)), 1)


if __name__ == "__main__":
    unittest.main()
