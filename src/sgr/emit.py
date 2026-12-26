from __future__ import annotations
from src.ast.nodes import *
from src.cache.essence import essence_hash

def expr_json(e):
    if e.kind in ("number","text","bool","ident","result","old"): return e.value if e.value is not None else "result"
    if e.kind=="binary": return {e.value:[expr_json(x) for x in e.children]}
    if e.kind=="unary": return {e.value:expr_json(e.children[0])}
    if e.kind=="ite": return {"ite":{"cond":expr_json(e.children[0]),"then":expr_json(e.children[1]),"else":expr_json(e.children[2])}}
    if e.kind=="list": return [expr_json(x) for x in e.children]
    if e.kind=="member": return {"member":e.value,"base":expr_json(e.children[0])}
    if e.kind=="call": return {"call":expr_json(e.children[0]),"args":[expr_json(x) for x in e.children[1:]]}
    return {e.kind:e.value}

def pattern_json(pattern):
    if isinstance(pattern,str): return pattern
    if pattern.kind=="binding": return {"bind":pattern.value}
    if pattern.kind=="variant": return {"variant":pattern.value,"args":[pattern_json(x) for x in pattern.children]}
    return expr_json(pattern)

def stmt_json(s):
    if s.kind=="hold": return {"op":"hold","name":s.name,"type":str(s.type) if s.type else None,"expr":expr_json(s.expr)}
    if s.kind=="give": return {"op":"give","expr":expr_json(s.expr)}
    if s.kind in ("loop","iter"): return {"op":s.kind,"expr":expr_json(s.expr),"binder":s.name,"body":[stmt_json(x) for x in s.body]}
    if s.kind=="match": return {"op":"match","expr":expr_json(s.expr),"arms":[[pattern_json(p),v if isinstance(v,str) else [stmt_json(x) for x in v] if isinstance(v,list) else expr_json(v)] for p,v in s.arms]}
    if s.kind=="proof": return {"op":"proof","assertions":[expr_json(q.expr) for q in s.body]}
    if s.kind=="assumed": return {"op":"assumed","statement":expr_json(s.expr)}
    if s.kind in ("expr","flow_expr"): return {"op":s.kind,"expr":expr_json(s.expr)}
    return {"op":s.kind}

def act_sgr(program,act,tier=1,trust=None,report=None):
    return {"sgr_version":"0.1","kind":"act","realm":program.realm,"name":act.name,
            "params":[{"name":p.name,"type":str(p.type)} for p in act.params],
            "pact":{"ask":[expr_json(x) for x in act.asks],"vow":[expr_json(x) for x in act.vows]},
            "touch":act.touch or [],
            "bounds":{"proof":{b.name:expr_json(b.expr) for b in act.proof_bounds},"budget":{b.name:expr_json(b.expr) for b in act.budget_bounds}},
            "body":[stmt_json(x) for x in act.body],"essence":essence_hash(act,{s.name:s for s in program.seals}),
            "tier_verified":tier if report and report.get("verdict")=="PROVEN" else None,
            "verification":{"requested_tier":tier,"verdict":report.get("verdict") if report else "NOT_RUN"},
            "trust":trust or {"assumed":[],"foreign":[act.foreign] if act.foreign else []}}
