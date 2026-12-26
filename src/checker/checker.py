from __future__ import annotations
from dataclasses import dataclass
from src.ast.nodes import *

class TypeCheckError(ValueError): pass

@dataclass
class CheckResult:
    errors: list[str]
    warnings: list[str]
    def ok(self): return not self.errors

PRIMITIVES={"Bool","Int","Int8","Int16","Int32","Int64","Text"}

def type_name(t): return str(t) if isinstance(t,TypeRef) else t

def compatible(a,b):
    if a==b: return True
    if a=="Never": return True
    return False

class Checker:
    def __init__(self,p:Program):
        self.p=p; self.errors=[]; self.warnings=[]; self.forms={}; self.bonds={}; self.shapes={}; self.acts={}; self.seals={}
    def error(self,msg): self.errors.append(msg)
    def check(self):
        for f in self.p.forms: self.forms[f.name]={x.name:str(x.type) for x in f.fields}
        for b in self.p.bonds:
            if b.name in self.bonds or b.name in self.forms: self.error(f"duplicate type declaration {b.name}")
            field_names=set()
            for field in b.fields:
                if field.name in field_names: self.error(f"bond {b.name}: duplicate field {field.name}")
                field_names.add(field.name)
            self.bonds[b.name]={x.name:str(x.type) for x in b.fields}
        for s in self.p.shapes: self.shapes[s.name]={n:{x.name:str(x.type) for x in fs} for n,fs in s.variants}
        for a in self.p.acts:
            if a.name in self.acts: self.error(f"duplicate act {a.name}")
            self.acts[a.name]=a
        for s in self.p.seals: self.seals[s.name]=str(s.type)
        for s in self.p.seals:
            inferred=self.infer(s.value,{})
            if inferred and not compatible(inferred,str(s.type)): self.error(f"seal {s.name}: expected {s.type}, got {inferred}")
        for a in self.p.acts: self.check_act(a)
        return CheckResult(self.errors,self.warnings)
    def check_act(self,a):
        env={x.name:str(x.type) for x in a.params}
        for n,t in self.seals.items(): env[n]=t
        for x in a.params:
            if x.name in env and sum(1 for p in a.params if p.name==x.name)>1: self.error(f"{a.name}: duplicate parameter {x.name}")
        pact_env=dict(env); pact_env["result"]=str(a.return_type)
        for q in a.asks+a.vows:
            t=self.infer(q,pact_env,allow_result=q in a.vows,allow_old=q in a.vows)
            if t and t!="Bool": self.error(f"{a.name}: pact expression must be Bool, got {t}")
        self.check_block(a.body,env,a.name)
        if not self.returns(a.body): self.error(f"{a.name}: act does not give a value on every path")
        if any(self.is_weak(v) for v in a.vows): self.warnings.append(f"WEAK_PACT: {a.name}")
        for b in a.proof_bounds+a.budget_bounds:
            t=self.infer(b.expr,env)
            if t and t not in ("Int","Int8","Int16","Int32","Int64"): self.error(f"{a.name}: bound {b.name} must be integer")
            lhs=env.get(b.name)
            if b.op != "=" and lhs and lhs not in ("Int","Int8","Int16","Int32","Int64"):
                self.error(f"{a.name}: bound {b.name} must be integer")
    def returns(self,body):
        for s in body:
            if s.kind=="give": return True
            if s.kind=="match" and s.arms:
                exhaustive=any(pattern=="_" for pattern,_ in s.arms)
                if exhaustive and all(isinstance(v,list) and self.returns(v) for _,v in s.arms): return True
        return False
    def check_block(self,body,env,act,mutable=None):
        local=dict(env)
        mutable=set() if mutable is None else set(mutable)
        for s in body:
            if s.kind=="hold":
                inferred=self.infer(s.expr,local)
                typ=str(s.type) if s.type else inferred
                if s.type and inferred and not compatible(inferred,typ): self.error(f"{act}: hold {s.name} expected {typ}, got {inferred}")
                if s.name in local: self.error(f"{act}: duplicate binding {s.name}")
                local[s.name]=typ or "Unknown"
                mutable.add(s.name)
            elif s.kind=="assign":
                if s.name not in local:
                    self.error(f"{act}: assignment to unknown variable {s.name}")
                    self.infer(s.expr,local)
                elif s.name not in mutable:
                    self.error(f"{act}: cannot assign to immutable binding {s.name}")
                    self.infer(s.expr,local)
                else:
                    inferred=self.infer(s.expr,local)
                    if inferred and not compatible(inferred,local[s.name]):
                        self.error(f"{act}: assignment {s.name} expected {local[s.name]}, got {inferred}")
            elif s.kind=="give":
                t=self.infer(s.expr,local)
                if t and not compatible(t,str(self.acts[act].return_type)): self.error(f"{act}: give expected {self.acts[act].return_type}, got {t}")
            elif s.kind=="loop":
                t=self.infer(s.expr,local)
                if t and t!="Bool": self.error(f"{act}: loop condition must be Bool")
                self.check_block(s.body,local,act,mutable)
            elif s.kind=="iter":
                t=self.infer(s.expr,local); item="Unknown"
                if t and t.startswith("List<"): item=t[5:-1]
                else: self.error(f"{act}: flow iteration requires List<T>, got {t}")
                nested=dict(local); nested[s.name]=item; self.check_block(s.body,nested,act,mutable)
            elif s.kind=="match":
                self.infer(s.expr,local)
                for _,v in s.arms:
                    if isinstance(v,list): self.check_block(v,local,act,mutable)
                    elif isinstance(v,Expr): self.infer(v,local)
            elif s.kind in ("expr","flow_expr") and s.expr: self.infer(s.expr,local)
            elif s.kind=="proof":
                for q in s.body:
                    t=self.infer(q.expr,local)
                    if t and t!="Bool": self.error(f"{act}: proof assertion must be Bool")
    def infer(self,e,env,allow_result=False,allow_old=False):
        if e is None: return None
        k=e.kind
        if k=="number": return "Int"
        if k=="text": return "Text"
        if k=="bool": return "Bool"
        if k=="ident":
            if e.value in env: return env[e.value]
            if e.value in self.acts: return "Act"
            if e.value in self.forms: return e.value
            self.error(f"unknown identifier {e.value}"); return "Unknown"
        if k=="result":
            if not allow_result: self.error("result is only valid in vow")
            return env.get("result","Unknown")
        if k=="old":
            if not allow_old: self.error("old(x) is only valid in vow")
            return env.get(e.value,"Unknown")
        if k=="unary":
            t=self.infer(e.children[0],env,allow_result,allow_old)
            if e.value=="!":
                if t and t!="Bool": self.error("! requires Bool")
                return "Bool"
            if t and t not in ("Int","Int8","Int16","Int32","Int64"): self.error("unary - requires integer")
            return t
        if k=="binary":
            a=self.infer(e.children[0],env,allow_result,allow_old); b=self.infer(e.children[1],env,allow_result,allow_old); op=e.value
            if op=="+" and a=="Text" and b=="Text": return "Text"
            left_lit=e.children[0].kind=="number"; right_lit=e.children[1].kind=="number"
            if op in ("+","-","*","/","%"):
                if left_lit and b in ("Int","Int8","Int16","Int32","Int64"): a=b
                if right_lit and a in ("Int","Int8","Int16","Int32","Int64"): b=a
            if op in ("&&","||","implies"):
                if a and a!="Bool" or b and b!="Bool": self.error(f"{op} requires Bool operands")
                return "Bool"
            if op in ("==","!=","<","<=",">",">="):
                if a=="Text" and b=="Text": return "Bool"
                if e.children[0].kind=="number" and b in ("Int","Int8","Int16","Int32","Int64"): a=b
                if e.children[1].kind=="number" and a in ("Int","Int8","Int16","Int32","Int64"): b=a
                if a and b and not compatible(a,b) and not compatible(b,a): self.error(f"comparison type mismatch: {a} and {b}")
                return "Bool"
            if a and b and a!=b: self.error(f"arithmetic type mismatch: {a} and {b}")
            if a and a not in ("Int","Int8","Int16","Int32","Int64"): self.error(f"{op} requires integer operands")
            return a
        if k=="ite":
            c=self.infer(e.children[0],env,allow_result,allow_old); a=self.infer(e.children[1],env,allow_result,allow_old); b=self.infer(e.children[2],env,allow_result,allow_old)
            if c and c!="Bool": self.error("flow condition must be Bool")
            if a and b and a!=b: self.error(f"flow branches differ: {a} and {b}")
            return a or b
        if k=="list":
            ts=[self.infer(x,env,allow_result,allow_old) for x in e.children]; t=next((x for x in ts if x),"Unknown")
            if any(x and x!=t for x in ts): self.error("list elements must have one type")
            return f"List<{t}>"
        if k=="member":
            base=self.infer(e.children[0],env,allow_result,allow_old)
            if e.value=="len" and base and (base.startswith("List<") or base=="Text"): return "Int"
            if base in self.forms and e.value in self.forms[base]: return self.forms[base][e.value]
            if base in self.bonds and e.value in self.bonds[base]: return self.bonds[base][e.value]
            self.error(f"unknown field {e.value} on {base}"); return "Unknown"
        if k=="call":
            target=e.children[0]
            if target.kind=="ident" and target.value in self.acts:
                act=self.acts[target.value]
                if len(e.children)-1!=len(act.params): self.error(f"{target.value}: expected {len(act.params)} arguments")
                for arg,param in zip(e.children[1:],act.params):
                    t=self.infer(arg,env,allow_result,allow_old)
                    if t and not compatible(t,str(param.type)): self.error(f"{target.value}: argument {param.name} expected {param.type}, got {t}")
                return str(act.return_type)
            base=self.infer(target,env,allow_result,allow_old)
            if base and base.startswith("List<"):
                for x in e.children[1:]:
                    it=self.infer(x,env)
                    if it and it not in ("Int","Int8","Int16","Int32","Int64"): self.error("list index must be integer")
                return base[5:-1]
            self.error("only acts and lists may be indexed/called"); return "Unknown"
        if k=="form":
            if e.value not in self.forms: self.error(f"unknown form {e.value}"); return "Unknown"
            fields=self.forms[e.value]
            for x in e.children:
                if x.value not in fields: self.error(f"unknown field {x.value} on {e.value}")
                else:
                    t=self.infer(x.children[0],env,allow_result,allow_old)
                    if t and not compatible(t,fields[x.value]): self.error(f"{e.value}.{x.value}: expected {fields[x.value]}, got {t}")
            return e.value
        return "Unknown"
    def is_weak(self,e):
        return (e.kind=="bool" and e.value is True) or (e.kind=="ident" and e.value=="true")

def check(program): return Checker(program).check()
