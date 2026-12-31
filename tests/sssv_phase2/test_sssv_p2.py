from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from examples.sssv_phase2.host import SSSVPhase2Host
from src.cli.main import main as shera_main
from src.ledger.module_trust import module_ledger_path


REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE_ROOT = "examples/sssv_phase2"


class SSSVPhase2AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for relative in (
            f"{PHASE_ROOT}/main.sx",
            f"{PHASE_ROOT}/stdlib/validator.sx",
            f"{PHASE_ROOT}/weak_validator.sx",
            f"{PHASE_ROOT}/sssv.policy",
            f"{PHASE_ROOT}/input.txt",
            "spec/SHERA-SPEC-v0.1.2.md",
        ):
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO_ROOT / relative, destination)

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, argv):
        previous = os.getcwd()
        stdout, stderr = io.StringIO(), io.StringIO()
        try:
            os.chdir(self.root)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = shera_main(argv)
            return status, stdout.getvalue(), stderr.getvalue()
        finally:
            os.chdir(previous)

    def build(self, profile):
        return self.invoke([
            "build", "--tier=2", f"--policy={profile}",
            "--policy-file", f"{PHASE_ROOT}/sssv.policy",
        ])

    def test_bounded_prototype_documents_residual_unknown_and_writes_validated_output(self):
        status, stdout, stderr = self.build("development")
        self.assertEqual(status, 0, stderr + stdout)

        ledger_path = module_ledger_path(
            self.root, "examples.sssv_phase2.stdlib.validator"
        )
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        evidence = ledger["module"]
        self.assertGreaterEqual(evidence["mutation"]["score"], 0.8)
        # Phase 2 is intentionally a bounded prototype: parse_field retains four
        # documented UNKNOWN mutants. Do not relabel these as PROVEN or weaken
        # the verifier; field_size remains fully mutation-qualified.
        self.assertEqual(evidence["mutation"]["unknown"], 4, evidence["acts"])
        act_evidence = {item["act"]: item for item in evidence["acts"]}
        self.assertEqual(act_evidence["parse_field"]["unknown"], 4, act_evidence)
        self.assertEqual(act_evidence["field_size"]["unknown"], 0, act_evidence)
        self.assertEqual(act_evidence["field_size"]["score"], 1.0, act_evidence)

        for obligation in evidence["obligations"]:
            verdict = obligation["verdict"]
            self.assertEqual(verdict, "PROVEN", obligation)

        # The four residual UNKNOWN mutants must keep the strict gate closed.
        # Phase 2 runtime remains an explicitly UNVERIFIED bounded prototype.
        artifact = self.root / ".shera/build/artifact.json"
        if artifact.exists():
            artifact.unlink()
        status, stdout, stderr = self.build("strict")
        diagnostic = (stderr + stdout).lower()
        self.assertNotEqual(status, 0, "strict policy accepted a module with UNKNOWN mutants")
        self.assertIn("policy_rejected", diagnostic)
        self.assertIn("unknown: mutation engine left 4 mutant(s) unresolved", diagnostic)
        self.assertFalse(artifact.exists(), "strict rejection must not emit an executable artifact")

        result = SSSVPhase2Host(self.root).run(
            f"{PHASE_ROOT}/input.txt", strict=False
        )
        self.assertEqual(result["status"], "PROVEN", result)
        self.assertEqual(result["trust"]["status"], "UNVERIFIED", result)
        self.assertTrue(result["accepted"], result)
        output = self.root / PHASE_ROOT / "validated_output.txt"
        self.assertTrue(output.is_file())
        output_text = output.read_text(encoding="utf-8")
        self.assertIn("account-42", output_text)
        self.assertIn("verified-by-validator", output_text)

        input_file = self.root / f"{PHASE_ROOT}/input.txt"
        input_file.write_text("note=optional-only\\n", encoding="utf-8")
        rejected = SSSVPhase2Host(self.root).run(
            f"{PHASE_ROOT}/input.txt", strict=False
        )
        self.assertEqual(rejected["trust"]["status"], "UNVERIFIED", rejected)
        self.assertFalse(rejected["accepted"], rejected)
        quarantine = self.root / f"{PHASE_ROOT}/input.txt.quarantined"
        self.assertTrue(quarantine.is_file())
        self.assertIn("Rejected: missing field", quarantine.read_text(encoding="utf-8"))

    def test_strict_policy_rejects_weak_imported_validator(self):
        entry = self.root / PHASE_ROOT / "main.sx"
        source = entry.read_text(encoding="utf-8")
        source = source.replace(
            "bring examples.sssv_phase2.stdlib.validator",
            "bring examples.sssv_phase2.weak_validator",
        )
        entry.write_text(source, encoding="utf-8")

        status, stdout, stderr = self.build("development")
        self.assertEqual(status, 0, stderr + stdout)
        ledger = json.loads(
            module_ledger_path(
                self.root, "examples.sssv_phase2.weak_validator"
            ).read_text(encoding="utf-8")
        )
        self.assertLess(ledger["module"]["mutation"]["score"], 0.8)

        artifact = self.root / ".shera/build/artifact.json"
        if artifact.exists():
            artifact.unlink()
        status, stdout, stderr = self.build("strict")
        diagnostic = (stderr + stdout).lower()
        self.assertNotEqual(status, 0, "strict build accepted a weak validator")
        self.assertTrue(
            "trust budget" in diagnostic
            or "mutation_score" in diagnostic
            or "weak module specification" in diagnostic,
            diagnostic,
        )
        self.assertFalse(
            (self.root / ".shera/build/artifact.json").exists(),
            "strict rejection must not emit an executable artifact",
        )

    def test_parser_enforces_five_field_and_500_byte_bounds(self):
        with self.assertRaisesRegex(ValueError, "five-field"):
            SSSVPhase2Host.validate_record("\n".join(f"k{i}=v" for i in range(6)))
        with self.assertRaisesRegex(ValueError, "500-byte"):
            SSSVPhase2Host.validate_record("record=" + "x" * 501)

    def test_doc_json_and_markdown_include_act_signature_and_pact(self):
        source = REPO_ROOT / PHASE_ROOT / "stdlib/validator.sx"
        previous = os.getcwd()
        stdout, stderr = io.StringIO(), io.StringIO()
        try:
            os.chdir(REPO_ROOT)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = shera_main(["doc", str(source)])
            self.assertEqual(status, 0, stderr.getvalue())
            payload = json.loads(stdout.getvalue())
            parse_field = next(item for item in payload if item["name"] == "parse_field")
            self.assertEqual(
                parse_field["params"],
                [{"name": "input", "type": "Text"}, {"name": "key_prefix", "type": "Text"}],
            )
            self.assertIn("result", parse_field["pact"]["vow"][0])
            self.assertIn("host-normalized bounded record snapshot", parse_field["doc_string"])
            self.assertIn('missing required "record" key', parse_field["doc_string"])

            markdown_out, markdown_err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(markdown_out), contextlib.redirect_stderr(markdown_err):
                status = shera_main(["doc", str(source), "--format", "markdown"])
            self.assertEqual(status, 0, markdown_err.getvalue())
            self.assertIn("parse_field", markdown_out.getvalue())
            self.assertIn("result", markdown_out.getvalue())
        finally:
            os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
