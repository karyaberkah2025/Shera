from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from examples.sssv_web_demo import app as web_app
from src.cli.main import cmd_recheck_artifact, main as cli_main
from src.dsa.solver import Z3Ctypes
from src.host.sssv_adapter import SSSVHostValidator, TrustBootError
from src.ledger.native_auth import (
    build_proof_root_statement,
    proof_manifest_fields,
    sign_native_manifest,
    verify_native_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
SSSV_SOURCE = Path("examples/sssv_phase3/main.sx")
SSSV_POLICY = Path("examples/sssv_phase3/sssv.policy")
STRICT_POLICY = ROOT / "strict.policy"


def cli_prefix():
    command = shutil.which("shera")
    return [command] if command else [sys.executable, "-m", "src.cli.main"]


class _NoSocketServer:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def serve_forever(self):
        return None


class StrictTrustMandateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang:
            raise unittest.SkipTest("P7 requires clang-18")
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-p7-strict-trust-")
        cls.root = Path(cls.temp.name)
        cls.key_temp = tempfile.TemporaryDirectory(prefix="shera-p7-external-keys-")
        cls.key_root = Path(cls.key_temp.name)

        key = Ed25519PrivateKey.generate()
        cls.private_path = cls.key_root / "p7-signing-private.pem"
        cls.public_path = cls.key_root / "p7-trust-public.pem"
        cls.private_path.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        cls.public_path.write_bytes(key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))

        # Prepare the checked-in SSSV project so its existing strict bring
        # mutation gate has the required development module trust ledger.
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

        env = dict(os.environ)
        env["SOURCE_DATE_EPOCH"] = "1798588800"
        prepared = subprocess.run(
            [
                *cli_prefix(), "build", "--tier=2", "--policy=development",
                "--policy-file", SSSV_POLICY.as_posix(),
            ],
            cwd=cls.project, env=env,
            capture_output=True, text=True, check=False,
        )
        if prepared.returncode != 0:
            raise AssertionError(
                f"P7 SSSV project preparation failed ({prepared.returncode})\n"
                f"stdout:\n{prepared.stdout}\nstderr:\n{prepared.stderr}"
            )

        cls.strict_output = cls.root / "strict-one"
        cls.strict_second_output = cls.root / "strict-two"
        cls._build_strict(cls.strict_output)
        cls._build_strict(cls.strict_second_output)
        cls.manifest = json.loads(
            (cls.strict_output / "manifest.json").read_text(encoding="utf-8")
        )
        cls.artifact = cls._artifact_for(cls.strict_output, cls.manifest)
        cls.artifact_digest = hashlib.sha256(cls.artifact.read_bytes()).hexdigest()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temp"):
            cls.temp.cleanup()
        if hasattr(cls, "key_temp"):
            cls.key_temp.cleanup()

    @classmethod
    def _build_strict(cls, output):
        env = dict(os.environ)
        env["SOURCE_DATE_EPOCH"] = "1798588800"
        command = [
            *cli_prefix(), "build-native", SSSV_SOURCE.as_posix(),
            "--target", "wasm32", "--cc", cls.clang,
            "--tier", "2", "--policy", "strict",
            "--policy-file", SSSV_POLICY.as_posix(),
            "--signing-key", str(cls.private_path),
            "--output", str(output),
        ]
        result = subprocess.run(
            command, cwd=cls.project, env=env,
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise AssertionError(
                f"P7 strict SSSV WASM build failed ({result.returncode})\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )

    @staticmethod
    def _artifact_for(directory, manifest):
        entry = next(
            item for item in manifest["artifacts"]
            if item.get("kind") == "wasm-module" and item.get("act") == "main"
        )
        return directory / entry["binary"]

    def _recheck(self, artifact):
        stdout = __import__("io").StringIO()
        stderr = __import__("io").StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = cmd_recheck_artifact(type("Args", (), {
                "artifact": str(artifact),
                "trust_key": str(self.public_path),
            })())
        result = json.loads(stdout.getvalue()) if stdout.getvalue().strip() else None
        return status, result, stderr.getvalue()

    def test_s1_strict_build_captures_every_obligation_and_rechecks_exit_zero(self):
        obligations = self.manifest["audit_chain"]["obligations"]
        required = [
            item for item in obligations
            if item.get("verdict") in ("PROVEN", "UNKNOWN")
        ]
        queries = self.manifest.get("obligation_queries")
        self.assertTrue(required, "strict fixture must contain checked obligations")
        self.assertIsInstance(queries, list)
        query_index = {
            (item["id"], item["realm"], item["act"]): item
            for item in queries
        }
        self.assertEqual(len(query_index), len(queries))
        for obligation in required:
            identity = (obligation["id"], obligation["realm"], obligation["act"])
            self.assertIn(identity, query_index)
            self.assertEqual(
                query_index[identity]["solver_settings"]["producer_verdict"],
                obligation["verdict"],
            )

        expected = proof_manifest_fields(
            self.manifest["audit_chain"],
            self.manifest["module_ledgers"],
            self.manifest["acts"],
            queries,
        )
        self.assertEqual(self.manifest["proof_leaves"], expected["proof_leaves"])
        self.assertEqual(self.manifest["proof_root"], expected["proof_root"])

        status, result, errors = self._recheck(self.artifact)
        self.assertEqual(errors, "")
        self.assertEqual(status, 0)
        self.assertEqual(result["status"], "RECHECKED")
        self.assertEqual(result["unknown_preserved"], 0)
        self.assertEqual(result["execution"], "NOT_PERFORMED")

    def test_s2_capture_failure_rejects_strict_but_remains_optional_in_development(self):
        capture_project = self.root / "capture-project"
        capture_project.mkdir()
        source = capture_project / "capture_failure.sx"
        source.write_text(
            """realm p7.capture_failure

act increment [value ~ Int32] give Int32
    pact
        ask value >= 0 && value <= 1000
        vow result == value + 1
{
    give value + 1
}
""",
            encoding="utf-8",
        )
        strict_output = self.root / "capture-failure-strict"
        development_output = self.root / "capture-failure-development"

        def run_build(policy, output):
            stdout = __import__("io").StringIO()
            stderr = __import__("io").StringIO()
            command = [
                "build-native", source.name,
                "--policy", policy,
                "--policy-file", str(STRICT_POLICY),
                "--signing-key", str(self.private_path),
                "--output", str(output),
            ]
            previous = Path.cwd()
            try:
                os.chdir(capture_project)
                with patch.object(
                    Z3Ctypes,
                    "export_counterexample_query",
                    side_effect=RuntimeError("P7 forced query exporter failure"),
                ) as exporter:
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        status = cli_main(command)
            finally:
                os.chdir(previous)
            self.assertTrue(
                exporter.called,
                "test must exercise the real query exporter; "
                f"status={status}, stdout={stdout.getvalue()}, stderr={stderr.getvalue()}",
            )
            return status, stdout.getvalue(), stderr.getvalue()

        strict_status, strict_stdout, strict_stderr = run_build("strict", strict_output)
        self.assertEqual(strict_status, 8, strict_stderr)
        self.assertFalse((strict_output / "manifest.json").exists())
        self.assertFalse(list(strict_output.glob("*.so")))
        self.assertFalse(list(strict_output.glob("*.wasm")))
        self.assertFalse(list(strict_output.glob("*.exe")))
        self.assertTrue((strict_output / "ledger.json").is_file())
        rejected_ledger = json.loads(
            (strict_output / "ledger.json").read_text(encoding="utf-8")
        )
        self.assertFalse(rejected_ledger["artifact_emitted"])
        self.assertEqual(rejected_ledger["rejection"]["act"], "obligation-query-capture")

        development_status, _, development_stderr = run_build(
            "development", development_output
        )
        self.assertEqual(development_status, 0, development_stderr)
        development_manifest = json.loads(
            (development_output / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(development_manifest.get("obligation_queries"), [])

    def test_s3_legacy_manifest_loads_but_deep_trust_boot_rejects_missing_queries(self):
        legacy_directory = self.root / "legacy-no-queries"
        shutil.copytree(self.strict_output, legacy_directory)
        legacy_artifact = self._artifact_for(legacy_directory, self.manifest)

        payload = {
            key: value
            for key, value in self.manifest.items()
            if key != "signature"
        }
        payload.pop("obligation_queries")
        # No obligation_queries argument deliberately selects the exact schema-v2
        # legacy digest, while keeping the loader's required fields unchanged.
        payload.update(proof_manifest_fields(
            payload["audit_chain"], payload["module_ledgers"], payload["acts"]
        ))
        payload["proof_root_statement"] = build_proof_root_statement(
            payload, self.private_path
        )
        signed_legacy = sign_native_manifest(payload, self.private_path)
        (legacy_directory / "manifest.json").write_text(
            json.dumps(signed_legacy, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        loaded = verify_native_manifest(
            signed_legacy,
            self.public_path,
            legacy_artifact.name,
            hashlib.sha256(legacy_artifact.read_bytes()).hexdigest(),
        )
        self.assertNotIn("obligation_queries", loaded)
        with self.assertRaises(TrustBootError):
            SSSVHostValidator(
                legacy_artifact, self.public_path,
                act_name="main", deep_recheck=True,
            )

    def test_s4_demo_always_uses_deep_boot_and_healthz_is_sanitized(self):
        server = _NoSocketServer()
        with patch.object(web_app, "make_server", return_value=server) as make_server:
            web_app.main([
                "--artifact", str(self.artifact),
                "--trust-key", str(self.public_path),
                "--host", "127.0.0.1", "--port", "0",
            ])
        application = make_server.call_args.args[2]
        captured = {}

        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = headers

        response = b"".join(application({
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/healthz",
        }, start_response))
        payload = json.loads(response.decode("utf-8"))
        self.assertTrue(captured["status"].startswith("200 "))
        self.assertEqual(payload, {"status": "ok", "trust": "deep-verified"})
        serialized = json.dumps(payload)
        self.assertNotIn(str(self.public_path), serialized)
        self.assertNotIn(str(self.private_path), serialized)
        self.assertNotIn(str(self.artifact), serialized)

    def test_s6_strict_build_rejects_foreign_unknown_without_recheckable_query(self):
        source = self.root / "foreign_unknown.sx"
        source.write_text(
            """realm p7.foreign_unknown

act host_add [left ~ Int32, right ~ Int32] give Int32
    pact
        ask left < 0
        vow result > 0
    foreign "shera_host_add"
{
}
""",
            encoding="utf-8",
        )
        output = self.root / "strict-foreign-unknown"
        command = [
            *cli_prefix(), "build-native", str(source),
            "--target", "wasm32", "--cc", self.clang,
            "--policy", "strict", "--policy-file", str(STRICT_POLICY),
            "--signing-key", str(self.private_path),
            "--output", str(output),
        ]
        result = subprocess.run(
            command, cwd=self.root, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 5, result.stderr)
        self.assertFalse((output / "manifest.json").exists())
        self.assertFalse(list(output.glob("*.wasm")))
        self.assertTrue((output / "ledger.json").is_file())
        ledger = json.loads((output / "ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["status"], "UNKNOWN")
        self.assertFalse(ledger["artifact_emitted"])

    def test_s5_strict_rebuild_queries_and_proof_root_are_deterministic(self):
        second_manifest = json.loads(
            (self.strict_second_output / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            self.manifest["obligation_queries"],
            second_manifest["obligation_queries"],
        )
        self.assertEqual(self.manifest["proof_root"], second_manifest["proof_root"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
