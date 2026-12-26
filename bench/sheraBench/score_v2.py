"""SheraBench M2 v2 scorer using explicit, immutable task configuration.

The v2 rubric is passed into the shared scoring engine as call-local arguments.
No module globals are swapped, so v1 and v2 calls are safe to interleave.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
from . import score as engine

TASK_PATH = Path(__file__).with_name("tasks-v2.json")
TASKS = json.loads(TASK_PATH.read_text(encoding="utf-8"))
PROTOCOL_VERSION = "sherabench-m2-v2"

def task_set_sha256():
    return engine.task_set_sha256(TASKS)

def score_submission(submission, require_complete=True):
    return engine.score_submission(submission, require_complete=require_complete, tasks=TASKS)

def validate_bundle(bundle):
    return engine.validate_bundle(bundle, tasks=TASKS, protocol_version=PROTOCOL_VERSION, require_complete_answers=True)

def score_bundle(bundle):
    return engine.score_bundle(bundle, tasks=TASKS, protocol_version=PROTOCOL_VERSION)

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m bench.sheraBench.score_v2 evaluation_bundle.json")
    result = score_bundle(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["gate"] == "PASS" else 1)
