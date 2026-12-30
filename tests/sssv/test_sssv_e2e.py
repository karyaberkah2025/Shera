from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from src.cli.main import main as shera_main
from src.ledger.trust import TrustArtifactError
from examples.sssv.host import SSSVHost


REPO_ROOT = Path(__file__).resolve().parents[2]


class SSSVE2ETests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for relative in (
            "examples/sssv/main.sx",
            "examples/sssv/state_schema.sx",
            "examples/sssv/valid_save.txt",
            "examples/sssv/invalid_save.txt",
            "examples/sssv/sssv.policy",
            "stdlib/io.sx",
            "spec/SHERA-SPEC-v0.1.2.md",
        ):
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO_ROOT / relative, destination)

        previous = os.getcwd()
        stdout, stderr = io.StringIO(), io.StringIO()
        try:
            os.chdir(self.root)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                self.build_code = shera_main([
                    "build", "--tier=2", "--policy=development",
                    "--policy-file=examples/sssv/sssv.policy",
                ])
        finally:
            os.chdir(previous)
        self.build_stdout = stdout.getvalue()
        self.build_stderr = stderr.getvalue()
        self.assertEqual(self.build_code, 0, self.build_stderr + self.build_stdout)
        self.assertTrue((self.root / ".shera/build/artifact.json").is_file())
        self.assertTrue((self.root / ".shera/ledger.json").is_file())

    def tearDown(self):
        self.temp.cleanup()

    def _run(self, input_path: str):
        return SSSVHost(self.root).run(input_path, strict=True)

    def test_valid_save_is_proven_and_only_validated_output_is_written(self):
        result = self._run("examples/sssv/valid_save.txt")
        self.assertEqual(result.exit_code, 0, result.proof_record)
        self.assertTrue(result.accepted)
        self.assertEqual(result.status, "PROVEN")
        output = self.root / "examples/sssv/validated_save.txt"
        self.assertEqual(output.read_text(encoding="utf-8"), (self.root / "examples/sssv/valid_save.txt").read_text(encoding="utf-8"))
        self.assertFalse((self.root / "examples/sssv/valid_save.txt.quarantined").exists())
        self.assertEqual(result.trust.get("status"), "TRUSTED")

    def test_invalid_save_is_breach_and_quarantine_contains_z3_evidence(self):
        result = self._run("examples/sssv/invalid_save.txt")
        self.assertEqual(result.exit_code, 4, result.proof_record)
        self.assertFalse(result.accepted)
        self.assertEqual(result.status, "BREACH")
        quarantine = self.root / "examples/sssv/invalid_save.txt.quarantined"
        self.assertTrue(quarantine.is_file())
        record = json.loads(quarantine.read_text(encoding="utf-8"))
        self.assertEqual(record["status"], "BREACH")
        self.assertTrue(record["timestamp"])
        self.assertTrue(record["compiler_version"])
        self.assertEqual(len(record["input_sha256"]), 64)
        self.assertIn("z3_counterexample", record)
        self.assertEqual(record["integrity"], "MATCH")
        self.assertIn("gold", record["input_witness"])

    def test_input_tampering_after_build_is_quarantined_by_pinned_source_digest(self):
        path = self.root / "examples/sssv/valid_save.txt"
        path.write_text("gold=121\ninventory=1,2,3\nplayer_name=Ada\n", encoding="utf-8")
        result = self._run("examples/sssv/valid_save.txt")
        self.assertEqual(result.exit_code, 4, result.proof_record)
        self.assertEqual(result.proof_record["integrity"], "MISMATCH")
        self.assertIn("SHA-256", result.proof_record["reason"])
        quarantine = self.root / "examples/sssv/valid_save.txt.quarantined"
        self.assertTrue(quarantine.is_file())

    def test_invalid_utf8_is_quarantined_without_bypassing_text_capability(self):
        path = self.root / "examples/sssv/corrupt_save.txt"
        path.write_bytes(bytes([0xFF, 0xFE]))
        result = self._run("examples/sssv/corrupt_save.txt")
        self.assertEqual(result.exit_code, 4)
        self.assertEqual(result.status, "BREACH")
        self.assertIsNone(result.proof_record["input_sha256"])
        self.assertIn("utf-8", result.proof_record["reason"].lower())
        self.assertTrue((self.root / "examples/sssv/corrupt_save.txt.quarantined").is_file())

    def test_path_traversal_is_rejected_and_quarantined_inside_project_root(self):
        outside = self.root.parent / (self.root.name + "-outside.txt")
        outside.write_text("secret", encoding="utf-8")
        try:
            result = self._run("../" + outside.name)
            self.assertEqual(result.exit_code, 4)
            self.assertEqual(result.status, "BREACH")
            self.assertTrue((self.root / "examples/sssv/rejected_input.quarantined").is_file())
            self.assertEqual(outside.read_text(encoding="utf-8"), "secret")
        finally:
            outside.unlink(missing_ok=True)

    def test_strict_loader_rejects_source_tampering_after_build(self):
        source = self.root / "examples/sssv/state_schema.sx"
        source.write_text(source.read_text(encoding="utf-8") + "\n// post-build tampering\n", encoding="utf-8")
        with self.assertRaisesRegex(TrustArtifactError, "SHA-256 mismatch"):
            self._run("examples/sssv/valid_save.txt")


if __name__ == "__main__":
    unittest.main()
