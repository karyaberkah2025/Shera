from __future__ import annotations
import argparse, copy, ctypes, hashlib, json, os, shutil, stat, subprocess, sys, tempfile, time, traceback
from pathlib import Path
from src.parser.parser import parse, ParseError
from src.compiler.monomorphize import monomorphize_program, GenericInstantiationError
from src.lexer.lexer import LexError
from src.checker.checker import check
from src.dsa.solver import verify_program, solver_version, DSA_SEMANTICS
from src.cache.essence import essence_hash, act_context_hash
from src.cache.proof_cache import ProofCache
from src.ledger.ledger import Ledger, collect_entries
from src.ledger.trust import (TrustArtifactError, load_policy, evaluate_policy, seal_pair, verify_pair, verify_trusted_execution, source_files_hash, sha256_payload)
from src.sgr.emit import act_sgr
from src.lower.lower import lower_act, TEXT_LOWERING_SEMANTICS
from src.interp.interpreter import run_program, RuntimeGuardError, Interpreter
from src.runtime.capabilities import HostFunctionRegistry
from src.runtime.filesystem import FilesystemReadBroker, FilesystemWriteBroker, MAX_WRITE_TEXT_BYTES
from src.mutate.mutate import mutation_report
from src.modules.loader import load_linked_project, ModuleResolutionError, parse_bring
from src.dx.format import format_source
from src.dx.docs import render_docs
from src.ledger.module_trust import (
    ModuleLedgerError, build_module_ledger,
    read_module_ledger, verify_module_ledger, write_module_ledger,
)

COMPILER_VERSION="0.3.1"

# Keep each fd-backed dlopen path unique for this process. glibc may cache
# /proc/self/fd/N by its pathname while a CDLL remains loaded; reusing N for a
# different artifact can return the prior handle. Retaining the duplicate fd
# also preserves the exact verified inode for the lifetime of that handle.
_NATIVE_FD_KEEPALIVE = []

EXIT={"syntax":2,"type":3,"breach":4,"unknown":5,"runtime":6,"mutation":7,"audit":8,"module":9,"test":10}

def load_cli_policy(path: str | Path) -> dict:
    """Load a project policy, falling back to the repository policy for isolated CLI callers.

    Embedded callers may execute Shera from a temporary working directory. A missing
    implicit default must not turn unrelated compile/run operations into audit failures.
    An explicitly present project policy always takes precedence.
    """
    candidate = Path(path)
    if not candidate.exists() and not candidate.is_absolute():
        repository_default = Path(__file__).resolve().parents[2] / candidate
        if repository_default.exists():
            candidate = repository_default
    return load_policy(candidate)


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
    return sorted(p for p in root.rglob("*.sx") if not any(x in p.parts for x in (".git",".shera","build",".venv","venv","tests","bench","suite","history")))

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

def check_or_exit(program, policy=None):
    r=check(program, policy=policy)
    for w in r.warnings: print(f"warning: {w}",file=sys.stderr)
    if r.errors:
        for e in r.errors: print(f"type error: {e}",file=sys.stderr)
        raise SystemExit(EXIT["type"])
    return r

AUTO_TIER_POLICY="auto-v1"

def verify_with_cache(program,tier=2,cache=None,tier_policy="manual-v1",checker_policy=None):
    cache=cache if cache is not None else ProofCache()
    reports=[]; hits=0
    if tier>=2:
        validation=check(program, policy=checker_policy)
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


def verify_with_auto_tier(program,cache=None,checker_policy=None):
    """Verify each vow at Tier 2; escalate only solver-resolvable UNKNOWN to Tier 3."""
    cache=cache if cache is not None else ProofCache()
    validation=check(program, policy=checker_policy)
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
    try:
        policy=load_cli_policy(args.policy_file)
    except (OSError,ValueError,json.JSONDecodeError) as e:
        print(f"policy error: {e}",file=sys.stderr); return EXIT["audit"]
    try:
        program=monomorphize_program(linked.program)
    except GenericInstantiationError as exc:
        print(f"generic instantiation error: {exc}",file=sys.stderr); return EXIT["type"]
    r=check_or_exit(program, policy=policy)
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
    rendered = []
    for item in failures:
        if isinstance(item, dict):
            location = item.get("location", "lokasi modul tidak tersedia")
            module = item.get("module", "modul")
            reason = item.get("reason", "kebijakan tidak terpenuhi")
            rendered.append(
                f"{location}: modul {module} ditolak ({reason}); saran: "
                "perbaiki kewajiban DSA hingga PROVEN dan tingkatkan mutation_score "
                "menjadi sekurang-kurangnya 0.80, atau nyatakan asumsi yang tepat "
                "secara eksplisit pada root policy."
            )
        else:
            rendered.append(str(item))
    details = "; ".join(rendered) or "policy tidak menerima build"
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


def _bring_import_chains(entry_realm, modules):
    chains = {}

    def visit(realm, chain, stack):
        program = modules[realm]
        for raw_bring in program.brings:
            dependency = parse_bring(raw_bring).realm
            next_chain = [*chain, dependency]
            chains.setdefault(dependency, next_chain)
            if dependency not in stack:
                visit(dependency, next_chain, [*stack, dependency])

    visit(entry_realm, [entry_realm], [entry_realm])
    return chains


def _module_source_path_for_realm(project_root, realm):
    parts = realm.split(".")
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise ModuleResolutionError(f"invalid module realm for source path: {realm!r}")
    if parts[0] == "std":
        if len(parts) < 2:
            raise ModuleResolutionError("the std realm requires a module name")
        return Path(project_root).resolve() / "stdlib" / Path(*parts[1:]).with_suffix(".sx")
    return Path(project_root).resolve() / Path(*parts).with_suffix(".sx")


def _bring_module_contexts(loaded):
    """Collect imported module source paths and every root-to-dependency chain."""
    root = Path.cwd().resolve()
    source_by_realm = {
        program.realm: (Path(path), program)
        for path, program in loaded
    }
    chains_by_realm = {}
    for path, entry_program in loaded:
        if not entry_program.brings:
            continue
        linked = load_linked_project(path)
        chains = _bring_import_chains(entry_program.realm, linked.modules)
        for realm, module_program in linked.modules.items():
            source_by_realm.setdefault(
                realm, (_module_source_path_for_realm(root, realm), module_program)
            )
        for realm in linked.order:
            if realm == entry_program.realm:
                continue
            chains_by_realm.setdefault(realm, set()).add(
                " -> ".join(chains.get(realm, [entry_program.realm, realm]))
            )
    return source_by_realm, chains_by_realm


def _native_source_file_hashes(loaded):
    """Hash every source in the resolved native bring graph, including selected-file builds."""
    root = Path.cwd().resolve()
    sources = {}
    for path, program in loaded:
        source_path = Path(path).resolve()
        try:
            relative = source_path.relative_to(root).as_posix()
        except ValueError as exc:
            raise ModuleResolutionError(f"source is outside project root: {source_path}") from exc
        sources[relative] = hashlib.sha256(source_path.read_bytes()).hexdigest()
        if not program.brings:
            continue
        linked = load_linked_project(source_path)
        for realm in linked.order:
            module_path = _module_source_path_for_realm(root, realm)
            if not module_path.is_file():
                raise ModuleResolutionError(
                    f"resolved module source is missing for {realm}: {module_path}"
                )
            relative_module = module_path.relative_to(root).as_posix()
            sources[relative_module] = hashlib.sha256(module_path.read_bytes()).hexdigest()
    return dict(sorted(sources.items()))


def _resolve_bring_module_ledgers(
    loaded, *, strict, tier=2, threshold=0.8, assumptions=None
):
    assumptions = {
        (item["realm"], item["act"])
        for item in (assumptions or [])
        if isinstance(item, dict) and item.get("realm") and item.get("act")
    }
    root = Path.cwd().resolve()
    source_by_realm, chains_by_realm = _bring_module_contexts(loaded)
    records = {}
    failures = []

    for realm in sorted(chains_by_realm):
        source_info = source_by_realm.get(realm)
        chains = sorted(chains_by_realm[realm])
        chain_text = " | ".join(chains)
        if source_info is None:
            failures.append({
                "module": realm,
                "import_chain": chain_text,
                "reason": "UNKNOWN: imported source file is not part of the build source set",
            })
            continue

        source_path, module_program = source_info
        try:
            semantic_program = (
                load_linked_project(source_path).program
                if module_program.brings else module_program
            )
            expected = build_module_ledger(
                module_program, semantic_program, source_path, root,
                compiler_version=COMPILER_VERSION,
                dsa_semantics=DSA_SEMANTICS,
                tier=tier,
            )
            if strict:
                stored = read_module_ledger(root, realm)
                reasons = verify_module_ledger(stored, expected, threshold, assumptions)
                if reasons:
                    reason_text = "; ".join(reasons)
                    related_act = next(
                        (item for item in module_program.acts
                         if f"{realm}.{item.name}" in reason_text),
                        None,
                    )
                    source_line = related_act.line if related_act is not None else 1
                    failures.append({
                        "module": realm,
                        "import_chain": chain_text,
                        "location": f"{source_path}:{source_line}:1",
                        "reason": reason_text,
                    })
                    continue
            else:
                stored = expected
                write_module_ledger(root, stored)
            records[realm] = {"ledger": stored, "import_chains": chains}
        except (ModuleLedgerError, ModuleResolutionError, OSError, ValueError) as exc:
            failures.append({
                "module": realm,
                "import_chain": chain_text,
                "reason": f"UNKNOWN: {exc}",
            })

    return records, failures


def cmd_verify(args):
    try:
        linked=load_linked_project(args.file)
    except ModuleResolutionError as e:
        print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
    p=linked.program
    try:
        p=monomorphize_program(p)
    except GenericInstantiationError as exc:
        print(f"generic instantiation error: {exc}",file=sys.stderr); return EXIT["type"]
    try:
        policy=load_cli_policy(args.policy_file)
    except (OSError,ValueError,TrustArtifactError) as e:
        print(f"policy error: {e}",file=sys.stderr); return EXIT["audit"]
    check_or_exit(p, policy=policy)
    reports,_=verify_with_auto_tier(p,checker_policy=policy) if args.tier=="auto" else verify_with_cache(p,args.tier,checker_policy=policy)
    if args.format=="text":
        for report in reports: print(verification_summary(report))
    else:
        print(json.dumps(reports,indent=2,ensure_ascii=False))
    if args.tier==1: return 0
    if any(x["verdict"]=="BREACH" for x in reports): return EXIT["breach"]
    if any(x["verdict"]=="UNKNOWN" for x in reports): return EXIT["unknown"]
    return 0
def cmd_build(args):
    dependency_manifests = getattr(args, "dependency_manifest", None) or []
    if dependency_manifests:
        public_key = getattr(args, "package_public_key", None) or os.environ.get("SHERA_PACKAGE_TRUST_PUBLIC_KEY")
        if not public_key:
            print("Build aborted: dependency failed strict trust verification", file=sys.stderr)
            print("missing --package-public-key or SHERA_PACKAGE_TRUST_PUBLIC_KEY", file=sys.stderr)
            return EXIT["audit"]
        dependency_sources = getattr(args, "dependency_source", None) or []
        for index, manifest in enumerate(dependency_manifests):
            source = dependency_sources[index] if index < len(dependency_sources) else None
            status = cmd_pkg_verify(argparse.Namespace(manifest=manifest, public_key=public_key, source=source))
            if status != 0:
                print("Build aborted: dependency failed strict trust verification", file=sys.stderr)
                return EXIT["audit"]
    try: loaded=load_project()
    except ValueError as e: print(e,file=sys.stderr); return EXIT["syntax"]
    if not loaded: print("no .sx source files found",file=sys.stderr); return EXIT["syntax"]
    auto_mode=args.tier=="auto"
    if hasattr(args, "policy_file"):
        try:
            capability_policy=load_cli_policy(args.policy_file)
        except (OSError,ValueError,TrustArtifactError) as exc:
            print(f"policy error: {exc}",file=sys.stderr); return EXIT["audit"]
    else:
        capability_policy={}
    strict_policy = None
    module_ledgers = {}
    if args.policy == "strict":
        try:
            strict_policy = load_cli_policy(args.policy_file)
            module_ledgers, bring_failures = _resolve_bring_module_ledgers(
                loaded, strict=True, tier=args.tier,
                threshold=float(strict_policy["mutation_threshold"]),
                assumptions=strict_policy.get("assume", []),
            )
        except TrustArtifactError as exc:
            print(f"trust policy error: {exc}", file=sys.stderr)
            return EXIT["audit"]
        except (ModuleResolutionError, ModuleLedgerError, OSError, ValueError) as exc:
            print(f"module trust policy error: {exc}", file=sys.stderr)
            return EXIT["audit"]
        if bring_failures:
            print(json.dumps({
                "status": "POLICY_REJECTED",
                "policy": strict_policy.get("name", "strict"),
                "failures": bring_failures,
                "summary": "Ditolak: satu atau lebih modul bring tidak memiliki bukti mutation yang valid.",
                "artifact_emitted": False,
            }, indent=2, ensure_ascii=False), file=sys.stderr)
            return EXIT["audit"]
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
        try:
            p=monomorphize_program(p)
        except GenericInstantiationError as exc:
            print(f"generic instantiation error in {path}: {exc}",file=sys.stderr); return EXIT["type"]
        r=check(p, policy=capability_policy)
        if r.errors:
            print(json.dumps({"file":str(path),"realm":p.realm,"errors":r.errors},indent=2),file=sys.stderr); return EXIT["type"]
        if auto_mode:
            reports,_=(
                verify_with_auto_tier(p,checker_policy=capability_policy)
                if capability_policy.get("capabilities")
                else verify_with_auto_tier(p)
            )
        else:
            reports,_=(
                verify_with_cache(p,args.tier,checker_policy=capability_policy)
                if capability_policy.get("capabilities")
                else verify_with_cache(p,args.tier)
            )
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
        if args.policy == "development" and file_label == "verified":
            file_label = "verified-partial"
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

    if args.policy == "development":
        try:
            module_ledgers, bring_failures = _resolve_bring_module_ledgers(
                loaded, strict=False, tier=args.tier,
            )
        except (ModuleLedgerError, ModuleResolutionError, OSError, ValueError) as exc:
            print(f"module trust ledger error: {exc}", file=sys.stderr)
            return EXIT["audit"]
        if bring_failures:
            print(json.dumps({
                "status": "MODULE_LEDGER_FAILED",
                "failures": bring_failures,
                "artifact_emitted": False,
            }, indent=2, ensure_ascii=False), file=sys.stderr)
            return EXIT["audit"]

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
        "module_ledgers":[module_ledgers[realm] for realm in sorted(module_ledgers)],
    }
    artifact_hash=sha256_payload(artifact)
    audit_chain={
        "dsa_semantics":DSA_SEMANTICS,
        "source_files_hash":aggregate_source_hash,
        "artifact_hash":artifact_hash,
        "compiler_version":COMPILER_VERSION,
        "acts":audit_acts,
        "obligations":audit_obligations,
        "module_ledgers":[
            {
                "realm":module_ledgers[realm]["ledger"]["module"]["realm"],
                "module_artifact_sha256":module_ledgers[realm]["ledger"]["module_artifact_sha256"],
                "import_chains":module_ledgers[realm]["import_chains"],
            }
            for realm in sorted(module_ledgers)
        ],
    }
    ledger_payload=Ledger(spec_version="0.1.2").write(entries,audit_chain=audit_chain)
    try:
        if args.policy=="strict":
            policy=strict_policy or load_cli_policy(args.policy_file)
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
    if args.policy == "development":
        label = "unverified" if args.tier == 1 else "verified-partial"
    elif auto_mode:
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
    list_parameters = {param.name for param in act.params if str(param.type) == "List<Int>"}
    if (
        any(str(param.type) == "Int" for param in act.params)
        or str(act.return_type) in ("Int", "Result<Int,Int>")
    ):
        return True
    def scan_expr(expr):
        if expr is None:
            return False
        if expr.kind == "list" or expr.kind == "member":
            return True
        if (
            expr.kind == "call" and expr.children
            and expr.children[0].kind == "ident"
            and expr.children[0].value in list_parameters
        ):
            return True
        return any(scan_expr(child) for child in expr.children)
    def scan_block(statements):
        for stmt in statements:
            if stmt.type is not None and str(stmt.type) in ("Int", "List<Int>"):
                return True
            if scan_expr(stmt.expr) or scan_block(stmt.body):
                return True
            for pattern, arm in stmt.arms:
                if hasattr(pattern, "kind") and scan_expr(pattern):
                    return True
                if isinstance(arm, list) and scan_block(arm):
                    return True
                if hasattr(arm, "kind") and scan_expr(arm):
                    return True
        return False
    return scan_block(act.body)


def _native_requires_f3a2(act, program):
    shape_names = {shape.name for shape in program.shapes}
    advanced_types = shape_names
    list_parameter_names = {param.name for param in act.params if str(param.type) == "List<Int>"}
    if (
        any(str(param.type) in advanced_types for param in act.params)
        or str(act.return_type) in advanced_types
    ):
        return True
    def scan_expr(expr):
        if expr is None:
            return False
        if expr.kind in ("list", "member"):
            return True
        if (
            expr.kind == "call" and expr.children
            and expr.children[0].kind == "ident"
            and expr.children[0].value in list_parameter_names
        ):
            return True
        if expr.kind == "call" and expr.children:
            target = expr.children[0]
            if target.kind == "ident" and target.value in {
                variant for shape in program.shapes for variant, _ in shape.variants
            }:
                return True
        return any(scan_expr(child) for child in expr.children)
    def scan_block(statements):
        for stmt in statements:
            if stmt.kind in ("match", "loop", "iter"):
                return True
            if stmt.type is not None and str(stmt.type) in advanced_types:
                return True
            if scan_expr(stmt.expr) or scan_block(stmt.body):
                return True
            for pattern, arm in stmt.arms:
                if hasattr(pattern, "kind") and scan_expr(pattern):
                    return True
                if isinstance(arm, list) and scan_block(arm):
                    return True
                if hasattr(arm, "kind") and scan_expr(arm):
                    return True
        return False
    return scan_block(act.body) or any(scan_expr(expr) for expr in [*act.asks, *act.vows])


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



def _native_exe_wrapper(act, *, runtime_guard=True):
    """Emit scalar argv parsing and scalar/Result JSON output; pact failures map to exit 6."""
    from src.lower.lower import NativeLoweringError

    scalar_types = {"Bool", "Int", "Int8", "Int16", "Int32", "Int64"}
    for param in act.params:
        if str(param.type) not in scalar_types:
            raise NativeLoweringError(
                f"--exe accepts scalar argv parameters only; {param.name} has type {param.type}"
            )
    return_type = str(act.return_type)
    if return_type not in scalar_types and return_type != "Result<Int,Int>":
        raise NativeLoweringError(
            f"--exe accepts scalar returns or certified Result<Int,Int>; {act.name} returns {return_type}"
        )

    c_types = {
        "Bool": "bool", "Int": "int64_t", "Int8": "int8_t",
        "Int16": "int16_t", "Int32": "int32_t", "Int64": "int64_t",
        "Result<Int,Int>": "shera_result_int_int",
    }
    bounds = {
        "Int": ("INT64_MIN", "INT64_MAX"),
        "Int8": ("INT8_MIN", "INT8_MAX"),
        "Int16": ("INT16_MIN", "INT16_MAX"),
        "Int32": ("INT32_MIN", "INT32_MAX"),
        "Int64": ("INT64_MIN", "INT64_MAX"),
    }
    declarations = []
    parsing = []
    call_args = []
    for index, param in enumerate(act.params, start=1):
        name = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in param.name)
        typ = str(param.type)
        declarations.append(f"    {c_types[typ]} {name};")
        call_args.append(name)
        if typ == "Bool":
            parsing.append(
                f'    if (strcmp(argv[{index}], "true") == 0) {name} = true; '
                f'else if (strcmp(argv[{index}], "false") == 0) {name} = false; '
                f'else {{ fprintf(stderr, "invalid Bool argument: {param.name}\\n"); return 64; }}'
            )
        else:
            raw = f"_shera_arg_{index}"
            end = f"_shera_end_{index}"
            parsing.extend([
                f"    errno = 0; char *{end} = NULL; long long {raw} = strtoll(argv[{index}], &{end}, 10);",
                f"    if (errno != 0 || {end} == argv[{index}] || *{end} != 0 || "
                f"{raw} < (long long){bounds[typ][0]} || {raw} > (long long){bounds[typ][1]}) "
                f'{{ fprintf(stderr, "invalid {typ} argument: {param.name}\\n"); return 64; }}',
                f"    {name} = ({c_types[typ]}){raw};",
            ])

    function = "shera_" + "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in act.name)
    result_type = c_types[return_type]
    call = f"{function}({', '.join(call_args)})"
    if return_type == "Bool":
        output = '    printf("{\\"result\\":%s}\\n", shera_result ? "true" : "false");'
    elif return_type == "Result<Int,Int>":
        output = (
            '    if (shera_result.tag == 0) printf("{\\"result\\":{\\"tag\\":\\"ResultOk\\",\\"values\\":[%lld]}}\\n", (long long)shera_result.value); '
            'else if (shera_result.tag == 1) printf("{\\"result\\":{\\"tag\\":\\"ResultErr\\",\\"values\\":[%lld]}}\\n", (long long)shera_result.value); '
            'else { fprintf(stderr, "invalid native Result tag\\n"); return 70; }'
        )
    else:
        output = '    printf("{\\"result\\":%lld}\\n", (long long)shera_result);'
    lines = [
        "#include <stdio.h>", "#include <string.h>", "#include <errno.h>",
    ]
    if runtime_guard:
        lines.append("#include <setjmp.h>")
    lines.append("int main(int argc, char **argv) {")
    lines.append(
        f'    if (argc != {len(act.params) + 1}) {{ fprintf(stderr, "expected {len(act.params)} scalar argument(s)\\n"); return 64; }}'
    )
    lines.extend(declarations)
    lines.extend(parsing)
    if runtime_guard:
        lines.extend([
            "    if (setjmp(shera_native_guard_env) != 0) {",
            "        shera_native_guard_env_active = 0;",
            '        fprintf(stderr, "runtime guard failure\\n"); return 6;',
            "    }",
            "    shera_native_guard_env_active = 1;",
        ])
    lines.append(f"    {result_type} shera_result = {call};")
    if runtime_guard:
        lines.append("    shera_native_guard_env_active = 0;")
    lines.extend([output, "    return 0;", "}"])
    return "\n" + "\n".join(lines) + "\n"


def _native_audit_chain(loaded, source_hash, module_ledgers, tier=2, native_acts=None):
    """Rebuild project audit evidence from the source programs used by native lowering."""
    audit_acts = []
    audit_obligations = []
    obligation_queries = []
    for path, entry_program in sorted(loaded, key=lambda item: Path(item[0]).as_posix()):
        program = entry_program
        if program.brings:
            program = load_linked_project(path).program
        program = monomorphize_program(program)
        reports = [report.to_dict() for report in verify_program(program, tier, export_queries=True)]
        for act, report in zip(program.acts, reports):
            used_tier = report.get("tier_used", report.get("tier", 2))
            obligations = report.get("obligations") or [{
                "obligation_expression": "<act-contract>",
                "verdict": report.get("verdict", "UNKNOWN"),
                "tier_used": used_tier,
                "tiers_attempted": report.get("tiers_attempted", [used_tier]),
                "solver": report.get("solver"),
                "counter_example": report.get("counter_example"),
                "guard_decision": "retained",
            }]
            first_obligation_id = None
            for index, obligation in enumerate(obligations):
                obligation_id = obligation.get("obligation_id", f"{program.realm}.{act.name}.{index}")
                if first_obligation_id is None:
                    first_obligation_id = obligation_id
                audit_obligations.append({
                    "id": obligation_id,
                    "realm": program.realm,
                    "act": act.name,
                    "scope": "act-contract" if obligation.get("obligation_expression") in ("<act-contract>", "<missing vow>") else "vow",
                    "expression": obligation.get("obligation_expression"),
                    "verdict": obligation.get("verdict", "UNKNOWN"),
                    "tier": obligation.get("tier_used", used_tier),
                    "tier_used": obligation.get("tier_used", used_tier),
                    "tiers_attempted": obligation.get("tiers_attempted", [used_tier]),
                    "solver": obligation.get("solver"),
                    "counter_example": obligation.get("counter_example"),
                    "guard_decision": obligation.get("guard_decision", "retained"),
                })
            if report.get("smt2") is not None and first_obligation_id is not None:
                obligation_queries.append({
                    "id": first_obligation_id,
                    "realm": program.realm,
                    "act": act.name,
                    "smt2": report["smt2"],
                    "solver_settings": report["solver_settings"],
                })
            mutation = None
            mutation_error = None
            try:
                mutation = mutation_report(program, act, 2)
            except Exception as exc:
                mutation_error = f"{type(exc).__name__}: {exc}"
            audit_acts.append({
                "realm": program.realm,
                "act": act.name,
                "verdict": report.get("verdict", "UNKNOWN"),
                "tier": used_tier,
                "mutation_score": mutation.get("score") if mutation else None,
                "mutation_killed": mutation.get("killed") if mutation else None,
                "mutation_survived_spec_gap": mutation.get("survived_spec_gap") if mutation else None,
                "mutation_unknown": mutation.get("unknown") if mutation else None,
                "mutation_error": mutation_error,
            })
    native_act_map = {
        (item.get("realm"), item.get("act")): item
        for item in (native_acts or [])
        if isinstance(item, dict)
    }
    for (realm, act_name), native_act in sorted(native_act_map.items()):
        if native_act.get("range_verdict") not in ("PROVEN", "UNKNOWN", "BREACH"):
            continue
        range_id = f"{realm}::{act_name}::native-int64-range"
        audit_obligations.append({
            "id": range_id, "realm": realm, "act": act_name,
            "scope": "native-int64-range",
            "expression": native_act.get("range_obligation"),
            "verdict": native_act.get("range_verdict"),
            "tier": 3, "tier_used": 3, "tiers_attempted": [3],
            "solver": "dsa-range-z3", "counter_example": None,
            "guard_decision": "verified" if native_act.get("range_verdict") == "PROVEN" else "retained",
        })
        if native_act.get("range_smt2") is not None:
            obligation_queries.append({
                "id": range_id, "realm": realm, "act": act_name,
                "smt2": native_act["range_smt2"],
                "solver_settings": native_act["range_solver_settings"],
            })
    module_summary = []
    for item in module_ledgers:
        module = item["ledger"]["module"]
        module_summary.append({
            "realm": module["realm"],
            "module_artifact_sha256": item["ledger"]["module_artifact_sha256"],
            "import_chains": item["import_chains"],
        })
    return {
        "dsa_semantics": DSA_SEMANTICS,
        "source_files_hash": source_hash,
        "artifact_hash": sha256_payload({
            "source_files_hash": source_hash,
            "acts": audit_acts,
            "obligations": audit_obligations,
        }),
        "compiler_version": COMPILER_VERSION,
        "acts": audit_acts,
        "obligations": audit_obligations,
        "obligation_queries": obligation_queries,
        "module_ledgers": module_summary,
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

    link_sources = sorted((Path(value) for value in (getattr(args, "link_source", None) or [])), key=lambda item: item.as_posix())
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
    signing_key = getattr(args, "signing_key", None) or os.environ.get("SHERA_NATIVE_SIGNING_KEY")
    strict_policy = bool(
        getattr(args, "strict", False)
        or getattr(args, "policy", "development") == "strict"
    )
    module_ledgers = {}
    native_policy = None
    if any(program.brings for _, program in loaded):
        try:
            native_policy = load_cli_policy(getattr(args, "policy_file", "strict.policy"))
            if strict_policy and not native_policy.get("require_bring_mutation_gate", False):
                raise TrustArtifactError(
                    "strict native policy must enable require_bring_mutation_gate"
                )
            module_ledgers, bring_failures = _resolve_bring_module_ledgers(
                loaded,
                strict=strict_policy,
                tier=getattr(args, "tier", 2),
                threshold=float(native_policy["mutation_threshold"]),
                assumptions=native_policy.get("assume", []),
            )
        except (TrustArtifactError, ModuleLedgerError, ModuleResolutionError, OSError, ValueError) as exc:
            print(f"native bring trust policy error: UNKNOWN: {exc}", file=sys.stderr)
            return EXIT["audit"]
        if bring_failures:
            print(json.dumps({
                "status": "POLICY_REJECTED" if strict_policy else "MODULE_LEDGER_FAILED",
                "policy": native_policy.get("name", "strict"),
                "failures": bring_failures,
                "summary": "Native build ditolak: bukti mutation untuk graf bring tidak valid.",
                "artifact_emitted": False,
            }, indent=2, ensure_ascii=False), file=sys.stderr)
            return EXIT["audit"]
    if signing_key:
        try:
            signing_key = _external_key_path(signing_key, "private signing key")
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return EXIT["audit"]

    exe_mode = bool(getattr(args, "exe", False))
    target = getattr(args, "target", "native")
    if target not in ("native", "wasm32"):
        print(f"unsupported build target: {target}", file=sys.stderr)
        return EXIT["syntax"]
    if target == "wasm32":
        if exe_mode:
            print("wasm32 does not support --exe", file=sys.stderr)
            return EXIT["type"]
    compiler = shutil.which(args.cc)
    if not compiler:
        print(f"native C compiler not found: {args.cc}", file=sys.stderr)
        return EXIT["audit"]
    version_run = subprocess.run([compiler, "--version"], capture_output=True, text=True)
    toolchain = (version_run.stdout or version_run.stderr).splitlines()[0] if version_run.returncode == 0 else args.cc
    opt_level = getattr(args, "opt_level", "2")
    exe_mode = bool(getattr(args, "exe", False))
    if exe_mode and not signing_key:
        print("--exe requires an external Ed25519 signing key", file=sys.stderr)
        return EXIT["audit"]
    artifact_profile = os.environ.get("SHERA_NATIVE_ARTIFACT_PROFILE", "optimized")
    if artifact_profile not in ("optimized", "baseline"):
        print("SHERA_NATIVE_ARTIFACT_PROFILE must be optimized or baseline", file=sys.stderr)
        return EXIT["syntax"]
    if artifact_profile == "baseline" and os.environ.get("SHERA_NATIVE_MEASURE_BASELINE") != "1":
        print("baseline artifact profile is reserved for CI measurement", file=sys.stderr)
        return EXIT["audit"]
    flags = (
        ["--target=wasm32-unknown-unknown", "-std=c11", f"-O{opt_level}", "-ffreestanding", "-fno-builtin", "-nostdlib", "-Wl,--no-entry", "-Wl,--export-all", "-Wl,--strip-all", "-Wl,--allow-undefined"]
        if target == "wasm32" else
        (["-std=c11", f"-O{opt_level}", "-Wl,--build-id=none"] if exe_mode and artifact_profile == "baseline" else
         ["-std=c11", f"-O{opt_level}", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-Wl,--build-id=none"] if exe_mode else
         ["-std=c11", f"-O{opt_level}", "-fPIC", "-shared", "-Wl,--build-id=none", "-Wl,--strip-debug"])
    )
    source_date_epoch = os.environ.get("SOURCE_DATE_EPOCH", "0")
    if not source_date_epoch.isdigit():
        print("SOURCE_DATE_EPOCH must be a non-negative integer", file=sys.stderr)
        return EXIT["syntax"]
    build_env = dict(os.environ)
    build_env["SOURCE_DATE_EPOCH"] = source_date_epoch

    try:
        source_files = _native_source_file_hashes(loaded)
    except (OSError, ModuleResolutionError) as exc:
        print(f"native source binding error: {exc}", file=sys.stderr)
        return EXIT["module"]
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

    lowering_semantics = LOWERING_SEMANTICS if target == "native" else f"{LOWERING_SEMANTICS}+target={target}"
    ledger = {
        "schema_version": 1,
        "target": target,
        "source_files_hash": aggregate_hash,
        "dsa_semantics": DSA_SEMANTICS,
        "lowering_semantics": lowering_semantics,
        "text_abi_semantics": None,
        "toolchain": toolchain,
        "flags": flags,
        "link_sources": [path.as_posix() for path in link_sources],
        "link_source_hashes": link_source_hashes,
        "header_hashes": header_hashes,
        "shera_source_files_hash": shera_source_hash,
        "compiler_invocations": [],
        "acts": [],
        "policy": "strict" if strict_policy else "development",
        "binary_label": "unverified" if getattr(args, "tier", 2) == 1 else "verified-partial",
        "module_ledgers": [module_ledgers[realm] for realm in sorted(module_ledgers)],
        "artifact_emitted": False,
    }

    def reject(status, act_name, reason, exit_code):
        ledger["status"] = status
        ledger["artifact_emitted"] = False
        # A rejected build must never publish compiled binaries or a manifest.
        # Keep only the diagnostic ledger in the output directory.
        for generated in list(temporary.iterdir()):
            if generated.is_dir():
                shutil.rmtree(generated)
            else:
                generated.unlink()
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

    if hasattr(args, "policy_file"):
        try:
            capability_policy=load_cli_policy(args.policy_file)
        except (OSError,ValueError,TrustArtifactError) as exc:
            print(f"policy error: {exc}",file=sys.stderr); return EXIT["audit"]
    else:
        # Direct internal callers used by backend unit tests have no CLI policy context.
        capability_policy={}

    if strict_policy:
        # This is the same policy object consumed by check() below. Strict
        # native builds must not silently run with UNKNOWN allowed or without
        # the critical-realm policy boundary.
        if capability_policy.get("reject_unknown") is not True:
            return reject(
                "REJECTED", "strict-policy",
                "strict native policy must set reject_unknown=true",
                EXIT["audit"],
            )
        if not isinstance(capability_policy.get("critical_realms"), list):
            return reject(
                "REJECTED", "strict-policy",
                "strict native policy must define critical_realms as a list",
                EXIT["audit"],
            )

    for path, source_program in sorted(loaded, key=lambda item: item[0].as_posix()):
        program = source_program
        if program.brings:
            try:
                program = load_linked_project(path).program
            except ModuleResolutionError as exc:
                return reject("REJECTED", str(path), str(exc), EXIT["module"])
        try:
            program = monomorphize_program(program)
        except GenericInstantiationError as exc:
            return reject("REJECTED", str(path), f"generic instantiation error: {exc}", EXIT["type"])
        checked = check(program, policy=capability_policy)
        if checked.errors:
            invalid_foreign = next((act for act in program.acts if act.foreign), None)
            failed_act = invalid_foreign.name if invalid_foreign is not None else str(path)
            return reject("REJECTED", failed_act, "; ".join(checked.errors), EXIT["type"])

        for act in sorted(program.acts, key=lambda item: item.name):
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
            if any(stmt.kind == "loop" for stmt in act.body):
                return reject(
                    "REJECTED", act.name,
                    "loop native lowering is excluded: the current Int64 range certificate does not cover loop-carried values and intermediates (DSA loop mode alone is insufficient)",
                    EXIT["type"],
                )
            text_abi = any(str(param.type) == "Text" for param in act.params) or str(act.return_type) == "Text"
            if _native_requires_f3a2(act, program) and not text_abi and semantic.get("verdict") != "PROVEN":
                return reject(
                    "UNKNOWN", act.name,
                    "F3-A2 native parity requires the exact act's DSA verdict to be PROVEN; got "
                    + str(semantic.get("verdict")),
                    EXIT["unknown"],
                )
            if act.foreign and target != "wasm32" and not link_sources:
                return reject(
                    "REJECTED", act.name,
                    "foreign act requires --link-source with a C implementation",
                    EXIT["type"],
                )

            range_report = None
            range_proof = None
            # Text ABI Int expressions are limited to Text.len and signed-64-bit literals; the 1 MiB arena bounds Text.len, so this path has an ABI-derived Int64 range bound and does not require the general mathematical-Int DSA certificate.
            # All other native Int paths, including WASM Result<Int,Int> payloads,
            # require the same DSA range certificate before lowering.
            if _native_contains_int(act) and not text_abi:
                range_report, range_proof = verify_int_range(
                    program, act, aggregate_hash, tier=3, native_abi_inputs=True,
                    export_query=True,
                )
                if range_report.verdict == "BREACH":
                    return reject("BREACH", act.name, range_report.explanation or "Int range BREACH", EXIT["breach"])
                if range_report.verdict != "PROVEN" or range_proof is None:
                    return reject("UNKNOWN", act.name, range_report.explanation or "Int requires an actual DSA range proof", EXIT["unknown"])

            if exe_mode:
                if act.foreign:
                    return reject("REJECTED", act.name, "--exe does not admit foreign-boundary acts", EXIT["type"])
                scalar_types = {"Bool", "Int", "Int8", "Int16", "Int32", "Int64"}
                if any(str(param.type) not in scalar_types for param in act.params) or (
                    str(act.return_type) not in scalar_types
                    and str(act.return_type) != "Result<Int,Int>"
                ):
                    return reject("REJECTED", act.name, "--exe requires scalar argv parameters and a scalar or certified Result<Int,Int> return type", EXIT["type"])
            elide_guards = (not exe_mode) and (not text_abi) and semantic.get("verdict") == "PROVEN" and semantic_proof is not None
            try:
                c_source = lower_native_act(
                    act,
                    source_files_hash=aggregate_hash,
                    dsa_semantics=DSA_SEMANTICS,
                    range_proof=range_proof,
                    semantic_proof=None if text_abi else semantic_proof,
                    elide_guards=elide_guards,
                    program=program,
                    target=target,
                )
                if exe_mode:
                    # Concurrency lowering exits explicitly on invalid state/full
                    # channels and does not export the scalar runtime's setjmp guard.
                    guard_runtime = "static jmp_buf shera_native_guard_env;" in c_source
                    c_source += _native_exe_wrapper(act, runtime_guard=guard_runtime)
            except NativeLoweringError as exc:
                return reject("REJECTED", act.name, str(exc), EXIT["type"])

            safe_name = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in f"{program.realm}_{act.name}")
            c_name = f"{safe_name}.gen.c"
            c_path = temporary / c_name
            binary_suffix = "wasm" if target == "wasm32" else ("exe" if exe_mode else "so")
            binary_path = temporary / f"{safe_name}.{binary_suffix}"
            c_path.write_text(c_source, encoding="utf-8")
            compile_inputs = [c_name]
            if act.foreign and target != "wasm32":
                compile_inputs.extend(
                    Path(os.path.relpath(path.resolve(), temporary.resolve())).as_posix()
                    for path in link_sources
                )
            compiler_argv = [compiler, *flags, *compile_inputs, "-o", binary_path.name]
            ledger["compiler_invocations"].append({
                "act": act.name,
                "inputs": compile_inputs,
                "output": binary_path.name,
            })
            compiled = subprocess.run(
                compiler_argv,
                cwd=temporary,
                env=build_env,
                capture_output=True, text=True
            )
            if compiled.returncode != 0:
                reason = (compiled.stderr or compiled.stdout or "C compiler failed").strip()
                return reject("REJECTED", act.name, reason, EXIT["audit"])

            # Program executables are dynamically linked; dead-code elimination and
            # stripping happen before any artifact digest or signed manifest is made.
            if target == "native" and exe_mode and artifact_profile == "optimized":
                strip_tool = shutil.which("strip")
                if not strip_tool:
                    return reject("REJECTED", act.name, "strip is required for optimized native executables", EXIT["audit"])
                stripped = subprocess.run(
                    [strip_tool, "--strip-all", str(binary_path)],
                    capture_output=True, text=True,
                )
                if stripped.returncode != 0:
                    reason = (stripped.stderr or stripped.stdout or "strip failed").strip()
                    return reject("REJECTED", act.name, reason, EXIT["audit"])

            binary_hash = hashlib.sha256(binary_path.read_bytes()).hexdigest()
            ledger["acts"].append({
                "realm": program.realm,
                "act": act.name,
                "verdict": semantic.get("verdict", "UNKNOWN"),
                "tier": semantic.get("tier", 3),
                "range_verdict": range_report.verdict if range_report else "NOT_REQUIRED",
                "range_obligation": range_report.obligation if range_report else None,
                "range_smt2": range_report.smt2 if range_report else None,
                "range_solver_settings": range_report.solver_settings if range_report else None,
                "range_input_domain": range_proof.input_domain if range_proof else "NOT_REQUIRED",
                "semantic_essence": semantic.get("essence"),
                "semantic_proof": "PROVEN" if semantic_proof is not None else "NOT_ISSUED",
                "guard_decision": "removed" if elide_guards else "retained",
                "guards_removed": bool(elide_guards),
                "lowering_semantics": (f"{lowering_semantics}+text={TEXT_LOWERING_SEMANTICS}" if text_abi else lowering_semantics),
                "toolchain": toolchain,
                "flags": flags,
                "binary": binary_path.name,
                "artifact_kind": "wasm-module" if target == "wasm32" else ("standalone-executable" if exe_mode else "shared-object"),
                "binary_sha256": binary_hash,
                "guards_retained": not elide_guards,
                "kind": "foreign" if act.foreign else "shera",
                "ffi_boundary": bool(act.foreign),
                "foreign_symbol": act.foreign,
                "boundary_guards": _foreign_boundary_record(act),
                "assumption_recorded": bool(act.foreign),
                "ask_boundary_guards": len(act.asks) if act.foreign else 0,
                "vow_boundary_guards": len(act.vows) if act.foreign else 0,
                "native_abi": {
                    "text_abi": any(str(param.type) == "Text" for param in act.params) or str(act.return_type) == "Text",
                    "function": f"shera_{''.join(ch if ch.isalnum() or ch == '_' else '_' for ch in act.name)}",
                    "params": [{"name": param.name, "type": str(param.type)} for param in act.params],
                    "return_type": str(act.return_type),
                    "capability_handle": bool(target == "wasm32" and act.foreign),
                    "host_operation": act.foreign if target == "wasm32" and act.foreign else None,
                    "shapes": {
                        shape.name: [
                            {
                                "tag": index,
                                "variant": variant,
                                "fields": [
                                    {"name": field.name, "type": str(field.type)}
                                    for field in fields
                                ],
                            }
                            for index, (variant, fields) in enumerate(shape.variants)
                        ]
                        for shape in program.shapes
                        if any(str(param.type) == shape.name for param in act.params)
                        or str(act.return_type) == shape.name
                    },
                },
            })

    ledger["text_abi_semantics"] = TEXT_LOWERING_SEMANTICS if any(item.get("native_abi", {}).get("text_abi") for item in ledger["acts"]) else None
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
            Path(item["inputs"][0]).name
            for item in ledger["compiler_invocations"]
        ],
        "compiler_inputs": [
            {"act": item["act"], "files": item["inputs"]}
            for item in ledger["compiler_invocations"]
        ],
    }
    ledger["file_domains"] = file_domains
    artifacts = [
        {"act": item["act"], "binary": item["binary"], "artifact_sha256": item["binary_sha256"],
         "kind": item.get("artifact_kind", "shared-object")}
        for item in sorted(ledger["acts"], key=lambda record: record["binary"])
    ]
    audit_chain = _native_audit_chain(
        loaded, shera_source_hash, ledger["module_ledgers"], getattr(args, "tier", 2),
        native_acts=ledger["acts"],
    )
    obligation_queries = audit_chain.pop("obligation_queries", [])
    if strict_policy:
        obligations = audit_chain.get("obligations")
        if not isinstance(obligations, list) or not obligations:
            return reject(
                "REJECTED", "obligation-query-capture",
                "strict native build has no audit-chain obligations to re-check",
                EXIT["audit"],
            )
        if not isinstance(obligation_queries, list):
            return reject(
                "REJECTED", "obligation-query-capture",
                "strict native build could not capture an obligation_queries array",
                EXIT["audit"],
            )

        query_index = {}
        duplicate_queries = []
        malformed_queries = []
        for query in obligation_queries:
            if not isinstance(query, dict):
                malformed_queries.append("non-object query record")
                continue
            identity = (query.get("id"), query.get("realm"), query.get("act"))
            if any(not isinstance(part, str) or not part for part in identity):
                malformed_queries.append("query has a malformed identity")
                continue
            if identity in query_index:
                duplicate_queries.append("::".join(identity))
                continue
            query_index[identity] = query

        missing_queries = []
        mismatched_verdicts = []
        for obligation in obligations:
            if not isinstance(obligation, dict):
                malformed_queries.append("non-object audit obligation")
                continue
            verdict = obligation.get("verdict")
            if verdict not in ("PROVEN", "UNKNOWN"):
                continue
            identity = (obligation.get("id"), obligation.get("realm"), obligation.get("act"))
            if any(not isinstance(part, str) or not part for part in identity):
                malformed_queries.append("obligation has a malformed identity")
                continue
            query = query_index.get(identity)
            if query is None:
                missing_queries.append("::".join(identity))
                continue
            settings = query.get("solver_settings")
            if (
                not isinstance(query.get("smt2"), str)
                or not query["smt2"].strip()
                or not isinstance(settings, dict)
                or settings.get("producer_verdict") != verdict
            ):
                mismatched_verdicts.append("::".join(identity))

        if duplicate_queries or malformed_queries or missing_queries or mismatched_verdicts:
            details = {
                "duplicate_queries": duplicate_queries,
                "malformed_records": malformed_queries,
                "missing_queries": missing_queries,
                "producer_verdict_mismatches": mismatched_verdicts,
            }
            return reject(
                "REJECTED", "obligation-query-capture",
                "strict policy requires an authenticated SMT-LIB2 query for every "
                "PROVEN and producer-UNKNOWN obligation: " + json.dumps(details, sort_keys=True),
                EXIT["audit"],
            )

    manifest = {
        "schema_version": 2,
        "artifact_kind": "wasm-module" if target == "wasm32" else ("standalone-executable" if exe_mode else "shared-object"),
        "source_files_hash": aggregate_hash,
        "artifact_sha256": {item["binary"]: item["artifact_sha256"] for item in artifacts},
        "artifacts": artifacts,
        "dsa_semantics": DSA_SEMANTICS,
        "lowering_semantics": lowering_semantics,
        "text_abi_semantics": ledger["text_abi_semantics"],
        "toolchain": toolchain,
        "compiler": str(Path(compiler).resolve()),
        "compiler_sha256": hashlib.sha256(Path(compiler).resolve().read_bytes()).hexdigest(),
        "flags": flags,
        "artifact_profile": artifact_profile,
        "post_link": ["strip --strip-all"] if target == "native" and exe_mode and artifact_profile == "optimized" else (["linker --strip-debug"] if target == "native" and not exe_mode else []),
        "source_date_epoch": int(source_date_epoch),
        "policy": "strict" if strict_policy else "development",
        "binary_label": "unverified" if getattr(args, "tier", 2) == 1 else "verified-partial",
        "module_ledgers": [module_ledgers[realm] for realm in sorted(module_ledgers)],
        "audit_chain": audit_chain,
        "obligation_queries": obligation_queries,
        "link_sources": [path.as_posix() for path in link_sources],
        "link_source_hashes": link_source_hashes,
        "header_hashes": header_hashes,
        "shera_source_files_hash": shera_source_hash,
        "compiler_invocations": ledger["compiler_invocations"],
        "file_domains": file_domains,
        "acts": ledger["acts"],
    }
    from src.ledger.native_auth import proof_manifest_fields
    try:
        manifest.update(proof_manifest_fields(
            manifest["audit_chain"], manifest["module_ledgers"], manifest["acts"],
            manifest["obligation_queries"],
        ))
    except ValueError as exc:
        return reject("REJECTED", "native-proof-manifest", str(exc), EXIT["audit"])
    if signing_key:
        from src.ledger.native_auth import sign_native_manifest, build_proof_root_statement
        try:
            manifest["proof_root_statement"] = build_proof_root_statement(manifest, signing_key)
            manifest = sign_native_manifest(manifest, signing_key)
        except ValueError as exc:
            return reject("REJECTED", "native-manifest", str(exc), EXIT["audit"])
    else:
        manifest["signature"] = None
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
        "lowering_semantics": lowering_semantics,
        "output": str(output),
        "ledger": str(output / "ledger.json"),
    }, indent=2))
    return 0


def _repository_root():
    current = Path.cwd().resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return current


def _external_key_path(path, label):
    candidate = Path(path).expanduser().resolve()
    project_root = _repository_root()
    try:
        candidate.relative_to(project_root)
    except ValueError:
        return candidate
    raise ValueError(f"{label} must be stored outside the repository: {candidate}")


def _native_type_for_abi(type_name, shape_defs=None):
    mapping = {
        "Bool": ctypes.c_bool,
        "Int8": ctypes.c_int8,
        "Int16": ctypes.c_int16,
        "Int32": ctypes.c_int32,
        "Int64": ctypes.c_int64,
        "Int": ctypes.c_int64,
    }
    if type_name == "List<Int>":
        class NativeListInt(ctypes.Structure):
            _fields_ = [("data", ctypes.POINTER(ctypes.c_int64)), ("len", ctypes.c_size_t)]
        return NativeListInt
    if shape_defs and type_name in shape_defs:
        variants = shape_defs[type_name]
        union_fields = []
        for variant in variants:
            fields = variant.get("fields", [])
            field_specs = [
                (field["name"], _native_type_for_abi(field["type"], shape_defs))
                for field in fields
            ]
            if not field_specs:
                field_specs = [("_unused", ctypes.c_char)]
            payload_type = type(
                f"{type_name}_{variant['variant']}_Payload",
                (ctypes.Structure,),
                {"_fields_": field_specs},
            )
            union_fields.append((f"v{variant['tag']}", payload_type))
        union_type = type(
            f"{type_name}_PayloadUnion",
            (ctypes.Union,),
            {"_fields_": union_fields or [("_unused", ctypes.c_char)]},
        )
        return type(
            f"Native_{type_name}",
            (ctypes.Structure,),
            {"_fields_": [("tag", ctypes.c_int), ("payload", union_type)]},
        )
    try:
        return mapping[type_name]
    except KeyError as exc:
        raise ValueError(f"unsupported native ABI type: {type_name}") from exc


def _native_abi_input(type_name, value, shape_defs, owned):
    if type_name == "Text":
        if not isinstance(value, str):
            raise ValueError("native Text argument must be a string")
        try:
            payload = value.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise ValueError("TEXT_INVALID_UTF8: native Text argument is not valid UTF-8") from exc
        if len(payload) > 0xFFFFFFFF:
            raise ValueError("TEXT_ABI_INVALID: native Text argument exceeds uint32 length")
        buffer = ctypes.create_string_buffer(payload + b"\0", len(payload) + 1)
        owned.append(buffer)
        return ctypes.cast(buffer, ctypes.POINTER(ctypes.c_uint8)), len(payload)
    ctype = _native_type_for_abi(type_name, shape_defs)
    if type_name == "List<Int>":
        if not isinstance(value, list):
            raise ValueError("native List<Int> argument must be a JSON array")
        values = []
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int):
                raise ValueError("native List<Int> elements must be integers")
            if item < -(1 << 63) or item > (1 << 63) - 1:
                raise ValueError("native List<Int> element is outside signed Int64 ABI range")
            values.append(item)
        array_type = ctypes.c_int64 * len(values)
        array = array_type(*values) if values else array_type()
        owned.append(array)
        pointer = ctypes.cast(array, ctypes.POINTER(ctypes.c_int64)) if values else ctypes.POINTER(ctypes.c_int64)()
        return ctype(pointer, len(values))
    if shape_defs and type_name in shape_defs:
        if not isinstance(value, dict) or set(value) != {"tag", "values"}:
            raise ValueError(f"native {type_name} argument must contain tag and values")
        variant = next(
            (item for item in shape_defs[type_name] if item["variant"] == value["tag"]),
            None,
        )
        if variant is None or not isinstance(value["values"], list):
            raise ValueError(f"native {type_name} argument has an unknown variant or malformed payload")
        if len(value["values"]) != len(variant["fields"]):
            raise ValueError(f"native {type_name}.{variant['variant']} payload arity mismatch")
        instance = ctype()
        instance.tag = variant["tag"]
        if variant["fields"]:
            payload = getattr(instance.payload, f"v{variant['tag']}")
            for field, field_value in zip(variant["fields"], value["values"]):
                field_type = field["type"]
                if field_type == "Bool" and not isinstance(field_value, bool):
                    raise ValueError(f"native shape field {field['name']} must be Bool")
                if field_type != "Bool" and (isinstance(field_value, bool) or not isinstance(field_value, int)):
                    raise ValueError(f"native shape field {field['name']} must be an integer")
                setattr(payload, field["name"], field_value)
            setattr(instance.payload, f"v{variant['tag']}", payload)
        return instance
    if type_name == "Bool":
        if not isinstance(value, bool):
            raise ValueError("native Bool argument must be boolean")
        return value
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"native {type_name} argument must be an integer")
    return value


def _native_abi_output(type_name, value, shape_defs):
    if type_name == "Bool":
        return bool(value)
    if type_name == "List<Int>":
        raise ValueError("List-valued native returns are not admitted")
    if shape_defs and type_name in shape_defs:
        variant = next(
            (item for item in shape_defs[type_name] if item["tag"] == int(value.tag)),
            None,
        )
        if variant is None:
            raise ValueError(f"native result contains an invalid {type_name} tag")
        values = []
        if variant["fields"]:
            payload = getattr(value.payload, f"v{variant['tag']}")
            values = [getattr(payload, field["name"]) for field in variant["fields"]]
            values = [
                bool(item) if field["type"] == "Bool" else int(item)
                for item, field in zip(values, variant["fields"])
            ]
        return {"tag": variant["variant"], "values": values}
    return int(value)


def _sha256_open_fd(fd):
    digest = hashlib.sha256()
    offset = 0
    while True:
        chunk = os.pread(fd, 1024 * 1024, offset)
        if not chunk:
            break
        digest.update(chunk)
        offset += len(chunk)
    return digest.hexdigest()


def _execute_native_fd(artifact_path, argv, trust_key_path, act_name=None, after_verify=None):
    from src.ledger.native_auth import verify_native_manifest

    path = Path(artifact_path)
    fd_flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, fd_flags)
    library = None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("native artifact fd is not a regular file")
        binary_hash = _sha256_open_fd(fd)

        manifest_path = path.parent / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        trust_key = _external_key_path(trust_key_path, "Ed25519 public trust anchor")
        payload = verify_native_manifest(
            manifest, trust_key, path.name, binary_hash
        )
        candidates = [
            item for item in payload["acts"]
            if item.get("binary") == path.name
        ]
        if act_name is not None:
            candidates = [item for item in candidates if item.get("act") == act_name]
        if len(candidates) != 1:
            raise ValueError("native manifest does not identify exactly one act for this binary")
        entry = candidates[0]
        verdict = entry.get("verdict")
        if verdict == "BREACH":
            raise ValueError("strict native execution refuses an act with DSA BREACH")
        if verdict == "UNKNOWN" and not entry.get("guards_retained"):
            raise ValueError("strict native execution refuses UNKNOWN act without retained runtime guards")
        if entry.get("kind") == "foreign" and (entry.get("semantic_proof") == "PROVEN" or not entry.get("assumption_recorded")):
            raise ValueError("strict foreign execution requires an explicit UNKNOWN assumption record, never a PROVEN claim")
        if entry.get("kind") == "foreign":
            boundary = entry.get("boundary_guards")
            if (
                not entry.get("assumption_recorded")
                or not isinstance(boundary, dict)
                or boundary.get("status") != "ACTIVE"
                or boundary.get("ask") != "ACTIVE"
                or boundary.get("vow") != "ACTIVE"
            ):
                raise ValueError("strict native execution refuses foreign act without complete boundary guards and assumption record")
        abi = entry.get("native_abi")
        if not isinstance(abi, dict):
            raise ValueError("native manifest is missing the act ABI binding")
        parameters = abi.get("params")
        if not isinstance(parameters, list) or not isinstance(argv, list):
            raise ValueError("native ABI parameters and --args must be arrays")
        if len(parameters) != len(argv):
            raise ValueError(f"{entry['act']} expects {len(parameters)} arguments, received {len(argv)}")

        shape_defs = abi.get("shapes") or {}
        argtypes = []
        converted = []
        owned_arguments = []
        text_abi = bool(abi.get("text_abi"))
        for parameter, value in zip(parameters, argv):
            type_name = parameter.get("type")
            if text_abi and type_name == "Text":
                pointer, length = _native_abi_input(type_name, value, shape_defs, owned_arguments)
                argtypes.extend([ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32])
                converted.extend([pointer, length])
            else:
                c_type = _native_type_for_abi(type_name, shape_defs)
                converted.append(_native_abi_input(type_name, value, shape_defs, owned_arguments))
                argtypes.append(c_type)

        if after_verify is not None:
            after_verify()
        load_fd = os.dup(fd)
        os.set_inheritable(load_fd, False)
        fd_path = f"/proc/self/fd/{load_fd}"
        if not os.path.exists(fd_path):
            os.close(load_fd)
            raise ValueError("strict native execution requires /proc/self/fd support")
        try:
            library = ctypes.CDLL(fd_path, mode=getattr(os, "RTLD_NOW", 2))
        except Exception:
            os.close(load_fd)
            raise
        _NATIVE_FD_KEEPALIVE.append((load_fd, library))
        symbol = abi.get("function")
        if not isinstance(symbol, str) or not symbol.startswith("shera_"):
            raise ValueError("native manifest contains an invalid exported function name")
        function = getattr(library, symbol)
        if text_abi:
            return_type = abi.get("return_type")
            if return_type == "Text":
                out_ptr = ctypes.POINTER(ctypes.c_uint8)()
                out_len = ctypes.c_uint32()
                argtypes.extend([ctypes.POINTER(ctypes.POINTER(ctypes.c_uint8)), ctypes.POINTER(ctypes.c_uint32)])
                converted.extend([ctypes.byref(out_ptr), ctypes.byref(out_len)])
            elif return_type == "Bool":
                out_value = ctypes.c_bool()
                argtypes.append(ctypes.POINTER(ctypes.c_bool))
                converted.append(ctypes.byref(out_value))
            elif return_type == "Int":
                out_value = ctypes.c_int64()
                argtypes.append(ctypes.POINTER(ctypes.c_int64))
                converted.append(ctypes.byref(out_value))
            else:
                raise ValueError("TEXT_ABI_INVALID: unsupported Text ABI return type")
            function.argtypes = argtypes
            function.restype = ctypes.c_int32
            status = int(function(*converted))
            categories = {
                1: "TEXT_ARENA_EXHAUSTED",
                2: "TEXT_INVALID_UTF8",
                3: "TEXT_ABI_INVALID",
                4: "PACT_GUARD_BREACH",
            }
            if status:
                category = categories.get(status, "TEXT_ABI_INVALID")
                raise RuntimeError(f"{category}: native Text ABI invocation failed")
            if return_type == "Text":
                base_fn = library.shera_text_arena_base
                base_fn.restype = ctypes.c_void_p
                capacity_fn = library.shera_text_arena_capacity
                capacity_fn.restype = ctypes.c_uint32
                base = int(base_fn() or 0)
                pointer = ctypes.cast(out_ptr, ctypes.c_void_p).value or 0
                length = int(out_len.value)
                capacity = int(capacity_fn())
                if pointer < base or pointer + length + 1 > base + capacity:
                    raise RuntimeError("TEXT_ABI_INVALID: native Text result is outside its instance arena")
                result = ctypes.string_at(pointer, length).decode("utf-8", errors="strict")
            elif return_type == "Bool":
                result = bool(out_value.value)
            else:
                result = int(out_value.value)
        else:
            function.argtypes = argtypes
            function.restype = _native_type_for_abi(abi.get("return_type"))
            result = function(*converted)
            result = _native_abi_output(abi.get("return_type"), result, shape_defs)
        return {
            "result": result,
            "act": entry["act"],
            "artifact_sha256": binary_hash,
            "execution": "verified-open-fd",
            "signature": "Ed25519",
        }
    finally:
        # The fd remains open through dlopen and the native call; the original
        # pathname is never reopened after authentication.
        os.close(fd)



def _execute_native_exe_fd(artifact_path, argv, trust_key_path):
    """Authenticate and execute the already-open executable through /proc/self/fd."""
    from src.ledger.native_auth import verify_native_manifest

    path = Path(artifact_path)
    fd_flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, fd_flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("native executable fd is not a regular file")
        binary_hash = _sha256_open_fd(fd)
        manifest = json.loads((path.parent / "manifest.json").read_text(encoding="utf-8"))
        trust_key = _external_key_path(trust_key_path, "Ed25519 public trust anchor")
        payload = verify_native_manifest(manifest, trust_key, path.name, binary_hash)
        candidates = [item for item in payload["acts"] if item.get("binary") == path.name]
        if len(candidates) != 1:
            raise ValueError("native manifest does not identify exactly one act for this executable")
        entry = candidates[0]
        if entry.get("verdict") == "BREACH":
            raise ValueError("strict native execution refuses an act with DSA BREACH")
        if not entry.get("guards_retained") or entry.get("guards_removed"):
            raise ValueError("strict executable requires retained interpreter-equivalent runtime guards")
        abi = entry.get("native_abi")
        if not isinstance(abi, dict) or not isinstance(abi.get("params"), list):
            raise ValueError("native executable manifest is missing scalar ABI metadata")
        scalar_types = {"Bool", "Int", "Int8", "Int16", "Int32", "Int64"}
        if abi.get("return_type") not in scalar_types or any(
            item.get("type") not in scalar_types for item in abi["params"]
        ):
            raise ValueError("strict executable ABI is not scalar-only")
        if not isinstance(argv, list) or len(argv) != len(abi["params"]):
            raise ValueError(f"{entry['act']} expects {len(abi['params'])} arguments, received {len(argv)}")
        bounds = {
            "Int": (-(1 << 63), (1 << 63) - 1),
            "Int8": (-(1 << 7), (1 << 7) - 1),
            "Int16": (-(1 << 15), (1 << 15) - 1),
            "Int32": (-(1 << 31), (1 << 31) - 1),
            "Int64": (-(1 << 63), (1 << 63) - 1),
        }
        cli_args = []
        for parameter, value in zip(abi["params"], argv):
            typ = parameter["type"]
            if typ == "Bool":
                if not isinstance(value, bool):
                    raise ValueError(f"native Bool argument {parameter['name']} must be boolean")
                cli_args.append("true" if value else "false")
            else:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError(f"native {typ} argument {parameter['name']} must be an integer")
                minimum, maximum = bounds[typ]
                if not minimum <= value <= maximum:
                    raise ValueError(f"native {typ} argument {parameter['name']} is outside its ABI range")
                cli_args.append(str(value))
        fd_path = f"/proc/self/fd/{fd}"
        if not os.path.exists(fd_path):
            raise ValueError("strict executable requires /proc/self/fd support")
        completed = subprocess.run(
            [fd_path, *cli_args], pass_fds=(fd,), capture_output=True, text=True, check=False
        )
        return {
            "stdout": completed.stdout, "stderr": completed.stderr,
            "returncode": completed.returncode, "artifact_sha256": binary_hash,
            "execution": "verified-open-fd-exec", "signature": "Ed25519",
        }
    finally:
        os.close(fd)


def cmd_exec_wasm(args):
    if args.policy != "strict":
        print("exec-wasm currently requires --policy=strict", file=sys.stderr)
        return EXIT["audit"]
    trust_key = args.trust_key or os.environ.get("SHERA_NATIVE_TRUST_PUBLIC_KEY")
    if not trust_key:
        print("strict WASM execution requires SHERA_NATIVE_TRUST_PUBLIC_KEY or --trust-key", file=sys.stderr)
        return EXIT["audit"]
    try:
        from src.runtime.wasm_host import execute_authenticated_wasm_fd
        argv = json.loads(args.args) if args.args else []
        result = execute_authenticated_wasm_fd(args.artifact, argv, _external_key_path(trust_key, "Ed25519 public trust anchor"), act_name=args.act)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"WASM trust/runtime error: {exc}", file=sys.stderr)
        return EXIT["audit"]
    except Exception as exc:
        print(f"WASM runtime failure: {exc}", file=sys.stderr)
        return EXIT["runtime"]



def _read_regular_file_bytes(path, label):
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{label} fd is not a regular file")
        chunks = []
        offset = 0
        while True:
            chunk = os.pread(fd, 1024 * 1024, offset)
            if not chunk:
                break
            chunks.append(chunk)
            offset += len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _select_proof_key(payload, requested):
    leaves = payload.get("proof_leaves")
    if not isinstance(leaves, list):
        raise ValueError("manifest proof_leaves is malformed")
    if requested is None:
        if len(leaves) != 1:
            raise ValueError("--emit-proof requires --act when the manifest has multiple proof leaves")
        return leaves[0]["key"]
    if requested.startswith("module:") or "." in requested:
        matches = [item["key"] for item in leaves if item.get("key") == requested]
    else:
        matches = [
            item["key"] for item in leaves
            if item.get("key", "").endswith("." + requested)
        ]
    if len(matches) != 1:
        if len(matches) > 1:
            raise ValueError(f"act name {requested!r} is ambiguous; use canonical realm.act")
        raise ValueError(f"proof key not found: {requested}")
    return matches[0]


def cmd_verify_artifact(args):
    from src.ledger.native_auth import verify_native_manifest, build_inclusion_certificate
    try:
        deadline = time.monotonic() + 8.0
        trust_key = _external_key_path(args.trust_key, "Ed25519 public trust anchor")
        artifact_bytes = _read_regular_file_bytes(args.artifact, "artifact")
        artifact_hash = hashlib.sha256(artifact_bytes).hexdigest()
        artifact_path = Path(args.artifact)
        manifest_path = artifact_path.parent / "manifest.json"
        manifest_bytes = _read_regular_file_bytes(manifest_path, "manifest")
        manifest = json.loads(manifest_bytes.decode("utf-8"))
        payload = verify_native_manifest(
            manifest, trust_key, artifact_path.name, artifact_hash
        )
        result = {
            "status": "VERIFIED",
            "artifact": artifact_path.name,
            "artifact_sha256": artifact_hash,
            "schema_version": payload["schema_version"],
            "proof_root": payload["proof_root"],
            "proof_root_statement": "VERIFIED" if "proof_root_statement" in payload else "ABSENT_LEGACY_V2",
            "execution": "NOT_PERFORMED",
        }
        if args.emit_proof:
            key = _select_proof_key(payload, args.act)
            certificate = build_inclusion_certificate(payload, key)
            output = Path(args.emit_proof)
            output.write_text(
                json.dumps(certificate, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            result["proof_certificate"] = str(output)
            result["proof_key"] = key
        elif args.act is not None:
            result["proof_key"] = _select_proof_key(payload, args.act)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"artifact authentication error: {exc}", file=sys.stderr)
        return EXIT["audit"]


def cmd_recheck_artifact(args):
    """Authenticate evidence, then re-solve signed PROVEN obligations without execution."""
    from src.ledger.native_auth import verify_native_manifest
    from src.ledger.native_recheck import recheck_authenticated_obligations

    try:
        deadline = time.monotonic() + 8.0
        trust_key = _external_key_path(args.trust_key, "Ed25519 public trust anchor")
        artifact_bytes = _read_regular_file_bytes(args.artifact, "artifact")
        artifact_hash = hashlib.sha256(artifact_bytes).hexdigest()
        artifact_path = Path(args.artifact)
        manifest_path = artifact_path.parent / "manifest.json"
        manifest = json.loads(
            _read_regular_file_bytes(manifest_path, "manifest").decode("utf-8")
        )
        payload = verify_native_manifest(
            manifest, trust_key, artifact_path.name, artifact_hash
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, RuntimeError) as exc:
        print(f"artifact re-check error: {exc}", file=sys.stderr)
        return EXIT["audit"]

    result = recheck_authenticated_obligations(
        payload, budget_ms=8000, deadline=deadline
    )
    if result.get("stderr") is not None:
        print(result["stderr"], file=sys.stderr)
    if result.get("stdout") is not None:
        print(json.dumps(result["stdout"], ensure_ascii=False, sort_keys=True))
    return 0 if result["exit"] == "ok" else EXIT[result["exit"]]


def cmd_verify_proof(args):
    from src.ledger.native_auth import verify_inclusion_certificate
    try:
        trust_key = _external_key_path(args.trust_key, "Ed25519 public trust anchor")
        raw = _read_regular_file_bytes(args.file, "proof certificate")
        certificate = json.loads(raw.decode("utf-8"))
        result = verify_inclusion_certificate(certificate, trust_key)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"proof authentication error: {exc}", file=sys.stderr)
        return EXIT["audit"]


def cmd_exec_native(args):
    if args.policy != "strict":
        print("exec-native currently requires --policy=strict", file=sys.stderr)
        return EXIT["audit"]
    trust_key = args.trust_key or os.environ.get("SHERA_NATIVE_TRUST_PUBLIC_KEY")
    if not trust_key:
        print("strict native execution requires SHERA_NATIVE_TRUST_PUBLIC_KEY or --trust-key", file=sys.stderr)
        return EXIT["audit"]
    try:
        argv = json.loads(args.args) if args.args else []
        if Path(args.artifact).suffix == ".exe":
            result = _execute_native_exe_fd(args.artifact, argv, trust_key)
            if result["stdout"]:
                sys.stdout.write(result["stdout"])
            if result["stderr"]:
                sys.stderr.write(result["stderr"])
            return result["returncode"]
        result = _execute_native_fd(args.artifact, argv, trust_key, act_name=args.act)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"native trust error: {exc}", file=sys.stderr)
        return EXIT["audit"]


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
    try:
        p=monomorphize_program(p)
    except GenericInstantiationError as exc:
        print(f"generic instantiation error: {exc}",file=sys.stderr); return EXIT["type"]
    try:
        policy=load_cli_policy(args.policy_file)
    except (OSError,ValueError,json.JSONDecodeError) as e:
        print(f"policy error: {e}",file=sys.stderr); return EXIT["audit"]
    check_or_exit(p, policy=policy)
    try:
        argv=json.loads(args.args) if args.args is not None else []
        if not isinstance(argv, list):
            raise RuntimeGuardError("--args must be a JSON array")
        selected_name=args.act or ("main" if any(a.name=="main" for a in p.acts) else next((a.name for a in p.acts if not a.params), None))
        selected=next((a for a in p.acts if a.name==selected_name), None)
        if selected is None:
            candidates=[a for a in p.acts if not a.params]
            selected=next((a for a in p.acts if a.name==selected_name), candidates[0] if candidates else None)
        supported_capabilities=("FileReadCap","FileWriteCap")
        selected_params=selected.params if selected else []
        cap_positions=[
            i for i,param in enumerate(selected_params)
            if str(param.type) in supported_capabilities
        ]
        if cap_positions:
            cap_count=len(cap_positions)
            if cap_positions != list(range(cap_count)):
                raise RuntimeGuardError("filesystem capability parameters must form a leading prefix")
            capability_names=[str(selected_params[i].type) for i in cap_positions]
            if len(set(capability_names)) != len(capability_names):
                raise RuntimeGuardError("entry act may request each filesystem capability at most once")
            if selected.name != "main":
                raise RuntimeGuardError("filesystem capability bootstrap is restricted to entry act main; non-entry act JSON invocation denied")
            registered_capabilities=policy.get("capabilities") or {}
            if not isinstance(registered_capabilities,dict):
                raise RuntimeGuardError("active capability policy must define a capability map")
            capability_policy_entries={}
            for capability_name in capability_names:
                entry=registered_capabilities.get(capability_name)
                operation="read_text" if capability_name=="FileReadCap" else "write_text"
                scope={"kind":"filesystem-root","source":"host-bootstrap"}
                if (
                    not isinstance(entry,dict)
                    or entry.get("effect")!="IO"
                    or operation not in (entry.get("operations") or [])
                    or entry.get("foreign_binding")!=f"fs.{operation}"
                    or entry.get("scope")!=scope
                ):
                    raise RuntimeGuardError(
                        f"{capability_name} does not authorize {operation} in the active capability policy"
                    )
                if capability_name=="FileWriteCap":
                    limit=entry.get("max_bytes")
                    if (
                        type(limit) is not int
                        or limit <= 0
                        or limit > MAX_WRITE_TEXT_BYTES
                        or entry.get("replace")!="atomic-regular-file-only"
                    ):
                        raise RuntimeGuardError(
                            "FileWriteCap policy must set a positive bounded max_bytes and atomic-regular-file-only replacement"
                        )
                capability_policy_entries[capability_name]=entry
            ordinary_count=len(selected_params)-cap_count
            if args.args is not None and len(argv)>ordinary_count:
                raise RuntimeGuardError("JSON argument forgery denied for registered filesystem capability parameter")
            registry=HostFunctionRegistry()
            injected=[]
            for capability_name in capability_names:
                if capability_name=="FileReadCap":
                    broker=FilesystemReadBroker(Path.cwd())
                    injected.append(broker.mint())
                    registry.register(
                        "fs.read_text",
                        lambda values, vm, broker=broker: broker.read_text(values[0], values[1]),
                        ("IO",),
                    )
                elif capability_name=="FileWriteCap":
                    broker=FilesystemWriteBroker(
                        Path.cwd(),
                        max_bytes=capability_policy_entries[capability_name]["max_bytes"],
                    )
                    injected.append(broker.mint())
                    registry.register(
                        "fs.write_text",
                        lambda values, vm, broker=broker: broker.write_text(values[0], values[1], values[2]),
                        ("IO",),
                    )
            argv=[*injected, *argv]
        else:
            registry=HostFunctionRegistry()
        reports,_=verify_with_cache(p,args.tier,checker_policy=policy)
        if any(item["verdict"]=="BREACH" for item in reports):
            print(json.dumps({"status":"BREACH","tier":args.tier,"reports":reports,
                              "summary":"; ".join(verification_summary(x) for x in reports if x.get("verdict")=="BREACH")},ensure_ascii=False),file=sys.stderr)
            return EXIT["breach"]
        if args.tier==3 and any(item["verdict"]!="PROVEN" for item in reports):
            print(json.dumps({"status":"UNKNOWN","tier":3,"reports":reports,
                              "summary":"; ".join(verification_summary(x) for x in reports if x.get("verdict")=="UNKNOWN")},ensure_ascii=False),file=sys.stderr)
            return EXIT["unknown"]
        value=run_program(p,args.act,argv,host_functions=registry)
        print(json.dumps({"result":value,"tier":args.tier,"verification":reports,
                          "runtime_guards":"ACTIVE","linked_realms":list(linked.order),
                          "trust":trust},ensure_ascii=False))
        return 0
    except (RuntimeGuardError,ValueError,IndexError,KeyError,ZeroDivisionError) as e:
        print(f"runtime guard: {e}",file=sys.stderr); return EXIT["runtime"]


def _load_shera_test_manifest(directory):
    """Load a versioned suite manifest and enforce suite-local .sx source ownership."""
    root=Path(directory).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"suite path is not a directory: {root}")
    manifest_path=root/"suite.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError(f"required suite manifest is missing: {manifest_path}")
    document=json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(document,dict) or set(document)!={"version","tests"}:
        raise ValueError("suite.json must contain exactly 'version' and 'tests'")
    if type(document["version"]) is not int or document["version"]!=1:
        raise ValueError("suite.json version must be integer 1")
    tests=document["tests"]
    if not isinstance(tests,list) or not tests:
        raise ValueError("suite.json must declare at least one test")

    entries=[]
    seen_ids=set()
    referenced_files=set()
    for index,item in enumerate(tests):
        label=f"suite test #{index+1}"
        if not isinstance(item,dict):
            raise ValueError(f"{label} must be an object")
        mode=item.get("mode")
        required={"id","file","act","mode"}
        allowed=required|({"args"} if mode in ("run","native") else set())|({"expected"} if mode in ("run","native") and "expected" in item else set())|({"expected_exit"} if mode=="native" else set())
        if set(item)!=allowed:
            missing=sorted(required-set(item))
            extra=sorted(set(item)-allowed)
            raise ValueError(f"{label} has missing fields {missing} or unsupported fields {extra}")
        test_id=item["id"]
        if not isinstance(test_id,str) or not test_id.strip():
            raise ValueError(f"{label} id must be a non-empty string")
        if test_id in seen_ids:
            raise ValueError(f"duplicate suite test id: {test_id}")
        seen_ids.add(test_id)
        if mode not in ("run","prove","breach","unknown","native"):
            raise ValueError(f"{test_id}: mode must be run, prove, breach, unknown, or native")
        file_name=item["file"]
        if not isinstance(file_name,str) or not file_name.strip():
            raise ValueError(f"{test_id}: file must be a non-empty relative path")
        relative=Path(file_name)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or "\\" in file_name
            or relative.suffix!=".sx"
        ):
            raise ValueError(f"{test_id}: file must be a suite-local .sx path without '..'")
        candidate=root/relative
        if candidate.is_symlink():
            raise ValueError(f"{test_id}: symlinked suite sources are not permitted")
        source=candidate.resolve(strict=True)
        try:
            source.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"{test_id}: source path escapes the suite directory") from exc
        if not source.is_file():
            raise ValueError(f"{test_id}: source is not a regular file")
        if not isinstance(item["act"],str) or not item["act"].strip():
            raise ValueError(f"{test_id}: act must be a non-empty string")
        entry={
            "id":test_id,
            "file":relative.as_posix(),
            "source":source,
            "act":item["act"],
            "mode":mode,
        }
        if mode in ("run","native"):
            if "args" not in item or not isinstance(item["args"],list):
                raise ValueError(f"{test_id}: {mode} mode requires a JSON array 'args' (use [] for no arguments)")
            entry["args"]=item["args"]
            if mode=="native":
                expected_exit=item.get("expected_exit")
                if type(expected_exit) is not int or expected_exit not in (0,6):
                    raise ValueError(f"{test_id}: native mode requires expected_exit 0 or 6")
                entry["expected_exit"]=expected_exit
                if expected_exit==0 and "expected" not in item:
                    raise ValueError(f"{test_id}: native expected_exit 0 requires an exact JSON 'expected' result")
                if expected_exit==6 and "expected" in item:
                    raise ValueError(f"{test_id}: native expected_exit 6 must not declare a result")
            if "expected" in item:
                entry["expected"]=item["expected"]
        entries.append(entry)
        referenced_files.add(relative.as_posix())

    suite_sources=set()
    for candidate in root.rglob("*.sx"):
        if candidate.is_symlink():
            raise ValueError(f"symlinked .sx source is not permitted in a suite: {candidate}")
        if candidate.is_file():
            suite_sources.add(candidate.relative_to(root).as_posix())
    unlisted=sorted(suite_sources-referenced_files)
    missing=sorted(referenced_files-suite_sources)
    if unlisted:
        raise ValueError("suite contains unlisted .sx source(s): "+", ".join(unlisted))
    if missing:
        raise ValueError("manifest source coverage is inconsistent: "+", ".join(missing))
    return root,entries


def cmd_test(args):
    """Execute Shera source tests and explicitly selected native-binary acceptance cases."""
    try:
        root,entries=_load_shera_test_manifest(args.directory)
    except (OSError,ValueError,TypeError,json.JSONDecodeError) as exc:
        print(f"suite error: {exc}",file=sys.stderr)
        return EXIT["syntax"]

    program_cache={}
    native_build_cache={}
    native_temp_root=Path(tempfile.mkdtemp(prefix="shera-native-tests-"))
    results=[]

    def native_executable(entry):
        source=entry["source"]
        source_key=str(source)
        cache_key=(source_key,entry["act"])
        if cache_key in native_build_cache:
            return native_build_cache[cache_key]

        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        build_dir=native_temp_root/hashlib.sha256(source_key.encode("utf-8")).hexdigest()[:16]
        build_dir.mkdir(parents=True,exist_ok=True)
        private_key=Ed25519PrivateKey.generate()
        key_path=build_dir/"ephemeral-ed25519-private.pem"
        key_path.write_bytes(private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        output_dir=build_dir/"native"
        command=[
            sys.executable,"-m","src.cli.main","build-native",str(source),
            "--exe","--signing-key",str(key_path),"--output",str(output_dir),
        ]
        built=subprocess.run(
            command,cwd=Path.cwd(),capture_output=True,text=True,
            timeout=120,shell=False,
        )
        if built.returncode!=0:
            detail=(built.stderr or built.stdout or "native compiler returned no diagnostic").strip()
            raise RuntimeError(f"native build failed (exit {built.returncode}): {detail}")

        manifest=json.loads((output_dir/"manifest.json").read_text(encoding="utf-8"))
        artifact=next((
            item for item in manifest.get("artifacts",[])
            if item.get("act")==entry["act"]
            and item.get("kind")=="standalone-executable"
        ),None)
        if artifact is None:
            available=[item.get("act") for item in manifest.get("artifacts",[])]
            raise RuntimeError(f"native executable for act {entry['act']!r} is missing; built acts: {available}")
        binary_name=artifact.get("binary")
        if not isinstance(binary_name,str) or Path(binary_name).name!=binary_name:
            raise RuntimeError("native manifest contains an invalid executable path")
        executable=output_dir/binary_name
        if not executable.is_file():
            raise RuntimeError(f"native executable was not emitted: {binary_name}")
        native_build_cache[cache_key]=executable
        return executable

    for entry in entries:
        result={
            "id":entry["id"],"file":entry["file"],"act":entry["act"],
            "mode":entry["mode"],"passed":False,
        }
        source=entry["source"]
        cache_key=str(source)
        if cache_key not in program_cache:
            try:
                parsed=parse(source.read_text(encoding="utf-8"))
                needs_specialization=any(
                    item["mode"]=="native" and item["source"]==source for item in entries
                )
                program_cache[cache_key]=monomorphize_program(parsed) if needs_specialization else parsed
            except Exception as exc:
                program_cache[cache_key]=exc
        cached=program_cache[cache_key]
        if isinstance(cached,Exception):
            result["reason"]=f"source parse or specialization failed: {cached}"
            results.append(result)
            continue
        program=cached
        if not any(act.name==entry["act"] for act in program.acts):
            result["reason"]=f"act {entry['act']!r} was not found in {entry['file']}"
            results.append(result)
            continue

        try:
            mode=entry["mode"]
            if mode=="native":
                arguments=[]
                for value in entry["args"]:
                    if isinstance(value,bool):
                        arguments.append("true" if value else "false")
                    elif isinstance(value,int):
                        arguments.append(str(value))
                    else:
                        raise ValueError("native argv accepts JSON integers and booleans only")
                executable=native_executable(entry)
                executed=subprocess.run(
                    [str(executable),*arguments],
                    cwd=Path.cwd(),capture_output=True,text=True,
                    timeout=10,shell=False,
                )
                result["native_exit_code"]=executed.returncode
                expected_exit=entry["expected_exit"]
                if executed.returncode!=expected_exit:
                    diagnostic=(executed.stderr or executed.stdout or "native process returned no diagnostic").strip()
                    result["reason"]=(
                        f"native executable exited {executed.returncode}; "
                        f"expected exit {expected_exit}: {diagnostic}"
                    )
                elif expected_exit==6:
                    diagnostic=(executed.stderr or "").strip()
                    if "runtime guard failure" not in diagnostic:
                        result["reason"]=(
                            "native executable returned expected exit 6 without the runtime guard diagnostic: "
                            +diagnostic
                        )
                    else:
                        result["passed"]=True
                        result["reason"]="native executable hit the expected runtime guard (exit 6)"
                else:
                    try:
                        payload=json.loads(executed.stdout)
                        actual=payload["result"]
                    except (json.JSONDecodeError,KeyError,TypeError) as exc:
                        raise RuntimeError(f"native executable emitted invalid JSON result: {exc}") from exc
                    result["actual"]=actual
                    result["expected"]=entry["expected"]
                    if actual!=entry["expected"]:
                        result["reason"]=(
                            "native runtime completed but result differs: expected "
                            +repr(entry["expected"])+", received "+repr(actual)
                        )
                    else:
                        result["passed"]=True
                        result["reason"]="native executable exited 0 and returned the expected result"
            elif mode=="run":
                validation=check(program)
                if validation.errors:
                    result["reason"]="type-check failed: "+"; ".join(validation.errors)
                else:
                    actual=Interpreter(program).call(entry["act"],entry["args"])
                    result["actual"]=actual
                    if "expected" in entry:
                        result["expected"]=entry["expected"]
                    if "expected" in entry and actual!=entry["expected"]:
                        result["reason"]=(
                            "runtime completed but result differs: expected "
                            +repr(entry["expected"])+", received "+repr(actual)
                        )
                    else:
                        result["passed"]=True
                        result["reason"]="runtime pact guards passed"
            else:
                reports=verify_program(program,2)
                report=next(item for item in reports if item.act==entry["act"])
                report_data=report.to_dict()
                result["verification"]=report_data
                result["observed"]=report.verdict
                if mode=="prove":
                    result["passed"]=report.verdict=="PROVEN"
                    if not result["passed"]:
                        result["reason"]=f"expected PROVEN, received {report.verdict}: {report.explanation}"
                    else:
                        result["reason"]="all reported pact obligations are PROVEN"
                elif mode=="breach":
                    witness=report.counter_example
                    result["counter_example"]=witness
                    result["passed"]=(
                        report.verdict=="BREACH"
                        and isinstance(witness,dict)
                        and bool(witness)
                    )
                    if not result["passed"]:
                        result["reason"]=(
                            f"expected BREACH with a concrete counterexample, received "
                            f"{report.verdict}: {report.explanation}"
                        )
                    else:
                        result["reason"]="expected BREACH produced a concrete counterexample"
                else:
                    result["passed"]=report.verdict=="UNKNOWN"
                    if not result["passed"]:
                        result["reason"]=f"expected UNKNOWN, received {report.verdict}: {report.explanation}"
                    else:
                        result["reason"]="unsupported or undecided obligation remained UNKNOWN"
        except subprocess.TimeoutExpired:
            result["passed"]=False
            result["reason"]="native process timed out"
        except Exception as exc:
            result["passed"]=False
            result["reason"]=f"{type(exc).__name__}: {exc}"
        results.append(result)

    shutil.rmtree(native_temp_root,ignore_errors=True)
    passed=sum(1 for item in results if item["passed"])
    failed=len(results)-passed
    report={
        "schema_version":1,
        "suite":root.name,
        "compiler_version":COMPILER_VERSION,
        "total":len(results),
        "passed":passed,
        "failed":failed,
        "status":"PASS" if failed==0 else "FAIL",
        "tests":results,
    }
    report_path=Path(args.report).expanduser() if args.report else root/".shera-test-report.json"
    try:
        report_path.parent.mkdir(parents=True,exist_ok=True)
        temporary=report_path.with_name(report_path.name+".tmp")
        temporary.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        os.replace(temporary,report_path)
    except OSError as exc:
        print(f"test report error: could not write {report_path}: {exc}",file=sys.stderr)
        return EXIT["test"]

    for item in results:
        status="PASS" if item["passed"] else "FAIL"
        detail=item.get("reason","")
        if item["mode"]=="breach" and item.get("counter_example"):
            detail += "; counterexample: "+_format_counterexample(item["counter_example"])
        elif item["mode"]=="native" and item["passed"] and item.get("native_exit_code")==6:
            detail += "; expected native guard exit: 6"
        elif item["mode"] in ("run","native") and item["passed"]:
            detail += "; result: "+json.dumps(item.get("actual"),ensure_ascii=False,default=repr)
        elif item["mode"] in ("prove","unknown"):
            detail += "; observed: "+str(item.get("observed","UNKNOWN"))
        print(f"[{status}] {item['id']} ({item['mode']}) {item['file']}::{item['act']} — {detail}")
    print(f"Summary: {passed}/{len(results)} passed; {failed} failed.")
    print(f"JSON report: {report_path}")
    return 0 if failed==0 else EXIT["test"]



def _standalone_shera_binary(root):
    """Prefer the distributed static executable; use the build cache only as fallback."""
    candidates = (root / "dist" / "shera", root / ".shera" / "cache" / "shera")
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def cmd_pkg_verify(args):
    """Dispatch package verification to the standalone native driver."""
    root = Path(__file__).resolve().parents[2]
    binary = _standalone_shera_binary(root)
    if binary is None:
        binary = root / ".shera" / "cache" / "shera"
        binary.parent.mkdir(parents=True, exist_ok=True)
        build_script = root / "native" / "build.sh"
        built = subprocess.run(
            ["bash", str(build_script), str(binary)],
            cwd=root, check=False, capture_output=True, text=True,
        )
        if built.returncode != 0:
            detail = (built.stderr or built.stdout or "standalone native build failed").strip()
            print(f"package verifier standalone native build failed: {detail}", file=sys.stderr)
            return built.returncode or 1
        if not binary.is_file() or not os.access(binary, os.X_OK):
            print("package verifier standalone native build did not produce an executable", file=sys.stderr)
            return 1
    command = [
        str(binary), "pkg", "verify",
        str(Path(args.manifest).expanduser()),
        str(Path(args.public_key).expanduser()),
    ]
    if getattr(args, "source", None):
        command.append(str(Path(args.source).expanduser()))
    executed = subprocess.run(command, cwd=root, check=False)
    return executed.returncode


def cmd_mutate(args):
    paths=[args.file] if args.file else project_files()
    try: loaded=load_project(paths)
    except ValueError as e: print(e,file=sys.stderr); return EXIT["syntax"]
    try: policy=load_cli_policy(args.policy_file)
    except (OSError,ValueError,TrustArtifactError) as e: print(f"policy error: {e}",file=sys.stderr); return EXIT["audit"]
    reports=[]; total_killed=0; total_gap=0
    for path,entry_program in loaded:
        p=entry_program
        if p.brings:
            try:
                p=load_linked_project(path).program
            except ModuleResolutionError as e:
                print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
        try:
            p=monomorphize_program(p)
        except GenericInstantiationError as exc:
            print(f"generic instantiation error in {path}: {exc}",file=sys.stderr); return EXIT["type"]
        check_or_exit(p, policy=policy)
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
            policy=load_cli_policy("strict.policy")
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
    p=read_program(args.file)
    try:
        p=monomorphize_program(p)
    except GenericInstantiationError as exc:
        print(f"generic instantiation error: {exc}",file=sys.stderr); return EXIT["type"]
    try: policy=load_cli_policy(args.policy_file)
    except (OSError,ValueError,TrustArtifactError) as e: print(f"policy error: {e}",file=sys.stderr); return EXIT["audit"]
    check_or_exit(p, policy=policy)
    reports,_=verify_with_cache(p,args.tier,checker_policy=policy)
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

def cmd_fmt(args):
    path=Path(args.file)
    source=path.read_text(encoding="utf-8")
    formatted=format_source(source)
    if args.check:
        if source != formatted:
            print(f"{path}: formatting required",file=sys.stderr)
            return 1
        print(f"{path}: formatted")
        return 0
    if args.stdout:
        sys.stdout.write(formatted)
    else:
        path.write_text(formatted,encoding="utf-8")
    return 0


def cmd_doc(args):
    path=Path(args.file)
    program=parse(path.read_text(encoding="utf-8"))
    rendered=render_docs(program,args.format)
    if args.output:
        Path(args.output).write_text(rendered,encoding="utf-8")
    else:
        sys.stdout.write(rendered)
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
    p=argparse.ArgumentParser(prog="shera",description="Shera v0.3 formally verified systems programming language tools")
    subs=p.add_subparsers(dest="command",required=True)
    s=subs.add_parser("parse"); s.add_argument("file"); s.set_defaults(func=cmd_parse)
    s=subs.add_parser("fmt",help="format Shera source deterministically"); s.add_argument("file"); s.add_argument("--check",action="store_true",help="fail if formatting changes are required"); s.add_argument("--stdout",action="store_true",help="write formatted source to stdout without modifying the file"); s.set_defaults(func=cmd_fmt)
    s=subs.add_parser("doc",help="extract act/form documentation and contracts"); s.add_argument("file"); s.add_argument("--format",choices=("json","markdown"),default="json"); s.add_argument("--output"); s.set_defaults(func=cmd_doc)
    s=subs.add_parser("check"); s.add_argument("file"); s.add_argument("--policy-file",default="strict.policy"); s.set_defaults(func=cmd_check)
    s=subs.add_parser("verify"); s.add_argument("--tier",type=parse_tier,choices=(1,2,3,"auto"),default=2); s.add_argument("file"); s.add_argument("--format",choices=("json","text"),default="json"); s.add_argument("--policy-file",default="strict.policy"); s.set_defaults(func=cmd_verify)
    s=subs.add_parser("build"); s.add_argument("--tier",type=parse_tier,choices=(1,2,3,"auto"),default=2); s.add_argument("--strict",action="store_true",help="reject any non-PROVEN obligation"); s.add_argument("--policy",choices=("development","strict"),default="development"); s.add_argument("--policy-file",default="strict.policy"); s.add_argument("--dependency-manifest",action="append",default=[],help="local external dependency manifest; repeatable"); s.add_argument("--dependency-source",action="append",default=[],help="source file for dependency manifests, in order"); s.add_argument("--package-public-key",help="Ed25519 trust key (or SHERA_PACKAGE_TRUST_PUBLIC_KEY)"); s.set_defaults(func=cmd_build)
    s=subs.add_parser("build-native"); s.add_argument("file",nargs="?"); s.add_argument("--target",choices=("native","wasm32"),default="native"); s.add_argument("--output",default=".shera/native"); s.add_argument("--cc",default="cc"); s.add_argument("--tier",type=int,choices=(2,3),default=2); s.add_argument("--opt-level",choices=("0","1","2","3","s"),default="2"); s.add_argument("--signing-key",help="external Ed25519 PEM private key; defaults to SHERA_NATIVE_SIGNING_KEY"); s.add_argument("--exe",action="store_true",help="emit standalone scalar-argv executable with main()"); s.add_argument("--strict",action="store_true",help="legacy alias for --policy=strict"); s.add_argument("--policy",choices=("development","strict"),default="development"); s.add_argument("--policy-file",default="strict.policy"); s.add_argument("--link-source",action="append",default=[],help="C source file linked into foreign native stubs; may be repeated"); s.set_defaults(func=cmd_build_native)
    pkg=subs.add_parser("pkg",help="local package operations"); pkg_sub=pkg.add_subparsers(dest="pkg_command",required=True)
    s=pkg_sub.add_parser("verify",help="authenticate and enforce a package manifest using the native verifier")
    s.add_argument("manifest",help="path to Shera.pkg.json")
    s.add_argument("--public-key",required=True,help="external Ed25519 PEM trust anchor"); s.add_argument("--source",help="source file checked against manifest.source_hash")
    s.set_defaults(func=cmd_pkg_verify)
    s=subs.add_parser("verify-artifact",help="authenticate a native/WASM artifact without executing it"); s.add_argument("artifact"); s.add_argument("--trust-key",required=True); s.add_argument("--act",help="proof key or act name; use realm.act when ambiguous"); s.add_argument("--emit-proof",help="write a standalone per-act/module inclusion certificate"); s.set_defaults(func=cmd_verify_artifact)
    s=subs.add_parser("verify-proof",help="verify a standalone Merkle inclusion certificate offline"); s.add_argument("file"); s.add_argument("--trust-key",required=True); s.set_defaults(func=cmd_verify_proof)
    s=subs.add_parser("recheck-artifact",help="independently re-solve signed obligations without executing the artifact"); s.add_argument("artifact"); s.add_argument("--trust-key",required=True); s.set_defaults(func=cmd_recheck_artifact)
    s=subs.add_parser("exec-native"); s.add_argument("artifact"); s.add_argument("--act"); s.add_argument("--args",default="[]",help="JSON array of positional arguments"); s.add_argument("--policy",choices=("strict",),default="strict"); s.add_argument("--trust-key",help="external Ed25519 PEM public key; defaults to SHERA_NATIVE_TRUST_PUBLIC_KEY"); s.set_defaults(func=cmd_exec_native)
    s=subs.add_parser("exec-wasm"); s.add_argument("artifact"); s.add_argument("--act"); s.add_argument("--args",default="[]",help="JSON array of positional arguments"); s.add_argument("--policy",choices=("strict",),default="strict"); s.add_argument("--trust-key",help="external Ed25519 PEM public trust key; defaults to SHERA_NATIVE_TRUST_PUBLIC_KEY"); s.set_defaults(func=cmd_exec_wasm)
    s=subs.add_parser("run"); s.add_argument("file"); s.add_argument("--act"); s.add_argument("--args",help="JSON array of positional arguments"); s.add_argument("--tier",type=int,choices=(1,2,3),default=1); s.add_argument("--policy",choices=("development","strict"),default="development"); s.add_argument("--policy-file",default="strict.policy"); s.set_defaults(func=cmd_run)
    s=subs.add_parser("test",help="run a manifest-driven suite of Shera .sx tests"); s.add_argument("directory",nargs="?",default="suite"); s.add_argument("--report",help="JSON report destination (default: <suite>/.shera-test-report.json)"); s.set_defaults(func=cmd_test)
    s=subs.add_parser("mutate"); s.add_argument("--suggest",action="store_true",default=True); s.add_argument("--tier",type=int,choices=(1,2,3),default=2); s.add_argument("--policy-file",default="strict.policy"); s.add_argument("file",nargs="?"); s.set_defaults(func=cmd_mutate)
    s=subs.add_parser("audit"); s.add_argument("--policy",choices=("production","development","strict"),default="production"); s.set_defaults(func=cmd_audit)
    s=subs.add_parser("sgr"); s.add_argument("file"); s.add_argument("--tier",type=int,choices=(1,2,3),default=1); s.add_argument("--policy-file",default="strict.policy"); s.add_argument("--output",action="store_true"); s.set_defaults(func=cmd_sgr)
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
