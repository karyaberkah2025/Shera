from __future__ import annotations

import contextlib
import io
import json
import re
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from src.cli.main import main as shera_main
from src.ledger.module_trust import module_ledger_path

REPO_ROOT = Path(__file__).resolve().parents[2]
PHASE_ROOT = "examples/sssv_phase3"


def parse_host_integer(raw: str) -> int:
    """Normalize an ASCII decimal host value before dispatching it to Shera."""
    if not isinstance(raw, str):
        raise ValueError("host integer input must be text")
    normalized = raw.strip(" \\t\\r\\n")
    if not re.fullmatch(r"[+-]?[0-9]+", normalized):
        raise ValueError("host integer must be ASCII decimal")
    value = int(normalized, 10)
    if not -(1 << 63) <= value < (1 << 63):
        raise ValueError("host Int is outside signed Int64")
    return value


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

        # The entrypoint is recorded in the project audit_chain; only brought
        # modules receive separate .shera/modules sidecars.
        project_ledger = json.loads(
            (self.root / ".shera/ledger.json").read_text(encoding="utf-8")
        )
        audit_chain = project_ledger["audit_chain"]
        entrypoint_realm = "examples.sssv_phase3.main"
        entrypoint_acts = [
            item for item in audit_chain["acts"]
            if item["realm"] == entrypoint_realm
        ]
        self.assertTrue(entrypoint_acts, audit_chain)
        for act in entrypoint_acts:
            self.assertEqual(act["verdict"], "PROVEN", act)
            self.assertEqual(act["mutation_unknown"], 0, act)
            self.assertGreaterEqual(act["mutation_score"], 0.8, act)
        entrypoint_obligations = [
            item for item in audit_chain["obligations"]
            if item["realm"] == entrypoint_realm
        ]
        self.assertTrue(entrypoint_obligations, audit_chain)
        for obligation in entrypoint_obligations:
            self.assertEqual(obligation["verdict"], "PROVEN", obligation)

        imported_ledger_path = module_ledger_path(
            self.root, "examples.sssv_phase3.strict_ledger"
        )
        imported_evidence = json.loads(
            imported_ledger_path.read_text(encoding="utf-8")
        )["module"]
        self.assertEqual(imported_evidence["mutation"]["unknown"], 0, imported_evidence)
        self.assertGreaterEqual(imported_evidence["mutation"]["score"], 0.8, imported_evidence)
        self.assertTrue(imported_evidence["acts"], imported_evidence)
        self.assertTrue(imported_evidence["obligations"], imported_evidence)
        for obligation in imported_evidence["obligations"]:
            self.assertEqual(obligation["verdict"], "PROVEN", obligation)

        status, stdout, stderr = self.build("strict")
        self.assertEqual(status, 0, stderr + stdout)

    def test_host_integer_normalization_and_result_semantics(self):
        # The host reads the actual input file and normalizes it before Shera sees Int.
        input_file = self.root / f"{PHASE_ROOT}/balance.txt"
        input_file.write_text("417\n", encoding="utf-8")
        raw = input_file.read_text(encoding="utf-8")
        normalized = parse_host_integer(raw)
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
        input_file = self.root / f"{PHASE_ROOT}/invalid_balance.txt"
        input_file.write_text("not-an-integer\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            parse_host_integer(input_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
