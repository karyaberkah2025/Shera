from __future__ import annotations
import time
from src.ast.nodes import *

class RuntimeGuardError(RuntimeError): pass
class ReturnSignal(Exception):
    def __init__(self,value): self.value=value

class Interpreter:
    def __init__(self,program:Program,max_steps=100000):
        self.program=program; self.max_steps=max_steps; self.steps=0
        self.acts={a.name:a for a in program.acts}; self.seals={s.name:self.eval_expr(s.value,{}) for s in program.seals}
        self.forms={f.name:[x.name for x in f.fields] for f in program.forms}
    def tick(self):
        self.steps+=1
        if self.steps>self.max_steps: raise RuntimeGuardError("runtime guard: step limit exceeded")
    @staticmethod
    def wrap(value,typ):
        if typ and typ.startswith("Int") and typ!="Int":
            bits=int(typ[3:]); modulus=1<<bits; value%=modulus
            if value >= 1<<(bits-1): value-=modulus
        return value
    def call(self,name,args):
        if name not in self.acts: raise RuntimeGuardError(f"unknown act {name}")
        act=self.acts[name]
        if len(args)!=len(act.params): raise RuntimeGuardError(f"{name}: wrong argument count")
        env=dict(self.seals)
        for p,v in zip(act.params,args):
            env[p.name]=self.wrap(v,str(p.type)); env["old_"+p.name]=env[p.name]
        start=time.monotonic()
        for ask in act.asks:
            if not self.eval_expr(ask,env): raise RuntimeGuardError(f"ask guard failed in {name}: {ask.kind}")
        try:
            self.exec_block(act.body,env)
        except ReturnSignal as ret:
            value=self.wrap(ret.value,str(act.return_type))
        else: raise RuntimeGuardError(f"{name}: missing return")
        postenv=dict(env); postenv["result"]=value
        for vow in act.vows:
            if not self.eval_expr(vow,postenv): raise RuntimeGuardError(f"vow guard failed in {name}")
        for b in act.budget_bounds:
            if b.name in ("millis","ms"):
                limit=self.eval_expr(b.expr,env)
                elapsed=(time.monotonic()-start)*1000
                if elapsed>limit: raise RuntimeGuardError(f"RUNTIME-MONITORED budget {b.name} exceeded")
        return value
    def eval_expr(self,e,env):
        self.tick()
        k=e.kind
        if k in ("number","text","bool"): return e.value
        if k=="ident":
            if e.value not in env: raise RuntimeGuardError(f"unbound name {e.value}")
            return env[e.value]
        if k=="result": return env["result"]
        if k=="old": return env.get("old_"+e.value,env[e.value])
        if k=="unary":
            v=self.eval_expr(e.children[0],env)
            return not v if e.value=="!" else -v
        if k=="binary":
            op=e.value; a=self.eval_expr(e.children[0],env)
            if op=="&&" and not a: return False
            if op=="||" and a: return True
            b=self.eval_expr(e.children[1],env)
            if op=="+": return a+b
            if op=="-": return a-b
            if op=="*": return a*b
            if op=="/":
                if b==0: raise RuntimeGuardError("division by zero")
                q=abs(a)//abs(b); return -q if (a<0) != (b<0) else q
            if op=="%":
                if b==0: raise RuntimeGuardError("modulo by zero")
                q=abs(a)//abs(b); q=-q if (a<0)!=(b<0) else q; return a-q*b
            if op=="==": return a==b
            if op=="!=": return a!=b
            if op=="<": return a<b
            if op=="<=": return a<=b
            if op==">": return a>b
            if op==">=": return a>=b
            if op=="&&": return bool(a and b)
            if op=="||": return bool(a or b)
            if op=="implies": return (not a) or bool(b)
        if k=="ite": return self.eval_expr(e.children[1] if self.eval_expr(e.children[0],env) else e.children[2],env)
        if k=="list": return [self.eval_expr(x,env) for x in e.children]
        if k=="member":
            obj=self.eval_expr(e.children[0],env)
            if e.value=="len": return len(obj)
            if isinstance(obj,dict): return obj[e.value]
            raise RuntimeGuardError(f"member {e.value} not available")
        if k=="call":
            target=e.children[0]; args=[self.eval_expr(x,env) for x in e.children[1:]]
            if target.kind=="ident" and target.value in self.acts:
                return self.call(target.value,args)
            value=self.eval_expr(target,env)
            if len(args)==1 and isinstance(value,list):
                idx=args[0]
                if idx<0 or idx>=len(value): raise RuntimeGuardError("list index out of bounds")
                return value[idx]
        if k=="form": return {x.value:self.eval_expr(x.children[0],env) for x in e.children}
        if k=="variant": return {"tag":e.value,"values":[self.eval_expr(x,env) for x in e.children]}
        raise RuntimeGuardError(f"unsupported expression {k}")
    def exec_block(self,body,env):
        for s in body:
            self.tick()
            if s.kind=="hold":
                if s.name in env: raise RuntimeGuardError(f"duplicate binding {s.name}")
                env[s.name]=self.wrap(self.eval_expr(s.expr,env),str(s.type) if s.type else None)
            elif s.kind=="give": raise ReturnSignal(self.eval_expr(s.expr,env))
            elif s.kind=="proof":
                for q in s.body:
                    if not self.eval_expr(q.expr,env): raise RuntimeGuardError("proof assertion failed")
            elif s.kind=="assumed": continue
            elif s.kind=="loop":
                while self.eval_expr(s.expr,env): self.exec_block(s.body,dict(env))
            elif s.kind=="iter":
                for item in self.eval_expr(s.expr,env):
                    nested=dict(env); nested[s.name]=item; self.exec_block(s.body,nested)
            elif s.kind=="match":
                val=self.eval_expr(s.expr,env)
                for pat,arm in s.arms:
                    if self.match_pattern(pat,val,env):
                        if isinstance(arm,list): self.exec_block(arm,dict(env))
                        else: return self.eval_expr(arm,env)
                        break
            elif s.kind in ("expr","flow_expr"): self.eval_expr(s.expr,env)
    def match_pattern(self,p,val,env):
        if p=="_": return True
        if isinstance(p,Expr):
            if p.kind=="binding": env[p.value]=val; return True
            if p.kind=="variant": return isinstance(val,dict) and val.get("tag")==p.value
            return self.eval_expr(p,env)==val
        return False

def run_program(program,act_name=None,args=None):
    interpreter=Interpreter(program)
    candidates=[a for a in program.acts if len(a.params)==0]
    name=act_name or ("main" if "main" in interpreter.acts else candidates[0].name if candidates else None)
    if name is None: raise RuntimeGuardError("no zero-argument entry act; specify --act and --args")
    return interpreter.call(name,args or [])
