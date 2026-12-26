from __future__ import annotations
import json
from pathlib import Path
from src.ast.nodes import *
from src.cache.essence import essence_hash

CRITICAL_REALMS=("kernel","crypto","money")

def collect_entries(programs,tiers=None,reports=None):
    entries=[]; tiers=tiers or {}; reports=reports or {}
    for p in programs:
        critical=any(p.realm==x or p.realm.startswith(x+".") for x in CRITICAL_REALMS)
        for a in p.acts:
            for s in a.body:
                if s.kind=="assumed":
                    entries.append({"kind":"assumed","realm":p.realm,"statement":s.expr.value,"reviewed_by":None})
            if a.foreign:
                entries.append({"kind":"foreign","target":a.foreign,"realm":p.realm,"act":a.name,"boundary_guards":bool(a.asks and a.vows)})
            for b in a.budget_bounds:
                entries.append({"kind":"budget","realm":p.realm,"act":a.name,"limit":b.name,"expression":_expr_text(b.expr),"enforcement":"runtime","label":"RUNTIME-MONITORED"})
            if tiers.get(a.name)==1:
                entries.append({"kind":"unverified","realm":p.realm,"artifact":a.name,"tier":1})
            if any(v.kind=="bool" and v.value is True for v in a.vows):
                entries.append({"kind":"weak_pact","realm":p.realm,"act":a.name})
            rv=reports.get((p.realm,a.name))
            if rv and rv.get("verdict")=="UNKNOWN":
                explicit=any(s.kind=="assumed" for s in a.body)
                if not explicit: entries.append({"kind":"unknown","realm":p.realm,"act":a.name,"essence":essence_hash(a,{s.name:s for s in p.seals})})
                else: entries.append({"kind":"assumed","realm":p.realm,"statement":f"accepted UNKNOWN for {a.name}","reviewed_by":"owner"})
    return entries

def _expr_text(e):
    if e.kind in ("number","text","bool","ident","result"): return str(e.value if e.value is not None else "result")
    if e.kind=="binary": return f"{_expr_text(e.children[0])} {e.value} {_expr_text(e.children[1])}"
    return e.kind

class Ledger:
    def __init__(self,path=".shera/ledger.json",project="shera",spec_version="0.1.0"):
        self.path=Path(path); self.project=project; self.spec_version=spec_version
    def write(self,entries):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        payload={"project":self.project,"spec_version":self.spec_version,"entries":entries}
        tmp=self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(payload,indent=2,sort_keys=True)); tmp.replace(self.path)
        return payload
    def read(self): return json.loads(self.path.read_text())
    def audit(self,policy="production"):
        try: entries=self.read().get("entries",[])
        except FileNotFoundError: return {"verdict":"FAIL","policy":policy,"failures":["ledger tidak ditemukan"],"entry_count":0}
        failures=[]
        if policy=="production":
            for e in entries:
                kind=e.get("kind")
                if kind=="assumed" and any(e.get("realm","")==x or e.get("realm","").startswith(x+".") for x in CRITICAL_REALMS): failures.append(f"assumed di realm kritis: {e.get('realm')}")
                elif kind=="foreign" and not e.get("boundary_guards",False): failures.append(f"foreign tanpa guard: {e.get('target')}")
                elif kind=="unverified": failures.append(f"artefak unverified: {e.get('artifact')}")
                elif kind=="unknown": failures.append(f"UNKNOWN tanpa assumed: {e.get('act')}")
        elif policy!="development": failures.append(f"unknown policy {policy}")
        return {"verdict":"FAIL" if failures else "PASS","policy":policy,"failures":failures,"entry_count":len(entries)}
