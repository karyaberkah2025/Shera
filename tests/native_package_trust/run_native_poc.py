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
        key_path.write_bytes(public.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ))

        def signed_fixture(name, output_name, mutate=None):
            payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
            payload.pop("signature", None)
            if mutate:
                mutate(payload)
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

        cases = (
            (valid, 0, "TRUST ACCEPTED"),
            (low, 1, "mutation_score"),
            (unknown, 1, "UNKNOWN obligation"),
            (tampered, 1, "TRUST REJECTED: invalid signature"),
        )
        for manifest, expected, expected_text in cases:
            command = [
                sys.executable, "-m", "src.cli.main", "pkg", "verify",
                str(manifest), "--public-key", str(key_path),
            ]
            result = subprocess.run(command, cwd=ROOT, text=True,
                                    capture_output=True, check=False)
            output = result.stdout + result.stderr
            if result.returncode != expected or expected_text not in output:
                raise SystemExit(
                    f"FAIL {manifest.name}: expected exit={expected}, got={result.returncode}\n{output}"
                )
            print(f"PASS CLI/native {manifest.name}: exit={result.returncode}; {output.strip()}")
        print("NATIVE PACKAGE VERIFY E2E: 4/4 cases passed (including tampered signature)")


if __name__ == "__main__":
    main()
