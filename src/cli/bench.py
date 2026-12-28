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
    """Report only the agreed body-locked, pact-only 10-task M2 as official evidence.

    The checked-in four-task full-act protocol and both owner response collections
    are retained as diagnostics; none is silently promoted into official M2.
    """
    root=Path(root)
    legacy_bundle=root/"evaluation_bundle_v2.json"
    base={
        "status":"NOT_RUN",
        "measurement_target":"10-task fixed-body, pact-only SheraBench protocol",
        "required_tasks":10,
        "protocol":"Qwen-designed body-locked pact-only M2",
        "scorer":None,
        "task_set_sha256":None,
        "reason":(
            "The canonical Qwen ten-task pack and fixed-body pact-only scorer are implemented; no eligible official " +
            "submission bundle from at least three independent model sources is archived. "
            "The four-task full-act protocol and 20-response full-act collection (plus the separate 15-response pact-only collection) remain diagnostics."
        ),
    }
    if legacy_bundle.exists():
        return {
            **base,
            "status":"INVALID_EVIDENCE",
            "reason":(
                "evaluation_bundle_v2.json uses the superseded four-task full-act protocol; "
                "it cannot be scored as the 10-task fixed-body pact-only M2."
            ),
        }
    return base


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


def m2_g4_status(m2):
    """Map active M2 evidence states to G4 without conflating absence and invalidity."""
    status=m2.get("status")
    if status=="NOT_RUN":
        return "INCOMPLETE"
    if status=="INVALID_EVIDENCE":
        return "FAIL"
    if status=="MEASURED":
        # G4 means M2 has been measured. Comparator superiority is a separate result.
        return "PASS"
    return "FAIL"


def run_benchmarks():
    out={"spec_version":"0.1.1","metrics":{},"gate_status":"PASS"}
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
    # Official M2 is the agreed 10-task fixed-body, pact-only protocol.
    # The four-task full-act collection and the earlier 15 pact-only responses
    # are separately scored diagnostics and never promoted into the official gate.
    m2=m2_v2_metric()
    out["metrics"]["M2"]=m2
    from bench.sheraBench.evaluate_grammar_informed_owner_intake_v1 import build_report as build_owner_full_act_report
    owner_intake_path=ROOT/"bench"/"sheraBench"/"owner_grammar_informed_intake_v1.json"
    owner_intake=json.loads(owner_intake_path.read_text(encoding="utf-8"))
    owner_report,_=build_owner_full_act_report(owner_intake)
    owner_summary=owner_report["grammar_informed"]["summary"]
    from bench.sheraBench.custom_m2.evaluate import run as run_pact_only_diagnostic
    pact_only_report=run_pact_only_diagnostic()
    out["diagnostics"]={
        "owner_full_act_four_task":{
            "status":"DIAGNOSTIC_ONLY",
            "correct":owner_summary["fully_correct"],
            "total":owner_summary["total"],
            "rate":owner_summary["rate"],
            "parse_pass":owner_summary["parse_pass"],
            "typecheck_pass":owner_summary["typecheck_pass"],
            "required_contracts_pass":owner_summary["contracts_pass"],
            "dsa_proven":owner_summary["dsa_proven"],
            "model_results":[
                {"provider":item["provider"],"model":item["model"],
                 "model_version":item["model_version"],"correct":item["correct"],
                 "total":item["total"],"rate":item["rate"]}
                for item in owner_report["grammar_informed"]["models"]
            ],
        },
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
    m2_gate=m2_g4_status(m2)
    if m2_gate=="INCOMPLETE":
        if out["gate_status"]=="PASS": out["gate_status"]="INCOMPLETE"
    elif m2_gate=="FAIL":
        out["gate_status"]="FAIL"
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
    # G1 is evaluated against the revised v0.1.1 contract and executable fixtures.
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
    if not (ROOT/"spec"/"SHERA-SPEC-v0.1.1.md").exists():
        g1_blockers.append("canonical SHERA-SPEC-v0.1.1.md is missing")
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
        "unknown_case.sx":"UNKNOWN",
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
    g4=m2_g4_status(out["metrics"]["M2"])
    out["gates"]={
        "G1":{"status":"PASS" if not g1_blockers else "BLOCKED","blockers":g1_blockers},
        "G2":{"status":g2_status,"blockers":g2_blockers,"basis":"DSA positive/negative/unknown and fail-closed semantic fixtures plus M4"},
        "G2_diagnostic":{"status":g2_diag,"basis":"M4 planted-bug corpus; diagnostic evidence for G2"},
        "G3_diagnostic":{"status":g3_diag,"basis":"M1 mutation, M3 source-edit cache, M5 trust inventory; diagnostic evidence for G3"},
        "G4":{"status":g4,"reason":(
            "official 10-task body-locked pact-only M2 has not been collected; four-task full-act and 15-response pact-only datasets remain diagnostic"
            if out["metrics"]["M2"].get("status")=="NOT_RUN" else
            out["metrics"]["M2"].get("reason")
            if out["metrics"]["M2"].get("status")=="INVALID_EVIDENCE" else
            "measured model aggregate did not exceed its same-task-set baseline"
            if g4=="FAIL" else None
        )},
    }
    comparison_pending=(
        out["metrics"]["M2"].get("status")=="MEASURED"
        and out["metrics"]["M2"].get("comparison_status")=="PENDING_BASELINE"
    )
    if out["metrics"]["M2"].get("status")=="MEASURED" and out["metrics"]["M2"].get("gate")=="FAIL":
        out["gate_status"]="FAIL"
    out["gate_status"]="BLOCKED" if g1_blockers or g2_blockers or g4=="INCOMPLETE" or comparison_pending else out["gate_status"]
    if comparison_pending:
        out["gates"]["G4"]["comparison_status"]="PENDING_BASELINE"
        out["gates"]["G4"]["comparison_reason"]=out["metrics"]["M2"].get("comparison_reason")
    out["notes"]=[
        "G1 is evaluated against the canonical v0.1.1 grammar and executable bond/assignment/bounds fixtures.",
        "G2/G3 metrics remain diagnostic and do not substitute for independent product evidence.",
        "Official M2 remains NOT_RUN until the 10-task fixed-body pact-only protocol is implemented and collected.",
        "The 20-response four-task full-act set and 15-response three-task pact-only set are separately scored diagnostics; neither is official M2.",
        "G4 means M2 has been measured; comparator superiority is a separate outcome and release blocker.",
        "M3 reparses controlled 200-act Shera source edits; this is not a production repository workload benchmark."
    ]
    return out
