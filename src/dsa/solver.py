from __future__ import annotations
import ctypes, ctypes.util, json, re, time
from dataclasses import dataclass
from functools import lru_cache
from src.ast.nodes import *

DSA_SEMANTICS = "e1a-text-byte-seq-1"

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
    counter_examples: list[dict] | None = None
    proof_mode: str | None = None
    proof_scope: str | None = None
    proof_obligations: list[dict] | None = None
    smt2: str | None = None
    solver_settings: dict | None = None
    def to_dict(self):
        result = {"verdict":self.verdict,"act":self.act,"realm":self.realm,"tier":self.tier,
                  "obligation":self.obligation,"counter_example":self.counter_example,
                  "counter_examples":self.counter_examples,
                  "explanation":self.explanation,"suggestion":self.suggestion,
                  "essence":self.essence,"solver":self.solver,"elapsed_ms":self.elapsed_ms,"timeout_ms":self.timeout_ms,
                  "proof_mode":self.proof_mode,"proof_scope":self.proof_scope,
                  "proof_obligations":self.proof_obligations}
        if self.smt2 is not None:
            result["smt2"] = self.smt2
            result["solver_settings"] = self.solver_settings
        return result

class SolverUnavailable(RuntimeError): pass
class UnsupportedFragment(RuntimeError): pass

@lru_cache(maxsize=1)
def solver_version():
    try:
        return Z3Ctypes().version().decode("utf-8", "replace")
    except Exception:
        return "unavailable"

@lru_cache(maxsize=1)
def _z3_library_path():
    path=ctypes.util.find_library("z3")
    if not path:
        raise SolverUnavailable("Z3 library is unavailable")
    return path


@lru_cache(maxsize=1)
def _load_z3_library(path: str):
    """Load the Z3 runtime once per process; every proof still gets a fresh context/solver."""
    return ctypes.CDLL(path)


class Z3Ctypes:
    """Small, deterministic binding to the system Z3 C API; used when z3py is absent."""
    def __init__(self, capture_queries=False):
        lib=_z3_library_path()
        self.z=_load_z3_library(lib); P=ctypes.c_void_p; I=ctypes.c_int; U=ctypes.c_uint
        self.P=P
        self.capture_queries=bool(capture_queries)
        self.captured_assertions=[]
        def bind(name,args,ret=P):
            fn=getattr(self.z,name); fn.argtypes=args; fn.restype=ret; return fn
        self.cfg=self.z.Z3_mk_config; self.cfg.argtypes=[]; self.cfg.restype=P
        self.ctxf=bind("Z3_mk_context",[P]); self.del_cfg=bind("Z3_del_config",[P],None)
        self.mk_solver=bind("Z3_mk_solver",[P]); self.solver_inc=bind("Z3_solver_inc_ref",[P,P],None)
        self.solver_dec=bind("Z3_solver_dec_ref",[P,P],None)
        self.mk_int_sort=bind("Z3_mk_int_sort",[P]); self.mk_bool_sort=bind("Z3_mk_bool_sort",[P])
        self.mk_bv_sort=bind("Z3_mk_bv_sort",[P,U])
        self.mk_seq_sort=bind("Z3_mk_seq_sort",[P,P])
        self.mk_seq_empty=bind("Z3_mk_seq_empty",[P,P])
        self.mk_seq_unit=bind("Z3_mk_seq_unit",[P,P])
        self.mk_seq_nth=bind("Z3_mk_seq_nth",[P,P,P])
        self.mk_seq_extract=bind("Z3_mk_seq_extract",[P,P,P,P])
        self.mk_bv2int=bind("Z3_mk_bv2int",[P,P,ctypes.c_bool])
        self.mk_int2bv=bind("Z3_mk_int2bv",[P,U,P])
        self.mk_seq_concat=bind("Z3_mk_seq_concat",[P,U,ctypes.POINTER(P)])
        self.mk_seq_length=bind("Z3_mk_seq_length",[P,P])
        self.mk_seq_contains=bind("Z3_mk_seq_contains",[P,P,P])
        self.mk_array_sort=bind("Z3_mk_array_sort",[P,P,P])
        self.mk_const_array=bind("Z3_mk_const_array",[P,P,P])
        self.mk_select=bind("Z3_mk_select",[P,P,P])
        self.mk_store=bind("Z3_mk_store",[P,P,P,P])
        self.mk_symbol=bind("Z3_mk_string_symbol",[P,ctypes.c_char_p])
        self.mk_const=bind("Z3_mk_const",[P,P,P])
        self.mk_func_decl=bind("Z3_mk_func_decl",[P,P,U,ctypes.POINTER(P),P])
        self.mk_app=bind("Z3_mk_app",[P,P,U,ctypes.POINTER(P)])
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
        self.solver_to_string=bind("Z3_solver_to_string",[P,P],ctypes.c_char_p)
        self.solver_from_string=bind("Z3_solver_from_string",[P,P,ctypes.c_char_p],None)
        self.get_error_code=bind("Z3_get_error_code",[P],I)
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

    def export_counterexample_query(self, ctx):
        """Export one SMT-LIB2 query whose SAT models are counterexamples to any captured check."""
        if not self.captured_assertions:
            return None
        counterexamples=[]
        for assertions in self.captured_assertions:
            if len(assertions)==1:
                counterexamples.append(assertions[0])
            else:
                array=(self.P * len(assertions))(*assertions)
                counterexamples.append(self.mk_and(ctx,len(assertions),array))
        if len(counterexamples)==1:
            root=counterexamples[0]
        else:
            array=(self.P * len(counterexamples))(*counterexamples)
            root=self.mk_or(ctx,len(counterexamples),array)
        solver=self.mk_solver(ctx)
        self.solver_inc(ctx,solver)
        try:
            self.solver_assert(ctx,solver,root)
            rendered=self.solver_to_string(ctx,solver)
            if not rendered:
                raise SolverUnavailable("Z3 failed to serialize the re-check query")
            # Z3's deterministic solver printer emits SMT-LIB2 declarations and assertions.
            return rendered.decode("utf-8","strict").strip()+"\n"
        finally:
            self.solver_dec(ctx,solver)

    def recheck_smt2(self, smt2, timeout_ms):
        """Parse and solve a stored SMT-LIB2 query in a fresh Z3 context and solver."""
        config=self.cfg()
        ctx=self.ctxf(config)
        self.del_cfg(config)
        solver=self.mk_solver(ctx)
        self.solver_inc(ctx,solver)
        try:
            self.set_timeout(ctx,solver,timeout_ms)
            self.solver_from_string(ctx,solver,smt2.encode("utf-8"))
            if self.get_error_code(ctx)!=0:
                raise ValueError("stored SMT-LIB2 query could not be parsed by Z3")
            verdict=self.solver_check(ctx,solver)
            if verdict==-1:
                return "UNSAT", None
            if verdict==0:
                return "UNKNOWN", None
            model=self.solver_model(ctx,solver)
            raw=self.model_str(ctx,model).decode("utf-8","replace") if model else ""
            return "SAT",raw
        finally:
            self.solver_dec(ctx,solver)
            self.del_ctx(ctx)

    def check(self, ctx, s, assumptions, negated_goal, variables, *, capture=None):
        try:
            if capture is None:
                capture=self.capture_queries
            assertions=assumptions+[negated_goal]
            if capture:
                self.captured_assertions.append(list(assertions))
            for x in assertions: self.solver_assert(ctx,s,x)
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
                        if sort_kind=="Text":
                            # Decode only explicit fixed Text asks; never expose internal Z3 syntax.
                            continue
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
    def __init__(self,act:ActDecl,constants=None,timeout_ms=5000,forms=None,shapes=None,acts=None,capture_queries=False):
        self.act=act; self.constants=constants or {}; self.timeout_ms=timeout_ms
        self.capture_queries=bool(capture_queries)
        self.acts={a.name:a for a in (acts or [])}
        self.forms={f.name:{field.name:str(field.type) for field in f.fields} for f in (forms or [])}
        self.shapes={
            shape.name:{
                variant_name:{field.name:str(field.type) for field in fields}
                for variant_name,fields in shape.variants
            }
            for shape in (shapes or [])
        }
        # Instantiate built-in collections independently for the concrete
        # primitive types present in this act. Each verification therefore gets
        # a closed tagged layout for its own Option<T> / Result<T,E> instance.
        primitive_types={"Int","Text","Bool"}
        collection_types=set()
        for parameter in self.act.params:
            collection_types.add(str(parameter.type))
        collection_types.add(str(self.act.return_type))
        for collection_type in sorted(collection_types):
            parsed=re.fullmatch(r"(Option|Result)<(.+)>",collection_type)
            if not parsed:
                continue
            name,body=parsed.groups()
            args=[]; depth=0; start=0
            for index,char in enumerate(body):
                if char=="<": depth+=1
                elif char==">": depth-=1
                elif char=="," and depth==0:
                    args.append(body[start:index].strip()); start=index+1
            args.append(body[start:].strip())
            if name=="Option" and len(args)==1 and args[0] in primitive_types:
                self.shapes[collection_type]={
                    "OptionNone":{},
                    "OptionSome":{"value":args[0]},
                }
            elif name=="Result" and len(args)==2 and all(item in primitive_types for item in args):
                self.shapes[collection_type]={
                    "ResultOk":{"value":args[0]},
                    "ResultErr":{"error":args[1]},
                }
        for collection_name in ("Option","Result"):
            instances=sorted(
                item for item in self.shapes
                if item.startswith(collection_name+"<")
            )
            if len(instances)>1:
                raise UnsupportedFragment(
                    f"verify each {collection_name} instantiation independently; "
                    f"multiple instances in one act are ambiguous: {', '.join(instances)}"
                )
        self.variant_owners={
            variant_name:shape_name
            for shape_name,variants in self.shapes.items()
            for variant_name in variants
        }
        self.variant_indices={
            shape_name:{variant_name:index for index,variant_name in enumerate(variants)}
            for shape_name,variants in self.shapes.items()
        }
        for parameter in self.act.params:
            parameter_type=str(parameter.type)
            builtin_collection=(
                parameter_type in self.shapes
                and (parameter_type.startswith("Option<") or parameter_type.startswith("Result<"))
            )
            if parameter_type!="Text" and self._contains_text_field(parameter_type) and not builtin_collection:
                raise UnsupportedFragment(
                    "Text nested in aggregate parameters is deferred to E4"
                )
        self.backend=Z3Ctypes(capture_queries=self.capture_queries); self.ctx=None; self.vars={}; self.sorts={}; self.widths={}
        self.arrays={}; self.list_domain_constraints=[]
        self.text_order_constraints=[]
        self.known_text_inputs=self._fixed_text_inputs()
        self._init()
    def _contains_text_field(self,type_name,seen=None):
        if type_name=="Text":
            return True
        seen=set() if seen is None else set(seen)
        if type_name in seen:
            return False
        seen.add(type_name)
        if type_name in self.forms:
            return any(
                self._contains_text_field(field_type,seen)
                for field_type in self.forms[type_name].values()
            )
        if type_name in self.shapes:
            return any(
                self._contains_text_field(field_type,seen)
                for fields in self.shapes[type_name].values()
                for field_type in fields.values()
            )
        return False

    def _init(self):
        P=self.backend.P; cfg=self.backend.cfg(); ctx=self.backend.ctxf(cfg); self.backend.del_cfg(cfg); self.ctx=ctx
        self.int_sort=self.backend.mk_int_sort(ctx); self.bool_sort=self.backend.mk_bool_sort(ctx)
        self.text_byte_sort=self.backend.mk_bv_sort(ctx,8)
        self.text_seq_sort=self.backend.mk_seq_sort(ctx,self.text_byte_sort)
        text_domain=(P*2)(self.text_seq_sort,self.text_seq_sort)
        self.text_ge_decl=self.backend.mk_func_decl(ctx,self.backend.mk_symbol(ctx,b"shera_text_ge"),2,text_domain,self.bool_sort)
        self.int_array_sort=self.backend.mk_array_sort(ctx,self.int_sort,self.int_sort)
    def _text_ge(self,left,right):
        """Abstract Text Ord with reflexivity and totality for generic proofs."""
        args=(self.backend.P*2)(left,right)
        relation=self.backend.mk_app(self.ctx,self.text_ge_decl,2,args)
        left_args=(self.backend.P*2)(left,left)
        right_args=(self.backend.P*2)(right,right)
        reverse_args=(self.backend.P*2)(right,left)
        left_reflexive=self.backend.mk_app(self.ctx,self.text_ge_decl,2,left_args)
        right_reflexive=self.backend.mk_app(self.ctx,self.text_ge_decl,2,right_args)
        reverse=self.backend.mk_app(self.ctx,self.text_ge_decl,2,reverse_args)
        total=self.backend.mk_or(self.ctx,2,(self.backend.P*2)(relation,reverse))
        self.text_order_constraints.extend((left_reflexive,right_reflexive,total))
        return relation

    def sort_for(self,t):
        if t=="Bool": return self.bool_sort,"Bool",None
        m=re.fullmatch(r"Int(8|16|32|64)",t or "")
        if m: n=int(m.group(1)); return self.backend.mk_bv_sort(self.ctx,n),"BV",n
        if t=="Int": return self.int_sort,"Int",None
        if t=="Text": return self.text_seq_sort,"Text",None
        raise UnsupportedFragment(f"unsupported SMT type {t}")
    def var(self,name,t):
        if name in self.vars: return self.vars[name]
        sort,kind,width=self.sort_for(t); sym=self.backend.mk_symbol(self.ctx,name.encode()); x=self.backend.mk_const(self.ctx,sym,sort)
        self.vars[name]=x; self.sorts[name]=kind; self.widths[name]=width
        return x
    def array_var(self,name):
        if name in self.arrays:
            return self.arrays[name]
        sym=self.backend.mk_symbol(self.ctx,name.encode())
        value=self.backend.mk_const(self.ctx,sym,self.int_array_sort)
        self.arrays[name]=value
        return value
    def num(self,n,t):
        sort,kind,width=self.sort_for(t)
        return self.backend.mk_numeral(self.ctx,str(n).encode(),sort)
    def args(self,fn,vals):
        arr=(self.backend.P*len(vals))(*vals); return fn(self.ctx,len(vals),arr)
    def text_literal(self,value):
        """Encode a Shera Text literal as a sequence of unsigned UTF-8 bytes."""
        if not isinstance(value,str):
            raise UnsupportedFragment("Text literal is not a Python string")
        try:
            raw=value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise UnsupportedFragment("Text literal is not valid UTF-8") from exc
        if not raw:
            return self.backend.mk_seq_empty(self.ctx,self.text_seq_sort)
        units=[
            self.backend.mk_seq_unit(
                self.ctx,
                self.backend.mk_numeral(self.ctx,str(byte).encode(),self.text_byte_sort)
            )
            for byte in raw
        ]
        return units[0] if len(units)==1 else self.args(self.backend.mk_seq_concat,units)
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
        if e.kind=="ident":
            if e.value in self.variant_owners: return self.variant_owners[e.value]
            return env.get(e.value,fallback)
        if e.kind=="old": return env.get(e.value,fallback)
        if e.kind=="result": return env.get("result",fallback)
        if e.kind=="call":
            target=e.children[0]
            if target.kind=="ident" and target.value=="empty_list" and len(e.children)==1:
                return "List<Int>"
            if target.kind=="ident" and target.value=="empty_list_of" and len(e.children)==2 and e.children[1].kind=="ident":
                return f"List<{e.children[1].value}>"
            if target.kind=="ident" and target.value=="push" and len(e.children)==3:
                return self.expr_type(e.children[1],env,fallback)
            if target.kind=="ident" and target.value=="byte_at" and len(e.children)==3:
                return "Int"
            if target.kind=="ident" and target.value in ("slice","text_from_byte"):
                return "Text"
            if target.kind=="member" and target.value=="contains" and len(e.children)==2:
                return "Bool"
            if target.kind=="ident" and target.value=="map" and len(e.children)==3:
                option_type=self.expr_type(e.children[1],env,fallback)
                if option_type.startswith("Option<"):
                    return option_type
            if target.kind=="ident" and target.value in self.variant_owners:
                return self.variant_owners[target.value]
            if target.kind=="ident" and target.value=="unwrap_or" and len(e.children)==3:
                option_type=self.expr_type(e.children[1],env,fallback)
                if option_type.startswith("Option<"):
                    return option_type[7:-1]
            base=self.expr_type(target,env,fallback)
            if base.startswith("List<") and len(e.children)==2:
                return base[5:-1]
        if e.kind=="form": return e.value
        if e.kind=="list":
            if not e.children: return "List<Unknown>"
            item_types=[self.expr_type(item,env,"Int") for item in e.children]
            if any(item_type!=item_types[0] for item_type in item_types):
                return "List<Unknown>"
            return f"List<{item_types[0]}>"
        if e.kind=="member":
            base=self.expr_type(e.children[0],env,fallback)
            if e.value=="len" and (base.startswith("List<") or base=="Text"): return "Int"
            return self.forms.get(base,{}).get(e.value,"Unknown")
        if e.kind=="unary": return "Bool" if e.value=="!" else self.expr_type(e.children[0],env,fallback)
        if e.kind=="ite": return self.expr_type(e.children[1],env,fallback)
        if e.kind=="binary":
            if e.value=="+" and self.expr_type(e.children[0],env,fallback)=="Text" and self.expr_type(e.children[1],env,"Text")=="Text":
                return "Text"
            if e.value in ("&&","||","implies","==","!=","<","<=",">",">="): return "Bool"
            return self.expr_type(e.children[0],env,fallback)
        return fallback

    def _recursive_aggregate(self, type_name):
        """Detect recursive form/shape graphs even when recursion crosses List<T>."""
        done=set()
        active=set()

        def fields_for(name):
            if name in self.forms:
                return list(self.forms[name].values())
            if name in self.shapes:
                return [
                    field_type
                    for variants in self.shapes[name].values()
                    for field_type in variants.values()
                ]
            return []

        def visit(name):
            if name in active:
                return True
            if name in done:
                return False
            active.add(name)
            for field_type in fields_for(name):
                refs=[
                    token for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*",str(field_type))
                    if token in self.forms or token in self.shapes
                ]
                for child in refs:
                    if visit(child):
                        return True
            active.remove(name)
            done.add(name)
            return False

        return visit(type_name)

    def _require_list_primitive_asks(self, name, args):
        """DSA admits push only when its capacity precondition is explicit."""
        found={
            self._text_ask_signature(node)
            for node in self._ask_conjuncts(self.act.asks)
        }
        if name=="push":
            source=args[0]
            if source.kind!="ident":
                raise UnsupportedFragment(
                    "push DSA requires an explicit ask l.len < 1024 on a named List<Int> binding"
                )
            required=("<",("len",source.value),("num",1024))
            if required not in found:
                raise UnsupportedFragment(
                    "push requires its explicit ask l.len < 1024; runtime guard must remain"
                )

    def symbolic_value(self,name,typ,strict=False,seen=None):
        """Create a symbolic scalar, field-wise record, closed-shape, or bounded List<Int> value."""
        seen=set() if seen is None else set(seen)
        if typ in self.forms or typ in self.shapes:
            if self._recursive_aggregate(typ):
                kind="form" if typ in self.forms else "shape"
                raise UnsupportedFragment(
                    f"recursive {kind} {typ} is outside the DSA recursive-aggregate fragment; "
                    "runtime pact guards must remain"
                )
        if typ.startswith("List<") and typ.endswith(">"):
            if typ!="List<Int>":
                raise UnsupportedFragment(f"symbolic {typ} is outside the F2-B List<Int> fragment")
            length=self.var(f"{name}__len","Int")
            nonnegative=self.backend.mk_ge(self.ctx,length,self.num(0,"Int"))
            bounded=self.backend.mk_le(self.ctx,length,self.num(1024,"Int"))
            self.list_domain_constraints.extend([nonnegative,bounded])
            return {
                "__list__":typ,
                "__len__":length,
                "__data__":self.array_var(f"{name}__data"),
            }
        if typ in self.forms:
            if typ in seen:
                raise UnsupportedFragment(f"recursive form {typ} is outside the DSA record fragment")
            seen.add(typ)
            return {
                field_name:self.symbolic_value(f"{name}.{field_name}",field_type,strict,seen)
                for field_name,field_type in self.forms[typ].items()
            }
        if typ in self.shapes:
            if typ in seen:
                raise UnsupportedFragment(f"recursive shape {typ} is outside the DSA match fragment")
            seen.add(typ)
            return {
                "__shape__":typ,
                "__tag__":self.var(f"{name}.__tag__","Int"),
                "__payloads__":{
                    variant_name:{
                        field_name:self.symbolic_value(
                            f"{name}.{variant_name}.{field_name}",field_type,strict,seen
                        )
                        for field_name,field_type in fields.items()
                    }
                    for variant_name,fields in self.shapes[typ].items()
                }
            }
        try:
            return self.var(name,typ)
        except UnsupportedFragment:
            if strict: raise
            # Opaque, unused fields such as Text identifiers are not encoded.
            # Reading one fails closed in translate().
            return None

    def variant_value(self,variant_name,args,env,t_hint,symbolic_env,old_env):
        shape_name=self.variant_owners[variant_name]
        fields=self.shapes[shape_name][variant_name]
        if len(args)!=len(fields):
            raise UnsupportedFragment(f"variant {variant_name} payload arity mismatch")
        payloads={
            name:{field:None for field in field_map}
            for name,field_map in self.shapes[shape_name].items()
        }
        active={}
        for (field_name,field_type),arg in zip(fields.items(),args):
            active[field_name]=self.translate(
                arg,env,field_type,symbolic_env,old_env
            )
        payloads[variant_name]=active
        return {
            "__shape__":shape_name,
            "__tag__":self.num(self.variant_indices[shape_name][variant_name],"Int"),
            "__payloads__":payloads,
        }

    def typed_symbols(self,prefix,value):
        if value is None:
            return []
        if isinstance(value,dict) and "__list__" in value:
            length_name=f"{prefix}__len"
            if length_name in self.sorts:
                return [(length_name,self.sorts[length_name],self.widths[length_name])]
            return []
        if isinstance(value,dict) and "__shape__" in value:
            out=[]
            tag_name=f"{prefix}.__tag__"
            if tag_name in self.sorts:
                out.append((tag_name,self.sorts[tag_name],self.widths[tag_name]))
            for variant_name,payload in value["__payloads__"].items():
                out.extend(self.typed_symbols(f"{prefix}.{variant_name}",payload))
            return out
        if isinstance(value,dict):
            out=[]
            for field_name,field_value in value.items():
                out.extend(self.typed_symbols(f"{prefix}.{field_name}",field_value))
            return out
        if prefix not in self.sorts:
            return []
        return [(prefix,self.sorts[prefix],self.widths[prefix])]
    @staticmethod
    def _is_total_primitive_callback(callback):
        if (
            callback.foreign or callback.asks or callback.vows or callback.touch
            or callback.proof_bounds or callback.budget_bounds
            or len(callback.params)!=1
            or str(callback.params[0].type) not in ("Int","Text","Bool")
            or str(callback.return_type)!=str(callback.params[0].type)
            or len(callback.body)!=1
            or callback.body[0].kind!="give"
        ):
            return False
        parameter=callback.params[0].name
        typ=str(callback.params[0].type)
        def total(expr):
            if expr.kind=="ident": return expr.value==parameter
            if typ=="Int":
                if expr.kind=="number": return True
                if expr.kind=="unary": return expr.value=="-" and total(expr.children[0])
                if expr.kind=="binary":
                    return expr.value in ("+","-","*") and all(total(child) for child in expr.children)
            elif typ=="Text":
                if expr.kind=="text": return True
                if expr.kind=="binary" and expr.value=="+": return all(total(child) for child in expr.children)
            elif typ=="Bool":
                if expr.kind=="bool": return True
                if expr.kind=="unary": return expr.value=="!" and total(expr.children[0])
                if expr.kind=="binary" and expr.value in ("&&","||"): return all(total(child) for child in expr.children)
            return False
        return total(callback.body[0].expr)

    def _tagged_value_equal(self,left,right,path="value"):
        if not (
            isinstance(left,dict) and isinstance(right,dict)
            and left.get("__shape__") is not None
            and left.get("__shape__")==right.get("__shape__")
        ):
            raise UnsupportedFragment(f"tagged value shape mismatch at {path}")
        shape_name=left["__shape__"]
        variants=self.shapes.get(shape_name)
        if variants is None:
            raise UnsupportedFragment(f"unknown tagged value shape {shape_name}")
        terms=[self.backend.mk_eq(self.ctx,left["__tag__"],right["__tag__"])]
        for variant_name,fields in variants.items():
            active=self.backend.mk_eq(
                self.ctx,left["__tag__"],
                self.num(self.variant_indices[shape_name][variant_name],"Int")
            )
            field_terms=[]
            left_fields=left["__payloads__"].get(variant_name,{})
            right_fields=right["__payloads__"].get(variant_name,{})
            for field_name in fields:
                a=left_fields.get(field_name)
                b=right_fields.get(field_name)
                if a is None or b is None:
                    field_terms.append(self.backend.mk_not(self.ctx,active))
                elif isinstance(a,dict) or isinstance(b,dict):
                    field_terms.append(self._tagged_value_equal(
                        a,b,f"{path}.{variant_name}.{field_name}"
                    ))
                else:
                    field_terms.append(self.backend.mk_eq(self.ctx,a,b))
            variant_equal=self.args(self.backend.mk_and,field_terms) if field_terms else self.backend.mk_true(self.ctx)
            terms.append(self.backend.mk_ite(self.ctx,active,variant_equal,self.backend.mk_true(self.ctx)))
        return self.args(self.backend.mk_and,terms)

    def _tagged_value_ite(self, condition, left, right, path="value"):
        if not (
            isinstance(left,dict) and isinstance(right,dict)
            and left.get("__shape__") == right.get("__shape__")
        ):
            raise UnsupportedFragment(f"tagged flow branch shape mismatch at {path}")
        shape_name=left["__shape__"]
        variants=self.shapes.get(shape_name)
        if variants is None:
            raise UnsupportedFragment(f"unknown tagged flow shape {shape_name}")
        payloads={}
        for variant_name,fields in variants.items():
            left_fields=left["__payloads__"].get(variant_name,{})
            right_fields=right["__payloads__"].get(variant_name,{})
            payloads[variant_name]={}
            for field_name in fields:
                a=left_fields.get(field_name)
                b=right_fields.get(field_name)
                if a is None:
                    value=b
                elif b is None:
                    value=a
                elif isinstance(a,dict) or isinstance(b,dict):
                    value=self._tagged_value_ite(
                        condition,a,b,f"{path}.{variant_name}.{field_name}"
                    )
                else:
                    value=self.backend.mk_ite(self.ctx,condition,a,b)
                payloads[variant_name][field_name]=value
        return {
            "__shape__":shape_name,
            "__tag__":self.backend.mk_ite(
                self.ctx,condition,left["__tag__"],right["__tag__"]
            ),
            "__payloads__":payloads,
        }

    @staticmethod
    def _ask_conjuncts(asks):
        out=[]
        def visit(node):
            if node.kind=="binary" and node.value=="&&" and len(node.children)==2:
                visit(node.children[0]); visit(node.children[1])
            else:
                out.append(node)
        for ask in asks: visit(ask)
        return out

    @staticmethod
    def _text_ask_signature(node):
        def term(expr):
            if expr.kind=="ident": return ("id",expr.value)
            if expr.kind=="number": return ("num",int(expr.value))
            if expr.kind=="member" and expr.value=="len" and expr.children[0].kind=="ident":
                return ("len",expr.children[0].value)
            return None
        if node.kind!="binary" or len(node.children)!=2: return None
        return (node.value,term(node.children[0]),term(node.children[1]))

    def _require_text_primitive_asks(self,name,args):
        found={self._text_ask_signature(node) for node in self._ask_conjuncts(self.act.asks)}
        def has(op,left,right): return (op,left,right) in found
        if name=="byte_at":
            t,i=args
            required=(has(">=",("id",i.value),("num",0)),has("<",("id",i.value),("len",t.value)))
        elif name=="slice":
            t,a,b=args
            required=(has(">=",("id",a.value),("num",0)),
                      has("<=",("id",b.value),("len",t.value)),
                      has("<=",("id",a.value),("id",b.value)))
        else:
            v=args[0]
            required=(has(">=",("id",v.value),("num",0)),
                      has("<=",("id",v.value),("num",127)))
        if not all(required):
            raise UnsupportedFragment(f"{name} requires its explicit range asks; runtime guard must remain")

    def translate(self,e,env,t_hint="Int",symbolic_env=None,old_env=None):
        """Translate an expression using the symbolic state at its program point.

        symbolic_env maps each live binding to an immutable Z3 term. Replacing a
        binding after an assignment therefore creates an SSA-like new value:
        later expressions see the new term while earlier terms remain unchanged.
        old_env is the act-entry snapshot and is never updated.
        """
        k=e.kind; b=self.backend; c=self.ctx
        if k=="text": return self.text_literal(e.value)
        if k=="number": return self.num(e.value,t_hint)
        if k=="bool": return b.mk_true(c) if e.value else b.mk_false(c)
        if k=="ident":
            if symbolic_env is not None and e.value in symbolic_env:
                value=symbolic_env[e.value]
                if value is None:
                    raise UnsupportedFragment(
                        f"binding {e.value} has an unsupported DSA type"
                    )
                return value
            if e.value in self.variant_owners:
                return self.variant_value(e.value,[],env,t_hint,symbolic_env,old_env)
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
            base_type=self.expr_type(e.children[0],env,t_hint)
            base=self.translate(e.children[0],env,base_type,symbolic_env,old_env)
            if base_type=="Text" and e.value=="len":
                return b.mk_seq_length(c,base)
            if isinstance(base,dict) and "__list__" in base and e.value=="len":
                return base["__len__"]
            if not isinstance(base,dict) or e.value not in base:
                raise UnsupportedFragment(f"record field {e.value} is not symbolically available")
            value=base[e.value]
            if value is None:
                raise UnsupportedFragment(f"field {e.value} has an unsupported DSA type")
            return value
        if k=="list":
            if self.expr_type(e,env,t_hint)!="List<Int>":
                raise UnsupportedFragment("only List<Int> literals are in the F2-B DSA fragment")
            data=self.backend.mk_const_array(
                self.ctx,self.int_sort,self.num(0,"Int")
            )
            for index,item in enumerate(e.children):
                if self.expr_type(item,env,"Int")!="Int":
                    raise UnsupportedFragment("List<Int> literal contains a non-Int element")
                value=self.translate(item,env,"Int",symbolic_env,old_env)
                data=self.backend.mk_store(
                    self.ctx,data,self.num(index,"Int"),value
                )
            return {
                "__list__":"List<Int>",
                "__len__":self.num(len(e.children),"Int"),
                "__data__":data,
            }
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
        if k=="call":
            target=e.children[0]
            if target.kind=="ident" and target.value=="empty_list_of":
                if len(e.children)!=2 or e.children[1].kind!="ident":
                    raise UnsupportedFragment("empty_list_of type argument is not a supported DSA type expression")
                element_type=e.children[1].value
                if element_type!="Int":
                    raise UnsupportedFragment(
                        f"DSA only models List<Int>; List<{element_type}> uses runtime pact guards and remains UNKNOWN"
                    )
                return {
                    "__list__":"List<Int>",
                    "__len__":self.num(0,"Int"),
                    "__data__":self.backend.mk_const_array(
                        self.ctx,self.int_sort,self.num(0,"Int")
                    ),
                }
            if target.kind=="ident" and target.value=="empty_list":
                if len(e.children)!=1:
                    raise UnsupportedFragment("empty_list arity mismatch")
                return {
                    "__list__":"List<Int>",
                    "__len__":self.num(0,"Int"),
                    "__data__":self.backend.mk_const_array(
                        self.ctx,self.int_sort,self.num(0,"Int")
                    ),
                }
            if target.kind=="ident" and target.value=="push":
                if len(e.children)!=3:
                    raise UnsupportedFragment("push arity mismatch")
                source_expr,value_expr=e.children[1:]
                if self.expr_type(source_expr,env,"Int")!="List<Int>":
                    raise UnsupportedFragment("DSA push supports only List<Int>")
                if self.expr_type(value_expr,env,"Int")!="Int":
                    raise UnsupportedFragment("DSA push value must be Int")
                self._require_list_primitive_asks("push",(source_expr,value_expr))
                source=self.translate(
                    source_expr,env,"List<Int>",symbolic_env,old_env
                )
                value=self.translate(value_expr,env,"Int",symbolic_env,old_env)
                return {
                    "__list__":"List<Int>",
                    "__len__":self.args(
                        self.backend.mk_add,[source["__len__"],self.num(1,"Int")]
                    ),
                    "__data__":self.backend.mk_store(
                        self.ctx,source["__data__"],source["__len__"],value
                    ),
                }
            if target.kind=="ident" and target.value in ("byte_at","slice","text_from_byte"):
                name=target.value
                arity={"byte_at":2,"slice":3,"text_from_byte":1}[name]
                if len(e.children)-1!=arity:
                    raise UnsupportedFragment(f"{name} arity mismatch")
                args=e.children[1:]
                self._require_text_primitive_asks(name,args)
                if name=="byte_at":
                    text=self.translate(args[0],env,"Text",symbolic_env,old_env)
                    index=self.translate(args[1],env,"Int",symbolic_env,old_env)
                    byte=b.mk_seq_nth(c,text,index)
                    return b.mk_bv2int(c,byte,False)
                if name=="slice":
                    text=self.translate(args[0],env,"Text",symbolic_env,old_env)
                    start=self.translate(args[1],env,"Int",symbolic_env,old_env)
                    end=self.translate(args[2],env,"Int",symbolic_env,old_env)
                    length=b.mk_sub(c,2,(self.backend.P*2)(end,start))
                    return b.mk_seq_extract(c,text,start,length)
                value=self.translate(args[0],env,"Int",symbolic_env,old_env)
                byte=b.mk_int2bv(c,8,value)
                return b.mk_seq_unit(c,byte)
            if target.kind=="member" and target.value=="contains":
                if len(e.children)!=2:
                    raise UnsupportedFragment("Text.contains expects exactly one Text argument")
                receiver=target.children[0]
                receiver_type=self.expr_type(receiver,env,"Text")
                needle_type=self.expr_type(e.children[1],env,"Text")
                if receiver_type!="Text" or needle_type!="Text":
                    raise UnsupportedFragment("Text.contains is supported only for Text operands")
                haystack=self.translate(receiver,env,"Text",symbolic_env,old_env)
                needle=self.translate(e.children[1],env,"Text",symbolic_env,old_env)
                return b.mk_seq_contains(c,haystack,needle)
            if target.kind=="ident" and target.value=="map":
                if len(e.children)!=3:
                    raise UnsupportedFragment("map expects Option<T> and a named total primitive callback")
                option_type=self.expr_type(e.children[1],env,"Int")
                parsed=re.fullmatch(r"Option<([^<>]+)>",option_type)
                if parsed is None or parsed.group(1) not in ("Int","Text","Bool") or option_type not in self.shapes:
                    raise UnsupportedFragment(f"DSA map supports primitive Option<T> instances, got {option_type}")
                item_type=parsed.group(1)
                callback_expr=e.children[2]
                if callback_expr.kind!="ident" or callback_expr.value not in self.acts:
                    raise UnsupportedFragment("DSA map callback must be a named act")
                callback=self.acts[callback_expr.value]
                if not self._is_total_primitive_callback(callback) or str(callback.params[0].type)!=item_type:
                    raise UnsupportedFragment(f"DSA map callback must be a total pure {item_type} -> {item_type} act")
                option=self.translate(e.children[1],env,option_type,symbolic_env,old_env)
                parameter=callback.params[0].name
                payload=option["__payloads__"]["OptionSome"]["value"]
                if payload is None:
                    mapped=self.num(0,"Int") if item_type=="Int" else (
                        self.text_literal("") if item_type=="Text" else self.backend.mk_false(self.ctx)
                    )
                else:
                    mapped=self.translate(
                        callback.body[0].expr,
                        {parameter:item_type},
                        item_type,
                        {parameter:payload},
                        {parameter:payload},
                    )
                return {
                    "__shape__":option_type,
                    "__tag__":option["__tag__"],
                    "__payloads__":{
                        "OptionNone":{},
                        "OptionSome":{"value":mapped},
                    },
                }
            if target.kind=="ident" and target.value=="unwrap_or":
                if len(e.children)!=3:
                    raise UnsupportedFragment("unwrap_or expects an Option and a default value")
                option_type=self.expr_type(e.children[1],env,"Int")
                parsed=re.fullmatch(r"Option<([^<>]+)>",option_type)
                if parsed is None or parsed.group(1) not in ("Int","Text","Bool") or option_type not in self.shapes:
                    raise UnsupportedFragment(f"DSA unwrap_or supports primitive Option<T> instances, got {option_type}")
                item_type=parsed.group(1)
                option=self.translate(e.children[1],env,option_type,symbolic_env,old_env)
                default_type=self.expr_type(e.children[2],env,item_type)
                if default_type!=item_type:
                    raise UnsupportedFragment(f"unwrap_or default must have type {item_type}, got {default_type}")
                default=self.translate(e.children[2],env,item_type,symbolic_env,old_env)
                some_index=self.variant_indices[option_type]["OptionSome"]
                some_tag=self.num(some_index,"Int")
                condition=self.backend.mk_eq(self.ctx,option["__tag__"],some_tag)
                payload=option["__payloads__"]["OptionSome"]["value"]
                return self.backend.mk_ite(self.ctx,condition,payload,default)
            if target.kind=="ident" and target.value in self.variant_owners:
                return self.variant_value(
                    target.value,e.children[1:],env,t_hint,symbolic_env,old_env
                )
            target_type=self.expr_type(target,env,"Int")
            if target_type.startswith("List<") and len(e.children)==2:
                if target_type!="List<Int>":
                    raise UnsupportedFragment(f"indexing {target_type} is outside the F2-B DSA fragment")
                collection=self.translate(
                    target,env,target_type,symbolic_env,old_env
                )
                index_type=self.expr_type(e.children[1],env,"Int")
                if index_type!="Int":
                    raise UnsupportedFragment("F2-B symbolic list indices must have type Int")
                index=self.translate(e.children[1],env,"Int",symbolic_env,old_env)
                return self.backend.mk_select(
                    self.ctx,collection["__data__"],index
                )
            raise UnsupportedFragment("act calls are outside the straight-line DSA fragment")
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
            if isinstance(a,dict) or isinstance(d,dict):
                return self._tagged_value_ite(cond,a,d)
            return b.mk_ite(c,cond,a,d)
        if k=="binary":
            op=e.value; lhs,rhs=e.children
            lt=self.expr_type(lhs,env,t_hint)
            rt=self.expr_type(rhs,env,lt)
            if op in ("==","!=") and (
                lt.startswith("List<") or rt.startswith("List<")
            ):
                raise UnsupportedFragment("List equality is outside the F2-B proof fragment")
            typ=lt if lt not in ("Unknown","Bool") or op in ("&&","||","implies") else rt
            a=self.translate(lhs,env,typ,symbolic_env,old_env)
            d=self.translate(rhs,env,typ,symbolic_env,old_env)
            if op in ("==","!=") and isinstance(a,dict) and "__shape__" in a:
                equal=self._tagged_value_equal(a,d)
                return equal if op=="==" else b.mk_not(c,equal)
            if typ=="Text":
                if op=="+": return self.args(b.mk_seq_concat,[a,d])
                if op=="==": return b.mk_eq(c,a,d)
                if op=="!=": return b.mk_not(c,b.mk_eq(c,a,d))
                if op==">=": return self._text_ge(a,d)
                if op=="<=": return self._text_ge(d,a)
                if op==">": return b.mk_not(c,self._text_ge(d,a))
                if op=="<": return b.mk_not(c,self._text_ge(a,d))
                raise UnsupportedFragment(f"Text operator {op} is outside the E1-A byte-sequence fragment")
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
    def _fixed_text_inputs(self):
        """Recover only Text values explicitly fixed by a simple equality ask."""
        text_params={p.name for p in self.act.params if str(p.type)=="Text"}
        values={}; conflicts=set()
        for ask in self.act.asks:
            if ask.kind!="binary" or ask.value!="==" or len(ask.children)!=2:
                continue
            left,right=ask.children
            candidate=None
            if left.kind=="ident" and right.kind=="text":
                candidate=(left.value,right.value)
            elif right.kind=="ident" and left.kind=="text":
                candidate=(right.value,left.value)
            if candidate is None or candidate[0] not in text_params:
                continue
            name,value=candidate
            if name in values and values[name]!=value:
                conflicts.add(name)
            else:
                values[name]=value
        for name in conflicts:
            values.pop(name,None)
        return values

    def _decorate_text_counterexample(self,counter_example):
        result={} if not counter_example else dict(counter_example)
        for name,value in self.known_text_inputs.items():
            result.setdefault(name,value)
        return result

    def _has_unconstrained_text_symbol(self):
        # Every unconstrained Seq(BitVec(8)) symbol may admit invalid UTF-8 bytes.
        # Until validity constraints are encoded, none can be exposed as a BREACH witness.
        return any(
            sort_kind=="Text" and name not in self.known_text_inputs
            for name,sort_kind in self.sorts.items()
        )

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

    @staticmethod
    def _symbol_names(term,variables):
        return [name for name,value in variables.items() if value==term]

    def _path_feasibility(self,constraints):
        solver=self.backend.mk_solver(self.ctx)
        self.backend.solver_inc(self.ctx,solver)
        try:
            self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
            verdict,_,_=self.backend.check(
                self.ctx,solver,constraints+self.text_order_constraints,self.backend.mk_true(self.ctx),[],
                capture=False
            )
            if verdict=="PROVEN":
                # An infeasible path is omitted from symbolic execution. Recheck
                # must prove it stays infeasible, or a newly feasible path could
                # be absent from every captured postcondition counterexample.
                if self.backend.capture_queries:
                    self.backend.captured_assertions.append(
                        list(constraints+self.text_order_constraints)
                    )
                return "UNSAT"
            if verdict=="BREACH": return "SAT"
            return "UNKNOWN"
        finally:
            self.backend.solver_dec(self.ctx,solver)

    def _case_counterexample(self,counter_example,case):
        counter_example={} if not counter_example else dict(counter_example)
        if case:
            counter_example["shape"]=case["shape"]
            counter_example["variant"]=case["variant"]
            payload_values={}
            for binder,names in case.get("payload_symbols",{}).items():
                values=[counter_example[name] for name in names if name in counter_example]
                if values:
                    payload_values[binder]=values[0] if len(values)==1 else values
            if payload_values:
                counter_example["payload_bindings"]=payload_values
        return counter_example

    def _select_match_arm(self,arms,shape_name,variant_name):
        variants=self.shapes[shape_name]
        fallback=None
        for pattern,arm in arms:
            if pattern=="_":
                fallback=(pattern,arm)
                continue
            if not isinstance(pattern,Expr):
                continue
            if pattern.kind=="variant":
                if pattern.value==variant_name:
                    return pattern,arm
                continue
            if pattern.kind=="binding":
                if pattern.value in variants:
                    if pattern.value==variant_name:
                        return pattern,arm
                elif fallback is None:
                    fallback=(pattern,arm)
        return fallback

    def _bind_match_pattern(self,pattern,shape_name,variant_name,scrutinee,state,case):
        variants=self.shapes[shape_name]
        if pattern=="_":
            return
        if not isinstance(pattern,Expr):
            raise UnsupportedFragment("non-AST match pattern is outside the DSA match fragment")
        if pattern.kind=="binding":
            if pattern.value in variants:
                if variants[pattern.value]:
                    raise UnsupportedFragment(
                        f"payload variant {pattern.value} requires explicit payload patterns"
                    )
                return
            state["types"][pattern.value]=shape_name
            state["terms"][pattern.value]=scrutinee
            return
        if pattern.kind!="variant" or pattern.value!=variant_name:
            raise UnsupportedFragment("match pattern does not identify the selected variant")
        fields=list(variants[variant_name].items())
        if len(pattern.children)!=len(fields):
            raise UnsupportedFragment(f"variant {variant_name} payload pattern arity mismatch")
        payloads=scrutinee["__payloads__"][variant_name]
        for child,(field_name,field_type) in zip(pattern.children,fields):
            value=payloads[field_name]
            if child.kind=="binding":
                if field_type in self.shapes and child.value in self.shapes[field_type]:
                    raise UnsupportedFragment("nested shape patterns are not yet supported by DSA")
                state["types"][child.value]=field_type
                state["terms"][child.value]=value
                names=self._symbol_names(value,self.vars) if value is not None else []
                if names:
                    case["payload_symbols"][child.value]=names
            elif child.kind in ("number","bool"):
                expected=self.translate(child,state["types"],field_type,state["terms"],state["old"])
                if value is None:
                    raise UnsupportedFragment(f"payload {variant_name}.{field_name} is opaque")
                state["branch_constraints"].append(
                    self.backend.mk_eq(self.ctx,value,expected)
                )
            elif child.kind=="text":
                raise UnsupportedFragment("Text payload pattern literals are outside the DSA SMT fragment")
            else:
                raise UnsupportedFragment("nested or unsupported payload pattern is outside the DSA match fragment")

    def _execute_linear_stmt(self,stmt,state,division_sites,inside_arm=False,index_sites=None):
        types=state["types"]; terms=state["terms"]
        old=state["old"]
        def collect(expr, branch_constraints=None):
            constraints=list(
                state["branch_constraints"] if branch_constraints is None else branch_constraints
            )
            if expr.kind=="ite":
                condition=self.translate(
                    expr.children[0],types,"Bool",terms,old
                )
                collect(expr.children[0],constraints)
                collect(expr.children[1],constraints+[condition])
                collect(
                    expr.children[2],
                    constraints+[self.backend.mk_not(self.ctx,condition)],
                )
                return
            if expr.kind=="binary" and expr.value in ("/","%"):
                division_sites.append((
                    expr.children[1],dict(types),dict(terms),
                    constraints,state["case"]
                ))
            if expr.kind=="call" and len(expr.children)==2:
                target_type=self.expr_type(expr.children[0],types,"Int")
                if target_type.startswith("List<"):
                    if index_sites is None:
                        raise UnsupportedFragment("list indexing inside this control-flow fragment is not yet supported")
                    index_sites.append((
                        expr.children[0],expr.children[1],dict(types),dict(terms),
                        constraints,state["case"]
                    ))
            for child in expr.children:
                collect(child,constraints)
        if stmt.kind=="hold":
            if stmt.name in terms:
                raise UnsupportedFragment(f"duplicate symbolic binding {stmt.name}")
            local_type=str(stmt.type) if stmt.type else self.expr_type(stmt.expr,types,"Int")
            if not local_type or local_type=="Unknown":
                raise UnsupportedFragment(f"cannot infer symbolic type for hold {stmt.name}")
            if (
                local_type not in self.forms and local_type not in self.shapes
                and not local_type.startswith("List<")
            ):
                self.sort_for(local_type)
            collect(stmt.expr)
            value=self.translate(stmt.expr,types,local_type,terms,old)
            types[stmt.name]=local_type
            terms[stmt.name]=value
            state["mutable"].add(stmt.name)
            return
        if stmt.kind=="assign":
            if stmt.name not in state["mutable"] or stmt.name not in terms:
                raise UnsupportedFragment(
                    f"assignment target {stmt.name} is not a mutable local in the supported DSA fragment"
                )
            local_type=types[stmt.name]
            collect(stmt.expr)
            terms[stmt.name]=self.translate(
                stmt.expr,types,local_type,terms,old
            )
            return
        if stmt.kind=="give":
            if inside_arm:
                raise UnsupportedFragment("give inside match arm is outside the bounded DSA match fragment")
            collect(stmt.expr)
            state["body_value"]=self.translate(
                stmt.expr,types,str(self.act.return_type),terms,old
            )
            return
        if stmt.kind in ("match","loop","iter","flow_expr"):
            if stmt.kind=="match":
                raise UnsupportedFragment("nested match is outside the bounded DSA match fragment")
            raise UnsupportedFragment(
                "control flow fragment (loop/iter/match/flow) not yet supported in DSA v0.1"
            )
        if stmt.kind=="expr" and stmt.expr is not None:
            collect(stmt.expr)
            self.translate(stmt.expr,types,"Int",terms,old)
            return
        raise UnsupportedFragment(
            f"statement {stmt.kind} is outside the bounded DSA match fragment"
        )


    @staticmethod
    def _expr_names(expr):
        return {
            node.value for node in SMTEncoder._walk_expr(expr)
            if node.kind in ("ident","old") and isinstance(node.value,str)
        }

    def _check_loop_goal(self,assumptions,expression,types,terms,old,variables):
        goal=self.translate(expression,types,"Bool",terms,old)
        solver=self.backend.mk_solver(self.ctx)
        self.backend.solver_inc(self.ctx,solver)
        try:
            self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
            return self.backend.check(
                self.ctx,solver,assumptions+self.text_order_constraints,self.backend.mk_not(self.ctx,goal),variables
            )
        finally:
            self.backend.solver_dec(self.ctx,solver)

    @staticmethod
    def _loop_guard_parts(expression,counter):
        if expression is None or expression.kind!="binary" or expression.value not in ("<","<=",">",">="):
            return None
        left,right=expression.children
        if left.kind=="ident" and left.value==counter and right.kind=="number":
            return expression.value,right.value
        if right.kind=="ident" and right.value==counter and left.kind=="number":
            invert={"<":">", "<=":">=", ">":"<", ">=":"<="}
            return invert[expression.value],left.value
        return None

    @staticmethod
    def _loop_step(stmt,counter):
        if stmt.kind!="assign" or stmt.name!=counter or stmt.expr is None:
            return None
        expr=stmt.expr
        if expr.kind!="binary" or expr.value not in ("+","-"):
            return None
        left,right=expr.children
        if expr.value=="+":
            if left.kind=="ident" and left.value==counter and right.kind=="number":
                return right.value
            if right.kind=="ident" and right.value==counter and left.kind=="number":
                return left.value
        elif left.kind=="ident" and left.value==counter and right.kind=="number":
            return -right.value
        return None

    def _static_loop_trip_count(self,loop,prefix,state):
        candidates=[]
        for node in self._walk_expr(loop.expr):
            if node.kind=="ident":
                parts=self._loop_guard_parts(loop.expr,node.value)
                if parts is not None:
                    candidates.append((node.value,parts))
        if len(candidates)!=1:
            return None
        counter,(op,bound)=candidates[0]
        if state["types"].get(counter)!="Int":
            return None
        initializers=[
            stmt for stmt in prefix
            if stmt.kind=="hold" and stmt.name==counter
        ]
        if len(initializers)!=1 or initializers[0].expr is None or initializers[0].expr.kind!="number":
            return None
        initializer=initializers[0]
        if any(stmt.kind=="assign" and stmt.name==counter for stmt in prefix):
            return None
        updates=[
            stmt for stmt in loop.body
            if stmt.kind=="assign" and stmt.name==counter
        ]
        if len(updates)!=1:
            return None
        step=self._loop_step(updates[0],counter)
        if step is None:
            return None
        if any(stmt.kind not in ("hold","assign","expr") for stmt in loop.body):
            return None
        if (op in ("<","<=") and step<=0) or (op in (">",">=") and step>=0):
            return None
        current=initializer.expr.value
        def condition(value):
            return {
                "<":value<bound, "<=":value<=bound,
                ">":value>bound, ">=":value>=bound,
            }[op]
        count=0
        while condition(current):
            if count==8:
                return None
            count+=1
            current+=step
        return counter,count

    def _verify_loop_fragment(
        self,loop,prefix,suffix,state,asks,typed_inputs,division_sites,
        realm,tier,essence
    ):
        for expr in list(asks)+[loop.expr]+list(self.act.vows):
            if self._contains_division(expr):
                raise UnsupportedFragment(
                    "division/modulo in loop verification is outside the supported loop fragment"
                )
        for stmt in prefix+suffix+loop.body:
            if stmt.expr is not None and self._contains_division(stmt.expr):
                raise UnsupportedFragment(
                    "division/modulo in loop verification is outside the supported loop fragment"
                )

        for stmt in prefix:
            if stmt.kind in ("loop","iter","match","flow_expr","proof"):
                raise UnsupportedFragment(
                    "control flow adjacent to a verified loop is outside the supported loop fragment"
                )
            self._execute_linear_stmt(stmt,state,division_sites)
            if state["body_value"] is not None:
                raise UnsupportedFragment("give before the loop is outside the supported loop fragment")

        outer_names=set(state["types"])
        invariant_stmt=loop.body[0] if loop.body and loop.body[0].kind=="proof" else None
        if invariant_stmt is not None:
            invariants=[item.expr for item in invariant_stmt.body if item.kind=="assert"]
            if not invariants or len(invariants)!=len(invariant_stmt.body):
                raise UnsupportedFragment("loop invariant proof block must contain at least one assert")
            if any(self._contains_division(expr) for expr in invariants):
                raise UnsupportedFragment(
                    "division/modulo in loop invariants is outside the supported loop fragment"
                )
            if any(stmt.kind=="proof" for stmt in loop.body[1:]):
                raise UnsupportedFragment("only the first loop-body proof block is treated as the invariant")
            body_stmts=loop.body[1:]
            if any(stmt.kind not in ("hold","assign","expr") for stmt in body_stmts):
                raise UnsupportedFragment(
                    "loop invariant fragment supports only straight-line hold/assign/expr statements"
                )
            changed={
                stmt.name for stmt in body_stmts
                if stmt.kind=="assign" and stmt.name in outer_names
            }
            for name in changed:
                if name not in state["mutable"]:
                    raise UnsupportedFragment(
                        f"loop writes non-mutable outer binding {name}"
                    )
            stable_asks=[
                ask for ask in asks
                if not (self._expr_names(ask) & changed)
            ]

            proof_obligations=[]
            for invariant in invariants:
                entry_ask_assumptions=[
                    self.translate(
                        ask,state["types"],"Bool",state["terms"],state["old"]
                    )
                    for ask in asks
                ]
                verdict,counterexample,version=self._check_loop_goal(
                    entry_ask_assumptions+state["branch_constraints"],invariant,
                    state["types"],state["terms"],state["old"],typed_inputs
                )
                proof_obligations.append({
                    "phase":"initiation","expression":str_expr(invariant),
                    "verdict":verdict,"counter_example":counterexample or None,
                })
                if verdict!="PROVEN":
                    report=VerificationReport(
                        verdict,self.act.name,realm,tier,
                        obligation="loop invariant initiation",
                        counter_example=counterexample or {
                            "phase":"initiation","invariant":str_expr(invariant)
                        },
                        explanation=(
                            "loop invariant initiation failed; the invariant is not established "
                            "from the act preconditions and state at loop entry"
                            if verdict=="BREACH" else
                            "loop invariant initiation is UNKNOWN; fail-closed"
                        ),
                        suggestion="perbaiki invariant agar terbukti sebelum iterasi pertama",
                        essence=essence,solver=version,
                    )
                    report.proof_mode="INVARIANT"
                    report.proof_scope="partial-correctness"
                    report.proof_obligations=proof_obligations
                    return None,None,report

            head_state={
                "types":dict(state["types"]),"terms":dict(state["terms"]),
                "mutable":set(state["mutable"]),"old":dict(state["old"]),
                "branch_constraints":list(state["branch_constraints"]),
                "case":None,"path_unknown":False,"body_value":None,
            }
            head_symbols=[]
            for name in sorted(changed):
                typ=head_state["types"][name]
                value=self.symbolic_value(f"loop_head.{name}",typ,strict=True)
                head_state["terms"][name]=value
                head_symbols.extend(self.typed_symbols(f"loop_head.{name}",value))

            head_invariants=[
                self.translate(expr,head_state["types"],"Bool",head_state["terms"],head_state["old"])
                for expr in invariants
            ]
            condition=self.translate(
                loop.expr,head_state["types"],"Bool",head_state["terms"],head_state["old"]
            )
            stable_head_asks=[
                self.translate(ask,head_state["types"],"Bool",head_state["terms"],head_state["old"])
                for ask in stable_asks
            ]
            preservation_assumptions=(
                stable_head_asks+head_state["branch_constraints"]+head_invariants+[condition]
            )
            body_state={
                "types":dict(head_state["types"]),"terms":dict(head_state["terms"]),
                "mutable":set(head_state["mutable"]),"old":dict(head_state["old"]),
                "branch_constraints":list(head_state["branch_constraints"]),
                "case":None,"path_unknown":False,"body_value":None,
            }
            for stmt in body_stmts:
                self._execute_linear_stmt(stmt,body_state,division_sites)
                if body_state["body_value"] is not None:
                    raise UnsupportedFragment("give inside an invariant-verified loop is unsupported")

            body_state["types"]={key:value for key,value in body_state["types"].items() if key in outer_names}
            body_state["terms"]={key:value for key,value in body_state["terms"].items() if key in outer_names}
            body_state["mutable"]={key for key in body_state["mutable"] if key in outer_names}
            for invariant in invariants:
                verdict,counterexample,version=self._check_loop_goal(
                    preservation_assumptions,invariant,
                    body_state["types"],body_state["terms"],body_state["old"],
                    typed_inputs+head_symbols
                )
                proof_obligations.append({
                    "phase":"preservation","expression":str_expr(invariant),
                    "verdict":verdict,"counter_example":counterexample or None,
                })
                if verdict!="PROVEN":
                    report=VerificationReport(
                        verdict,self.act.name,realm,tier,
                        obligation="loop invariant preservation",
                        counter_example=counterexample or None,
                        explanation=(
                            "loop invariant preservation failed; one loop iteration can leave "
                            "the asserted invariant"
                            if verdict=="BREACH" else
                            "loop invariant preservation is UNKNOWN; fail-closed"
                        ),
                        suggestion="perbaiki invariant atau body agar invariant terjaga pada setiap iterasi",
                        essence=essence,solver=version,
                    )
                    report.proof_mode="INVARIANT"
                    report.proof_scope="partial-correctness"
                    report.proof_obligations=proof_obligations
                    return None,None,report

            exit_state={
                "types":dict(state["types"]),"terms":dict(state["terms"]),
                "mutable":set(state["mutable"]),"old":dict(state["old"]),
                "branch_constraints":list(state["branch_constraints"]),
                "case":None,"path_unknown":False,"body_value":None,
                "loop_exit_invariant":True,
            }
            exit_symbols=[]
            for name in sorted(changed):
                typ=exit_state["types"][name]
                value=self.symbolic_value(f"loop_exit.{name}",typ,strict=True)
                exit_state["terms"][name]=value
                exit_symbols.extend(self.typed_symbols(f"loop_exit.{name}",value))
            exit_invariants=[
                self.translate(expr,exit_state["types"],"Bool",exit_state["terms"],exit_state["old"])
                for expr in invariants
            ]
            exit_condition=self.translate(
                loop.expr,exit_state["types"],"Bool",exit_state["terms"],exit_state["old"]
            )
            stable_exit_asks=[
                self.translate(ask,exit_state["types"],"Bool",exit_state["terms"],exit_state["old"])
                for ask in stable_asks
            ]
            exit_state["branch_constraints"].extend(
                stable_exit_asks+exit_invariants+[self.backend.mk_not(self.ctx,exit_condition)]
            )
            typed_inputs.extend(exit_symbols)
            metadata={
                "proof_mode":"INVARIANT",
                "proof_scope":"partial-correctness",
                "proof_obligations":proof_obligations,
            }
        else:
            static_bound=self._static_loop_trip_count(loop,prefix,state)
            if static_bound is None:
                raise UnsupportedFragment(
                    "control flow fragment (loop/iter/match): loop requires a first-statement "
                    "invariant proof block or a statically determined trip count of at most 8"
                )
            counter,count=static_bound
            if any(stmt.kind not in ("hold","assign","expr") for stmt in loop.body):
                raise UnsupportedFragment(
                    "bounded loop unrolling supports only straight-line hold/assign/expr statements"
                )
            if any(stmt.kind=="assign" and stmt.name not in state["mutable"] for stmt in loop.body):
                raise UnsupportedFragment("bounded loop writes outside its mutable symbolic state")
            outer_names=set(state["types"])
            for _ in range(count):
                iteration_state={
                    "types":dict(state["types"]),"terms":dict(state["terms"]),
                    "mutable":set(state["mutable"]),"old":dict(state["old"]),
                    "branch_constraints":list(state["branch_constraints"]),
                    "case":None,"path_unknown":False,"body_value":None,
                }
                for stmt in loop.body:
                    self._execute_linear_stmt(stmt,iteration_state,division_sites)
                    if iteration_state["body_value"] is not None:
                        raise UnsupportedFragment("give inside bounded loop unrolling is unsupported")
                state["types"]={key:value for key,value in iteration_state["types"].items() if key in outer_names}
                state["terms"]={key:value for key,value in iteration_state["terms"].items() if key in outer_names}
                state["mutable"]={key for key in iteration_state["mutable"] if key in outer_names}
            metadata={
                "proof_mode":f"BOUNDED={count}",
                "proof_scope":"bounded-execution",
                "proof_obligations":[{
                    "phase":"bounded_execution","verdict":"PROVEN",
                    "iterations":count,
                    "claim":f"exact static execution unrolled for {count} iteration(s); not an unbounded proof",
                }],
            }
            exit_state=state

        target_state=exit_state
        for stmt in suffix:
            if stmt.kind in ("loop","iter","match","flow_expr","proof"):
                raise UnsupportedFragment(
                    "control flow after a verified loop is outside the supported loop fragment"
                )
            self._execute_linear_stmt(stmt,target_state,division_sites)
            if target_state["body_value"] is not None:
                break
        target_state["loop_exit_invariant"]=(metadata["proof_scope"]=="partial-correctness")
        return target_state,metadata,None

    def verify(self,realm,tier,essence=None):
        # Symbolic execution is path-sensitive for one top-level match over a
        # closed shape. Loops, nested matches and other control flow fail closed.
        type_env={p.name:str(p.type) for p in self.act.params}
        initial_terms={
            p.name:self.symbolic_value(p.name,str(p.type),strict=False)
            for p in self.act.params
        }
        typed_inputs=[]
        for parameter in self.act.params:
            typed_inputs.extend(
                self.typed_symbols(parameter.name,initial_terms[parameter.name])
            )

        def contains_list_index(expression):
            for node in self._walk_expr(expression):
                if node.kind=="call" and len(node.children)==2:
                    if self.expr_type(node.children[0],type_env,"Int").startswith("List<"):
                        return True
            return False

        domain_constraints=list(self.list_domain_constraints)
        assumptions=domain_constraints+[
            self.translate(e,type_env,"Bool",initial_terms,initial_terms)
            for e in self.act.asks
        ]
        safety_asks=domain_constraints+[
            self.translate(e,type_env,"Bool",initial_terms,initial_terms)
            for e in self.act.asks
            if not self._contains_division(e) and not contains_list_index(e)
        ]
        division_sites=[]
        index_sites=[]
        for ask in self.act.asks:
            for node in self._walk_expr(ask):
                if node.kind=="binary" and node.value in ("/","%"):
                    division_sites.append((
                        node.children[1],dict(type_env),dict(initial_terms),[],None
                    ))
                if node.kind=="call" and len(node.children)==2:
                    if self.expr_type(node.children[0],type_env,"Int").startswith("List<"):
                        index_sites.append((
                            node.children[0],node.children[1],dict(type_env),
                            dict(initial_terms),[],None
                        ))
        for ask in self.act.asks:
            for node in self._walk_expr(ask):
                if node.kind=="binary" and node.value in ("/","%"):
                    division_sites.append((
                        node.children[1],dict(type_env),dict(initial_terms),[],None
                    ))

        paths=[{
            "types":dict(type_env),
            "terms":dict(initial_terms),
            "mutable":set(),
            "old":dict(initial_terms),
            "branch_constraints":[],
            "case":None,
            "path_unknown":False,
            "body_value":None,
        }]
        loop_meta=None
        loop_positions=[index for index,stmt in enumerate(self.act.body) if stmt.kind=="loop"]
        if loop_positions:
            if len(loop_positions)!=1:
                raise UnsupportedFragment("multiple loops are outside the supported DSA loop fragment")
            loop_index=loop_positions[0]
            loop_state,loop_meta,loop_report=self._verify_loop_fragment(
                self.act.body[loop_index],self.act.body[:loop_index],
                self.act.body[loop_index+1:],paths[0],self.act.asks,
                typed_inputs,division_sites,realm,tier,essence
            )
            if loop_report is not None:
                return loop_report
            paths=[loop_state]
        match_count=0
        for stmt in ([] if loop_positions else self.act.body):
            if stmt.kind=="match":
                match_count+=1
                if match_count>1:
                    raise UnsupportedFragment("multiple match statements are outside the bounded DSA match fragment")
                expanded=[]
                for source_state in paths:
                    for node in self._walk_expr(stmt.expr):
                        if node.kind=="binary" and node.value in ("/","%"):
                            division_sites.append((
                                node.children[1],dict(source_state["types"]),
                                dict(source_state["terms"]),
                                list(source_state["branch_constraints"]),source_state["case"]
                            ))
                    shape_name=self.expr_type(stmt.expr,source_state["types"],"Int")
                    if shape_name not in self.shapes:
                        raise UnsupportedFragment("DSA match requires a closed shape scrutinee")
                    scrutinee=self.translate(
                        stmt.expr,source_state["types"],shape_name,
                        source_state["terms"],source_state["old"]
                    )
                    if not isinstance(scrutinee,dict) or scrutinee.get("__shape__")!=shape_name:
                        raise UnsupportedFragment("match scrutinee has no symbolic closed-shape representation")
                    for variant_name,fields in self.shapes[shape_name].items():
                        selected=self._select_match_arm(stmt.arms,shape_name,variant_name)
                        if selected is None:
                            raise UnsupportedFragment(
                                f"non-exhaustive DSA match for {shape_name}; missing {variant_name}"
                            )
                        pattern,arm=selected
                        tag=self.num(self.variant_indices[shape_name][variant_name],"Int")
                        tag_constraint=self.backend.mk_eq(self.ctx,scrutinee["__tag__"],tag)
                        branch_constraints=list(source_state["branch_constraints"])
                        branch_constraints.append(tag_constraint)
                        feasible=self._path_feasibility(safety_asks+branch_constraints)
                        if feasible=="UNSAT":
                            continue
                        branch={
                            "types":dict(source_state["types"]),
                            "terms":dict(source_state["terms"]),
                            "mutable":set(source_state["mutable"]),
                            "old":dict(source_state["old"]),
                            "branch_constraints":branch_constraints,
                            "case":{
                                "shape":shape_name,"variant":variant_name,
                                "payload_symbols":{},
                            },
                            "path_unknown":(
                                source_state["path_unknown"] or feasible=="UNKNOWN"
                            ),
                            "body_value":None,
                        }
                        outer_names=set(branch["types"])
                        self._bind_match_pattern(
                            pattern,shape_name,variant_name,scrutinee,branch,branch["case"]
                        )
                        if isinstance(arm,list):
                            for arm_stmt in arm:
                                self._execute_linear_stmt(
                                    arm_stmt,branch,division_sites,inside_arm=True,
                                    index_sites=index_sites
                                )
                        elif isinstance(arm,Expr):
                            for node in self._walk_expr(arm):
                                if node.kind=="binary" and node.value in ("/","%"):
                                    division_sites.append((
                                        node.children[1],dict(branch["types"]),
                                        dict(branch["terms"]),
                                        list(branch["branch_constraints"]),branch["case"]
                                    ))
                            self.translate(
                                arm,branch["types"],"Int",branch["terms"],branch["old"]
                            )
                        else:
                            raise UnsupportedFragment("match arm body is outside the DSA fragment")
                        # Match-arm bindings are local; only writes to existing
                        # bindings survive, matching interpreter write-back behavior.
                        branch["types"]={k:v for k,v in branch["types"].items() if k in outer_names}
                        branch["terms"]={k:v for k,v in branch["terms"].items() if k in outer_names}
                        branch["mutable"]={
                            name for name in branch["mutable"] if name in outer_names
                        }
                        expanded.append(branch)
                paths=expanded
                if not paths:
                    raise UnsupportedFragment("match has no feasible symbolic variant path")
                continue

            for state in paths:
                self._execute_linear_stmt(
                    stmt,state,division_sites,index_sites=index_sites
                )
            if stmt.kind=="give":
                break

        if not paths or any(state["body_value"] is None for state in paths):
            raise UnsupportedFragment("no reachable give in the supported straight-line/match DSA fragment")

        if (
            str(self.act.return_type).startswith("List<")
            and str(self.act.return_type)!="List<Int>"
        ):
            raise UnsupportedFragment(
                f"symbolic {self.act.return_type} return is outside the F2-B List<Int> fragment"
            )
        result_domain_start=len(self.list_domain_constraints)
        result=self.symbolic_value("result",str(self.act.return_type),strict=True)
        result_domain_constraints=self.list_domain_constraints[result_domain_start:]
        result_symbols=self.typed_symbols("result",result)
        for state in paths:
            final_types=dict(state["types"])
            final_types["result"]=str(self.act.return_type)
            final_terms=dict(state["terms"])
            final_terms["result"]=result
            def collect_vow_sites(expr, branch_constraints):
                constraints=list(branch_constraints)
                if expr.kind=="ite":
                    condition=self.translate(
                        expr.children[0],final_types,"Bool",final_terms,state["old"]
                    )
                    collect_vow_sites(expr.children[0],constraints)
                    collect_vow_sites(expr.children[1],constraints+[condition])
                    collect_vow_sites(
                        expr.children[2],
                        constraints+[self.backend.mk_not(self.ctx,condition)],
                    )
                    return
                if expr.kind=="binary" and expr.value in ("/","%"):
                    division_sites.append((
                        expr.children[1],dict(final_types),dict(final_terms),
                        constraints,state["case"]
                    ))
                if expr.kind=="call" and len(expr.children)==2:
                    if self.expr_type(expr.children[0],final_types,"Int").startswith("List<"):
                        index_sites.append((
                            expr.children[0],expr.children[1],dict(final_types),
                            dict(final_terms),constraints,state["case"]
                        ))
                for child in expr.children:
                    collect_vow_sites(child,constraints)

            for vow in self.act.vows:
                collect_vow_sites(vow,state["branch_constraints"])

        # Safety checks use asks that do not themselves contain division,
        # plus the match-path assumptions for the operation being checked.
        for denominator,site_types,site_terms,branch_constraints,case in division_sites:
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
                safe,cx,version=self.backend.check(
                    self.ctx,solver,safety_asks+branch_constraints+self.text_order_constraints,is_zero,typed_inputs
                )
            finally:
                self.backend.solver_dec(self.ctx,solver)
            if safe=="BREACH":
                cx=self._case_counterexample(cx,case)
                return VerificationReport(
                    "BREACH",self.act.name,realm,tier,
                    "division/modulo divisor != 0",cx,
                    "ask tidak menjamin pembagi/modulus bukan nol",
                    "tambahkan ask yang membuktikan pembagi != 0",essence,version,
                    counter_examples=[cx]
                )
            if safe=="UNKNOWN":
                return VerificationReport(
                    "UNKNOWN",self.act.name,realm,tier,
                    "division/modulo divisor != 0",None,
                    "solver tidak dapat membuktikan pembagi bukan nol",None,essence,version
                )

        # Every symbolic List access has its own safety obligation. It is not
        # enough for the postcondition to hold under Z3's total array-select semantics.
        for collection_expr,index_expr,site_types,site_terms,branch_constraints,case in index_sites:
            collection_type=self.expr_type(collection_expr,site_types,"Int")
            if collection_type!="List<Int>":
                raise UnsupportedFragment(
                    f"symbolic indexing of {collection_type} is outside the F2-B proof fragment"
                )
            collection=self.translate(
                collection_expr,site_types,collection_type,site_terms,initial_terms
            )
            if not isinstance(collection,dict) or "__list__" not in collection:
                raise UnsupportedFragment("list expression has no symbolic List representation")
            index_type=self.expr_type(index_expr,site_types,"Int")
            if index_type!="Int":
                raise UnsupportedFragment("F2-B symbolic list indices must have type Int")
            index=self.translate(index_expr,site_types,"Int",site_terms,initial_terms)
            zero=self.num(0,"Int")
            lower=self.backend.mk_ge(self.ctx,index,zero)
            upper=self.backend.mk_lt(self.ctx,index,collection["__len__"])
            in_bounds=self.args(self.backend.mk_and,[lower,upper])
            out_of_bounds=self.backend.mk_not(self.ctx,in_bounds)
            solver=self.backend.mk_solver(self.ctx); self.backend.solver_inc(self.ctx,solver)
            try:
                self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
                safe,cx,version=self.backend.check(
                    self.ctx,solver,safety_asks+branch_constraints+self.text_order_constraints,out_of_bounds,typed_inputs
                )
            finally:
                self.backend.solver_dec(self.ctx,solver)
            if safe=="BREACH":
                cx=self._case_counterexample(cx,case)
                if collection_expr.kind=="ident":
                    cx["list_parameter"]=collection_expr.value
                    cx["list_length"]=cx.get(f"{collection_expr.value}__len")
                if index_expr.kind=="ident":
                    cx["index_parameter"]=index_expr.value
                    cx["index"]=cx.get(index_expr.value)
                return VerificationReport(
                    "BREACH",self.act.name,realm,tier,
                    "0 <= list index < list length",cx,
                    "ask tidak menjamin indeks List berada dalam batas runtime",
                    "tambahkan ask yang membuktikan 0 <= index && index < list.len",
                    essence,version,counter_examples=[cx]
                )
            if safe=="UNKNOWN":
                return VerificationReport(
                    "UNKNOWN",self.act.name,realm,tier,
                    "0 <= list index < list length",None,
                    "solver tidak dapat membuktikan keamanan indeks List",None,essence,version
                )

        def record_equalities(left,right,path="result"):
            if (
                isinstance(left,dict) and "__list__" in left
            ) or (
                isinstance(right,dict) and "__list__" in right
            ):
                if (
                    not isinstance(left,dict) or not isinstance(right,dict)
                    or left.get("__list__")!="List<Int>"
                    or right.get("__list__")!="List<Int>"
                ):
                    raise UnsupportedFragment(f"List type mismatch at {path}")
                return [
                    self.backend.mk_eq(self.ctx,left["__len__"],right["__len__"]),
                    self.backend.mk_eq(self.ctx,left["__data__"],right["__data__"]),
                ]
            if (
                isinstance(left,dict) and "__shape__" in left
            ) or (
                isinstance(right,dict) and "__shape__" in right
            ):
                if (
                    not isinstance(left,dict) or not isinstance(right,dict)
                    or left.get("__shape__")!=right.get("__shape__")
                ):
                    raise UnsupportedFragment(f"shape mismatch at {path}")
                terms=[self.backend.mk_eq(self.ctx,left["__tag__"],right["__tag__"])]
                for variant_name,fields in self.shapes[left["__shape__"]].items():
                    for field_name in fields:
                        a=left["__payloads__"][variant_name][field_name]
                        b=right["__payloads__"][variant_name][field_name]
                        if a is None and b is None:
                            continue
                        if a is None or b is None:
                            raise UnsupportedFragment(
                                f"opaque shape payload at {path}.{variant_name}.{field_name}"
                            )
                        terms.extend(record_equalities(
                            a,b,f"{path}.{variant_name}.{field_name}"
                        ))
                return terms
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

        def decorate_loop_report(report):
            if loop_meta is not None:
                report.proof_mode=loop_meta["proof_mode"]
                report.proof_scope=loop_meta["proof_scope"]
                report.proof_obligations=(
                    list(loop_meta["proof_obligations"])
                    +list(loop_meta.get("postcondition_obligations",[]))
                )
                if report.verdict=="PROVEN" and loop_meta["proof_scope"]=="partial-correctness":
                    report.explanation=(
                        "loop invariant initiation, preservation, and postcondition are PROVEN; "
                        "termination is not proven (partial correctness)"
                    )
                elif report.verdict=="PROVEN" and loop_meta["proof_scope"]=="bounded-execution":
                    report.explanation=(
                        f"postcondition PROVEN after exact static loop unrolling {loop_meta['proof_mode']}; "
                        "this is not an unbounded proof"
                    )
            return report

        if not self.act.vows:
            return decorate_loop_report(VerificationReport(
                "UNKNOWN",self.act.name,realm,tier,
                explanation="act has no vow",essence=essence,
                solver=self.backend.version().decode()
            ))

        counter_examples=[]
        unknown_cases=[]
        all_versions=set()
        if loop_meta is not None:
            loop_meta["postcondition_obligations"]=[]
        for state in paths:
            final_types=dict(state["types"])
            final_types["result"]=str(self.act.return_type)
            final_terms=dict(state["terms"])
            final_terms["result"]=result
            equality_terms=record_equalities(result,state["body_value"])
            path_assumptions=(
                ([] if state.get("loop_exit_invariant") else assumptions)
                +result_domain_constraints
                +state["branch_constraints"]+equality_terms
            )
            if state["path_unknown"]:
                unknown_cases.append(state["case"])
            for vow in self.act.vows:
                goal=self.translate(
                    vow,final_types,"Bool",final_terms,initial_terms
                )
                not_goal=self.backend.mk_not(self.ctx,goal)
                solver=self.backend.mk_solver(self.ctx); self.backend.solver_inc(self.ctx,solver)
                try:
                    self.backend.set_timeout(self.ctx,solver,self.timeout_ms)
                    verdict,cx,version=self.backend.check(
                        self.ctx,solver,path_assumptions+self.text_order_constraints,not_goal,
                        typed_inputs+result_symbols
                    )
                finally:
                    self.backend.solver_dec(self.ctx,solver)
                all_versions.add(version)
                if loop_meta is not None:
                    loop_meta["postcondition_obligations"].append({
                        "phase":"postcondition","expression":str_expr(vow),
                        "verdict":verdict,"counter_example":cx or None,
                    })
                if verdict=="BREACH":
                    if self._has_unconstrained_text_symbol():
                        # Seq(BitVec(8)) includes non-UTF-8 byte strings. Until the
                        # verifier constrains symbolic inputs to valid UTF-8, a model
                        # for an unconstrained Text parameter is not a valid witness.
                        unknown_cases.append(state["case"])
                        continue
                    counter_examples.append(self._decorate_text_counterexample(
                        self._case_counterexample(cx,state["case"])
                    ))
                elif verdict=="UNKNOWN":
                    unknown_cases.append(state["case"])

        if counter_examples:
            first=counter_examples[0]
            variant_labels=[
                f"{item['shape']}.{item['variant']}"
                for item in counter_examples
                if item.get("shape") and item.get("variant")
            ]
            explanation="counter-example melanggar vow"
            if variant_labels:
                explanation += " pada varian " + ", ".join(variant_labels)
            return decorate_loop_report(VerificationReport(
                "BREACH",self.act.name,realm,tier,
                obligation="one or more execution paths violate a vow",
                counter_example=first,
                explanation=explanation,
                suggestion="periksa kontrak dan jalur hasil yang disebut",
                essence=essence,solver=",".join(sorted(all_versions)),
                counter_examples=counter_examples
            ))
        if unknown_cases:
            labels=[
                f"{item.get('shape')}.{item.get('variant')}" if item else "unknown path"
                for item in unknown_cases
            ]
            return decorate_loop_report(VerificationReport(
                "UNKNOWN",self.act.name,realm,tier,
                explanation=(
                    "satu atau lebih kewajiban belum dapat dibuktikan pada jalur eksekusi: "
                    + ", ".join(labels)
                ),
                essence=essence,solver=",".join(sorted(all_versions))
            ))
        return decorate_loop_report(VerificationReport(
            "PROVEN",self.act.name,realm,tier,
            explanation=(
                f"semua vow terbukti pada {len(paths)} jalur match "
                "dengan case-split per varian"
            ),
            essence=essence,solver=self.backend.version().decode()
        ))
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

def verify_act(program,act,tier=2,essence=None,_validated=False,export_query=False):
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
        enc=SMTEncoder(
            act,{s.name:s.value for s in program.seals},
            timeout_ms=timeout_ms,forms=program.forms,shapes=program.shapes,
            acts=program.acts,capture_queries=export_query
        )
        try:
            report=enc.verify(program.realm,tier,essence)
            if export_query:
                try:
                    report.smt2=enc.backend.export_counterexample_query(enc.ctx)
                except Exception:
                    # Query serialization is optional evidence in development.
                    # Strict native builds enforce coverage at manifest creation;
                    # do not rewrite the DSA solver's actual verdict here.
                    report.smt2=None
            if report.smt2 is not None:
                report.solver_settings={
                    "engine":"Z3","timeout_ms":timeout_ms,
                    "expected":"UNSAT","dsa_semantics":DSA_SEMANTICS,
                    "solver_version":enc.backend.version().decode("utf-8","replace"),
                    "format":"SMT-LIB2",
                }
        finally: enc.close()
        report.timeout_ms=timeout_ms
        if report.verdict=="PROVEN" and act.proof_bounds:
            report.verdict="UNKNOWN"
            report.explanation="pact terbukti pada fragmen DSA, tetapi proof bounds belum didukung; batas statis tidak diklaim"
        if report.solver_settings is not None:
            report.solver_settings["producer_verdict"]=report.verdict
    except (SolverUnavailable,UnsupportedFragment,AttributeError,TypeError,ValueError) as exc:
        report=VerificationReport("UNKNOWN",act.name,program.realm,tier,explanation=str(exc),essence=essence,solver="unavailable-or-unsupported")
    report.elapsed_ms=round((time.perf_counter()-start)*1000)
    return report

def verify_program(program,tier=2,essences=None,export_queries=False):
    from src.checker.checker import check
    validation=check(program)
    if validation.errors:
        return [VerificationReport("UNKNOWN",a.name,program.realm,tier,
            explanation="type-check failed before DSA: "+"; ".join(validation.errors),
            essence=(essences or {}).get(a.name),solver="checker-gate") for a in program.acts]
    return [verify_act(program,a,tier,(essences or {}).get(a.name),_validated=True,export_query=export_queries) for a in program.acts]
