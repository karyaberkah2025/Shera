import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.ast.nodes import ActDecl, Expr, Param, Program, Stmt, TypeRef
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import NativeLoweringError, lower_native_act
from src.ledger.native_auth import NativeAuthenticationError, verify_native_manifest

try:
    import wasmtime
except ImportError:  # CI pins wasmtime; local environments may not have it.
    wasmtime = None


class B3WasmScalarAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang or wasmtime is None:
            raise unittest.SkipTest("B3 requires clang and the pinned wasmtime Python runtime")

    @staticmethod
    def _act(name="increment", guarded=False):
        x = Expr("ident", "x")
        asks = [Expr("binary", ">", [x, Expr("number", 0)])] if guarded else []
        return ActDecl(
            name=name,
            params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            asks=asks,
            body=[Stmt("give", expr=x)],
        )

    def _compile(self, act, directory):
        source = lower_native_act(
            act,
            source_files_hash="b3-test-source",
            dsa_semantics="b3-test-dsa",
            target="wasm32",
        )
        self.assertIn("__builtin_trap()", source)
        self.assertNotIn("abort()", source)
        self.assertNotIn("setjmp.h", source)
        c_path = Path(directory) / f"{act.name}.c"
        wasm_path = Path(directory) / f"{act.name}.wasm"
        c_path.write_text(source, encoding="utf-8")
        built = subprocess.run(
            [
                self.clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
                "-ffreestanding", "-fno-builtin", "-nostdlib",
                "-Wl,--no-entry", "-Wl,--export-all", "-Wl,--strip-all",
                str(c_path), "-o", str(wasm_path),
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        return wasm_path

    def _invoke(self, wasm_path, export, *args):
        engine = wasmtime.Engine()
        module = wasmtime.Module.from_file(engine, str(wasm_path))
        store = wasmtime.Store(engine)
        instance = wasmtime.Instance(store, module, [])
        return instance.exports(store)[export](store, *args)

    def test_wasm_scalar_emitter_reuses_c_lowerer_and_records_target(self):
        act = self._act()
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile(act, directory)
            self.assertTrue(wasm_path.is_file())
            source = (Path(directory) / "increment.c").read_text(encoding="utf-8")
            self.assertIn("target=wasm32", source)
            self.assertEqual(self._invoke(wasm_path, "shera_increment", 7), 7)

    def test_interpreter_and_wasmtime_match_same_scalar_fixture(self):
        act = self._act()
        program = Program("B3Scalar", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile(act, directory)
            interpreter = Interpreter(program)
            for value in (-128, -17, -1, 0, 1, 19, 127):
                self.assertEqual(
                    self._invoke(wasm_path, "shera_increment", value),
                    interpreter.call("increment", [value]),
                )

    def test_guard_failure_is_wasm_trap_and_interpreter_runtime_guard(self):
        act = self._act("guarded", guarded=True)
        program = Program("B3Guard", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile(act, directory)
            with self.assertRaises(RuntimeGuardError):
                Interpreter(program).call("guarded", [-1])
            with self.assertRaises(wasmtime.Trap):
                self._invoke(wasm_path, "shera_guarded", -1)

    def test_aggregate_and_foreign_boundaries_are_explicitly_rejected_not_stubbed(self):
        aggregate = ActDecl(
            name="aggregate",
            params=[Param("xs", TypeRef("List<Int>"))],
            return_type=TypeRef("Int8"),
            body=[Stmt("give", expr=Expr("number", 0))],
        )
        foreign = ActDecl(
            name="foreign_call",
            params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            foreign="host_call",
        )
        for act, expected in (
            (aggregate, "scalar F3-A1"),
            (foreign, "capability-handle ABI"),
        ):
            with self.subTest(act=act.name):
                with self.assertRaisesRegex(NativeLoweringError, expected):
                    lower_native_act(
                        act,
                        source_files_hash="b3-test-source",
                        dsa_semantics="b3-test-dsa",
                        program=Program("B3Reject", [], acts=[act]),
                        target="wasm32",
                    )


    def test_cli_build_signs_wasm_and_tampering_is_rejected(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            private_key = Ed25519PrivateKey.generate()
            private_path = root / "signing.pem"
            public_path = root / "trust.pem"
            private_path.write_bytes(private_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            public_path.write_bytes(private_key.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            ))
            output = root / "wasm-build"
            built = subprocess.run(
                [
                    "shera", "build-native", "examples/native_exe/verified_algorithm.sx",
                    "--target=wasm32", "--cc", self.clang, "--policy=strict",
                    "--signing-key", str(private_path), "--output", str(output),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["artifact_kind"], "wasm-module")
            self.assertEqual(manifest["lowering_semantics"].split("+target=")[-1], "wasm32")
            self.assertIn("module_ledgers", manifest)
            entry = manifest["artifacts"][0]
            artifact = output / entry["binary"]
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            verify_native_manifest(manifest, public_path, artifact.name, digest)
            damaged = bytearray(artifact.read_bytes())
            damaged[-1] ^= 0x01
            artifact.write_bytes(damaged)
            with self.assertRaises(NativeAuthenticationError):
                verify_native_manifest(
                    manifest, public_path, artifact.name,
                    hashlib.sha256(artifact.read_bytes()).hexdigest(),
                )

    def test_wasm_build_target_is_exposed_by_cli(self):
        completed = subprocess.run(
            ["shera", "build-native", "--help"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("--target", completed.stdout)
        self.assertIn("wasm32", completed.stdout)


if __name__ == "__main__":
    unittest.main()
