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
        for s in self.p.seals:
            if s.name in self.seals:
                self.error(f"duplicate seal declaration {s.name}")
            self.seals[s.name]=str(s.type)
        for s in self.p.seals:
            inferred=self.infer(s.value,{})
            if inferred and not compatible(inferred,str(s.type)): self.error(f"seal {s.name}: expected {s.type}, got {inferred}")
        for a in self.p.acts: self.check_act(a)
        return CheckResult(self.errors,self.warnings)
    def check_act(self,a):
        env={}
        parameter_names=set()
        for x in a.params:
            if x.name in parameter_names:
                self.error(f"{a.name}: duplicate parameter {x.name}")
            if x.name in self.seals:
                self.error(f"{a.name}: parameter {x.name} cannot shadow a seal")
            parameter_names.add(x.name)
            env[x.name]=str(x.type)
        # Do not overwrite a parameter binding after reporting a collision.
        for n,t in self.seals.items():
            if n not in env: env[n]=t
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
        self.check_bond_ownership(a)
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
    def check_bond_ownership(self, act):
        # A foreign act is an explicit ownership boundary: bond inputs leave Shera here.
        if act.foreign:
            return
        bond_types = set(self.bonds)
        local_types = {p.name: str(p.type) for p in act.params}
        live = {p.name for p in act.params if str(p.type) in bond_types}
        outcomes = self._bond_analyze_block(act.body, [live], local_types, act.name)
        for state in outcomes:
            if state:
                self.error(f"{act.name}: bond(s) not consumed on every exit path: {', '.join(sorted(state))}")

    def _bond_analyze_block(self, body, states, types, act, report=True):
        paths = [set(s) for s in states]
        bond_types = set(self.bonds)
        for stmt in body:
            next_paths = []
            for live in paths:
                terminated = False
                if stmt.kind == "hold":
                    typ = str(stmt.type) if stmt.type else self.infer(stmt.expr, types)
                    if typ in bond_types:
                        if stmt.expr and stmt.expr.kind == "call":
                            self._bond_consume_call(stmt.expr, live, types, act)
                            types[stmt.name] = typ
                            live.add(stmt.name)
                        else:
                            if stmt.expr and stmt.expr.kind == "ident" and stmt.expr.value in bond_types:
                                self.error(f"{act}: bond alias/copy is forbidden: {stmt.expr.value}")
                            else:
                                self.error(f"{act}: bond {stmt.name} must be initialized by an act returning {typ}")
                    else:
                        self._bond_check_reads(stmt.expr, live, types, act)
                        types[stmt.name] = typ or "Unknown"
                elif stmt.kind == "give":
                    ret = str(self.acts[act].return_type)
                    if ret in bond_types:
                        if stmt.expr and stmt.expr.kind == "ident" and types.get(stmt.expr.value) == ret:
                            name = stmt.expr.value
                            if name not in live: self.error(f"{act}: bond {name} returned after move")
                            else: live.remove(name)
                        elif stmt.expr and stmt.expr.kind == "call":
                            actual = self._bond_consume_call(stmt.expr, live, types, act)
                            if actual != ret: self.error(f"{act}: returned bond type {actual}, expected {ret}")
                        else: self.error(f"{act}: give requires moving an owned bond of type {ret}")
                    else:
                        self._bond_check_reads(stmt.expr, live, types, act)
                    if live: self.error(f"{act}: live bond(s) at exit: {', '.join(sorted(live))}")
                    terminated = True
                elif stmt.kind == "assign":
                    if types.get(stmt.name) in bond_types:
                        self.error(f"{act}: assignment to bond {stmt.name} is forbidden; use explicit act transfer")
                    else: self._bond_check_reads(stmt.expr, live, types, act)
                elif stmt.kind in ("loop", "iter"):
                    before = set(live)
                    nested = self._bond_analyze_block(stmt.body, [set(live)], dict(types), act, report=False)
                    if any(x != before for x in nested): self.error(f"{act}: bond ownership cannot change inside potentially-zero-iteration flow")
                    self._bond_check_reads(stmt.expr, live, types, act)
                elif stmt.kind == "match":
                    self._bond_check_reads(stmt.expr, live, types, act)
                    patterns = [pat for pat, _ in stmt.arms]
                    bool_cases = {pat.value for pat in patterns if isinstance(pat, Expr) and pat.kind == "bool"}
                    exhaustive = any(pat == "_" for pat in patterns) or bool_cases == {True, False}
                    for _, arm in stmt.arms:
                        if isinstance(arm, list): next_paths.extend(self._bond_analyze_block(arm, [set(live)], dict(types), act, report))
                        elif isinstance(arm, Expr): self._bond_check_reads(arm, live, types, act); next_paths.append(set(live))
                    if not exhaustive: next_paths.append(set(live))
                elif stmt.kind in ("expr", "flow_expr") and stmt.expr and stmt.expr.kind == "call":
                    returned = self._bond_consume_call(stmt.expr, live, types, act)
                    if returned in self.bonds:
                        self.error(f"{act}: returned bond from {stmt.expr.children[0].value} is discarded")
                else:
                    self._bond_check_reads(stmt.expr, live, types, act)
                if stmt.kind != "match" and not terminated: next_paths.append(live)
            paths = next_paths
        return paths

    def _bond_consume_call(self, expr, live, types, act):
        if not expr.children or expr.children[0].kind != "ident" or expr.children[0].value not in self.acts:
            self._bond_check_reads(expr, live, types, act); return "Unknown"
        callee = self.acts[expr.children[0].value]
        args = expr.children[1:]
        for arg, param in zip(args, callee.params):
            if str(param.type) in self.bonds:
                if arg.kind != "ident" or types.get(arg.value) not in self.bonds:
                    self.error(f"{act}: bond argument {param.name} must be a direct owned binding")
                elif arg.value not in live:
                    self.error(f"{act}: bond {arg.value} transferred more than once or after move")
                else: live.remove(arg.value)
            else: self._bond_check_reads(arg, live, types, act)
        return str(callee.return_type)

    def _bond_check_reads(self, expr, live, types, act):
        if expr is None: return
        if expr.kind == "ident" and types.get(expr.value) in self.bonds:
            if expr.value not in live: self.error(f"{act}: bond {expr.value} used after move")
            return
        for child in expr.children: self._bond_check_reads(child, live, types, act)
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
