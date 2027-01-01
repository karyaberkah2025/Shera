from __future__ import annotations
import hashlib, json
from src.ast.nodes import *
from src.dsa.solver import DSA_SEMANTICS

def _type(t): return {"name":t.name,"args":[_type(x) for x in t.args]}

def _normalizer(act:ActDecl,constants=None):
    names={}; constants=constants or {}
    def var(n):
        if n not in names: names[n]=f"v{len(names)}"
        return names[n]
    def expr(e):
        k=e.kind
        if k=="ident" and e.value in constants:
            seal=constants[e.value]
            if isinstance(seal,SealDecl): return {"seal_value":expr(seal.value),"seal_type":_type(seal.type)}
            if isinstance(seal,Expr): return {"seal_value":expr(seal)}
        if k in ("number","text","bool"): return {k:e.value}
        if k=="ident": return {"ident":var(e.value)}
        if k=="old": return {"old":var(e.value)}
        if k=="result": return {"result":True}
        # Concurrency nodes carry semantic AST data outside Expr.children.
        # In particular channel payloads are TypeRef objects, not JSON scalars.
        if k=="channel": return {"channel":_type(e.value)}
        if k=="send": return {"send":[expr(x) for x in e.children]}
        if k=="receive": return {"receive":expr(e.children[0])}
        if k=="await":
            return {
                "await":expr(e.children[0]),
                "on_cancel":block(e.value) if e.value is not None else None,
            }
        if k=="unary": return {"unary":e.value,"arg":expr(e.children[0])}
        if k=="binary":
            xs=[expr(x) for x in e.children]
            if e.value in ("+","*","==","!=","&&","||"): xs=sorted(xs,key=lambda x:json.dumps(x,sort_keys=True,separators=(",",":")))
            return {"binary":e.value,"args":xs}
        if k=="ite": return {"ite":[expr(x) for x in e.children]}
        if k=="list": return {"list":[expr(x) for x in e.children]}
        if k=="member": return {"member":e.value,"base":expr(e.children[0])}
        if k=="call":
            target=e.children[0]
            tgt={"callee":target.value} if target.kind=="ident" else expr(target)
            return {"call":tgt,"args":[expr(x) for x in e.children[1:]]}
        if k=="form": return {"form":e.value,"fields":{x.value:expr(x.children[0]) for x in e.children}}
        if k=="variant": return {"variant":e.value,"args":[expr(x) for x in e.children]}
        return {k:e.value,"children":[expr(x) for x in e.children]}
    def block(stmts):
        out=[]
        for s in stmts:
            if s.kind=="hold": out.append({"hold":var(s.name),"type":_type(s.type) if s.type else None,"value":expr(s.expr)})
            elif s.kind=="give": out.append({"give":expr(s.expr)})
            elif s.kind=="spawn":
                out.append({
                    "spawn":{
                        "realm":s.name,
                        "moves":[var(name) for name in s.moves],
                        "body":block(s.body),
                    }
                })
            elif s.kind in ("loop","iter"):
                d={"flow":expr(s.expr)}
                if s.name: d["binder"]=var(s.name)
                d["body"]=block(s.body); out.append(d)
            elif s.kind=="match": out.append({"match":expr(s.expr),"arms":[[str(p) if isinstance(p,str) else expr(p),block(v) if isinstance(v,list) else expr(v)] for p,v in s.arms]})
            elif s.kind=="proof": out.append({"proof":[expr(q.expr) for q in s.body]})
            elif s.kind=="assumed": out.append({"assumed":expr(s.expr)})
            elif s.expr: out.append({s.kind:expr(s.expr)})
        return out
    for p in act.params: var(p.name)
    return expr,block

def canonical_act(act:ActDecl,constants=None):
    expr,block=_normalizer(act,constants)
    return {"kind":"act","params":[_type(p.type) for p in act.params],"return_type":_type(act.return_type),
            "ask":[expr(x) for x in act.asks],"vow":[expr(x) for x in act.vows],"body":block(act.body),
            "touch":sorted(act.touch or []),"proof_bounds":{b.name:expr(b.expr) for b in act.proof_bounds},
            "budget_bounds":{b.name:expr(b.expr) for b in act.budget_bounds},"foreign":act.foreign}

def essence_hash(act:ActDecl,constants=None)->str:
    data=json.dumps(canonical_act(act,constants),ensure_ascii=False,sort_keys=True,separators=(",",":"))
    return hashlib.sha3_256(data.encode("utf-8")).hexdigest()


# A proof is reusable only within the exact program context that produced it.
# This intentionally over-invalidates: edits to any declaration, import, realm,
# or act invalidate all cached proofs for the program rather than risk stale reuse.
from dataclasses import fields, is_dataclass

def _stable_ast(value):
    if is_dataclass(value):
        return {
            field.name: _stable_ast(getattr(value, field.name))
            for field in fields(value)
            if field.name not in ("line", "column")
        }
    if isinstance(value, dict):
        return {str(k): _stable_ast(v) for k, v in sorted(value.items(), key=lambda item: str(item[0]))}
    if isinstance(value, (list, tuple)):
        return [_stable_ast(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise TypeError(f"unsupported AST value in context fingerprint: {type(value).__name__}")

def act_context_hash(program, act: ActDecl) -> str:
    """Fingerprint only the semantic context on which this act's proof depends."""
    constants={seal.name:seal for seal in program.seals}
    context={
        "dsa_semantics":DSA_SEMANTICS,
        "realm":program.realm,
        "brings":list(program.brings),
        "forms":_stable_ast(program.forms),
        "bonds":_stable_ast(program.bonds),
        "shapes":_stable_ast(program.shapes),
        "seals":_stable_ast(program.seals),
        "act":canonical_act(act,constants),
    }
    data=json.dumps(context,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    return hashlib.sha3_256(data.encode("utf-8")).hexdigest()
