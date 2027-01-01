from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "concurrency" / "test_native_channel_full.sx"


class NativeConcurrencyBoundaryTests(unittest.TestCase):
    def test_full_bounded_channel_fails_closed_with_documented_exit(self):
        with tempfile.TemporaryDirectory(prefix="shera-a5-native-") as temporary:
            work = Path(temporary)
            key = Ed25519PrivateKey.generate()
            key_path = work / "signing-key.pem"
            key_path.write_bytes(
                key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                )
            )
            checked = subprocess.run(
                [sys.executable, "-m", "src.cli.main", "check", str(FIXTURE)],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(
                checked.returncode, 0,
                msg=f"fixture must pass Shera checker ({checked.returncode})\\n{checked.stdout}\\n{checked.stderr}",
            )

            output = work / "native"
            build = subprocess.run(
                [
                    sys.executable, "-m", "src.cli.main", "build-native",
                    str(FIXTURE), "--exe", "--signing-key", str(key_path),
                    "--output", str(output),
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(
                build.returncode, 0,
                msg=f"native build failed ({build.returncode})\n{build.stdout}\n{build.stderr}",
            )

            executables = list(output.glob("*.exe"))
            self.assertEqual(len(executables), 1, msg=f"expected one native executable: {list(output.iterdir())}")
            execution = subprocess.run(
                [str(executables[0])], cwd=ROOT,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(
                execution.returncode, 70,
                msg=(
                    "the ninth bounded-channel send must exit 70, not succeed, abort, "
                    f"or segfault; got {execution.returncode}; stdout={execution.stdout!r}; "
                    f"stderr={execution.stderr!r}"
                ),
            )
            self.assertNotIn("Aborted", execution.stderr)


if __name__ == "__main__":
    unittest.main()
