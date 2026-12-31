from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import wasmtime
except ImportError:  # CI pins the runtime; local environments may omit it.
    wasmtime = None

from src.dsa.range_proof import verify_int_range
from src.dsa.solver import DSA_SEMANTICS
from src.interp.interpreter import Interpreter
from src.lower.lower import NativeLoweringError, lower_native_act
from src.parser.parser import parse


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/sssv_phase3/main.sx"
SOURCE_HASH = "0" * 64


class SSSVPhase4BWasmResultABITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang or wasmtime is None:
            raise unittest.SkipTest("P2-B requires clang and the pinned wasmtime Python runtime")

    def setUp(self):
        self.program = parse(SOURCE.read_text(encoding="utf-8"))
        self.act = next(act for act in self.program.acts if act.name == "main")
        report, self.range_proof = verify_int_range(
            self.program, self.act, SOURCE_HASH, tier=3, native_abi_inputs=True
        )
        self.assertEqual(report.verdict, "PROVEN", report.to_dict())
        self.assertIsNotNone(self.range_proof)
        self.assertEqual(self.range_proof.input_domain, "native-int64-abi")
        self.source = lower_native_act(
            self.act,
            source_files_hash=SOURCE_HASH,
            dsa_semantics=DSA_SEMANTICS,
            range_proof=self.range_proof,
            program=self.program,
            target="wasm32",
        )
        self.assertIn("__builtin_trap()", self.source)
        self.assertNotIn("setjmp.h", self.source)
        self.assertNotIn("stdlib.h", self.source)
        self.assertNotIn("abort(", self.source)
        self.assertIn('_Static_assert(sizeof(shera_result_int_int) == 16, "Result ABI size");', self.source)
        self.assertIn('_Static_assert(offsetof(shera_result_int_int, value) == 8, "Result ABI value offset");', self.source)

    def _compile_and_instantiate(self, directory):
        c_path = Path(directory) / "sssv_p4b.c"
        wasm_path = Path(directory) / "sssv_p4b.wasm"
        c_path.write_text(self.source, encoding="utf-8")
        built = subprocess.run(
            [
                self.clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
                "-ffreestanding", "-fno-builtin", "-nostdlib",
                "-Wl,--no-entry", "-Wl,--export-all", "-Wl,--strip-all",
                "-Wl,--allow-undefined", str(c_path), "-o", str(wasm_path),
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        engine = wasmtime.Engine()
        module = wasmtime.Module.from_file(engine, str(wasm_path))
        store = wasmtime.Store(engine)
        instance = wasmtime.Instance(store, module, [])
        exports = instance.exports(store)
        result_fn = exports["shera_main"]
        fn_type = result_fn.type(store)
        param_types = [str(item) for item in fn_type.params]
        result_types = [str(item) for item in fn_type.results]
        print(f"WASM shera_main export: params={param_types}, results={result_types}")
        if param_types == ["i32", "i64", "i32"] and result_types == []:
            abi = "sret"
            self.assertIn("memory", exports)
        elif param_types == ["i64", "i32"] and result_types == ["i32", "i64"]:
            abi = "multi-value"
        else:
            self.fail(
                "Unrecognized WASM Result<Int,Int> export ABI: "
                f"params={param_types}, results={result_types}"
            )
        return store, exports, abi

    @staticmethod
    def _invoke_result(store, exports, abi, balance, permitted):
        function = exports["shera_main"]
        if abi == "sret":
            memory = exports["memory"]
            base = memory.data_len(store)
            required = 16
            pages = (required + 65535) // 65536
            if pages:
                memory.grow(store, pages)
            memory.write(store, bytes(required), base)
            function(store, base, balance, int(permitted))
            tag = int.from_bytes(memory.read(store, base, base + 4), "little", signed=True)
            value = int.from_bytes(memory.read(store, base + 8, base + 16), "little", signed=True)
            return tag, value
        result = function(store, balance, int(permitted))
        if not isinstance(result, (tuple, list)) or len(result) != 2:
            raise AssertionError(f"unexpected multi-value Result return: {result!r}")
        return int(result[0]), int(result[1])

    def test_success_parity_matches_interpreter(self):
        with tempfile.TemporaryDirectory(prefix="shera-p4b-") as directory:
            store, exports, abi = self._compile_and_instantiate(directory)
            for balance, permitted in [
                (417, True), (417, False), (0, True), (999, True), (999, False)
            ]:
                with self.subTest(balance=balance, permitted=permitted):
                    expected = Interpreter(self.program).call("main", [balance, permitted])
                    tag, value = self._invoke_result(store, exports, abi, balance, permitted)
                    actual = {
                        "tag": "ResultOk" if tag == 0 else "ResultErr",
                        "value": value,
                    }
                    self.assertEqual(
                        actual,
                        {"tag": expected["tag"], "value": expected["values"][0]},
                    )

    def test_ask_guard_breach_traps_in_wasmtime(self):
        with tempfile.TemporaryDirectory(prefix="shera-p4b-") as directory:
            store, exports, abi = self._compile_and_instantiate(directory)
            for balance, permitted in [(-1, True), (1000, True)]:
                with self.subTest(balance=balance, permitted=permitted):
                    with self.assertRaises(wasmtime.Trap):
                        self._invoke_result(store, exports, abi, balance, permitted)

    def test_unbounded_result_without_certificate_is_rejected(self):
        program = parse("""realm tests.sssv_p4b_unbounded
act unbounded [balance ~ Int, permitted ~ Bool] give Result<Int,Int>
{
    give flow permitted then ResultOk[balance + 1] else ResultErr[balance]
}
""")
        act = program.acts[0]
        report, proof = verify_int_range(
            program, act, SOURCE_HASH, tier=3, native_abi_inputs=True
        )
        self.assertNotEqual(report.verdict, "PROVEN", report.to_dict())
        self.assertIsNone(proof)
        with self.assertRaisesRegex(NativeLoweringError, "payload range certificate"):
            lower_native_act(
                act,
                source_files_hash=SOURCE_HASH,
                dsa_semantics=DSA_SEMANTICS,
                range_proof=proof,
                program=program,
                target="wasm32",
            )


if __name__ == "__main__":
    unittest.main()
