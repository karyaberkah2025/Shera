from __future__ import annotations
import argparse, json, sys, traceback
from pathlib import Path
from src.parser.parser import parse, ParseError
from src.lexer.lexer import LexError
from src.checker.checker import check
from src.dsa.solver import verify_program, solver_version
from src.cache.essence import essence_hash, act_context_hash
from src.cache.proof_cache import ProofCache
from src.ledger.ledger import Ledger, collect_entries
from src.sgr.emit import act_sgr
from src.lower.lower import lower_act
from src.interp.interpreter import run_program, RuntimeGuardError
from src.mutate.mutate import mutation_report
from src.modules.loader import load_linked_project, ModuleResolutionError

EXIT={"syntax":2,"type":3,"breach":4,"unknown":5,"runtime":6,"mutation":7,"audit":8,"module":9}

def read_program(path):
    try: return parse(Path(path).read_text(encoding="utf-8"))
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
        try: programs.append((Path(path),parse(Path(path).read_text(encoding="utf-8"))))
        except (ParseError,LexError) as e: raise ValueError(f"{path}: {e}")
    return programs

def check_or_exit(program):
    r=check(program)
    for w in r.warnings: print(f"warning: {w}",file=sys.stderr)
    if r.errors:
        for e in r.errors: print(f"type error: {e}",file=sys.stderr)
        raise SystemExit(EXIT["type"])
    return r

def verify_with_cache(program,tier=2,cache=None):
    cache=cache or ProofCache(); reports=[]; hits=0
    # Validate before consulting cached verdicts. Invalid source must never
    # reuse a historical PROVEN result. Validate once to keep large projects linear.
    if tier>=2:
        validation=check(program)
        if validation.errors:
            return ([{"verdict":"UNKNOWN","act":a.name,"realm":program.realm,"tier":tier,
                      "explanation":"type-check failed before DSA: "+"; ".join(validation.errors),
                      "solver":"checker-gate"} for a in program.acts],0)
    for act in program.acts:
        h=essence_hash(act,{s.name:s for s in program.seals})
        context_hash=act_context_hash(program,act)
        key=cache.key(h,tier,solver_version(),"0.1.2",{"dsa_semantics":"g3-symbolic-state-records-1","act_context":context_hash})
        if tier>=2 and act.foreign:
            from src.dsa.solver import verify_act
            report=verify_act(program,act,tier,h,_validated=True).to_dict()
            cache.put(key,report); reports.append(report); continue
        cached=cache.get(key)
        if cached:
            hits+=1
            rebound=dict(cached); rebound["act"]=act.name; rebound["realm"]=program.realm; rebound["essence"]=h; rebound["elapsed_ms"]=0
            reports.append(rebound); continue
        if tier==1:
            report={"verdict":"NOT_RUN","act":act.name,"realm":program.realm,"tier":1,"explanation":"Tier 1 uses runtime guards; static verification is intentionally not run","essence":h,"solver":"runtime-guard"}
        else:
            from src.dsa.solver import verify_act
            report=verify_act(program,act,tier,h,_validated=True).to_dict()
        cache.put(key,report); reports.append(report)
    return reports,hits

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

def cmd_verify(args):
    try:
        linked=load_linked_project(args.file)
    except ModuleResolutionError as e:
        print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
    p=linked.program
    check_or_exit(p)
    reports,_=verify_with_cache(p,args.tier); print(json.dumps(reports,indent=2,ensure_ascii=False))
    if args.tier==1: return 0
    if any(x["verdict"]=="BREACH" for x in reports): return EXIT["breach"]
    if any(x["verdict"]=="UNKNOWN" for x in reports): return EXIT["unknown"]
    return 0

def cmd_build(args):
    try: loaded=load_project()
    except ValueError as e: print(e,file=sys.stderr); return EXIT["syntax"]
    if not loaded: print("no .sx source files found",file=sys.stderr); return EXIT["syntax"]
    all_reports=[]; tiers={}; reportmap={}; builds=[]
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
        reports,_=verify_with_cache(p,args.tier)
        for a,report in zip(p.acts,reports):
            tiers[a.name]=args.tier; reportmap[(p.realm,a.name)]=report
            if args.tier>=3 and report["verdict"]!="PROVEN": return EXIT["breach"] if report["verdict"]=="BREACH" else EXIT["unknown"]
            if args.tier==2 and report["verdict"]=="BREACH": return EXIT["breach"]
        builds.append({"file":str(path),"realm":p.realm,"linked_realms":linked_realms,"acts":[lower_act(a,args.tier,rp) for a,rp in zip(p.acts,reports)],"reports":reports})
        all_reports.extend(reports)
    entries=[]
    # Preserve source-realm provenance in the trust ledger. Build/type-check
    # linked graphs above, but ledger entries are collected from the original
    # per-file programs and their own reports rather than attributing imported
    # declarations to the entry realm.
    for _,source_program in loaded:
        entries.extend(collect_entries([source_program],tiers,reportmap))
    Ledger().write(entries)
    out=Path(".shera/build"); out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps({"spec_version":"0.1.1","tier":args.tier,"builds":builds,"trust_ledger":".shera/ledger.json"},indent=2))
    label={1:"unverified",2:"verified-partial",3:"verified"}[args.tier]
    print(json.dumps({"status":"BUILT","tier":args.tier,"binary_label":label,"files":len(loaded),"acts":len(all_reports)},indent=2))
    return 0

def cmd_run(args):
    try:
        linked=load_linked_project(args.file)
    except ModuleResolutionError as e:
        print(f"module error: {e}",file=sys.stderr); return EXIT["module"]
    p=linked.program
    check_or_exit(p)
    try:
        argv=json.loads(args.args) if args.args else []
        reports,_=verify_with_cache(p,args.tier)
        if any(item["verdict"]=="BREACH" for item in reports):
            print(json.dumps({"status":"BREACH","tier":args.tier,"reports":reports},ensure_ascii=False),file=sys.stderr)
            return EXIT["breach"]
        if args.tier==3 and any(item["verdict"]!="PROVEN" for item in reports):
            print(json.dumps({"status":"UNKNOWN","tier":3,"reports":reports},ensure_ascii=False),file=sys.stderr)
            return EXIT["unknown"]
        # Interpreter execution always retains runtime pact guards, including
        # when Tier 2 has proved a pact; guard removal belongs to code lowering.
        value=run_program(p,args.act,argv)
        print(json.dumps({"result":value,"tier":args.tier,"verification":reports,
                          "runtime_guards":"ACTIVE","linked_realms":list(linked.order)},ensure_ascii=False))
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
    result=Ledger().audit(args.policy); print(json.dumps(result,indent=2,ensure_ascii=False))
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

def make_parser():
    p=argparse.ArgumentParser(prog="shera",description="Shera v0.1 semantic-contract language tools")
    subs=p.add_subparsers(dest="command",required=True)
    s=subs.add_parser("parse"); s.add_argument("file"); s.set_defaults(func=cmd_parse)
    s=subs.add_parser("check"); s.add_argument("file"); s.set_defaults(func=cmd_check)
    s=subs.add_parser("verify"); s.add_argument("--tier",type=int,choices=(1,2,3),default=2); s.add_argument("file"); s.set_defaults(func=cmd_verify)
    s=subs.add_parser("build"); s.add_argument("--tier",type=int,choices=(1,2,3),default=2); s.set_defaults(func=cmd_build)
    s=subs.add_parser("run"); s.add_argument("file"); s.add_argument("--act"); s.add_argument("--args",help="JSON array of positional arguments"); s.add_argument("--tier",type=int,choices=(1,2,3),default=1); s.set_defaults(func=cmd_run)
    s=subs.add_parser("mutate"); s.add_argument("--suggest",action="store_true",default=True); s.add_argument("--tier",type=int,choices=(1,2,3),default=2); s.add_argument("file",nargs="?"); s.set_defaults(func=cmd_mutate)
    s=subs.add_parser("audit"); s.add_argument("--policy",choices=("production","development"),default="production"); s.set_defaults(func=cmd_audit)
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
