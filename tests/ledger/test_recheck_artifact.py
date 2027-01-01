from __future__ import annotations

import contextlib
import copy
import ctypes
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import wasmtime
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.cli.main import cmd_recheck_artifact
from src.dsa.solver import SMTEncoder, Z3Ctypes
from src.ledger.native_auth import (
    build_proof_root_statement,
    proof_manifest_fields,
    sign_native_manifest,
)


ROOT = Path(__file__).resolve().parents[2]
COMMAND = shutil.which("shera") or sys.executable
VALID_SOURCE = "examples/native_exe/verified_algorithm.sx"
UNKNOWN_SOURCE = "tests/ledger/fixtures/recheck_unknown.sx"


def cli_prefix():
    return [COMMAND] if COMMAND != sys.executable else [sys.executable, "-m", "src.cli.main"]


class RecheckArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-p4-recheck-")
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

        cls.valid_output = cls.root / "valid"
        cls.valid_second_output = cls.root / "valid-second"
        cls.unknown_output = cls.root / "unknown"
        cls._build(VALID_SOURCE, cls.valid_output)
        cls._build(VALID_SOURCE, cls.valid_second_output)
        cls._build(UNKNOWN_SOURCE, cls.unknown_output)

        cls.valid_manifest = json.loads(
            (cls.valid_output / "manifest.json").read_text(encoding="utf-8")
        )
        cls.second_manifest = json.loads(
            (cls.valid_second_output / "manifest.json").read_text(encoding="utf-8")
        )
        cls.unknown_manifest = json.loads(
            (cls.unknown_output / "manifest.json").read_text(encoding="utf-8")
        )
        cls.valid_artifact = cls.valid_output / cls.valid_manifest["artifacts"][0]["binary"]
        cls.unknown_artifact = cls.unknown_output / cls.unknown_manifest["artifacts"][0]["binary"]

        # Prime the process-wide Z3 library handle. Recheck creates a fresh Z3 context
        # and solver per query; tests below forbid any new dynamic load or artifact launch.
        cls.z3_runtime = Z3Ctypes()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def _build(cls, source, output):
        env = dict(os.environ)
        env["SOURCE_DATE_EPOCH"] = "1798588800"
        command = [
            *cli_prefix(), "build-native", source,
            "--output", str(output),
            "--signing-key", str(cls.private_path),
        ]
        result = subprocess.run(
            command, cwd=ROOT, env=env, capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            raise AssertionError(
                f"build-native failed ({result.returncode})\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )

    def _invoke(self, artifact):
        output = io.StringIO()
        errors = io.StringIO()
        args = SimpleNamespace(artifact=str(artifact), trust_key=str(self.public_path))
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = cmd_recheck_artifact(args)
        payload = json.loads(output.getvalue()) if output.getvalue().strip() else None
        return status, payload, errors.getvalue()

    def _copy_output(self, source, name):
        destination = self.root / name
        shutil.copytree(source, destination)
        return destination

    def _resign(self, payload):
        payload.update(proof_manifest_fields(
            payload["audit_chain"], payload["module_ledgers"], payload["acts"],
            payload["obligation_queries"],
        ))
        payload["proof_root_statement"] = build_proof_root_statement(
            payload, self.private_path
        )
        return sign_native_manifest(payload, self.private_path)

    def test_r1_valid_artifact_rechecks_every_proven_obligation(self):
        proven = [
            item for item in self.valid_manifest["audit_chain"]["obligations"]
            if item.get("verdict") == "PROVEN"
        ]
        self.assertTrue(proven)
        self.assertEqual(
            len(proven),
            len(self.valid_manifest["obligation_queries"]),
        )
        started = time.perf_counter()
        status, result, errors = self._invoke(self.valid_artifact)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 10.0, f"fixture recheck took {elapsed:.3f}s")
        print(
            f"P4.0 R1 measured: {len(proven)} PROVEN obligation(s) "
            f"rechecked in {elapsed * 1000:.1f} ms"
        )
        self.assertEqual(errors, "")
        self.assertEqual(status, 0)
        self.assertEqual(result["status"], "RECHECKED")
        self.assertEqual(result["rechecked"], len(proven))
        self.assertEqual(result["execution"], "NOT_PERFORMED")

    def test_r2_signed_unknown_to_proven_flip_is_caught_by_sat_counterexample(self):
        output = self._copy_output(self.unknown_output, "r2")
        manifest_path = output / "manifest.json"
        changed = json.loads(manifest_path.read_text(encoding="utf-8"))
        unknown = next(
            item for item in changed["audit_chain"]["obligations"]
            if item.get("verdict") == "UNKNOWN"
        )
        identity = (unknown["id"], unknown["realm"], unknown["act"])
        self.assertTrue(any(
            (query["id"], query["realm"], query["act"]) == identity
            for query in changed["obligation_queries"]
        ))
        unknown["verdict"] = "PROVEN"
        for item in changed["audit_chain"]["acts"]:
            if item["realm"] == identity[1] and item["act"] == identity[2]:
                item["verdict"] = "PROVEN"
        for item in changed["acts"]:
            if item["realm"] == identity[1] and item["act"] == identity[2]:
                item["verdict"] = "PROVEN"
        manifest_path.write_text(
            json.dumps(self._resign(changed), sort_keys=True), encoding="utf-8"
        )
        artifact = output / changed["artifacts"][0]["binary"]
        status, result, errors = self._invoke(artifact)
        self.assertEqual(errors, "")
        self.assertEqual(status, 4)
        self.assertEqual(result["status"], "BREACH")
        self.assertEqual(result["obligation_id"], identity[0])
        self.assertTrue(result["counterexample"])

    def test_r3_tampered_smt2_fails_audit_before_solver(self):
        output = self._copy_output(self.valid_output, "r3")
        manifest_path = output / "manifest.json"
        changed = json.loads(manifest_path.read_text(encoding="utf-8"))
        changed["obligation_queries"][0]["smt2"] += "\n; tampered"
        # Re-sign without rebuilding the Merkle leaf: signature is valid, digest is not.
        changed = sign_native_manifest(changed, self.private_path)
        manifest_path.write_text(json.dumps(changed), encoding="utf-8")
        artifact = output / changed["artifacts"][0]["binary"]
        with patch.object(
            Z3Ctypes, "recheck_smt2",
            side_effect=AssertionError("solver must not run before digest verification"),
        ) as solve:
            status, result, errors = self._invoke(artifact)
        self.assertEqual(status, 8)
        self.assertIsNone(result)
        self.assertIn("artifact re-check error", errors)
        solve.assert_not_called()

    def test_r4_unknown_verdict_remains_unknown_and_is_not_promoted(self):
        unknown_count = sum(
            item.get("verdict") == "UNKNOWN"
            for item in self.unknown_manifest["audit_chain"]["obligations"]
        )
        self.assertGreater(unknown_count, 0)
        with patch.object(
            Z3Ctypes, "recheck_smt2",
            side_effect=AssertionError("UNKNOWN obligations must not be promoted"),
        ) as solve:
            status, result, errors = self._invoke(self.unknown_artifact)
        self.assertEqual(errors, "")
        self.assertEqual(status, 5)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertEqual(result["unknown_preserved"], unknown_count)
        solve.assert_not_called()

    def test_r5_obligation_queries_are_deterministic_across_rebuilds(self):
        self.assertTrue(self.valid_manifest["obligation_queries"])
        self.assertEqual(
            self.valid_manifest["obligation_queries"],
            self.second_manifest["obligation_queries"],
        )

    def test_recheck_query_retains_unsatisfiable_match_path_constraints(self):
        backend = Z3Ctypes(capture_queries=True)
        config = backend.cfg()
        context = backend.ctxf(config)
        backend.del_cfg(config)
        encoder = SMTEncoder.__new__(SMTEncoder)
        encoder.backend = backend
        encoder.ctx = context
        encoder.timeout_ms = 5000
        encoder.text_order_constraints = []
        try:
            impossible_path = backend.mk_false(context)
            self.assertEqual(
                SMTEncoder._path_feasibility(encoder, [impossible_path]),
                "UNSAT",
            )
            self.assertEqual(len(backend.captured_assertions), 1)
            query = backend.export_counterexample_query(context)
            verdict, _ = backend.recheck_smt2(query, 5000)
            self.assertEqual(verdict, "UNSAT")
        finally:
            backend.del_ctx(context)

    def test_r6_recheck_never_loads_or_executes_the_artifact(self):
        with patch(
            "ctypes.CDLL", side_effect=AssertionError("unexpected dynamic library load")
        ), patch(
            "subprocess.run", side_effect=AssertionError("unexpected subprocess launch")
        ), patch(
            "subprocess.Popen", side_effect=AssertionError("unexpected subprocess launch")
        ), patch.object(
            wasmtime, "Module", side_effect=AssertionError("unexpected Wasmtime module load")
        ):
            status, result, errors = self._invoke(self.valid_artifact)
        self.assertEqual(errors, "")
        self.assertEqual(status, 0)
        self.assertEqual(result["execution"], "NOT_PERFORMED")


if __name__ == "__main__":
    unittest.main()
