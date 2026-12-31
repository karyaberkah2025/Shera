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

    def _compile_and_instantiate(self, directory):
        # The C harness calls the real generated function and exposes its
        # tag/value fields separately, avoiding assumptions about the
        # compiler's platform-specific struct-return calling convention.
        harness = """
static shera_result_int_int sssv_test_result;
void sssv_test_invoke(int64_t balance, bool permitted) {
    sssv_test_result = shera_main(balance, permitted);
}
int32_t sssv_test_tag(void) { return sssv_test_result.tag; }
int64_t sssv_test_value(void) { return sssv_test_result.value; }
"""
        c_path = Path(directory) / "sssv_p4b.c"
        wasm_path = Path(directory) / "sssv_p4b.wasm"
        c_path.write_text(self.source + "\n" + harness, encoding="utf-8")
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
        return store, exports

    def test_success_parity_matches_interpreter(self):
        with tempfile.TemporaryDirectory(prefix="shera-p4b-") as directory:
            store, exports = self._compile_and_instantiate(directory)
            invoke = exports["sssv_test_invoke"]
            get_tag = exports["sssv_test_tag"]
            get_value = exports["sssv_test_value"]
            for balance, permitted in [(417, True), (417, False)]:
                with self.subTest(balance=balance, permitted=permitted):
                    expected = Interpreter(self.program).call("main", [balance, permitted])
                    invoke(store, balance, permitted)
                    actual = {
                        "tag": "ResultOk" if get_tag(store) == 0 else "ResultErr",
                        "value": get_value(store),
                    }
                    self.assertEqual(
                        actual,
                        {"tag": expected["tag"], "value": expected["values"][0]},
                    )

    def test_ask_guard_breach_traps_in_wasmtime(self):
        with tempfile.TemporaryDirectory(prefix="shera-p4b-") as directory:
            store, exports = self._compile_and_instantiate(directory)
            with self.assertRaises(wasmtime.Trap):
                exports["sssv_test_invoke"](store, -1, True)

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
