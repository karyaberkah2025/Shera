"""SheraBench M2 v2 scorer with isolated, versioned task configuration.

The shared v1 engine is configured only for the duration of a scoring call and
restored afterwards. A lock prevents concurrent v1/v2 calls from mixing rubrics.
"""
from __future__ import annotations
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from . import score as engine

TASK_PATH = Path(__file__).with_name("tasks-v2.json")
TASKS = json.loads(TASK_PATH.read_text(encoding="utf-8"))
PROTOCOL_VERSION = "sherabench-m2-v2"
_ENGINE_LOCK = RLock()

@contextmanager
def _v2_engine():
    with _ENGINE_LOCK:
        previous_tasks = engine.TASKS
        previous_protocol = engine.PROTOCOL_VERSION
        try:
            engine.TASKS = TASKS
            engine.PROTOCOL_VERSION = PROTOCOL_VERSION
            yield
        finally:
            engine.TASKS = previous_tasks
            engine.PROTOCOL_VERSION = previous_protocol

def task_set_sha256():
    with _v2_engine():
        return engine.task_set_sha256()

def score_submission(submission, require_complete=True):
    with _v2_engine():
        return engine.score_submission(submission, require_complete=require_complete)

def validate_bundle(bundle):
    with _v2_engine():
        return engine.validate_bundle(bundle)

def score_bundle(bundle):
    with _v2_engine():
        return engine.score_bundle(bundle)

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m bench.sheraBench.score_v2 evaluation_bundle.json")
    result = score_bundle(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["gate"] == "PASS" else 1)
