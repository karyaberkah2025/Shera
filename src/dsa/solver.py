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
    def __init__(self,act:ActDecl,constants=None,timeout_ms=5000,forms=None):
        self.act=act; self.constants=constants or {}; self.timeout_ms=timeout_ms
        self.forms={f.name:{field.name:str(field.type) for field in f.fields} for f in (forms or [])}
        self.backend=Z3Ctypes(); self.ctx=None; self.vars={}; self.sorts={}; self.widths={}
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
        if e.kind=="form": return e.value
        if e.kind=="member":
            base=self.expr_type(e.children[0],env,fallback)
            return self.forms.get(base,{}).get(e.value,"Unknown")
        if e.kind=="unary": return "Bool" if e.value=="!" else self.expr_type(e.children[0],env,fallback)
        if e.kind=="ite": return self.expr_type(e.children[1],env,fallback)
        if e.kind=="binary":
            if e.value in ("&&","||","implies","==","!=","<","<=",">",">="): return "Bool"
            return self.expr_type(e.children[0],env,fallback)
        return fallback

    def symbolic_value(self,name,typ,strict=False,seen=None):
        """Create a symbolic scalar or field-wise record value."""
        if typ in self.forms:
            seen=set() if seen is None else set(seen)
            if typ in seen:
                raise UnsupportedFragment(f"recursive form {typ} is outside the DSA record fragment")
            seen.add(typ)
            return {
                field_name:self.symbolic_value(f"{name}.{field_name}",field_type,strict,seen)
                for field_name,field_type in self.forms[typ].items()
            }
        try:
            return self.var(name,typ)
        except UnsupportedFragment:
            if strict: raise
            # Opaque, unused fields such as Text identifiers are not encoded.
            # Reading one fails closed in translate().
            return None

    def typed_symbols(self,prefix,value):
        if isinstance(value,dict):
            out=[]
            for field_name,field_value in value.items():
                out.extend(self.typed_symbols(f"{prefix}.{field_name}",field_value))
            return out
        if value is None:
            return []
        return [(prefix,self.sorts[prefix],self.widths[prefix])]
    def translate(self,e,env,t_hint="Int",symbolic_env=None,old_env=None):
        """Translate an expression using the symbolic state at its program point.

        symbolic_env maps each live binding to an immutable Z3 term. Replacing a
        binding after an assignment therefore creates an SSA-like new value:
        later expressions see the new term while earlier terms remain unchanged.
        old_env is the act-entry snapshot and is never updated.
        """
        k=e.kind; b=self.backend; c=self.ctx
        if k=="number": return self.num(e.value,t_hint)
        if k=="bool": return b.mk_true(c) if e.value else b.mk_false(c)
        if k=="ident":
            if symbolic_env is not None and e.value in symbolic_env:
                return symbolic_env[e.value]
            if e.value in self.constants and e.value not in env:
                return self.translate(self.constants[e.value],env,t_hint,symbolic_env,old_env)
            return self.var(e.value,env.get(e.value,t_hint))
        if k=="old":
            if old_env is not None:
                if e.value in old_env:
                    return old_env[e.value]
                if e.value in self.constants and e.value not in env:
                    return self.translate(self.constants[e.value],env,t_hint,symbolic_env,old_env)
                raise UnsupportedFragment(f"old({e.value}) has no act-entry snapshot")
            return self.var(e.value,env.get(e.value,t_hint))
        if k=="result":
            if symbolic_env is not None and "result" in symbolic_env:
                return symbolic_env["result"]
            return self.symbolic_value("result",str(self.act.return_type),strict=True)
        if k=="member":
            base=self.translate(e.children[0],env,"Int",symbolic_env,old_env)
            if not isinstance(base,dict) or e.value not in base:
                raise UnsupportedFragment(f"record field {e.value} is not symbolically available")
            value=base[e.value]
            if value is None:
                raise UnsupportedFragment(f"field {e.value} has an unsupported DSA type")
            return value
        if k=="form":
            fields=self.forms.get(e.value)
            if fields is None:
                raise UnsupportedFragment(f"form {e.value} is unavailable to DSA")
            provided={child.value:child.children[0] for child in e.children}
            if set(provided)!=set(fields):
                raise UnsupportedFragment(f"form {e.value} field set does not match its declaration")
            return {
                field_name:self.translate(provided[field_name],env,field_type,symbolic_env,old_env)
                for field_name,field_type in fields.items()
            }
        if k=="unary":
            operand_type=self.expr_type(e.children[0],env,t_hint)
            x=self.translate(e.children[0],env,operand_type,symbolic_env,old_env)
            if e.value=="!": return b.mk_not(c,x)
            if operand_type.startswith("Int") and operand_type!="Int":
                return b.mk_bvneg(c,x)
            return b.mk_unary_minus(c,x)
        if k=="ite":
            cond=self.translate(e.children[0],env,"Bool",symbolic_env,old_env)
            a=self.translate(e.children[1],env,t_hint,symbolic_env,old_env)
            d=self.translate(e.children[2],env,t_hint,symbolic_env,old_env)
            return b.mk_ite(c,cond,a,d)
        if k=="binary":
            op=e.value; lhs,rhs=e.children
            lt=self.expr_type(lhs,env,t_hint)
            rt=self.expr_type(rhs,env,lt)
            typ=lt if lt not in ("Unknown","Bool") or op in ("&&","||","implies") else rt
            a=self.translate(lhs,env,typ,symbolic_env,old_env)
            d=self.translate(rhs,env,typ,symbolic_env,old_env)
            is_bv=typ.startswith("Int") and typ!="Int"
            if op=="+": return b.mk_bvadd(c,a,d) if is_bv else self.args(b.mk_add,[a,d])
            if op=="-": return b.mk_bvsub(c,a,d) if is_bv else self.args(b.mk_sub,[a,d])
            if op=="*": return b.mk_bvmul(c,a,d) if is_bv else self.args(b.mk_mul,[a,d])
            if op=="/": return self.trunc_div(a,d,typ)
            if op=="%":
                if is_bv: return b.mk_bvsrem(c,a,d)
                q=self.trunc_div(a,d,typ); prod=self.args(b.mk_mul,[q,d])
                return self.args(b.mk_sub,[a,prod])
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
        # The checker has already validated declarations, types, and binding
        # mutability. The DSA fragment models straight-line scalar/record values.
        type_env={p.name:str(p.type) for p in self.act.params}
        initial_terms={
            p.name:self.symbolic_value(p.name,str(p.type),strict=False)
            for p in self.act.params
        }

        division_sites=[]
        def collect_divisions(root,types,state):
            for node in self._walk_expr(root):
                if node.kind=="binary" and node.value in ("/","%"):
                    division_sites.append((node.children[1],dict(types),dict(state)))

        assumptions=[
            self.translate(e,type_env,"Bool",initial_terms,initial_terms)
            for e in self.act.asks
        ]
        safety_asks=[
            self.translate(e,type_env,"Bool",initial_terms,initial_terms)
            for e in self.act.asks if not self._contains_division(e)
        ]
        for ask in self.act.asks:
            collect_divisions(ask,type_env,initial_terms)

        state_types=dict(type_env)
        state_terms=dict(initial_terms)
        mutable=set()
        body_value=None
        rt=str(self.act.return_type)

        for stmt in self.act.body:
            if stmt.kind=="give":
                if stmt.expr is None:
                    raise UnsupportedFragment("give without an expression is outside the v0.1 SMT fragment")
                collect_divisions(stmt.expr,state_types,state_terms)
                body_value=self.translate(
                    stmt.expr,state_types,rt,state_terms,initial_terms
                )
                break

            if stmt.kind=="hold":
                if stmt.name in state_terms:
                    raise UnsupportedFragment(f"duplicate symbolic binding {stmt.name}")
                local_type=str(stmt.type) if stmt.type else self.expr_type(stmt.expr,state_types,"Int")
                if not local_type or local_type=="Unknown":
                    raise UnsupportedFragment(f"cannot infer symbolic type for hold {stmt.name}")
                if local_type not in self.forms:
                    self.sort_for(local_type)
                collect_divisions(stmt.expr,state_types,state_terms)
                value=self.translate(
                    stmt.expr,state_types,local_type,state_terms,initial_terms
                )
                state_types[stmt.name]=local_type
                state_terms[stmt.name]=value
                mutable.add(stmt.name)
                continue

            if stmt.kind=="assign":
                if stmt.name not in mutable or stmt.name not in state_terms:
                    raise UnsupportedFragment(
                        f"assignment target {stmt.name} is not a mutable local in the supported DSA fragment"
                    )
                local_type=state_types[stmt.name]
                collect_divisions(stmt.expr,state_types,state_terms)
                value=self.translate(
                    stmt.expr,state_types,local_type,state_terms,initial_terms
                )
                state_terms[stmt.name]=value
                continue

            if stmt.kind in ("loop","iter","match","flow_expr"):
                raise UnsupportedFragment(
                    "control flow fragment (loop/iter/match/flow) not yet supported in DSA v0.1"
                )
            raise UnsupportedFragment(
                f"statement {stmt.kind} is not yet supported in the straight-line DSA fragment"
            )

        if body_value is None:
            raise UnsupportedFragment("no reachable give in the supported straight-line DSA fragment")

        result=self.symbolic_value("result",rt,strict=True)
        final_types=dict(state_types)
        final_types["result"]=rt
        final_terms=dict(state_terms)
        final_terms["result"]=result

        for vow in self.act.vows:
            collect_divisions(vow,final_types,final_terms)

        typed_inputs=[]
        for parameter in self.act.params:
            typed_inputs.extend(self.typed_symbols(parameter.name,initial_terms[parameter.name]))

        for denominator,site_types,site_terms in division_sites:
            dt=self.expr_type(denominator,site_types,"Int")
            if dt not in ("Int","Int8","Int16","Int32","Int64"):
                raise UnsupportedFragment("divisor type is outside the v0.1 SMT integer fragment")
            divisor=self.translate(
                denominator,site_types,dt,site_terms,initial_terms
            )
            zero=self.num(0,dt)
            is_zero=self.backend.mk_eq(self.ctx,divisor,zero)
            solver=self.backend.mk_solver(self.ctx); self.backend.solver_inc(self.ctx,solver)
            try:
                self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
                safe,cx,version=self.backend.check(self.ctx,solver,safety_asks,is_zero,typed_inputs)
            finally:
                self.backend.solver_dec(self.ctx,solver)
            if safe=="BREACH":
                return VerificationReport(
                    "BREACH",self.act.name,realm,tier,"division/modulo divisor != 0",cx,
                    "ask tidak menjamin pembagi/modulus bukan nol",
                    "tambahkan ask yang membuktikan pembagi != 0",essence,version
                )
            if safe=="UNKNOWN":
                return VerificationReport(
                    "UNKNOWN",self.act.name,realm,tier,"division/modulo divisor != 0",None,
                    "solver tidak dapat membuktikan pembagi bukan nol",None,essence,version
                )

        def record_equalities(left,right,path="result"):
            if isinstance(left,dict) or isinstance(right,dict):
                if not isinstance(left,dict) or not isinstance(right,dict) or set(left)!=set(right):
                    raise UnsupportedFragment(f"record shape mismatch at {path}")
                terms=[]
                for field_name in left:
                    terms.extend(record_equalities(
                        left[field_name],right[field_name],f"{path}.{field_name}"
                    ))
                return terms
            if left is None or right is None:
                raise UnsupportedFragment(f"unsupported opaque field in returned record at {path}")
            return [self.backend.mk_eq(self.ctx,left,right)]

        assumptions.extend(record_equalities(result,body_value))
        if not self.act.vows:
            return VerificationReport(
                "UNKNOWN",self.act.name,realm,tier,
                explanation="act has no vow",essence=essence,
                solver=self.backend.version().decode()
            )

        typed=typed_inputs+self.typed_symbols("result",result)
        for vow in self.act.vows:
            goal=self.translate(vow,final_types,"Bool",final_terms,initial_terms)
            not_goal=self.backend.mk_not(self.ctx,goal)
            solver=self.backend.mk_solver(self.ctx); self.backend.solver_inc(self.ctx,solver)
            try:
                self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
                verdict,cx,version=self.backend.check(self.ctx,solver,assumptions,not_goal,typed)
            finally:
                self.backend.solver_dec(self.ctx,solver)
            if verdict=="BREACH":
                return VerificationReport(
                    "BREACH",self.act.name,realm,tier,str_expr(vow),cx,
                    f"counter-example melanggar vow {str_expr(vow)}",
                    "periksa ask/vow dan jalur hasil",essence,version
                )
            if verdict=="UNKNOWN":
                return VerificationReport(
                    "UNKNOWN",self.act.name,realm,tier,str_expr(vow),None,
                    "solver tidak memutuskan kewajiban",None,essence,version
                )
        return VerificationReport(
            "PROVEN",self.act.name,realm,tier,
            explanation="semua vow terbukti terhadap ask dan tubuh act",
            essence=essence,solver=self.backend.version().decode()
        )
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
        enc=SMTEncoder(act,{s.name:s.value for s in program.seals},timeout_ms=timeout_ms,forms=program.forms)
        try: report=enc.verify(program.realm,tier,essence)
        finally: enc.close()
        report.timeout_ms=timeout_ms
        if report.verdict=="PROVEN" and act.proof_bounds:
            report.verdict="UNKNOWN"
            report.explanation="pact terbukti pada fragmen DSA, tetapi proof bounds belum didukung; batas statis tidak diklaim"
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
