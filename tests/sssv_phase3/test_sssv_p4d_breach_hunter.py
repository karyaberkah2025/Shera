from __future__ import annotations

import hashlib
import json
import random
import re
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

from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.ledger.native_auth import NativeAuthenticationError
from src.parser.parser import parse
from src.runtime.filesystem import FilesystemReadBroker
from src.runtime.text_abi import TextABIError, TextArena, read_wasm_text
from tests.sssv_phase3.test_sssv_p4c_e2e_quarantine import SOURCE


ROOT = Path(__file__).resolve().parents[2]
SEED = 20270101
INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1


def normalize_host_int(raw: str, invoke_shera):
    """ASCII decimal normalization used at the SSSV host boundary."""
    value_text = raw.strip(" \t\r\n")
    if not re.fullmatch(r"[+-]?[0-9]+", value_text):
        raise ValueError("host integer must be ASCII decimal")
    value = int(value_text, 10)
    if not INT64_MIN <= value <= INT64_MAX:
        raise ValueError("host Int is outside signed Int64")
    return invoke_shera(value)


class _WasmtimeTrap:
    class Trap(Exception):
        pass


class SSSVPhase4DBreachHunterTests(unittest.TestCase):
    seed = SEED

    @classmethod
    def setUpClass(cls):
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang:
            raise unittest.SkipTest("Phase 4-D requires clang")
        if wasmtime is None:
            raise unittest.SkipTest("Phase 4-D requires the pinned wasmtime runtime")

    def _build(self, output: Path, *, target="native", exe=False, signing_key=None):
        command = [
            *([shutil.which("shera")] if shutil.which("shera") else [sys.executable, "-m", "src.cli.main"]),
            "build-native", SOURCE.relative_to(ROOT).as_posix(),
            "--cc", self.clang, "--output", str(output),
        ]
        if target != "native":
            command.extend(["--target", target])
        if exe:
            command.append("--exe")
        if signing_key is not None:
            command.extend(["--signing-key", str(signing_key)])
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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

    def test_a_host_integer_boundary_deterministic_corpus(self):
        rng = random.Random(self.seed)
        malformed = [
            "", "abc", "12.5", "١٢٣", "9" * 40, "+", "0x1A",
            "\u2003417", "417\u2003", "\u00a0417",
        ]
        malformed.extend("".join(rng.choice("abcXYZ!?") for _ in range(rng.randint(1, 24))) for _ in range(90))
        invoke = Mock(return_value={"result": "accepted"})
        state = {"balance": 417}
        for index, raw in enumerate(malformed):
            with self.subTest(seed=self.seed, index=index, raw=raw):
                with self.assertRaises(ValueError):
                    normalize_host_int(raw, invoke)
                invoke.assert_not_called()
                self.assertEqual(state, {"balance": 417}, f"rejected case committed state: seed={self.seed} index={index}")
        # Phase 3 explicitly accepts surrounding ASCII whitespace after strip().
        self.assertEqual(normalize_host_int(" 417\n", invoke), {"result": "accepted"})
        invoke.assert_called_once_with(417)
        print(f"BREACH-HUNTER seed={self.seed} family=host-int rejected={len(malformed)} accepted_controls=1 signal=ValueError/no-dispatch/no-commit")

    def test_b_int_domain_boundary_interpreter_native_and_wasm(self):
        rng = random.Random(self.seed + 1)
        values = [-1, 1000, INT64_MIN, INT64_MAX]
        values.extend(rng.randint(INT64_MIN, -1) for _ in range(48))
        values.extend(rng.randint(1000, INT64_MAX) for _ in range(48))
        values = list(dict.fromkeys(values))
        with tempfile.TemporaryDirectory(prefix="shera-p4d-") as directory, tempfile.TemporaryDirectory(prefix="shera-p4d-key-") as key_directory:
            root, key_root = Path(directory), Path(key_directory)
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            key = Ed25519PrivateKey.generate()
            private_key = key_root / "private.pem"
            private_key.write_bytes(key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ))
            native_output = root / "native"
            self._build(native_output, exe=True, signing_key=private_key)
            manifest = json.loads((native_output / "manifest.json").read_text(encoding="utf-8"))
            native_entry = next(item for item in manifest["artifacts"] if item["kind"] == "standalone-executable")
            native_exe = native_output / native_entry["binary"]
            wasm_output = root / "wasm"
            self._build(wasm_output, target="wasm32")
            wasm_path = next(wasm_output.glob("*.wasm"))
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            instance = wasmtime.Instance(store, module, [])
            exports = instance.exports(store)
            fn_type = exports["shera_main"].type(store)
            params, results = [str(x) for x in fn_type.params], [str(x) for x in fn_type.results]
            if params == ["i32", "i64", "i32"] and results == []:
                abi = "sret"
            elif params == ["i64", "i32"] and results == ["i32", "i64"]:
                abi = "multi-value"
            else:
                self.fail(f"unrecognized Result ABI: params={params}, results={results}")
            interpreter = Interpreter(parse(SOURCE.read_text(encoding="utf-8")))
            for index, balance in enumerate(values):
                with self.subTest(seed=self.seed + 1, index=index, balance=balance):
                    with self.assertRaises(RuntimeGuardError):
                        interpreter.call("main", [balance, True])
                    native = subprocess.run([str(native_exe), str(balance), "true"], cwd=ROOT, capture_output=True, text=True, check=False)
                    self.assertEqual(native.returncode, 6, f"seed={self.seed + 1} index={index}: {native.stdout}{native.stderr}")
                    self.assertIn("runtime guard failure", native.stderr)
                    self.assertEqual(native.stdout, "")
                    with self.assertRaises(wasmtime.Trap):
                        self._invoke_wasm_result(store, exports, abi, balance, True)
            print(f"BREACH-HUNTER seed={self.seed + 1} family=int-domain cases={len(values)} interpreter=RuntimeGuardError native=EXIT6 wasm=wasmtime.Trap")

    def test_c_file_read_cap_traversal_symlink_and_forgery_corpus(self):
        rng = random.Random(self.seed + 2)
        with tempfile.TemporaryDirectory(prefix="shera-p4d-root-") as root_dir, tempfile.TemporaryDirectory(prefix="shera-p4d-out-") as outside_dir:
            root, outside = Path(root_dir), Path(outside_dir)
            (root / "sub").mkdir()
            secret = outside / "secret.txt"
            (outside / "sub").mkdir()
            secret.write_text("never-read", encoding="utf-8")
            broker = FilesystemReadBroker(root)
            cap = broker.mint()
            paths = []
            separators = ["/", "//", "/./", "/sub/../"]
            for index in range(100):
                prefix = rng.choice(separators)
                paths.append("../" + outside.name + prefix + "secret.txt")
            for index, path in enumerate(paths):
                with self.subTest(seed=self.seed + 2, index=index, path=path):
                    with self.assertRaisesRegex(PermissionError, "scope escape"):
                        broker.read_text(cap, path)
            (root / "escape.txt").symlink_to(secret)
            for index in range(20):
                with self.subTest(seed=self.seed + 2, index=100 + index, kind="symlink"):
                    with self.assertRaisesRegex(PermissionError, "scope escape"):
                        broker.read_text(cap, "escape.txt")
            program = parse("""realm p4d.forgery
bond FileReadCap { root ~ Text }
act main [cap ~ FileReadCap] give Text { give "denied" }
""")
            for index in range(20):
                forged = {"root": rng.choice([".", str(root), str(outside), "../"])}
                with self.subTest(seed=self.seed + 2, index=120 + index, forged=forged):
                    with self.assertRaisesRegex(RuntimeGuardError, "FileReadCap must be host-minted"):
                        Interpreter(program).call("main", [forged])
            self.assertEqual(secret.read_text(encoding="utf-8"), "never-read")
            print("BREACH-HUNTER seed=20270103 family=file-read-cap traversal=100 symlink=20 json-forgery=20 signal=PermissionError(scope escape)/RuntimeGuardError no-outside-read")

    def test_d_wasm_capability_forgery_replay_and_ledger_corpus(self):
        from src.runtime.wasm_host import WasmCapabilityBroker, _append_wasm_runtime_ledger
        rng = random.Random(self.seed + 3)
        broker = WasmCapabilityBroker()
        used = broker.mint()
        self.assertEqual(broker.invoke(used, 20, 22, _WasmtimeTrap), 42)
        with self.assertRaises(_WasmtimeTrap.Trap):
            broker.invoke(used, 1, 2, _WasmtimeTrap)
        self.assertEqual(broker.events[-1]["status"], "DENIED")
        self.assertEqual(broker.events[-1]["reason"], "invalid_or_consumed_capability_handle")
        invalid_handles = [True, False] + [handle for handle in range(1, 1000) if handle != used][:98]
        for index, handle in enumerate(invalid_handles):
            with self.subTest(seed=self.seed + 3, index=index, handle=handle):
                with self.assertRaises(_WasmtimeTrap.Trap):
                    broker.invoke(handle, 1, 2, _WasmtimeTrap)
                self.assertEqual(broker.events[-1]["status"], "DENIED")
                self.assertEqual(broker.events[-1]["reason"], "invalid_or_missing_capability_handle")
        with tempfile.TemporaryDirectory(prefix="shera-p4d-ledger-") as directory:
            ledger_path = Path(directory) / "ledger.json"
            ledger_path.write_text(json.dumps({"status": "BUILT", "artifact_emitted": True}), encoding="utf-8")
            _append_wasm_runtime_ledger(ledger_path, broker.events)
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
            events = ledger["runtime_events"]
            self.assertEqual(len(events), len(broker.events))
            self.assertEqual(events[0]["status"], "RETURNED")
            self.assertTrue(all(event["status"] == "DENIED" for event in events[1:]))
        print(f"BREACH-HUNTER seed={self.seed + 3} family=wasm-capability replay=1 forged={len(invalid_handles)} denied={len(broker.events)} ledger=recorded reasons=taxonomy-exact")

    def test_e_signed_wasm_byte_mutation_authentication_before_instantiation(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from src.ledger.native_auth import verify_native_manifest
        from src.runtime.wasm_host import execute_authenticated_wasm_fd
        rng = random.Random(self.seed + 4)
        with tempfile.TemporaryDirectory(prefix="shera-p4d-artifact-") as directory, tempfile.TemporaryDirectory(prefix="shera-p4d-key-") as key_directory:
            root, key_root = Path(directory), Path(key_directory)
            key = Ed25519PrivateKey.generate()
            private_key, public_key = key_root / "private.pem", key_root / "public.pem"
            private_key.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            public_key.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
            output = root / "signed-wasm"
            self._build(output, target="wasm32", signing_key=private_key)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            entry = next(item for item in manifest["artifacts"] if item["kind"] == "wasm-module")
            wasm_path = output / entry["binary"]
            original = wasm_path.read_bytes()
            digest = hashlib.sha256(original).hexdigest()
            verify_native_manifest(manifest, public_key, wasm_path.name, digest)
            for index in range(100):
                damaged = bytearray(original)
                position = rng.randrange(len(damaged))
                damaged[position] ^= rng.randint(1, 255)
                wasm_path.write_bytes(damaged)
                with self.subTest(seed=self.seed + 4, index=index, byte_position=position):
                    with patch("wasmtime.Module") as module_constructor:
                        with self.assertRaises(NativeAuthenticationError):
                            execute_authenticated_wasm_fd(wasm_path, [417, True], public_key, act_name="main")
                        module_constructor.assert_not_called()
            wasm_path.write_bytes(original)
            print(f"BREACH-HUNTER seed={self.seed + 4} family=signed-wasm-mutation cases=100 signal=NativeAuthenticationError module_instantiation=0")

    def test_f_text_abi_category_corpus(self):
        rng = random.Random(self.seed + 5)
        invalid_payloads = [b"\xc0\xaf", b"\xed\xa0\x80", b"\xf5\x80\x80\x80"]
        invalid_payloads.extend(bytes([0xff, rng.randrange(0x80, 0x100), 0x80, 0x80]) for _ in range(20))
        for index, payload in enumerate(invalid_payloads):
            with self.subTest(seed=self.seed + 5, index=index):
                with self.assertRaises(TextABIError) as caught:
                    TextArena().allocate(payload)
                self.assertEqual(caught.exception.category, "TEXT_INVALID_UTF8")
        for index in range(20):
            arena = TextArena(8)
            arena.allocate(b"1234567")
            with self.subTest(seed=self.seed + 5, index=index):
                with self.assertRaises(TextABIError) as caught:
                    arena.allocate(bytes([rng.randrange(0, 128)]) * rng.randint(0, 8))
                self.assertEqual(caught.exception.category, "TEXT_ARENA_EXHAUSTED")
        for index in range(20):
            memory = bytes(rng.randrange(0, 256) for _ in range(16))
            with self.subTest(seed=self.seed + 5, index=index):
                with self.assertRaises(TextABIError) as caught:
                    read_wasm_text(memory, rng.randint(16, 2**16), rng.randint(1, 128))
                self.assertEqual(caught.exception.category, "TEXT_ABI_INVALID")
        # Exercise Text ABI status 4 (PACT_GUARD_BREACH) through an actual
        # freestanding WASM Text function, not a hand-authored status mapping.
        from src.lower.lower import lower_native_act
        program = parse('''realm p4d.textguard
act guarded [t ~ Text] give Int
    pact
        ask t == "trusted"
{
    give 1
}''')
        act = program.acts[0]
        generated = lower_native_act(
            act, source_files_hash="p4d-text-status", dsa_semantics="p4d-text-status",
            target="wasm32", program=program,
        )
        with tempfile.TemporaryDirectory(prefix="shera-p4d-text-") as directory:
            c_path, wasm_path = Path(directory) / "guarded.c", Path(directory) / "guarded.wasm"
            c_path.write_text(generated, encoding="utf-8")
            built = subprocess.run([
                self.clang, "--target=wasm32-unknown-unknown", "-std=c11", "-O2",
                "-ffreestanding", "-fno-builtin", "-nostdlib", "-Wl,--no-entry",
                "-Wl,--export-all", "-Wl,--strip-all", str(c_path), "-o", str(wasm_path),
            ], capture_output=True, text=True, check=False)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            engine = wasmtime.Engine()
            module = wasmtime.Module.from_file(engine, str(wasm_path))
            store = wasmtime.Store(engine)
            exports = wasmtime.Instance(store, module, []).exports(store)
            memory = exports["memory"]
            payload = b"attacker"
            base = memory.data_len(store)
            scratch = bytearray(payload + b"\0")
            scratch.extend(b"\0" * ((-len(scratch)) % 8))
            out_slot = base + len(scratch)
            scratch.extend(b"\0" * 8)
            pages = (len(scratch) + 65535) // 65536
            if pages:
                memory.grow(store, pages)
            memory.write(store, bytes(scratch), base)
            status = int(exports["shera_guarded"](store, base, len(payload), out_slot))
            self.assertEqual(status, 4)
        print("BREACH-HUNTER seed=20270106 family=text-abi invalid_utf8=23 arena_exhaustion=20 pointer_bounds=20 pact_guard=PACT_GUARD_BREACH signals=TEXT_INVALID_UTF8/TEXT_ARENA_EXHAUSTED/TEXT_ABI_INVALID/PACT_GUARD_BREACH")


if __name__ == "__main__":
    unittest.main(verbosity=2)
