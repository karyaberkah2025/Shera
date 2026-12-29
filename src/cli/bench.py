from __future__ import annotations
import json
import tempfile
from pathlib import Path
from src.parser.parser import parse
from src.checker.checker import check
from src.dsa.solver import verify_program, solver_version
from src.cache.essence import essence_hash
from src.cache.proof_cache import ProofCache
from src.cli.main import verify_with_cache
from src.mutate.mutate import mutation_report
from src.ledger.ledger import Ledger, collect_entries
from bench.sheraBench import score_v2 as score_sherabench_v2

ROOT=Path(__file__).resolve().parents[2]

def load(path): return parse(Path(path).read_text(encoding="utf-8"))

def m2_v2_metric(root=ROOT):
    """Evaluate the final paired ten-task syntax experiment when raw evidence exists."""
    from bench.m2.official.collector import InvalidEvidence, evaluate_collection
    root=Path(root)
    legacy_bundle=root/"evaluation_bundle_v2.json"
    base={"measurement_target":"10-task fixed-body paired contract-syntax authoring experiment",
          "required_tasks":10,
          "protocol":"Qwen ten-task body-locked paired Shera vs controlled Dafny-like syntax",
          "scorer":"same Shera parse/typecheck/DSA/ask-skip/mutation pipeline for both arms"}
    if legacy_bundle.exists():
        return {**base,"status":"INVALID_EVIDENCE",
                "reason":"evaluation_bundle_v2.json is the superseded four-task full-act protocol."}
    try:
        report=evaluate_collection(root)
    except InvalidEvidence as exc:
        return {**base,"status":"INVALID_EVIDENCE","reason":str(exc)}
    if report["status"]=="NOT_RUN":
        return {**base,**report,"reason":"No official paired raw response files exist for the Qwen ten-task body-locked pact-only protocol; M2 remains NOT_RUN."}
    return {**base,**report}


M5_SOURCE_ROOTS=("examples","stdlib","tests/golden","tests/ledger","tests/dsa/fixtures")


def m5_source_paths(root=ROOT):
    """Enumerate all Shera source roots participating in the M5 trust inventory."""
    paths=[]
    for folder in M5_SOURCE_ROOTS:
        paths.extend((Path(root)/folder).rglob("*.sx"))
    return sorted(paths)


def m5_gate_status(skipped_unparseable, expected_events, recorded_events, mismatches):
    """M5 only passes when every scanned source parses and every trust event is recorded."""
    if skipped_unparseable:
        return "FAIL"
    if recorded_events != expected_events or mismatches:
        return "FAIL"
    return "PASS"


def m2_ai_capability_status(m2):
    """Describe M2 evidence availability without turning it into a product gate."""
    status=m2.get("status")
    if status in ("NOT_RUN", "INVALID_EVIDENCE", "MEASURED"):
        return status
    return "UNKNOWN_STATE"

def record_optional_m2(out, m2):
    """Attach M2 as an advisory AI benchmark; it never changes core gate_status."""
    report=dict(m2)
    report["benchmark_role"]="AI_CAPABILITY_BENCHMARK"
    report["blocks_core_gate"]=False
    out["metrics"]["M2"]=report
    out.setdefault("optional_benchmarks", {})["M2"]={
        "category":"AI_CAPABILITY_BENCHMARK",
        "status":m2_ai_capability_status(report),
        "blocks_core_gate":False,
        "interpretation":"Model performance on the fixed task protocol only; not an overall Shera quality verdict.",
    }
    return out

def run_benchmarks():
    out={"spec_version":"0.1.2","metrics":{},"optional_benchmarks":{},"gate_status":"PASS"}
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
    # Official M2 is the Qwen ten-task fixed-body, pact-only protocol.
    # The superseded 20-response full-act intake was removed at owner direction.
    # The separate 15-response pact-only collection remains a historical diagnostic.
    m2=m2_v2_metric()
    record_optional_m2(out, m2)
    from bench.sheraBench.custom_m2.evaluate import run as run_pact_only_diagnostic
    pact_only_report=run_pact_only_diagnostic()
    out["diagnostics"]={
        "owner_pact_only_three_task":{
            "status":pact_only_report["evidence_status"],
            "correct":sum(item["correct"] for item in pact_only_report["models"]),
            "total":sum(item["total"] for item in pact_only_report["models"]),
            "model_results":[
                {"provider":item["provider"],"model":item["model"],
                 "correct":item["correct"],"total":item["total"]}
                for item in pact_only_report["models"]
            ],
        },
    }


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
    source_paths=m5_source_paths()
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
    m5_gate=m5_gate_status(skipped,expected,recorded,mismatches)
    m5_reason=(
        "one or more .sx source files could not be parsed and were excluded from trust inventory"
        if skipped else
        "trust-event ledger count or per-kind inventory does not match the source audit"
        if m5_gate=="FAIL" else None
    )
    out["metrics"]["M5"]={"status":"MEASURED","source_files":len(programs),"skipped_unparseable":skipped,"expected_trust_events":expected,"ledger_entries":recorded,
        "expected_by_kind":expected_kinds,"actual_by_kind":actual_kinds,"kind_mismatches":mismatches,"unrecorded":max(0,expected-recorded),
        "gate":m5_gate,"gate_reason":m5_reason}
    if out["metrics"]["M5"]["gate"]!="PASS": out["gate_status"]="FAIL"
    # Weekly implementation gates are reported separately from individual M1-M5 metrics.
    # G1 checks executable fixtures against the sole active v0.1.2 contract; v0.1.1 is historical archive only.
    # A parse-only pass is insufficient: the leak fixture must reach the checker and fail
    # for a linear-ownership violation, while valid transfer and assignment fixtures pass.
    g1_blockers=[]
    g1_fixtures={
        "bond_transfer.sx": "valid",
        "g1_bond_decl.sx": "valid",
        "g1_assignment.sx": "valid",
        "g1_steps_bound.sx": "valid",
        "bond_leak.sx": "bond_leak",
    }
    for filename, expectation in g1_fixtures.items():
        path=(ROOT/"tests"/"dsa"/"fixtures"/filename if filename.startswith("g2_")
              else ROOT/"tests"/"golden"/filename)
        try:
            program=parse(path.read_text(encoding="utf-8"))
            result=check(program)
            if expectation=="valid" and result.errors:
                g1_blockers.append(f"{filename} type-check failed: {'; '.join(result.errors)}")
            elif expectation=="bond_leak" and not any("live bond" in e or "not consumed" in e for e in result.errors):
                g1_blockers.append("bond_leak.sx did not reach a failing linear-ownership check")
        except Exception as exc:
            g1_blockers.append(f"{filename} failed to parse/check: {exc}")
    if not (ROOT/"spec"/"SHERA-SPEC-v0.1.2.md").is_file():
        g1_blockers.append("canonical SHERA-SPEC-v0.1.2.md is missing")
    if not (ROOT/"spec"/"archive"/"SHERA-SPEC-v0.1.1.md").is_file():
        g1_blockers.append("historical SHERA-SPEC-v0.1.1.md archive is missing")
    try:
        from src.interp.interpreter import run_program
        assignment_program=load(ROOT/"tests"/"golden"/"g1_assignment.sx")
        assignment_value=run_program(assignment_program,"increment",[])
        if assignment_value!=10:
            g1_blockers.append(f"g1_assignment.sx expected runtime result 10, got {assignment_value!r}")
    except Exception as exc:
        g1_blockers.append(f"g1_assignment.sx runtime acceptance failed: {exc}")
    try:
        parse((ROOT/"tests"/"parser"/"fixtures"/"g1_neg_syntax.sx").read_text(encoding="utf-8"))
        g1_blockers.append("g1_neg_syntax.sx unexpectedly parsed successfully")
    except Exception:
        pass
    # G2 semantic-integrity acceptance: positive, negative, unsupported, invalid-type,
    # seal-shadowing and foreign-boundary cases must retain their exact verdict class.
    g2_expectations={
        "max_ok.sx":"PROVEN",
        "max_bug.sx":"BREACH",
        # F2-B: List indexing is modeled; len >= 0 alone does not prove index 0 is in bounds.
        "unknown_case.sx":"BREACH",
        "g2_invalid_types.sx":"UNKNOWN",
        "g2_foreign.sx":"UNKNOWN",
        "g2_seal_shadow.sx":"UNKNOWN",
        "g2_duplicate_seal.sx":"UNKNOWN",
    }
    g2_blockers=[]
    for filename,expected in g2_expectations.items():
        path=(ROOT/"tests"/"dsa"/"fixtures"/filename if filename.startswith("g2_")
              else ROOT/"tests"/"golden"/filename)
        try:
            reports=verify_program(load(path),2)
            if len(reports)!=1 or reports[0].verdict!=expected:
                actual=[r.verdict for r in reports]
                g2_blockers.append(f"{filename}: expected {expected}, got {actual}")
        except Exception as exc:
            g2_blockers.append(f"{filename}: DSA acceptance raised {exc}")
    if out["metrics"]["M4"]["gate"]!="PASS":
        g2_blockers.append("M4 planted-bug corpus did not reach 100% BREACH detection")
    g2_status="PASS" if not g2_blockers else "BLOCKED"
    g2_diag="PASS" if out["metrics"]["M4"]["gate"]=="PASS" else "FAIL"
    g3_diag="PASS" if all(out["metrics"][k]["gate"]=="PASS" for k in ("M1","M3","M5")) else "FAIL"
    out["gates"]={
        "G1":{"status":"PASS" if not g1_blockers else "BLOCKED","blockers":g1_blockers},
        "G2":{"status":g2_status,"blockers":g2_blockers,"basis":"DSA positive/negative/unknown and fail-closed semantic fixtures plus M4"},
        "G2_diagnostic":{"status":g2_diag,"basis":"M4 planted-bug corpus; diagnostic evidence for G2"},
        "G3_diagnostic":{"status":g3_diag,"basis":"M1 mutation, M3 source-edit cache, M5 trust inventory; diagnostic evidence for G3"},
    }
    out["gate_status"]="BLOCKED" if g1_blockers or g2_blockers else out["gate_status"]
    out["notes"]=[
        "G1 checks the executable bond/assignment/bounds fixtures against the sole active v0.1.2 contract; v0.1.1 is retained only as an immutable historical archive.",
        "G2/G3 metrics remain diagnostic and do not substitute for independent product evidence.",
        "M2 is the optional AI Capability Benchmark; it never changes core gate_status.",
        "M2 evaluates archived model responses only; this benchmark harness does not make external model API calls.",
        "M2 measures selected models on a fixed task protocol, not overall Shera language quality.",
        "M3 reparses controlled 200-act Shera source edits; this is not a production repository workload benchmark."
    ]

    return out
