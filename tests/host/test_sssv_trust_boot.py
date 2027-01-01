from __future__ import annotations

import ctypes
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import wasmtime
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from examples.sssv_web_demo.app import make_application
from src.dsa.solver import Z3Ctypes
from src.host.sssv_adapter import SSSVHostValidator, TrustBootError
from src.ledger.native_auth import sign_native_manifest


ROOT = Path(__file__).resolve().parents[2]
SSSV_SOURCE = Path("examples/sssv_phase3/main.sx")
SSSV_POLICY = Path("examples/sssv_phase3/sssv.policy")
UNKNOWN_SOURCE = Path("tests/ledger/fixtures/recheck_unknown.sx")


def cli_prefix():
    command = shutil.which("shera")
    return [command] if command else [sys.executable, "-m", "src.cli.main"]


class TrustBootTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang:
            raise unittest.SkipTest("P6 requires clang-18")
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-p6-trust-boot-")
        cls.root = Path(cls.temp.name)
        key = Ed25519PrivateKey.generate()
        cls.private_key = cls.root / "p6-private.pem"
        cls.public_key = cls.root / "p6-public.pem"
        cls.private_key.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        cls.public_key.write_bytes(key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))

        # Build the checked-in SSSV WASM fixture, including its required
        # development module ledger before the strict signed build.
        cls.project = cls.root / "sssv-project"
        for relative in (
            SSSV_SOURCE.as_posix(),
            "examples/sssv_phase3/strict_ledger.sx",
            SSSV_POLICY.as_posix(),
            "spec/SHERA-SPEC-v0.1.2.md",
        ):
            destination = cls.project / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, destination)
        prepared = subprocess.run(
            [
                *cli_prefix(), "build", "--tier=2", "--policy=development",
                "--policy-file", SSSV_POLICY.as_posix(),
            ],
            cwd=cls.project, capture_output=True, text=True, check=False,
        )
        if prepared.returncode != 0:
            raise AssertionError(
                f"P6 SSSV project preparation failed ({prepared.returncode})\n"
                f"stdout:\n{prepared.stdout}\nstderr:\n{prepared.stderr}"
            )

        cls.valid_output = cls.root / "valid-wasm"
        built = subprocess.run(
            [
                *cli_prefix(), "build-native", SSSV_SOURCE.as_posix(),
                "--target", "wasm32", "--cc", cls.clang,
                "--tier", "2", "--policy", "strict",
                "--policy-file", SSSV_POLICY.as_posix(),
                "--signing-key", str(cls.private_key),
                "--output", str(cls.valid_output),
            ],
            cwd=cls.project, capture_output=True, text=True, check=False,
        )
        if built.returncode != 0:
            raise AssertionError(
                f"P6 strict SSSV WASM build failed ({built.returncode})\n"
                f"stdout:\n{built.stdout}\nstderr:\n{built.stderr}"
            )
        valid_manifest = json.loads(
            (cls.valid_output / "manifest.json").read_text(encoding="utf-8")
        )
        valid_entry = next(
            item for item in valid_manifest["artifacts"]
            if item.get("kind") == "wasm-module" and item.get("act") == "main"
        )
        cls.valid_artifact = cls.valid_output / valid_entry["binary"]

        # A signed WASM manifest containing a real producer UNKNOWN verdict.
        cls.unknown_output = cls.root / "unknown-wasm"
        unknown_build = subprocess.run(
            [
                *cli_prefix(), "build-native", UNKNOWN_SOURCE.as_posix(),
                "--target", "wasm32", "--cc", cls.clang,
                "--signing-key", str(cls.private_key),
                "--output", str(cls.unknown_output),
            ],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if unknown_build.returncode != 0:
            raise AssertionError(
                f"P6 UNKNOWN WASM build failed ({unknown_build.returncode})\n"
                f"stdout:\n{unknown_build.stdout}\nstderr:\n{unknown_build.stderr}"
            )
        unknown_manifest = json.loads(
            (cls.unknown_output / "manifest.json").read_text(encoding="utf-8")
        )
        unknown_entry = next(
            item for item in unknown_manifest["artifacts"]
            if item.get("kind") == "wasm-module"
        )
        cls.unknown_artifact = cls.unknown_output / unknown_entry["binary"]
        cls.unknown_obligation_count = sum(
            item.get("verdict") == "UNKNOWN"
            for item in unknown_manifest["audit_chain"]["obligations"]
        )
        if cls.unknown_obligation_count < 1:
            raise AssertionError("P6 UNKNOWN fixture did not preserve a producer UNKNOWN verdict")

        # Match P4.0/R6: prime Z3 before tests forbid further dynamic library
        # loads, then exercise the non-execution guarantee during boot.
        cls.z3_runtime = Z3Ctypes()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temp"):
            cls.temp.cleanup()

    def _copy_valid(self, name):
        destination = self.root / name
        shutil.copytree(self.valid_output, destination)
        return destination

    @staticmethod
    def _artifact_in(directory):
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        entry = next(
            item for item in manifest["artifacts"]
            if item.get("kind") == "wasm-module" and item.get("act") == "main"
        )
        return directory / entry["binary"]

    @staticmethod
    def _invoke_health(application):
        captured = {}

        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = headers

        body = b"".join(application({
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/healthz",
        }, start_response))
        return captured, json.loads(body.decode("utf-8"))

    def test_valid_artifact_boots_and_healthz_reports_only_trust_status(self):
        validator = SSSVHostValidator(
            self.valid_artifact, self.public_key, act_name="main"
        )
        self.assertEqual(validator.trust_status, "verified")
        application = make_application(validator, {"balance": 417})
        with patch("wasmtime.Module", side_effect=AssertionError("Trust Boot must not execute WASM")) as module:
            captured, payload = self._invoke_health(application)
        self.assertTrue(captured["status"].startswith("200 "))
        self.assertEqual(payload, {"status": "ok", "trust": "verified"})
        serialized = json.dumps(payload)
        self.assertNotIn(str(self.public_key), serialized)
        self.assertNotIn(str(self.valid_artifact), serialized)
        module.assert_not_called()

    def test_binary_or_manifest_tamper_rejects_boot_before_app_can_serve(self):
        binary_dir = self._copy_valid("tampered-binary")
        binary_artifact = self._artifact_in(binary_dir)
        damaged = bytearray(binary_artifact.read_bytes())
        damaged[-1] ^= 0x01
        binary_artifact.write_bytes(damaged)

        manifest_dir = self._copy_valid("tampered-manifest")
        manifest_path = manifest_dir / "manifest.json"
        changed = json.loads(manifest_path.read_text(encoding="utf-8"))
        signature = changed["signature"]["value"]
        changed["signature"]["value"] = ("A" if signature[0] != "A" else "B") + signature[1:]
        manifest_path.write_text(json.dumps(changed), encoding="utf-8")

        for artifact in (binary_artifact, self._artifact_in(manifest_dir)):
            with self.subTest(artifact=artifact.parent.name):
                with self.assertRaises(TrustBootError):
                    validator = SSSVHostValidator(artifact, self.public_key)
                    make_application(validator)

    def test_deep_recheck_refuses_original_unknown_and_never_promotes_it(self):
        self.assertGreaterEqual(self.unknown_obligation_count, 1)
        with self.assertRaisesRegex(TrustBootError, "UNKNOWN"):
            SSSVHostValidator(
                self.unknown_artifact, self.public_key,
                act_name="uncertain", deep_recheck=True,
            )

    def test_tampered_embedded_query_is_rejected_before_solver_helper(self):
        directory = self._copy_valid("tampered-query")
        manifest_path = directory / "manifest.json"
        changed = json.loads(manifest_path.read_text(encoding="utf-8"))
        changed["obligation_queries"][0]["smt2"] += "\n; P6 tampered query"
        # Keep the signature valid but deliberately leave the Merkle leaf digest
        # stale: manifest verification must reject before invoking the solver.
        changed = sign_native_manifest(changed, self.private_key)
        manifest_path.write_text(json.dumps(changed, sort_keys=True), encoding="utf-8")
        artifact = self._artifact_in(directory)
        with patch(
            "src.host.sssv_adapter.recheck_authenticated_obligations",
            side_effect=AssertionError("tampered query reached the re-solver"),
        ) as recheck:
            with self.assertRaises(TrustBootError):
                SSSVHostValidator(artifact, self.public_key, deep_recheck=True)
            recheck.assert_not_called()

    def test_deep_verified_boot_rechecks_without_loading_or_executing_artifact(self):
        with patch(
            "ctypes.CDLL", side_effect=AssertionError("unexpected dynamic library load")
        ), patch(
            "subprocess.run", side_effect=AssertionError("unexpected subprocess launch")
        ), patch(
            "subprocess.Popen", side_effect=AssertionError("unexpected subprocess launch")
        ), patch(
            "wasmtime.Module", side_effect=AssertionError("Trust Boot must not instantiate WASM")
        ) as module:
            validator = SSSVHostValidator(
                self.valid_artifact, self.public_key,
                act_name="main", deep_recheck=True,
            )
        self.assertEqual(validator.trust_status, "deep-verified")
        module.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
