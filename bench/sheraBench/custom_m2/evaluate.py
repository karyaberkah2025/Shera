"""Evaluate owner-supplied custom M2 pact-only responses against Shera itself."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from src.parser.parser import parse
from src.checker.checker import check
from src.dsa.solver import verify_program
from src.mutate.mutate import mutation_report

FIXTURE = Path(__file__).with_name("responses.json")

def canon(e):
    if e.kind in ("ident","number","text","bool","result","old"):
        return str(e.value) if e.value is not None else "result"
    if e.kind == "binary":
        return f"{canon(e.children[0])} {e.value} {canon(e.children[1])}"
    if e.kind == "unary":
        return f"{e.value}{canon(e.children[0])}"
    if e.kind == "member":
        return f"{canon(e.children[0])}.{e.value}"
    return e.kind

def conjuncts(e):
    if e.kind == "binary" and e.value == "&&":
        return conjuncts(e.children[0]) + conjuncts(e.children[1])
    return [canon(e)]

def make_source(task, pact):
    body = task["body"]
    expected_body_hash = task.get("body_sha256")
    actual_body_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()
    if not isinstance(expected_body_hash, str) or actual_body_hash != expected_body_hash:
        raise ValueError(f"{task.get('id', '<unknown>')} fixed task body hash mismatch")
    params = ", ".join(f"{n} ~ {t}" for n, t in task["parameters"])
    return ("realm custom_m2\n"
            f"act {task['name']} [{params}] give {task['return_type']}\n"
            f"    {pact.strip()}\n"
            "{\n    " + body + "\n}\n")

def evaluate(task, pact):
    row = {"parse":"NOT_RUN","typecheck":"NOT_RUN","required_contracts":"NOT_RUN",
           "dsa":"NOT_RUN","correct":False,"missing":[]}
    # A changed fixed body is a protocol-integrity error, not a model parse failure.
    source = make_source(task, pact)
    try:
        program = parse(source)
        row["parse"] = "PASS"
    except Exception as exc:
        row["parse"] = "FAIL"; row["error"] = str(exc); return row
    checked = check(program)
    if checked.errors:
        row["typecheck"] = "FAIL"; row["error"] = "; ".join(checked.errors); return row
    row["typecheck"] = "PASS"
    if len(program.acts) != 1:
        row["error"] = "expected exactly one act"; return row
    act = program.acts[0]
    asks = {canon(x) for x in act.asks}
    vows = {part for x in act.vows for part in conjuncts(x)}
    required = set(task["required_asks"] + task["required_vows"])
    row["missing"] = sorted(required - (asks | vows))
    row["required_contracts"] = "PASS" if not row["missing"] else "FAIL"
    try:
        reports = verify_program(program, 2)
        report = reports[0] if reports else None
        row["dsa"] = report.verdict if report else "UNKNOWN"
        row["counter_example"] = report.counter_example or {} if report else {}
    except Exception as exc:
        row["dsa"] = "ERROR"; row["dsa_error"] = str(exc)

    try:
        mutation = mutation_report(program, act, 2)
        row["mutation_score"] = mutation["score"]
        row["mutation_killed"] = mutation["killed"]
        row["mutation_survived_spec_gap"] = mutation["survived_spec_gap"]
    except Exception as exc:
        row["mutation_score"] = None
        row["mutation_error"] = str(exc)

    row["correct"] = (not row["missing"] and row["dsa"] == "PROVEN")
    row["qualified"] = (
        row["correct"]
        and row.get("mutation_score") is not None
        and row["mutation_score"] >= 0.8
    )
    return row

def run():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    output = {"protocol":"shera-custom-m2-observation-v1",
              "evidence_status":"DIAGNOSTIC_ONLY_METADATA_INCOMPLETE",
              "models":[],"reference_baseline":{}}
    for model in data["models"]:
        results=[]
        for task, answer in zip(data["tasks"], model["answers"]):
            results.append({"task_id":task["id"], **evaluate(task, answer)})
        output["models"].append({"provider":model["provider"],"model":model["model"],
                                 "model_version":model["model_version"],
                                 "collected_at":model["collected_at"],
                                 "correct":sum(x["correct"] for x in results),
                                 "qualified":sum(x.get("qualified", False) for x in results),
                                 "total":len(results),"results":results})
    baseline=[]
    for task, answer in zip(data["tasks"], data["reference_baseline"]["answers"]):
        baseline.append({"task_id":task["id"], **evaluate(task, answer)})
    output["reference_baseline"]={"kind":data["reference_baseline"]["kind"],
                                  "correct":sum(x["correct"] for x in baseline),
                                  "total":len(baseline),"results":baseline}
    return output

if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
