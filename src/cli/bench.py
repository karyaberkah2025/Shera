from __future__ import annotations
import json
import tempfile
from pathlib import Path
from src.parser.parser import parse
from src.dsa.solver import verify_program, solver_version
from src.cache.essence import essence_hash
from src.cache.proof_cache import ProofCache
from src.cli.main import verify_with_cache
from src.mutate.mutate import mutation_report
from src.ledger.ledger import Ledger, collect_entries
from bench.sheraBench.score import score as score_sherabench

ROOT=Path(__file__).resolve().parents[2]

def load(path): return parse(Path(path).read_text(encoding="utf-8"))

def run_benchmarks():
    out={"spec_version":"0.1.0","metrics":{},"gate_status":"PASS"}
    # M1: contract mutation score on the shipped weak/strong fixtures.
    mut_paths=[ROOT/"tests"/"golden"/"clamp_strong.sx",ROOT/"tests"/"golden"/"diskon_strong.sx",
               ROOT/"tests"/"golden"/"max_ok.sx",ROOT/"tests"/"golden"/"safe_div_fixed.sx",
               ROOT/"tests"/"golden"/"inc_safe.sx"]
    m1=[]
    for path in mut_paths:
        if path.exists():
            p=load(path)
            for a in p.acts: m1.append(mutation_report(p,a,2))
    killed=sum(x["killed"] for x in m1); gap=sum(x["survived_spec_gap"] for x in m1)
    m1score=killed/(killed+gap) if killed+gap else None
    out["metrics"]["M1"]={"status":"MEASURED" if m1score is not None else "NO_DATA","score":m1score,"killed":killed,"survived_spec_gap":gap,"target":0.8,"gate":"PASS" if m1score is not None and m1score>=0.8 else "FAIL","suite":"strong golden contracts; weak pact examples are measured separately in mutation tests"}
    if out["metrics"]["M1"]["gate"]!="PASS": out["gate_status"]="FAIL"
    # M2: the task set and scorer exist, but no independent LLM submission is fabricated.
    tasks=ROOT/"bench"/"sheraBench"/"tasks.json"; submissions=ROOT/"bench"/"sheraBench"/"submissions.json"
    m2={"status":"NOT_RUN","tasks":len(json.loads(tasks.read_text())) if tasks.exists() else 0,"scorer":"bench/sheraBench/score.py","reason":"no independently collected LLM source submissions or Dafny-like baseline rate"}
    if submissions.exists():
        scored=score_sherabench(json.loads(submissions.read_text()))
        m2={"status":"MEASURED_PENDING_BASELINE" if scored["above_baseline"] is None else "MEASURED",
            "correct":scored["correct"],"total":scored["total"],"rate":scored["rate"],
            "baseline_rate":scored["baseline_rate"],"above_baseline":scored["above_baseline"],
            "rows":scored["rows"],"gate":"INCOMPLETE" if scored["above_baseline"] is None else ("PASS" if scored["above_baseline"] else "FAIL")}
        if m2["gate"]=="FAIL": out["gate_status"]="FAIL"
        elif m2["gate"]=="INCOMPLETE" and out["gate_status"]=="PASS": out["gate_status"]="INCOMPLETE"
    out["metrics"]["M2"]=m2
    if m2.get("status")=="NOT_RUN" or m2.get("gate")=="INCOMPLETE":
        if out["gate_status"]=="PASS": out["gate_status"]="INCOMPLETE"
    # M3: edit real Shera source, reparse it, and verify all acts through the real proof cache.
    def fixture_source(changed_indices):
        lines=["realm bench.incremental"]
        for i in range(200):
            base_delta=i+11
            delta=base_delta+10000 if i in changed_indices else base_delta
            lines.extend([f"act f{i:03d} [x ~ Int] give Int", "    pact", f"        vow result == x + {delta}", "{", f"    give x + {delta}", "}", ""])
        return "\n".join(lines)
    with tempfile.TemporaryDirectory(prefix="shera-m3-one-") as tmp_one, tempfile.TemporaryDirectory(prefix="shera-m3-six-") as tmp_six:
        cache_one=ProofCache(Path(tmp_one)/"proofs.json")
        baseline_one=parse(fixture_source(set()))
        base_one_reports,base_one_hits=verify_with_cache(baseline_one,2,cache_one)
        one_percent=parse(fixture_source({0,1}))
        one_reports,one_hits=verify_with_cache(one_percent,2,cache_one)
        cache_six=ProofCache(Path(tmp_six)/"proofs.json")
        baseline_six=parse(fixture_source(set()))
        base_six_reports,base_six_hits=verify_with_cache(baseline_six,2,cache_six)
        reference=parse(fixture_source(set(range(6))))
        ref_reports,ref_hits=verify_with_cache(reference,2,cache_six)
    one_reverified=len(one_reports)-one_hits
    ref_reverified=len(ref_reports)-ref_hits
    one_ratio=100*one_reverified/len(one_reports) if one_reports else None
    ref_ratio=100*ref_reverified/len(ref_reports) if ref_reports else None
    all_proven=all(r["verdict"]=="PROVEN" for r in base_one_reports+one_reports+base_six_reports+ref_reports)
    baseline_valid=(base_one_hits==0 and base_six_hits==0 and len(base_one_reports)==200 and len(base_six_reports)==200)
    out["metrics"]["M3"]={"status":"MEASURED_SOURCE_EDIT","baseline_acts":200,"baseline_verifier_calls":len(base_one_reports),
        "one_percent_change":{"changed_acts":2,"cache_hits":one_hits,"reverified":one_reverified,"rework_percent":one_ratio},
        "spec_reference_change":{"changed_acts":6,"cache_hits":ref_hits,"reverified":ref_reverified,"rework_percent":ref_ratio},
        "target_percent":5.0,"all_verdicts_proven":all_proven,"baseline_valid":baseline_valid,
        "gate":"PASS" if baseline_valid and all_proven and one_ratio is not None and one_ratio<5 else "FAIL",
        "note":"two independent 200-act source fixtures use unique act essences; the harness changes 2/200 and 6/200 pact+body pairs, reparses source, and reuses actual tier-aware proof-cache entries"}
    if out["metrics"]["M3"]["gate"]!="PASS": out["gate_status"]="FAIL"
    # M4: the planted regression corpus must all be caught.
    names=["max_bug.sx","inc_overflow.sx","safe_div.sx","div_zero_unchecked.sx"]; rows=[]
    for name in names:
        path=ROOT/"tests"/"golden"/name
        if path.exists():
            p=load(path); rows.extend({"file":name,"act":r.act,"verdict":r.verdict} for r in verify_program(p,2))
    caught=sum(r["verdict"]=="BREACH" for r in rows); total=len(rows)
    out["metrics"]["M4"]={"status":"MEASURED","caught":caught,"planted":total,"rate":caught/total if total else None,"target":1.0,"gate":"PASS" if total and caught==total else "FAIL"}
    if out["metrics"]["M4"]["gate"]!="PASS": out["gate_status"]="FAIL"
    # M5: inventory every parseable project/example/golden source and compare source trust events to ledger output.
    source_paths=[]
    for folder in ("examples","stdlib","tests/golden","tests/ledger"):
        source_paths.extend((ROOT/folder).glob("*.sx"))
    projects=[]; skipped=[]
    for path in sorted(source_paths):
        try: projects.append((path,load(path)))
        except Exception as exc: skipped.append({"file":str(path.relative_to(ROOT)),"reason":str(exc)})
    entries=[]; reportmap={}; programs=[p for _,p in projects]
    for p in programs:
        for r in verify_program(p,2): reportmap[(p.realm,r.act)]=r.to_dict()
    for p in programs: entries.extend(collect_entries([p],reports=reportmap))
    ledger=Ledger(ROOT/".shera"/"bench-ledger.json"); payload=ledger.write(entries)
    def expected_counts():
        result={k:0 for k in ("assumed","foreign","budget","weak_pact","unknown")}
        for p in programs:
            for a in p.acts:
                explicit=any(stmt.kind=="assumed" for stmt in a.body)
                result["assumed"]+=sum(1 for stmt in a.body if stmt.kind=="assumed")
                result["foreign"]+=1 if a.foreign else 0
                result["budget"]+=len(a.budget_bounds)
                result["weak_pact"]+=sum(1 for v in a.vows if v.kind=="bool" and v.value is True)
                report=reportmap.get((p.realm,a.name),{})
                if report.get("verdict")=="UNKNOWN":
                    if explicit: result["assumed"]+=1
                    else: result["unknown"]+=1
        return result
    expected_kinds=expected_counts()
    actual_kinds={k:sum(1 for e in payload["entries"] if e.get("kind")==k) for k in expected_kinds}
    mismatches={k:{"expected":v,"actual":actual_kinds[k]} for k,v in expected_kinds.items() if v!=actual_kinds[k]}
    expected=sum(expected_kinds.values()); recorded=len(payload["entries"])
    out["metrics"]["M5"]={"status":"MEASURED","source_files":len(programs),"skipped_unparseable":skipped,"expected_trust_events":expected,"ledger_entries":recorded,
        "expected_by_kind":expected_kinds,"actual_by_kind":actual_kinds,"kind_mismatches":mismatches,"unrecorded":max(0,expected-recorded),
        "gate":"PASS" if recorded==expected and not mismatches else "FAIL"}
    if out["metrics"]["M5"]["gate"]!="PASS": out["gate_status"]="FAIL"
    # Weekly implementation gates are reported separately from individual M1-M5 metrics.
    # G1 cannot be declared green while the canonical EBNF rejects the required bond
    # fixture and the full Bab 28 sample uses assignment / steps <= productions absent
    # from Bab 6. Later metric runs below are diagnostics, not permission to bypass G1.
    g1_blockers=[
        "Bab 8.3 / Bab 22 bond declaration is absent from Bab 6 top_decl, so bond_leak cannot reach the checker.",
        "Bab 11 / Bab 28 assignment statements are absent from Bab 6 stmt.",
        "Bab 13 / Bab 28 steps <= is not expressible by Bab 6 bound ::= ident = expr.",
    ]
    g2_diag="PASS" if out["metrics"]["M4"]["gate"]=="PASS" else "FAIL"
    g3_diag="PASS" if all(out["metrics"][k]["gate"]=="PASS" for k in ("M1","M3","M5")) else "FAIL"
    g4="INCOMPLETE" if out["metrics"]["M2"].get("status")=="NOT_RUN" or out["metrics"]["M2"].get("gate")=="INCOMPLETE" else ("PASS" if out["metrics"]["M4"]["gate"]=="PASS" else "FAIL")
    out["gates"]={
        "G1":{"status":"BLOCKED","blockers":g1_blockers},
        "G2_diagnostic":{"status":g2_diag,"basis":"M4 planted-bug corpus; later-stage diagnostic only while G1 is blocked"},
        "G3_diagnostic":{"status":g3_diag,"basis":"M1 mutation, M3 source-edit cache, M5 trust inventory; later-stage diagnostic only while G1 is blocked"},
        "G4":{"status":g4,"reason":"M2 requires independent LLM submissions and a Dafny-like baseline rate" if g4=="INCOMPLETE" else None},
    }
    out["gate_status"]="BLOCKED" if g1_blockers else out["gate_status"]
    out["notes"]=["G1 is BLOCKED by explicit Bab 6 vs Bab 8.3/Bab 11/Bab 13/Bab 28 grammar contradictions; no grammar extension was made.","G2/G3 metrics are diagnostics only and do not override the red G1 gate.","M2 remains unmeasured without independent LLM source submissions and a comparable baseline.","M3 reparses controlled 200-act Shera source edits; this is not a production repository workload benchmark."]
    return out
