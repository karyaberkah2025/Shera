from __future__ import annotations

import copy
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.cli.main import _select_proof_key, cmd_verify_artifact, cmd_verify_proof
import wasmtime

from src.ledger.native_auth import (
    NativeAuthenticationError,
    build_inclusion_certificate,
    build_proof_root_statement,
    merkle_root,
    proof_manifest_fields,
    sign_native_manifest,
    verify_inclusion_certificate,
)

ROOT = Path(__file__).resolve().parents[2]
COMMAND = shutil.which("shera") or sys.executable
SOURCE = "examples/native_exe/verified_algorithm.sx"


def cli_prefix():
    return [COMMAND] if COMMAND != sys.executable else [sys.executable, "-m", "src.cli.main"]


class ProofInclusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-p31-")
        cls.root = Path(cls.temp.name)
        cls.private_path = cls.root / "signing-private.pem"
        cls.public_path = cls.root / "trust-public.pem"
        cls.key = Ed25519PrivateKey.generate()
        cls._write_keypair(cls.key, cls.private_path, cls.public_path)
        cls.output = cls.root / "build-one"
        cls._build(cls.output)
        cls.manifest = json.loads((cls.output / "manifest.json").read_text(encoding="utf-8"))
        cls.artifact_entry = cls.manifest["artifacts"][0]
        cls.artifact = cls.output / cls.artifact_entry["binary"]
        cls.digest = hashlib.sha256(cls.artifact.read_bytes()).hexdigest()
        cls.act_key = next(
            leaf["key"] for leaf in cls.manifest["proof_leaves"]
            if not leaf["key"].startswith("module:")
        )

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @staticmethod
    def _write_keypair(key, private_path, public_path):
        private_path.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        public_path.write_bytes(key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))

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

    def _module_payload(self):
        module_record = {
            "ledger": {
                "module": {"realm": "dep.transitive"},
                "module_artifact_sha256": "a" * 64,
                "mutation": {"score": 0.91, "unknown": 0, "killed": 91},
            },
            "import_chains": ["app.main -> dep.transitive"],
        }
        payload = {
            "schema_version": 2,
            "source_files_hash": "b" * 64,
            "dsa_semantics": "dsa-test-v1",
            "lowering_semantics": "lower-test-v1",
            "shera_source_files_hash": "b" * 64,
            "audit_chain": {
                "source_files_hash": "b" * 64,
                "dsa_semantics": "dsa-test-v1",
                "acts": [],
                "obligations": [],
                "module_ledgers": [{
                    "realm": "dep.transitive",
                    "module_artifact_sha256": "a" * 64,
                    "import_chains": ["app.main -> dep.transitive"],
                }],
            },
            "module_ledgers": [module_record],
            "acts": [],
        }
        fields = proof_manifest_fields(payload["audit_chain"], payload["module_ledgers"], [])
        payload.update(fields)
        payload["proof_root_statement"] = build_proof_root_statement(payload, self.private_path)
        return payload

    def _cli_verify(self, artifact, manifest_path, emit_proof=None):
        isolated_manifest = manifest_path
        args = SimpleNamespace(
            artifact=str(artifact),
            trust_key=str(self.public_path),
            act=None,
            emit_proof=str(emit_proof) if emit_proof else None,
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = cmd_verify_artifact(args)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_i1_act_and_module_certificates_verify_with_trust_key_only(self):
        act_certificate = build_inclusion_certificate(self.manifest, self.act_key)
        result = verify_inclusion_certificate(act_certificate, self.public_path)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["key"], self.act_key)

        module_payload = self._module_payload()
        module_certificate = build_inclusion_certificate(module_payload, "module:dep.transitive")
        module_result = verify_inclusion_certificate(module_certificate, self.public_path)
        self.assertEqual(module_result["key"], "module:dep.transitive")

    def test_i2_tampered_leaf_hash_and_verdict_implicit_change_are_rejected(self):
        certificate = build_inclusion_certificate(self.manifest, self.act_key)
        certificate["leaf_hash"] = "0" * 64
        with self.assertRaises(NativeAuthenticationError):
            verify_inclusion_certificate(certificate, self.public_path)

        changed = copy.deepcopy(self.manifest)
        for record in changed["audit_chain"]["acts"]:
            if f'{record["realm"]}.{record["act"]}' == self.act_key:
                record["verdict"] = "BREACH"
        for record in changed["acts"]:
            if f'{record["realm"]}.{record["act"]}' == self.act_key:
                record["verdict"] = "BREACH"
        changed_leaves = proof_manifest_fields(
            changed["audit_chain"], changed["module_ledgers"], changed["acts"],
            changed.get("obligation_queries"),
        )["proof_leaves"]
        changed_leaf = next(item for item in changed_leaves if item["key"] == self.act_key)
        verdict_tamper = build_inclusion_certificate(self.manifest, self.act_key)
        verdict_tamper["leaf_hash"] = changed_leaf["hash"]
        with self.assertRaises(NativeAuthenticationError):
            verify_inclusion_certificate(verdict_tamper, self.public_path)

    def test_unqualified_act_name_is_rejected_when_realms_are_ambiguous(self):
        payload = {"proof_leaves": [
            {"key": "finance.max", "hash": "a" * 64},
            {"key": "math.max", "hash": "b" * 64},
        ]}
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            _select_proof_key(payload, "max")
        self.assertEqual(_select_proof_key(payload, "finance.max"), "finance.max")

    def test_certificate_key_cannot_be_relabelled(self):
        certificate = build_inclusion_certificate(self.manifest, self.act_key)
        certificate["key"] = "attacker.forged_act"
        with self.assertRaisesRegex(NativeAuthenticationError, "key does not match leaf payload"):
            verify_inclusion_certificate(certificate, self.public_path)

    def test_i3_tampered_path_step_is_rejected(self):
        leaf_payload = {"realm": "realm", "act": "alpha"}
        other_payload = {"realm": "realm", "act": "beta"}
        leaves = [
            {"key": "realm.alpha", "hash": hashlib.sha256(json.dumps(leaf_payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()},
            {"key": "realm.beta", "hash": hashlib.sha256(json.dumps(other_payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()},
        ]
        root = merkle_root(leaves)
        envelope = build_proof_root_statement({
            "schema_version": 2, "proof_root": root,
            "source_files_hash": "c" * 64,
            "dsa_semantics": "dsa-test-v1",
            "lowering_semantics": "lower-test-v1",
        }, self.private_path)
        certificate = {
            "certificate_version": 1, "key": "realm.alpha",
            "leaf_hash": leaves[0]["hash"], "leaf_payload": leaf_payload,
            "path": [{"sibling": leaves[1]["hash"], "side": "right"}],
            "statement": envelope["statement"],
            "statement_signature": envelope["signature"],
        }
        certificate["path"][0]["sibling"] = "0" * 64
        with self.assertRaises(NativeAuthenticationError):
            verify_inclusion_certificate(certificate, self.public_path)
        empty_path = copy.deepcopy(certificate)
        empty_path["path"] = []
        with self.assertRaisesRegex(NativeAuthenticationError, "does not reach signed root"):
            verify_inclusion_certificate(empty_path, self.public_path)

    def test_i4_certificate_replay_and_statement_swap_are_rejected(self):
        old_certificate = build_inclusion_certificate(self.manifest, self.act_key)
        changed = {
            key: copy.deepcopy(value)
            for key, value in self.manifest.items()
            if key != "signature"
        }
        changed["audit_chain"]["source_files_hash"] = "f" * 64
        changed["shera_source_files_hash"] = "f" * 64
        changed["source_files_hash"] = "e" * 64
        changed.update(proof_manifest_fields(
            changed["audit_chain"], changed["module_ledgers"], changed["acts"],
            changed.get("obligation_queries"),
        ))
        changed["proof_root_statement"] = build_proof_root_statement(changed, self.private_path)
        other_signed = self._signed(changed)
        other_statement = other_signed["proof_root_statement"]
        replay = copy.deepcopy(old_certificate)
        replay["statement"] = other_statement["statement"]
        replay["statement_signature"] = other_statement["signature"]
        with self.assertRaises(NativeAuthenticationError):
            verify_inclusion_certificate(replay, self.public_path)
        self.assertEqual(verify_inclusion_certificate(old_certificate, self.public_path)["status"], "VERIFIED")

    def test_i5_wrong_trust_key_is_rejected(self):
        wrong_private = Ed25519PrivateKey.generate()
        wrong_private_path = self.root / "wrong-private.pem"
        wrong_public_path = self.root / "wrong-public.pem"
        self._write_keypair(wrong_private, wrong_private_path, wrong_public_path)
        certificate = build_inclusion_certificate(self.manifest, self.act_key)
        with self.assertRaises(NativeAuthenticationError):
            verify_inclusion_certificate(certificate, wrong_public_path)

    def test_i6_odd_width_and_single_leaf_paths_verify(self):
        payloads = [{"realm": "realm", "act": f"act{index}", "kind": "odd-tree-test"} for index in range(3)]
        leaves = [
            {"key": f"realm.act{index}", "hash": hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
            for index, payload in enumerate(payloads)
        ]
        root = merkle_root(leaves)
        for index, leaf in enumerate(leaves):
            level = [bytes.fromhex(item["hash"]) for item in leaves]
            cursor = index
            path = []
            while len(level) > 1:
                if len(level) % 2:
                    level.append(level[-1])
                sibling_index = cursor - 1 if cursor % 2 else cursor + 1
                path.append({
                    "sibling": level[sibling_index].hex(),
                    "side": "left" if cursor % 2 else "right",
                })
                level = [
                    hashlib.sha256(level[offset] + level[offset + 1]).digest()
                    for offset in range(0, len(level), 2)
                ]
                cursor //= 2
            envelope = build_proof_root_statement({
                "schema_version": 2, "proof_root": root,
                "source_files_hash": "c" * 64,
                "dsa_semantics": "dsa-test-v1",
                "lowering_semantics": "lower-test-v1",
            }, self.private_path)
            certificate = {
                "certificate_version": 1, "key": leaf["key"],
                "leaf_hash": leaf["hash"], "leaf_payload": payloads[index],
                "path": path, "statement": envelope["statement"],
                "statement_signature": envelope["signature"],
            }
            self.assertEqual(
                verify_inclusion_certificate(certificate, self.public_path)["proof_root"],
                root,
            )

        single_payload = {"realm": "solo", "act": "act", "single": "leaf"}
        single = [{
            "key": "solo.act",
            "hash": hashlib.sha256(json.dumps(single_payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        }]
        single_root = merkle_root(single)
        envelope = build_proof_root_statement({
            "schema_version": 2, "proof_root": single_root,
            "source_files_hash": "d" * 64, "dsa_semantics": "dsa-test-v1",
            "lowering_semantics": "lower-test-v1",
        }, self.private_path)
        certificate = {
            "certificate_version": 1, "key": "solo.act",
            "leaf_hash": single[0]["hash"], "leaf_payload": single_payload,
            "path": [], "statement": envelope["statement"],
            "statement_signature": envelope["signature"],
        }
        self.assertEqual(
            verify_inclusion_certificate(certificate, self.public_path)["proof_root"],
            single_root,
        )


    def test_i7_verify_artifact_is_offline_and_never_executes(self):
        proof_file = self.root / "act-proof.json"
        args = SimpleNamespace(
            artifact=str(self.artifact), trust_key=str(self.public_path),
            act=self.act_key, emit_proof=str(proof_file),
        )
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), patch("ctypes.CDLL", side_effect=AssertionError("CDLL called")), patch(
            "subprocess.run", side_effect=AssertionError("subprocess.run called")
        ), patch.object(wasmtime, "Module", side_effect=AssertionError("wasmtime.Module called")):
            status = cmd_verify_artifact(args)
        self.assertEqual(status, 0)
        self.assertTrue(proof_file.is_file())
        self.assertEqual(json.loads(stdout.getvalue())["execution"], "NOT_PERFORMED")
        certificate = json.loads(proof_file.read_text(encoding="utf-8"))
        self.assertEqual(verify_inclusion_certificate(certificate, self.public_path)["status"], "VERIFIED")

    def test_i8_tampered_binary_manifest_and_missing_proof_fail_closed(self):
        isolated = self.root / "tamper-cases"
        isolated.mkdir()
        binary_copy = isolated / self.artifact.name
        shutil.copy2(self.artifact, binary_copy)
        manifest_path = isolated / "manifest.json"
        manifest_path.write_text((self.output / "manifest.json").read_text(encoding="utf-8"), encoding="utf-8")

        binary_copy.write_bytes(binary_copy.read_bytes() + b"tamper")
        status, _, _ = self._cli_verify(binary_copy, manifest_path)
        self.assertEqual(status, 8)

        shutil.copy2(self.artifact, binary_copy)
        changed_manifest = copy.deepcopy(self.manifest)
        changed_manifest["proof_root"] = "0" * 64
        manifest_path.write_text(json.dumps(changed_manifest), encoding="utf-8")
        status, _, _ = self._cli_verify(binary_copy, manifest_path)
        self.assertEqual(status, 8)

        missing = {
            key: copy.deepcopy(value)
            for key, value in self.manifest.items()
            if key not in ("signature", "proof_root")
        }
        manifest_path.write_text(json.dumps(self._signed(missing)), encoding="utf-8")
        status, _, _ = self._cli_verify(binary_copy, manifest_path)
        self.assertEqual(status, 8)

    def test_i9_root_statement_is_deterministic_for_identical_build(self):
        second = self.root / "build-two"
        self._build(second)
        second_manifest = json.loads((second / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(
            self.manifest["proof_root_statement"],
            second_manifest["proof_root_statement"],
        )
        self.assertEqual(
            self.manifest["proof_root_statement"]["signature"]["key_id"],
            self.manifest["signature"]["key_id"],
        )

    def test_verify_proof_cli_and_legacy_v2_statement_compatibility(self):
        certificate_path = self.root / "cli-proof.json"
        certificate_path.write_text(
            json.dumps(build_inclusion_certificate(self.manifest, self.act_key)),
            encoding="utf-8",
        )
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            status = cmd_verify_proof(SimpleNamespace(
                file=str(certificate_path), trust_key=str(self.public_path)
            ))
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(stdout.getvalue())["status"], "VERIFIED")

        legacy = {
            key: copy.deepcopy(value)
            for key, value in self.manifest.items()
            if key not in ("signature", "proof_root_statement")
        }
        legacy_signed = self._signed(legacy)
        from src.ledger.native_auth import verify_native_manifest
        payload = verify_native_manifest(
            legacy_signed, self.public_path, self.artifact.name, self.digest
        )
        self.assertNotIn("proof_root_statement", payload)

        legacy_dir = self.root / "legacy-no-statement"
        legacy_dir.mkdir()
        legacy_artifact = legacy_dir / self.artifact.name
        shutil.copy2(self.artifact, legacy_artifact)
        (legacy_dir / "manifest.json").write_text(
            json.dumps(legacy_signed), encoding="utf-8"
        )
        proof_output = self.root / "legacy-proof.json"
        status, _, _ = self._cli_verify(legacy_artifact, legacy_dir / "manifest.json", proof_output)
        self.assertEqual(status, 8)
        self.assertFalse(proof_output.exists())

    def test_present_invalid_root_statement_fails_closed(self):
        changed = {
            key: copy.deepcopy(value)
            for key, value in self.manifest.items()
            if key != "signature"
        }
        changed["proof_root_statement"]["statement"]["proof_root"] = "0" * 64
        resigned = self._signed(changed)
        from src.ledger.native_auth import verify_native_manifest
        with self.assertRaisesRegex(NativeAuthenticationError, "proof-root statement"):
            verify_native_manifest(
                resigned, self.public_path, self.artifact.name, self.digest
            )

    def test_duplicate_proof_keys_and_empty_tree_certificates_are_rejected(self):
        module = {
            "ledger": {"module": {"realm": "duplicate.realm"}, "module_artifact_sha256": "a" * 64},
            "import_chains": [],
        }
        audit = {"acts": [], "obligations": [], "source_files_hash": "b" * 64, "dsa_semantics": "dsa-test-v1"}
        with self.assertRaisesRegex(NativeAuthenticationError, "duplicate module ledger"):
            proof_manifest_fields(audit, [module, copy.deepcopy(module)], [])

        empty_payload = {
            "proof_root": hashlib.sha256(b"").hexdigest(),
            "proof_leaves": [],
            "proof_root_statement": build_proof_root_statement({
                "schema_version": 2,
                "proof_root": hashlib.sha256(b"").hexdigest(),
                "source_files_hash": "c" * 64,
                "dsa_semantics": "dsa-test-v1",
                "lowering_semantics": "lower-test-v1",
            }, self.private_path),
        }
        with self.assertRaisesRegex(NativeAuthenticationError, "empty proof tree"):
            build_inclusion_certificate(empty_payload, "no.leaf")

    def test_malformed_certificate_fields_fail_closed(self):
        certificate = build_inclusion_certificate(self.manifest, self.act_key)
        for field, value in (
            ("leaf_hash", "A" * 64),
            ("leaf_hash", "0" * 63),
            ("leaf_payload", []),
            ("path", {}),
            ("path", [{"sibling": "a" * 64, "side": "up"}]),
            ("key", ""),
            ("certificate_version", True),
        ):
            changed = copy.deepcopy(certificate)
            changed[field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaises(NativeAuthenticationError):
                    verify_inclusion_certificate(changed, self.public_path)


if __name__ == "__main__":
    unittest.main()
