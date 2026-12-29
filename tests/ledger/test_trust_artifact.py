import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from src.ledger.trust import (
    evaluate_policy, seal_pair, verify_pair, verify_trusted_execution,
    source_files_hash, sha256_payload, TrustArtifactError,
)


POLICY = {
    "schema_version": 1, "name": "strict", "mutation_threshold": 0.8,
    "critical_realms": ["money", "security", "kernel", "crypto"],
    "reject_unknown": True, "reject_assumed_in_critical": True,
    "require_foreign_boundary_guards": True,
}


def fixture_pair(score=1.0, verdict="PROVEN", entries=None):
    artifact = {
        "schema_version": 1,
        "dsa_semantics": "g5-proof-carrying-trust-ledger-1",
        "source_files": {"main.sx": hashlib.sha256(b"realm money\nact main [] give Int { give 7 }\n").hexdigest()},
        "source_files_hash": source_files_hash({"main.sx": hashlib.sha256(b"realm money\nact main [] give Int { give 7 }\n").hexdigest()}),
        "compiler_version": "0.1.0",
        "builds": [],
    }
    ledger = {
        "schema_version": 3,
        "entries": entries or [],
        "audit_chain": {
            "dsa_semantics": "g5-proof-carrying-trust-ledger-1",
            "source_files_hash": artifact["source_files_hash"],
            "artifact_hash": sha256_payload({k: v for k, v in artifact.items() if k != "binding"}),
            "compiler_version": artifact["compiler_version"],
            "acts": [{"realm": "money", "act": "main", "mutation_score": score, "tier": 2}],
            "obligations": [{"realm": "money", "act": "main", "verdict": verdict, "tier": 2}],
        },
    }
    artifact, ledger = seal_pair(artifact, ledger)
    material = {k: v for k, v in ledger.items() if k != "integrity"}
    ledger["integrity"] = {
        "algorithm": "sha3-256",
        "digest": hashlib.sha3_256(json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
    }
    return artifact, ledger


class TrustArtifactTests(unittest.TestCase):
    def test_pair_hashes_verify_and_artifact_tampering_is_rejected(self):
        artifact, ledger = fixture_pair()
        self.assertEqual(verify_pair(artifact, ledger), [])
        changed = dict(artifact)
        changed["builds"] = [{"injected": True}]
        self.assertTrue(any("artifact_sha256 mismatch" in x for x in verify_pair(changed, ledger)))

    def test_ledger_tampering_is_rejected(self):
        artifact, ledger = fixture_pair()
        changed = dict(ledger)
        changed["entries"] = [{"kind": "assumed", "realm": "money"}]
        self.assertTrue(verify_pair(artifact, changed))

    def test_weak_spec_is_rejected_even_when_dsa_is_proven(self):
        artifact, ledger = fixture_pair(score=0.79, verdict="PROVEN")
        failures = evaluate_policy(artifact, ledger, POLICY)
        self.assertTrue(any("weak specification" in item for item in failures))

    def test_strict_policy_rejects_unknown_obligation(self):
        artifact, ledger = fixture_pair(verdict="UNKNOWN")
        failures = evaluate_policy(artifact, ledger, POLICY)
        self.assertTrue(any("UNKNOWN obligation" in item for item in failures))

    def test_assumed_in_critical_realm_is_rejected(self):
        artifact, ledger = fixture_pair(entries=[{"kind": "assumed", "realm": "money"}])
        failures = evaluate_policy(artifact, ledger, POLICY)
        self.assertTrue(any("assumed is forbidden" in item for item in failures))

    def test_foreign_without_boundary_guards_is_rejected(self):
        artifact, ledger = fixture_pair(entries=[{
            "kind": "foreign", "realm": "security", "act": "invoke",
            "boundary_guards": False,
        }])
        failures = evaluate_policy(artifact, ledger, POLICY)
        self.assertTrue(any("foreign boundary guards" in item for item in failures))

    def test_trusted_loader_checks_hashes_policy_and_source_before_returning_trust(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "main.sx"
            source.write_text("realm money\nact main [] give Int { give 7 }\n", encoding="utf-8")
            artifact, ledger = fixture_pair()
            artifact["source_files"] = {
                "main.sx": hashlib.sha256(source.read_bytes()).hexdigest()
            }
            artifact, ledger = seal_pair(artifact, {k: v for k, v in ledger.items() if k != "integrity"})
            material = {k: v for k, v in ledger.items() if k != "integrity"}
            ledger["integrity"] = {
                "algorithm": "sha3-256",
                "digest": hashlib.sha3_256(json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            }
            artifact_path = root / "artifact.json"
            ledger_path = root / "ledger.json"
            policy_path = root / "strict.policy"
            artifact_path.write_text(json.dumps(artifact), encoding="utf-8")
            ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
            policy_path.write_text(json.dumps(POLICY), encoding="utf-8")
            result = verify_trusted_execution(artifact_path, ledger_path, source, policy_path, project_root=root)
            self.assertEqual(result["status"], "TRUSTED")
            source.write_text(source.read_text() + "# tampered\n", encoding="utf-8")
            with self.assertRaisesRegex(TrustArtifactError, "source SHA-256 mismatch"):
                verify_trusted_execution(artifact_path, ledger_path, source, policy_path, project_root=root)


    def test_cli_strict_run_rejects_source_changed_after_build_with_old_ledger_and_artifact(self):
        import contextlib
        import io
        import os
        from src.cli.main import main

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "main.sx"
            source.write_text("realm demo\n\nact main [] give Int\n    pact\n        vow result == 7\n{\n    give 7\n}\n", encoding="utf-8")
            (root / "strict.policy").write_text(json.dumps(POLICY), encoding="utf-8")
            previous = Path.cwd()
            try:
                os.chdir(root)
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    build_status = main(["build", "--policy", "strict"])
                self.assertEqual(build_status, 0, stderr.getvalue() + stdout.getvalue())
                artifact_before = (root / ".shera" / "build" / "artifact.json").read_bytes()
                ledger_before = (root / ".shera" / "ledger.json").read_bytes()
                artifact_doc = json.loads(artifact_before)
                ledger_doc = json.loads(ledger_before)
                self.assertEqual(ledger_doc["audit_chain"]["source_files_hash"], artifact_doc["source_files_hash"])
                self.assertEqual(ledger_doc["audit_chain"]["artifact_hash"], artifact_doc["binding"]["artifact_sha256"])
                source.write_text(source.read_text(encoding="utf-8") + "\n-- source changed after build\n", encoding="utf-8")
                self.assertEqual((root / ".shera" / "build" / "artifact.json").read_bytes(), artifact_before)
                self.assertEqual((root / ".shera" / "ledger.json").read_bytes(), ledger_before)
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    run_status = main(["run", "--policy", "strict", "main.sx"])
                self.assertEqual(run_status, 8)
                self.assertNotIn('"result": 7', stdout.getvalue())
                self.assertIn("source SHA-256 mismatch", stderr.getvalue())
            finally:
                os.chdir(previous)
    def test_cli_strict_run_executes_only_after_loader_accepts_bound_artifact(self):
        import contextlib
        import io
        import os
        from src.cli.main import main

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "main.sx"
            source.write_text("realm money\nact main [] give Int { give 7 }\n", encoding="utf-8")
            artifact, ledger = fixture_pair()
            artifact["source_files"] = {
                "main.sx": hashlib.sha256(source.read_bytes()).hexdigest()
            }
            artifact, ledger = seal_pair(artifact, {k: v for k, v in ledger.items() if k != "integrity"})
            material = {k: v for k, v in ledger.items() if k != "integrity"}
            ledger["integrity"] = {
                "algorithm": "sha3-256",
                "digest": hashlib.sha3_256(json.dumps(material, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            }
            build = root / ".shera" / "build"
            build.mkdir(parents=True)
            (root / ".shera" / "ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
            (build / "artifact.json").write_text(json.dumps(artifact), encoding="utf-8")
            (root / "strict.policy").write_text(json.dumps(POLICY), encoding="utf-8")
            previous = Path.cwd()
            try:
                os.chdir(root)
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    status = main(["run", "--policy", "strict", "main.sx"])
                self.assertEqual(status, 0, stdout.getvalue())
                self.assertIn('"result": 7', stdout.getvalue())
                self.assertIn('"status": "TRUSTED"', stdout.getvalue())

                tampered = json.loads((build / "artifact.json").read_text(encoding="utf-8"))
                tampered["builds"] = [{"injected": "payload"}]
                (build / "artifact.json").write_text(json.dumps(tampered), encoding="utf-8")
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    status = main(["run", "--policy", "strict", "main.sx"])
                self.assertEqual(status, 8)
                self.assertNotIn('"result": 7', stdout.getvalue())
                self.assertIn("artifact_sha256 mismatch", stderr.getvalue())
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
