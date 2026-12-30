import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from src.cli.main import main
from src.ledger.module_trust import (
    module_ledger_path, verify_module_ledger, _sha256, _integrity_digest,
)
from src.mutate.mutate import mutation_report
from src.parser.parser import parse


POLICY = {
    "schema_version": 1,
    "name": "strict",
    "mutation_threshold": 0.8,
    "critical_realms": ["kernel", "crypto", "money", "security"],
    "reject_unknown": True,
    "reject_assumed_in_critical": True,
    "require_foreign_boundary_guards": True,
    "require_bring_mutation_gate": True,
}
SPEC = "# Shera v0.1.2 test specification\n"


def increment_source(strong=True):
    vow = "vow result == x + 1" if strong else "vow result >= 0"
    return f"""realm dep.c
act increment [x ~ Int] give Int
    pact
        ask x >= 0
        {vow}
{{
    give x + 1
}}
"""


def write_project(root: Path, strong=True):
    (root / "spec").mkdir(parents=True)
    (root / "spec" / "SHERA-SPEC-v0.1.2.md").write_text(SPEC, encoding="utf-8")
    (root / "strict.policy").write_text(json.dumps(POLICY), encoding="utf-8")

    c = root / "dep" / "c.sx"
    c.parent.mkdir(parents=True)
    c.write_text(increment_source(strong), encoding="utf-8")

    b = root / "dep" / "b.sx"
    b.write_text(
        """realm dep.b
bring dep.c.{increment}
act twice [x ~ Int] give Int
    pact
        ask x >= 0
        vow result == x * 2 + 1
{
    give x * 2 + 1
}
""",
        encoding="utf-8",
    )

    app = root / "app" / "main.sx"
    app.parent.mkdir(parents=True)
    app.write_text(
        """realm app.main
bring dep.b.{twice}
""",
        encoding="utf-8",
    )
    return c


class BringMutationGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.c_source = write_project(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, argv):
        previous = Path.cwd()
        stdout = io.StringIO()
        stderr = io.StringIO()
        try:
            os.chdir(self.root)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = main(argv)
            return status, stdout.getvalue(), stderr.getvalue()
        finally:
            os.chdir(previous)

    def dev_build(self):
        status, stdout, stderr = self.invoke([
            "build", "--tier=2", "--policy", "development",
        ])
        self.assertEqual(status, 0, stderr + stdout)
        manifest = json.loads((self.root / ".shera" / "build" / "manifest.json").read_text())
        self.assertIn(manifest["binary_label"], ("unverified", "verified-partial"))
        self.assertNotEqual(manifest["binary_label"], "verified")

    def strict_build(self):
        return self.invoke([
            "build", "--tier=2", "--policy", "strict",
            "--policy-file", "strict.policy",
        ])

    def test_trust_budget_examples_have_distinct_measured_scores(self):
        examples = Path(__file__).resolve().parents[2] / "examples" / "trust_budget"
        safe = parse((examples / "safe_mod.sx").read_text(encoding="utf-8"))
        weak = parse((examples / "weak_mod.sx").read_text(encoding="utf-8"))
        safe_score = mutation_report(safe, safe.acts[0], 2)["score"]
        weak_score = mutation_report(weak, weak.acts[0], 2)["score"]
        self.assertGreaterEqual(safe_score, 0.8, safe_score)
        self.assertLess(weak_score, 0.8, weak_score)

    def test_strict_build_rejects_weak_transitive_module_and_reports_chain(self):
        self.c_source.write_text(increment_source(strong=False), encoding="utf-8")
        self.dev_build()
        sidecar = json.loads(
            module_ledger_path(self.root, "dep.c").read_text(encoding="utf-8")
        )
        score = sidecar["module"]["mutation"]["score"]
        self.assertLess(score, 0.8, json.dumps(sidecar["module"]["mutation"], indent=2))
        status, stdout, stderr = self.strict_build()
        self.assertEqual(status, 8, stdout + stderr)
        self.assertIn("dep.c", stderr)
        self.assertIn("app.main -> dep.b -> dep.c", stderr)
        self.assertIn("mutation_score", stderr)

    def test_strict_build_accepts_strong_transitive_modules(self):
        self.c_source.write_text(increment_source(strong=True), encoding="utf-8")
        self.dev_build()
        status, stdout, stderr = self.strict_build()
        self.assertEqual(status, 0, stderr + stdout)
        artifact = json.loads((self.root / ".shera" / "build" / "artifact.json").read_text())
        imported = {item["ledger"]["module"]["realm"] for item in artifact["module_ledgers"]}
        self.assertEqual(imported, {"dep.b", "dep.c"})

    def test_module_ledger_persists_dsa_obligations_and_rejects_unknown(self):
        self.c_source.write_text(
            """realm dep.c
act increment [x ~ Int] give Int {
    give x + 1
}
""",
            encoding="utf-8",
        )
        self.dev_build()
        sidecar = json.loads(
            module_ledger_path(self.root, "dep.c").read_text(encoding="utf-8")
        )
        self.assertEqual(sidecar["module"]["obligations"][0]["verdict"], "UNKNOWN")
        status, stdout, stderr = self.strict_build()
        self.assertEqual(status, 8, stdout + stderr)
        self.assertIn("non-PROVEN DSA obligation", stderr)
        self.assertIn("dep.c.increment", stderr)

    def test_unknown_module_obligation_requires_explicit_root_policy_assumption(self):
        self.dev_build()
        sidecar = json.loads(
            module_ledger_path(self.root, "dep.c").read_text(encoding="utf-8")
        )
        assumed_candidate = copy.deepcopy(sidecar)
        assumed_candidate["module"]["obligations"][0]["verdict"] = "UNKNOWN"
        assumed_candidate["module_artifact_sha256"] = _sha256(assumed_candidate["module"])
        assumed_candidate["integrity"]["digest"] = _integrity_digest(assumed_candidate)

        rejected = verify_module_ledger(assumed_candidate, assumed_candidate, 0.8)
        self.assertTrue(any("non-PROVEN DSA obligation" in item for item in rejected), rejected)

        allowed = verify_module_ledger(
            assumed_candidate,
            assumed_candidate,
            0.8,
            {("dep.c", "increment")},
        )
        self.assertFalse(any("non-PROVEN DSA obligation" in item for item in allowed), allowed)

    def test_missing_module_ledger_is_unknown_and_strict_rejects(self):
        status, stdout, stderr = self.strict_build()
        self.assertEqual(status, 8, stdout + stderr)
        self.assertIn("UNKNOWN", stderr)
        self.assertIn("dep.c", stderr)
        self.assertIn("app.main -> dep.b -> dep.c", stderr)

    def test_tampered_module_ledger_is_rejected(self):
        self.c_source.write_text(increment_source(strong=True), encoding="utf-8")
        self.dev_build()
        path = module_ledger_path(self.root, "dep.c")
        ledger = json.loads(path.read_text(encoding="utf-8"))
        ledger["module"]["mutation"]["score"] = 0.0
        path.write_text(json.dumps(ledger), encoding="utf-8")
        status, stdout, stderr = self.strict_build()
        self.assertEqual(status, 8, stdout + stderr)
        self.assertIn("integrity checksum mismatch", stderr)

    def test_changed_source_invalidates_previous_module_evidence(self):
        self.c_source.write_text(increment_source(strong=True), encoding="utf-8")
        self.dev_build()
        self.c_source.write_text(
            increment_source(strong=True) + "\n-- changed after module build\n",
            encoding="utf-8",
        )
        status, stdout, stderr = self.strict_build()
        self.assertEqual(status, 8, stdout + stderr)
        self.assertIn("stale", stderr)
        self.assertIn("dep.c", stderr)

    def test_score_at_or_above_threshold_is_accepted_after_real_rebuild(self):
        self.c_source.write_text(increment_source(strong=True), encoding="utf-8")
        self.dev_build()
        ledger = json.loads(
            module_ledger_path(self.root, "dep.c").read_text(encoding="utf-8")
        )
        self.assertGreaterEqual(ledger["module"]["mutation"]["score"], 0.8)
        status, stdout, stderr = self.strict_build()
        self.assertEqual(status, 0, stderr + stdout)


if __name__ == "__main__":
    unittest.main()
