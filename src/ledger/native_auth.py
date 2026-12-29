from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any


class NativeAuthenticationError(ValueError):
    """A native artifact, manifest, or trust anchor failed authentication."""


def canonical_native_json(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _load_private_key(path: str | Path):
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = serialization.load_pem_private_key(Path(path).read_bytes(), password=None)
    except Exception as exc:
        raise NativeAuthenticationError(f"cannot load Ed25519 signing key: {exc}") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise NativeAuthenticationError("signing key must be an Ed25519 private key")
    return key


def _load_public_key(path: str | Path):
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        key = serialization.load_pem_public_key(Path(path).read_bytes())
    except Exception as exc:
        raise NativeAuthenticationError(f"cannot load Ed25519 trust key: {exc}") from exc
    if not isinstance(key, Ed25519PublicKey):
        raise NativeAuthenticationError("trust anchor must be an Ed25519 public key")
    return key


def _raw_public_key(key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def sign_native_manifest(manifest: dict[str, Any], private_key_path: str | Path) -> dict[str, Any]:
    """Sign every manifest field except the signature envelope with Ed25519."""
    key = _load_private_key(private_key_path)
    payload = {name: value for name, value in manifest.items() if name != "signature"}
    signature = key.sign(canonical_native_json(payload))
    public_bytes = _raw_public_key(key.public_key())
    payload["signature"] = {
        "algorithm": "Ed25519",
        "key_id": hashlib.sha256(public_bytes).hexdigest(),
        "value": base64.b64encode(signature).decode("ascii"),
    }
    return payload


def verify_native_manifest(
    manifest: dict[str, Any],
    public_key_path: str | Path,
    binary_name: str,
    actual_artifact_sha256: str,
) -> dict[str, Any]:
    """Verify manifest signature and the digest for the already-open binary fd."""
    if not isinstance(manifest, dict):
        raise NativeAuthenticationError("native manifest root must be an object")
    envelope = manifest.get("signature")
    if not isinstance(envelope, dict) or envelope.get("algorithm") != "Ed25519":
        raise NativeAuthenticationError("native manifest has no supported Ed25519 signature")
    key = _load_public_key(public_key_path)
    expected_key_id = hashlib.sha256(_raw_public_key(key)).hexdigest()
    if envelope.get("key_id") != expected_key_id:
        raise NativeAuthenticationError("native manifest was signed by an untrusted key")

    try:
        signature = base64.b64decode(envelope["value"], validate=True)
        payload = {name: value for name, value in manifest.items() if name != "signature"}
        key.verify(signature, canonical_native_json(payload))
    except NativeAuthenticationError:
        raise
    except Exception as exc:
        raise NativeAuthenticationError("native manifest Ed25519 signature is invalid") from exc

    required = (
        "artifact_sha256",
        "artifacts",
        "source_files_hash",
        "dsa_semantics",
        "lowering_semantics",
        "toolchain",
        "flags",
        "link_sources",
        "acts",
    )
    missing = [name for name in required if name not in payload]
    if missing:
        raise NativeAuthenticationError("native manifest is incomplete: " + ", ".join(missing))

    artifacts = payload.get("artifacts")
    if not isinstance(artifacts, list):
        raise NativeAuthenticationError("native manifest artifacts must be a list")
    entry = next(
        (item for item in artifacts
         if isinstance(item, dict) and item.get("binary") == binary_name),
        None,
    )
    if entry is None:
        raise NativeAuthenticationError(f"binary {binary_name!r} is not covered by this manifest")
    recorded = entry.get("artifact_sha256")
    digest_map = payload.get("artifact_sha256")
    if not isinstance(digest_map, dict) or digest_map.get(binary_name) != recorded:
        raise NativeAuthenticationError("native artifact digest records disagree")
    if recorded != actual_artifact_sha256:
        raise NativeAuthenticationError("native binary SHA-256 mismatch")
    return payload
