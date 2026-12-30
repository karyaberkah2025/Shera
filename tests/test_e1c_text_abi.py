import unittest
import ctypes
import shutil
import subprocess
import tempfile
from pathlib import Path

from src.ast.nodes import Expr, Param, Stmt, TypeRef
from src.parser.parser import parse
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import lower_native_act

try:
    import wasmtime
except ImportError:
    wasmtime = None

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
        memory = "prefixé🙂suffix".encode("utf-8")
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
        buffer = ctypes.create_string_buffer(payload + b"\0", len(payload) + 1)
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
            "identity": '''realm e1c.wasm.identity
act identity [t ~ Text] give Text
{ give t }''',
            "length": '''realm e1c.length
act length [t ~ Text] give Int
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
                self.assertEqual(self._native_call(library, "length", [left], "Int"), expected)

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

    def test_interpreter_text_arena_budget_matches_native_guard_category(self):
        source = '''realm e1c.interpreter_budget
act concat [a ~ Text, b ~ Text] give Text
{ give a + b }'''
        program = parse(source)
        with self.assertRaisesRegex(RuntimeGuardError, "TEXT_ARENA_EXHAUSTED"):
            Interpreter(program).call("concat", ["a" * 600000, "b" * 600000])

    @unittest.skipIf(wasmtime is None, "wasmtime Python runtime is unavailable")
    def test_wasm_interpreter_parity_utf8_and_host_copy_lifetime(self):
        clang = shutil.which("clang-18") or shutil.which("clang")
        if not clang:
            self.skipTest("clang is unavailable")
        sources = {
            "identity": '''realm e1c.wasm.identity
act identity [t ~ Text] give Text
{ give t }''',
            "length": '''realm e1c.wasm.length
act length [t ~ Text] give Int
{ give t.len }''',
            "equal": '''realm e1c.wasm.equal
act equal [a ~ Text, b ~ Text] give Bool
{ give a == b }''',
            "contains": '''realm e1c.wasm.contains
act contains [a ~ Text, b ~ Text] give Bool
{ give a.contains[b] }''',
            "concat": '''realm e1c.wasm.concat
act concat [a ~ Text, b ~ Text] give Text
{ give a + b }''',
        }
        fixtures = [
            ("", "x"), ("ASCII", "SC"), ("café", "é"),
            ("🙂🚀", "🚀"), ("你好世界", "好世"), ("Aé🙂你好", "🙂你"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            modules = {}
            stores = {}
            for name, source in sources.items():
                program = parse(source)
                act = program.acts[0]
                generated = lower_native_act(
                    act, source_files_hash=self.SOURCE_HASH,
                    dsa_semantics=self.DSA, target="wasm32", program=program,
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
                stores[name] = (store, instance.exports(store), program)

            def invoke(name, values, return_type):
                store, exports, _ = stores[name]
                memory = exports["memory"]
                scratch = bytearray()
                args = []
                for value in values:
                    payload = value.encode("utf-8")
                    pointer = memory.data_len(store) + len(scratch)
                    scratch.extend(payload)
                    scratch.append(0)
                    args.extend([pointer, len(payload)])
                scratch.extend(b"\0" * ((-len(scratch)) % 8))
                base = memory.data_len(store)
                if return_type == "Text":
                    out_ptr_slot = base + len(scratch)
                    scratch.extend(b"\0" * 8)
                    out_len_slot = out_ptr_slot + 4
                    args.extend([out_ptr_slot, out_len_slot])
                elif return_type == "Bool":
                    out_value_slot = base + len(scratch)
                    scratch.extend(b"\0")
                    args.append(out_value_slot)
                else:
                    out_value_slot = base + len(scratch)
                    scratch.extend(b"\0" * 8)
                    args.append(out_value_slot)
                pages = (len(scratch) + 65535) // 65536
                if pages:
                    memory.grow(store, pages)
                memory.write(store, bytes(scratch), base)
                status = int(exports[f"shera_{name}"](store, *args))
                if status:
                    return status
                if return_type == "Text":
                    pointer = int.from_bytes(memory.read(store, out_ptr_slot, out_ptr_slot + 4), "little")
                    length = int.from_bytes(memory.read(store, out_len_slot, out_len_slot + 4), "little")
                    arena_base = int(exports["shera_text_arena_base"](store))
                    capacity = int(exports["shera_text_arena_capacity"](store))
                    self.assertGreaterEqual(pointer, arena_base)
                    self.assertLessEqual(pointer + length + 1, arena_base + capacity)
                    copied = bytes(memory.read(store, pointer, pointer + length))
                    return pointer, length, copied
                if return_type == "Bool":
                    return bool(memory.read(store, out_value_slot, out_value_slot + 1)[0])
                return int.from_bytes(memory.read(store, out_value_slot, out_value_slot + 8), "little", signed=True)

            for left, right in fixtures:
                program = stores["length"][2]
                expected = len(left.encode("utf-8"))
                self.assertEqual(Interpreter(program).call("length", [left]), expected)
                self.assertEqual(invoke("length", [left], "Int"), expected)

                program = stores["equal"][2]
                expected_equal = left == right
                self.assertEqual(Interpreter(program).call("equal", [left, right]), expected_equal)
                self.assertEqual(invoke("equal", [left, right], "Bool"), expected_equal)

                program = stores["contains"][2]
                expected_contains = right.encode("utf-8") in left.encode("utf-8")
                self.assertEqual(Interpreter(program).call("contains", [left, right]), expected_contains)
                self.assertEqual(invoke("contains", [left, right], "Bool"), expected_contains)

                program = stores["concat"][2]
                expected_concat = left + right
                self.assertEqual(Interpreter(program).call("concat", [left, right]), expected_concat)
                self.assertEqual(invoke("concat", [left, right], "Text")[2].decode("utf-8"), expected_concat)

            first = invoke("concat", ["old", ""], "Text")
            host_copy = first[2]
            second = invoke("concat", ["replacement🙂", "漢字"], "Text")
            self.assertEqual(host_copy, b"old")
            self.assertEqual(second[2].decode("utf-8"), "replacement🙂漢字")
            memory = stores["concat"][1]["memory"]
            self.assertNotEqual(bytes(memory.read(stores["concat"][0], first[0], first[0] + first[1])), host_copy)
            # The WASM arena has the same 1 MiB budget and status category.
            self.assertEqual(invoke("concat", ["a" * 600000, "b" * 600000], "Text"), 1)

            # A raw malformed UTF-8 sequence crossing the WASM ABI is rejected
            # with the same status as the native C boundary.
            store, exports, _ = stores["identity"]
            memory = exports["memory"]
            base = memory.data_len(store)
            scratch = bytearray(b"\xc0\xaf\0")
            scratch.extend(b"\0" * ((-len(scratch)) % 8))
            out_ptr_slot = base + len(scratch)
            scratch.extend(b"\0" * 8)
            out_len_slot = out_ptr_slot + 4
            memory.grow(store, (len(scratch) + 65535) // 65536)
            memory.write(store, bytes(scratch), base)
            status = exports["shera_identity"](
                store, base, 2, out_ptr_slot, out_len_slot,
            )
            self.assertEqual(status, 2)

    def test_authenticated_native_and_wasm_hosts_copy_text_results(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from src.cli.main import _execute_native_fd
        from src.runtime.wasm_host import execute_authenticated_wasm_fd

        shera = shutil.which("shera")
        clang = shutil.which("clang-18") or shutil.which("clang")
        if not shera or not clang:
            self.skipTest("installed Shera CLI and clang are required")
        source = '''realm e1c.authenticated_hosts
act concat [a ~ Text, b ~ Text] give Text
{ give a + b }
act length [t ~ Text] give Int
{ give t.len }'''
        with tempfile.TemporaryDirectory(dir=Path.cwd() / "tests") as project_directory, tempfile.TemporaryDirectory() as key_directory:
            source_path = Path(project_directory) / "text_abi.sx"
            source_path.write_text(source, encoding="utf-8")
            key_root = Path(key_directory)
            private_key = Ed25519PrivateKey.generate()
            private_path = key_root / "signing.pem"
            public_path = key_root / "trust.pem"
            private_path.write_bytes(private_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            public_path.write_bytes(private_key.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            ))

            for target, compiler, execute in (
                ("native", self.cc, _execute_native_fd),
                ("wasm32", clang, execute_authenticated_wasm_fd),
            ):
                output = key_root / f"build-{target}"
                built = subprocess.run(
                    [shera, "build-native", str(source_path),
                     "--target", target, "--cc", compiler,
                     "--policy=development", "--signing-key", str(private_path),
                     "--output", str(output)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(built.returncode, 0, built.stderr)
                manifest = __import__("json").loads(
                    (output / "manifest.json").read_text(encoding="utf-8")
                )
                for act_name, argv, expected in (
                    ("concat", ["café", "🙂"], "café🙂"),
                    ("length", ["é🙂"], 6),
                ):
                    entry = next(item for item in manifest["acts"] if item["act"] == act_name)
                    self.assertTrue(entry["native_abi"]["text_abi"])
                    artifact = output / entry["binary"]
                    result = execute(artifact, argv, public_path, act_name=act_name)
                    self.assertEqual(result["result"], expected)

    def test_interpreter_rejects_non_utf8_and_lowerer_fails_closed(self):
        identity = parse('''realm e1c.invalid_interpreter
act identity [t ~ Text] give Text
{ give t }''')
        with self.assertRaisesRegex(RuntimeGuardError, "TEXT_INVALID_UTF8"):
            Interpreter(identity).call("identity", [chr(0xD800)])

        mixed = parse('''realm e1c.mixed_abi
act mixed [t ~ Text, enabled ~ Bool] give Text
{ give t }''')
        with self.assertRaisesRegex(Exception, "direct Text parameters only"):
            lower_native_act(
                mixed.acts[0], source_files_hash=self.SOURCE_HASH,
                dsa_semantics=self.DSA, program=mixed,
            )

        effectful = parse('''realm e1c.effectful_abi
act identity [t ~ Text] give Text
{ give t }''')
        effectful.acts[0].touch = ["filesystem.read"]
        with self.assertRaisesRegex(Exception, "does not yet admit effects"):
            lower_native_act(
                effectful.acts[0], source_files_hash=self.SOURCE_HASH,
                dsa_semantics=self.DSA, program=effectful,
            )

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
            a = ctypes.create_string_buffer(b"a" * 600000 + b"\0")
            b = ctypes.create_string_buffer(b"b" * 600000 + b"\0")
            self.assertEqual(function(ctypes.cast(a, ctypes.POINTER(ctypes.c_uint8)), 600000,
                                      ctypes.cast(b, ctypes.POINTER(ctypes.c_uint8)), 600000,
                                      ctypes.byref(out_ptr), ctypes.byref(out_len)), 1)


if __name__ == "__main__":
    unittest.main()
