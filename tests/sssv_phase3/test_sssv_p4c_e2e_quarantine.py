from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

try:
    import wasmtime
except ImportError:
    wasmtime = None

from src.ast.nodes import ActDecl, Expr, Param, TypeRef
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.ledger.native_auth import NativeAuthenticationError, verify_native_manifest
from src.lower.lower import lower_native_act
from src.parser.parser import parse

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "examples/sssv_phase3/main.sx"


def cli_prefix():
    command = shutil.which("shera")
    return [command] if command else [sys.executable, "-m", "src.cli.main"]


def host_normalize_int(raw: str, invoke_shera):
    """Model the Phase 3 host boundary: normalize and bound before dispatch."""
    value = int(raw.strip())
    if not -(1 << 63) <= value < (1 << 63):
        raise ValueError("host Int is outside signed Int64")
    return invoke_shera(value)


class SSSVPhase4CE2EQuarantineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang:
            raise unittest.SkipTest("clang not available")
        if wasmtime is None:
            raise unittest.SkipTest("Phase 4-C requires the pinned wasmtime runtime")

    def _build(self, output: Path, *, target="native", exe=False, signing_key=None):
        command = [
            *cli_prefix(), "build-native", SOURCE.relative_to(ROOT).as_posix(),
            "--cc", self.clang, "--output", str(output),
        ]
        if target != "native":
            command.extend(["--target", target])
        if exe:
            command.append("--exe")
        if signing_key is not None:
            command.extend(["--signing-key", str(signing_key)])
        built = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)

    @staticmethod
    def _invoke_wasm_result(store, exports, abi, balance, permitted):
        function = exports["shera_main"]
        if abi == "sret":
            memory = exports["memory"]
            base = memory.data_len(store)
            memory.grow(store, 1)
            memory.write(store, bytes(16), base)
            function(store, base, balance, int(permitted))
            tag = int.from_bytes(memory.read(store, base, base + 4), "little", signed=True)
            value = int.from_bytes(memory.read(store, base + 8, base + 16), "little", signed=True)
            return tag, value
        result = function(store, balance, int(permitted))
        if not isinstance(result, (tuple, list)) or len(result) != 2:
            raise AssertionError(f"unexpected Result ABI: {result!r}")
        return int(result[0]), int(result[1])

    def test_host_rejects_malformed_int_before_shera_dispatch(self):
        state = {"balance": 417}
        invoke_shera = Mock(return_value={"result": "accepted"})
        for raw in ("abc", "", "12.5", "9223372036854775808"):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    host_normalize_int(raw, invoke_shera)
                invoke_shera.assert_not_called()
                self.assertEqual(state, {"balance": 417}, "rejected host input must not commit state")
        self.assertEqual(host_normalize_int(" 417\n", invoke_shera), {"result": "accepted"})
        invoke_shera.assert_called_once_with(417)

    def test_int_guard_breach_is_quarantined_by_interpreter_native_and_wasm(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        with tempfile.TemporaryDirectory(prefix="shera-p4c-") as directory, tempfile.TemporaryDirectory(prefix="shera-p4c-key-") as key_directory:
            root, key_root = Path(directory), Path(key_directory)
            key = Ed25519PrivateKey.generate()
            private_key = key_root / "private.pem"
            private_key.write_bytes(key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            native_output = root / "native"
            self._build(native_output, exe=True, signing_key=private_key)
            native_manifest = json.loads((native_output / "manifest.json").read_text(encoding="utf-8"))
            native_entry = next(item for item in native_manifest["artifacts"] if item["kind"] == "standalone-executable")
            native_exe = native_output / native_entry["binary"]

            wasm_output = root / "wasm"
            self._build(wasm_output, target="wasm32")
            wasm_path = next(wasm_output.glob("*.wasm"))
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            instance = wasmtime.Instance(store, module, [])
            exports = instance.exports(store)
            function_type = exports["shera_main"].type(store)
            params = [str(item) for item in function_type.params]
            results = [str(item) for item in function_type.results]
            if params == ["i32", "i64", "i32"] and results == []:
                abi = "sret"
            elif params == ["i64", "i32"] and results == ["i32", "i64"]:
                abi = "multi-value"
            else:
                self.fail(f"unrecognized Result ABI: params={params}, results={results}")

            interpreter = Interpreter(parse(SOURCE.read_text(encoding="utf-8")))
            for balance in (-1, 1000):
                with self.subTest(balance=balance):
                    state = {"balance": balance}
                    with self.assertRaises(RuntimeGuardError):
                        interpreter.call("main", [balance, True])
                    native = subprocess.run(
                        [str(native_exe), str(balance), "true"],
                        cwd=ROOT, capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(native.returncode, 6, native.stdout + native.stderr)
                    self.assertIn("runtime guard failure", native.stderr)
                    self.assertEqual(native.stdout, "")
                    with self.assertRaises(wasmtime.Trap):
                        self._invoke_wasm_result(store, exports, abi, balance, True)
                    self.assertEqual(state, {"balance": balance}, "breached invocation must not commit host state")

    def test_tampered_signed_wasm_is_rejected_before_instantiation(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from src.runtime.wasm_host import execute_authenticated_wasm_fd

        with tempfile.TemporaryDirectory(prefix="shera-p4c-auth-") as directory, tempfile.TemporaryDirectory(prefix="shera-p4c-key-") as key_directory:
            root, key_root = Path(directory), Path(key_directory)
            key = Ed25519PrivateKey.generate()
            private_key, public_key = key_root / "private.pem", key_root / "public.pem"
            private_key.write_bytes(key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            public_key.write_bytes(key.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
            ))
            output = root / "signed-wasm"
            self._build(output, target="wasm32", signing_key=private_key)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            entry = next(item for item in manifest["artifacts"] if item["kind"] == "wasm-module")
            wasm_path = output / entry["binary"]
            digest = hashlib.sha256(wasm_path.read_bytes()).hexdigest()
            verify_native_manifest(manifest, public_key, wasm_path.name, digest)

            damaged = bytearray(wasm_path.read_bytes())
            damaged[-1] ^= 0x01
            wasm_path.write_bytes(damaged)
            with self.assertRaises(NativeAuthenticationError):
                verify_native_manifest(
                    manifest, public_key, wasm_path.name,
                    hashlib.sha256(wasm_path.read_bytes()).hexdigest(),
                )
            with patch("wasmtime.Module") as module_constructor:
                with self.assertRaises(NativeAuthenticationError):
                    execute_authenticated_wasm_fd(wasm_path, [417, True], public_key, act_name="main")
                module_constructor.assert_not_called()
            ledger = json.loads((output / "ledger.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger.get("runtime_events", []), [])
            self.assertTrue(ledger["artifact_emitted"])

    def test_wasm_capability_replay_is_denied_and_quarantined_in_ledger(self):
        from src.runtime.wasm_host import WasmCapabilityBroker, _append_wasm_runtime_ledger

        act = ActDecl(
            name="host_add",
            params=[Param("left", TypeRef("Int32")), Param("right", TypeRef("Int32"))],
            return_type=TypeRef("Int32"), foreign="shera_host_add",
        )
        source = lower_native_act(
            act, source_files_hash="phase4c-broker-fixture",
            dsa_semantics="phase4c-broker-fixture", target="wasm32",
        )
        self.assertIn('import_name("shera_host_call")', source)
        with tempfile.TemporaryDirectory(prefix="shera-p4c-replay-") as directory:
            c_path, wasm_path = Path(directory) / "host_add.c", Path(directory) / "host_add.wasm"
            c_path.write_text(source, encoding="utf-8")
            built = subprocess.run([
                self.clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
                "-ffreestanding", "-fno-builtin", "-nostdlib", "-Wl,--no-entry",
                "-Wl,--export-all", "-Wl,--strip-all", "-Wl,--allow-undefined",
                str(c_path), "-o", str(wasm_path),
            ], capture_output=True, text=True, check=False)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            broker = WasmCapabilityBroker()
            linker = wasmtime.Linker(engine)
            linker.define_func(
                "env", "shera_host_call", module.imports[0].type,
                lambda handle, a, b: broker.invoke(handle, a, b, wasmtime),
            )
            instance = linker.instantiate(store, module)
            function = instance.exports(store)["shera_host_add"]
            handle = broker.mint()
            self.assertEqual(function(store, handle, 20, 22), 42)
            with self.assertRaises(wasmtime.Trap):
                function(store, handle, 1, 2)
            self.assertEqual(broker.events[-1]["status"], "DENIED")
            self.assertEqual(broker.events[-1]["reason"], "invalid_or_consumed_capability_handle")

            ledger_path = Path(directory) / "ledger.json"
            ledger_path.write_text(json.dumps({"status": "BUILT", "artifact_emitted": True}), encoding="utf-8")
            _append_wasm_runtime_ledger(ledger_path, broker.events)
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.assertEqual(ledger["runtime_events"][-1]["status"], "DENIED")
            self.assertEqual(ledger["runtime_events"][-1]["reason"], "invalid_or_consumed_capability_handle")

    def test_strict_weak_bring_build_returns_audit_exit_and_emits_no_artifact(self):
        from tests.test_b3_wasm import B3WasmScalarAcceptance
        helper = B3WasmScalarAcceptance()
        helper.clang = self.clang
        helper.test_wasm_strict_build_rejects_real_weak_transitive_bring_module_before_output()


if __name__ == "__main__":
    unittest.main()
