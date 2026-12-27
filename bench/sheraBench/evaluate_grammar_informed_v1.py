"""Validate and score the separate grammar-informed M2 diagnostic against the frozen zero-shot intake.

This is a paired prompt-condition experiment, not an official M2 v2 evidence bundle.
It validates provenance, preserves raw responses, applies the real v2 scorer and
reports stage-by-stage deltas without mixing either condition's denominator.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from . import collect_grammar_informed_v1, evaluate_owner_intake_v2, score_v2

PROTOCOL_VERSION = collect_grammar_informed_v1.PROTOCOL_VERSION
PROVIDER_ORDER = ("xai", "deepseek", "alibaba", "anthropic", "google")
TASK_ORDER = [task["id"] for task in score_v2.TASKS]


def _timestamp(value: object, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{label} must be an ISO-8601 timestamp") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include an explicit UTC offset")


def _normalise_row(row: dict) -> dict:
    result = dict(row)
    error = result.get("error", "")
    if result.get("parse") == "NOT_RUN" and isinstance(error, str) and error.startswith("parse:"):
        result["parse"] = "FAIL"
    result["required_contracts"] = (
        "NOT_RUN" if result["parse"] != "PASS" or result["typecheck"] != "PASS"
        else ("FAIL" if result.get("missing") else "PASS")
    )
    result["dsa"] = result.pop("verdict", "NOT_RUN")
    return result


def _load_zero_shot_baseline() -> dict:
    intake = evaluate_owner_intake_v2.load_intake()
    report = evaluate_owner_intake_v2.build_report(intake)
    return report


def validate_manifest(manifest: dict) -> tuple[dict, dict]:
    if not isinstance(manifest, dict):
        raise ValueError("grammar-informed manifest must be a JSON object")
    if manifest.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"protocol_version must be {PROTOCOL_VERSION}")

    packet = collect_grammar_informed_v1.build_packet()
    expected_top = {
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "grammar_reference_sha256": packet["grammar_reference_sha256"],
    }
    for field, expected in expected_top.items():
        if manifest.get(field) != expected:
            raise ValueError(f"{field} does not match the checked-in grammar-informed packet")

    prompts = {item["task_id"]: item for item in packet["prompts"]}
    submissions = manifest.get("submissions")
    if not isinstance(submissions, list) or len(submissions) != len(PROVIDER_ORDER):
        raise ValueError("exactly five provider submissions are required")

    baseline = _load_zero_shot_baseline()
    baseline_by_provider = {item["provider"]: item for item in baseline["models"]}
    seen_providers: set[str] = set()
    seen_submission_ids: set[str] = set()
    validated = []

    for submission in submissions:
        if not isinstance(submission, dict):
            raise ValueError("each submission must be an object")
        provider = submission.get("provider")
        if not isinstance(provider, str):
            raise ValueError("provider must be a string")
        provider = provider.strip().casefold()
        if provider not in PROVIDER_ORDER or provider in seen_providers:
            raise ValueError(f"unknown or duplicate provider: {provider}")
        seen_providers.add(provider)

        for field in ("submission_id", "model", "model_version"):
            value = submission.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{provider} submission missing {field}")
        if submission["submission_id"] in seen_submission_ids:
            raise ValueError("duplicate submission_id")
        seen_submission_ids.add(submission["submission_id"])
        _timestamp(submission.get("collected_at"), f"{provider} submission collected_at")

        answers = submission.get("answers")
        if not isinstance(answers, list) or len(answers) != len(TASK_ORDER):
            raise ValueError(f"{provider} must provide exactly four task answers")
        answer_ids = [item.get("id") if isinstance(item, dict) else None for item in answers]
        if set(answer_ids) != set(TASK_ORDER) or len(answer_ids) != len(TASK_ORDER):
            raise ValueError(f"{provider} must provide each canonical task exactly once")

        seen_sessions: set[str] = set()
        answer_map = {}
        for answer in answers:
            task_id = answer["id"]
            expected_prompt_hash = prompts[task_id]["prompt_sha256"]
            if answer.get("prompt_sha256") != expected_prompt_hash:
                raise ValueError(f"{provider}/{task_id} prompt_sha256 does not match the canonical rendered prompt")
            session_id = answer.get("session_id")
            if not isinstance(session_id, str) or not session_id.strip():
                raise ValueError(f"{provider}/{task_id} missing session_id")
            if session_id in seen_sessions:
                raise ValueError(f"{provider} has a duplicate task session_id")
            seen_sessions.add(session_id)
            _timestamp(answer.get("collected_at"), f"{provider}/{task_id} collected_at")
            raw = answer.get("raw_response")
            source = answer.get("source")
            if not isinstance(raw, str) or not isinstance(source, str):
                raise ValueError(f"{provider}/{task_id} requires string raw_response and source")
            if source and source not in raw:
                raise ValueError(f"{provider}/{task_id} source must be present verbatim in raw_response")
            answer_map[task_id] = {
                "id": task_id,
                "prompt_sha256": expected_prompt_hash,
                "session_id": session_id,
                "collected_at": answer["collected_at"],
                "raw_response": raw,
                "source": source,
                "raw_response_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            }

        validated.append({
            "submission_id": submission["submission_id"],
            "provider": provider,
            "model": submission["model"],
            "model_version": submission["model_version"],
            "collected_at": submission["collected_at"],
            "answers": [answer_map[task_id] for task_id in TASK_ORDER],
        })

    if seen_providers != set(PROVIDER_ORDER):
        raise ValueError("all five provider families must be present exactly once")

    # Pairwise interpretation is valid only when the same reported model/version
    # labels were used in both prompt conditions. Otherwise still score, but
    # explicitly mark the comparison as unpaired.
    paired = True
    pairing_differences = []
    for item in validated:
        old = baseline_by_provider[item["provider"]]
        if (
            (item["model"] or "").strip().casefold() != (old["model"] or "").strip().casefold()
            or (item["model_version"] or "").strip().casefold() != (old["model_version"] or "").strip().casefold()
        ):
            paired = False
            pairing_differences.append({
                "provider": item["provider"],
                "zero_shot_model": old["model"],
                "zero_shot_version": old["model_version"],
                "grammar_informed_model": item["model"],
                "grammar_informed_version": item["model_version"],
            })

    return {"submissions": validated, "paired": paired, "pairing_differences": pairing_differences}, baseline


def _stage_counts(rows: list[dict]) -> dict:
    return {
        "parse_pass": sum(row["parse"] == "PASS" for row in rows),
        "typecheck_pass": sum(row["typecheck"] == "PASS" for row in rows),
        "contracts_pass": sum(row["required_contracts"] == "PASS" for row in rows),
        "dsa_proven": sum(row["dsa"] == "PROVEN" for row in rows),
        "fully_correct": sum(bool(row["correct"]) for row in rows),
        "total": len(rows),
    }


def build_report(manifest: dict, archive_dir: Path | None = None) -> tuple[dict, dict]:
    validated, zero_shot = validate_manifest(manifest)
    models = []
    all_rows = []
    raw_files = []
    archive_index = {
        "protocol_version": PROTOCOL_VERSION,
        "task_set_sha256": score_v2.task_set_sha256(),
        "prompt_template_sha256": collect_grammar_informed_v1.build_packet()["prompt_template_sha256"],
        "grammar_reference_sha256": collect_grammar_informed_v1.build_packet()["grammar_reference_sha256"],
        "files": [],
    }

    for submission in validated["submissions"]:
        result = score_v2.score_submission({
            "answers": [{"id": item["id"], "source": item["source"]} for item in submission["answers"]]
        }, require_complete=True)
        rows = [_normalise_row(row) for row in result["rows"]]
        for row in rows:
            row["correct"] = bool(row.get("correct"))
        model = {
            "provider": submission["provider"],
            "model": submission["model"],
            "model_version": submission["model_version"],
            "correct": result["correct"],
            "total": result["total"],
            "rate": result["rate"],
            "results": rows,
        }
        models.append(model)
        all_rows.extend({
            "provider": submission["provider"],
            "model": submission["model"],
            "model_version": submission["model_version"],
            **row,
        } for row in rows)

        for answer in submission["answers"]:
            raw_bytes = answer["raw_response"].encode("utf-8")
            relative = Path(submission["provider"]) / f"{answer['id']}.txt"
            raw_files.append((relative, raw_bytes))
            archive_index["files"].append({
                "provider": submission["provider"],
                "task_id": answer["id"],
                "path": relative.as_posix(),
                "bytes": len(raw_bytes),
                "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                "session_id": answer["session_id"],
                "collected_at": answer["collected_at"],
                "prompt_sha256": answer["prompt_sha256"],
            })

    grammar_stages = _stage_counts(all_rows)
    zero_rows = [row for model in zero_shot["models"] for row in model["results"]]
    zero_stages = _stage_counts(zero_rows)

    deltas = None
    if validated["paired"]:
        deltas = {
            key: grammar_stages[key] - zero_stages[key]
            for key in ("parse_pass", "typecheck_pass", "contracts_pass", "dsa_proven", "fully_correct")
        }

    report = {
        "schema": "shera-m2-grammar-informed-evaluation-report-v1",
        "status": "DIAGNOSTIC_COMPLETE",
        "protocol_version": PROTOCOL_VERSION,
        "paired_zero_shot_protocol": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": score_v2.task_set_sha256(),
        "prompt_template_sha256": archive_index["prompt_template_sha256"],
        "grammar_reference_sha256": archive_index["grammar_reference_sha256"],
        "scoring_engine": "bench.sheraBench.score_v2.score_submission",
        "scoring_stages": ["parser", "type_checker", "required_contracts", "tier_2_dsa"],
        "zero_shot_baseline": {
            "status": "FROZEN_DIAGNOSTIC",
            "summary": zero_shot["summary"],
            "models": zero_shot["model_results"],
        },
        "grammar_informed": {
            "summary": {
                **grammar_stages,
                "rate": grammar_stages["fully_correct"] / grammar_stages["total"] if grammar_stages["total"] else 0.0,
            },
            "models": models,
        },
        "comparison": {
            "paired_by_same_owner_reported_model_version": validated["paired"],
            "pairing_differences": validated["pairing_differences"],
            "stage_count_delta_grammar_minus_zero_shot": deltas,
            "interpretation": (
                "Paired prompt-condition comparison on the same five reported model/version identities and same four tasks."
                if validated["paired"] else
                "The grammar-informed condition was scored, but model/version identities differ from the zero-shot baseline; do not interpret aggregate deltas as a paired prompt effect."
            ),
        },
        "evidence": {
            "raw_responses_preserved": True,
            "source_extraction_must_be_verbatim_substring": True,
            "session_ids_and_task_timestamps_validated": True,
            "prompt_hashes_validated_against_generated_packet": True,
            "provider_and_model_versions_are_owner_reported_not_cryptographically_authenticated": True,
        },
        "official_m2": {
            "status": "NOT_RUN",
            "reason": "This grammar-informed prompt-condition diagnostic is not the canonical M2 v2 evidence bundle and does not supply the independent same-task-set comparator required by G4.",
        },
    }

    archive_index["files"].sort(key=lambda item: (item["provider"], item["task_id"]))
    if archive_dir is not None:
        # Only persist raw response files after all 20 submissions validate and score.
        for relative, raw_bytes in raw_files:
            destination = archive_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw_bytes)
        archive_dir.mkdir(parents=True, exist_ok=True)
        (archive_dir / "archive-index.json").write_text(
            json.dumps(archive_index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return report, archive_index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="five-provider grammar-informed response manifest")
    parser.add_argument("--output", type=Path, default=Path("m2-grammar-informed-v1-evaluation.json"))
    parser.add_argument("--archive-dir", type=Path, default=Path("m2-grammar-informed-v1.raw"))
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        report, archive_index = build_report(manifest, args.archive_dir)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"grammar-informed evaluation rejected: {exc}") from exc
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "zero_shot": report["zero_shot_baseline"]["summary"],
        "grammar_informed": report["grammar_informed"]["summary"],
        "comparison": report["comparison"],
        "official_m2": report["official_m2"],
        "report": str(args.output),
        "raw_archive": str(args.archive_dir),
        "archived_responses": len(archive_index["files"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
