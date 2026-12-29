import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from src.cli.main import main, verify_with_auto_tier
from src.dsa.solver import verify_program
from src.ledger.trust import evaluate_policy, load_policy
from src.parser.parser import parse
from tests.dsa.test_dsa_loops import UNSUPPORTED_DYNAMIC
from tests.ledger.test_trust_artifact import TrustArtifactTests


ROOT = Path(__file__).resolve().parents[1]
WEAK_CLAMP = ROOT / "golden" / "clamp_weak.sx"


def strict_policy(root):
    policy = {
        "schema_version": 1,
        "name": "strict-adversarial-trial",
        "mutation_threshold": 0.8,
        "critical_realms": ["money", "security", "kernel", "crypto"],
        "reject_unknown": True,
        "reject_assumed_in_critical": True,
        "require_foreign_boundary_guards": True,
    }
    path = root / "strict.policy"
    path.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
    return path


class AdversarialTrustTrial(unittest.TestCase):
    def test_weak_spec_is_proven_but_mutation_gate_rejects_real_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_text = WEAK_CLAMP.read_text(encoding="utf-8")
            # Reuse the repository's real weak-clamp program, placing it in a
            # critical realm so the existing strict policy applies its gate.
            source_text = source_text.replace(
                "realm golden.mutation", "realm money", 1
            )
            (root / "main.sx").write_text(source_text, encoding="utf-8")
            strict_policy(root)

            previous = Path.cwd()
            try:
                os.chdir(root)
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    development_status = main(["build", "--policy", "development"])
                self.assertEqual(
                    development_status, 0, stderr.getvalue() + stdout.getvalue()
                )

                artifact_path = root / ".shera" / "build" / "artifact.json"
                ledger_path = root / ".shera" / "ledger.json"
                artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
                ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
                act_record = next(
                    item for item in ledger["audit_chain"]["acts"]
                    if item["realm"] == "money" and item["act"] == "clamp10"
                )
                self.assertEqual(act_record["verdict"], "PROVEN")
                self.assertIsInstance(act_record["mutation_score"], (int, float))
                self.assertLess(act_record["mutation_score"], 0.8)
                self.assertGreater(act_record["mutation_survived_spec_gap"], 0)

                policy = load_policy(root / "strict.policy")
                failures = evaluate_policy(artifact, ledger, policy)
                self.assertTrue(
                    any("weak specification" in failure for failure in failures),
                    failures,
                )

                # This JSON assertion is assembled only from the actual
                # development-build ledger and the production policy evaluator.
                # policy_decision is derived from evaluate_policy because a
                # rejected build intentionally does not persist a new ledger.
                observed_chain = json.loads(json.dumps({
                    "dsa_verdict": act_record["verdict"],
                    "mutation_score": act_record["mutation_score"],
                    "policy_decision": "REJECTED" if failures else "ACCEPTED",
                }))
                self.assertEqual(observed_chain["dsa_verdict"], "PROVEN")
                self.assertLess(observed_chain["mutation_score"], 0.8)
                self.assertEqual(observed_chain["policy_decision"], "REJECTED")

                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    strict_status = main(["build", "--policy", "strict"])
                self.assertEqual(strict_status, 8, stderr.getvalue() + stdout.getvalue())
                rejection = json.loads(stderr.getvalue())
                self.assertEqual(rejection["status"], "POLICY_REJECTED")
                self.assertTrue(any("weak specification" in x for x in rejection["failures"]))

                # cmd_build writes the fresh audit ledger before policy evaluation,
                # but does not emit/seal a matching artifact after rejection.
                rejected_ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
                self.assertEqual(rejected_ledger["build_outcome"]["status"], "POLICY_REJECTED")
                self.assertFalse(rejected_ledger["build_outcome"]["artifact_emitted"])
                self.assertFalse(rejected_ledger["build_outcome"]["execution_permitted"])
                self.assertEqual(
                    rejected_ledger["build_outcome"]["candidate_artifact_sha256"],
                    rejected_ledger["audit_chain"]["artifact_hash"],
                )
                from src.ledger.ledger import Ledger
                from src.ledger.trust import verify_pair
                self.assertEqual(
                    rejected_ledger["integrity"]["digest"],
                    Ledger._integrity_digest(rejected_ledger),
                )
                self.assertTrue(verify_pair(artifact, rejected_ledger))
                self.assertEqual(
                    json.loads(artifact_path.read_text(encoding="utf-8")),
                    artifact,
                )
                self.assertEqual(rejection["diagnostic_ledger"], ".shera/ledger.json")
                self.assertIn("Ditolak oleh strict policy", rejection["summary"])
                rejected_act = next(
                    item for item in rejected_ledger["audit_chain"]["acts"]
                    if item["realm"] == "money" and item["act"] == "clamp10"
                )
                observed_rejection = json.loads(json.dumps({
                    "dsa_verdict": rejected_act["verdict"],
                    "mutation_score": rejected_act["mutation_score"],
                    "policy_decision": rejection["status"].replace("POLICY_", ""),
                }))
                self.assertEqual(observed_rejection["dsa_verdict"], "PROVEN")
                self.assertLess(observed_rejection["mutation_score"], 0.8)
                self.assertEqual(observed_rejection["policy_decision"], "REJECTED")
            finally:
                os.chdir(previous)

    def test_artifact_source_tampering_is_part_of_official_trial(self):
        # Reuse the existing end-to-end regression verbatim rather than
        # maintaining a second copy of its build/tamper/run procedure.
        TrustArtifactTests().test_cli_strict_run_rejects_source_changed_after_build_with_old_ledger_and_artifact()

    def test_dynamic_loop_without_invariant_remains_unknown_and_strict_policy_rejects(self):
        program = parse(UNSUPPORTED_DYNAMIC)
        reports, _ = verify_with_auto_tier(program)
        report = reports[0]
        self.assertEqual(report["verdict"], "UNKNOWN")
        self.assertEqual(report["tier_policy"], "auto-v1")
        self.assertEqual(report["tiers_attempted"], [2])
        self.assertEqual(report["solver"], "unavailable-or-unsupported")
        self.assertIn(
            "statically determined trip count of at most 8",
            report["obligations"][0]["explanation"],
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = UNSUPPORTED_DYNAMIC.replace(
                "realm loops.unknown", "realm security.loops", 1
            )
            (root / "main.sx").write_text(source, encoding="utf-8")
            strict_policy(root)
            previous = Path.cwd()
            try:
                os.chdir(root)
                stdout = io.StringIO()
                stderr = io.StringIO()
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    status = main(["build", "--tier=auto", "--policy", "strict"])
                self.assertEqual(status, 8, stderr.getvalue() + stdout.getvalue())
                rejection = json.loads(stderr.getvalue())
                self.assertEqual(rejection["status"], "POLICY_REJECTED")
                self.assertTrue(any("UNKNOWN obligation" in item for item in rejection["failures"]))
                self.assertFalse((root / ".shera" / "build" / "manifest.json").exists())
                rejected_ledger_path = root / ".shera" / "ledger.json"
                self.assertTrue(rejected_ledger_path.exists())
                rejected_ledger = json.loads(rejected_ledger_path.read_text(encoding="utf-8"))
                self.assertEqual(rejected_ledger["build_outcome"]["status"], "POLICY_REJECTED")
                self.assertFalse(rejected_ledger["build_outcome"]["artifact_emitted"])
                self.assertFalse(rejected_ledger["build_outcome"]["execution_permitted"])
                from src.ledger.ledger import Ledger
                self.assertEqual(
                    rejected_ledger["integrity"]["digest"],
                    Ledger._integrity_digest(rejected_ledger),
                )
                self.assertTrue(any(
                    item.get("verdict") == "UNKNOWN"
                    for item in rejected_ledger["audit_chain"]["obligations"]
                ))
                self.assertFalse((root / ".shera" / "build" / "artifact.json").exists())
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
