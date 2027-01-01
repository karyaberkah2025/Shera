#!/usr/bin/env python3
"""Thin orchestration only: sign fixtures, invoke CLI, assert native verifier exits."""
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def canonical(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def main():
    with tempfile.TemporaryDirectory(prefix="shera-native-pkg-") as temporary:
        work = Path(temporary)
        private = Ed25519PrivateKey.generate()
        public = private.public_key()
        raw_public = public.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        key_path = work / "public_key.pem"
        source_path = work / "dependency.sx"
        source_bytes = b"realm demo.dependency\\nact run() -> Int { give 1 }\\n"
        source_path.write_bytes(source_bytes)
        key_path.write_bytes(public.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ))

        def signed_fixture(name, output_name, mutate=None):
            payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
            payload.pop("signature", None)
            if mutate:
                mutate(payload)
            payload["source_hash"] = hashlib.sha256(source_bytes).hexdigest()
            signature = private.sign(canonical(payload))
            payload["signature"] = {
                "algorithm": "Ed25519",
                "key_id": hashlib.sha256(raw_public).hexdigest(),
                "value": base64.b64encode(signature).decode("ascii"),
            }
            path = work / output_name
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            return path

        valid = signed_fixture("valid.json", "valid-signed.json")
        low = signed_fixture("low_mutation.json", "low-signed.json")
        unknown = signed_fixture("critical_unknown.json", "unknown-signed.json")
        tampered = signed_fixture("valid.json", "tampered.json")
        tampered_data = json.loads(tampered.read_text(encoding="utf-8"))
        tampered_data["mutation_score"] = 0.99
        tampered.write_text(json.dumps(tampered_data), encoding="utf-8")
        mismatch = signed_fixture("valid.json", "source-mismatch.json")
        mismatch_data = json.loads(mismatch.read_text(encoding="utf-8"))
        mismatch_data["source_hash"] = "0" * 64
        mismatch_payload = {k: v for k, v in mismatch_data.items() if k != "signature"}
        mismatch_data["signature"]["value"] = base64.b64encode(private.sign(canonical(mismatch_payload))).decode("ascii")
        mismatch.write_text(json.dumps(mismatch_data), encoding="utf-8")
        duplicate = work / "duplicate_key.json"
        duplicate.write_text(valid.read_text(encoding="utf-8").replace('"mutation_score": 0.95', '"mutation_score": 0.95, "mutation_score": 0.96', 1), encoding="utf-8")

        cases = (
            (valid, 0, "TRUST ACCEPTED"),
            (duplicate, 1, "TRUST REJECTED: duplicate keys in manifest"),
            (mismatch, 1, "TRUST REJECTED: source_hash mismatch"),
            (low, 1, "mutation_score"),
            (unknown, 1, "UNKNOWN obligation"),
            (tampered, 1, "TRUST REJECTED: invalid signature"),
        )
        for manifest, expected, expected_text in cases:
            command = [
                sys.executable, "-m", "src.cli.main", "pkg", "verify",
                str(manifest), "--public-key", str(key_path), "--source", str(source_path),
            ]
            result = subprocess.run(command, cwd=ROOT, text=True,
                                    capture_output=True, check=False)
            output = result.stdout + result.stderr
            if result.returncode != expected or expected_text not in output:
                raise SystemExit(
                    f"FAIL {manifest.name}: expected exit={expected}, got={result.returncode}\n{output}"
                )
            print(f"PASS CLI/native {manifest.name}: exit={result.returncode}; {output.strip()}")
        build = subprocess.run([
            sys.executable, "-m", "src.cli.main", "build",
            "--dependency-manifest", str(duplicate), "--dependency-source", str(source_path),
            "--package-public-key", str(key_path),
        ], cwd=ROOT, text=True, capture_output=True, check=False)
        build_output = build.stdout + build.stderr
        if build.returncode == 0 or "Build aborted: dependency failed strict trust verification" not in build_output:
            raise SystemExit(f"FAIL build dependency gate: exit={build.returncode}\\n{build_output}")
        print(f"PASS build dependency gate: exit={build.returncode}; Build aborted: dependency failed strict trust verification")
        print("NATIVE PACKAGE VERIFY E2E: 6/6 cases passed (duplicate keys, source hash, trust, signature, build gate)")


if __name__ == "__main__":
    main()
