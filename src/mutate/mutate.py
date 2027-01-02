from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
from src.ast.nodes import *
from src.cache.essence import essence_hash
from src.dsa.solver import verify_act

MUTATION_ENGINE_VERSION = "shera-contract-mutation-v1"

OP_PAIRS={"+":"-","-":"+",">":">=",">=":">","<":"<=","<=":"<","==":"!=","!=":"=="}
@dataclass
class Mutant:
    act:str
    essence:str
    location:str
    mutation:str
    status:str
    counter_example:dict
    suggestion:str

def collect_expr_roots(body, stmt_path=(), prefix="body"):
    out=[]
    for i,s in enumerate(body):
        path=stmt_path+((i,"body"),)
        loc=f"{prefix}[{i}]"
        if s.expr is not None: out.append((stmt_path+((i,"expr"),),s.expr,loc+".expr"))
        if s.body: out.extend(collect_expr_roots(s.body,path,loc+".body"))
        for ai,(_,arm) in enumerate(s.arms):
            if isinstance(arm,Expr): out.append((stmt_path+((i,"arm",ai),),arm,f"{loc}.arms[{ai}]"))
            elif isinstance(arm,list): out.extend(collect_expr_roots(arm,stmt_path+((i,"armbody",ai),),f"{loc}.arms[{ai}].body"))
    return out

def resolve_slot(act,stmt_path):
    body=act.body
    for part in stmt_path[:-1]:
        i,kind,*rest=part
        if kind=="body": body=body[i].body
        elif kind=="armbody": body=body[i].arms[rest[0]][1]
    i,kind,*rest=stmt_path[-1]
    stmt=body[i]
    if kind=="expr": return stmt,"expr",None
    if kind=="arm": return stmt,"arm",rest[0]
    raise ValueError("invalid mutation slot")

def generate_mutants(act,seals=None):
    variants=[]
    for stmt_path,root,loc in collect_expr_roots(act.body):
        for node_path,node in walk_paths(root):
            desc=None
            if node.kind=="binary" and node.value in OP_PAIRS: desc=OP_PAIRS[node.value]
            if node.kind=="call" and node.children and node.children[0].kind=="ident" and node.children[0].value in {"byte_at","slice","text_from_byte"}:
                variants.append((stmt_path,node_path+(0,),"builtin","unknown_builtin",loc,f"{node.children[0].value}->unknown_builtin"))
            if node.kind=="number":
                for new in (node.value+1,node.value-1): variants.append((stmt_path,node_path,"constant",new,loc,f"{node.value}->{new}"))
            elif desc is not None: variants.append((stmt_path,node_path,"operator",desc,loc,f"{node.value}->{desc}"))
            elif node.kind=="ite": variants.append((stmt_path,node_path,"swap",None,loc,"swap then/else"))
            elif node.kind=="ident" and seals and node.value in seals:
                value=seals[node.value]
                if isinstance(value,Expr) and value.kind=="number": value=value.value
                if isinstance(value,int):
                    variants.append((stmt_path,node_path,"seal",value+1,loc,f"{node.value}->{value+1}"))
                    variants.append((stmt_path,node_path,"seal",value-1,loc,f"{node.value}->{value-1}"))
    sealmap=seals or {}
    seen={essence_hash(act,sealmap)}; out=[]
    for stmt_path,node_path,kind,value,loc,desc in variants:
        m=deepcopy(act); stmt,slot,arm_i=resolve_slot(m,stmt_path)
        root2=stmt.expr if slot=="expr" else stmt.arms[arm_i][1]
        target=root2
        for ix in node_path: target=target.children[ix]
        if kind=="operator": target.value=value
        elif kind=="constant": target.value=value
        elif kind=="seal": target.kind="number"; target.value=value; target.children=[]
        elif kind=="builtin": target.value=value
        else: target.children[1],target.children[2]=target.children[2],target.children[1]
        h=essence_hash(m,sealmap)
        if h in seen: continue
        seen.add(h); out.append((m,loc,desc))
    return out

def mutation_corpus_records(program, act):
    """Return deterministic identities for the mutants generated for an act."""
    seals = {item.name: item.value for item in program.seals}
    return [
        {
            "essence": essence_hash(mutant, seals),
            "location": location,
            "mutation": description,
        }
        for mutant, location, description in generate_mutants(act, seals)
    ]


def walk_paths(root,path=()):
    yield path,root
    for i,c in enumerate(root.children): yield from walk_paths(c,path+(i,))

def _return_expr(act):
    for s in act.body:
        if s.kind=="give": return s.expr
    return None

def mutation_report(program,act,tier=2):
    result=[]; original_return=_return_expr(act)
    seals={x.name:x.value for x in program.seals}
    for mutant,loc,desc in generate_mutants(act,seals):
        h=essence_hash(mutant,seals)
        report=verify_act(program,mutant,tier,h); status=report.verdict
        if status=="BREACH": status="KILLED"
        elif status=="PROVEN" and original_return is not None:
            equiv=deepcopy(act); eq=Expr("binary","==",[Expr("result"),_return_expr(mutant)])
            equiv.vows=[eq]; er=verify_act(program,equiv,tier)
            status="SURVIVED_EQUIVALENT" if er.verdict=="PROVEN" else "SURVIVED_SPEC_GAP"
        else: status="UNKNOWN"
        suggestion=f"Pertimbangkan vow pengikat keluaran: result == {_expr_text(original_return)}" if status=="SURVIVED_SPEC_GAP" else ""
        result.append(Mutant(act.name,h,loc,desc,status,report.counter_example or {},suggestion))
    killed=sum(x.status=="KILLED" for x in result); gap=sum(x.status=="SURVIVED_SPEC_GAP" for x in result)
    score=killed/(killed+gap) if killed+gap else None
    return {"act":act.name,"mutants":[x.__dict__ for x in result],"killed":killed,"survived_spec_gap":gap,
            "survived_equivalent":sum(x.status=="SURVIVED_EQUIVALENT" for x in result),"unknown":sum(x.status=="UNKNOWN" for x in result),"score":score}

def _expr_text(e):
    if e is None: return "result"
    if e.kind in ("number","text","bool","ident"): return str(e.value)
    if e.kind=="binary": return f"({_expr_text(e.children[0])} {e.value} {_expr_text(e.children[1])})"
    if e.kind=="ite": return f"flow {_expr_text(e.children[0])} then {_expr_text(e.children[1])} else {_expr_text(e.children[2])}"
    return e.kind
