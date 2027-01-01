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
            (foreign, "only the registered host operation"),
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



    def _host_add_act(self, vow_positive=False):
        left = Expr("ident", "left")
        right = Expr("ident", "right")
        vows = [Expr("binary", ">", [Expr("result"), Expr("number", 0)])] if vow_positive else []
        return ActDecl(
            name="host_add",
            params=[Param("left", TypeRef("Int32")), Param("right", TypeRef("Int32"))],
            return_type=TypeRef("Int32"),
            vows=vows,
            foreign="shera_host_add",
        )

    def _compile_host_add(self, act, directory):
        source = lower_native_act(
            act, source_files_hash="b3-g2-source", dsa_semantics="b3-g2-dsa",
            target="wasm32",
        )
        self.assertIn('import_name("shera_host_call")', source)
        c_path = Path(directory) / "host_add.c"
        wasm_path = Path(directory) / "host_add.wasm"
        c_path.write_text(source, encoding="utf-8")
        built = subprocess.run([
            self.clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
            "-ffreestanding", "-fno-builtin", "-nostdlib", "-Wl,--no-entry",
            "-Wl,--export-all", "-Wl,--strip-all", "-Wl,--allow-undefined",
            str(c_path), "-o", str(wasm_path),
        ], capture_output=True, text=True)
        self.assertEqual(built.returncode, 0, built.stderr)
        return wasm_path

    def test_wasm_host_import_requires_capability(self):
        from src.runtime.wasm_host import WasmCapabilityBroker
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile_host_add(self._host_add_act(), directory)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            self.assertEqual([(item.module, item.name) for item in module.imports],
                             [("env", "shera_host_call")])
            store = wasmtime.Store(engine)
            broker = WasmCapabilityBroker()
            linker = wasmtime.Linker(engine)
            import_type = module.imports[0].type
            linker.define_func("env", "shera_host_call", import_type,
                               lambda handle, left, right: broker.invoke(handle, left, right, wasmtime))
            instance = linker.instantiate(store, module)
            function = instance.exports(store)["shera_host_add"]
            with self.assertRaises(wasmtime.Trap):
                function(store, 0, 2, 3)
            self.assertEqual(broker.events[-1]["reason"], "invalid_or_missing_capability_handle")
            handle = broker.mint()
            self.assertEqual(function(store, handle, 2, 3), 5)

    def test_wasm_host_result_violates_vow_fails_and_ledger_recorded(self):
        from src.runtime.wasm_host import WasmCapabilityBroker
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile_host_add(self._host_add_act(vow_positive=True), directory)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            broker = WasmCapabilityBroker()
            linker = wasmtime.Linker(engine)
            linker.define_func("env", "shera_host_call", module.imports[0].type,
                               lambda handle, left, right: broker.invoke(handle, left, right, wasmtime))
            instance = linker.instantiate(store, module)
            handle = broker.mint()
            with self.assertRaises(wasmtime.Trap):
                instance.exports(store)["shera_host_add"](store, handle, -7, 2)
            self.assertEqual(broker.calls, 1)
            self.assertEqual(broker.events[-1]["status"], "RETURNED")
            event = {"operation": "shera_host_add", "status": "VOW_FAILURE_OR_POST_IMPORT_TRAP",
                     "assumption_recorded": True, "verdict": "UNKNOWN"}
            from src.runtime.wasm_host import _append_wasm_runtime_ledger
            ledger_path = Path(directory) / "ledger.json"
            ledger_path.write_text(json.dumps({"status": "BUILT"}), encoding="utf-8")
            _append_wasm_runtime_ledger(ledger_path, [event])
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.assertTrue(ledger["runtime_events"][0]["assumption_recorded"])
            self.assertEqual(ledger["runtime_events"][0]["verdict"], "UNKNOWN")

    def test_wasm_rejects_every_host_import_except_registered_operation(self):
        act = self._host_add_act()
        act.foreign = "unregistered_host_operation"
        with self.assertRaisesRegex(NativeLoweringError, "only the registered host operation"):
            lower_native_act(act, source_files_hash="b3-g2", dsa_semantics="b3-g2",
                             target="wasm32")



    def test_wasm_strict_bring_gate_parity(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from src.cli.main import cmd_build_native, EXIT
        with tempfile.TemporaryDirectory() as directory:
            previous = Path.cwd()
            try:
                import os
                os.chdir(directory)
                fake_program = Program("B3WeakBring", ["weak.module"], acts=[])
                args = SimpleNamespace(file="weak.sx", link_source=[], policy="strict",
                    strict=False, tier=2, policy_file="strict.policy", target="wasm32",
                    exe=False, cc="clang-18", signing_key=None, output=".shera/wasm",
                    opt_level="2", args=None)
                with patch("src.cli.main.load_project", return_value=[(Path("weak.sx"), fake_program)]):
                    with patch("src.cli.main.load_cli_policy", return_value={"require_bring_mutation_gate": True, "mutation_threshold": 0.8}):
                        with patch("src.cli.main._resolve_bring_module_ledgers", return_value=({}, [{"module": "weak", "reason": "weak mutation evidence"}])) as gate:
                            self.assertEqual(cmd_build_native(args), EXIT["audit"])
                            gate.assert_called_once()
                self.assertFalse(Path(".shera/wasm").exists())
                self.assertFalse(Path(".shera/wasm.tmp").exists())
            finally:
                os.chdir(previous)

    def test_wasm_breach_emits_no_artifact(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from src.cli.main import cmd_build_native, EXIT
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "breach.sx"
            source.write_text("realm b3.breach\\n", encoding="utf-8")
            act = self._act("breach")
            program = Program("B3Breach", [], acts=[act])
            args = SimpleNamespace(file=str(source), link_source=[], policy="development",
                strict=False, tier=2, policy_file="strict.policy", target="wasm32",
                exe=False, cc="clang-18", signing_key=None, output=str(root / "wasm"),
                opt_level="2", args=None)
            breach = SimpleNamespace(to_dict=lambda: {"verdict": "BREACH", "explanation": "fixture breach"})
            with patch("src.cli.main.load_project", return_value=[(source, program)]):
                with patch("src.dsa.native_proof.verify_native_semantics", return_value=(breach, None)):
                    previous = Path.cwd()
                    try:
                        import os
                        os.chdir(root)
                        self.assertEqual(cmd_build_native(args), EXIT["breach"])
                        self.assertTrue((root / "wasm" / "ledger.json").is_file())
                        self.assertFalse(any((root / "wasm").glob("*.wasm")))
                        ledger = json.loads((root / "wasm" / "ledger.json").read_text(encoding="utf-8"))
                        self.assertEqual(ledger["status"], "BREACH")
                        self.assertFalse(ledger["artifact_emitted"])
                    finally:
                        os.chdir(previous)



    def test_exec_wasm_authenticates_open_fd_bytes_and_records_vow_failure(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as key_directory:
            root = Path(directory)
            key_root = Path(key_directory)
            source = root / "host_add.sx"
            source.write_text(chr(10).join([
                "realm b3.host",
                "",
                "act host_add [left ~ Int32, right ~ Int32] give Int32",
                "    pact",
                "        ask left < 0",
                "        vow result > 0",
                '    foreign "shera_host_add"',
                "{",
                "}",
            ]) + chr(10), encoding="utf-8")
            private_key = Ed25519PrivateKey.generate()
            private_path = key_root / "signing.pem"
            public_path = key_root / "trust.pem"
            private_path.write_bytes(private_key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            public_path.write_bytes(private_key.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
            ))
            output = root / "build"
            built = subprocess.run([
                "shera", "build-native", str(source), "--target=wasm32",
                "--cc", self.clang, "--policy=development", "--signing-key",
                str(private_path), "--output", str(output),
            ], capture_output=True, text=True, check=False, cwd=root)
            self.assertEqual(built.returncode, 0, built.stderr)
            wasm_path = next(output.glob("*.wasm"))
            executed = subprocess.run([
                "shera", "exec-wasm", str(wasm_path), "--policy=strict",
                "--args", "[-7, 2]", "--trust-key", str(public_path),
            ], capture_output=True, text=True, check=False)
            self.assertEqual(executed.returncode, 6, executed.stderr)
            ledger = json.loads((output / "ledger.json").read_text(encoding="utf-8"))
            events = ledger.get("runtime_events", [])
            self.assertTrue(events)
            self.assertTrue(any(item.get("assumption_recorded") for item in events))
            self.assertTrue(any(item.get("verdict") == "UNKNOWN" for item in events))
            self.assertEqual(wasm_path.read_bytes()[:4], bytes([0, 97, 115, 109]))

    def test_wasm_strict_build_rejects_real_weak_transitive_bring_module_before_output(self):
        import contextlib
        import io
        import os
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from src.cli.main import main

        policy = {
            "schema_version": 1, "name": "strict", "mutation_threshold": 0.8,
            "critical_realms": ["kernel", "crypto", "money", "security"],
            "reject_unknown": True, "reject_assumed_in_critical": True,
            "require_foreign_boundary_guards": True, "require_bring_mutation_gate": True,
        }
        weak_increment = """realm dep.c
act increment [x ~ Int8] give Int8
    pact
        ask x >= 0
        ask x <= 10
        vow result >= 0
{
    give x + 1
}
"""
        with tempfile.TemporaryDirectory(prefix="shera-wasm-bring-e2e-") as directory, tempfile.TemporaryDirectory(prefix="shera-wasm-key-") as key_directory:
            root, key_root = Path(directory), Path(key_directory)
            (root / "spec").mkdir()
            (root / "spec" / "SHERA-SPEC-v0.1.2.md").write_text("# Shera v0.1.2 test specification\n", encoding="utf-8")
            (root / "strict.policy").write_text(json.dumps(policy), encoding="utf-8")
            (root / "dep").mkdir()
            (root / "dep" / "c.sx").write_text(weak_increment, encoding="utf-8")
            (root / "dep" / "b.sx").write_text("""realm dep.b
bring dep.c.{increment}
act twice [x ~ Int8] give Int8
    pact
        ask x >= 0
        ask x <= 10
        vow result == x * 2 + 1
{
    give x * 2 + 1
}
""", encoding="utf-8")
            (root / "app").mkdir()
            (root / "app" / "main.sx").write_text("realm app.main\nbring dep.b.{twice}\n", encoding="utf-8")

            key = Ed25519PrivateKey.generate()
            private_key = key_root / "signing.pem"
            private_key.write_bytes(key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))

            previous = Path.cwd()
            try:
                os.chdir(root)
                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    dev_status = main([
                        "build-native", "app/main.sx", "--policy", "development",
                        "--policy-file", "strict.policy", "--output", "dev-native",
                        "--signing-key", str(private_key),
                    ])
                self.assertEqual(dev_status, 0, stdout.getvalue() + stderr.getvalue())
                ledgers = list((root / ".shera" / "modules").glob("*.ledger.json"))
                self.assertEqual(len(ledgers), 2, "both transitive modules need real module evidence")
                weak_ledger = next(
                    json.loads(path.read_text(encoding="utf-8")) for path in ledgers
                    if json.loads(path.read_text(encoding="utf-8"))["module"]["realm"] == "dep.c"
                )
                self.assertLess(weak_ledger["module"]["mutation"]["score"], 0.8)

                stdout, stderr = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    wasm_status = main([
                        "build-native", "app/main.sx", "--target=wasm32",
                        "--policy", "strict", "--policy-file", "strict.policy",
                        "--output", "wasm-strict", "--cc", self.clang,
                        "--signing-key", str(private_key),
                    ])
                self.assertEqual(wasm_status, 8, stdout.getvalue() + stderr.getvalue())
                self.assertIn("dep.c", stderr.getvalue())
                self.assertIn("app.main -> dep.b -> dep.c", stderr.getvalue())
                self.assertFalse((root / "wasm-strict").exists(),
                                 "strict WASM rejection must happen before output creation")
            finally:
                os.chdir(previous)



    def test_wasm_host_capability_is_single_use(self):
        from src.runtime.wasm_host import WasmCapabilityBroker
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile_host_add(self._host_add_act(), directory)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            broker = WasmCapabilityBroker()
            linker = wasmtime.Linker(engine)
            linker.define_func(
                "env", "shera_host_call", module.imports[0].type,
                lambda handle, left, right: broker.invoke(handle, left, right, wasmtime),
            )
            instance = linker.instantiate(store, module)
            function = instance.exports(store)["shera_host_add"]

            handle = broker.mint()
            self.assertEqual(function(store, handle, 40, 2), 42)
            self.assertEqual(broker.events[-1]["status"], "RETURNED")

            with self.assertRaises(wasmtime.Trap):
                function(store, handle, 1, 1)
            self.assertEqual(broker.events[-1]["status"], "DENIED")
            self.assertEqual(broker.events[-1]["reason"], "invalid_or_consumed_capability_handle")
            self.assertEqual(broker.calls, 1)

    def test_wasm_host_capability_is_consumed_on_runtime_overflow(self):
        from src.runtime.wasm_host import WasmCapabilityBroker
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile_host_add(self._host_add_act(), directory)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            broker = WasmCapabilityBroker()
            linker = wasmtime.Linker(engine)
            linker.define_func(
                "env", "shera_host_call", module.imports[0].type,
                lambda handle, left, right: broker.invoke(handle, left, right, wasmtime),
            )
            instance = linker.instantiate(store, module)
            function = instance.exports(store)["shera_host_add"]

            handle = broker.mint()
            with self.assertRaises(wasmtime.Trap):
                function(store, handle, (1 << 31) - 1, 1)
            self.assertEqual(broker.events[-1]["reason"], "Int32_result_overflow")

            with self.assertRaises(wasmtime.Trap):
                function(store, handle, 1, 1)
            self.assertEqual(broker.events[-1]["reason"], "invalid_or_consumed_capability_handle")
            self.assertEqual(broker.calls, 1)

    def test_wasm_host_capability_burned_on_vow_failure(self):
        from src.runtime.wasm_host import WasmCapabilityBroker
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile_host_add(self._host_add_act(vow_positive=True), directory)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            broker = WasmCapabilityBroker()
            linker = wasmtime.Linker(engine)
            linker.define_func(
                "env", "shera_host_call", module.imports[0].type,
                lambda handle, left, right: broker.invoke(handle, left, right, wasmtime),
            )
            instance = linker.instantiate(store, module)
            function = instance.exports(store)["shera_host_add"]

            handle = broker.mint()
            with self.assertRaises(wasmtime.Trap):
                function(store, handle, -7, 2)
            self.assertEqual(broker.events[-1]["status"], "RETURNED")

            with self.assertRaises(wasmtime.Trap):
                function(store, handle, 2, 3)
            self.assertEqual(broker.events[-1]["status"], "DENIED")
            self.assertEqual(
                broker.events[-1]["reason"],
                "invalid_or_consumed_capability_handle",
            )

    def test_mint_never_reissues_consumed_handles(self):
        from unittest.mock import patch
        from src.runtime.wasm_host import WasmCapabilityBroker
        with tempfile.TemporaryDirectory() as directory:
            wasm_path = self._compile_host_add(self._host_add_act(), directory)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            broker = WasmCapabilityBroker()
            linker = wasmtime.Linker(engine)
            linker.define_func(
                "env", "shera_host_call", module.imports[0].type,
                lambda handle, left, right: broker.invoke(handle, left, right, wasmtime),
            )
            instance = linker.instantiate(store, module)
            function = instance.exports(store)["shera_host_add"]

            import src.runtime.wasm_host as wasm_host
            with patch.object(wasm_host.secrets, "randbelow", return_value=1234):
                handle_a = broker.mint()
            self.assertEqual(function(store, handle_a, 2, 3), 5)
            self.assertEqual(broker.events[-1]["status"], "RETURNED")

            with patch.object(
                wasm_host.secrets, "randbelow", side_effect=[handle_a - 1, 16]
            ) as randbelow:
                handle_b = broker.mint()

            self.assertNotEqual(handle_b, handle_a)
            self.assertEqual(handle_b, 17)
            self.assertEqual(randbelow.call_count, 2)

if __name__ == "__main__":
    unittest.main()
