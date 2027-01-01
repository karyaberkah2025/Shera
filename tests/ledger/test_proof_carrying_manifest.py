from __future__ import annotations

import copy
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

from src.cli.main import _execute_native_fd
from src.ledger.native_auth import (
    NativeAuthenticationError,
    canonical_native_json,
    proof_manifest_fields,
    sign_native_manifest,
    verify_native_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
COMMAND = shutil.which("shera") or sys.executable
SOURCE = "examples/native_exe/verified_algorithm.sx"


def cli_prefix():
    return [COMMAND] if COMMAND != sys.executable else [sys.executable, "-m", "src.cli.main"]


class ProofCarryingManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-p3-proof-")
        cls.root = Path(cls.temp.name)
        cls.private_path = cls.root / "signing-private.pem"
        cls.public_path = cls.root / "trust-public.pem"
        cls.key = Ed25519PrivateKey.generate()
        cls.private_path.write_bytes(cls.key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        cls.public_path.write_bytes(cls.key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))
        cls.output = cls.root / "build-one"
        cls._build(cls.output)
        cls.manifest = json.loads((cls.output / "manifest.json").read_text(encoding="utf-8"))
        cls.artifact_entry = cls.manifest["artifacts"][0]
        cls.artifact = cls.output / cls.artifact_entry["binary"]
        cls.digest = hashlib.sha256(cls.artifact.read_bytes()).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def _build(cls, output):
        env = dict(os.environ)
        env["SOURCE_DATE_EPOCH"] = "1798588800"
        command = [
            *cli_prefix(), "build-native", SOURCE,
            "--output", str(output),
            "--signing-key", str(cls.private_path),
        ]
        result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise AssertionError(
                f"build-native failed ({result.returncode})\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )

    def _signed(self, payload):
        return sign_native_manifest(payload, self.private_path)

    def _verify(self, manifest):
        return verify_native_manifest(
            manifest, self.public_path, self.artifact.name, self.digest
        )

    def test_t1_signed_build_has_deterministic_recomputable_merkle_root(self):
        self.assertEqual(self.manifest["schema_version"], 2)
        self.assertTrue(self.manifest["proof_root"])
        expected = proof_manifest_fields(
            self.manifest["audit_chain"],
            self.manifest["module_ledgers"],
            self.manifest["acts"],
            self.manifest.get("obligation_queries"),
        )
        self.assertEqual(self.manifest["proof_leaves"], expected["proof_leaves"])
        self.assertEqual(
            [leaf["key"] for leaf in self.manifest["proof_leaves"]],
            sorted(leaf["key"] for leaf in self.manifest["proof_leaves"]),
        )
        self.assertEqual(self.manifest["proof_root"], expected["proof_root"])
        self.assertEqual(self.manifest["signature"]["algorithm"], "Ed25519")
        self.assertEqual(self._verify(self.manifest)["schema_version"], 2)

        second = self.root / "build-two"
        self._build(second)
        second_manifest = json.loads((second / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(self.manifest["proof_root"], second_manifest["proof_root"])
        self.assertEqual(self.manifest["proof_leaves"], second_manifest["proof_leaves"])

    def test_t2_module_leaf_is_hash_of_canonical_sidecar_payload(self):
        module_record = {
            "ledger": {
                "module": {"realm": "dep.transitive"},
                "mutation": {"score": 0.91, "unknown": 0, "killed": 91},
            },
            "import_chains": ["app.main -> dep.transitive"],
        }
        fields = proof_manifest_fields(
            self.manifest["audit_chain"],
            [module_record],
            self.manifest["acts"],
            self.manifest.get("obligation_queries"),
        )
        module_leaf = next(
            item for item in fields["proof_leaves"]
            if item["key"] == "module:dep.transitive"
        )
        expected = hashlib.sha256(
            canonical_native_json(module_record["ledger"])
        ).hexdigest()
        self.assertEqual(module_leaf["hash"], expected)

    def test_t2_tampered_embedded_module_mutation_evidence_is_rejected(self):
        changed = copy.deepcopy({
            key: value for key, value in self.manifest.items() if key != "signature"
        })
        changed["module_ledgers"] = [{
            "ledger": {
                "module": {"realm": "transitive.synthetic"},
                "module_artifact_sha256": "a" * 64,
                "mutation": {"score": 0.8, "unknown": 1, "killed": 80},
            },
            "import_chains": ["app -> transitive.synthetic"],
        }]
        changed["audit_chain"]["module_ledgers"] = [{
            "realm": "transitive.synthetic",
            "module_artifact_sha256": "a" * 64,
            "import_chains": ["app -> transitive.synthetic"],
        }]
        changed.update(proof_manifest_fields(
            changed["audit_chain"], changed["module_ledgers"], changed["acts"],
            changed.get("obligation_queries"),
        ))
        # A valid build is then altered to claim a higher mutation score.
        tampered = copy.deepcopy(changed)
        tampered["module_ledgers"][0]["ledger"]["mutation"]["score"] = 1.0
        resigned = self._signed(tampered)
        with self.assertRaisesRegex(NativeAuthenticationError, "proof leaf set"):
            self._verify(resigned)

    def test_t3_tampered_proof_leaf_or_root_is_rejected(self):
        for field, mutate in (
            ("proof_leaves", lambda value: value[0].update(hash="0" * 64)),
            ("proof_root", lambda value: value.__setitem__("proof_root", "0" * 64)),
        ):
            with self.subTest(field=field):
                changed = copy.deepcopy({
                    key: value for key, value in self.manifest.items() if key != "signature"
                })
                if field == "proof_leaves":
                    mutate(changed[field])
                else:
                    mutate(changed)
                with self.assertRaises(NativeAuthenticationError):
                    self._verify(self._signed(changed))

    def test_t4_leaf_replay_across_different_source_hash_is_rejected(self):
        changed = copy.deepcopy({
            key: value for key, value in self.manifest.items() if key != "signature"
        })
        changed["audit_chain"]["source_files_hash"] = "f" * 64
        changed["shera_source_files_hash"] = "f" * 64
        with self.assertRaisesRegex(NativeAuthenticationError, "proof leaf set"):
            self._verify(self._signed(changed))

    def test_t5_missing_proof_root_fails_closed_before_native_load(self):
        changed = {
            key: copy.deepcopy(value)
            for key, value in self.manifest.items()
            if key not in ("signature", "proof_root")
        }
        resigned = self._signed(changed)
        isolated = self.root / "missing-proof"
        isolated.mkdir()
        copied_artifact = isolated / self.artifact.name
        shutil.copy2(self.artifact, copied_artifact)
        (isolated / "manifest.json").write_text(
            json.dumps(resigned), encoding="utf-8"
        )
        with patch("ctypes.CDLL") as native_load:
            with self.assertRaisesRegex(NativeAuthenticationError, "proof_root"):
                _execute_native_fd(
                    copied_artifact, [], self.public_path,
                    after_verify=lambda: self.fail("execution callback must not run"),
                )
            native_load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
