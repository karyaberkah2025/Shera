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
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.lower.lower import NativeLoweringError, lower_native_act
from src.parser.parser import parse
from src.dsa.solver import DSA_SEMANTICS
from src.lower.lower import LOWERING_SEMANTICS


ROOT = Path(__file__).resolve().parents[2]
SOURCE_RELATIVE = Path("examples/sssv_phase3/main.sx")
COMMAND = shutil.which("shera") or sys.executable


def cli_prefix():
    return [COMMAND] if COMMAND != sys.executable else [sys.executable, "-m", "src.cli.main"]


class SSSVPhase4ANativeResultABITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="shera-sssv-p4a-")
        self.root = Path(self.temp.name)
        key = Ed25519PrivateKey.generate()
        self.private = self.root / "private.pem"
        self.private.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        self.output = self.root / "native"
        built = subprocess.run(
            [*cli_prefix(), "build-native", SOURCE_RELATIVE.as_posix(),
             "--output", str(self.output), "--signing-key", str(self.private), "--exe"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        entry = next(item for item in manifest["artifacts"] if item["act"] == "main")
        self.exe = self.output / entry["binary"]
        self.program = parse((ROOT / SOURCE_RELATIVE).read_text(encoding="utf-8"))
        ledger = json.loads((self.output / "ledger.json").read_text(encoding="utf-8"))
        evidence = next(item for item in ledger["acts"] if item["act"] == "main")
        self.assertEqual(evidence["range_verdict"], "PROVEN", evidence)
        self.assertEqual(evidence["range_input_domain"], "native-int64-abi", evidence)
        self.assertIn("every Result<Int,Int> variant payload", evidence["range_obligation"], evidence)

    def tearDown(self):
        self.temp.cleanup()

    def invoke_native(self, balance, permitted):
        return subprocess.run(
            [str(self.exe), str(balance), "true" if permitted else "false"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_success_and_boundary_vectors_match_interpreter(self):
        vectors = [
            (417, True), (417, False), (0, True), (999, True), (999, False),
        ]
        for balance, permitted in vectors:
            with self.subTest(balance=balance, permitted=permitted):
                expected = Interpreter(self.program).call("main", [balance, permitted])
                native = self.invoke_native(balance, permitted)
                self.assertEqual(native.returncode, 0, native.stdout + native.stderr)
                self.assertEqual(json.loads(native.stdout)["result"], expected)

    def test_ask_breaches_return_exact_native_guard_exit_six(self):
        for balance, permitted in [(-1, True), (1000, True)]:
            with self.subTest(balance=balance, permitted=permitted):
                with self.assertRaises(RuntimeGuardError):
                    Interpreter(self.program).call("main", [balance, permitted])
                native = self.invoke_native(balance, permitted)
                self.assertEqual(native.returncode, 6, native.stdout + native.stderr)
                self.assertIn("runtime guard failure", native.stderr)

    def test_unbounded_result_payload_is_rejected_without_certificate(self):
        program = parse("""realm tests.sssv_p4a_unbounded
act unbounded [balance ~ Int, permitted ~ Bool] give Result<Int,Int>
{
    give flow permitted then ResultOk[balance + 1] else ResultErr[balance]
}
""")
        act = program.acts[0]
        report, proof = verify_int_range(
            program, act, "0" * 64, native_abi_inputs=True
        )
        self.assertNotEqual(report.verdict, "PROVEN", report.to_dict())
        self.assertIsNone(proof)
        with self.assertRaisesRegex(NativeLoweringError, "payload range certificate"):
            lower_native_act(
                act,
                source_files_hash="0" * 64,
                dsa_semantics=DSA_SEMANTICS,
                range_proof=proof,
                semantic_proof=None,
                elide_guards=False,
                program=program,
                target="native",
            )


if __name__ == "__main__":
    unittest.main()
