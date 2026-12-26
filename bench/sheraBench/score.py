"""Score independently collected Shera source submissions for M2.

Input JSON schema:
{
  "baseline_rate": 0.75,
  "answers": [{"id": "M2-001", "source": "realm ..."}]
}

Each source is parsed, type-checked, checked for required pact clauses, and
verified at its task tier. This module does not create or claim independent
LLM submissions or a Dafny-like baseline.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.parser.parser import parse
from src.checker.checker import check
from src.dsa.solver import verify_program

TASKS=json.loads((Path(__file__).resolve().parent/"tasks.json").read_text())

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

def score(submission):
    answers={x["id"]:x for x in submission.get("answers",[])}
    rows=[]
    for task in TASKS:
        answer=answers.get(task["id"],{})
        row={"id":task["id"],"correct":False,"missing":[],"parse":"NOT_RUN","typecheck":"NOT_RUN","verdict":"NOT_RUN"}
        source=answer.get("source")
        if not isinstance(source,str) or not source.strip():
            row["error"]="missing Shera source"; rows.append(row); continue
        try:
            program=parse(source)
            row["parse"]="PASS"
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
        required=set(task.get("required_asks",[])+task.get("required_vows",[]))
        row["missing"]=sorted(required-(actual_asks|actual_vows))
        reports=verify_program(program,task["tier"])
        row["verdict"]=reports[0].verdict if reports else "UNKNOWN"
        row["correct"]=not row["missing"] and row["verdict"]=="PROVEN"
        rows.append(row)
    total=len(rows); correct=sum(x["correct"] for x in rows)
    rate=correct/total if total else 0.0
    baseline=submission.get("baseline_rate")
    above=(rate>baseline) if isinstance(baseline,(int,float)) and not isinstance(baseline,bool) else None
    return {"correct":correct,"total":total,"rate":rate,"baseline_rate":baseline,"above_baseline":above,"rows":rows}

if __name__=="__main__":
    if len(sys.argv)!=2: raise SystemExit("usage: python bench/sheraBench/score.py submission.json")
    result=score(json.loads(Path(sys.argv[1]).read_text()))
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["correct"]==result["total"] else 1)
