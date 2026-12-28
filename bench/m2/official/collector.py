"""Paired Shera-vs-Dafny-like contract-syntax M2 collection.
Baseline is a controlled syntax comparator, never a Dafny toolchain comparison.
Both arms use the same Shera parser, typechecker, DSA, ask-skip, and mutation scorer.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path
from typing import Any
from bench.sheraBench import official_m2

PROVIDERS=("anthropic","google","deepseek","xai","alibaba")
ARMS=("shera","baseline")
PROTOCOL="qwen-official-m2-body-locked-pact-only-paired-syntax-v0.1"
TASK_MARKER=re.compile(r"^# task: ([a-z0-9_]+)\s*$")
REQUIRES=re.compile(r"^(\s*)requires\b(.*)$")
ENSURES=re.compile(r"^(\s*)ensures\b(.*)$")

class InvalidEvidence(ValueError): pass
def sha256_bytes(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def sha256_file(path: Path) -> str: return sha256_bytes(path.read_bytes())

def official_tasks(root: Path) -> list[dict[str,Any]]:
    pack_path=root/"bench/sheraBench/tasks.json"; manifest_path=root/"bench/sheraBench/official_m2/manifest.json"
    if not pack_path.exists() or not manifest_path.exists(): raise InvalidEvidence("canonical Qwen task pack or manifest missing")
    pack=json.loads(pack_path.read_text(encoding="utf-8")); manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    canonical=json.dumps(pack,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
    if sha256_bytes(canonical)!=manifest.get("source_artifact_sha256"): raise InvalidEvidence("canonical task-set digest mismatch")
    expected=["max2","min2","absx","clamp10","inc8_safe","diskon","fee","signx","pick100","add8_safe"]
    if [t.get("id") for t in pack.get("tasks",[])]!=expected: raise InvalidEvidence("canonical task IDs/order mismatch")
    for task in pack["tasks"]:
        if hashlib.sha3_256(task["body"].encode("utf-8")).hexdigest()!=manifest.get("body_hashes",{}).get(task["id"]):
            raise InvalidEvidence(f"{task['id']}: fixed body hash mismatch")
    return pack["tasks"]

def split_batch(raw: str, expected_ids: list[str]) -> dict[str,str]:
    sections=[]; current=None; lines=[]
    for line in raw.splitlines():
        match=TASK_MARKER.fullmatch(line.strip())
        if match:
            if current is not None: sections.append((current,lines))
            current,lines=match.group(1),[]
        elif current is None:
            if line.strip(): raise InvalidEvidence("non-empty content before first task marker")
        else: lines.append(line)
    if current is not None: sections.append((current,lines))
    ids=[x[0] for x in sections]
    if len(ids)!=len(expected_ids) or set(ids)!=set(expected_ids) or len(set(ids))!=len(ids):
        missing=sorted(set(expected_ids)-set(ids)); extra=sorted(set(ids)-set(expected_ids))
        duplicate=sorted({x for x in ids if ids.count(x)>1})
        raise InvalidEvidence(f"each official task exactly once required; missing={missing}, extra={extra}, duplicates={duplicate}")
    return {task_id:"\n".join(content).strip("\n") for task_id,content in sections}

def extract_shera_pact(section: str) -> str:
    lines=section.splitlines()
    first=next((i for i,line in enumerate(lines) if line.strip()),None)
    if first is None or lines[first].strip()!="pact": return "pact\n"+section
    return "\n".join(["pact"]+lines[first+1:])

def transpile_baseline(section: str) -> str:
    converted=[]
    for line in section.splitlines():
        match=REQUIRES.match(line)
        if match: line=match.group(1)+"ask"+match.group(2)
        else:
            match=ENSURES.match(line)
            if match: line=match.group(1)+"vow"+match.group(2)
        line=line.replace("==>","implies")
        line=re.sub(r"\br\b","result",line)
        converted.append(line)
    return "pact\n"+"\n".join(converted)

def score_one(task: dict[str,Any], pact: str) -> dict[str,Any]:
    """Parse/typecheck in-process, then isolate native DSA/mutation evaluation from CI."""
    try:
        source=official_m2.make_source(task,pact)
        program=official_m2.parse(source)
    except Exception as exc:
        return {"task":task["id"],"parse":"FAIL","typecheck":"NOT_REACHED","verdict":"UNKNOWN",
                "mutation":None,"qualified":False,"failure_stage":"PARSE",
                "error":f"{type(exc).__name__}: {exc}"}
    try:
        checked=official_m2.check(program)
    except Exception as exc:
        return {"task":task["id"],"parse":"PASS","typecheck":"FAIL","verdict":"UNKNOWN",
                "mutation":None,"qualified":False,"failure_stage":"TYPECHECK",
                "error":f"{type(exc).__name__}: {exc}"}
    if checked.errors:
        return {"task":task["id"],"parse":"PASS","typecheck":"FAIL","verdict":"UNKNOWN",
                "mutation":None,"qualified":False,"failure_stage":"TYPECHECK","errors":checked.errors}
    child = (
        "import json, sys; "
        "from bench.sheraBench import official_m2; "
        "p=json.load(sys.stdin); "
        "print(json.dumps(official_m2.score_pact(p['task'], p['pact']), ensure_ascii=False))"
    )
    try:
        completed = subprocess.run(
            [sys.executable, "-c", child],
            input=json.dumps({"task": task, "pact": pact}, ensure_ascii=False),
            text=True, capture_output=True, timeout=30,
            cwd=Path(__file__).resolve().parents[2],
        )
    except subprocess.TimeoutExpired:
        return {"task":task["id"],"parse":"PASS","typecheck":"PASS","verdict":"UNKNOWN",
                "mutation":None,"qualified":False,"failure_stage":"ISOLATED_SCORER_TIMEOUT",
                "error":"official scorer subprocess exceeded 30 seconds"}
    except OSError as exc:
        return {"task":task["id"],"parse":"PASS","typecheck":"PASS","verdict":"UNKNOWN",
                "mutation":None,"qualified":False,"failure_stage":"ISOLATED_SCORER_START",
                "error":f"{type(exc).__name__}: {exc}"}
    if completed.returncode != 0:
        detail=(completed.stderr or completed.stdout or "").strip()
        return {"task":task["id"],"parse":"PASS","typecheck":"PASS","verdict":"UNKNOWN",
                "mutation":None,"qualified":False,"failure_stage":"ISOLATED_SCORER_PROCESS",
                "error":f"scorer subprocess exit {completed.returncode}: {detail[-3000:]}"}
    try:
        row=json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        return {"task":task["id"],"parse":"PASS","typecheck":"PASS","verdict":"UNKNOWN",
                "mutation":None,"qualified":False,"failure_stage":"ISOLATED_SCORER_OUTPUT",
                "error":f"scorer returned invalid JSON: {exc}; stdout={completed.stdout[-1000:]!r}"}
    row["qualified"]=bool(row.get("verdict")=="PROVEN" and isinstance(row.get("mutation"),dict)
        and row["mutation"].get("score") is not None and row["mutation"]["score"]>=0.8
        and row["mutation"].get("untestable",0)==0)
    return row

def score_arm(tasks: list[dict[str,Any]], sections: dict[str,str], arm: str) -> dict[str,Any]:
    rows=[]
    for task in tasks:
        pact=extract_shera_pact(sections[task["id"]]) if arm=="shera" else transpile_baseline(sections[task["id"]])
        rows.append(score_one(task,pact))
    qualified=sum(bool(row["qualified"]) for row in rows)
    return {"arm":arm,"qualified":qualified,"total":len(rows),"rate":qualified/len(rows),"tasks":rows}

def render_markdown(report: dict[str,Any]) -> str:
    lines=["# Official M2 paired syntax experiment","",f"Status: {report['status']}",
        f"Gate: {report.get('gate','NOT_EVALUATED')}",f"Task-set SHA-256: {report.get('task_set_sha256')}",
        "","| Task | Shera qualified | Baseline qualified | Paired models |","|---|---:|---:|---:|"]
    for row in report.get("per_task",[]):
        lines.append(f"| {row['task']} | {row['shera_qualified']}/{row['models']} | {row['baseline_qualified']}/{row['models']} | {row['paired_models']} |")
    lines.extend(["","| Arm | Qualified | Total | Rate |","|---|---:|---:|---:|",
        f"| Shera | {report.get('shera_qualified',0)} | {report.get('total',0)} | {report.get('shera_rate',0):.1%} |",
        f"| Baseline | {report.get('baseline_qualified',0)} | {report.get('total',0)} | {report.get('baseline_rate',0):.1%} |",
        "","Baseline is a controlled Dafny-like syntax comparator, not a Dafny toolchain.",
        "Both arms use the same Shera parser, typechecker, DSA verifier, and bounded mutation evaluator."])
    return "\n".join(lines)+"\n"

def evaluate_collection(root: Path|str) -> dict[str,Any]:
    root=Path(root); raw_root=root/"bench/m2/official/raw"
    required=[raw_root/provider/f"{arm}.txt" for provider in PROVIDERS for arm in ARMS]
    present=[path for path in required if path.is_file()]
    if not present:
        return {"status":"NOT_RUN","protocol":PROTOCOL,"reason":"No official raw files; no result inferred.","required_raw_files":len(required)}
    missing=[str(path.relative_to(root)) for path in required if not path.is_file()]
    if missing: raise InvalidEvidence(f"incomplete paired collection; missing raw files: {missing}")
    tasks=official_tasks(root); task_ids=[t["id"] for t in tasks]
    prompts={arm:root/"bench/m2/official/prompts"/f"{arm}.txt" for arm in ARMS}
    missing_prompts=[str(p.relative_to(root)) for p in prompts.values() if not p.is_file()]
    if missing_prompts: raise InvalidEvidence(f"prompt templates missing: {missing_prompts}")
    prompt_hashes={arm:sha256_file(path) for arm,path in prompts.items()}
    per_task={tid:{"task":tid,"shera_qualified":0,"baseline_qualified":0,"models":0,"paired_models":0} for tid in task_ids}
    provider_reports=[]; totals={"shera":0,"baseline":0,"total":len(PROVIDERS)*len(tasks)}
    for provider in PROVIDERS:
        arms={}; provenance={}
        for arm in ARMS:
            path=raw_root/provider/f"{arm}.txt"; raw_bytes=path.read_bytes()
            try: raw_text=raw_bytes.decode("utf-8")
            except UnicodeDecodeError as exc: raise InvalidEvidence(f"{path.relative_to(root)} is not UTF-8") from exc
            sections=split_batch(raw_text,task_ids); arms[arm]=score_arm(tasks,sections,arm)
            provenance[arm]={"raw_path":str(path.relative_to(root)),"raw_sha256":sha256_bytes(raw_bytes),
                "prompt_sha256":prompt_hashes[arm]}
            totals[arm]+=arms[arm]["qualified"]
        for i,tid in enumerate(task_ids):
            s=bool(arms["shera"]["tasks"][i]["qualified"]); b=bool(arms["baseline"]["tasks"][i]["qualified"])
            row=per_task[tid]; row["models"]+=1; row["shera_qualified"]+=int(s)
            row["baseline_qualified"]+=int(b); row["paired_models"]+=int(s and b)
        provider_reports.append({"provider":provider,"arms":arms,"provenance":provenance})
    total=totals["total"]; sr=totals["shera"]/total; br=totals["baseline"]/total
    manifest=json.loads((root/"bench/sheraBench/official_m2/manifest.json").read_text(encoding="utf-8"))
    return {"status":"MEASURED","protocol":PROTOCOL,"task_set_sha256":manifest["source_artifact_sha256"],
        "pre_registered_providers":list(PROVIDERS),"providers":provider_reports,"per_task":list(per_task.values()),
        "shera_qualified":totals["shera"],"baseline_qualified":totals["baseline"],"total":total,
        "shera_rate":sr,"baseline_rate":br,"comparison":"Shera strict superiority over controlled Dafny-like syntax baseline",
        "gate":"PASS" if sr>br else "FAIL","comparison_status":"COMPLETE"}

def main() -> int:
    import argparse
    parser=argparse.ArgumentParser(description="Score paired official Shera M2 syntax collection")
    parser.add_argument("--output-dir",default="bench/m2/official/out")
    args=parser.parse_args(); root=Path(__file__).resolve().parents[3]; output=root/args.output_dir
    output.mkdir(parents=True,exist_ok=True)
    try: report=evaluate_collection(root)
    except InvalidEvidence as exc: report={"status":"INVALID_EVIDENCE","protocol":PROTOCOL,"reason":str(exc)}
    (output/"ledger.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    (output/"paired-table.md").write_text(render_markdown(report),encoding="utf-8")
    summary={"status":report["status"],"gate":report.get("gate"),"reason":report.get("reason")}
    if report.get("status")=="MEASURED":
        summary.update({"shera_qualified":report.get("shera_qualified"),"baseline_qualified":report.get("baseline_qualified"),
                        "total":report.get("total"),"shera_rate":report.get("shera_rate"),"baseline_rate":report.get("baseline_rate")})
    print(json.dumps(summary,ensure_ascii=False))
    # A measured product-gate FAIL is a valid experimental result, not a CI execution failure.
    return 0 if report["status"] in ("NOT_RUN","MEASURED") else 2

if __name__=="__main__": raise SystemExit(main())
