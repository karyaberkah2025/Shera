from __future__ import annotations
import ctypes, ctypes.util, json, re, time
from dataclasses import dataclass
from functools import lru_cache
from src.ast.nodes import *

@dataclass
class VerificationReport:
    verdict: str
    act: str
    realm: str
    tier: int
    obligation: str | None = None
    counter_example: dict | None = None
    explanation: str | None = None
    suggestion: str | None = None
    essence: str | None = None
    solver: str | None = None
    elapsed_ms: int = 0
    timeout_ms: int | None = None
    def to_dict(self):
        return {"verdict":self.verdict,"act":self.act,"realm":self.realm,"tier":self.tier,
                "obligation":self.obligation,"counter_example":self.counter_example,
                "explanation":self.explanation,"suggestion":self.suggestion,
                "essence":self.essence,"solver":self.solver,"elapsed_ms":self.elapsed_ms,"timeout_ms":self.timeout_ms}

class SolverUnavailable(RuntimeError): pass
class UnsupportedFragment(RuntimeError): pass

@lru_cache(maxsize=1)
def solver_version():
    try:
        return Z3Ctypes().version().decode("utf-8", "replace")
    except Exception:
        return "unavailable"

class Z3Ctypes:
    """Small, deterministic binding to the system Z3 C API; used when z3py is absent."""
    def __init__(self):
        lib=ctypes.util.find_library("z3")
        if not lib: raise SolverUnavailable("Z3 library is unavailable")
        self.z=ctypes.CDLL(lib); P=ctypes.c_void_p; I=ctypes.c_int; U=ctypes.c_uint
        self.P=P
        def bind(name,args,ret=P):
            fn=getattr(self.z,name); fn.argtypes=args; fn.restype=ret; return fn
        self.cfg=self.z.Z3_mk_config; self.cfg.argtypes=[]; self.cfg.restype=P
        self.ctxf=bind("Z3_mk_context",[P]); self.del_cfg=bind("Z3_del_config",[P],None)
        self.mk_solver=bind("Z3_mk_solver",[P]); self.solver_inc=bind("Z3_solver_inc_ref",[P,P],None)
        self.solver_dec=bind("Z3_solver_dec_ref",[P,P],None)
        self.mk_int_sort=bind("Z3_mk_int_sort",[P]); self.mk_bool_sort=bind("Z3_mk_bool_sort",[P])
        self.mk_bv_sort=bind("Z3_mk_bv_sort",[P,U])
        self.mk_symbol=bind("Z3_mk_string_symbol",[P,ctypes.c_char_p])
        self.mk_const=bind("Z3_mk_const",[P,P,P])
        self.mk_numeral=bind("Z3_mk_numeral",[P,ctypes.c_char_p,P])
        self.mk_true=bind("Z3_mk_true",[P]); self.mk_false=bind("Z3_mk_false",[P])
        self.mk_not=bind("Z3_mk_not",[P,P]); self.mk_eq=bind("Z3_mk_eq",[P,P,P])
        self.mk_ite=bind("Z3_mk_ite",[P,P,P,P]); self.mk_implies=bind("Z3_mk_implies",[P,P,P])
        self.mk_add=bind("Z3_mk_add",[P,U,ctypes.POINTER(P)])
        self.mk_sub=bind("Z3_mk_sub",[P,U,ctypes.POINTER(P)])
        self.mk_mul=bind("Z3_mk_mul",[P,U,ctypes.POINTER(P)])
        self.mk_and=bind("Z3_mk_and",[P,U,ctypes.POINTER(P)])
        self.mk_or=bind("Z3_mk_or",[P,U,ctypes.POINTER(P)])
        for n in ("lt","le","gt","ge","div","mod","unary_minus"):
            arity=1 if n=="unary_minus" else 2
            self.__dict__["mk_"+n]=bind("Z3_mk_"+n,[P]+[P]*arity)
        self.mk_bvneg=bind("Z3_mk_bvneg",[P,P])
        for n in ("bvadd","bvsub","bvmul","bvsdiv","bvsrem","bvslt","bvsle","bvsgt","bvsge"):
            self.__dict__["mk_"+n]=bind("Z3_mk_"+n,[P,P,P])
        self.solver_assert=bind("Z3_solver_assert",[P,P,P],None)
        self.solver_check=bind("Z3_solver_check",[P,P],I)
        self.solver_model=bind("Z3_solver_get_model",[P,P])
        self.model_str=bind("Z3_model_to_string",[P,P],ctypes.c_char_p)
        self.version=bind("Z3_get_full_version",[],ctypes.c_char_p)
        self.mk_params=bind("Z3_mk_params",[P])
        self.params_inc_ref=bind("Z3_params_inc_ref",[P,P],None)
        self.params_dec_ref=bind("Z3_params_dec_ref",[P,P],None)
        self.params_set_uint=bind("Z3_params_set_uint",[P,P,P,U],None)
        self.solver_set_params=bind("Z3_solver_set_params",[P,P,P],None)
        self.del_ctx=bind("Z3_del_context",[P],None)

    def set_timeout(self, ctx, solver, timeout_ms):
        params=self.mk_params(ctx)
        self.params_inc_ref(ctx,params)
        try:
            key=self.mk_symbol(ctx,b"timeout")
            self.params_set_uint(ctx,params,key,timeout_ms)
            self.solver_set_params(ctx,solver,params)
        finally:
            self.params_dec_ref(ctx,params)

    def check(self, ctx, s, assumptions, negated_goal, variables):
        try:
            for x in assumptions+[negated_goal]: self.solver_assert(ctx,s,x)
            verdict=self.solver_check(ctx,s)
            if verdict==-1: return "PROVEN", {}, self.version().decode()
            if verdict==0: return "UNKNOWN", {}, self.version().decode()
            m=self.solver_model(ctx,s); raw=self.model_str(ctx,m).decode("utf-8","replace") if m else ""
            values={}
            for name, sort_kind, width in variables:
                # model output is used only for an explanatory counterexample.
                pat=r"^\s*"+re.escape(name)+r"\s*->\s*(.+?)\s*$"
                mt=re.search(pat,raw,re.MULTILINE)
                if mt:
                    val=mt.group(1).strip()
                    try:
                        if sort_kind=="Bool": values[name]=val=="true"
                        else:
                            neg=val.startswith("(- ") and val.endswith(")")
                            token=val[3:-1].strip() if neg else val
                            n=int(token) if not token.startswith("#x") and not token.startswith("#b") else int(token[2:],16 if token.startswith("#x") else 2)
                            if neg: n=-n
                            if width and n >= (1<<(width-1)): n -= 1<<width
                            values[name]=n
                    except Exception: values[name]=val
            return "BREACH", values, self.version().decode()
        finally:
            pass

class SMTEncoder:
    def __init__(self,act:ActDecl,constants=None,timeout_ms=5000):
        self.act=act; self.constants=constants or {}; self.timeout_ms=timeout_ms; self.backend=Z3Ctypes(); self.ctx=None; self.vars={}; self.sorts={}; self.widths={}
        self._init()
    def _init(self):
        P=self.backend.P; cfg=self.backend.cfg(); ctx=self.backend.ctxf(cfg); self.backend.del_cfg(cfg); self.ctx=ctx
        self.int_sort=self.backend.mk_int_sort(ctx); self.bool_sort=self.backend.mk_bool_sort(ctx)
    def sort_for(self,t):
        if t=="Bool": return self.bool_sort,"Bool",None
        m=re.fullmatch(r"Int(8|16|32|64)",t or "")
        if m: n=int(m.group(1)); return self.backend.mk_bv_sort(self.ctx,n),"BV",n
        if t=="Int": return self.int_sort,"Int",None
        raise UnsupportedFragment(f"unsupported SMT type {t}")
    def var(self,name,t):
        if name in self.vars: return self.vars[name]
        sort,kind,width=self.sort_for(t); sym=self.backend.mk_symbol(self.ctx,name.encode()); x=self.backend.mk_const(self.ctx,sym,sort)
        self.vars[name]=x; self.sorts[name]=kind; self.widths[name]=width
        return x
    def num(self,n,t):
        sort,kind,width=self.sort_for(t)
        return self.backend.mk_numeral(self.ctx,str(n).encode(),sort)
    def args(self,fn,vals):
        arr=(self.backend.P*len(vals))(*vals); return fn(self.ctx,len(vals),arr)
    def unary_minus(self,x,t):
        if t.startswith("Int") and t!="Int": return None
        return self.backend.mk_unary_minus(self.ctx,x)
    def trunc_div(self,a,b,t):
        if t!="Int": return self.backend.mk_bvsdiv(self.ctx,a,b)
        z=self.num(0,t); neg_a=self.backend.mk_lt(self.ctx,a,z); neg_b=self.backend.mk_lt(self.ctx,b,z)
        abs_a=self.backend.mk_ite(self.ctx,neg_a,self.backend.mk_unary_minus(self.ctx,a),a)
        abs_b=self.backend.mk_ite(self.ctx,neg_b,self.backend.mk_unary_minus(self.ctx,b),b)
        q=self.backend.mk_div(self.ctx,abs_a,abs_b)
        same=self.backend.mk_eq(self.ctx,neg_a,neg_b)
        return self.backend.mk_ite(self.ctx,same,q,self.backend.mk_unary_minus(self.ctx,q))
    def expr_type(self,e,env,fallback="Int"):
        if e.kind=="number": return fallback if fallback not in ("Bool","Text") else "Int"
        if e.kind=="bool": return "Bool"
        if e.kind=="text": return "Text"
        if e.kind in ("ident","old"): return env.get(e.value,fallback)
        if e.kind=="result": return env.get("result",fallback)
        if e.kind=="unary": return "Bool" if e.value=="!" else self.expr_type(e.children[0],env,fallback)
        if e.kind=="ite": return self.expr_type(e.children[1],env,fallback)
        if e.kind=="binary":
            if e.value in ("&&","||","implies","==","!=","<","<=",">",">="): return "Bool"
            return self.expr_type(e.children[0],env,fallback)
        return fallback
    def translate(self,e,env,t_hint="Int"):
        k=e.kind; b=self.backend; c=self.ctx
        if k=="number": return self.num(e.value,t_hint)
        if k=="bool": return b.mk_true(c) if e.value else b.mk_false(c)
        if k=="ident" and e.value in self.constants and e.value not in env:
            return self.translate(self.constants[e.value],env,t_hint)
        if k in ("ident","old"):
            return self.var(e.value,env.get(e.value,t_hint))
        if k=="result": return self.var("result",str(self.act.return_type))
        if k=="unary":
            operand_type=self.expr_type(e.children[0],env,t_hint)
            x=self.translate(e.children[0],env,operand_type)
            if e.value=="!": return b.mk_not(c,x)
            if operand_type.startswith("Int") and operand_type!="Int":
                return b.mk_bvneg(c,x)
            return b.mk_unary_minus(c,x)
        if k=="ite":
            cond=self.translate(e.children[0],env,"Bool"); a=self.translate(e.children[1],env,t_hint); d=self.translate(e.children[2],env,t_hint)
            return b.mk_ite(c,cond,a,d)
        if k=="binary":
            op=e.value; lhs,rhs=e.children
            lt=self.expr_type(lhs,env,t_hint)
            rt=self.expr_type(rhs,env,lt)
            typ=lt if lt not in ("Unknown","Bool") or op in ("&&","||","implies") else rt
            a=self.translate(lhs,env,typ); d=self.translate(rhs,env,typ)
            is_bv=typ.startswith("Int") and typ!="Int"
            if op=="+": return b.mk_bvadd(c,a,d) if is_bv else self.args(b.mk_add,[a,d])
            if op=="-": return b.mk_bvsub(c,a,d) if is_bv else self.args(b.mk_sub,[a,d])
            if op=="*": return b.mk_bvmul(c,a,d) if is_bv else self.args(b.mk_mul,[a,d])
            if op=="/": return self.trunc_div(a,d,typ)
            if op=="%":
                if is_bv: return b.mk_bvsrem(c,a,d)
                q=self.trunc_div(a,d,typ); prod=self.args(b.mk_mul,[q,d]); return self.args(b.mk_sub,[a,prod])
            if op in ("&&","||","implies"):
                return self.args(b.mk_and if op=="&&" else b.mk_or,[a,d]) if op!="implies" else b.mk_implies(c,a,d)
            if op=="==": return b.mk_eq(c,a,d)
            if op=="!=": return b.mk_not(c,b.mk_eq(c,a,d))
            if is_bv: return {"<":b.mk_bvslt,"<=":b.mk_bvsle,">":b.mk_bvsgt,">=":b.mk_bvsge}[op](c,a,d)
            return {"<":b.mk_lt,"<=":b.mk_le,">":b.mk_gt,">=":b.mk_ge}[op](c,a,d)
        raise UnsupportedFragment(f"expression {k} is outside the v0.1 SMT fragment")
    @staticmethod
    def _walk_expr(expr):
        if expr is None:
            return
        yield expr
        for child in getattr(expr, "children", ()):
            yield from SMTEncoder._walk_expr(child)

    @staticmethod
    def _contains_division(expr):
        return any(node.kind == "binary" and node.value in ("/", "%")
                   for node in SMTEncoder._walk_expr(expr))

    def verify(self,realm,tier,essence=None):
        env={p.name:str(p.type) for p in self.act.params}
        # Inputs are unconstrained symbolic values; ask clauses are assumptions.
        assumptions=[]
        for p in self.act.params: self.var(p.name,str(p.type))
        for e in self.act.asks: assumptions.append(self.translate(e,env,"Bool"))
        body=self.find_return(self.act.body)
        if body is None: raise UnsupportedFragment("non-expression return path is not supported by this DSA fragment")
        rt=str(self.act.return_type); env["result"]=rt; result=self.var("result",rt); body_value=self.translate(body,env,rt)

        # SMT division is total, while Shera division requires a nonzero divisor.
        # Prove this precondition from asks that do not themselves use division;
        # otherwise an SMT div-by-zero interpretation could circularly justify it.
        safety_asks=[self.translate(e,env,"Bool") for e in self.act.asks if not self._contains_division(e)]
        division_sites=[]
        for root in [*self.act.asks, *self.act.vows, body]:
            for node in self._walk_expr(root):
                if node.kind == "binary" and node.value in ("/", "%"):
                    division_sites.append(node.children[1])
        for denominator in division_sites:
            dt=self.expr_type(denominator,env,"Int")
            if dt not in ("Int","Int8","Int16","Int32","Int64"):
                raise UnsupportedFragment("divisor type is outside the v0.1 SMT integer fragment")
            divisor=self.translate(denominator,env,dt)
            zero=self.num(0,dt)
            is_zero=self.backend.mk_eq(self.ctx,divisor,zero)
            typed=[(p.name,"BV" if str(p.type).startswith("Int") and str(p.type)!="Int" else str(p.type),int(str(p.type)[3:]) if str(p.type).startswith("Int") and str(p.type)!="Int" else None) for p in self.act.params]
            solver=self.backend.mk_solver(self.ctx); self.backend.solver_inc(self.ctx,solver)
            try:
                self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
                safe,cx,version=self.backend.check(self.ctx,solver,safety_asks,is_zero,typed)
            finally:
                self.backend.solver_dec(self.ctx,solver)
            if safe == "BREACH":
                return VerificationReport("BREACH",self.act.name,realm,tier,"division/modulo divisor != 0",cx,
                    "ask tidak menjamin pembagi/modulus bukan nol", "tambahkan ask yang membuktikan pembagi != 0",essence,version)
            if safe == "UNKNOWN":
                return VerificationReport("UNKNOWN",self.act.name,realm,tier,"division/modulo divisor != 0",None,
                    "solver tidak dapat membuktikan pembagi bukan nol",None,essence,version)

        assumptions.append(self.backend.mk_eq(self.ctx,result,body_value))
        if not self.act.vows: return VerificationReport("UNKNOWN",self.act.name,realm,tier,explanation="act has no vow",essence=essence,solver=self.backend.version().decode())
        for vow in self.act.vows:
            goal=self.translate(vow,env,"Bool"); not_goal=self.backend.mk_not(self.ctx,goal)
            typed=[(p.name,"BV" if str(p.type).startswith("Int") and str(p.type)!="Int" else str(p.type),int(str(p.type)[3:]) if str(p.type).startswith("Int") and str(p.type)!="Int" else None) for p in self.act.params]
            typed.append(("result","BV" if rt.startswith("Int") and rt!="Int" else rt,int(rt[3:]) if rt.startswith("Int") and rt!="Int" else None))
            solver=self.backend.mk_solver(self.ctx); self.backend.solver_inc(self.ctx,solver)
            try:
                self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
                verdict,cx,version=self.backend.check(self.ctx,solver,assumptions,not_goal,typed)
            finally: self.backend.solver_dec(self.ctx,solver)
            if verdict=="BREACH":
                return VerificationReport("BREACH",self.act.name,realm,tier,str_expr(vow),cx,
                    f"counter-example melanggar vow {str_expr(vow)}", "periksa ask/vow dan jalur hasil",essence,version)
            if verdict=="UNKNOWN":
                return VerificationReport("UNKNOWN",self.act.name,realm,tier,str_expr(vow),None,"solver tidak memutuskan kewajiban",None,essence,version)
        return VerificationReport("PROVEN",self.act.name,realm,tier,explanation="semua vow terbukti terhadap ask dan tubuh act",essence=essence,solver=self.backend.version().decode())
    @staticmethod
    def find_return(body):
        # This DSA fragment models only a single direct return expression.
        # Never skip preceding holds/flows: ignoring executed statements could
        # incorrectly certify a body whose semantics the encoder did not model.
        if len(body) == 1 and body[0].kind == "give":
            return body[0].expr
        return None
    def close(self):
        if self.ctx:
            try: self.backend.del_ctx(self.ctx)
            except Exception: pass
            self.ctx=None

def str_expr(e):
    if e.kind in ("number","text","bool","ident","result","old"): return str(e.value) if e.value is not None else "result"
    if e.kind=="binary": return f"({str_expr(e.children[0])} {e.value} {str_expr(e.children[1])})"
    if e.kind=="unary": return f"{e.value}{str_expr(e.children[0])}"
    if e.kind=="ite": return f"flow {str_expr(e.children[0])} then {str_expr(e.children[1])} else {str_expr(e.children[2])}"
    return e.kind

def verify_act(program,act,tier=2,essence=None,_validated=False):
    start=time.perf_counter()
    try:
        # Public DSA entry point: never let SMT prove a program that the Shera
        # type system rejects. Callers that validate a whole program once may
        # pass _validated=True to avoid repeating the check for every act.
        if not _validated:
            from src.checker.checker import check
            validation=check(program)
            if validation.errors:
                report=VerificationReport("UNKNOWN",act.name,program.realm,tier,
                    explanation="type-check failed before DSA: "+"; ".join(validation.errors),
                    essence=essence,solver="checker-gate")
                report.elapsed_ms=round((time.perf_counter()-start)*1000)
                return report
        if tier==1:
            report=VerificationReport("NOT_RUN",act.name,program.realm,tier,
                explanation="Tier 1 uses interpreter runtime pact guards; static DSA is not run",
                essence=essence,solver="runtime-guard")
            report.elapsed_ms=round((time.perf_counter()-start)*1000)
            return report
        if act.foreign:
            report=VerificationReport("UNKNOWN",act.name,program.realm,tier,
                explanation="foreign implementation is external; its pact cannot be proved from the Shera declaration body",
                essence=essence,solver="foreign-boundary")
            report.elapsed_ms=round((time.perf_counter()-start)*1000)
            return report
        if essence is None:
            from src.cache.essence import essence_hash
            essence=essence_hash(act,{s.name:s for s in program.seals})
        timeout_ms=5000 if tier==2 else 30000
        enc=SMTEncoder(act,{s.name:s.value for s in program.seals},timeout_ms=timeout_ms)
        try: report=enc.verify(program.realm,tier,essence)
        finally: enc.close()
        report.timeout_ms=timeout_ms
        if report.verdict=="PROVEN" and act.proof_bounds:
            report.verdict="UNKNOWN"
            report.explanation="pact terbukti pada fragmen DSA, tetapi proof bounds belum didukung; batas statis tidak diklaim"
        if report.verdict=="PROVEN" and tier>=3:
            report.verdict="UNKNOWN"
            report.explanation="kewajiban terbukti pada Tier 2, tetapi proof certificate Tier 3 belum tersedia; tidak ada klaim Tier 3 PROVEN"
    except (SolverUnavailable,UnsupportedFragment,AttributeError,TypeError,ValueError) as exc:
        report=VerificationReport("UNKNOWN",act.name,program.realm,tier,explanation=str(exc),essence=essence,solver="unavailable-or-unsupported")
    report.elapsed_ms=round((time.perf_counter()-start)*1000)
    return report

def verify_program(program,tier=2,essences=None):
    from src.checker.checker import check
    validation=check(program)
    if validation.errors:
        return [VerificationReport("UNKNOWN",a.name,program.realm,tier,
            explanation="type-check failed before DSA: "+"; ".join(validation.errors),
            essence=(essences or {}).get(a.name),solver="checker-gate") for a in program.acts]
    return [verify_act(program,a,tier,(essences or {}).get(a.name),_validated=True) for a in program.acts]
