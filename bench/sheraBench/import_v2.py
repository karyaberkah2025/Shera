"""Import authentic SheraBench M2 v2 responses into an auditable evidence record.

The importer preserves raw response bytes and validates canonical prompt
provenance. A real baseline is optional during collection; scoring remains
blocked until a measured, same-task-set baseline is attached.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from . import collect_v2, score_v2

PROVIDER_ORDER = ("xai", "deepseek", "alibaba", "anthropic", "google")


def _read_manifest(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read input manifest: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("input manifest must be a JSON object")
    return value


def _validate_source_grounding(provider: str, task_id: str, raw: str, source: str) -> None:
    """Reject scored source that cannot be found verbatim in its preserved raw response."""
    if source and source not in raw:
        raise ValueError(
            f"{provider}/{task_id} source is not present verbatim in raw_response"
        )


def build_evidence(manifest: dict, archive_dir: Path) -> tuple[dict, dict]:
    if manifest.get("protocol_version") != score_v2.PROTOCOL_VERSION:
        raise ValueError("input protocol_version must be sherabench-m2-v2")
    packet = collect_v2.build_packet()
    if manifest.get("task_set_sha256") != packet["task_set_sha256"]:
        raise ValueError("input task_set_sha256 does not match checked-in tasks-v2.json")
    if manifest.get("prompt_template_sha256") != packet["prompt_template_sha256"]:
        raise ValueError("input prompt_template_sha256 does not match checked-in prompt template")

    prompts = {item["task_id"]: item for item in packet["prompts"]}
    submissions_in = manifest.get("submissions")
    if not isinstance(submissions_in, list) or len(submissions_in) != len(PROVIDER_ORDER):
        raise ValueError("input must contain exactly five provider submissions")

    submissions = []
    archive_index = {
        "protocol_version": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "files": [],
    }
    raw_files = []
    seen_providers = set()
    seen_submission_ids = set()
    seen_model_identities = set()
    for item in submissions_in:
        if not isinstance(item, dict):
            raise ValueError("each submission must be an object")
        provider = item.get("provider")
        if not isinstance(provider, str) or provider.strip().casefold() not in PROVIDER_ORDER:
            raise ValueError("provider must be one of: " + ", ".join(PROVIDER_ORDER))
        provider = provider.strip().casefold()
        if provider in seen_providers:
            raise ValueError(f"duplicate provider submission: {provider}")
        seen_providers.add(provider)

        for field in ("submission_id", "model", "model_version", "collected_at"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"{provider} submission missing {field}")
        if item["submission_id"] in seen_submission_ids:
            raise ValueError("duplicate submission_id")
        seen_submission_ids.add(item["submission_id"])
        identity = (provider, item["model"].casefold(), item["model_version"].casefold())
        if identity in seen_model_identities:
            raise ValueError("duplicate provider/model/version identity")
        seen_model_identities.add(identity)
        try:
            collected_at = datetime.fromisoformat(item["collected_at"].replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"{provider} collected_at must be ISO-8601") from None
        if collected_at.tzinfo is None or collected_at.utcoffset() is None:
            raise ValueError(f"{provider} collected_at must include an explicit UTC offset")
        raw_uri = item.get("raw_response_uri")
        if raw_uri is not None:
            if not isinstance(raw_uri, str) or not raw_uri.strip():
                raise ValueError(f"{provider} raw_response_uri must be a non-empty URL when supplied")
            parsed_uri = urlparse(raw_uri)
            if parsed_uri.scheme not in ("http", "https") or not parsed_uri.netloc:
                raise ValueError(f"{provider} raw_response_uri must be an http(s) archive URL")

        answers_in = item.get("answers")
        if not isinstance(answers_in, list) or len(answers_in) != len(prompts):
            raise ValueError(f"{provider} must provide exactly four task responses")
        answers_by_id = {}
        seen_session_ids = set()
        for answer in answers_in:
            if not isinstance(answer, dict) or not isinstance(answer.get("id"), str):
                raise ValueError(f"{provider} answer records require a task id")
            task_id = answer["id"]
            if task_id not in prompts or task_id in answers_by_id:
                raise ValueError(f"{provider} has an unknown or duplicate task id: {task_id}")
            if answer.get("prompt_sha256") != prompts[task_id]["prompt_sha256"]:
                raise ValueError(f"{provider}/{task_id} prompt hash does not match canonical rendered prompt")
            session_id = answer.get("session_id")
            collected_at_task = answer.get("collected_at")
            if not isinstance(session_id, str) or not session_id.strip():
                raise ValueError(f"{provider}/{task_id} missing session_id")
            if session_id in seen_session_ids:
                raise ValueError(f"{provider} task sessions must be distinct; duplicate session_id: {session_id}")
            seen_session_ids.add(session_id)
            if not isinstance(collected_at_task, str) or not collected_at_task.strip():
                raise ValueError(f"{provider}/{task_id} missing collected_at")
            try:
                task_timestamp = datetime.fromisoformat(collected_at_task.replace("Z", "+00:00"))
            except ValueError:
                raise ValueError(f"{provider}/{task_id} collected_at must be ISO-8601") from None
            if task_timestamp.tzinfo is None or task_timestamp.utcoffset() is None:
                raise ValueError(f"{provider}/{task_id} collected_at must include an explicit UTC offset")
            raw = answer.get("raw_response")
            source = answer.get("source")
            if not isinstance(raw, str) or not isinstance(source, str):
                raise ValueError(f"{provider}/{task_id} requires string raw_response and source fields")
            _validate_source_grounding(provider, task_id, raw, source)
            answers_by_id[task_id] = {
                "id": task_id,
                "prompt_sha256": answer["prompt_sha256"],
                "session_id": session_id,
                "collected_at": collected_at_task,
                "raw_response": raw,
                "source": source,
            }
        if set(answers_by_id) != set(prompts):
            raise ValueError(f"{provider} must cover every canonical task exactly once")

        answers = []
        for task_id in prompts:
            answer = answers_by_id[task_id]
            raw_bytes = answer["raw_response"].encode("utf-8")
            relative = Path(provider) / f"{task_id}.txt"
            raw_files.append((relative, raw_bytes))
            archive_index["files"].append({
                "provider": provider,
                "task_id": task_id,
                "path": relative.as_posix(),
                "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                "bytes": len(raw_bytes),
                "session_id": answer["session_id"],
                "collected_at": answer["collected_at"],
            })
            answers.append({
                "id": task_id,
                "source": answer["source"],
                "prompt_sha256": answer["prompt_sha256"],
                "session_id": answer["session_id"],
                "collected_at": answer["collected_at"],
            })

        submissions.append({
            "submission_id": item.get("submission_id"),
            "provider": provider,
            "model": item.get("model"),
            "model_version": item.get("model_version"),
            "collected_at": item.get("collected_at"),
            "prompt_sha256": packet["prompt_template_sha256"],
            "raw_response_uri": item.get("raw_response_uri"),
            "task_set_sha256": packet["task_set_sha256"],
            "answers": answers,
        })

    if seen_providers != set(PROVIDER_ORDER):
        raise ValueError("input must include exactly one submission from each provider family")

    collection = {
        "protocol_version": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": packet["task_set_sha256"],
        "submissions": submissions,
    }
    baseline = manifest.get("baseline")
    if baseline is not None:
        result = {**collection, "baseline": baseline}
        score_v2.validate_bundle(result)
    else:
        result = {**collection, "status": "COLLECTED_PENDING_BASELINE"}

    # Write raw files only after the entire manifest has passed validation. This
    # prevents a rejected late submission from leaving a misleading partial archive.
    for relative, raw_bytes in raw_files:
        destination = archive_dir / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw_bytes)

    archive_index["files"].sort(key=lambda x: (x["provider"], x["task_id"]))
    return result, archive_index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="JSON manifest containing authentic model responses")
    parser.add_argument("--output", type=Path, default=Path("m2-v2-evidence-record.json"))
    parser.add_argument("--archive-dir", type=Path, default=None)
    args = parser.parse_args()

    archive_dir = args.archive_dir or args.output.with_suffix(".raw")
    manifest = _read_manifest(args.manifest)
    record, archive_index = build_evidence(manifest, archive_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    index_path = archive_dir / "archive-index.json"
    index_path.write_text(json.dumps(archive_index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    status = "VALIDATED_FOR_SCORING" if "baseline" in record else "COLLECTED_PENDING_BASELINE"
    print(json.dumps({
        "status": status,
        "record": str(args.output),
        "raw_archive_dir": str(archive_dir),
        "archive_index": str(index_path),
        "model_submissions": len(record["submissions"]),
        "task_responses": len(archive_index["files"]),
        "baseline": "validated" if "baseline" in record else "not supplied; scoring is blocked",
        "note": "No provider authentication or evidence upload is performed by this tool.",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
