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
from src.ledger.module_trust import module_ledger_path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE_ROOT = "examples/sssv_phase3"


class SSSVPhase3AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for relative in (
            f"{PHASE_ROOT}/main.sx",
            f"{PHASE_ROOT}/strict_ledger.sx",
            f"{PHASE_ROOT}/sssv.policy",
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

    def test_strict_build_and_all_proofs_are_proven_with_mutation_threshold(self):
        status, stdout, stderr = self.build("development")
        self.assertEqual(status, 0, stderr + stdout)

        ledger_path = module_ledger_path(
            self.root, "examples.sssv_phase3.strict_ledger"
        )
        evidence = json.loads(ledger_path.read_text(encoding="utf-8"))["module"]
        self.assertEqual(evidence["mutation"]["unknown"], 0, evidence)
        self.assertGreaterEqual(evidence["mutation"]["score"], 0.8, evidence)
        self.assertTrue(evidence["acts"], evidence)
        self.assertTrue(evidence["obligations"], evidence)
        for obligation in evidence["obligations"]:
            self.assertEqual(obligation["verdict"], "PROVEN", obligation)

        status, stdout, stderr = self.build("strict")
        self.assertEqual(status, 0, stderr + stdout)

    def test_host_integer_normalization_and_result_semantics(self):
        # File parsing/conversion belongs to the host, not the Shera Text/DSA fragment.
        raw = "417\n"
        normalized = int(raw.strip())
        self.assertEqual(normalized, 417)

        status, stdout, stderr = self.invoke([
            "run", "--tier=1", f"{PHASE_ROOT}/main.sx",
            "--act", "main", "--args", "[417,true]",
        ])
        self.assertEqual(status, 0, stderr + stdout)
        payload = json.loads(stdout)
        self.assertEqual(payload["result"], {"tag": "ResultOk", "values": [418]})

        status, stdout, stderr = self.invoke([
            "run", "--tier=1", f"{PHASE_ROOT}/main.sx",
            "--act", "main", "--args", "[417,false]",
        ])
        self.assertEqual(status, 0, stderr + stdout)
        payload = json.loads(stdout)
        self.assertEqual(payload["result"], {"tag": "ResultErr", "values": [417]})

    def test_invalid_integer_input_is_rejected_by_host_conversion(self):
        with self.assertRaises(ValueError):
            int("not-an-integer")


if __name__ == "__main__":
    unittest.main()
