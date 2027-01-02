from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.cli.main import _execute_native_fd
from src.ledger.native_auth import NativeAuthenticationError
from src.ledger.trust import sha256_payload


ROOT = Path(__file__).resolve().parents[1]
COMMAND = shutil.which("shera") or sys.executable
SOURCE = "examples/native_exe/verified_algorithm.sx"


def cli_prefix():
    return [COMMAND] if COMMAND != sys.executable else [sys.executable, "-m", "src.cli.main"]


class F3CDAuthenticityAndReproducibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-f3cd-")
        cls.root = Path(cls.temp.name)
        cls.private_path = cls.root / "signing-private.pem"
        cls.public_path = cls.root / "trust-public.pem"
        cls.untrusted_path = cls.root / "untrusted-public.pem"
        key = Ed25519PrivateKey.generate()
        cls.private_path.write_bytes(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        cls.public_path.write_bytes(key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))
        other = Ed25519PrivateKey.generate()
        cls.untrusted_path.write_bytes(other.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))
        cls.build_root = cls.root / "signed-build"
        cls._build(cls.build_root)
        cls.manifest = json.loads((cls.build_root / "manifest.json").read_text(encoding="utf-8"))
        cls.artifact_entry = cls.manifest["artifacts"][0]
        cls.artifact_path = cls.build_root / cls.artifact_entry["binary"]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def _build(cls, output: Path, *, opt_level="2", source=SOURCE, extra_env=None):
        env = dict(os.environ)
        env["SOURCE_DATE_EPOCH"] = "1798588800"
        if extra_env:
            env.update(extra_env)
        command = [
            *cli_prefix(), "build-native", source,
            "--output", str(output),
            "--signing-key", str(cls.private_path),
            "--opt-level", opt_level,
        ]
        result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise AssertionError(
                f"build-native failed ({result.returncode})\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
        return json.loads((output / "manifest.json").read_text(encoding="utf-8"))

    def _copy_signed_build(self, name):
        target = self.root / name
        shutil.copytree(self.build_root, target)
        return target, target / self.artifact_path.name

    def test_signed_sidecar_covers_artifact_sources_proofs_toolchain_and_c_inputs(self):
        manifest = self.manifest
        self.assertEqual(manifest["signature"]["algorithm"], "Ed25519")
        native_implementation_files = {
            **manifest["link_source_hashes"],
            **manifest["header_hashes"],
        }
        expected_aggregate = (
            sha256_payload({
                "shera_source_files_hash": manifest["shera_source_files_hash"],
                "native_implementation_files": dict(sorted(native_implementation_files.items())),
            })
            if native_implementation_files
            else manifest["shera_source_files_hash"]
        )
        self.assertEqual(manifest["source_files_hash"], expected_aggregate)
        self.assertEqual(
            manifest["header_hashes"]["native/shera_lexer.h"],
            hashlib.sha256((ROOT / "native/shera_lexer.h").read_bytes()).hexdigest(),
        )
        self.assertTrue(manifest["dsa_semantics"])
        self.assertTrue(manifest["lowering_semantics"])
        self.assertTrue(manifest["toolchain"])
        self.assertEqual(len(manifest["compiler_sha256"]), 64)
        self.assertTrue(manifest["flags"])
        self.assertEqual(manifest["link_sources"], [])
        self.assertEqual(manifest["artifact_sha256"][self.artifact_path.name],
                         self.artifact_entry["artifact_sha256"])
        self.assertEqual(manifest["acts"][0]["verdict"], "PROVEN")
        self.assertEqual(manifest["acts"][0]["tier"], 2)
        self.assertEqual(
            hashlib.sha256(self.artifact_path.read_bytes()).hexdigest(),
            self.artifact_entry["artifact_sha256"],
        )

    def test_signed_sidecar_covers_handwritten_ffi_implementation_hashes(self):
        output = self.root / "signed-ffi"
        command = [
            *cli_prefix(), "build-native", "examples/shared_object/ffi_demo.sx",
            "--link-source", "native/ffi_impl.c",
            "--output", str(output),
            "--signing-key", str(self.private_path),
        ]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        expected = hashlib.sha256((ROOT / "native/ffi_impl.c").read_bytes()).hexdigest()
        self.assertEqual(manifest["link_sources"], ["native/ffi_impl.c"])
        self.assertEqual(manifest["link_source_hashes"]["native/ffi_impl.c"], expected)
        self.assertEqual(
            [item["path"] for item in manifest["file_domains"]["handwritten_c_sources"]],
            ["native/ffi_impl.c"],
        )
        self.assertEqual(manifest["signature"]["algorithm"], "Ed25519")

    def test_strict_exec_native_runs_authenticated_function_from_open_fd(self):
        result = _execute_native_fd(
            self.artifact_path, [15], self.public_path, act_name="checksum"
        )
        self.assertEqual(result["result"], 472)
        self.assertEqual(result["execution"], "verified-open-fd")
        self.assertEqual(result["signature"], "Ed25519")

    def test_binary_mutation_is_rejected_before_loading(self):
        copied, binary = self._copy_signed_build("binary-tampered")
        with binary.open("ab") as handle:
            handle.write(b"tamper")
        with self.assertRaisesRegex(NativeAuthenticationError, "SHA-256 mismatch"):
            _execute_native_fd(binary, [15], self.public_path, act_name="checksum")

    def test_sidecar_mutation_is_rejected_by_signature(self):
        copied, binary = self._copy_signed_build("sidecar-tampered")
        manifest_path = copied / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["source_files_hash"] = "0" * 64
        manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
        with self.assertRaisesRegex(NativeAuthenticationError, "signature is invalid"):
            _execute_native_fd(binary, [15], self.public_path, act_name="checksum")

    def test_signature_from_untrusted_key_is_rejected(self):
        with self.assertRaisesRegex(NativeAuthenticationError, "untrusted key"):
            _execute_native_fd(
                self.artifact_path, [15], self.untrusted_path, act_name="checksum"
            )

    def test_path_swap_after_fd_verification_executes_original_inode(self):
        copied, binary = self._copy_signed_build("path-swap")
        replacement_source = self.root / "replacement.c"
        replacement_source.write_text(
            "#include <stdint.h>\n"
            "int32_t shera_checksum(int32_t value) { (void)value; return 999; }\n",
            encoding="utf-8",
        )
        replacement = copied / "replacement.so"
        cc = shutil.which("cc")
        self.assertIsNotNone(cc)
        built = subprocess.run(
            [cc, "-shared", "-fPIC", "-O2", str(replacement_source), "-o", str(replacement)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(built.returncode, 0, built.stderr)

        def swap_path_after_verification():
            os.replace(replacement, binary)

        result = _execute_native_fd(
            binary, [15], self.public_path, act_name="checksum",
            after_verify=swap_path_after_verification,
        )
        self.assertEqual(result["result"], 472)
        # The pathname now names the replacement, but that is not the inode loaded by exec-native.
        import ctypes
        replacement_library = ctypes.CDLL(str(binary))
        replacement_function = replacement_library.shera_checksum
        replacement_function.argtypes = [ctypes.c_int32]
        replacement_function.restype = ctypes.c_int32
        self.assertEqual(replacement_function(15), 999)

    def test_same_environment_two_builds_have_identical_artifact_hashes(self):
        one = self._build(self.root / "repro-one")
        two = self._build(self.root / "repro-two")
        self.assertEqual(one["flags"], two["flags"])
        self.assertEqual(one["toolchain"], two["toolchain"])
        self.assertEqual(one["source_files_hash"], two["source_files_hash"])
        self.assertEqual(one["artifact_sha256"], two["artifact_sha256"])
        first_hash = one["artifact_sha256"][one["artifacts"][0]["binary"]]
        second_hash = two["artifact_sha256"][two["artifacts"][0]["binary"]]
        self.assertEqual(first_hash, second_hash)

    def test_unsigned_manifest_is_rejected_by_strict_exec_native(self):
        copied, binary = self._copy_signed_build("unsigned-manifest")
        manifest_path = copied / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.pop("signature")
        manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")

        command = [
            *cli_prefix(), "exec-native", str(binary),
            "--policy", "strict", "--trust-key", str(self.public_path),
            "--act", "checksum", "--args", "[15]",
        ]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("no supported Ed25519 signature", result.stderr)

    def test_changing_compiler_optimization_flag_changes_artifact_hash(self):
        unoptimized = self._build(self.root / "repro-opt-level-0", opt_level="0")
        optimized = self.manifest
        self.assertNotEqual(unoptimized["flags"], optimized["flags"])
        unoptimized_hash = unoptimized["artifact_sha256"][
            unoptimized["artifacts"][0]["binary"]
        ]
        optimized_hash = optimized["artifact_sha256"][
            optimized["artifacts"][0]["binary"]
        ]
        self.assertNotEqual(unoptimized_hash, optimized_hash)

    def test_changing_one_source_changes_artifact_hash(self):
        changed_root = ROOT / ".shera" / "f3cd-source-variant"
        changed_root.mkdir(parents=True, exist_ok=True)
        changed_source = changed_root / "verified_algorithm_changed.sx"
        source_text = (ROOT / SOURCE).read_text(encoding="utf-8")
        changed_source.write_text(
            source_text.replace("result == value * 31 + 7", "result == value * 31 + 8")
                       .replace("result >= 7 && result <= 31007", "result >= 8 && result <= 31008")
                       .replace("weighted + 7", "weighted + 8"),
            encoding="utf-8",
        )
        try:
            manifest = self._build(
                self.root / "source-changed-build",
                source=changed_source.relative_to(ROOT).as_posix(),
            )
        finally:
            changed_source.unlink(missing_ok=True)
            try:
                changed_root.rmdir()
            except OSError:
                pass
        base_hash = self.manifest["artifact_sha256"][self.artifact_path.name]
        changed_hash = manifest["artifact_sha256"][manifest["artifacts"][0]["binary"]]
        self.assertNotEqual(base_hash, changed_hash)

    def test_exec_native_requires_strict_policy_and_external_trust_anchor(self):
        base = [*cli_prefix(), "exec-native", str(self.artifact_path),
                "--act", "checksum", "--args", "[15]"]

        without_trust_key = subprocess.run(
            [*base, "--policy", "strict"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(without_trust_key.returncode, 0)
        self.assertIn("requires SHERA_NATIVE_TRUST_PUBLIC_KEY or --trust-key",
                      without_trust_key.stderr)

        non_strict_policy = subprocess.run(
            [*base, "--policy", "development", "--trust-key", str(self.public_path)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertNotEqual(non_strict_policy.returncode, 0)
        self.assertIn("invalid choice", non_strict_policy.stderr)

        valid_strict = subprocess.run(
            [*base, "--policy", "strict", "--trust-key", str(self.public_path)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(valid_strict.returncode, 0, valid_strict.stderr)
        self.assertEqual(json.loads(valid_strict.stdout)["result"], 472)


if __name__ == "__main__":
    unittest.main()
