"""Evaluate an independently collected comparator against the canonical M2 v2 rubric.

This tool evaluates supplied baseline responses; it does not call a provider,
invent a baseline, or establish that the baseline is independent. The caller
must archive the exact manifest and supply its durable evidence URI.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from . import score_v2


def _aware_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _http_uri(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def build_baseline(manifest: dict) -> dict:
    if not isinstance(manifest, dict):
        raise ValueError("baseline manifest must be an object")
    if manifest.get("protocol_version") != score_v2.PROTOCOL_VERSION:
        raise ValueError("protocol_version must be sherabench-m2-v2")
    digest = score_v2.task_set_sha256()
    if manifest.get("task_set_sha256") != digest:
        raise ValueError("task_set_sha256 does not match checked-in M2 v2 tasks")

    for field in ("system", "version", "method", "evaluated_by"):
        if not isinstance(manifest.get(field), str) or not manifest[field].strip():
            raise ValueError(f"baseline manifest missing {field}")
    if not _aware_timestamp(manifest.get("evaluated_at")):
        raise ValueError("evaluated_at must be ISO-8601 with an explicit UTC offset")
    if not _http_uri(manifest.get("evidence_uri")):
        raise ValueError("evidence_uri must be an http(s) archive URL")

    answers = manifest.get("answers")
    if not isinstance(answers, list):
        raise ValueError("answers must be an array")
    expected_ids = {task["id"] for task in score_v2.TASKS}
    answer_ids = []
    normalized_answers = []
    for answer in answers:
        if not isinstance(answer, dict) or not isinstance(answer.get("id"), str):
            raise ValueError("each answer must contain a string task id")
        task_id = answer["id"]
        answer_ids.append(task_id)
        raw = answer.get("raw_response")
        source = answer.get("source")
        if not isinstance(raw, str) or not isinstance(source, str):
            raise ValueError(f"{task_id} requires string raw_response and source")
        if source and source not in raw:
            raise ValueError(
                f"{task_id} source is not present verbatim in raw_response"
            )
        normalized_answers.append({"id": task_id, "source": source})
    if len(answer_ids) != len(expected_ids) or len(answer_ids) != len(set(answer_ids)) or set(answer_ids) != expected_ids:
        raise ValueError("baseline answers must cover each canonical task exactly once")

    evaluated = score_v2.score_submission({"answers": normalized_answers}, require_complete=True)
    task_results = [
        {"id": row["id"], "correct": bool(row["correct"])}
        for row in evaluated["rows"]
    ]
    correct = sum(item["correct"] for item in task_results)
    return {
        "system": manifest["system"],
        "version": manifest["version"],
        "method": manifest["method"],
        "evaluated_by": manifest["evaluated_by"],
        "evaluated_at": manifest["evaluated_at"],
        "evidence_uri": manifest["evidence_uri"],
        "protocol_version": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": digest,
        "task_results": task_results,
        "correct": correct,
        "total": len(score_v2.TASKS),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="archived comparator response manifest")
    parser.add_argument("--output", type=Path, default=Path("m2-v2-baseline-record.json"))
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"cannot read baseline manifest: {exc}") from exc
    result = build_baseline(manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "BASELINE_MEASURED",
        "system": result["system"],
        "correct": result["correct"],
        "total": result["total"],
        "rate": result["correct"] / result["total"],
        "output": str(args.output),
        "evidence_uri": result["evidence_uri"],
        "note": "Measurement applies the pinned Shera M2 v2 parser, type checker, contract rubric, and DSA verifier. Independence and archive authenticity are not authenticated by this tool.",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
