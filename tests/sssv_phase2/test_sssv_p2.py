from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from examples.sssv_phase2.host import SSSVPhase2Host
from src.cli.main import main as shera_main
from src.dsa.solver import verify_program
from src.ledger.module_trust import module_ledger_path
from src.modules.loader import load_linked_project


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

    def test_positive_build_proves_validator_and_writes_validated_output(self):
        status, stdout, stderr = self.build("development")
        self.assertEqual(status, 0, stderr + stdout)

        ledger_path = module_ledger_path(
            self.root, "examples.sssv_phase2.stdlib.validator"
        )
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        evidence = ledger["module"]
        self.assertGreaterEqual(evidence["mutation"]["score"], 0.8)

        # Temporary remote-debug instrumentation: expose the complete DSA report
        # for every validator act whose persisted ledger verdict is not PROVEN.
        failed_obligations = [
            item for item in evidence["obligations"]
            if item.get("verdict") != "PROVEN"
        ]
        if failed_obligations:
            failed_acts = {item.get("act") for item in failed_obligations}
            emitted_acts = set()
            try:
                linked = load_linked_project(
                    self.root / f"{PHASE_ROOT}/main.sx",
                    project_root=self.root,
                )
                reports = verify_program(linked.program, 2)
                for report in reports:
                    if report.act not in failed_acts:
                        continue
                    debug_report = {
                        "act_name": report.act,
                        "verdict": report.verdict,
                        "solver": report.solver,
                        "explanation": report.explanation,
                        "counter_example": report.counter_example,
                        "counter_examples": report.counter_examples,
                        "obligation": report.obligation,
                        "suggestion": report.suggestion,
                        "realm": report.realm,
                        "tier": report.tier,
                        "proof_mode": report.proof_mode,
                        "proof_scope": report.proof_scope,
                        "proof_obligations": report.proof_obligations,
                        "timeout_ms": report.timeout_ms,
                        "elapsed_ms": report.elapsed_ms,
                    }
                    print(
                        "DEBUG UNKNOWN: " + json.dumps(
                            debug_report, ensure_ascii=False, default=str, sort_keys=True
                        ),
                        file=sys.stderr,
                        flush=True,
                    )
                    emitted_acts.add(report.act)
            except Exception as exc:
                print(
                    "DEBUG UNKNOWN REPORT EXTRACTION FAILED: "
                    + f"{type(exc).__name__}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )

            # The persisted ledger is a fallback if the live report cannot be
            # reconstructed; it still preserves the exact act and explanation.
            for item in failed_obligations:
                if item.get("act") not in emitted_acts:
                    print(
                        "DEBUG UNKNOWN LEDGER: " + json.dumps(
                            item, ensure_ascii=False, default=str, sort_keys=True
                        ),
                        file=sys.stderr,
                        flush=True,
                    )

        self.assertEqual(
            {item["verdict"] for item in evidence["obligations"]},
            {"PROVEN"},
        )

        # The production profile must also accept the strong imported module.
        status, stdout, stderr = self.build("strict")
        self.assertEqual(status, 0, stderr + stdout)

        result = SSSVPhase2Host(self.root).run(
            f"{PHASE_ROOT}/input.txt", strict=True
        )
        self.assertEqual(result["status"], "PROVEN", result)
        self.assertTrue(result["accepted"], result)
        output = self.root / PHASE_ROOT / "validated_output.txt"
        self.assertTrue(output.is_file())
        output_text = output.read_text(encoding="utf-8")
        self.assertIn("account-42", output_text)
        self.assertIn("verified-by-validator", output_text)

        # Missing required field must take Shera's ResultErr branch and quarantine.
        input_file = self.root / f"{PHASE_ROOT}/input.txt"
        input_file.write_text("note=optional-only\\n", encoding="utf-8")
        rejected = SSSVPhase2Host(self.root).run(
            f"{PHASE_ROOT}/input.txt", strict=True
        )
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
                [{"name": "key", "type": "Text"}, {"name": "input", "type": "Text"}],
            )
            self.assertIn("result", parse_field["pact"]["vow"][0])
            self.assertIn("bounded key=value field", parse_field["doc_string"])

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
