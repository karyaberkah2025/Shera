"""Evaluate the latest owner-submitted 20 Shera source responses with the real M2 v2 engine.

This is an intake diagnostic, not an official M2 evidence bundle. Missing
session, collection-time, prompt-hash, archive-URI and baseline provenance is
reported explicitly; the evaluator never fabricates it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from . import score_v2

DEFAULT_INPUT = Path(__file__).with_name("owner_intake_m2_v2.json")
TASK_ORDER = [task["id"] for task in score_v2.TASKS]
EXPECTED_PROVIDERS = {"xai", "deepseek", "alibaba", "anthropic", "google"}


def load_intake(path: Path = DEFAULT_INPUT) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read owner M2 v2 intake: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != "shera-owner-submitted-m2-v2-source-intake-v1":
        raise ValueError("unsupported owner source-intake schema")
    return data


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


def build_report(data: dict) -> dict:
    submissions = data.get("submissions")
    if not isinstance(submissions, list) or len(submissions) != 5:
        raise ValueError("owner intake must contain exactly five model submissions")
    providers = {item.get("provider") for item in submissions if isinstance(item, dict)}
    if providers != EXPECTED_PROVIDERS:
        raise ValueError("owner intake must contain one submission from each of the five provider families")

    models = []
    all_rows = []
    seen_ids = set()
    provenance_missing = {
        "submission_collected_at": 0,
        "raw_response_uri": 0,
        "task_session_id": 0,
        "task_collected_at": 0,
        "rendered_prompt_sha256": 0,
    }

    for submission in submissions:
        provider = submission["provider"]
        answers = submission.get("answers")
        if not isinstance(answers, list) or len(answers) != len(TASK_ORDER):
            raise ValueError(f"{provider} must contain exactly four task responses")
        answer_ids = [item.get("id") if isinstance(item, dict) else None for item in answers]
        if set(answer_ids) != set(TASK_ORDER) or len(answer_ids) != len(TASK_ORDER):
            raise ValueError(f"{provider} must contain each canonical task exactly once")
        if submission.get("collected_at") is None:
            provenance_missing["submission_collected_at"] += 1
        if submission.get("raw_response_uri") is None:
            provenance_missing["raw_response_uri"] += 1

        exact_answers = []
        for answer in answers:
            task_id = answer["id"]
            key = (provider, task_id)
            if key in seen_ids:
                raise ValueError(f"duplicate answer: {provider}/{task_id}")
            seen_ids.add(key)
            raw = answer.get("raw_response")
            source = answer.get("source")
            if not isinstance(raw, str) or not isinstance(source, str):
                raise ValueError(f"{provider}/{task_id} raw_response and source must be strings")
            if raw != source:
                raise ValueError(f"{provider}/{task_id} source must remain byte-for-byte identical to the supplied raw code")
            for field, bucket in (
                ("session_id", "task_session_id"),
                ("collected_at", "task_collected_at"),
                ("prompt_sha256", "rendered_prompt_sha256"),
            ):
                if answer.get(field) is None:
                    provenance_missing[bucket] += 1
            raw_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            exact_answers.append({
                "id": task_id,
                "raw_response": raw,
                "source": source,
                "raw_response_sha256": raw_sha,
                "session_id": answer.get("session_id"),
                "collected_at": answer.get("collected_at"),
                "prompt_sha256": answer.get("prompt_sha256"),
            })

        scored = score_v2.score_submission(
            {"answers": [{"id": a["id"], "source": a["source"]} for a in exact_answers]},
            require_complete=True,
        )
        rows = [_normalise_row(row) for row in scored["rows"]]
        models.append({
            "provider": provider,
            "model": submission.get("model"),
            "model_version": submission.get("model_version"),
            "correct": scored["correct"],
            "total": scored["total"],
            "rate": scored["rate"],
            "results": rows,
            "raw_responses": exact_answers,
        })
        all_rows.extend({
            "provider": provider,
            "model": submission.get("model"),
            "model_version": submission.get("model_version"),
            **row
        } for row in rows)

    total = sum(model["total"] for model in models)
    correct = sum(model["correct"] for model in models)
    provenance_complete = all(value == 0 for value in provenance_missing.values())
    return {
        "schema": "shera-owner-m2-v2-source-evaluation-report-v1",
        "evidence_status": data.get("evidence_status"),
        "protocol_target": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": score_v2.task_set_sha256(),
        "scoring_engine": "bench.sheraBench.score_v2.score_submission",
        "scoring_stages": ["parser", "type_checker", "required_contracts", "tier_2_dsa"],
        "summary": {
            "models": len(models),
            "responses": len(all_rows),
            "correct": correct,
            "total": total,
            "rate": correct / total if total else 0.0,
            "parse_pass": sum(row["parse"] == "PASS" for row in all_rows),
            "typecheck_pass": sum(row["typecheck"] == "PASS" for row in all_rows),
            "contracts_pass": sum(row["required_contracts"] == "PASS" for row in all_rows),
            "dsa_proven": sum(row["dsa"] == "PROVEN" for row in all_rows),
        },
        "model_results": [
            {key: model[key] for key in ("provider", "model", "model_version", "correct", "total", "rate")}
            for model in models
        ],
        "provenance": {
            "complete": provenance_complete,
            "missing_fields": provenance_missing,
            "model_versions_are_owner_reported": True,
            "raw_source_texts_preserved_without_repair": True,
            "note": "Missing provenance is not generated or inferred. The received_date is not treated as a collection timestamp."
        },
        "official_m2": {
            "status": "NOT_RUN",
            "eligible_for_official_bundle": False,
            "baseline_supplied": data.get("baseline") is not None,
            "reason": "The intake lacks required per-task session/time/prompt provenance and a same-task-set independent baseline. This diagnostic source score does not close official M2/G4."
        },
        "models": models,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=Path("owner-m2-v2-source-evaluation.json"))
    args = parser.parse_args()
    report = build_report(load_intake(args.input))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "OWNER_SOURCE_DIAGNOSTIC_COMPLETE",
        **report["summary"],
        "models": report["model_results"],
        "official_m2": report["official_m2"],
        "report": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
