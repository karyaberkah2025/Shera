from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.checker.checker import check
from src.parser.parser import parse


EXAMPLE = Path("examples/shared_object/ffi_demo.sx")
IMPLEMENTATION = Path("native/ffi_impl.c")
COMMAND = shutil.which("shera") or "shera"


class F4VerifiedFFIBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-f4-")
        cls.root = Path(cls.temp.name)
        cls.output = cls.root / "native"
        built = subprocess.run(
            [
                COMMAND, "build-native", str(EXAMPLE),
                "--link-source", str(IMPLEMENTATION),
                "--output", str(cls.output),
            ],
            capture_output=True, text=True, check=False,
        )
        if built.returncode != 0:
            raise AssertionError(
                f"F4 native build failed ({built.returncode}):\n{built.stdout}\n{built.stderr}"
            )
        cls.ledger = json.loads((cls.output / "ledger.json").read_text(encoding="utf-8"))
        cls.entry = next(item for item in cls.ledger["acts"] if item["act"] == "external_hash")
        cls.library_path = cls.output / cls.entry["binary"]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_f4_p1_native_stub_links_and_executes_c_implementation(self):
        self.assertEqual(self.ledger["status"], "BUILT")
        self.assertTrue(self.ledger["artifact_emitted"])
        self.assertTrue(self.entry["ffi_boundary"])
        self.assertEqual(self.entry["kind"], "foreign")
        self.assertEqual(self.entry["foreign_symbol"], "ffi_external_hash")
        self.assertEqual(self.entry["boundary_guards"]["status"], "ACTIVE")
        self.assertEqual(self.entry["boundary_guards"]["vow_semantics"], "ASSUMED_RUNTIME_ASSERTION")
        self.assertTrue(self.entry["assumption_recorded"])
        self.assertEqual(self.entry["verdict"], "UNKNOWN")
        self.assertEqual(self.entry["semantic_proof"], "NOT_ISSUED")
        self.assertEqual(self.entry["guard_decision"], "retained")
        self.assertTrue(self.entry["guards_retained"])
        self.assertFalse(self.entry["guards_removed"])
        self.assertEqual(self.entry["ask_boundary_guards"], 1)
        self.assertEqual(self.entry["vow_boundary_guards"], 1)
        self.assertIn("native/ffi_impl.c", self.ledger["link_sources"])
        self.assertEqual(
            self.ledger["link_source_hashes"]["native/ffi_impl.c"],
            hashlib.sha256(IMPLEMENTATION.read_bytes()).hexdigest(),
        )
        generated = next(self.output.glob("*.c")).read_text(encoding="utf-8")
        ask_at = generated.index("data) > (0)")
        call_at = generated.index("= ffi_external_hash(data);")
        vow_at = generated.index("shera_result) >= (0)")
        self.assertLess(ask_at, call_at)
        self.assertLess(call_at, vow_at)
        library = ctypes.CDLL(str(self.library_path))
        function = library.shera_external_hash
        function.argtypes = [ctypes.c_int32]
        function.restype = ctypes.c_int32
        self.assertEqual(function(7), 7)

    def test_f4_p2_ask_guard_rejects_before_calling_external_c(self):
        marker = self.root / "ffi-called.txt"
        env = dict(os.environ)
        env["SHERA_FFI_CALL_MARKER"] = str(marker)
        script = (
            "import ctypes,sys; "
            "lib=ctypes.CDLL(sys.argv[1]); "
            "fn=lib.shera_external_hash; "
            "fn.argtypes=[ctypes.c_int32]; fn.restype=ctypes.c_int32; "
            "fn(-1)"
        )
        failed = subprocess.run(
            [sys.executable, "-c", script, str(self.library_path)],
            capture_output=True, text=True, env=env, check=False,
        )
        self.assertNotEqual(failed.returncode, 0, "ask violation did not trap")
        self.assertFalse(
            marker.exists(),
            "foreign C implementation ran even though the Shera ask guard failed",
        )

    def test_f4_p3_vow_guard_rejects_an_invalid_external_return(self):
        c_file = next(self.output.glob("*.c"))
        bad_impl = self.root / "ffi_impl_bad.c"
        bad_impl.write_text(
            "#include <stdint.h>\n"
            "int32_t ffi_external_hash(int32_t data) { (void)data; return -1; }\n",
            encoding="utf-8",
        )
        bad_library = self.root / "ffi_bad.so"
        compiler = shutil.which("cc")
        self.assertIsNotNone(compiler, "C compiler is required for F4 acceptance")
        built = subprocess.run(
            [compiler, "-std=c11", "-O2", "-fPIC", "-shared",
             str(c_file), str(bad_impl), "-o", str(bad_library)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        script = (
            "import ctypes,sys; "
            "lib=ctypes.CDLL(sys.argv[1]); "
            "fn=lib.shera_external_hash; "
            "fn.argtypes=[ctypes.c_int32]; fn.restype=ctypes.c_int32; "
            "fn(7)"
        )
        failed = subprocess.run(
            [sys.executable, "-c", script, str(bad_library)],
            capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(failed.returncode, 0, "vow violation did not trap")

    def test_f4_compat_legacy_interpreter_foreign_stub_body_still_typechecks(self):
        program = parse("""realm legacy.host
act read [data ~ Int32] give Int32
    foreign "legacy.read"
{
    give data
}
""")
        self.assertEqual(check(program).errors, [])

    def test_f4_n1_foreign_act_requires_both_boundary_contracts(self):
        program = parse("""realm examples.ffi_without_pact
act external_hash [data ~ Int32] give Int32
    foreign "ffi_external_hash"
{
}
""")
        errors = check(program).errors
        self.assertTrue(any("requires at least one ask" in item for item in errors), errors)
        self.assertTrue(any("requires at least one vow" in item for item in errors), errors)

    def test_f4_x1_strict_policy_rejects_unprovable_foreign_vow(self):
        strict_output = self.root / "strict-native"
        rejected = subprocess.run(
            [
                COMMAND, "build-native", str(EXAMPLE),
                "--link-source", str(IMPLEMENTATION),
                "--policy", "strict",
                "--output", str(strict_output),
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(rejected.returncode, 5, rejected.stdout + rejected.stderr)
        ledger = json.loads((strict_output / "ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["status"], "UNKNOWN")
        self.assertEqual(ledger["rejection"]["act"], "external_hash")
        self.assertIn("foreign", ledger["rejection"]["reason"])
        self.assertFalse(ledger["artifact_emitted"])
        self.assertFalse(list(strict_output.glob("*.so")))


if __name__ == "__main__":
    unittest.main()
