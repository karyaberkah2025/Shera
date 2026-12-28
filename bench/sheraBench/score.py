"""Auditable M2 evaluation for independently collected SheraBench submissions.

A benchmark result is evidence only when source, model provenance, raw response
archive, exact task-set digest, and an independently measured comparator record
are supplied. This module never invents submissions or baseline scores.
"""
from __future__ import annotations
import hashlib, json, re, sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[2]
TASK_PATH=Path(__file__).resolve().parent/"tasks-v1-diagnostic.json"
PROTOCOL_VERSION="sherabench-m2-v1"
TASKS=json.loads(TASK_PATH.read_text(encoding="utf-8"))

def task_set_sha256(tasks=None):
    tasks = TASKS if tasks is None else tasks
    raw=json.dumps(tasks,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def _is_evidence_uri(value):
    if not isinstance(value,str): return False
    parsed=urlparse(value)
    return parsed.scheme in ("https","http") and bool(parsed.netloc)

def canonical(expr):
    k=expr.kind
    if k in ("ident","number","text","bool","result","old"):
        return str(expr.value) if expr.value is not None else "result"
    if k=="binary": return f"{canonical(expr.children[0])} {expr.value} {canonical(expr.children[1])}"
    if k=="unary": return f"{expr.value}{canonical(expr.children[0])}"
    if k=="member": return f"{canonical(expr.children[0])}.{expr.value}"
    return k

def conjuncts(expr):
    if expr.kind=="binary" and expr.value=="&&":
        return conjuncts(expr.children[0])+conjuncts(expr.children[1])
    return [canonical(expr)]

def score_submission(submission, require_complete=True, tasks=None):
    tasks = TASKS if tasks is None else tasks
    from src.parser.parser import parse
    from src.checker.checker import check
    from src.dsa.solver import verify_program
    answers=submission.get("answers",[])
    if not isinstance(answers,list): raise ValueError("answers must be an array")
    answer_ids=[x.get("id") for x in answers if isinstance(x,dict)]
    if len(answer_ids)!=len(answers): raise ValueError("each answer must be an object")
    if len(answer_ids)!=len(set(answer_ids)): raise ValueError("duplicate task answer IDs")
    expected_ids={t["id"] for t in tasks}
    extra=set(answer_ids)-expected_ids
    missing=expected_ids-set(answer_ids)
    if extra or (require_complete and missing):
        raise ValueError(f"answer IDs must match task set; missing={sorted(missing)}, extra={sorted(extra)}")
    by_id={x["id"]:x for x in answers}
    rows=[]
    for task in tasks:
        answer=by_id.get(task["id"],{})
        row={"id":task["id"],"correct":False,"missing":[],"missing_asks":[],"missing_vows":[],"parse":"NOT_RUN","typecheck":"NOT_RUN","verdict":"NOT_RUN"}
        source=answer.get("source")
        if not isinstance(source,str) or not source.strip():
            row["error"]="missing Shera source"; rows.append(row); continue
        try:
            program=parse(source); row["parse"]="PASS"
        except Exception as exc:
            row["error"]=f"parse: {exc}"; rows.append(row); continue
        checked=check(program)
        if checked.errors:
            row["typecheck"]="FAIL"; row["error"]="; ".join(checked.errors); rows.append(row); continue
        row["typecheck"]="PASS"
        if len(program.acts)!=1:
            row["error"]="submission must contain exactly one act"; rows.append(row); continue
        act=program.acts[0]
        actual_asks={canonical(x) for x in act.asks}
        actual_vows={part for x in act.vows for part in conjuncts(x)}
        required_asks=set(task.get("required_asks",[]))
        required_vows=set(task.get("required_vows",[]))
        # Preconditions and postconditions are different contract directions.
        # A vow cannot satisfy a required ask: asks restrict accepted inputs,
        # while vows promise outputs for every input admitted by those asks.
        row["missing_asks"]=sorted(required_asks-actual_asks)
        row["missing_vows"]=sorted(required_vows-actual_vows)
        row["missing"]=sorted(set(row["missing_asks"]+row["missing_vows"]))
        reports=verify_program(program,task["tier"])
        verification=reports[0] if reports else None
        row["verdict"]=verification.verdict if verification else "UNKNOWN"
        # Preserve the solver's actual obligation and counterexample in the
        # benchmark result. A bare PROVEN/BREACH label is insufficient for audit.
        row["dsa_evidence"]=(
            {
                "verdict": verification.verdict,
                "obligation": verification.obligation,
                "counter_example": verification.counter_example,
                "explanation": verification.explanation,
                "solver": verification.solver,
            }
            if verification else
            {"verdict": "UNKNOWN", "obligation": None, "counter_example": None,
             "explanation": "DSA returned no verification report", "solver": None}
        )
        row["correct"]=not row["missing"] and row["verdict"]=="PROVEN"
        rows.append(row)
    total=len(rows); correct=sum(x["correct"] for x in rows)
    return {"correct":correct,"total":total,"rate":correct/total if total else 0.0,"rows":rows}

def score(submission):
    """Backward-compatible single-submission scorer; never establishes M2/G4."""
    result=score_submission(submission,require_complete=False)
    return {**result,"baseline_rate":None,"above_baseline":None}

def _require_aware_timestamp(value, field):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit UTC offset")


def validate_bundle(bundle, tasks=None, protocol_version=None, require_complete_answers=False):
    tasks = TASKS if tasks is None else tasks
    protocol_version = PROTOCOL_VERSION if protocol_version is None else protocol_version
    if not isinstance(bundle, dict):
        raise ValueError("evaluation bundle must be an object")
    if bundle.get("protocol_version") != protocol_version:
        raise ValueError("unsupported or missing protocol_version")
    digest = task_set_sha256(tasks)
    if bundle.get("task_set_sha256") != digest:
        raise ValueError("task_set_sha256 does not match the checked-in task set")
    submissions = bundle.get("submissions")
    if not isinstance(submissions, list) or len(submissions) < 3:
        raise ValueError("at least three independently collected model submissions are required")
    seen_identities, seen_submission_ids = set(), set()
    expected_ids = {task["id"] for task in tasks}
    for item in submissions:
        if not isinstance(item, dict):
            raise ValueError("submission records must be objects")
        for field in ("submission_id", "provider", "model", "model_version", "collected_at", "prompt_sha256", "raw_response_uri"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"submission missing {field}")
        if item["submission_id"] in seen_submission_ids:
            raise ValueError("duplicate submission_id")
        seen_submission_ids.add(item["submission_id"])
        if not re.fullmatch(r"[0-9a-fA-F]{64}", item["prompt_sha256"]):
            raise ValueError("prompt_sha256 must be a 64-character SHA-256 hex digest")
        _require_aware_timestamp(item["collected_at"], "collected_at")
        if not isinstance(item.get("answers"), list):
            raise ValueError("submission answers must be an array")
        answer_ids = []
        for answer in item["answers"]:
            if not isinstance(answer, dict) or not isinstance(answer.get("id"), str):
                raise ValueError("each answer must be an object with a string task id")
            # Empty source explicitly records a refusal, malformed response, or extraction failure.
            # It remains a task-level failure in score_submission and stays in the denominator.
            if not isinstance(answer.get("source"), str):
                raise ValueError("each answer source must be a string; use empty string for no usable source")
            answer_ids.append(answer["id"])
        if len(answer_ids) != len(set(answer_ids)):
            raise ValueError("duplicate task answer IDs")
        if require_complete_answers and (set(answer_ids) != expected_ids or len(answer_ids) != len(expected_ids)):
            raise ValueError("submission answers must cover each task exactly once")
        if not _is_evidence_uri(item["raw_response_uri"]):
            raise ValueError("raw_response_uri must be an http(s) evidence URL")
        identity = (item["provider"].casefold(), item["model"].casefold(), item["model_version"].casefold())
        if identity in seen_identities:
            raise ValueError("duplicate provider/model/version submission; require distinct model systems")
        seen_identities.add(identity)
        if item.get("task_set_sha256") != digest:
            raise ValueError("submission task_set_sha256 mismatch")
    baseline = bundle.get("baseline")
    if not isinstance(baseline, dict):
        raise ValueError("independently measured baseline record is required")
    for field in ("system", "version", "method", "evaluated_by", "evaluated_at", "evidence_uri"):
        if not isinstance(baseline.get(field), str) or not baseline[field].strip():
            raise ValueError(f"baseline missing {field}")
    _require_aware_timestamp(baseline["evaluated_at"], "evaluated_at")
    if not _is_evidence_uri(baseline["evidence_uri"]):
        raise ValueError("baseline evidence_uri must be an http(s) evidence URL")
    if baseline.get("protocol_version") != protocol_version or baseline.get("task_set_sha256") != digest:
        raise ValueError("baseline must use the identical protocol version and task-set digest")
    task_results = baseline.get("task_results")
    if not isinstance(task_results, list) or any(not isinstance(x, dict) for x in task_results):
        raise ValueError("baseline task_results must contain one result per task")
    result_ids = [x.get("id") for x in task_results]
    if any(not isinstance(task_id, str) for task_id in result_ids):
        raise ValueError("baseline task result IDs must be strings")
    if len(result_ids) != len(tasks) or len(result_ids) != len(set(result_ids)) or set(result_ids) != expected_ids:
        raise ValueError("baseline task_results must cover each task exactly once")
    if any(not isinstance(x.get("correct"), bool) for x in task_results):
        raise ValueError("each baseline task result requires a boolean correct value")
    measured_correct = sum(1 for x in task_results if x["correct"])
    if baseline.get("correct") != measured_correct or baseline.get("total") != len(tasks):
        raise ValueError("baseline aggregate counts do not match task_results")
    return submissions, baseline

def score_bundle(bundle, tasks=None, protocol_version=None):
    tasks = TASKS if tasks is None else tasks
    protocol_version = PROTOCOL_VERSION if protocol_version is None else protocol_version
    submissions,baseline=validate_bundle(bundle, tasks=tasks, protocol_version=protocol_version)
    rows=[]
    for item in submissions:
        result=score_submission(item, tasks=tasks)
        rows.append({"submission_id":item["submission_id"],"provider":item["provider"],"model":item["model"],
                     "model_version":item["model_version"],**result})
    baseline_rate=baseline["correct"]/baseline["total"]
    aggregate=sum(x["correct"] for x in rows)/sum(x["total"] for x in rows)
    return {"status":"MEASURED","protocol_version":protocol_version,"task_set_sha256":task_set_sha256(tasks),
            "independent_submissions":len(rows),"submissions":rows,"aggregate_correct":sum(x["correct"] for x in rows),
            "aggregate_total":sum(x["total"] for x in rows),"rate":aggregate,
            "baseline":{"system":baseline["system"],"version":baseline["version"],"correct":baseline["correct"],
                        "total":baseline["total"],"rate":baseline_rate,"evidence_uri":baseline["evidence_uri"]},
            "above_baseline":aggregate>baseline_rate,
            "gate":"PASS" if aggregate>baseline_rate else "FAIL"}

if __name__=="__main__":
    if len(sys.argv)!=2: raise SystemExit("usage: python bench/sheraBench/score.py evaluation_bundle.json")
    result=score_bundle(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["gate"]=="PASS" else 1)
