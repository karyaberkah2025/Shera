from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import redirect_stderr, redirect_stdout
import io

from src.cli.main import main
from src.compiler.monomorphize import monomorphize_program
from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter
from src.parser.parser import parse
from tests.test_e4_pipeline import SOURCE as E4_SOURCE

try:
    import wasmtime
except ImportError:  # CI installs the pinned Wasmtime runtime.
    wasmtime = None


class E4WasmGenericBindingAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang or wasmtime is None:
            raise unittest.SkipTest("E4 WASM acceptance requires clang and Wasmtime")
        cls.source_path = Path(__file__).resolve().parents[1] / "examples/generics/max.sx"
        cls.program = monomorphize_program(parse(E4_SOURCE))
        cls.by_name = {act.name: act for act in cls.program.acts}

    def _build_wasm(self, output: Path, *, issuer_patch=None):
        args = [
            "build-native", str(self.source_path), "--target=wasm32",
            "--cc", self.clang, "--output", str(output),
        ]
        if issuer_patch is None:
            return main(args)
        with issuer_patch:
            return main(args)

    def test_each_concrete_specialization_is_independently_proven(self):
        reports = {report.act: report for report in verify_program(self.program, tier=2)}
        self.assertEqual(set(reports), {"max_Int", "max_Text"})
        self.assertEqual(reports["max_Int"].verdict, "PROVEN")
        self.assertEqual(reports["max_Text"].verdict, "PROVEN")
        runtime = Interpreter(self.program)
        self.assertEqual(runtime.call("max_Int", [7, 3]), 7)
        self.assertEqual(runtime.call("max_Int", [2, 9]), 9)
        self.assertEqual(runtime.call("max_Text", ["A", "B"]), "B")
        self.assertEqual(runtime.call("max_Text", ["Z", "B"]), "Z")

    def test_wasm_build_uses_real_dsa_range_issuer_and_executes_concrete_specializations(self):
        from src.dsa.range_proof import verify_int_range

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "wasm"
            issued = []

            def issue_and_capture(*args, **kwargs):
                result = verify_int_range(*args, **kwargs)
                issued.append((args, kwargs, result))
                return result

            with patch("src.dsa.range_proof.verify_int_range", side_effect=issue_and_capture) as issuer:
                with redirect_stdout(io.StringIO()):
                    status = self._build_wasm(output)
            self.assertEqual(status, 0)
            int_calls = [
                item for item in issued
                if item[0][1].name == "max_Int"
            ]
            self.assertEqual(len(int_calls), 1)
            self.assertTrue(int_calls[0][1]["native_abi_inputs"])
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            records = {item["act"]: item for item in manifest["acts"]}
            self.assertEqual(records["max_Int"]["range_verdict"], "PROVEN")
            self.assertEqual(records["max_Int"]["range_input_domain"], "native-int64-abi")
            range_report, range_certificate = int_calls[0][2]
            self.assertEqual(range_report.verdict, "PROVEN")
            self.assertIsNotNone(range_certificate)
            from src.lower.lower import LOWERING_SEMANTICS
            self.assertEqual(range_certificate.source_files_hash, manifest["source_files_hash"])
            self.assertEqual(range_certificate.dsa_semantics, manifest["dsa_semantics"])
            self.assertEqual(range_certificate.lowering_semantics, LOWERING_SEMANTICS)

            generated = "\n".join(
                path.read_text(encoding="utf-8")
                for path in output.glob("*.gen.c")
            )
            self.assertIn("shera_max_Int", generated)
            self.assertIn("shera_max_Text", generated)
            self.assertNotIn("shera_max(", generated)
            self.assertNotIn("generic_runtime_dispatch", generated)
            self.assertNotIn("type_dictionary_dispatch", generated)

            int_module = next(output.glob("*max_Int.wasm"))
            text_module = next(output.glob("*max_Text.wasm"))
            runtime = Interpreter(self.program)
            engine = wasmtime.Engine()

            int_wasm = wasmtime.Module.from_file(engine, str(int_module))
            int_store = wasmtime.Store(engine)
            int_instance = wasmtime.Instance(int_store, int_wasm, [])
            int_export = int_instance.exports(int_store)["shera_max_Int"]
            int_type = int_export.type(int_store)
            int_params = [str(value) for value in int_type.params]
            int_results = [str(value) for value in int_type.results]
            self.assertEqual((int_params, int_results), (["i64", "i64"], ["i64"]))
            for left, right in ((7, 3), (2, 9)):
                actual = int_export(int_store, left, right)
                self.assertEqual(actual, runtime.call("max_Int", [left, right]))

            text_wasm = wasmtime.Module.from_file(engine, str(text_module))
            text_store = wasmtime.Store(engine)
            text_instance = wasmtime.Instance(text_store, text_wasm, [])
            text_exports = text_instance.exports(text_store)
            text_export = text_exports["shera_max_Text"]
            text_type = text_export.type(text_store)
            text_params = [str(value) for value in text_type.params]
            text_results = [str(value) for value in text_type.results]
            self.assertEqual((text_params, text_results), (["i32"] * 6, ["i32"]))
            memory = text_exports["memory"]

            def call_text(left: str, right: str) -> str:
                left_bytes, right_bytes = left.encode("utf-8"), right.encode("utf-8")
                scratch = memory.data_len(text_store) - 128
                left_ptr, right_ptr = scratch, scratch + 16
                out_ptr_slot, out_len_slot = scratch + 48, scratch + 52
                memory.write(text_store, left_bytes, left_ptr)
                memory.write(text_store, right_bytes, right_ptr)
                status = text_export(
                    text_store, left_ptr, len(left_bytes),
                    right_ptr, len(right_bytes), out_ptr_slot, out_len_slot,
                )
                self.assertEqual(status, 0)
                result_ptr = int.from_bytes(
                    memory.read(text_store, out_ptr_slot, out_ptr_slot + 4), "little"
                )
                result_len = int.from_bytes(
                    memory.read(text_store, out_len_slot, out_len_slot + 4), "little"
                )
                return bytes(memory.read(text_store, result_ptr, result_ptr + result_len)).decode("utf-8")

            for left, right in (("A", "B"), ("Z", "B")):
                self.assertEqual(
                    call_text(left, right),
                    runtime.call("max_Text", [left, right]),
                )

    def test_wasm_int_build_rejects_unknown_range_without_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "rejected-wasm"
            issuer = patch(
                "src.dsa.range_proof.verify_int_range",
                return_value=(
                    SimpleNamespace(verdict="UNKNOWN", explanation="forced UNKNOWN control"),
                    None,
                ),
            )
            stderr = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
                status = self._build_wasm(output, issuer_patch=issuer)
            self.assertEqual(status, 5)
            self.assertIn("forced UNKNOWN control", stderr.getvalue())
            self.assertTrue(output.is_dir())
            self.assertFalse((output / "manifest.json").exists())
            self.assertEqual(list(output.glob("*.wasm")), [])


if __name__ == "__main__":
    unittest.main()
