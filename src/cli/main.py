from __future__ import annotations
import argparse, copy, hashlib, json, os, shutil, subprocess, sys, traceback
from pathlib import Path
from src.parser.parser import parse, ParseError
from src.lexer.lexer import LexError
from src.checker.checker import check
from src.dsa.solver import verify_program, solver_version, DSA_SEMANTICS
from src.cache.essence import essence_hash, act_context_hash
from src.cache.proof_cache import ProofCache
from src.ledger.ledger import Ledger, collect_entries
from src.ledger.trust import (TrustArtifactError, load_policy, evaluate_policy, seal_pair, verify_pair, verify_trusted_execution, source_files_hash, sha256_payload)
from src.sgr.emit import act_sgr
from src.lower.lower import lower_act
from src.interp.interpreter import run_program, RuntimeGuardError
from src.mutate.mutate import mutation_report
from src.modules.loader import load_linked_project, ModuleResolutionError

COMPILER_VERSION="0.1.0"

EXIT={"syntax":2,"type":3,"breach":4,"unknown":5,"runtime":6,"mutation":7,"audit":8,"module":9}

def read_program(path):
    source_path=Path(path)
    if source_path.suffix != ".sx":
        print(f"source domain error: Shera parser accepts only .sx files, got {source_path.name}", file=sys.stderr)
        raise SystemExit(EXIT["syntax"])
    try: return parse(source_path.read_text(encoding="utf-8"))
    except (ParseError,LexError) as e: print(f"syntax error: {e}",file=sys.stderr); raise SystemExit(EXIT["syntax"])

def act_dict(a):
    return {"name":a.name,"params":[{"name":p.name,"type":str(p.type)} for p in a.params],"give":str(a.return_type),
            "ask":[repr(e) for e in a.asks],"vow":[repr(e) for e in a.vows],"touch":a.touch,"body":[s.kind for s in a.body]}

def project_files(root=Path(".")):
    return sorted(p for p in root.rglob("*.sx") if not any(x in p.parts for x in (".git",".shera","build",".venv","venv","tests","bench")))

def load_project(paths=None):
    files=paths if paths is not None else project_files()
    programs=[]
    for path in files:
        source_path=Path(path)
        if source_path.suffix != ".sx":
            raise ValueError(f"source domain error: Shera parser accepts only .sx files, got {source_path.name}")
        try: programs.append((source_path,parse(source_path.read_text(encoding="utf-8"))))
        except (ParseError,LexError) as e: raise ValueError(f"{path}: {e}")
    return programs

def check_or_exit(program):
    r=check(program)
    for w in r.warnings: print(f"warning: {w}",file=sys.stderr)
    if r.errors:
        for e in r.errors: print(f"type error: {e}",file=sys.stderr)
        raise SystemExit(EXIT["type"])
    return r

AUTO_TIER_POLICY="auto-v1"

def verify_with_cache(program,tier=2,cache=None,tier_policy="manual-v1"):
    cache=cache if cache is not None else ProofCache()
    reports=[]; hits=0
    if tier>=2:
        validation=check(program)
        if validation.errors:
            return ([{"verdict":"UNKNOWN","act":a.name,"realm":program.realm,"tier":tier,
                      "tier_used":tier,"tier_policy":tier_policy,"tiers_attempted":[tier],
                      "explanation":"type-check failed before DSA: "+"; ".join(validation.errors),
                      "solver":"checker-gate"} for a in program.acts],0)
    for act in program.acts:
        h=essence_hash(act,{s.name:s for s in program.seals})
        context_hash=act_context_hash(program,act)
        key=cache.key(h,tier,solver_version(),"0.1.2",{
            "dsa_semantics":DSA_SEMANTICS,
            "tier_policy":tier_policy,
            "act_context":context_hash
        })
        from src.dsa.native_proof import act_calls_foreign
        foreign_dependency=act_calls_foreign(program,act)
        if tier>=2 and (act.foreign or foreign_dependency):
            from src.dsa.solver import verify_act
            report=verify_act(program,act,tier,h,_validated=True).to_dict()
            if foreign_dependency and report.get("verdict") != "BREACH":
                report.update({"verdict":"UNKNOWN","solver":"foreign-boundary-dependency",
                               "explanation":"act depends on a foreign boundary; dependent obligations cannot authorize guard elision",
                               "guard_decision":"retained","foreign_dependency":True})
            report.update({"tier_policy":tier_policy,"tier_used":tier,"tiers_attempted":[tier]})
            cache.put(key,report); reports.append(report); continue
        cached=cache.get(key)
        if cached:
            hits+=1
            rebound=dict(cached)
            rebound["act"]=act.name; rebound["realm"]=program.realm
            rebound["essence"]=h; rebound["elapsed_ms"]=0
            rebound.setdefault("tier_policy",tier_policy)
            rebound.setdefault("tier_used",tier)
            rebound.setdefault("tiers_attempted",[tier])
            reports.append(rebound); continue
        if tier==1:
            report={"verdict":"NOT_RUN","act":act.name,"realm":program.realm,"tier":1,
                    "explanation":"Tier 1 uses runtime guards; static verification is intentionally not run",
                    "essence":h,"solver":"runtime-guard"}
        else:
            from src.dsa.solver import verify_act
            report=verify_act(program,act,tier,h,_validated=True).to_dict()
        report.update({"tier_policy":tier_policy,"tier_used":tier,"tiers_attempted":[tier]})
        cache.put(key,report); reports.append(report)
    return reports,hits


def _auto_tier_can_resolve(report):
    """Escalate solver uncertainty, not missing semantics or external boundaries."""
    if report.get("verdict")!="UNKNOWN":
        return False
    if report.get("solver") in {
        "checker-gate","foreign-boundary","foreign-boundary-dependency",
        "unavailable-or-unsupported","runtime-guard"
    }:
        return False
    explanation=(report.get("explanation") or "").lower()
    no_escalation=("unsupported","not yet supported","outside the","act has no vow",
                   "proof bounds","foreign implementation","type-check failed")
    return not any(reason in explanation for reason in no_escalation)


def _verify_auto_obligation(program,act,vow,index,tier,cache):
    from src.dsa.solver import verify_act, str_expr
    candidate=copy.copy(act)
    candidate.vows=[vow] if vow is not None else []
    obligation_id=(
        f"{program.realm}::{act.name}::vow:{index+1}"
        if vow is not None else f"{program.realm}::{act.name}::missing-vow"
    )
    expression=str_expr(vow) if vow is not None else "<missing vow>"
    h=essence_hash(candidate,{s.name:s for s in program.seals})
    context_hash=act_context_hash(program,candidate)
    key=cache.key(h,tier,solver_version(),"0.1.2",{
        "dsa_semantics":DSA_SEMANTICS,"tier_policy":AUTO_TIER_POLICY,
        "act_context":context_hash,"obligation_id":obligation_id
    })
    cached=cache.get(key)
    if cached:
        report=dict(cached); report["elapsed_ms"]=0
        cache_hit=1
    else:
        report=verify_act(program,candidate,tier,h,_validated=True).to_dict()
        cache_hit=0
    from src.dsa.native_proof import act_calls_foreign
    if act_calls_foreign(program,act) and report.get("verdict") != "BREACH":
        report.update({"verdict":"UNKNOWN","solver":"foreign-boundary-dependency",
                       "explanation":"act depends on a foreign boundary; dependent obligations cannot authorize guard elision",
                       "guard_decision":"retained","foreign_dependency":True})
    report.update({"obligation_id":obligation_id,"obligation_expression":expression,
                   "tier_policy":AUTO_TIER_POLICY,"tier_used":tier,"tiers_attempted":[tier]})
    cache.put(key,report)
    return report,cache_hit


def verify_with_auto_tier(program,cache=None):
    """Verify each vow at Tier 2; escalate only solver-resolvable UNKNOWN to Tier 3."""
    cache=cache if cache is not None else ProofCache()
    validation=check(program)
    if validation.errors:
        reports=[]
        for act in program.acts:
            obligation={"obligation_id":f"{program.realm}::{act.name}::type-check",
                        "obligation_expression":"type-check","verdict":"UNKNOWN",
                        "tier_used":2,"tiers_attempted":[2],"counter_example":None,
                        "solver":"checker-gate","guard_decision":"retained"}
            reports.append({
                "verdict":"UNKNOWN","act":act.name,"realm":program.realm,
                "tier":2,"tier_used":2,"tier_policy":AUTO_TIER_POLICY,
                "tiers_attempted":[2],"obligation":"type-check","obligations":[obligation],
                "explanation":"type-check failed before DSA: "+"; ".join(validation.errors),
                "solver":"checker-gate","essence":essence_hash(act,{s.name:s for s in program.seals})
            })
        return reports,0

    reports=[]; total_hits=0
    for act in program.acts:
        vows=list(act.vows)
        work=[(i,vow) for i,vow in enumerate(vows)] if vows else [(None,None)]
        obligation_reports=[]
        for index,vow in work:
            normalized_index=index if index is not None else 0
            tier2,hits=_verify_auto_obligation(program,act,vow,normalized_index,2,cache)
            total_hits+=hits
            selected=tier2; attempted=[2]
            if _auto_tier_can_resolve(tier2):
                tier3,hits=_verify_auto_obligation(program,act,vow,normalized_index,3,cache)
                total_hits+=hits
                selected=tier3; attempted.append(3)
            selected=dict(selected)
            selected["tiers_attempted"]=attempted
            selected["tier_used"]=selected.get("tier",2)
            selected["tier_policy"]=AUTO_TIER_POLICY
            obligation_reports.append(selected)

        verdicts=[item["verdict"] for item in obligation_reports]
        if "BREACH" in verdicts:
            verdict="BREACH"
            explanation="at least one contract obligation is BREACH; BREACH was not escalated"
        elif any(value!="PROVEN" for value in verdicts):
            verdict="UNKNOWN"
            explanation="one or more contract obligations remain UNKNOWN after eligible Tier 3 escalation"
        else:
            verdict="PROVEN"
            explanation=f"all {len(obligation_reports)} contract obligation(s) are PROVEN"
        tier_used=max((item.get("tier_used",2) for item in obligation_reports),default=2)
        tiers_attempted=sorted({tier for item in obligation_reports for tier in item.get("tiers_attempted",[2])})
        counter_example=next((item.get("counter_example") for item in obligation_reports
                              if item.get("verdict")=="BREACH" and item.get("counter_example")),None)
        first_unproven=next((item for item in obligation_reports if item.get("verdict")!="PROVEN"),None)
        for item in obligation_reports:
            item["guard_decision"]="removed" if verdict=="PROVEN" else "retained"
        proof_modes={item.get("proof_mode") for item in obligation_reports if item.get("proof_mode")}
        proof_scopes={item.get("proof_scope") for item in obligation_reports if item.get("proof_scope")}
        aggregate_proofs=[]
        for item in obligation_reports:
            for proof in item.get("proof_obligations") or []:
                entry=dict(proof)
                entry["vow_obligation_id"]=item.get("obligation_id")
                aggregate_proofs.append(entry)
        aggregate={
            "verdict":verdict,"act":act.name,"realm":program.realm,
            "tier":tier_used,"tier_used":tier_used,"tier_policy":AUTO_TIER_POLICY,
            "guard_decision":"removed" if verdict=="PROVEN" else "retained",
            "foreign_dependency": any(item.get("foreign_dependency") for item in obligation_reports),
            "tiers_attempted":tiers_attempted,
            "obligation":first_unproven.get("obligation_expression") if first_unproven else None,
            "counter_example":counter_example,"explanation":explanation,
            "solver":",".join(sorted({str(item.get("solver") or "unknown") for item in obligation_reports})),
            "elapsed_ms":sum(item.get("elapsed_ms",0) for item in obligation_reports),
            "timeout_ms":max((item.get("timeout_ms") or 0 for item in obligation_reports),default=0) or None,
            "essence":essence_hash(act,{s.name:s for s in program.seals}),
            "obligations":obligation_reports
        }
        if proof_modes:
            aggregate["proof_mode"]=next(iter(proof_modes)) if len(proof_modes)==1 else "MIXED"
            aggregate["proof_scope"]=next(iter(proof_scopes)) if len(proof_scopes)==1 else "mixed"
            aggregate["proof_obligations"]=aggregate_proofs
        reports.append(aggregate)
    return reports,total_hits


def cmd_parse(args):
    p=read_program(args.file)
    payload={"realm":p.realm,"brings":p.brings,"forms":[{"name":f.name,"fields":[{"name":x.name,"type":str(x.type)} for x in f.fields]} for f in p.forms],
             "shapes":[{"name":s.name,"variants":[{"name":n,"fields":[{"name":x.name,"type":str(x.type)} for x in fs]} for n,fs in s.variants]} for s in p.shapes],
             "seals":[{"name":s.name,"type":str(s.type)} for s in p.seals],"acts":[act_dict(a) for a in p.acts]}
    print(json.dumps(payload,indent=2,ensure_ascii=False)); return 0

def cmd_check(args):
    try:
        linked=load_linked_project(args.file)
    except ModuleResolutionError as e:
        print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
    r=check_or_exit(linked.program)
    print(json.dumps({"status":"OK","realm":linked.entry.realm,"linked_realms":list(linked.order),"errors":r.errors,"warnings":r.warnings},indent=2))
    return 0

def _format_counterexample(example):
    if not isinstance(example,dict) or not example:
        return "tidak tersedia"
    parts=[]
    shape=example.get("shape"); variant=example.get("variant")
    if shape and variant:
        parts.append(f"state = {variant} ({shape})")
    for key,value in example.items():
        if key in {"shape","variant","payload_bindings"} or key.endswith(".__tag__"):
            continue
        parts.append(f"{key} = {value}")
    payloads=example.get("payload_bindings")
    if isinstance(payloads,dict):
        parts.extend(f"{key} = {value}" for key,value in payloads.items())
    return "; ".join(parts) if parts else "model solver tidak memuat nilai konkret"


def verification_summary(report):
    verdict=report.get("verdict","UNKNOWN")
    target=".".join(item for item in (report.get("realm"),report.get("act")) if item) or "act"
    if verdict=="BREACH":
        witness=_format_counterexample(report.get("counter_example"))
        obligation=report.get("obligation")
        suffix=f"; melanggar vow '{obligation}'" if obligation else ""
        return f"BREACH pada {target}: counterexample {witness}{suffix}."
    if verdict=="UNKNOWN":
        reason=report.get("explanation") or "fragmen ini belum dapat dibuktikan oleh DSA"
        return f"UNKNOWN pada {target}: belum terbukti ({reason})."
    if verdict=="PROVEN":
        return f"PROVEN pada {target}: seluruh kewajiban yang dilaporkan terbukti."
    if verdict=="NOT_RUN":
        return f"NOT_RUN pada {target}: verifikasi statis tidak dijalankan pada tier ini."
    return f"{verdict} pada {target}: {report.get('explanation') or 'tidak ada penjelasan tambahan'}."


def _policy_rejection_summary(failures):
    details="; ".join(str(item) for item in failures) or "policy tidak menerima build"
    return f"Ditolak oleh strict policy: {details}."


def _persist_rejection_ledger(ledger_payload, policy, failures):
    ledger_payload["build_outcome"]={
        "status":"POLICY_REJECTED","policy":policy.get("name","strict"),
        "failures":list(failures),"artifact_emitted":False,"execution_permitted":False,
        "candidate_artifact_sha256":ledger_payload.get("audit_chain",{}).get("artifact_hash"),
    }
    ledger_payload["integrity"]={
        "algorithm":"sha3-256","digest":Ledger._integrity_digest(ledger_payload)
    }
    path=Path(".shera/ledger.json")
    temporary=path.with_suffix(".tmp")
    temporary.write_text(json.dumps(ledger_payload,indent=2,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8")
    temporary.replace(path)


def cmd_verify(args):
    try:
        linked=load_linked_project(args.file)
    except ModuleResolutionError as e:
        print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
    p=linked.program
    check_or_exit(p)
    reports,_=verify_with_auto_tier(p) if args.tier=="auto" else verify_with_cache(p,args.tier)
    if args.format=="text":
        for report in reports: print(verification_summary(report))
    else:
        print(json.dumps(reports,indent=2,ensure_ascii=False))
    if args.tier==1: return 0
    if any(x["verdict"]=="BREACH" for x in reports): return EXIT["breach"]
    if any(x["verdict"]=="UNKNOWN" for x in reports): return EXIT["unknown"]
    return 0
def cmd_build(args):
    try: loaded=load_project()
    except ValueError as e: print(e,file=sys.stderr); return EXIT["syntax"]
    if not loaded: print("no .sx source files found",file=sys.stderr); return EXIT["syntax"]
    auto_mode=args.tier=="auto"
    all_reports=[]; tiers={}; reportmap={}; builds=[]; manifest_obligations=[]; loop_verification=[]
    audit_acts=[]; audit_obligations=[]
    for path,entry_program in loaded:
        p=entry_program
        linked_realms=[p.realm]
        if p.brings:
            try:
                linked=load_linked_project(path)
            except ModuleResolutionError as e:
                print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
            p=linked.program
            linked_realms=list(linked.order)
        r=check(p)
        if r.errors:
            print(json.dumps({"file":str(path),"realm":p.realm,"errors":r.errors},indent=2),file=sys.stderr); return EXIT["type"]
        reports,_=verify_with_auto_tier(p) if auto_mode else verify_with_cache(p,args.tier)
        for a,report in zip(p.acts,reports):
            used_tier=report.get("tier_used",report.get("tier",args.tier if not auto_mode else 2))
            tiers[a.name]=used_tier; reportmap[(p.realm,a.name)]=report
            if report["verdict"]=="BREACH":
                return EXIT["breach"]
            if args.strict and report["verdict"]!="PROVEN":
                return EXIT["unknown"] if report["verdict"] in ("UNKNOWN","NOT_RUN") else EXIT["breach"]
            if not auto_mode and args.tier>=3 and report["verdict"]!="PROVEN":
                return EXIT["breach"] if report["verdict"]=="BREACH" else EXIT["unknown"]

        lowered=[]; file_obligations=[]
        for a,report in zip(p.acts,reports):
            used_tier=report.get("tier_used",report.get("tier",args.tier if not auto_mode else 2))
            lowered.append(lower_act(a,used_tier,report,tier_policy=AUTO_TIER_POLICY if auto_mode else None))
            obligations=report.get("obligations") or [{
                "obligation_expression":"<act-contract>",
                "verdict":report.get("verdict","UNKNOWN"),
                "tier_used":used_tier,
                "tiers_attempted":report.get("tiers_attempted",[used_tier]),
                "solver":report.get("solver"),
                "counter_example":report.get("counter_example"),
                "guard_decision":"retained",
            }]
            for index,obligation in enumerate(obligations):
                item={
                    "id":obligation.get("obligation_id",f"{p.realm}.{a.name}.{index}"),
                    "realm":p.realm,"act":a.name,
                    "scope":"vow" if obligation.get("obligation_expression")!="<missing vow>" else "act-contract",
                    "expression":obligation.get("obligation_expression"),
                    "verdict":obligation.get("verdict","UNKNOWN"),
                    "tier":obligation.get("tier_used",used_tier),
                    "tier_used":obligation.get("tier_used",used_tier),
                    "tiers_attempted":obligation.get("tiers_attempted",[used_tier]),
                    "solver":obligation.get("solver"),
                    "counter_example":obligation.get("counter_example"),
                    "guard_decision":obligation.get("guard_decision","retained"),
                }
                file_obligations.append(item)
                audit_obligations.append(item)
            mutation=None
            mutation_error=None
            try:
                mutation=mutation_report(p,a,2)
            except Exception as exc:
                mutation_error=f"{type(exc).__name__}: {exc}"
            score=mutation.get("score") if mutation else None
            audit_acts.append({
                "realm":p.realm,"act":a.name,"verdict":report.get("verdict"),
                "tier":used_tier,"mutation_score":score,
                "mutation_killed":mutation.get("killed") if mutation else None,
                "mutation_survived_spec_gap":mutation.get("survived_spec_gap") if mutation else None,
                "mutation_unknown":mutation.get("unknown") if mutation else None,
                "mutation_error":mutation_error,
            })
            if auto_mode:
                for obligation in report.get("obligations",[]):
                    item={
                        "id":obligation["obligation_id"],"realm":p.realm,"act":a.name,
                        "scope":"vow" if obligation.get("obligation_expression")!="<missing vow>" else "act-contract",
                        "expression":obligation.get("obligation_expression"),
                        "verdict":obligation["verdict"],"tier_used":obligation["tier_used"],
                        "tiers_attempted":obligation["tiers_attempted"],
                        "tier_policy":AUTO_TIER_POLICY,"solver":obligation.get("solver"),
                        "counter_example":obligation.get("counter_example"),
                        "guard_decision":obligation["guard_decision"]
                    }
                    manifest_obligations.append(item)
        file_label=(
            "verified" if all(report["verdict"]=="PROVEN" for report in reports)
            else "verified-partial"
        ) if auto_mode else None
        file_loop_verification=[]
        for a,report in zip(p.acts,reports):
            if report.get("proof_mode"):
                proof_record={
                    "file":str(path),"realm":p.realm,"act":a.name,
                    "mode":report["proof_mode"],"scope":report.get("proof_scope"),
                    "verdict":report["verdict"],
                    "proof_obligations":report.get("proof_obligations",[]),
                }
                file_loop_verification.append(proof_record)
                loop_verification.append(proof_record)
        build_item={"file":str(path),"realm":p.realm,"linked_realms":linked_realms,
                    "acts":lowered,"reports":reports,
                    "loop_verification":file_loop_verification,
                    "obligations":file_obligations}
        if auto_mode:
            build_item["tier_policy"]=AUTO_TIER_POLICY
            build_item["binary_label"]=file_label
            build_item["verification_obligations"]=file_obligations
        builds.append(build_item)
        all_reports.extend(reports)

    entries=[]
    for _,source_program in loaded:
        entries.extend(collect_entries([source_program],tiers,reportmap))
    source_files={}
    for path,_ in loaded:
        source_path=Path(path)
        source_files[source_path.as_posix()]=hashlib.sha256(source_path.read_bytes()).hexdigest()
    aggregate_source_hash=source_files_hash(source_files)
    artifact={
        "schema_version":1,"spec_version":"0.1.2",
        "compiler_version":COMPILER_VERSION,
        "dsa_semantics":DSA_SEMANTICS,
        "source_files":source_files,
        "source_files_hash":aggregate_source_hash,
        "builds":builds,
        "loop_verification":loop_verification,
    }
    artifact_hash=sha256_payload(artifact)
    audit_chain={
        "dsa_semantics":DSA_SEMANTICS,
        "source_files_hash":aggregate_source_hash,
        "artifact_hash":artifact_hash,
        "compiler_version":COMPILER_VERSION,
        "acts":audit_acts,
        "obligations":audit_obligations,
    }
    ledger_payload=Ledger(spec_version="0.1.2").write(entries,audit_chain=audit_chain)
    try:
        if args.policy=="strict":
            policy=load_policy(args.policy_file)
            policy_failures=evaluate_policy(artifact,ledger_payload,policy)
            if policy_failures:
                _persist_rejection_ledger(ledger_payload,policy,policy_failures)
                print(json.dumps({"status":"POLICY_REJECTED","policy":policy.get("name","strict"),
                                  "failures":policy_failures,"summary":_policy_rejection_summary(policy_failures),
                                  "diagnostic_ledger":".shera/ledger.json","artifact_emitted":False},
                                 indent=2,ensure_ascii=False),file=sys.stderr)
                return EXIT["audit"]
    except TrustArtifactError as e:
        print(f"trust policy error: {e}",file=sys.stderr); return EXIT["audit"]

    artifact,ledger_payload=seal_pair(artifact,ledger_payload)
    ledger_payload["integrity"]={
        "algorithm":"sha3-256",
        "digest":Ledger._integrity_digest(ledger_payload),
    }
    out=Path(".shera/build"); out.mkdir(parents=True,exist_ok=True)
    artifact_path=out/"artifact.json"
    ledger_path=Path(".shera/ledger.json")
    artifact_path.write_text(json.dumps(artifact,indent=2,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8")
    ledger_path.parent.mkdir(parents=True,exist_ok=True)
    ledger_path.write_text(json.dumps(ledger_payload,indent=2,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8")
    if auto_mode:
        label="verified" if all(report["verdict"]=="PROVEN" for report in all_reports) else "verified-partial"
    else:
        label={1:"unverified",2:"verified-partial",3:"verified"}[args.tier]
    manifest={
        "spec_version":"0.1.2","tier":args.tier,
        "tier_policy":AUTO_TIER_POLICY if auto_mode else f"manual-v1:tier-{args.tier}",
        "strict":bool(args.strict),"policy":args.policy,"binary_label":label,
        "builds":builds,"trust_ledger":".shera/ledger.json",
        "trust_artifact":".shera/build/artifact.json",
        "binding":artifact["binding"],
    }
    if auto_mode:
        manifest["verification_obligations"]=manifest_obligations
    manifest["loop_verification"]=loop_verification
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
    print(json.dumps({
        "status":"BUILT","tier":args.tier,"tier_policy":manifest["tier_policy"],
        "binary_label":label,"files":len(loaded),"acts":len(all_reports),
        "obligations":len(audit_obligations),"loop_verifications":len(loop_verification),
        "artifact_sha256":artifact["binding"]["artifact_sha256"],
        "ledger_sha256":artifact["binding"]["ledger_sha256"],
        "policy":args.policy,
    },indent=2))
    return 0


def _native_contains_int(act):
    if any(str(param.type) == "Int" for param in act.params) or str(act.return_type) == "Int":
        return True
    return any(stmt.type is not None and str(stmt.type) == "Int" for stmt in act.body)


def _foreign_boundary_record(act):
    if not act.foreign:
        return None
    ask_status = "ACTIVE" if act.asks else "MISSING"
    vow_status = "ACTIVE" if act.vows else "MISSING"
    return {
        "status": "ACTIVE" if act.asks and act.vows else "MISSING",
        "ask": ask_status,
        "vow": vow_status,
        "vow_semantics": "ASSUMED_RUNTIME_ASSERTION",
        "assumption": "external C implementation and its vow are not DSA-proven",
    }


def cmd_build_native(args):
    from src.dsa.range_proof import verify_int_range
    from src.dsa.native_proof import verify_native_semantics
    from src.dsa.solver import DSA_SEMANTICS
    from src.lower.lower import LOWERING_SEMANTICS, NativeLoweringError, lower_native_act

    try:
        selected_file = getattr(args, "file", None)
        loaded = load_project([selected_file]) if selected_file else load_project()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return EXIT["syntax"]
    if not loaded:
        print("no .sx source files found", file=sys.stderr)
        return EXIT["syntax"]

    link_sources = [Path(value) for value in (getattr(args, "link_source", None) or [])]
    native_root = Path("native").resolve()
    for link_source in link_sources:
        try:
            link_source.resolve().relative_to(native_root)
        except ValueError:
            print(f"source domain error: hand-written C implementations must be under native/: {link_source}", file=sys.stderr)
            return EXIT["syntax"]
        if (
            link_source.is_absolute()
            or not link_source.is_file()
            or link_source.suffix.lower() != ".c"
            or link_source.name.endswith(".gen.c")
            or ".." in link_source.parts
        ):
            print(f"source domain error: --link-source accepts only existing hand-written .c files under native/: {link_source}", file=sys.stderr)
            return EXIT["syntax"]
        if link_source.with_suffix(".sx").exists():
            print(f"source domain error: .sx/.c basename collision is forbidden: {link_source}", file=sys.stderr)
            return EXIT["syntax"]
    if link_sources and not any(
        act.foreign for _, source_program in loaded for act in source_program.acts
    ):
        print("source domain error: native C sources may only be linked for foreign acts", file=sys.stderr)
        return EXIT["syntax"]
    native_headers = sorted(Path("native").rglob("*.h")) if native_root.exists() else []

    compiler = shutil.which(args.cc)
    if not compiler:
        print(f"native C compiler not found: {args.cc}", file=sys.stderr)
        return EXIT["audit"]
    version_run = subprocess.run([compiler, "--version"], capture_output=True, text=True)
    toolchain = (version_run.stdout or version_run.stderr).splitlines()[0] if version_run.returncode == 0 else args.cc
    flags = ["-std=c11", "-O2", "-fPIC", "-shared"]

    source_files = {
        Path(path).as_posix(): hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for path, _ in loaded
    }
    link_source_hashes = {
        path.as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in link_sources
    }
    header_hashes = {
        path.as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in native_headers
    }
    shera_source_hash = source_files_hash(source_files)
    native_implementation_hashes = {**link_source_hashes, **header_hashes}
    aggregate_hash = (
        sha256_payload({
            "shera_source_files_hash": shera_source_hash,
            "native_implementation_files": dict(sorted(native_implementation_hashes.items())),
        })
        if native_implementation_hashes else shera_source_hash
    )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    if temporary.exists():
        shutil.rmtree(temporary)
    temporary.mkdir(parents=True, exist_ok=True)

    ledger = {
        "schema_version": 1,
        "source_files_hash": aggregate_hash,
        "dsa_semantics": DSA_SEMANTICS,
        "lowering_semantics": LOWERING_SEMANTICS,
        "toolchain": toolchain,
        "flags": flags,
        "link_sources": [path.as_posix() for path in link_sources],
        "link_source_hashes": link_source_hashes,
        "header_hashes": header_hashes,
        "shera_source_files_hash": shera_source_hash,
        "compiler_invocations": [],
        "acts": [],
        "artifact_emitted": False,
    }

    def reject(status, act_name, reason, exit_code):
        ledger["status"] = status
        rejection = {"act": act_name, "reason": reason}
        candidate = next(
            (act for _, source_program in loaded for act in source_program.acts if act.name == act_name),
            None,
        )
        if candidate is not None:
            rejection["kind"] = "foreign" if candidate.foreign else "shera"
            if candidate.foreign:
                rejection["boundary_guards"] = _foreign_boundary_record(candidate)
                rejection["assumption_recorded"] = True
        ledger["rejection"] = rejection
        (temporary / "ledger.json").write_text(
            json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        if output.exists():
            shutil.rmtree(output)
        temporary.replace(output)
        print(json.dumps(ledger, indent=2, ensure_ascii=False), file=sys.stderr)
        return exit_code

    for path, source_program in loaded:
        program = source_program
        if program.brings:
            try:
                program = load_linked_project(path).program
            except ModuleResolutionError as exc:
                return reject("REJECTED", str(path), str(exc), EXIT["module"])
        checked = check(program)
        if checked.errors:
            invalid_foreign = next((act for act in program.acts if act.foreign), None)
            failed_act = invalid_foreign.name if invalid_foreign is not None else str(path)
            return reject("REJECTED", failed_act, "; ".join(checked.errors), EXIT["type"])

        for act in program.acts:
            semantic_report, semantic_proof = verify_native_semantics(
                program, act, aggregate_hash, tier=getattr(args, "tier", 2)
            )
            semantic = semantic_report.to_dict()
            if semantic.get("verdict") == "BREACH":
                return reject("BREACH", act.name, semantic.get("explanation") or "DSA semantic BREACH", EXIT["breach"])
            strict_policy = bool(
                getattr(args, "strict", False)
                or getattr(args, "policy", "development") == "strict"
            )
            if strict_policy and semantic.get("verdict") != "PROVEN":
                return reject("UNKNOWN", act.name, semantic.get("explanation") or "strict native build requires PROVEN", EXIT["unknown"])
            if act.foreign and not link_sources:
                return reject(
                    "REJECTED", act.name,
                    "foreign act requires --link-source with a C implementation",
                    EXIT["type"],
                )

            range_report = None
            range_proof = None
            if _native_contains_int(act):
                range_report, range_proof = verify_int_range(program, act, aggregate_hash, tier=3)
                if range_report.verdict == "BREACH":
                    return reject("BREACH", act.name, range_report.explanation or "Int range BREACH", EXIT["breach"])
                if range_report.verdict != "PROVEN" or range_proof is None:
                    return reject("UNKNOWN", act.name, range_report.explanation or "Int requires an actual DSA range proof", EXIT["unknown"])

            elide_guards = semantic.get("verdict") == "PROVEN" and semantic_proof is not None
            try:
                c_source = lower_native_act(
                    act,
                    source_files_hash=aggregate_hash,
                    dsa_semantics=DSA_SEMANTICS,
                    range_proof=range_proof,
                    semantic_proof=semantic_proof,
                    elide_guards=elide_guards,
                )
            except NativeLoweringError as exc:
                return reject("REJECTED", act.name, str(exc), EXIT["type"])

            safe_name = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in f"{program.realm}_{act.name}")
            c_name = f"{safe_name}.gen.c"
            c_path = temporary / c_name
            binary_path = temporary / f"{safe_name}.so"
            c_path.write_text(c_source, encoding="utf-8")
            compile_inputs = [str(c_path)]
            if act.foreign:
                compile_inputs.extend(str(path) for path in link_sources)
            compiler_argv = [compiler, *flags, *compile_inputs, "-o", str(binary_path)]
            ledger["compiler_invocations"].append({
                "act": act.name,
                "inputs": compile_inputs,
                "output": str(binary_path),
            })
            compiled = subprocess.run(
                compiler_argv,
                capture_output=True, text=True
            )
            if compiled.returncode != 0:
                reason = (compiled.stderr or compiled.stdout or "C compiler failed").strip()
                return reject("REJECTED", act.name, reason, EXIT["audit"])

            binary_hash = hashlib.sha256(binary_path.read_bytes()).hexdigest()
            ledger["acts"].append({
                "act": act.name,
                "verdict": semantic.get("verdict", "UNKNOWN"),
                "tier": semantic.get("tier", 3),
                "range_verdict": range_report.verdict if range_report else "NOT_REQUIRED",
                "semantic_essence": semantic.get("essence"),
                "semantic_proof": "PROVEN" if semantic_proof is not None else "NOT_ISSUED",
                "guard_decision": "removed" if elide_guards else "retained",
                "guards_removed": bool(elide_guards),
                "lowering_semantics": LOWERING_SEMANTICS,
                "toolchain": toolchain,
                "flags": flags,
                "binary": binary_path.name,
                "binary_sha256": binary_hash,
                "guards_retained": not elide_guards,
                "kind": "foreign" if act.foreign else "shera",
                "ffi_boundary": bool(act.foreign),
                "foreign_symbol": act.foreign,
                "boundary_guards": _foreign_boundary_record(act),
                "assumption_recorded": bool(act.foreign),
                "ask_boundary_guards": len(act.asks) if act.foreign else 0,
                "vow_boundary_guards": len(act.vows) if act.foreign else 0,
            })

    ledger["status"] = "BUILT"
    ledger["artifact_emitted"] = True
    file_domains = {
        "verified_shera_sources": [
            {"path": path, "sha256": digest} for path, digest in sorted(source_files.items())
        ],
        "parser_inputs": sorted(source_files),
        "handwritten_c_sources": [
            {"path": path, "sha256": digest} for path, digest in sorted(link_source_hashes.items())
        ],
        "handwritten_c_headers": [
            {"path": path, "sha256": digest} for path, digest in sorted(header_hashes.items())
        ],
        "generated_c_sources": [
            (output / Path(item["inputs"][0]).name).as_posix()
            for item in ledger["compiler_invocations"]
        ],
        "compiler_inputs": [
            {"act": item["act"], "files": item["inputs"]}
            for item in ledger["compiler_invocations"]
        ],
    }
    ledger["file_domains"] = file_domains
    manifest = {
        "source_files_hash": aggregate_hash,
        "dsa_semantics": DSA_SEMANTICS,
        "lowering_semantics": LOWERING_SEMANTICS,
        "toolchain": toolchain,
        "flags": flags,
        "link_sources": [path.as_posix() for path in link_sources],
        "link_source_hashes": link_source_hashes,
        "header_hashes": header_hashes,
        "shera_source_files_hash": shera_source_hash,
        "compiler_invocations": ledger["compiler_invocations"],
        "file_domains": file_domains,
        "acts": ledger["acts"],
    }
    (temporary / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (temporary / "ledger.json").write_text(
        json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if output.exists():
        shutil.rmtree(output)
    temporary.replace(output)
    print(json.dumps({
        "status": "BUILT",
        "acts": len(ledger["acts"]),
        "source_files_hash": aggregate_hash,
        "lowering_semantics": LOWERING_SEMANTICS,
        "output": str(output),
        "ledger": str(output / "ledger.json"),
    }, indent=2))
    return 0


def cmd_run(args):
    try:
        if args.policy=="strict":
            trust=verify_trusted_execution(
                ".shera/build/artifact.json",".shera/ledger.json",args.file,
                args.policy_file,project_root=Path.cwd()
            )
        else:
            trust=None
        linked=load_linked_project(args.file)
    except (ModuleResolutionError,TrustArtifactError) as e:
        print(f"trust/module error: {e}",file=sys.stderr)
        return EXIT["audit"] if isinstance(e,TrustArtifactError) else EXIT["module"]
    p=linked.program
    check_or_exit(p)
    try:
        argv=json.loads(args.args) if args.args else []
        reports,_=verify_with_cache(p,args.tier)
        if any(item["verdict"]=="BREACH" for item in reports):
            print(json.dumps({"status":"BREACH","tier":args.tier,"reports":reports,
                              "summary":"; ".join(verification_summary(x) for x in reports if x.get("verdict")=="BREACH")},ensure_ascii=False),file=sys.stderr)
            return EXIT["breach"]
        if args.tier==3 and any(item["verdict"]!="PROVEN" for item in reports):
            print(json.dumps({"status":"UNKNOWN","tier":3,"reports":reports,
                              "summary":"; ".join(verification_summary(x) for x in reports if x.get("verdict")=="UNKNOWN")},ensure_ascii=False),file=sys.stderr)
            return EXIT["unknown"]
        value=run_program(p,args.act,argv)
        print(json.dumps({"result":value,"tier":args.tier,"verification":reports,
                          "runtime_guards":"ACTIVE","linked_realms":list(linked.order),
                          "trust":trust},ensure_ascii=False))
        return 0
    except (RuntimeGuardError,ValueError,IndexError,KeyError,ZeroDivisionError) as e:
        print(f"runtime guard: {e}",file=sys.stderr); return EXIT["runtime"]

def cmd_mutate(args):
    paths=[args.file] if args.file else project_files()
    try: loaded=load_project(paths)
    except ValueError as e: print(e,file=sys.stderr); return EXIT["syntax"]
    reports=[]; total_killed=0; total_gap=0
    for path,entry_program in loaded:
        p=entry_program
        if p.brings:
            try:
                p=load_linked_project(path).program
            except ModuleResolutionError as e:
                print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
        check_or_exit(p)
        for act in p.acts:
            r=mutation_report(p,act,args.tier); r["file"]=str(path); reports.append(r); total_killed+=r["killed"]; total_gap+=r["survived_spec_gap"]
    score=total_killed/(total_killed+total_gap) if total_killed+total_gap else None
    print(json.dumps({"mode":"suggest","threshold":0.8,"score":score,"acts":reports},indent=2,ensure_ascii=False))
    return 0 if score is not None and score>=0.8 else EXIT["mutation"]

def cmd_audit(args):
    result=Ledger().audit(args.policy)
    if args.policy=="strict":
        try:
            artifact=json.loads(Path(".shera/build/artifact.json").read_text(encoding="utf-8"))
            ledger=json.loads(Path(".shera/ledger.json").read_text(encoding="utf-8"))
            failures=verify_pair(artifact,ledger)
            policy=load_policy("strict.policy")
            failures.extend(evaluate_policy(artifact,ledger,policy))
            if failures:
                result={"verdict":"FAIL","policy":"strict","failures":failures,
                        "entry_count":len(ledger.get("entries",[]))}
            else:
                result={"verdict":"PASS","policy":"strict","failures":[],
                        "entry_count":len(ledger.get("entries",[])),
                        "artifact_sha256":artifact["binding"]["artifact_sha256"],
                        "ledger_sha256":ledger["binding"]["ledger_sha256"]}
        except (OSError,json.JSONDecodeError,KeyError,TrustArtifactError) as exc:
            result={"verdict":"FAIL","policy":"strict","failures":[str(exc)],"entry_count":0}
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 0 if result["verdict"]=="PASS" else EXIT["audit"]

def cmd_sgr(args):
    p=read_program(args.file); check_or_exit(p)
    reports,_=verify_with_cache(p,args.tier)
    payload=[]
    for a,report in zip(p.acts,reports):
        trust={"assumed":[s.expr.value for s in a.body if s.kind=="assumed"],"foreign":[a.foreign] if a.foreign else []}
        payload.append(act_sgr(p,a,args.tier,trust,report))
    if args.output:
        dest=Path(".shera/cache"); dest.mkdir(parents=True,exist_ok=True)
        for x in payload: (dest/(x["essence"]+".sgr.json")).write_text(json.dumps(x,indent=2,ensure_ascii=False))
    print(json.dumps(payload,indent=2,ensure_ascii=False)); return 0

def cmd_bench(args):
    from src.cli.bench import run_benchmarks
    results=run_benchmarks()
    print(json.dumps(results,indent=2,ensure_ascii=False))
    return 0

def parse_tier(value):
    if value=="auto": return value
    try: tier=int(value)
    except (TypeError,ValueError) as exc:
        raise argparse.ArgumentTypeError("tier must be 1, 2, 3, or auto") from exc
    if tier not in (1,2,3):
        raise argparse.ArgumentTypeError("tier must be 1, 2, 3, or auto")
    return tier

def make_parser():
    p=argparse.ArgumentParser(prog="shera",description="Shera v0.1 semantic-contract language tools")
    subs=p.add_subparsers(dest="command",required=True)
    s=subs.add_parser("parse"); s.add_argument("file"); s.set_defaults(func=cmd_parse)
    s=subs.add_parser("check"); s.add_argument("file"); s.set_defaults(func=cmd_check)
    s=subs.add_parser("verify"); s.add_argument("--tier",type=parse_tier,choices=(1,2,3,"auto"),default=2); s.add_argument("file"); s.add_argument("--format",choices=("json","text"),default="json"); s.set_defaults(func=cmd_verify)
    s=subs.add_parser("build"); s.add_argument("--tier",type=parse_tier,choices=(1,2,3,"auto"),default=2); s.add_argument("--strict",action="store_true",help="reject any non-PROVEN obligation"); s.add_argument("--policy",choices=("development","strict"),default="development"); s.add_argument("--policy-file",default="strict.policy"); s.set_defaults(func=cmd_build)
    s=subs.add_parser("build-native"); s.add_argument("file",nargs="?"); s.add_argument("--output",default=".shera/native"); s.add_argument("--cc",default="cc"); s.add_argument("--tier",type=int,choices=(2,3),default=2); s.add_argument("--strict",action="store_true",help="legacy alias for --policy=strict"); s.add_argument("--policy",choices=("development","strict"),default="development"); s.add_argument("--link-source",action="append",default=[],help="C source file linked into foreign native stubs; may be repeated"); s.set_defaults(func=cmd_build_native)
    s=subs.add_parser("run"); s.add_argument("file"); s.add_argument("--act"); s.add_argument("--args",help="JSON array of positional arguments"); s.add_argument("--tier",type=int,choices=(1,2,3),default=1); s.add_argument("--policy",choices=("development","strict"),default="development"); s.add_argument("--policy-file",default="strict.policy"); s.set_defaults(func=cmd_run)
    s=subs.add_parser("mutate"); s.add_argument("--suggest",action="store_true",default=True); s.add_argument("--tier",type=int,choices=(1,2,3),default=2); s.add_argument("file",nargs="?"); s.set_defaults(func=cmd_mutate)
    s=subs.add_parser("audit"); s.add_argument("--policy",choices=("production","development","strict"),default="production"); s.set_defaults(func=cmd_audit)
    s=subs.add_parser("sgr"); s.add_argument("file"); s.add_argument("--tier",type=int,choices=(1,2,3),default=1); s.add_argument("--output",action="store_true"); s.set_defaults(func=cmd_sgr)
    s=subs.add_parser("bench"); s.set_defaults(func=cmd_bench)
    return p

def main(argv=None):
    args=make_parser().parse_args(argv)
    try: return args.func(args)
    except SystemExit: raise
    except Exception as e:
        print(f"internal error: {e}",file=sys.stderr)
        if "SHERA_DEBUG" in __import__("os").environ: traceback.print_exc()
        return 1

if __name__=="__main__": raise SystemExit(main())
