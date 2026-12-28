"""Score owner-submitted grammar-informed sources without inventing provenance.

This is a source-level diagnostic, not the strict session-validated evaluator and
not the official SheraBench M2 v2 evidence bundle.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from . import (
    collect_grammar_informed_v1,
    evaluate_grammar_informed_v1,
    evaluate_owner_intake_v2,
    score_v2,
)

DEFAULT_INPUT = Path(__file__).with_name("owner_grammar_informed_intake_v1.json")
PROVIDER_ORDER = ("xai", "deepseek", "alibaba", "anthropic", "google")
TASK_ORDER = [task["id"] for task in score_v2.TASKS]
SCHEMA = "shera-owner-grammar-informed-m2-v1-source-intake-v1"


def _check_timestamp(value: object, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{label} must be ISO-8601") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include an explicit UTC offset")


def load_intake(path: Path = DEFAULT_INPUT) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read grammar-informed owner intake: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("unsupported grammar-informed owner-intake schema")
    return data


def validate_intake(data: dict) -> tuple[list[dict], dict, dict]:
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("unsupported grammar-informed owner-intake schema")

    packet = collect_grammar_informed_v1.build_packet()
    expected_top = {
        "protocol_version": packet["protocol_version"],
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "grammar_reference_sha256": packet["grammar_reference_sha256"],
    }
    for field, expected in expected_top.items():
        if data.get(field) != expected:
            raise ValueError(f"{field} does not match the checked-in prompt packet")

    prompts = {item["task_id"]: item for item in packet["prompts"]}
    schedule = data.get("collection_schedule")
    if not isinstance(schedule, dict) or schedule.get("status") != "OWNER_CONFIRMED_SCHEDULE_RECONSTRUCTED":
        raise ValueError("owner-confirmed collection_schedule is required")
    if schedule.get("timezone") != "Asia/Jakarta" or schedule.get("interval_minutes") != 5 or schedule.get("response_count") != 20:
        raise ValueError("owner-confirmed collection schedule metadata is inconsistent")
    try:
        schedule_start = datetime.fromisoformat(schedule["first_response_at"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("collection_schedule.first_response_at must be timezone-aware ISO-8601") from None
    if schedule_start.tzinfo is None or schedule_start.utcoffset() is None:
        raise ValueError("collection_schedule.first_response_at must include a UTC offset")
    schedule_index = 0
    submissions = data.get("submissions")
    if not isinstance(submissions, list) or len(submissions) != len(PROVIDER_ORDER):
        raise ValueError("exactly five provider submissions are required")

    seen_providers: set[str] = set()
    seen_submission_ids: set[str] = set()
    validated = []
    provenance_missing = {
        "submission_collected_at": 0,
        "raw_response_uri": 0,
        "task_session_id": 0,
        "task_collected_at": 0,
        "task_prompt_receipt_independently_observed": 0,
    }

    for submission in submissions:
        if not isinstance(submission, dict):
            raise ValueError("each model submission must be an object")
        provider = submission.get("provider")
        if not isinstance(provider, str):
            raise ValueError("provider must be a string")
        provider = provider.strip().casefold()
        if provider not in PROVIDER_ORDER or provider in seen_providers:
            raise ValueError(f"unknown or duplicate provider: {provider}")
        seen_providers.add(provider)

        submission_id = submission.get("submission_id")
        model = submission.get("model")
        version = submission.get("model_version")
        for field, value in (
            ("submission_id", submission_id),
            ("model", model),
            ("model_version", version),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{provider} submission missing {field}")
        if submission_id in seen_submission_ids:
            raise ValueError(f"duplicate submission_id: {submission_id}")
        seen_submission_ids.add(submission_id)

        submission_time = submission.get("collected_at")
        if submission_time is None:
            provenance_missing["submission_collected_at"] += 1
        else:
            _check_timestamp(submission_time, f"{provider} submission collected_at")
        submission_time_basis = submission.get("collected_at_basis")
        if not isinstance(submission_time_basis, str) or not submission_time_basis.strip():
            raise ValueError(f"{provider} submission missing collected_at_basis")
        if submission.get("raw_response_uri") is None:
            provenance_missing["raw_response_uri"] += 1

        answers = submission.get("answers")
        if not isinstance(answers, list) or len(answers) != len(TASK_ORDER):
            raise ValueError(f"{provider} must contain exactly four task answers")
        answer_ids = [answer.get("id") if isinstance(answer, dict) else None for answer in answers]
        if set(answer_ids) != set(TASK_ORDER) or len(answer_ids) != len(TASK_ORDER):
            raise ValueError(f"{provider} must contain each canonical task exactly once")

        seen_sessions: set[str] = set()
        answer_map = {}
        for answer in answers:
            task_id = answer["id"]
            # Packet-derived hashes are not proof that these bytes were sent in a model session.
            provenance_missing["task_prompt_receipt_independently_observed"] += 1
            expected_hash = prompts[task_id]["prompt_sha256"]
            if answer.get("prompt_sha256") != expected_hash:
                raise ValueError(f"{provider}/{task_id} prompt_sha256 does not match the canonical rendered prompt")

            session_id = answer.get("session_id")
            if session_id is None:
                provenance_missing["task_session_id"] += 1
            else:
                if not isinstance(session_id, str) or not session_id.strip():
                    raise ValueError(f"{provider}/{task_id} session_id must be a non-empty string or null")
                if session_id in seen_sessions:
                    raise ValueError(f"{provider} has a duplicate task session_id")
                seen_sessions.add(session_id)

            collected_at = answer.get("collected_at")
            collected_at_basis = answer.get("collected_at_basis")
            if not isinstance(collected_at_basis, str) or not collected_at_basis.strip():
                raise ValueError(f"{provider}/{task_id} missing collected_at_basis")
            if collected_at is None:
                provenance_missing["task_collected_at"] += 1
            else:
                _check_timestamp(collected_at, f"{provider}/{task_id} collected_at")
                expected_time = schedule_start + timedelta(minutes=5 * schedule_index)
                actual_time = datetime.fromisoformat(collected_at.replace("Z", "+00:00"))
                if actual_time != expected_time:
                    raise ValueError(f"{provider}/{task_id} collected_at does not match owner-confirmed five-minute sequence")
            schedule_index += 1

            raw = answer.get("raw_response")
            source = answer.get("source")
            if not isinstance(raw, str) or not isinstance(source, str):
                raise ValueError(f"{provider}/{task_id} raw_response and source must be strings")
            if raw != source:
                raise ValueError(f"{provider}/{task_id} source must remain byte-for-byte identical to raw_response")

            answer_map[task_id] = {
                "id": task_id,
                "prompt_sha256": expected_hash,
                "session_id": session_id,
                "collected_at": collected_at,
                "collected_at_basis": collected_at_basis,
                "raw_response": raw,
                "source": source,
                "raw_response_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            }

        validated.append({
            "submission_id": submission_id,
            "provider": provider,
            "model": model,
            "model_version": version,
            "collected_at": submission_time,
            "collected_at_basis": submission_time_basis,
            "raw_response_uri": submission.get("raw_response_uri"),
            "answers": [answer_map[task_id] for task_id in TASK_ORDER],
        })

    if seen_providers != set(PROVIDER_ORDER):
        raise ValueError("all five provider families must be present exactly once")
    if schedule_index != 20:
        raise ValueError("owner-confirmed collection schedule must cover all 20 responses")
    if data.get("response_count") != 20:
        raise ValueError("response_count must be exactly 20")

    return validated, provenance_missing, packet


def _stage_counts(rows: list[dict]) -> dict:
    return {
        "parse_pass": sum(row.get("parse") == "PASS" for row in rows),
        "typecheck_pass": sum(row.get("typecheck") == "PASS" for row in rows),
        "contracts_pass": sum(row.get("required_contracts") == "PASS" for row in rows),
        "dsa_proven": sum(row.get("dsa") == "PROVEN" for row in rows),
        "fully_correct": sum(bool(row.get("correct")) for row in rows),
        "total": len(rows),
    }


def build_report(data: dict, archive_dir: Path | None = None) -> tuple[dict, dict]:
    submissions, provenance_missing, packet = validate_intake(data)
    baseline_report = evaluate_owner_intake_v2.build_report(evaluate_owner_intake_v2.load_intake())
    baseline_by_provider = {item["provider"]: item for item in baseline_report["models"]}

    models = []
    all_rows = []
    raw_files: list[tuple[Path, bytes]] = []
    archive_index = {
        "schema": "shera-grammar-informed-owner-raw-archive-v1",
        "protocol_version": packet["protocol_version"],
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "grammar_reference_sha256": packet["grammar_reference_sha256"],
        "received_date": data.get("received_date"),
        "collection_schedule": data.get("collection_schedule"),
        "submission_times": [],
        "files": [],
    }
    pairing_differences = []

    for submission in submissions:
        result = score_v2.score_submission(
            {"answers": [
                {"id": answer["id"], "source": answer["source"]}
                for answer in submission["answers"]
            ]},
            require_complete=True,
        )
        rows = [evaluate_grammar_informed_v1._normalise_row(row) for row in result["rows"]]
        for row in rows:
            row["correct"] = bool(row.get("correct"))

        model_record = {
            "submission_id": submission["submission_id"],
            "collected_at": submission["collected_at"],
            "collected_at_basis": submission["collected_at_basis"],
            "provider": submission["provider"],
            "model": submission["model"],
            "model_version": submission["model_version"],
            "correct": result["correct"],
            "total": result["total"],
            "rate": result["rate"],
            "results": rows,
            "raw_response_archive": [],
        }
        models.append(model_record)
        archive_index["submission_times"].append({
            "submission_id": submission["submission_id"],
            "provider": submission["provider"],
            "model": submission["model"],
            "model_version": submission["model_version"],
            "collected_at": submission["collected_at"],
            "collected_at_basis": submission["collected_at_basis"],
        })
        all_rows.extend({
            "provider": submission["provider"],
            "model": submission["model"],
            "model_version": submission["model_version"],
            **row,
        } for row in rows)

        baseline = baseline_by_provider[submission["provider"]]
        same_identity = (
            str(submission["model"]).strip().casefold() == str(baseline["model"]).strip().casefold()
            and str(submission["model_version"]).strip().casefold()
            == str(baseline["model_version"]).strip().casefold()
        )
        if not same_identity:
            pairing_differences.append({
                "provider": submission["provider"],
                "zero_shot_model": baseline["model"],
                "zero_shot_version": baseline["model_version"],
                "grammar_informed_model": submission["model"],
                "grammar_informed_version": submission["model_version"],
            })

        for answer in submission["answers"]:
            raw_bytes = answer["raw_response"].encode("utf-8")
            relative = Path(submission["provider"]) / f"{answer['id']}.txt"
            archive_index["files"].append({
                "submission_id": submission["submission_id"],
                "provider": submission["provider"],
                "model": submission["model"],
                "model_version": submission["model_version"],
                "task_id": answer["id"],
                "path": relative.as_posix(),
                "bytes": len(raw_bytes),
                "sha256": answer["raw_response_sha256"],
                "prompt_sha256": answer["prompt_sha256"],
                "prompt_hash_basis": "canonical prompt packet hash assigned by task label at owner intake; no original session export supplied",
                "session_id": answer["session_id"],
                "collected_at": answer["collected_at"],
                "collected_at_basis": answer["collected_at_basis"],
                "submission_collected_at": submission["collected_at"],
                "raw_response_uri": submission["raw_response_uri"],
            })
            models[-1]["raw_response_archive"].append({
                "task_id": answer["id"],
                "path": relative.as_posix(),
                "sha256": answer["raw_response_sha256"],
                "bytes": len(raw_bytes),
            })
            raw_files.append((relative, raw_bytes))

    grammar_counts = _stage_counts(all_rows)
    zero_rows = [row for item in baseline_report["models"] for row in item["results"]]
    zero_counts = _stage_counts(zero_rows)
    paired_by_identity = not pairing_differences
    deltas = None
    if paired_by_identity:
        deltas = {
            key: grammar_counts[key] - zero_counts[key]
            for key in ("parse_pass", "typecheck_pass", "contracts_pass", "dsa_proven", "fully_correct")
        }

    provenance_complete = all(value == 0 for value in provenance_missing.values())
    archive_index["files"].sort(key=lambda item: (item["provider"], item["task_id"]))
    report = {
        "schema": "shera-grammar-informed-owner-intake-evaluation-report-v1",
        "status": "DIAGNOSTIC_SCORED" if provenance_complete else "DIAGNOSTIC_SCORED_PROVENANCE_INCOMPLETE",
        "received_date": data.get("received_date"),
        "collection_schedule": data.get("collection_schedule"),
        "protocol_version": packet["protocol_version"],
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "grammar_reference_sha256": packet["grammar_reference_sha256"],
        "scoring_engine": "bench.sheraBench.score_v2.score_submission",
        "scoring_stages": ["parser", "type_checker", "required_contracts", "tier_2_dsa"],
        "grammar_informed": {
            "summary": {
                **grammar_counts,
                "rate": grammar_counts["fully_correct"] / grammar_counts["total"] if grammar_counts["total"] else 0.0,
            },
            "models": models,
        },
        "zero_shot_baseline": {
            "status": "FROZEN_DIAGNOSTIC",
            "summary": baseline_report["summary"],
            "models": baseline_report["model_results"],
        },
        "comparison": {
            "same_owner_reported_model_version_labels": paired_by_identity,
            "identity_differences": pairing_differences,
            "session_level_independence_verified": False,
            "stage_count_delta_grammar_minus_zero_shot": deltas,
            "interpretation": (
                "Descriptive stage-count comparison on matching owner-reported model/version labels and identical tasks. "
                "Collection times follow the owner-confirmed five-minute schedule, but fresh-session independence is not "
                "verified because per-task session IDs and independent prompt receipts are absent; do not treat this as a "
                "causal estimate of the prompt change."
                if paired_by_identity else
                "The grammar-informed sources were scored, but reported model/version labels differ from the frozen zero-shot set; "
                "stage deltas are suppressed."
            ),
        },
        "provenance": {
            "complete": provenance_complete,
            "missing_fields": provenance_missing,
            "model_versions_owner_reported_not_authenticated": True,
            "source_texts_preserved_byte_for_byte": True,
            "source_equals_raw_response": True,
            "canonical_task_prompt_hashes_checked_against_packet": True,
            "prompt_hashes_independently_observed_in_model_session": False,
            "collection_date_not_inferred_from_received_date": True,
            "collection_schedule_owner_attested": True,
            "collection_schedule_independently_authenticated": False,
            "all_20_task_timestamps_preserved": provenance_missing["task_collected_at"] == 0,
            "all_5_submission_start_timestamps_preserved": provenance_missing["submission_collected_at"] == 0,
        },
        "official_m2": {
            "status": "NOT_RUN",
            "eligible_for_official_bundle": False,
            "reason": (
                "This grammar-informed diagnostic is a separate protocol, not the canonical official M2 v2 bundle. It still lacks "
                "task-level fresh-session IDs, independently observed canonical prompt receipts, durable external raw-response "
                "archive URIs, and an eligible same-task-set official comparator baseline."
            ),
        },
    }

    if archive_dir is not None:
        # Persist only after all 20 sources validate and the real scorer completes.
        for relative, raw_bytes in raw_files:
            destination = archive_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw_bytes)
        archive_dir.mkdir(parents=True, exist_ok=True)
        (archive_dir / "archive-index.json").write_text(
            json.dumps(archive_index, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return report, archive_index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=Path("m2-grammar-informed-v1-owner-evaluation.json"))
    parser.add_argument("--archive-dir", type=Path, default=Path("m2-grammar-informed-v1-owner.raw"))
    args = parser.parse_args()
    try:
        data = load_intake(args.input)
        report, archive_index = build_report(data, args.archive_dir)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise SystemExit(f"grammar-informed owner intake rejected: {exc}") from exc

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "grammar_informed": report["grammar_informed"]["summary"],
        "zero_shot": report["zero_shot_baseline"]["summary"],
        "comparison": report["comparison"],
        "provenance": report["provenance"],
        "official_m2": report["official_m2"],
        "report": str(args.output),
        "raw_archive": str(args.archive_dir),
        "archived_responses": len(archive_index["files"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
