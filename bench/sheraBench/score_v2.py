"""SheraBench M2 v2 scorer using explicit, immutable task configuration.

The v2 rubric is passed into the shared scoring engine as call-local arguments.
No module globals are swapped, so v1 and v2 calls are safe to interleave.
"""
from __future__ import annotations
import hashlib
import json
import re
import sys
from pathlib import Path
from . import score as engine

TASK_PATH = Path(__file__).with_name("tasks-v2.json")
TASKS = json.loads(TASK_PATH.read_text(encoding="utf-8"))
PROTOCOL_VERSION = "sherabench-m2-v2"
TEMPLATE_PATH = Path(__file__).with_name("prompt_template_v2.txt")


def task_set_sha256():
    return engine.task_set_sha256(TASKS)


def score_submission(submission, require_complete=True):
    return engine.score_submission(submission, require_complete=require_complete, tasks=TASKS)


def validate_bundle(bundle):
    submissions, baseline = engine.validate_bundle(
        bundle, tasks=TASKS, protocol_version=PROTOCOL_VERSION, require_complete_answers=True
    )
    # The submission-level digest identifies the checked-in prompt template.
    # Each answer carries the digest of its exact, task-rendered prompt bytes.
    template_digest = hashlib.sha256(TEMPLATE_PATH.read_bytes()).hexdigest()
    for submission in submissions:
        if submission["prompt_sha256"] != template_digest:
            raise ValueError("submission prompt_sha256 must match the checked-in v2 prompt template")
        for answer in submission["answers"]:
            prompt_digest = answer.get("prompt_sha256")
            if not isinstance(prompt_digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", prompt_digest):
                raise ValueError("each v2 answer requires a 64-character rendered prompt_sha256")
    return submissions, baseline


def score_bundle(bundle):
    # Enforce v2 completeness and per-task prompt provenance before scoring.
    validate_bundle(bundle)
    return engine.score_bundle(bundle, tasks=TASKS, protocol_version=PROTOCOL_VERSION)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m bench.sheraBench.score_v2 evaluation_bundle.json")
    result = score_bundle(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["gate"] == "PASS" else 1)
