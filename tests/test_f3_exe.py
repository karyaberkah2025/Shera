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

from src.cli.main import _execute_native_exe_fd
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.ledger.native_auth import NativeAuthenticationError
from src.parser.parser import parse


ROOT = Path(__file__).resolve().parents[1]
COMMAND = shutil.which("shera") or sys.executable


def cli_prefix():
    return [COMMAND] if COMMAND != sys.executable else [sys.executable, "-m", "src.cli.main"]


class F3StandaloneExecutableTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="shera-f3exe-")
        self.root = Path(self.temp.name)
        self.source_relative = Path("tests/.f3_exe_fixture.sx")
        self.source = ROOT / self.source_relative
        self.source.write_text(
            """realm tests.f3exe
act positive [x ~ Int8] give Int8
    pact
        ask x > 0
        vow result == x
{
    give x
}
""",
            encoding="utf-8",
        )
        key = Ed25519PrivateKey.generate()
        self.private = self.root / "private.pem"
        self.public = self.root / "public.pem"
        self.private.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        self.public.write_bytes(key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))
        self.output = self.root / "native"
        built = subprocess.run(
            [*cli_prefix(), "build-native", self.source_relative.as_posix(), "--output", str(self.output),
             "--signing-key", str(self.private), "--exe"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        self.manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        self.exe_entry = next(item for item in self.manifest["artifacts"] if item["binary"].endswith(".exe"))
        self.exe = self.output / self.exe_entry["binary"]

    def tearDown(self):
        self.source.unlink(missing_ok=True)
        self.temp.cleanup()

    def test_signed_executable_is_manifest_covered_and_matches_interpreter(self):
        self.assertEqual(self.manifest["signature"]["algorithm"], "Ed25519")
        self.assertEqual(self.exe_entry["kind"], "standalone-executable")
        self.assertEqual(self.manifest["artifact_sha256"][self.exe.name], self.exe_entry["artifact_sha256"])
        program = parse(self.source.read_text(encoding="utf-8"))
        expected = Interpreter(program).call("positive", [7])
        result = _execute_native_exe_fd(self.exe, [7], self.public)
        self.assertEqual(result["returncode"], 0, result["stderr"])
        self.assertEqual(json.loads(result["stdout"])["result"], expected)
        self.assertEqual(result["execution"], "verified-open-fd-exec")

    def test_executable_guard_failure_matches_interpreter_runtime_category(self):
        program = parse(self.source.read_text(encoding="utf-8"))
        with self.assertRaises(RuntimeGuardError):
            Interpreter(program).call("positive", [0])
        result = _execute_native_exe_fd(self.exe, [0], self.public)
        self.assertEqual(result["returncode"], 6)
        self.assertIn("runtime guard failure", result["stderr"])

    def test_executable_tampering_is_rejected_before_execution(self):
        with self.exe.open("ab") as handle:
            handle.write(b"tamper")
        with self.assertRaisesRegex(NativeAuthenticationError, "SHA-256 mismatch"):
            _execute_native_exe_fd(self.exe, [7], self.public)


if __name__ == "__main__":
    unittest.main()
