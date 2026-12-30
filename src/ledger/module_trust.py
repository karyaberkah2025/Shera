from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.cache.essence import essence_hash
from src.dsa.solver import verify_program
from src.mutate.mutate import (
    MUTATION_ENGINE_VERSION,
    mutation_corpus_records,
    mutation_report,
)


class ModuleLedgerError(ValueError):
    """A module trust sidecar is absent, stale, malformed, or untrustworthy."""


def _canonical_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _sha256(value: object) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _integrity_digest(ledger: dict) -> str:
    material = {key: value for key, value in ledger.items() if key != "integrity"}
    return hashlib.sha3_256(_canonical_json(material)).hexdigest()


def module_ledger_path(project_root: str | Path, realm: str) -> Path:
    """Use an opaque filename so a realm cannot escape the sidecar directory."""
    token = hashlib.sha256(realm.encode("utf-8")).hexdigest()
    return Path(project_root).resolve() / ".shera" / "modules" / f"{token}.ledger.json"


def build_module_ledger(
    module_program,
    semantic_program,
    source_path: str | Path,
    project_root: str | Path,
    *,
    compiler_version: str,
    dsa_semantics: str,
    tier: int | str,
) -> dict:
    """Generate module evidence with the real mutation engine and current sources."""
    root = Path(project_root).resolve()
    source = Path(source_path).resolve()
    try:
        relative_source = source.relative_to(root).as_posix()
    except ValueError as exc:
        raise ModuleLedgerError(f"module source is outside project root: {source}") from exc
    if source.suffix != ".sx" or not source.is_file():
        raise ModuleLedgerError(f"module source is not an existing .sx file: {relative_source}")

    spec_relative = "spec/SHERA-SPEC-v0.1.2.md"
    spec_path = root / spec_relative
    if not spec_path.is_file():
        raise ModuleLedgerError(f"canonical spec is missing: {spec_relative}")

    source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    spec_sha256 = hashlib.sha256(spec_path.read_bytes()).hexdigest()
    seals = {item.name: item for item in semantic_program.seals}
    verification_tier = tier if isinstance(tier, int) else (
        2 if str(tier) == "auto" else int(tier)
    )
    dsa_reports = {
        item.act: item for item in verify_program(semantic_program, verification_tier)
    }
    obligations = []
    for act in sorted(module_program.acts, key=lambda item: item.name):
        report = dsa_reports.get(act.name)
        obligations.append({
            "act": act.name,
            "verdict": report.verdict if report is not None else "UNKNOWN",
            "obligation": getattr(report, "obligation", None) if report is not None else None,
            "explanation": report.explanation if report is not None else "DSA report missing",
        })
    act_evidence = []

    for act in sorted(module_program.acts, key=lambda item: item.name):
        mutation_error = None
        try:
            report = mutation_report(semantic_program, act, 2)
            corpus = mutation_corpus_records(semantic_program, act)
            report_values = {
                "killed": int(report["killed"]),
                "survived_spec_gap": int(report["survived_spec_gap"]),
                "survived_equivalent": int(report["survived_equivalent"]),
                "unknown": int(report["unknown"]),
                "score": report["score"],
            }
        except Exception as exc:
            corpus = []
            report_values = {
                "killed": 0, "survived_spec_gap": 0,
                "survived_equivalent": 0, "unknown": 1, "score": None,
            }
            mutation_error = f"{type(exc).__name__}: {exc}"

        corpus_sha256 = _sha256({
            "engine_version": MUTATION_ENGINE_VERSION,
            "mutants": corpus,
        })
        record = {
            "act": act.name,
            "essence_sha3_256": essence_hash(act, seals),
            "mutation_corpus_sha256": corpus_sha256,
            "mutant_count": len(corpus),
            **report_values,
        }
        if mutation_error:
            record["mutation_error"] = mutation_error
        act_evidence.append(record)

    killed = sum(item["killed"] for item in act_evidence)
    spec_gaps = sum(item["survived_spec_gap"] for item in act_evidence)
    equivalent = sum(item["survived_equivalent"] for item in act_evidence)
    unknown = sum(item["unknown"] for item in act_evidence)
    total = sum(item["mutant_count"] for item in act_evidence)
    score = killed / (killed + spec_gaps) if killed + spec_gaps else None
    essence_sha256 = _sha256({
        "realm": module_program.realm,
        "acts": [
            {"act": item["act"], "essence_sha3_256": item["essence_sha3_256"]}
            for item in act_evidence
        ],
    })
    corpus_sha256 = _sha256({
        "engine_version": MUTATION_ENGINE_VERSION,
        "acts": [
            {"act": item["act"], "corpus_sha256": item["mutation_corpus_sha256"]}
            for item in act_evidence
        ],
    })

    module_record = {
        "realm": module_program.realm,
        "source_path": relative_source,
        "source_sha256": source_sha256,
        "spec_path": spec_relative,
        "spec_sha256": spec_sha256,
        "compiler_version": compiler_version,
        "dsa_semantics": dsa_semantics,
        "essence_sha256": essence_sha256,
        "mutation_engine_version": MUTATION_ENGINE_VERSION,
        "mutation_corpus_sha256": corpus_sha256,
        "mutation": {
            "score": score,
            "killed": killed,
            "survived_spec_gap": spec_gaps,
            "survived_equivalent": equivalent,
            "unknown": unknown,
            "total_mutants": total,
            "act_count": len(act_evidence),
        },
        "obligations": obligations,
        "acts": act_evidence,
    }
    module_artifact_sha256 = _sha256(module_record)
    binary_label = "unverified" if tier == 1 else "verified-partial"
    ledger = {
        "schema_version": 1,
        "module": module_record,
        "module_artifact_sha256": module_artifact_sha256,
        "build": {
            "profile": "development",
            "tier": tier,
            "binary_label": binary_label,
            "producer": "shera build / src.mutate.mutate.mutation_report",
        },
    }
    ledger["integrity"] = {
        "algorithm": "sha3-256",
        "digest": _integrity_digest(ledger),
    }
    return ledger


def write_module_ledger(project_root: str | Path, ledger: dict) -> Path:
    module = ledger.get("module")
    if not isinstance(module, dict) or not isinstance(module.get("realm"), str):
        raise ModuleLedgerError("cannot persist module ledger without a realm")
    path = module_ledger_path(project_root, module["realm"])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(ledger, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
    return path


def read_module_ledger(project_root: str | Path, realm: str) -> dict:
    path = module_ledger_path(project_root, realm)
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ModuleLedgerError(f"module trust ledger is missing: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ModuleLedgerError(f"module trust ledger cannot be read: {path}: {exc}") from exc
    if not isinstance(ledger, dict):
        raise ModuleLedgerError(f"module trust ledger root must be an object: {path}")
    return ledger


def verify_module_ledger(
    stored: dict,
    expected: dict,
    threshold: float,
    assumptions: set[tuple[str, str]] | None = None,
) -> list[str]:
    assumptions = assumptions or set()
    failures = []
    module = stored.get("module")
    integrity = stored.get("integrity")
    if stored.get("schema_version") != 1 or not isinstance(module, dict):
        return ["UNKNOWN: module trust ledger has an unsupported or malformed schema"]
    if not isinstance(integrity, dict) or integrity.get("algorithm") != "sha3-256":
        failures.append("UNKNOWN: module trust ledger integrity metadata is missing")
    elif integrity.get("digest") != _integrity_digest(stored):
        failures.append("module trust ledger integrity checksum mismatch")

    if stored.get("module_artifact_sha256") != _sha256(module):
        failures.append("module artifact hash mismatch")
    if module != expected.get("module"):
        failures.append(
            "UNKNOWN: module ledger is stale or does not match current source/spec/essence/"
            "mutation engine/corpus evidence"
        )

    build = stored.get("build")
    if (
        not isinstance(build, dict)
        or build.get("profile") != "development"
        or build.get("binary_label") not in ("unverified", "verified-partial")
    ):
        failures.append("module ledger has an invalid development build label")

    obligations = module.get("obligations") if isinstance(module, dict) else None
    if not isinstance(obligations, list):
        failures.append("UNKNOWN: module DSA obligation evidence is missing")
    else:
        for item in obligations:
            if not isinstance(item, dict) or not isinstance(item.get("act"), str):
                failures.append("UNKNOWN: malformed module DSA obligation record")
                continue
            verdict = item.get("verdict")
            module_act = (module.get("realm", "<unknown>"), item["act"])
            if verdict == "UNKNOWN" and module_act in assumptions:
                continue
            if verdict != "PROVEN":
                failures.append(
                    f"{verdict if verdict in ('UNKNOWN', 'BREACH') else 'UNKNOWN'}: "
                    f"module {module_act[0]}.{item['act']} "
                    f"has a non-PROVEN DSA obligation"
                )

    mutation = module.get("mutation") if isinstance(module, dict) else None
    if not isinstance(mutation, dict):
        failures.append("UNKNOWN: module mutation evidence is missing")
        return failures
    score = mutation.get("score")
    unknown = mutation.get("unknown")
    total = mutation.get("total_mutants")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or total == 0:
        failures.append("UNKNOWN: module has no measurable contract mutation score")
    elif isinstance(unknown, bool) or not isinstance(unknown, int) or unknown != 0:
        failures.append(f"UNKNOWN: mutation engine left {unknown!r} mutant(s) unresolved")
    elif score < threshold:
        failures.append(
            f"weak module specification: mutation_score {score:.4f} < {threshold:.4f}"
        )
    return failures
