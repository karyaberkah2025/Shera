import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.cli.main import main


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
SPEC = "# Shera v0.1.2 native bring test specification\n"


def increment_source(strong=True):
    vow = "vow result == x + 1" if strong else "vow result >= 0"
    return f"""realm dep.c
act increment [x ~ Int8] give Int8
    pact
        ask x >= 0
        ask x <= 10
        {vow}
{{
    give x + 1
}}
"""


def write_project(root: Path, strong=True):
    (root / "spec").mkdir(parents=True)
    (root / "spec" / "SHERA-SPEC-v0.1.2.md").write_text(SPEC, encoding="utf-8")
    (root / "strict.policy").write_text(json.dumps(POLICY), encoding="utf-8")
    (root / "dep").mkdir()
    (root / "dep" / "c.sx").write_text(increment_source(strong), encoding="utf-8")
    (root / "dep" / "b.sx").write_text(
        """realm dep.b
bring dep.c.{increment}
act twice [x ~ Int8] give Int8
    pact
        ask x >= 0
        ask x <= 10
        vow result == x * 2 + 1
{
    give x * 2 + 1
}
""",
        encoding="utf-8",
    )
    (root / "app").mkdir()
    (root / "app" / "main.sx").write_text(
        """realm app.main
bring dep.b.{twice}
""",
        encoding="utf-8",
    )


class NativeBringMutationGateTests(unittest.TestCase):
    def setUp(self):
        self.project_temp = tempfile.TemporaryDirectory(prefix="shera-native-bring-")
        self.key_temp = tempfile.TemporaryDirectory(prefix="shera-native-bring-key-")
        self.root = Path(self.project_temp.name)
        self.key_root = Path(self.key_temp.name)
        write_project(self.root)
        key = Ed25519PrivateKey.generate()
        self.private_key = self.key_root / "native-private.pem"
        self.private_key.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))

    def tearDown(self):
        self.key_temp.cleanup()
        self.project_temp.cleanup()

    def invoke(self, *args):
        previous = Path.cwd()
        stdout, stderr = io.StringIO(), io.StringIO()
        try:
            os.chdir(self.root)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = main([
                    "build-native", "app/main.sx",
                    "--signing-key", str(self.private_key),
                    "--policy-file", "strict.policy",
                    *args,
                ])
            return code, stdout.getvalue(), stderr.getvalue()
        finally:
            os.chdir(previous)

    def dev_build(self, output="native-dev"):
        code, stdout, stderr = self.invoke(
            "--policy", "development", "--output", output,
        )
        self.assertEqual(code, 0, stdout + stderr)
        manifest = json.loads((self.root / output / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn(manifest["binary_label"], ("unverified", "verified-partial"))
        self.assertNotEqual(manifest["binary_label"], "verified")
        self.assertEqual(manifest["signature"]["algorithm"], "Ed25519")
        return manifest

    def strict_build(self, output="native-strict"):
        return self.invoke(
            "--policy", "strict", "--output", output,
        )

    def test_native_strict_rejects_proven_but_weak_transitive_module_before_binary_emission(self):
        (self.root / "dep" / "c.sx").write_text(
            increment_source(strong=False), encoding="utf-8"
        )
        dev_manifest = self.dev_build()
        weak = next(
            item["ledger"]["module"]
            for item in dev_manifest["module_ledgers"]
            if item["ledger"]["module"]["realm"] == "dep.c"
        )
        self.assertLess(weak["mutation"]["score"], 0.8)
        code, stdout, stderr = self.strict_build()
        self.assertEqual(code, 8, stdout + stderr)
        self.assertIn("dep.c", stderr)
        self.assertIn("app.main -> dep.b -> dep.c", stderr)
        self.assertFalse(
            (self.root / "native-strict").exists(),
            "strict module rejection must happen before native output creation",
        )

    def test_native_strict_accepts_strong_modules_and_signed_manifest_binds_transitive_snapshots(self):
        (self.root / "dep" / "c.sx").write_text(
            increment_source(strong=True), encoding="utf-8"
        )
        self.dev_build()
        code, stdout, stderr = self.strict_build()
        self.assertEqual(code, 0, stdout + stderr)
        output = self.root / "native-strict"
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        ledger = json.loads((output / "ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["signature"]["algorithm"], "Ed25519")
        manifest_modules = {
            item["ledger"]["module"]["realm"]: item for item in manifest["module_ledgers"]
        }
        ledger_modules = {
            item["ledger"]["module"]["realm"]: item for item in ledger["module_ledgers"]
        }
        self.assertEqual(set(manifest_modules), {"dep.b", "dep.c"})
        self.assertEqual(set(ledger_modules), {"dep.b", "dep.c"})
        self.assertEqual(
            manifest_modules["dep.c"]["import_chains"],
            ["app.main -> dep.b -> dep.c"],
        )
        self.assertEqual(manifest["source_files_hash"], manifest["shera_source_files_hash"])

    def test_native_strict_without_previous_development_evidence_is_unknown_and_emits_no_output(self):
        code, stdout, stderr = self.strict_build()
        self.assertEqual(code, 8, stdout + stderr)
        self.assertIn("UNKNOWN", stderr)
        self.assertIn("dep.c", stderr)
        self.assertIn("app.main -> dep.b -> dep.c", stderr)
        self.assertFalse((self.root / "native-strict").exists())

    def test_native_development_with_bring_generates_unverified_partial_snapshots(self):
        manifest = self.dev_build()
        self.assertEqual(manifest["policy"], "development")
        self.assertEqual(manifest["binary_label"], "verified-partial")
        self.assertEqual(
            {item["ledger"]["module"]["realm"] for item in manifest["module_ledgers"]},
            {"dep.b", "dep.c"},
        )
        self.assertTrue((self.root / "native-dev" / "ledger.json").is_file())


if __name__ == "__main__":
    unittest.main()
