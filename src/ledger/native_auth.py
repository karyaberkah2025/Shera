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


def _sha256_canonical(value: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_native_json(value)).hexdigest()


def _module_realm(module_record: dict[str, Any]) -> str:
    try:
        return module_record["ledger"]["module"]["realm"]
    except (KeyError, TypeError) as exc:
        raise NativeAuthenticationError("native manifest contains a malformed module ledger") from exc


def _act_obligation_digest(obligations, obligation_queries=None):
    if obligation_queries is None:
        # Preserve schema-v2 P3/P3.1 leaves when the additive field is absent.
        return _sha256_canonical({"obligations": obligations})
    return _sha256_canonical({
        "obligations": obligations,
        "obligation_queries": obligation_queries,
    })


def _validate_obligation_queries(obligation_queries):
    if not isinstance(obligation_queries, list):
        raise NativeAuthenticationError("native manifest obligation_queries must be a list")
    seen = set()
    for query in obligation_queries:
        if not isinstance(query, dict):
            raise NativeAuthenticationError("native obligation query must be an object")
        if set(query) != {"id", "realm", "act", "smt2", "solver_settings"}:
            raise NativeAuthenticationError("native obligation query has an invalid shape")
        if any(not isinstance(query.get(name), str) or not query[name]
               for name in ("id", "realm", "act", "smt2")):
            raise NativeAuthenticationError("native obligation query identity or SMT-LIB2 is malformed")
        if not isinstance(query.get("solver_settings"), dict):
            raise NativeAuthenticationError("native obligation query solver_settings must be an object")
        identity = (query["id"], query["realm"], query["act"])
        if identity in seen:
            raise NativeAuthenticationError("duplicate native obligation query identity")
        seen.add(identity)


def build_proof_leaves(
    audit_chain: dict[str, Any],
    module_ledgers: list[dict[str, Any]],
    acts: list[dict[str, Any]],
    obligation_queries: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Build deterministic act and transitive-module proof leaves."""
    if not isinstance(audit_chain, dict):
        raise NativeAuthenticationError("native manifest audit_chain must be an object")
    audit_acts = audit_chain.get("acts")
    obligations = audit_chain.get("obligations")
    if not isinstance(audit_acts, list) or not isinstance(obligations, list):
        raise NativeAuthenticationError("native manifest audit_chain is missing acts or obligations")
    if not isinstance(module_ledgers, list) or not isinstance(acts, list):
        raise NativeAuthenticationError("native manifest proof inputs must be lists")
    if obligation_queries is not None:
        _validate_obligation_queries(obligation_queries)

    native_by_key = {}
    for native_act in acts:
        if not isinstance(native_act, dict):
            raise NativeAuthenticationError("native manifest act record must be an object")
        realm, act = native_act.get("realm"), native_act.get("act")
        if not isinstance(realm, str) or not realm or not isinstance(act, str) or not act:
            raise NativeAuthenticationError("native manifest act is missing its realm/act identity")
        key = f"{realm}.{act}"
        if key in native_by_key:
            raise NativeAuthenticationError(f"duplicate native act identity: {key}")
        native_by_key[key] = native_act

    leaves = []
    seen_acts = set()
    for audit_act in audit_acts:
        if not isinstance(audit_act, dict):
            raise NativeAuthenticationError("native audit act record must be an object")
        realm, act = audit_act.get("realm"), audit_act.get("act")
        if not isinstance(realm, str) or not realm or not isinstance(act, str) or not act:
            raise NativeAuthenticationError("native audit act is missing its realm/act identity")
        key = f"{realm}.{act}"
        native_act = native_by_key.get(key)
        if native_act is None:
            raise NativeAuthenticationError(f"audit act is not bound to a native act: {key}")
        if native_act.get("verdict") != audit_act.get("verdict"):
            raise NativeAuthenticationError(f"native/audit DSA verdict mismatch for {key}")
        seen_acts.add(key)
        act_obligations = [
            item for item in obligations
            if isinstance(item, dict) and item.get("realm") == realm and item.get("act") == act
        ]
        act_queries = None if obligation_queries is None else [
            item for item in obligation_queries
            if item.get("realm") == realm and item.get("act") == act
        ]
        obligation_digest = _act_obligation_digest(act_obligations, act_queries)
        leaf = {
            "realm": realm,
            "act": act,
            "verdict": audit_act.get("verdict", "UNKNOWN"),
            "obligation_digest": obligation_digest,
            "mutation_score": audit_act.get("mutation_score"),
            "mutation_unknown": audit_act.get("mutation_unknown"),
            "source_files_hash": audit_chain.get("source_files_hash"),
            "dsa_semantics": audit_chain.get("dsa_semantics"),
            "lowering_semantics": native_act.get("lowering_semantics"),
        }
        if leaf["verdict"] not in ("PROVEN", "UNKNOWN", "BREACH", "NOT_RUN"):
            raise NativeAuthenticationError(f"invalid DSA verdict in proof leaf {key}")
        if not isinstance(leaf["source_files_hash"], str) or not leaf["source_files_hash"]:
            raise NativeAuthenticationError("audit_chain source_files_hash is missing")
        if not isinstance(leaf["dsa_semantics"], str) or not leaf["dsa_semantics"]:
            raise NativeAuthenticationError("audit_chain dsa_semantics is missing")
        if not isinstance(leaf["lowering_semantics"], str) or not leaf["lowering_semantics"]:
            raise NativeAuthenticationError(f"native lowering semantics are missing for {key}")
        leaves.append({"key": key, "hash": _sha256_canonical(leaf)})

    if seen_acts != set(native_by_key):
        missing = sorted(set(native_by_key) - seen_acts)
        raise NativeAuthenticationError("native acts are not covered by audit_chain: " + ", ".join(missing))

    module_keys = set()
    for module_record in module_ledgers:
        if not isinstance(module_record, dict):
            raise NativeAuthenticationError("native module ledger record must be an object")
        realm = _module_realm(module_record)
        key = f"module:{realm}"
        if key in module_keys:
            raise NativeAuthenticationError(f"duplicate module ledger identity: {key}")
        module_keys.add(key)
        leaves.append({"key": key, "hash": _sha256_canonical(module_record["ledger"])})

    leaves.sort(key=lambda item: item["key"])
    if len({item["key"] for item in leaves}) != len(leaves):
        raise NativeAuthenticationError("native proof leaf keys must be unique")
    return leaves


def merkle_root(proof_leaves: list[dict[str, str]]) -> str:
    """SHA-256 Merkle root; duplicate the final node at every odd-width level."""
    if not isinstance(proof_leaves, list):
        raise NativeAuthenticationError("proof_leaves must be a list")
    if not proof_leaves:
        return hashlib.sha256(b"").hexdigest()
    level = []
    previous = None
    for leaf in proof_leaves:
        if not isinstance(leaf, dict) or set(leaf) != {"key", "hash"}:
            raise NativeAuthenticationError("each proof leaf must contain exactly key and hash")
        key, digest = leaf["key"], leaf["hash"]
        if not isinstance(key, str) or not key or not isinstance(digest, str):
            raise NativeAuthenticationError("proof leaf key/hash must be strings")
        try:
            raw = bytes.fromhex(digest)
        except ValueError as exc:
            raise NativeAuthenticationError("proof leaf hash is not hexadecimal SHA-256") from exc
        if len(raw) != 32:
            raise NativeAuthenticationError("proof leaf hash must be 32-byte SHA-256")
        if previous is not None and key <= previous:
            raise NativeAuthenticationError("proof leaves are not strictly ordered by canonical key")
        previous = key
        level.append(raw)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [
            hashlib.sha256(level[index] + level[index + 1]).digest()
            for index in range(0, len(level), 2)
        ]
    return level[0].hex()


def proof_manifest_fields(
    audit_chain: dict[str, Any],
    module_ledgers: list[dict[str, Any]],
    acts: list[dict[str, Any]],
    obligation_queries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    leaves = build_proof_leaves(audit_chain, module_ledgers, acts, obligation_queries)
    return {"proof_leaves": leaves, "proof_root": merkle_root(leaves)}


def verify_proof_manifest(payload: dict[str, Any]) -> None:
    if payload.get("schema_version") != 2:
        raise NativeAuthenticationError("unsupported native manifest schema; proof-carrying schema_version 2 is required")
    required = ("proof_root", "proof_leaves", "audit_chain", "module_ledgers")
    missing = [name for name in required if name not in payload]
    if missing:
        raise NativeAuthenticationError("native manifest is missing proof-carrying fields: " + ", ".join(missing))
    audit_chain = payload["audit_chain"]
    if audit_chain.get("source_files_hash") != payload.get("shera_source_files_hash"):
        raise NativeAuthenticationError("audit_chain source hash does not match native Shera source hash")
    if audit_chain.get("dsa_semantics") != payload.get("dsa_semantics"):
        raise NativeAuthenticationError("audit_chain DSA semantics do not match native manifest")
    expected_module_summary = []
    for item in payload["module_ledgers"]:
        realm = _module_realm(item)
        expected_module_summary.append({
            "realm": realm,
            "module_artifact_sha256": item["ledger"]["module_artifact_sha256"],
            "import_chains": item["import_chains"],
        })
    if audit_chain.get("module_ledgers") != expected_module_summary:
        raise NativeAuthenticationError("audit_chain transitive module summary does not match embedded module ledgers")
    obligation_queries = payload.get("obligation_queries")
    if "obligation_queries" in payload:
        _validate_obligation_queries(obligation_queries)
        obligation_ids = {
            (item.get("id"), item.get("realm"), item.get("act"))
            for item in audit_chain["obligations"]
            if isinstance(item, dict)
        }
        if any(
            (item["id"], item["realm"], item["act"]) not in obligation_ids
            for item in obligation_queries
        ):
            raise NativeAuthenticationError("native obligation query is not bound to an audit-chain obligation")
    expected_leaves = build_proof_leaves(
        audit_chain, payload["module_ledgers"], payload["acts"], obligation_queries
    )
    if payload["proof_leaves"] != expected_leaves:
        raise NativeAuthenticationError("native proof leaf set does not match embedded audit evidence")
    expected_root = merkle_root(expected_leaves)
    if payload["proof_root"] != expected_root:
        raise NativeAuthenticationError("native proof Merkle root mismatch")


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



def _is_lower_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def build_proof_root_statement(
    payload: dict[str, Any], private_key_path: str | Path
) -> dict[str, Any]:
    """Create a separately signed statement binding the Merkle root to build identity."""
    key = _load_private_key(private_key_path)
    statement = {
        "schema_version": payload.get("schema_version"),
        "proof_root": payload.get("proof_root"),
        "source_files_hash": payload.get("source_files_hash"),
        "dsa_semantics": payload.get("dsa_semantics"),
        "lowering_semantics": payload.get("lowering_semantics"),
    }
    if (
        statement["schema_version"] != 2
        or not _is_lower_sha256(statement["proof_root"])
        or not _is_lower_sha256(statement["source_files_hash"])
        or not isinstance(statement["dsa_semantics"], str)
        or not statement["dsa_semantics"]
        or not isinstance(statement["lowering_semantics"], str)
        or not statement["lowering_semantics"]
    ):
        raise NativeAuthenticationError("cannot sign malformed proof-root statement")
    signature = key.sign(canonical_native_json(statement))
    return {
        "statement": statement,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": hashlib.sha256(_raw_public_key(key.public_key())).hexdigest(),
            "value": base64.b64encode(signature).decode("ascii"),
        },
    }


def _verify_statement_envelope(
    statement: Any, signature_envelope: Any, public_key_path: str | Path
):
    if not isinstance(statement, dict) or set(statement) != {
        "schema_version", "proof_root", "source_files_hash",
        "dsa_semantics", "lowering_semantics",
    }:
        raise NativeAuthenticationError("proof-root statement is malformed")
    if (
        type(statement["schema_version"]) is not int
        or statement["schema_version"] != 2
        or not _is_lower_sha256(statement["proof_root"])
        or not _is_lower_sha256(statement["source_files_hash"])
        or not isinstance(statement["dsa_semantics"], str)
        or not statement["dsa_semantics"]
        or not isinstance(statement["lowering_semantics"], str)
        or not statement["lowering_semantics"]
    ):
        raise NativeAuthenticationError("proof-root statement fields are malformed")
    if not isinstance(signature_envelope, dict) or set(signature_envelope) != {
        "algorithm", "key_id", "value"
    }:
        raise NativeAuthenticationError("proof-root statement signature is malformed")
    key = _load_public_key(public_key_path)
    expected_key_id = hashlib.sha256(_raw_public_key(key)).hexdigest()
    if (
        signature_envelope.get("algorithm") != "Ed25519"
        or signature_envelope.get("key_id") != expected_key_id
        or not isinstance(signature_envelope.get("value"), str)
    ):
        raise NativeAuthenticationError("proof-root statement uses an untrusted signing key")
    try:
        raw_signature = base64.b64decode(signature_envelope["value"], validate=True)
        key.verify(raw_signature, canonical_native_json(statement))
    except Exception as exc:
        raise NativeAuthenticationError("proof-root statement signature is invalid") from exc
    return statement


def verify_proof_root_statement(payload: dict[str, Any], public_key_path: str | Path) -> None:
    envelope = payload.get("proof_root_statement")
    if not isinstance(envelope, dict) or set(envelope) != {"statement", "signature"}:
        raise NativeAuthenticationError("proof_root_statement is malformed")
    statement = _verify_statement_envelope(
        envelope["statement"], envelope["signature"], public_key_path
    )
    expected = {
        "schema_version": payload.get("schema_version"),
        "proof_root": payload.get("proof_root"),
        "source_files_hash": payload.get("source_files_hash"),
        "dsa_semantics": payload.get("dsa_semantics"),
        "lowering_semantics": payload.get("lowering_semantics"),
    }
    if statement != expected:
        raise NativeAuthenticationError("proof-root statement does not match native manifest identity")


def _proof_path(proof_leaves: list[dict[str, str]], target_index: int) -> list[dict[str, str]]:
    level = [bytes.fromhex(item["hash"]) for item in proof_leaves]
    index = target_index
    path = []
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        sibling_index = index - 1 if index % 2 else index + 1
        sibling_side = "left" if index % 2 else "right"
        path.append({"sibling": level[sibling_index].hex(), "side": sibling_side})
        level = [
            hashlib.sha256(level[offset] + level[offset + 1]).digest()
            for offset in range(0, len(level), 2)
        ]
        index //= 2
    return path



def _proof_leaf_payload_for_key(payload: dict[str, Any], key: str) -> dict[str, Any]:
    if key.startswith("module:"):
        realm = key[len("module:"):]
        if not realm:
            raise NativeAuthenticationError("module proof key has an empty realm")
        matches = [
            item for item in payload.get("module_ledgers", [])
            if isinstance(item, dict) and _module_realm(item) == realm
        ]
        if len(matches) != 1:
            raise NativeAuthenticationError(f"module proof key is missing or duplicated: {key}")
        return matches[0]["ledger"]
    if "." not in key:
        raise NativeAuthenticationError(f"act proof key is not canonical realm.act: {key}")
    realm, act = key.rsplit(".", 1)
    if not realm or not act:
        raise NativeAuthenticationError(f"act proof key is malformed: {key}")
    audit_chain = payload.get("audit_chain")
    native_acts = payload.get("acts")
    if not isinstance(audit_chain, dict) or not isinstance(native_acts, list):
        raise NativeAuthenticationError("manifest lacks act evidence for inclusion certificate")
    audit_acts = audit_chain.get("acts")
    if not isinstance(audit_acts, list):
        raise NativeAuthenticationError("audit-chain acts are malformed")
    audit_matches = [
        item for item in audit_acts
        if isinstance(item, dict) and item.get("realm") == realm and item.get("act") == act
    ]
    native_matches = [
        item for item in native_acts
        if isinstance(item, dict) and item.get("realm") == realm and item.get("act") == act
    ]
    if len(audit_matches) != 1 or len(native_matches) != 1:
        raise NativeAuthenticationError(f"act proof key is missing or duplicated: {key}")
    audit_act, native_act = audit_matches[0], native_matches[0]
    if audit_act.get("verdict") != native_act.get("verdict"):
        raise NativeAuthenticationError(f"native/audit DSA verdict mismatch for {key}")
    obligations = audit_chain.get("obligations")
    if not isinstance(obligations, list):
        raise NativeAuthenticationError("audit-chain obligations are malformed")
    matching_obligations = [
        item for item in obligations
        if isinstance(item, dict) and item.get("realm") == realm and item.get("act") == act
    ]
    return {
        "realm": realm,
        "act": act,
        "verdict": audit_act.get("verdict", "UNKNOWN"),
        "obligation_digest": _act_obligation_digest(
            matching_obligations,
            None if "obligation_queries" not in payload else [
                item for item in payload["obligation_queries"]
                if item.get("realm") == realm and item.get("act") == act
            ],
        ),
        "mutation_score": audit_act.get("mutation_score"),
        "mutation_unknown": audit_act.get("mutation_unknown"),
        "source_files_hash": audit_chain.get("source_files_hash"),
        "dsa_semantics": audit_chain.get("dsa_semantics"),
        "lowering_semantics": native_act.get("lowering_semantics"),
    }

def build_inclusion_certificate(
    payload: dict[str, Any], key: str
) -> dict[str, Any]:
    statement_envelope = payload.get("proof_root_statement")
    if not isinstance(statement_envelope, dict):
        raise NativeAuthenticationError("manifest has no signed proof-root statement")
    leaves = payload.get("proof_leaves")
    if not isinstance(leaves, list) or not leaves:
        raise NativeAuthenticationError("empty proof tree has no inclusion certificates")
    matches = [index for index, item in enumerate(leaves) if isinstance(item, dict) and item.get("key") == key]
    if len(matches) != 1:
        raise NativeAuthenticationError(f"proof key is missing or duplicated: {key}")
    index = matches[0]
    leaf = leaves[index]
    if set(leaf) != {"key", "hash"} or not _is_lower_sha256(leaf["hash"]):
        raise NativeAuthenticationError("manifest proof leaf is malformed")
    leaf_payload = _proof_leaf_payload_for_key(payload, key)
    if _sha256_canonical(leaf_payload) != leaf["hash"]:
        raise NativeAuthenticationError("manifest leaf payload does not match its committed hash")
    return {
        "certificate_version": 1,
        "key": key,
        "leaf_hash": leaf["hash"],
        "leaf_payload": leaf_payload,
        "path": _proof_path(leaves, index),
        "statement": statement_envelope["statement"],
        "statement_signature": statement_envelope["signature"],
    }


def verify_inclusion_certificate(
    certificate: Any, public_key_path: str | Path
) -> dict[str, Any]:
    required = {
        "certificate_version", "key", "leaf_hash", "leaf_payload", "path",
        "statement", "statement_signature",
    }
    if not isinstance(certificate, dict) or set(certificate) != required:
        raise NativeAuthenticationError("inclusion certificate has an invalid shape")
    if type(certificate["certificate_version"]) is not int or certificate["certificate_version"] != 1:
        raise NativeAuthenticationError("unsupported inclusion certificate version")
    if not isinstance(certificate["key"], str) or not certificate["key"]:
        raise NativeAuthenticationError("inclusion certificate key is malformed")
    if not _is_lower_sha256(certificate["leaf_hash"]):
        raise NativeAuthenticationError("inclusion certificate leaf_hash must be lowercase SHA-256")
    statement = _verify_statement_envelope(
        certificate["statement"], certificate["statement_signature"], public_key_path
    )
    leaf_payload = certificate["leaf_payload"]
    if not isinstance(leaf_payload, dict):
        raise NativeAuthenticationError("inclusion certificate leaf_payload must be an object")
    if certificate["key"].startswith("module:"):
        module = leaf_payload.get("module")
        if (
            not isinstance(module, dict)
            or not isinstance(module.get("realm"), str)
            or not module["realm"]
            or certificate["key"] != "module:" + module["realm"]
        ):
            raise NativeAuthenticationError("inclusion certificate module key does not match leaf payload")
    else:
        if "." not in certificate["key"]:
            raise NativeAuthenticationError("inclusion certificate act key is not canonical realm.act")
        realm, act = certificate["key"].rsplit(".", 1)
        if not realm or not act or leaf_payload.get("realm") != realm or leaf_payload.get("act") != act:
            raise NativeAuthenticationError("inclusion certificate act key does not match leaf payload")
    try:
        committed_leaf_hash = hashlib.sha256(canonical_native_json(leaf_payload)).hexdigest()
    except (TypeError, ValueError) as exc:
        raise NativeAuthenticationError("inclusion certificate leaf payload is not canonical JSON") from exc
    if committed_leaf_hash != certificate["leaf_hash"]:
        raise NativeAuthenticationError("inclusion certificate leaf payload hash mismatch")
    path = certificate["path"]
    if not isinstance(path, list):
        raise NativeAuthenticationError("inclusion certificate path must be a list")
    current = bytes.fromhex(certificate["leaf_hash"])
    for step in path:
        if not isinstance(step, dict) or set(step) != {"sibling", "side"}:
            raise NativeAuthenticationError("inclusion certificate path step is malformed")
        if not _is_lower_sha256(step["sibling"]):
            raise NativeAuthenticationError("inclusion certificate sibling must be lowercase SHA-256")
        if step["side"] not in ("left", "right"):
            raise NativeAuthenticationError("inclusion certificate path side is invalid")
        sibling = bytes.fromhex(step["sibling"])
        current = (
            hashlib.sha256(sibling + current).digest()
            if step["side"] == "left"
            else hashlib.sha256(current + sibling).digest()
        )
    if current.hex() != statement["proof_root"]:
        raise NativeAuthenticationError("inclusion certificate Merkle path does not reach signed root")
    return {
        "status": "VERIFIED",
        "key": certificate["key"],
        "leaf_hash": certificate["leaf_hash"],
        "proof_root": statement["proof_root"],
        "source_files_hash": statement["source_files_hash"],
    }


def verify_native_manifest(
    manifest: dict[str, Any],
    public_key_path: str | Path,
    binary_name: str,
    actual_artifact_sha256: str,
) -> dict[str, Any]:
    """Verify Ed25519, embedded proof-carrying evidence, and the opened binary digest."""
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
        "artifact_sha256", "artifacts", "source_files_hash", "dsa_semantics",
        "lowering_semantics", "toolchain", "flags", "link_sources", "acts",
        "proof_root", "proof_leaves", "audit_chain", "module_ledgers",
    )
    missing = [name for name in required if name not in payload]
    if missing:
        raise NativeAuthenticationError("native manifest is incomplete: " + ", ".join(missing))
    verify_proof_manifest(payload)
    if "proof_root_statement" in payload:
        verify_proof_root_statement(payload, public_key_path)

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
