from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.dsa.range_proof import verify_int_range
from src.dsa.solver import DSA_SEMANTICS
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import lower_native_act
from src.parser.parser import parse

try:
    import wasmtime
except ImportError:  # CI installs the pinned runtime; local environments may omit it.
    wasmtime = None


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/sssv_phase3/main.sx"
SOURCE_RELATIVE = Path("examples/sssv_phase3/main.sx")
SOURCE_HASH = "0" * 64
COMMAND = shutil.which("shera") or sys.executable


def cli_prefix():
    return [COMMAND] if COMMAND != sys.executable else [sys.executable, "-m", "src.cli.main"]


# One canonical input/expected-output contract shared by all three backends.
PARITY_VECTORS = (
    (417, True,  ("OK", 0, 418)),
    (417, False, ("OK", 1, 417)),
    (0,   True,  ("OK", 0, 1)),
    (999, True,  ("OK", 0, 1000)),
    (999, False, ("OK", 1, 999)),
    (-1,  True,  ("GUARD_BREACH", None, None)),
    (1000, True, ("GUARD_BREACH", None, None)),
)


def _normalize_result(result):
    if not isinstance(result, dict):
        raise AssertionError(f"unexpected Result payload: {result!r}")
    tag_name = result.get("tag")
    values = result.get("values")
    if tag_name not in ("ResultOk", "ResultErr") or not isinstance(values, list) or len(values) != 1:
        raise AssertionError(f"unexpected Result shape: {result!r}")
    return ("OK", 0 if tag_name == "ResultOk" else 1, int(values[0]))


class Test3BackendParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if wasmtime is None:
            raise unittest.SkipTest("P1-A v2 requires the pinned wasmtime Python runtime")
        cls.program = parse(SOURCE.read_text(encoding="utf-8"))
        cls.interpreter = Interpreter(cls.program)
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-p1a-v2-")
        cls.root = Path(cls.temp.name)

        # Build the exact checked-in fixture as a signed native executable.
        key = Ed25519PrivateKey.generate()
        private_key = cls.root / "native-private.pem"
        private_key.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        native_output = cls.root / "native"
        built = subprocess.run(
            [*cli_prefix(), "build-native", SOURCE_RELATIVE.as_posix(),
             "--output", str(native_output), "--signing-key", str(private_key), "--exe"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if built.returncode != 0:
            raise AssertionError("native build failed:\n" + built.stdout + built.stderr)
        manifest = json.loads((native_output / "manifest.json").read_text(encoding="utf-8"))
        entry = next(item for item in manifest["artifacts"] if item["act"] == "main")
        cls.native_executable = native_output / entry["binary"]

        # Compile the same act for WASM using the already-certified P2-B lowering path.
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang:
            raise unittest.SkipTest("P1-A v2 requires clang-18 or clang")
        act = next(item for item in cls.program.acts if item.name == "main")
        report, range_proof = verify_int_range(
            cls.program, act, SOURCE_HASH, tier=3, native_abi_inputs=True
        )
        if report.verdict != "PROVEN" or range_proof is None:
            raise AssertionError(f"WASM input/payload range proof not PROVEN: {report.to_dict()}")
        wasm_source = lower_native_act(
            act, source_files_hash=SOURCE_HASH, dsa_semantics=DSA_SEMANTICS,
            range_proof=range_proof, program=cls.program, target="wasm32",
        )
        c_path = cls.root / "sssv_p1a_v2.c"
        cls.wasm_path = cls.root / "sssv_p1a_v2.wasm"
        c_path.write_text(wasm_source, encoding="utf-8")
        wasm_built = subprocess.run(
            [cls.clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
             "-ffreestanding", "-fno-builtin", "-nostdlib",
             "-Wl,--no-entry", "-Wl,--export-all", "-Wl,--strip-all",
             "-Wl,--allow-undefined", str(c_path), "-o", str(cls.wasm_path)],
            capture_output=True, text=True, check=False,
        )
        if wasm_built.returncode != 0:
            raise AssertionError("WASM compilation failed:\n" + wasm_built.stdout + wasm_built.stderr)

        engine = wasmtime.Engine()
        module = wasmtime.Module.from_file(engine, str(cls.wasm_path))
        cls.wasm_store = wasmtime.Store(engine)
        instance = wasmtime.Instance(cls.wasm_store, module, [])
        cls.wasm_exports = instance.exports(cls.wasm_store)
        export_type = cls.wasm_exports["shera_main"].type(cls.wasm_store)
        param_types = [str(item) for item in export_type.params]
        result_types = [str(item) for item in export_type.results]
        if param_types == ["i32", "i64", "i32"] and result_types == []:
            cls.wasm_abi = "sret"
            if "memory" not in cls.wasm_exports:
                raise AssertionError("sret WASM export has no exported memory")
        elif param_types == ["i64", "i32"] and result_types == ["i32", "i64"]:
            cls.wasm_abi = "multi-value"
        else:
            raise AssertionError(
                "Unrecognized WASM Result<Int,Int> export ABI: "
                f"params={param_types}, results={result_types}"
            )
        print(
            "WASM shera_main export introspection: "
            f"params={param_types}, results={result_types}, selected_abi={cls.wasm_abi}"
        )

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temp"):
            cls.temp.cleanup()

    def _interpreter_result(self, balance, permitted):
        try:
            result = self.interpreter.call("main", [balance, permitted])
        except RuntimeGuardError:
            return ("GUARD_BREACH", None, None)
        return _normalize_result(result)

    def _native_result(self, balance, permitted):
        completed = subprocess.run(
            [str(self.native_executable), str(balance), "true" if permitted else "false"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if completed.returncode == 6 and "runtime guard failure" in completed.stderr:
            return ("GUARD_BREACH", None, None)
        if completed.returncode != 0:
            raise AssertionError(
                f"native exited {completed.returncode}; stdout={completed.stdout!r}; "
                f"stderr={completed.stderr!r}"
            )
        payload = json.loads(completed.stdout)
        return _normalize_result(payload["result"])

    def _wasm_result(self, balance, permitted):
        function = self.wasm_exports["shera_main"]
        try:
            if self.wasm_abi == "sret":
                memory = self.wasm_exports["memory"]
                scratch = memory.data_len(self.wasm_store)
                required_end = scratch + 16
                current_size = memory.data_len(self.wasm_store)
                if required_end > current_size:
                    pages = (required_end - current_size + 65535) // 65536
                    memory.grow(self.wasm_store, pages)
                memory.write(self.wasm_store, bytes(16), scratch)
                function(self.wasm_store, scratch, balance, int(permitted))
                tag = int.from_bytes(
                    memory.read(self.wasm_store, scratch, scratch + 4), "little", signed=True
                )
                value = int.from_bytes(
                    memory.read(self.wasm_store, scratch + 8, scratch + 16),
                    "little", signed=True,
                )
            else:
                returned = function(self.wasm_store, balance, int(permitted))
                if not isinstance(returned, (tuple, list)) or len(returned) != 2:
                    raise AssertionError(f"unexpected multi-value Result return: {returned!r}")
                tag, value = int(returned[0]), int(returned[1])
        except wasmtime.Trap:
            return ("GUARD_BREACH", None, None)
        if tag not in (0, 1):
            raise AssertionError(f"invalid WASM Result tag: {tag}")
        return ("OK", tag, value)

    def test_interpreter_vectors(self):
        for balance, permitted, expected in PARITY_VECTORS:
            with self.subTest(backend="interpreter", balance=balance, permitted=permitted):
                self.assertEqual(self._interpreter_result(balance, permitted), expected)

    def test_native_vectors(self):
        for balance, permitted, expected in PARITY_VECTORS:
            with self.subTest(backend="native", balance=balance, permitted=permitted):
                self.assertEqual(self._native_result(balance, permitted), expected)

    def test_wasm_vectors(self):
        for balance, permitted, expected in PARITY_VECTORS:
            with self.subTest(backend="wasm", balance=balance, permitted=permitted):
                self.assertEqual(self._wasm_result(balance, permitted), expected)

    def test_three_backend_differential_parity(self):
        for balance, permitted, expected in PARITY_VECTORS:
            with self.subTest(balance=balance, permitted=permitted):
                interpreter = self._interpreter_result(balance, permitted)
                native = self._native_result(balance, permitted)
                wasm = self._wasm_result(balance, permitted)
                self.assertEqual(interpreter, native, "Interpreter/Native semantic mismatch")
                self.assertEqual(native, wasm, "Native/WASM semantic mismatch")
                self.assertEqual(interpreter, expected, "Backend result differs from vector contract")


if __name__ == "__main__":
    unittest.main()
