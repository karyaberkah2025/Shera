"""SheraBench M2 v2 scorer using explicit, immutable task configuration.

The v2 rubric is passed into the shared scoring engine as call-local arguments.
No module globals are swapped, so v1 and v2 calls are safe to interleave.
"""
from __future__ import annotations
import json
import sys
from datetime import datetime
from pathlib import Path
from . import score as engine

TASK_PATH = Path(__file__).with_name("tasks-v2.json")
TASKS = json.loads(TASK_PATH.read_text(encoding="utf-8"))
PROTOCOL_VERSION = "sherabench-m2-v2"
TEMPLATE_PATH = Path(__file__).with_name("prompt_template_v2.txt")
EXPECTED_MODEL_COUNT = 5
EXPECTED_PROVIDER_FAMILIES = {"xai", "deepseek", "alibaba", "anthropic", "google"}


def task_set_sha256():
    return engine.task_set_sha256(TASKS)


def score_submission(submission, require_complete=True):
    return engine.score_submission(submission, require_complete=require_complete, tasks=TASKS)


def _validate_task_session_provenance(submission):
    seen_session_ids = set()
    for answer in submission["answers"]:
        task_id = answer["id"]
        session_id = answer.get("session_id")
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError(f"{submission['provider']}/{task_id} missing session_id")
        if session_id in seen_session_ids:
            raise ValueError(
                f"{submission['provider']} task sessions must be distinct; duplicate session_id: {session_id}"
            )
        seen_session_ids.add(session_id)

        collected_at = answer.get("collected_at")
        if not isinstance(collected_at, str) or not collected_at.strip():
            raise ValueError(f"{submission['provider']}/{task_id} missing collected_at")
        try:
            parsed = datetime.fromisoformat(collected_at.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"{submission['provider']}/{task_id} collected_at must be ISO-8601") from None
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                f"{submission['provider']}/{task_id} collected_at must include an explicit UTC offset"
            )


def validate_bundle(bundle):
    submissions, baseline = engine.validate_bundle(
        bundle, tasks=TASKS, protocol_version=PROTOCOL_VERSION, require_complete_answers=True
    )
    if len(submissions) != EXPECTED_MODEL_COUNT:
        raise ValueError(f"M2 v2 requires exactly {EXPECTED_MODEL_COUNT} independent model submissions")
    # Import lazily to avoid collect_v2 <-> score_v2 import initialization cycles.
    from .collect_v2 import build_packet
    packet = build_packet()
    template_digest = packet["prompt_template_sha256"]
    expected_prompt_digests = {
        item["task_id"]: item["prompt_sha256"] for item in packet["prompts"]
    }
    observed_providers = {submission["provider"].strip().casefold() for submission in submissions}
    if observed_providers != EXPECTED_PROVIDER_FAMILIES:
        raise ValueError(
            "M2 v2 requires one submission from each provider family: "
            + ", ".join(sorted(EXPECTED_PROVIDER_FAMILIES))
        )
    for submission in submissions:
        _validate_task_session_provenance(submission)
        if submission["prompt_sha256"] != template_digest:
            raise ValueError("submission prompt_sha256 must match the checked-in v2 prompt template")
        for answer in submission["answers"]:
            expected = expected_prompt_digests.get(answer["id"])
            if answer.get("prompt_sha256") != expected:
                raise ValueError(
                    f"answer prompt_sha256 does not match canonical rendered prompt for {answer['id']}"
                )
    return submissions, baseline


def score_bundle(bundle):
    # Enforce exact five-model coverage and canonical prompt provenance before scoring.
    validate_bundle(bundle)
    return engine.score_bundle(bundle, tasks=TASKS, protocol_version=PROTOCOL_VERSION)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m bench.sheraBench.score_v2 evaluation_bundle.json")
    result = score_bundle(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["gate"] == "PASS" else 1)
