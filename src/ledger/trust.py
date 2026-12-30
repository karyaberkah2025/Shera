from __future__ import annotations

import hashlib
import json
from pathlib import Path


class TrustArtifactError(ValueError):
    pass


def canonical_json(value: dict) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _artifact_material(artifact: dict) -> dict:
    return {key: value for key, value in artifact.items() if key != "binding"}


def _ledger_material(ledger: dict) -> dict:
    return {
        key: value for key, value in ledger.items()
        if key not in ("binding", "integrity")
    }


def sha256_payload(value: dict) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def source_files_hash(source_files: dict[str, str]) -> str:
    """Hash the canonical, path-bound map of participating .sx source hashes."""
    if not isinstance(source_files, dict) or not source_files:
        raise TrustArtifactError("source_files binding is missing or empty")
    normalized = {}
    for relative_path, digest in source_files.items():
        path = Path(relative_path)
        if not isinstance(relative_path, str) or not relative_path or path.is_absolute() or ".." in path.parts:
            raise TrustArtifactError(f"unsafe source path: {relative_path}")
        if path.suffix != ".sx":
            raise TrustArtifactError(f"non-Shera source in source_files: {relative_path}")
        if not isinstance(digest, str) or len(digest) != 64:
            raise TrustArtifactError(f"invalid source SHA-256 record: {relative_path}")
        try:
            bytes.fromhex(digest)
        except ValueError as exc:
            raise TrustArtifactError(f"invalid source SHA-256 record: {relative_path}") from exc
        normalized[path.as_posix()] = digest.lower()
    return sha256_payload(dict(sorted(normalized.items())))


def seal_pair(artifact: dict, ledger: dict) -> tuple[dict, dict]:
    """Bind canonical artifact and ledger payloads without a circular hash."""
    artifact = dict(artifact)
    ledger = dict(ledger)
    artifact_hash = sha256_payload(_artifact_material(artifact))
    ledger_hash = sha256_payload(_ledger_material(ledger))
    binding = {
        "algorithm": "sha256-canonical-payload-v1",
        "artifact_sha256": artifact_hash,
        "ledger_sha256": ledger_hash,
    }
    artifact["binding"] = dict(binding)
    ledger["binding"] = dict(binding)
    return artifact, ledger


def verify_pair(artifact: dict, ledger: dict) -> list[str]:
    failures = []
    ab = artifact.get("binding")
    lb = ledger.get("binding")
    if not isinstance(ab, dict) or not isinstance(lb, dict):
        return ["artifact/ledger binding metadata is missing"]
    if ab != lb:
        failures.append("artifact and ledger binding metadata disagree")
    if ab.get("algorithm") != "sha256-canonical-payload-v1":
        failures.append("unsupported artifact/ledger binding algorithm")
    artifact_semantics = artifact.get("dsa_semantics")
    ledger_chain = ledger.get("audit_chain")
    ledger_semantics = ledger_chain.get("dsa_semantics") if isinstance(ledger_chain, dict) else None
    if not isinstance(artifact_semantics, str) or artifact_semantics != ledger_semantics:
        failures.append("artifact and ledger DSA semantics versions disagree")
    expected_artifact = sha256_payload(_artifact_material(artifact))
    expected_ledger = sha256_payload(_ledger_material(ledger))
    if ab.get("artifact_sha256") != expected_artifact:
        failures.append("artifact_sha256 mismatch")
    if ab.get("ledger_sha256") != expected_ledger:
        failures.append("ledger_sha256 mismatch")
    artifact_hash = artifact.get("binding", {}).get("artifact_sha256")
    chain = ledger.get("audit_chain")
    if not isinstance(chain, dict):
        failures.append("ledger audit_chain is missing")
    else:
        if chain.get("artifact_hash") != artifact_hash:
            failures.append("ledger artifact_hash does not match artifact binding")
        if chain.get("compiler_version") != artifact.get("compiler_version"):
            failures.append("artifact and ledger compiler_version disagree")
        if chain.get("source_files_hash") != artifact.get("source_files_hash"):
            failures.append("artifact and ledger source_files_hash disagree")
    integrity = ledger.get("integrity")
    if not isinstance(integrity, dict) or integrity.get("algorithm") != "sha3-256":
        failures.append("ledger integrity metadata is missing or unsupported")
    else:
        material = {k: v for k, v in ledger.items() if k != "integrity"}
        if integrity.get("digest") != hashlib.sha3_256(canonical_json(material)).hexdigest():
            failures.append("ledger integrity checksum mismatch")
    return failures


def load_policy(path: str | Path) -> dict:
    try:
        policy = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TrustArtifactError(f"cannot load policy {path}: {exc}") from exc
    if not isinstance(policy, dict) or policy.get("schema_version") != 1:
        raise TrustArtifactError("unsupported or malformed policy schema")
    threshold = policy.get("mutation_threshold")
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 <= threshold <= 1:
        raise TrustArtifactError("policy mutation_threshold must be between 0 and 1")
    if not isinstance(policy.get("critical_realms"), list) or not all(
        isinstance(item, str) and item for item in policy["critical_realms"]
    ):
        raise TrustArtifactError("policy critical_realms must be an array of realm names")
    if "require_bring_mutation_gate" in policy and not isinstance(policy["require_bring_mutation_gate"], bool):
        raise TrustArtifactError("policy require_bring_mutation_gate must be boolean")
    assumptions = policy.get("assume", [])
    if not isinstance(assumptions, list):
        raise TrustArtifactError("policy assume must be an array of explicit module/act assumptions")
    seen_assumptions = set()
    for item in assumptions:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("realm"), str) or not item["realm"]
            or not isinstance(item.get("act"), str) or not item["act"]
            or not isinstance(item.get("reason"), str) or not item["reason"].strip()
        ):
            raise TrustArtifactError("each policy assume entry requires non-empty realm, act, and reason")
        key = (item["realm"], item["act"])
        if key in seen_assumptions:
            raise TrustArtifactError(f"duplicate policy assume entry for {key[0]}.{key[1]}")
        seen_assumptions.add(key)
    for flag in ("reject_unknown", "reject_assumed_in_critical", "require_foreign_boundary_guards"):
        if not isinstance(policy.get(flag), bool):
            raise TrustArtifactError(f"policy {flag} must be boolean")
    return policy


def _realm_is_critical(realm: str, critical_realms: list[str]) -> bool:
    return any(realm == item or realm.startswith(item + ".") for item in critical_realms)


def evaluate_policy(artifact: dict, ledger: dict, policy: dict) -> list[str]:
    failures = []
    threshold = float(policy["mutation_threshold"])
    critical = policy["critical_realms"]
    chain = ledger.get("audit_chain")
    if not isinstance(chain, dict):
        return ["ledger audit_chain is missing"]
    acts = chain.get("acts")
    obligations = chain.get("obligations")
    entries = ledger.get("entries")
    if not isinstance(acts, list) or not isinstance(obligations, list) or not isinstance(entries, list):
        return ["ledger audit_chain or entries has an invalid shape"]

    for item in acts:
        if not isinstance(item, dict):
            failures.append("malformed act audit record")
            continue
        realm = item.get("realm", "")
        score = item.get("mutation_score")
        if _realm_is_critical(realm, critical):
            if isinstance(score, bool) or not isinstance(score, (int, float)):
                failures.append(f"critical realm {realm} has no reproducible mutation score")
            elif score < threshold:
                failures.append(
                    f"weak specification in critical realm {realm}.{item.get('act')}: "
                    f"mutation_score {score:.4f} < {threshold:.4f}"
                )

    if policy.get("require_bring_mutation_gate", False):
        module_ledgers = artifact.get("module_ledgers")
        if not isinstance(module_ledgers, list):
            failures.append("UNKNOWN: artifact module_ledgers metadata is missing")
            module_ledgers = []
        for wrapper in module_ledgers:
            if not isinstance(wrapper, dict) or not isinstance(wrapper.get("ledger"), dict):
                failures.append("malformed imported module trust ledger record")
                continue
            module_ledger = wrapper["ledger"]
            module = module_ledger.get("module")
            module_name = module.get("realm", "<unknown>") if isinstance(module, dict) else "<unknown>"
            chain = " | ".join(wrapper.get("import_chains", [])) if isinstance(wrapper.get("import_chains"), list) else ""
            suffix = f" (import chain: {chain})" if chain else ""
            integrity = module_ledger.get("integrity")
            if not isinstance(integrity, dict) or integrity.get("algorithm") != "sha3-256":
                failures.append(f"UNKNOWN: module {module_name} ledger integrity metadata missing{suffix}")
            else:
                material = {key: value for key, value in module_ledger.items() if key != "integrity"}
                expected_integrity = hashlib.sha3_256(canonical_json(material)).hexdigest()
                if integrity.get("digest") != expected_integrity:
                    failures.append(f"module {module_name} ledger integrity checksum mismatch{suffix}")
            if not isinstance(module, dict):
                failures.append(f"UNKNOWN: module {module_name} evidence is missing{suffix}")
                continue
            if module_ledger.get("build", {}).get("binary_label") == "verified":
                failures.append(f"invalid development module label for {module_name}{suffix}")
            if module_ledger.get("build", {}).get("profile") != "development":
                failures.append(f"invalid module ledger build profile for {module_name}{suffix}")
            module_hash = sha256_payload(module)
            if module_ledger.get("module_artifact_sha256") != module_hash:
                failures.append(f"module {module_name} artifact hash mismatch{suffix}")
            required_binding_fields = (
                "source_sha256", "spec_sha256", "essence_sha256",
                "mutation_engine_version", "mutation_corpus_sha256",
            )
            if any(not isinstance(module.get(field), str) or not module.get(field) for field in required_binding_fields):
                failures.append(f"UNKNOWN: module {module_name} is missing source/spec/essence/engine/corpus binding{suffix}")
            mutation = module.get("mutation")
            if not isinstance(mutation, dict):
                failures.append(f"UNKNOWN: module {module_name} mutation evidence is missing{suffix}")
                continue
            score = mutation.get("score")
            unknown = mutation.get("unknown")
            total = mutation.get("total_mutants")
            if isinstance(score, bool) or not isinstance(score, (int, float)) or total == 0:
                failures.append(f"UNKNOWN: module {module_name} has no measurable mutation score{suffix}")
            elif isinstance(unknown, bool) or not isinstance(unknown, int) or unknown != 0:
                failures.append(f"UNKNOWN: module {module_name} has unresolved mutation results{suffix}")
            elif score < threshold:
                failures.append(
                    f"weak imported module specification {module_name}: "
                    f"mutation_score {score:.4f} < {threshold:.4f}{suffix}"
                )

    if policy["reject_unknown"]:
        for obligation in obligations:
            if isinstance(obligation, dict) and obligation.get("verdict") == "UNKNOWN":
                failures.append(
                    f"UNKNOWN obligation: {obligation.get('realm')}.{obligation.get('act')} "
                    f"({obligation.get('expression')})"
                )

    for entry in entries:
        if not isinstance(entry, dict):
            failures.append("malformed trust ledger entry")
            continue
        kind = entry.get("kind")
        realm = entry.get("realm", "")
        if (
            policy["reject_assumed_in_critical"]
            and kind == "assumed"
            and _realm_is_critical(realm, critical)
        ):
            failures.append(f"assumed is forbidden in critical realm {realm}")
        if (
            policy["require_foreign_boundary_guards"]
            and kind == "foreign"
            and entry.get("boundary_guards") is not True
        ):
            failures.append(
                f"foreign boundary guards are not attested for {realm}.{entry.get('act')}"
            )
    return failures


def verify_trusted_execution(
    artifact_path: str | Path,
    ledger_path: str | Path,
    source_path: str | Path,
    policy_path: str | Path,
    project_root: str | Path | None = None,
) -> dict:
    try:
        artifact = json.loads(Path(artifact_path).read_text(encoding="utf-8"))
        ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TrustArtifactError(f"trusted artifact or ledger cannot be read: {exc}") from exc
    if not isinstance(artifact, dict) or not isinstance(ledger, dict):
        raise TrustArtifactError("trusted artifact and ledger roots must be objects")
    failures = verify_pair(artifact, ledger)
    if failures:
        raise TrustArtifactError("; ".join(failures))
    policy = load_policy(policy_path)
    failures = evaluate_policy(artifact, ledger, policy)
    if failures:
        raise TrustArtifactError("; ".join(failures))

    root = Path(project_root or Path.cwd()).resolve()
    source = Path(source_path)
    source = (root / source).resolve() if not source.is_absolute() else source.resolve()
    source_records = artifact.get("source_files")
    if not isinstance(source_records, dict) or not source_records:
        raise TrustArtifactError("artifact source_files binding is missing or empty")
    normalized_records = {}
    actual_records = {}
    for relative_path, expected_hash in source_records.items():
        relative_path_obj = Path(relative_path)
        if relative_path_obj.is_absolute() or ".." in relative_path_obj.parts:
            raise TrustArtifactError(f"unsafe source path in artifact: {relative_path}")
        if relative_path_obj.suffix != ".sx":
            raise TrustArtifactError(f"non-Shera source in artifact: {relative_path}")
        candidate = (root / relative_path_obj).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise TrustArtifactError(f"source path escapes project root: {relative_path}") from exc
        if not isinstance(expected_hash, str) or len(expected_hash) != 64:
            raise TrustArtifactError(f"invalid source SHA-256 record: {relative_path}")
        try:
            source_bytes = candidate.read_bytes()
        except OSError as exc:
            raise TrustArtifactError(f"trusted source cannot be read: {relative_path}") from exc
        actual_hash = hashlib.sha256(source_bytes).hexdigest()
        if actual_hash != expected_hash:
            raise TrustArtifactError(f"source SHA-256 mismatch: {relative_path}")
        normalized_path = relative_path_obj.as_posix()
        normalized_records[normalized_path] = expected_hash
        actual_records[normalized_path] = actual_hash
    expected_aggregate = ledger.get("audit_chain", {}).get("source_files_hash")
    actual_aggregate = source_files_hash(actual_records)
    if not isinstance(expected_aggregate, str) or actual_aggregate != expected_aggregate:
        raise TrustArtifactError("source_files_hash mismatch")
    if artifact.get("source_files_hash") != actual_aggregate:
        raise TrustArtifactError("artifact source_files_hash mismatch")
    try:
        relative = str(source.relative_to(root))
    except ValueError as exc:
        raise TrustArtifactError("source is outside the trusted project root") from exc
    if relative not in normalized_records:
        raise TrustArtifactError(f"source is not part of this trusted build: {relative}")
    return {
        "status": "TRUSTED",
        "policy": policy.get("name", "strict"),
        "artifact_sha256": artifact["binding"]["artifact_sha256"],
        "ledger_sha256": ledger["binding"]["ledger_sha256"],
    }
