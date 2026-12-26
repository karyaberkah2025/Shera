"""SheraBench M2 v2 scorer using the v1 engine with an immutable v2 task set."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from . import score as engine

TASK_PATH = Path(__file__).with_name("tasks-v2.json")
engine.TASKS = json.loads(TASK_PATH.read_text(encoding="utf-8"))
engine.PROTOCOL_VERSION = "sherabench-m2-v2"

task_set_sha256 = engine.task_set_sha256
score_submission = engine.score_submission
validate_bundle = engine.validate_bundle
score_bundle = engine.score_bundle

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python bench/sheraBench/score_v2.py evaluation_bundle.json")
    result = score_bundle(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["gate"] == "PASS" else 1)
