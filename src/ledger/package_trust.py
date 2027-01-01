"""Package trust-budget policy checks.

This module deliberately has no third-party dependencies. It validates the
package manifest envelope and evaluates the declared proof/mutation budget.

Security boundary: callers MUST authenticate the Ed25519 signature against an
out-of-band trusted key before calling verify_package_trust(). This function is
the deterministic policy gate, not the cryptographic signature verifier.
"""
from __future__ import annotations

import base64
import binascii
import math
import re
from typing import Any


class TrustBudgetError(ValueError):
    """A package manifest is malformed or exceeds the configured trust budget."""


_VERDICTS = ("PROVEN", "UNKNOWN", "BREACH", "NOT_RUN")
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*$")
_VERSION_RE = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)


def _fail(message: str) -> None:
    raise TrustBudgetError(message)


def _non_negative_integer(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        _fail(f"{field} must be a non-negative integer")
    return value


def _valid_digest(value: Any, field: str) -> None:
    if not isinstance(value, str) or not _DIGEST_RE.fullmatch(value):
        _fail(f"{field} must be 64 lowercase hexadecimal characters")


def _validate_signature_envelope(signature: Any) -> None:
    if not isinstance(signature, dict) or set(signature) != {"algorithm", "key_id", "value"}:
        _fail("signature must contain exactly algorithm, key_id, and value")
    if signature.get("algorithm") != "Ed25519":
        _fail("signature algorithm must be Ed25519")
    _valid_digest(signature.get("key_id"), "signature.key_id")
    encoded = signature.get("value")
    if not isinstance(encoded, str):
        _fail("signature.value must be base64 text")
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise TrustBudgetError("signature.value is not valid base64") from exc
    if len(decoded) != 64 or base64.b64encode(decoded).decode("ascii") != encoded:
        _fail("signature.value must be a canonical base64 Ed25519 signature (64 bytes)")


def _validate_counts(value: Any, field: str) -> dict[str, int]:
    if not isinstance(value, dict) or set(value) != set(_VERDICTS):
        _fail(f"{field} must contain exactly PROVEN, UNKNOWN, BREACH, and NOT_RUN counts")
    return {
        verdict: _non_negative_integer(value[verdict], f"{field}.{verdict}")
        for verdict in _VERDICTS
    }


def _validate_obligations_summary(summary: Any) -> list[tuple[str, dict[str, int]]]:
    if not isinstance(summary, dict) or set(summary) != {"total", "by_verdict", "realms"}:
        _fail("obligations_summary must contain exactly total, by_verdict, and realms")

    total = _non_negative_integer(summary.get("total"), "obligations_summary.total")
    aggregate = _validate_counts(summary.get("by_verdict"), "obligations_summary.by_verdict")
    if sum(aggregate.values()) != total:
        _fail("obligations_summary.total does not equal its verdict counts")

    realms = summary.get("realms")
    if not isinstance(realms, list):
        _fail("obligations_summary.realms must be an array")

    seen: set[str] = set()
    normalized: list[tuple[str, dict[str, int]]] = []
    summed = {verdict: 0 for verdict in _VERDICTS}
    for index, item in enumerate(realms):
        field = f"obligations_summary.realms[{index}]"
        if not isinstance(item, dict) or set(item) != {"realm", "by_verdict"}:
            _fail(f"{field} must contain exactly realm and by_verdict")
        realm = item.get("realm")
        if not isinstance(realm, str) or not realm or realm.strip() != realm:
            _fail(f"{field}.realm must be a non-empty, trimmed string")
        if realm in seen:
            _fail(f"duplicate obligation realm: {realm}")
        seen.add(realm)
        counts = _validate_counts(item.get("by_verdict"), f"{field}.by_verdict")
        for verdict in _VERDICTS:
            summed[verdict] += counts[verdict]
        normalized.append((realm, counts))

    if summed != aggregate:
        _fail("obligations_summary realm counts do not match aggregate verdict counts")
    return normalized


def _is_critical(realm: str, critical_realms: list[str]) -> bool:
    return any(realm == root or realm.startswith(root + ".") for root in critical_realms)


def verify_package_trust(manifest: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    """Validate package metadata and enforce its mutation/obligation trust budget.

    The Ed25519 signature MUST already have been authenticated by the caller.
    No filesystem, network, subprocess, solver, Python-package, or JavaScript
    dependency is used by this policy decision.
    """
    if not isinstance(manifest, dict):
        _fail("package manifest root must be an object")
    required = {
        "schema_version", "name", "version", "source_hash", "mutation_score",
        "mutation_unknown_count", "obligations_summary", "signature",
    }
    if set(manifest) != required:
        missing = sorted(required - set(manifest))
        extra = sorted(set(manifest) - required)
        _fail(f"package manifest fields mismatch; missing={missing}, extra={extra}")
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1:
        _fail("unsupported package manifest schema_version")
    if not isinstance(manifest["name"], str) or not _NAME_RE.fullmatch(manifest["name"]):
        _fail("package name must be a lowercase dotted identifier")
    if not isinstance(manifest["version"], str) or not _VERSION_RE.fullmatch(manifest["version"]):
        _fail("package version must be SemVer")
    _valid_digest(manifest["source_hash"], "source_hash")

    score = manifest["mutation_score"]
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        _fail("mutation_score must be a finite number between 0 and 1")
    if not math.isfinite(float(score)) or not 0 <= score <= 1:
        _fail("mutation_score must be a finite number between 0 and 1")
    mutation_unknown_count = _non_negative_integer(
        manifest["mutation_unknown_count"], "mutation_unknown_count"
    )
    _validate_signature_envelope(manifest["signature"])
    realm_counts = _validate_obligations_summary(manifest["obligations_summary"])

    if not isinstance(policy, dict):
        _fail("trust policy must be an object")
    minimum = policy.get("min_mutation_score")
    if isinstance(minimum, bool) or not isinstance(minimum, (int, float)):
        _fail("policy.min_mutation_score must be a finite number between 0 and 1")
    if not math.isfinite(float(minimum)) or not 0 <= minimum <= 1:
        _fail("policy.min_mutation_score must be a finite number between 0 and 1")
    critical_realms = policy.get("critical_realms")
    if (
        not isinstance(critical_realms, list)
        or not all(isinstance(item, str) and item and item.strip() == item for item in critical_realms)
        or len(set(critical_realms)) != len(critical_realms)
    ):
        _fail("policy.critical_realms must be an array of unique non-empty realm names")
    allow_unknown = policy.get("allow_unknown", False)
    if not isinstance(allow_unknown, bool):
        _fail("policy.allow_unknown must be boolean")
    max_mutation_unknown = policy.get("max_mutation_unknown_count")
    if max_mutation_unknown is not None:
        max_mutation_unknown = _non_negative_integer(
            max_mutation_unknown, "policy.max_mutation_unknown_count"
        )

    if score < minimum:
        _fail(
            f"mutation_score {float(score):.6f} is below policy minimum "
            f"{float(minimum):.6f}"
        )
    if max_mutation_unknown is not None and mutation_unknown_count > max_mutation_unknown:
        _fail(
            f"mutation_unknown_count {mutation_unknown_count} exceeds policy maximum "
            f"{max_mutation_unknown}"
        )

    aggregate = manifest["obligations_summary"]["by_verdict"]
    if aggregate["BREACH"] > 0:
        _fail(f"package contains {aggregate['BREACH']} BREACH obligation(s)")

    critical_unknown: list[str] = []
    critical_not_run: list[str] = []
    for realm, counts in realm_counts:
        if not _is_critical(realm, critical_realms):
            continue
        if counts["UNKNOWN"] > 0:
            critical_unknown.append(realm)
        if counts["NOT_RUN"] > 0:
            critical_not_run.append(realm)

    if critical_not_run:
        _fail("critical realm contains NOT_RUN obligations: " + ", ".join(sorted(critical_not_run)))
    if critical_unknown and not allow_unknown:
        _fail("UNKNOWN obligations in critical realm(s): " + ", ".join(sorted(critical_unknown)))

    return {
        "status": "TRUSTED",
        "name": manifest["name"],
        "version": manifest["version"],
        "source_hash": manifest["source_hash"],
        "mutation_score": float(score),
        "mutation_unknown_count": mutation_unknown_count,
        "obligations_total": manifest["obligations_summary"]["total"],
        "critical_unknown_realms": sorted(critical_unknown),
        "signature_algorithm": manifest["signature"]["algorithm"],
        "signature_authenticated_by_caller": True,
    }
