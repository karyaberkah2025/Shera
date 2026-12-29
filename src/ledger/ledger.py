from __future__ import annotations
import json, hashlib
from pathlib import Path
from src.ast.nodes import *
from src.cache.essence import essence_hash

CRITICAL_REALMS=("kernel","crypto","money","security")


def _walk_statements(statements):
    for statement in statements:
        yield statement
        if statement.body:
            yield from _walk_statements(statement.body)
        for _, arm in statement.arms:
            if isinstance(arm, list):
                yield from _walk_statements(arm)


def collect_entries(programs,tiers=None,reports=None):
    entries=[]; tiers=tiers or {}; reports=reports or {}
    for p in programs:
        for a in p.acts:
            for s in _walk_statements(a.body):
                if s.kind=="assumed":
                    entries.append({"kind":"assumed","realm":p.realm,"act":a.name,
                                    "statement":s.expr.value,"reviewed_by":None})
            if a.foreign:
                rv=reports.get((p.realm,a.name)) or {}
                entries.append({"kind":"foreign","target":a.foreign,"realm":p.realm,
                                "act":a.name,
                                "boundary_guards":bool(a.asks and a.vows and rv.get("verdict")=="PROVEN")})
            for b in a.budget_bounds:
                entries.append({"kind":"budget","realm":p.realm,"act":a.name,
                                "limit":b.name,"expression":_expr_text(b.expr),
                                "enforcement":"runtime","label":"RUNTIME-MONITORED"})
            if tiers.get(a.name)==1:
                entries.append({"kind":"unverified","realm":p.realm,"artifact":a.name,"tier":1})
            if any(v.kind=="bool" and v.value is True for v in a.vows):
                entries.append({"kind":"weak_pact","realm":p.realm,"act":a.name})
            rv=reports.get((p.realm,a.name))
            if rv and rv.get("verdict")=="UNKNOWN":
                explicit=any(s.kind=="assumed" for s in a.body)
                if not explicit:
                    entries.append({"kind":"unknown","realm":p.realm,"act":a.name,
                                    "essence":essence_hash(a,{s.name:s for s in p.seals})})
                else:
                    entries.append({"kind":"assumed","realm":p.realm,"act":a.name,
                                    "statement":f"accepted UNKNOWN for {a.name}",
                                    "reviewed_by":"owner"})
    return entries


def _expr_text(e):
    if e.kind in ("number","text","bool","ident","result"):
        return str(e.value if e.value is not None else "result")
    if e.kind=="binary":
        return f"{_expr_text(e.children[0])} {e.value} {_expr_text(e.children[1])}"
    return e.kind


class Ledger:
    SCHEMA_VERSION=2
    def __init__(self,path=".shera/ledger.json",project="shera",spec_version="0.1.1"):
        self.path=Path(path); self.project=project; self.spec_version=spec_version

    @staticmethod
    def _integrity_digest(payload):
        material={k:v for k,v in payload.items() if k!="integrity"}
        encoded=json.dumps(material,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        return hashlib.sha3_256(encoded.encode("utf-8")).hexdigest()

    def write(self,entries,audit_chain=None):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        payload={"schema_version":self.SCHEMA_VERSION,"project":self.project,
                 "spec_version":self.spec_version,"entries":entries,
                 "audit_chain":audit_chain or {}}
        payload["integrity"]={"algorithm":"sha3-256","digest":self._integrity_digest(payload)}
        tmp=self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload,indent=2,sort_keys=True),encoding="utf-8")
        tmp.replace(self.path)
        return payload

    def read(self): return json.loads(self.path.read_text(encoding="utf-8"))

    def audit(self,policy="production"):
        try:
            payload=self.read()
        except FileNotFoundError:
            return {"verdict":"FAIL","policy":policy,"failures":["ledger tidak ditemukan"],"entry_count":0}
        except (json.JSONDecodeError,OSError) as exc:
            return {"verdict":"FAIL","policy":policy,"failures":[f"ledger tidak dapat dibaca: {exc}"],"entry_count":0}
        if not isinstance(payload,dict):
            return {"verdict":"FAIL","policy":policy,"failures":["ledger root harus berupa object"],"entry_count":0}
        failures=[]
        integrity=payload.get("integrity")
        if payload.get("schema_version")!=self.SCHEMA_VERSION:
            failures.append("ledger schema tidak didukung atau belum memiliki integrity metadata")
        if not isinstance(integrity,dict) or integrity.get("algorithm")!="sha3-256":
            failures.append("ledger integrity metadata hilang atau algoritma tidak didukung")
        elif integrity.get("digest")!=self._integrity_digest(payload):
            failures.append("ledger integrity checksum mismatch")
        entries=payload.get("entries",[])
        if not isinstance(entries,list):
            failures.append("ledger entries harus berupa array"); entries=[]
        elif any(not isinstance(entry,dict) for entry in entries):
            failures.append("setiap ledger entry harus berupa object")
            entries=[entry for entry in entries if isinstance(entry,dict)]
        if policy in ("production","strict"):
            for e in entries:
                kind=e.get("kind")
                realm=e.get("realm","")
                if kind=="assumed" and any(realm==x or realm.startswith(x+".") for x in CRITICAL_REALMS):
                    failures.append(f"assumed di realm kritis: {realm}")
                elif kind=="foreign" and e.get("boundary_guards") is not True:
                    failures.append(f"foreign tanpa guard: {e.get('target')}")
                elif kind=="unverified": failures.append(f"artefak unverified: {e.get('artifact')}")
                elif kind=="unknown": failures.append(f"UNKNOWN obligation: {e.get('act')}")
        elif policy!="development":
            failures.append(f"unknown policy {policy}")
        return {"verdict":"FAIL" if failures else "PASS","policy":policy,
                "failures":failures,"entry_count":len(entries)}
