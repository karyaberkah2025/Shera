from __future__ import annotations
from dataclasses import dataclass
from src.ast.nodes import *

BUILTIN_TYPE_NAMES = {"List", "Option", "Result"}
BUILTIN_VARIANT_NAMES = {"OptionNone", "OptionSome", "ResultOk", "ResultErr"}
BUILTIN_FUNCTION_NAMES = {"unwrap_or", "map", "byte_at", "slice", "text_from_byte", "empty_list", "empty_list_of", "push", "__shc_entry_path", "__shc_file_exists", "__shc_read_file"}
LIST_CAPACITY = 1024


def split_generic_type(type_name):
    if not isinstance(type_name, str) or "<" not in type_name or not type_name.endswith(">"):
        return None
    name, body = type_name.split("<", 1)
    body = body[:-1]
    args=[]; depth=0; start=0
    for index, char in enumerate(body):
        if char=="<": depth+=1
        elif char==">": depth-=1
        elif char=="," and depth==0:
            args.append(body[start:index].strip()); start=index+1
    args.append(body[start:].strip())
    return name, args


def builtin_variants(type_name):
    parsed=split_generic_type(type_name)
    if parsed is None:
        return None
    name,args=parsed
    if name=="Option" and len(args)==1:
        return {"OptionNone":{}, "OptionSome":{"value":args[0]}}
    if name=="Result" and len(args)==2:
        return {"ResultOk":{"value":args[0]}, "ResultErr":{"error":args[1]}}
    return None


class TypeCheckError(ValueError): pass

@dataclass
class CheckResult:
    errors: list[str]
    warnings: list[str]
    def ok(self): return not self.errors

PRIMITIVES={"Bool","Int","Int8","Int16","Int32","Int64","Text"}

def type_name(t): return str(t) if isinstance(t,TypeRef) else t

def compatible(a,b):
    if a==b or a=="Never": return True
    if a=="Unknown" or b=="Unknown": return False
    left=split_generic_type(a); right=split_generic_type(b)
    if left is None or right is None or left[0]!=right[0] or len(left[1])!=len(right[1]):
        return False
    return all(
        x=="Unknown" or y=="Unknown" or compatible(x,y)
        for x,y in zip(left[1],right[1])
    )

class Checker:
    def __init__(self,p:Program, policy=None):
        self.p=p; self.errors=[]; self.warnings=[]; self.forms={}; self.bonds={}; self.shapes={}; self.variant_owners={}; self.acts={}; self.seals={}
        self.capabilities=(policy or {}).get("capabilities", {})
        if not isinstance(self.capabilities, dict):
            self.error("E-CAP-001: policy capabilities must be an object")
            self.capabilities={}
        self.capability_bonds=set(self.capabilities)
        self.generic_traits={}
        self.generic_type_names=set()
    def error(self,msg): self.errors.append(msg)
    def _variants_for_type(self,type_name):
        variants=builtin_variants(type_name)
        return variants if variants is not None else self.shapes.get(type_name)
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
                if expr.kind=="binary": return expr.value in ("+","-","*") and all(total(child) for child in expr.children)
            elif typ=="Text":
                if expr.kind=="text": return True
                if expr.kind=="binary" and expr.value=="+": return all(total(child) for child in expr.children)
            elif typ=="Bool":
                if expr.kind=="bool": return True
                if expr.kind=="unary": return expr.value=="!" and total(expr.children[0])
                if expr.kind=="binary" and expr.value in ("&&","||"): return all(total(child) for child in expr.children)
            return False
        return total(callback.body[0].expr)
    def check(self):
        for f in self.p.forms:
            if f.name in BUILTIN_TYPE_NAMES:
                self.error(f"type name {f.name} is reserved for a built-in generic type")
            if f.name in self.forms:
                self.error(f"duplicate type declaration {f.name}")
            field_map={}
            for field in f.fields:
                if field.name in field_map:
                    self.error(f"form {f.name}: duplicate field {field.name}")
                else:
                    field_map[field.name]=str(field.type)
            self.forms.setdefault(f.name,field_map)
        for b in self.p.bonds:
            if b.name in BUILTIN_TYPE_NAMES:
                self.error(f"type name {b.name} is reserved for a built-in generic type")
            if b.name in self.bonds or b.name in self.forms:
                self.error(f"duplicate type declaration {b.name}")
            field_names=set()
            for field in b.fields:
                if field.name in field_names: self.error(f"bond {b.name}: duplicate field {field.name}")
                field_names.add(field.name)
            self.bonds.setdefault(b.name,{x.name:str(x.type) for x in b.fields})
        for shape in self.p.shapes:
            if shape.name in BUILTIN_TYPE_NAMES:
                self.error(f"type name {shape.name} is reserved for a built-in generic type")
            if shape.name in self.forms or shape.name in self.bonds or shape.name in self.shapes:
                self.error(f"duplicate type declaration {shape.name}")
            variants={}
            for variant_name, fields in shape.variants:
                if variant_name in variants:
                    self.error(f"shape {shape.name}: duplicate variant {variant_name}")
                    continue
                field_map={}
                for field in fields:
                    if field.name in field_map:
                        self.error(f"shape {shape.name}.{variant_name}: duplicate field {field.name}")
                    else:
                        field_map[field.name]=str(field.type)
                variants[variant_name]=field_map
                if variant_name in BUILTIN_VARIANT_NAMES:
                    self.error(
                        f"shape variant name {variant_name} is reserved for the built-in Option/Result types"
                    )
                    continue
                previous=self.variant_owners.get(variant_name)
                if previous is not None and previous!=shape.name:
                    self.error(f"duplicate shape variant name {variant_name} in {previous} and {shape.name}")
                else:
                    self.variant_owners[variant_name]=shape.name
            self.shapes.setdefault(shape.name,variants)
        for a in self.p.acts:
            if a.name in self.acts: self.error(f"duplicate act {a.name}")
            if a.name in self.variant_owners or a.name in BUILTIN_VARIANT_NAMES or a.name in BUILTIN_FUNCTION_NAMES:
                self.error(f"act {a.name} collides with a reserved or shape variant constructor")
            self.acts.setdefault(a.name,a)
        for s in self.p.seals:
            if s.name in self.seals:
                self.error(f"duplicate seal declaration {s.name}")
            if s.name in BUILTIN_VARIANT_NAMES or s.name in BUILTIN_FUNCTION_NAMES:
                self.error(f"seal {s.name} collides with a reserved Option/Result constructor or built-in function")
            self.seals.setdefault(s.name,str(s.type))
        type_names=set(self.forms)|set(self.bonds)|set(self.shapes)
        for variant_name,owner in self.variant_owners.items():
            if variant_name in type_names:
                self.error(
                    f"shape variant constructor {variant_name} collides with a type declaration"
                )
            if variant_name in self.seals:
                self.error(
                    f"shape variant constructor {variant_name} collides with a seal"
                )
        # Validate declarations after every local type namespace has been collected.
        for form in self.p.forms:
            for field in form.fields:
                self._validate_type(field.type,f"form {form.name}.{field.name}")
        for bond in self.p.bonds:
            for field in bond.fields:
                self._validate_type(field.type,f"bond {bond.name}.{field.name}")
        for shape in self.p.shapes:
            for variant_name,fields in shape.variants:
                for field in fields:
                    self._validate_type(field.type,f"shape {shape.name}.{variant_name}.{field.name}")
        for seal in self.p.seals:
            self._validate_type(seal.type,f"seal {seal.name}")
        # Linear resources cannot be hidden inside aggregates or generic
        # containers in v0.1.1: the ownership checker tracks direct bond bindings.
        for declaration in [*self.p.forms,*self.p.bonds]:
            for field in declaration.fields:
                if self._type_carries_bond(field.type):
                    self.error(
                        f"{declaration.name}.{field.name}: aggregate fields cannot embed bond resources in v0.1.1"
                    )
        for shape in self.p.shapes:
            for variant_name,fields in shape.variants:
                for field in fields:
                    if self._type_carries_bond(field.type):
                        self.error(
                            f"{shape.name}.{variant_name}.{field.name}: shape payloads cannot embed bond resources in v0.1.1"
                        )
        for s in self.p.seals:
            inferred=self.infer(s.value,{})
            if inferred and not compatible(inferred,str(s.type)): self.error(f"seal {s.name}: expected {s.type}, got {inferred}")
        for capability_type, declaration in self.capabilities.items():
            if not isinstance(declaration, dict) or not isinstance(declaration.get("effect"), str) or not isinstance(declaration.get("operations"), list) or not declaration.get("operations") or not isinstance(declaration.get("scope"), dict) or not isinstance(declaration.get("foreign_binding"), str) or not declaration.get("foreign_binding"):
                self.error(f"E-CAP-001: malformed policy capability declaration for {capability_type}")
        for a in self.p.acts: self.check_act(a)
        return CheckResult(self.errors,self.warnings)
    def _validate_type(self,type_ref,context):
        """Reject unresolved types and malformed built-in generic arity."""
        if not isinstance(type_ref,TypeRef):
            self.error(f"{context}: invalid type reference")
            return
        generic_arity={"List":1,"Option":1,"Result":2}
        if type_ref.name in PRIMITIVES:
            if type_ref.args:
                self.error(f"{context}: primitive type {type_ref.name} does not take type arguments")
        elif type_ref.name in generic_arity:
            expected=generic_arity[type_ref.name]
            if len(type_ref.args)!=expected:
                self.error(
                    f"{context}: {type_ref.name} expects {expected} type argument(s), got {len(type_ref.args)}"
                )
            for index,arg in enumerate(type_ref.args,1):
                self._validate_type(arg,f"{context} argument {index}")
        elif type_ref.name == "channel":
            if len(type_ref.args)!=1:
                self.error(f"{context}: channel expects exactly one payload type")
            else:
                payload=type_ref.args[0]
                self._validate_type(payload,f"{context} channel payload")
                if str(payload) not in self.bonds and not self._is_deep_immutable(payload):
                    self.error(
                        f"{context}: channel payload {payload} is not transferable; "
                        "expected a direct bond or deeply immutable type"
                    )
        elif type_ref.name in getattr(self,"generic_type_names",set()):
            if type_ref.args:
                self.error(f"{context}: generic type variable {type_ref.name} does not take type arguments")
        elif type_ref.name in self.forms or type_ref.name in self.bonds or type_ref.name in self.shapes:
            if type_ref.args:
                self.error(f"{context}: user-defined type {type_ref.name} is not generic")
        else:
            self.error(f"{context}: unknown type {type_ref.name}")
            for index,arg in enumerate(type_ref.args,1):
                self._validate_type(arg,f"{context} argument {index}")

    def _type_carries_bond(self,type_ref,seen=None):
        """Return true for a direct or transitively nested linear bond type."""
        seen=set() if seen is None else set(seen)
        if not isinstance(type_ref,TypeRef):
            return False
        if type_ref.name=="channel":
            return False
        if type_ref.name in self.bonds:
            return True
        if any(self._type_carries_bond(arg,seen) for arg in type_ref.args):
            return True
        if type_ref.name in seen:
            return False
        seen.add(type_ref.name)
        for declaration in self.p.forms:
            if declaration.name==type_ref.name:
                return any(self._type_carries_bond(field.type,seen) for field in declaration.fields)
        for shape in self.p.shapes:
            if shape.name==type_ref.name:
                return any(
                    self._type_carries_bond(field.type,seen)
                    for _,fields in shape.variants for field in fields
                )
        return False

    def _is_deep_immutable(self,type_ref,seen=None):
        """Return true only when the complete reachable value graph is immutable and bond-free."""
        if not isinstance(type_ref,TypeRef):
            return False
        if type_ref.name in PRIMITIVES:
            return not type_ref.args
        if type_ref.name in self.bonds:
            return False
        seen=set() if seen is None else set(seen)
        if type_ref.name in seen:
            return False
        seen.add(type_ref.name)
        if type_ref.name in ("Option","Result"):
            expected=1 if type_ref.name=="Option" else 2
            return len(type_ref.args)==expected and all(
                self._is_deep_immutable(arg,seen) for arg in type_ref.args
            )
        if type_ref.name=="List":
            return False
        if type_ref.args:
            return False
        for declaration in self.p.forms:
            if declaration.name==type_ref.name:
                return all(self._is_deep_immutable(field.type,seen) for field in declaration.fields)
        for declaration in self.p.shapes:
            if declaration.name==type_ref.name:
                return all(
                    self._is_deep_immutable(field.type,seen)
                    for _,fields in declaration.variants for field in fields
                )
        return False

    def _channel_payload(self,type_name):
        parsed=split_generic_type(type_name or "")
        if parsed is None or parsed[0]!="channel" or len(parsed[1])!=1:
            return None
        return parsed[1][0]

    def _type_name_carries_bond(self,type_name,seen=None):
        """Inspect inferred type strings so expression results cannot hide a bond."""
        name=str(type_name or "").strip()
        if name in self.bonds:
            return True
        if name.startswith("channel<") and name.endswith(">"):
            return False
        if name in self.forms or name in self.shapes:
            return self._type_carries_bond(TypeRef(name),seen)
        if "<" not in name or not name.endswith(">"):
            return False
        inner=name[name.find("<")+1:-1]
        parts=[]; current=[]; depth=0
        for char in inner:
            if char=="<":
                depth+=1; current.append(char)
            elif char==">":
                depth-=1; current.append(char)
            elif char=="," and depth==0:
                parts.append("".join(current).strip()); current=[]
            else:
                current.append(char)
        if current:
            parts.append("".join(current).strip())
        return any(self._type_name_carries_bond(part,seen) for part in parts)

    def check_act(self,a):
        env={}
        self.generic_traits={item.name:item.trait for item in getattr(a,"generic_params",[])}
        self.generic_type_names=set(self.generic_traits)
        for item in getattr(a,"generic_params",[]):
            if item.trait not in ("Eq","Ord"):
                self.error(f"{a.name}: unsupported trait {item.trait}; only Eq and Ord are supported")
        if len(self.generic_type_names) != len(getattr(a,"generic_params",[])):
            self.error(f"{a.name}: duplicate generic type parameter")
        self._validate_type(a.return_type,f"{a.name} return")
        parameter_names=set()
        if self._type_carries_bond(a.return_type) and str(a.return_type) not in self.bonds:
            self.error(
                f"{a.name}: return type {a.return_type} cannot hide a bond inside an aggregate or generic container"
            )
        for x in a.params:
            self._validate_type(x.type,f"{a.name} parameter {x.name}")
            if self._type_carries_bond(x.type) and str(x.type) not in self.bonds and x.type.name!="channel":
                self.error(
                    f"{a.name}: parameter {x.name} cannot hide a bond inside an aggregate or generic container"
                )
            if x.name in parameter_names:
                self.error(f"{a.name}: duplicate parameter {x.name}")
            if x.name in self.seals:
                self.error(f"{a.name}: parameter {x.name} cannot shadow a seal")
            if x.name in self.variant_owners:
                self.error(f"{a.name}: parameter {x.name} cannot shadow a shape variant constructor")
            elif x.name in BUILTIN_VARIANT_NAMES or x.name in BUILTIN_FUNCTION_NAMES:
                self.error(f"{a.name}: parameter {x.name} cannot shadow a reserved built-in constructor or function")
            parameter_names.add(x.name)
            env[x.name]=str(x.type)
        # Do not overwrite a parameter binding after reporting a collision.
        for n,t in self.seals.items():
            if n not in env: env[n]=t
        pact_env=dict(env); pact_env["result"]=str(a.return_type)
        for q in a.asks+a.vows:
            t=self.infer(q,pact_env,allow_result=q in a.vows,allow_old=q in a.vows)
            if t and t!="Bool": self.error(f"{a.name}: pact expression must be Bool, got {t}")
        if a.foreign and not a.body:
            if not a.asks:
                self.error(f"{a.name}: foreign act requires at least one ask boundary guard")
            if not a.vows:
                self.error(f"{a.name}: foreign act requires at least one vow boundary guard")
            if a.body:
                self.error(f"{a.name}: foreign act must not contain a Shera implementation body")
        else:
            self.check_block(a.body,env,a.name)
            if not self.returns(a.body,env):
                self.error(f"{a.name}: act does not give a value on every path")
        if any(self.is_weak(v) for v in a.vows): self.warnings.append(f"WEAK_PACT: {a.name}")
        for b in a.proof_bounds+a.budget_bounds:
            t=self.infer(b.expr,env)
            if t and t not in ("Int","Int8","Int16","Int32","Int64"): self.error(f"{a.name}: bound {b.name} must be integer")
            lhs=env.get(b.name)
            if b.op != "=" and lhs and lhs not in ("Int","Int8","Int16","Int32","Int64"):
                self.error(f"{a.name}: bound {b.name} must be integer")
        self.check_capability_effects(a)
        self.check_bond_ownership(a)
    def returns(self,body,env=None):
        local=dict(env or {})
        for s in body:
            if s.kind=="give":
                return True
            if s.kind=="hold":
                inferred=self.infer(s.expr,local)
                local[s.name]=str(s.type) if s.type else (inferred or "Unknown")
            elif s.kind=="match" and s.arms:
                scrutinee_type=self.infer(s.expr,local)
                patterns=[pattern for pattern,_ in s.arms]
                arm_returns=[]
                for pattern,arm in s.arms:
                    arm_env=dict(local)
                    self._bind_pattern_types(pattern,scrutinee_type,arm_env)
                    arm_returns.append(
                        isinstance(arm,list) and self.returns(arm,arm_env)
                    )
                if self.match_is_exhaustive(patterns,scrutinee_type) and all(arm_returns):
                    return True
        return False

    def match_is_exhaustive(self,patterns,scrutinee_type):
        variants=self._variants_for_type(scrutinee_type)
        covered=set()
        for pattern in patterns:
            if pattern=="_":
                return True
            if not isinstance(pattern,Expr):
                continue
            if pattern.kind=="binding":
                if variants is not None and pattern.value in variants:
                    covered.add(pattern.value)
                else:
                    return True
            elif pattern.kind=="variant" and variants is not None and pattern.value in variants:
                covered.add(pattern.value)
            elif pattern.kind=="bool":
                covered.add(bool(pattern.value))
        if variants is not None:
            return covered==set(variants)
        if scrutinee_type=="Bool":
            return covered=={True,False}
        return False

    def check_pattern(self,pattern,expected_type,env,act):
        if pattern=="_":
            return "*"
        if not isinstance(pattern,Expr):
            self.error(f"{act}: unsupported match pattern {pattern!r}")
            return None
        if pattern.kind=="binding":
            variants=self._variants_for_type(expected_type) or {}
            if pattern.value in variants:
                fields=variants[pattern.value]
                if fields:
                    self.error(
                        f"{act}: variant {pattern.value} requires {len(fields)} payload pattern(s)"
                    )
                return f"variant:{pattern.value}"
            if pattern.value in env:
                self.error(f"{act}: pattern binding {pattern.value} shadows an existing binding")
            elif pattern.value in self.variant_owners:
                self.error(
                    f"{act}: pattern binding {pattern.value} collides with a shape variant constructor"
                )
            else:
                env[pattern.value]=expected_type
            return "*"
        if pattern.kind=="variant":
            variants=self._variants_for_type(expected_type)
            if variants is None or pattern.value not in variants:
                self.error(f"{act}: unknown variant {pattern.value} for shape {expected_type}")
                return None
            fields=list(variants[pattern.value].items())
            if len(pattern.children)!=len(fields):
                self.error(
                    f"{act}: variant {pattern.value} expected {len(fields)} payload pattern(s), "
                    f"got {len(pattern.children)}"
                )
            for child,(_,field_type) in zip(pattern.children,fields):
                self.check_pattern(child,field_type,env,act)
            return f"variant:{pattern.value}"
        if pattern.kind in ("number","text","bool"):
            actual=self.infer(pattern,env)
            if actual and expected_type and not compatible(actual,expected_type):
                self.error(
                    f"{act}: match literal type {actual} does not match scrutinee type {expected_type}"
                )
            return f"literal:{pattern.kind}:{pattern.value!r}"
        self.error(f"{act}: unsupported match pattern kind {pattern.kind}")
        return None
    def check_block(self,body,env,act,mutable=None):
        local=dict(env)
        mutable=set() if mutable is None else set(mutable)
        for s in body:
            if s.kind=="hold":
                if s.type:
                    self._validate_type(s.type,f"{act} hold {s.name}")
                inferred=self.infer(s.expr,local)
                typ=str(s.type) if s.type else inferred
                if s.type and inferred and not compatible(inferred,typ): self.error(f"{act}: hold {s.name} expected {typ}, got {inferred}")
                if s.name in local: self.error(f"{act}: duplicate binding {s.name}")
                if s.name in self.variant_owners:
                    self.error(f"{act}: local binding {s.name} cannot shadow a shape variant constructor")
                elif s.name in BUILTIN_VARIANT_NAMES or s.name in BUILTIN_FUNCTION_NAMES:
                    self.error(f"{act}: local binding {s.name} cannot shadow a reserved built-in constructor or function")
                local[s.name]=typ or "Unknown"
                mutable.add(s.name)
            elif s.kind=="spawn":
                child_env={}
                for name,value_type in local.items():
                    if self._is_deep_immutable(TypeRef(value_type)) or self._channel_payload(value_type) is not None:
                        child_env[name]=value_type
                for moved_name in s.moves:
                    if moved_name in local:
                        child_env[moved_name]=local[moved_name]
                self.check_block(s.body,child_env,act,set(child_env))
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
                nested=dict(local)
                if s.name in local:
                    self.error(f"{act}: iteration binding {s.name} shadows an existing binding")
                nested[s.name]=item
                self.check_block(s.body,nested,act,mutable)
            elif s.kind=="match":
                scrutinee_type=self.infer(s.expr,local)
                patterns=[pattern for pattern,_ in s.arms]
                seen=set()
                catch_all=False
                all_variants={f"variant:{name}" for name in (self._variants_for_type(scrutinee_type) or {})}
                for index,(pattern,arm) in enumerate(s.arms):
                    arm_env=dict(local)
                    key=self.check_pattern(pattern,scrutinee_type,arm_env,act)
                    if catch_all or (all_variants and seen==all_variants):
                        self.error(f"{act}: unreachable match arm at position {index+1}")
                    if key=="*":
                        catch_all=True
                    elif key is not None:
                        if key in seen:
                            self.error(f"{act}: duplicate match pattern {key}")
                        seen.add(key)
                    if isinstance(arm,list):
                        self.check_block(arm,arm_env,act,mutable)
                    elif isinstance(arm,Expr):
                        self.infer(arm,arm_env)
                known_variants=self._variants_for_type(scrutinee_type)
                if known_variants is not None and not self.match_is_exhaustive(patterns,scrutinee_type):
                    missing=sorted(set(known_variants)-{
                        key.split(":",1)[1] for key in seen if key.startswith("variant:")
                    })
                    self.error(
                        f"{act}: non-exhaustive match for {scrutinee_type}; "
                        f"missing variants: {', '.join(missing)}"
                    )
            elif s.kind in ("expr","flow_expr") and s.expr: self.infer(s.expr,local)
            elif s.kind=="proof":
                for q in s.body:
                    t=self.infer(q.expr,local)
                    if t and t!="Bool": self.error(f"{act}: proof assertion must be Bool")
    def _bind_pattern_types(self,pattern,expected_type,env):
        """Populate arm-local payload bindings for the ownership analysis pass."""
        if pattern=="_" or not isinstance(pattern,Expr):
            return
        if pattern.kind=="binding":
            if pattern.value not in (self._variants_for_type(expected_type) or {}):
                env[pattern.value]=expected_type
            return
        if pattern.kind=="variant":
            fields=(self._variants_for_type(expected_type) or {}).get(pattern.value,{})
            for child,(_,field_type) in zip(pattern.children,fields.items()):
                self._bind_pattern_types(child,field_type,env)

    def check_capability_effects(self, act):
        if not act.foreign:
            return
        for capability_type, declaration in self.capabilities.items():
            if not isinstance(declaration, dict):
                continue
            if declaration.get("foreign_binding") != act.foreign:
                continue
            effect=declaration.get("effect")
            if effect not in set(act.touch or []):
                self.error(
                    f"E-CAP-001: {act.name}: foreign binding {act.foreign!r} requires declared touch effect {effect}"
                )
            if not any(str(param.type)==capability_type for param in act.params):
                self.error(
                    f"E-CAP-001: {act.name}: foreign binding {act.foreign!r} requires a direct {capability_type} capability parameter"
                )

    def check_bond_ownership(self, act):
        # A foreign act is an explicit ownership boundary: bond inputs leave Shera here.
        if act.foreign:
            return
        bond_types = set(self.bonds)
        local_types = {p.name: str(p.type) for p in act.params}
        live = {p.name for p in act.params if str(p.type) in bond_types and str(p.type) not in self.capability_bonds}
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
                    if typ in self.capability_bonds:
                        self.error(f"E-CAP-001: {act}: capability {stmt.name} cannot be copied into a local binding")
                        types[stmt.name] = typ
                    elif typ in bond_types:
                        if stmt.expr and stmt.expr.kind == "call":
                            self._bond_consume_call(stmt.expr, live, types, act)
                            types[stmt.name] = typ
                            live.add(stmt.name)
                        elif stmt.expr and stmt.expr.kind in ("receive","await"):
                            received=self._bond_receive_type(stmt.expr,live,types,act)
                            if received==typ:
                                types[stmt.name]=typ
                                live.add(stmt.name)
                            else:
                                self.error(f"{act}: received bond type {received}, expected {typ}")
                        else:
                            if stmt.expr and stmt.expr.kind == "ident" and stmt.expr.value in bond_types:
                                self.error(f"{act}: bond alias/copy is forbidden: {stmt.expr.value}")
                            else:
                                self.error(f"{act}: bond {stmt.name} must be initialized by an act returning {typ}")
                    else:
                        if self._type_name_carries_bond(typ) and self._channel_payload(typ) is None:
                            self.error(
                                f"{act}: local {stmt.name} cannot hide a bond inside aggregate or generic type {typ}"
                            )
                        self._bond_check_reads(stmt.expr, live, types, act)
                        types[stmt.name] = typ or "Unknown"
                elif stmt.kind == "give":
                    ret = str(self.acts[act].return_type)
                    if ret in self.capability_bonds:
                        self.error(f"E-CAP-001: {act}: capability bonds cannot be returned")
                        self._bond_check_reads(stmt.expr, live, types, act)
                    elif ret in bond_types:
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
                elif stmt.kind == "spawn":
                    child_types={
                        name:value_type for name,value_type in types.items()
                        if self._is_deep_immutable(TypeRef(value_type)) or self._channel_payload(value_type) is not None
                    }
                    child_live=set()
                    for moved_name in stmt.moves:
                        moved_type=types.get(moved_name)
                        if moved_type not in bond_types:
                            self.error(
                                f"E-CONC-NOT-TRANSFERABLE: {act}: spawn move {moved_name} "
                                "must be a direct bond binding"
                            )
                        elif moved_name not in live:
                            self.error(f"E-CONC-USE-AFTER-MOVE: {act}: bond {moved_name} used after move")
                        else:
                            live.remove(moved_name)
                            child_live.add(moved_name)
                            child_types[moved_name]=moved_type
                    child_outcomes=self._bond_analyze_block(
                        stmt.body,[child_live],child_types,act,report=report
                    )
                    for child_state in child_outcomes:
                        if child_state:
                            self.error(
                                f"E-CONC-UNCONSUMED: {act}: spawned actor leaves bond(s) live: "
                                +", ".join(sorted(child_state))
                            )
                elif stmt.kind == "assign":
                    if types.get(stmt.name) in bond_types:
                        self.error(f"{act}: assignment to bond {stmt.name} is forbidden; use explicit act transfer")
                    else: self._bond_check_reads(stmt.expr, live, types, act)
                elif stmt.kind in ("loop", "iter"):
                    before = set(live)
                    nested_types = dict(types)
                    if stmt.kind == "iter":
                        # The ownership pass revisits iteration bodies independently
                        # of check_block. Preserve the iterator's List<T> element
                        # type here too, otherwise normal field reads on the binder
                        # are incorrectly reported as unknown identifiers.
                        collection_type = self.infer(stmt.expr, types)
                        item_type = (
                            collection_type[5:-1]
                            if collection_type and collection_type.startswith("List<")
                            else "Unknown"
                        )
                        nested_types[stmt.name] = item_type
                    nested = self._bond_analyze_block(
                        stmt.body, [set(live)], nested_types, act, report=False
                    )
                    if any(x != before for x in nested): self.error(f"{act}: bond ownership cannot change inside potentially-zero-iteration flow")
                    self._bond_check_reads(stmt.expr, live, types, act)
                elif stmt.kind == "match":
                    self._bond_check_reads(stmt.expr, live, types, act)
                    scrutinee_type=self.infer(stmt.expr,types)
                    patterns = [pat for pat, _ in stmt.arms]
                    exhaustive = self.match_is_exhaustive(patterns,scrutinee_type)
                    for pattern, arm in stmt.arms:
                        arm_types=dict(types)
                        self._bind_pattern_types(pattern,scrutinee_type,arm_types)
                        if isinstance(arm, list):
                            next_paths.extend(
                                self._bond_analyze_block(
                                    arm, [set(live)], arm_types, act, report
                                )
                            )
                        elif isinstance(arm, Expr):
                            arm_type=self.infer(arm,arm_types)
                            if self._type_name_carries_bond(arm_type):
                                self.error(
                                    f"{act}: match arm discards a bond-bearing value of type {arm_type}"
                                )
                            self._bond_check_reads(arm,live,arm_types,act)
                            next_paths.append(set(live))
                    if not exhaustive: next_paths.append(set(live))
                elif stmt.kind in ("expr", "flow_expr") and stmt.expr and stmt.expr.kind == "send":
                    self._bond_send(stmt.expr,live,types,act)
                elif stmt.kind in ("expr", "flow_expr") and stmt.expr and stmt.expr.kind == "call":
                    returned = self._bond_consume_call(stmt.expr, live, types, act)
                    if self._type_name_carries_bond(returned):
                        self.error(f"{act}: bond-bearing result from {stmt.expr.children[0].value} is discarded")
                elif stmt.kind in ("expr","flow_expr") and stmt.expr:
                    expression_type=self.infer(stmt.expr,types)
                    if self._type_name_carries_bond(expression_type):
                        self.error(f"{act}: expression discards a bond-bearing value of type {expression_type}")
                    self._bond_check_reads(stmt.expr,live,types,act)
                else:
                    self._bond_check_reads(stmt.expr, live, types, act)
                if stmt.kind != "match" and not terminated: next_paths.append(live)
            paths = next_paths
        return paths

    def _bond_send(self,expr,live,types,act):
        if len(expr.children)!=2:
            self.error(f"E-CONC-SEND-ARITY: {act}: send expects channel and value")
            return
        channel_expr,value_expr=expr.children
        channel_type=self.infer(channel_expr,types)
        payload=self._channel_payload(channel_type)
        if payload is None:
            self.error(f"E-CONC-CHANNEL-TYPE: {act}: send requires channel<T>, got {channel_type}")
            self._bond_check_reads(value_expr,live,types,act)
            return
        actual=self.infer(value_expr,types)
        if actual == "Int" and payload in ("Int8","Int16","Int32","Int64"):
            literal = None
            if value_expr.kind == "number":
                literal = int(value_expr.value)
            elif (
                value_expr.kind == "unary" and value_expr.value == "-"
                and len(value_expr.children) == 1
                and value_expr.children[0].kind == "number"
            ):
                literal = -int(value_expr.children[0].value)
            if literal is not None:
                width = int(payload[3:])
                minimum = -(1 << (width - 1))
                maximum = (1 << (width - 1)) - 1
                if minimum <= literal <= maximum:
                    actual = payload
                else:
                    self.error(
                        f"E-CONC-SEND-RANGE: {act}: integer literal {literal} is outside {payload}"
                    )
                    return
        if not compatible(actual,payload):
            self.error(f"E-CONC-SEND-TYPE: {act}: channel expects {payload}, got {actual}")
            return
        if payload in self.bonds:
            if value_expr.kind!="ident" or types.get(value_expr.value)!=payload:
                self.error(f"E-CONC-MOVE-REQUIRED: {act}: bond payload must be a direct owned binding")
            elif value_expr.value not in live:
                self.error(f"E-CONC-USE-AFTER-MOVE: {act}: bond {value_expr.value} used after move")
            else:
                live.remove(value_expr.value)
                types[f"__shera_sent__{value_expr.value}"]=True
        else:
            self._bond_check_reads(value_expr,live,types,act)

    def _bond_receive_type(self,expr,live,types,act):
        operation=expr
        if expr.kind=="await":
            if not expr.children:
                self.error(f"E-CONC-AWAIT-ARITY: {act}: await requires one operation")
                return "Unknown"
            operation=expr.children[0]
        if operation.kind!="receive" or len(operation.children)!=1:
            self._bond_check_reads(expr,live,types,act)
            return self.infer(expr,types)
        channel_type=self.infer(operation.children[0],types)
        payload=self._channel_payload(channel_type)
        if payload is None:
            self.error(f"E-CONC-CHANNEL-TYPE: {act}: receive requires channel<T>, got {channel_type}")
            return "Unknown"
        if expr.kind=="await" and payload in self.bonds:
            cancel_body=expr.value
            channel_name=operation.children[0].value if operation.children[0].kind=="ident" else None
            returns_channel=bool(cancel_body) and any(
                stmt.kind=="give" and stmt.expr and stmt.expr.kind=="ident"
                and stmt.expr.value==channel_name for stmt in cancel_body
            )
            if not returns_channel:
                self.error(
                    f"E-CONC-CANCEL-BOND: {act}: await receive on channel<{payload}> "
                    "requires on_cancel fallback that returns the channel endpoint"
                )
            for stmt in cancel_body or []:
                if stmt.kind=="give" and stmt.expr and stmt.expr.kind=="ident":
                    continue
                self._bond_check_reads(stmt.expr,live,types,act)
        return payload

    def _bond_consume_call(self, expr, live, types, act):
        if not expr.children or expr.children[0].kind != "ident" or expr.children[0].value not in self.acts:
            for child in expr.children:
                self._bond_check_reads(child, live, types, act)
            return "Unknown"
        callee = self.acts[expr.children[0].value]
        args = expr.children[1:]
        for arg, param in zip(args, callee.params):
            if str(param.type) in self.capability_bonds:
                if arg.kind != "ident" or types.get(arg.value) != str(param.type):
                    self.error(f"E-CAP-001: {act}: capability argument {param.name} must be the direct matching {param.type} binding")
                # Matching capability arguments are read-use and remain owned by the caller.
            elif str(param.type) in self.bonds:
                if arg.kind != "ident" or types.get(arg.value) not in self.bonds:
                    self.error(f"{act}: bond argument {param.name} must be a direct owned binding")
                elif arg.value not in live:
                    self.error(f"{act}: bond {arg.value} transferred more than once or after move")
                else: live.remove(arg.value)
            else: self._bond_check_reads(arg, live, types, act)
        return str(callee.return_type)

    def _bond_check_reads(self, expr, live, types, act):
        if expr is None: return
        if expr.kind=="send":
            self._bond_send(expr,live,types,act)
            return
        if expr.kind in ("receive","await"):
            payload=self._bond_receive_type(expr,live,types,act)
            if payload in self.bonds:
                self.error(f"{act}: bond-bearing receive result {payload} must be bound and consumed")
            return
        if expr.kind == "call":
            self._bond_consume_call(expr, live, types, act)
            return
        if expr.kind == "ident" and types.get(expr.value) in self.capability_bonds:
            self.error(f"E-CAP-001: {act}: capability {expr.value} may only be passed directly to a matching capability parameter")
            return
        if expr.kind == "ident" and types.get(expr.value) in self.bonds:
            if expr.value not in live:
                if types.get(f"__shera_sent__{expr.value}"):
                    self.error(
                        f"E-CONC-USE-AFTER-MOVE: {act}: use of moved bond {expr.value} after send"
                    )
                else:
                    self.error(f"{act}: bond {expr.value} used after move")
            return
        for child in expr.children: self._bond_check_reads(child, live, types, act)
    def infer(self,e,env,allow_result=False,allow_old=False):
        if e is None: return None
        k=e.kind
        if k=="number": return "Int"
        if k=="text": return "Text"
        if k=="bool": return "Bool"
        if k=="channel": return f"channel<{e.value}>"
        if k=="send":
            return "Bool"
        if k=="receive":
            if len(e.children)!=1: return "Unknown"
            payload=self._channel_payload(self.infer(e.children[0],env,allow_result,allow_old))
            return payload or "Unknown"
        if k=="await":
            if not e.children: return "Unknown"
            operation=e.children[0]
            if operation.kind=="receive" and len(operation.children)==1:
                channel_type=self.infer(operation.children[0],env,allow_result,allow_old)
                return self._channel_payload(channel_type) or "Unknown"
            return self.infer(operation,env,allow_result,allow_old)
        if k=="ident":
            if e.value in env: return env[e.value]
            if e.value=="OptionNone": return "Option<Unknown>"
            if e.value in self.acts: return "Act"
            if e.value in self.forms: return e.value
            if e.value in self.variant_owners:
                owner=self.variant_owners[e.value]
                if self.shapes[owner].get(e.value):
                    self.error(f"variant {e.value} requires payload; construct it with {e.value}[...]")
                return owner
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
            def integer_literal(node):
                return (node.kind == "number" or
                        (node.kind == "unary" and node.value == "-" and
                         len(node.children) == 1 and node.children[0].kind == "number"))
            left_lit=integer_literal(e.children[0]); right_lit=integer_literal(e.children[1])
            if op in ("+","-","*","/","%"):
                if left_lit and b in ("Int","Int8","Int16","Int32","Int64"): a=b
                if right_lit and a in ("Int","Int8","Int16","Int32","Int64"): b=a
            if op in ("&&","||","implies"):
                if a and a!="Bool" or b and b!="Bool": self.error(f"{op} requires Bool operands")
                return "Bool"
            if op in ("==","!=","<","<=",">",">="):
                generic_name = a if a in self.generic_traits else (b if b in self.generic_traits else None)
                if generic_name is not None:
                    required = "Eq" if op in ("==","!=") else "Ord"
                    declared = self.generic_traits[generic_name]
                    if declared != "Ord" and required == "Ord":
                        self.error(f"{e.line}:{e.column}: generic type {generic_name} requires trait Ord for operator {op}; saran: deklarasikan batas parameter sebagai {generic_name} ~ Ord (hint: add ~ Ord to the generic parameter)")
                    elif declared not in ("Eq","Ord"):
                        self.error(f"{e.line}:{e.column}: generic type {generic_name} does not provide trait {required}; saran: deklarasikan batas parameter sebagai {generic_name} ~ {required} (hint: add ~ {required} to the generic parameter)")
                    if a != b:
                        self.error(f"comparison type mismatch: {a} and {b}")
                    return "Bool"
                if a=="Text" and b=="Text":
                    # Text uses Unicode scalar-value lexicographic ordering;
                    # UTF-8 byte order is order-preserving for valid Text.
                    return "Bool"
                if integer_literal(e.children[0]) and b in ("Int","Int8","Int16","Int32","Int64"): a=b
                if integer_literal(e.children[1]) and a in ("Int","Int8","Int16","Int32","Int64"): b=a
                if a and b and not compatible(a,b) and not compatible(b,a): self.error(f"comparison type mismatch: {a} and {b}")
                return "Bool"
            if a and b and a!=b: self.error(f"arithmetic type mismatch: {a} and {b}")
            if a and a not in ("Int","Int8","Int16","Int32","Int64"): self.error(f"{op} requires integer operands")
            return a
        if k=="ite":
            c=self.infer(e.children[0],env,allow_result,allow_old); a=self.infer(e.children[1],env,allow_result,allow_old); b=self.infer(e.children[2],env,allow_result,allow_old)
            if c and c!="Bool": self.error("flow condition must be Bool")
            if a and b and not (compatible(a,b) or compatible(b,a)):
                self.error(f"flow branches differ: {a} and {b}")
            # Generic sum constructors infer the inactive payload as Unknown.
            # Merge compatible branch payloads so ResultOk[T] and ResultErr[E]
            # retain both concrete type arguments in Result[T,E].
            def merge(left, right):
                if left == right: return left
                if left == "Unknown": return right
                if right == "Unknown": return left
                left_generic=split_generic_type(left or "")
                right_generic=split_generic_type(right or "")
                if (
                    left_generic is not None and right_generic is not None
                    and left_generic[0] == right_generic[0]
                    and len(left_generic[1]) == len(right_generic[1])
                ):
                    args=[
                        merge(x,y)
                        for x,y in zip(left_generic[1],right_generic[1])
                    ]
                    return left_generic[0] + "<" + ",".join(args) + ">"
                return left
            return merge(a,b) if a and b else (a or b)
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
            if target.kind=="ident" and target.value=="empty_list":
                if len(e.children)!=1:
                    self.error(f"empty_list: expected 0 argument(s), got {len(e.children)-1}")
                    return "Unknown"
                return "List<Int>"
            if target.kind=="ident" and target.value=="empty_list_of":
                if len(e.children)!=2 or e.children[1].kind!="ident":
                    self.error("empty_list_of: expected exactly one type name, e.g. empty_list_of[Token]")
                    return "Unknown"
                element_name=e.children[1].value
                self._validate_type(TypeRef(element_name), "empty_list_of element")
                return f"List<{element_name}>"
            if target.kind=="ident" and target.value=="push":
                if len(e.children)!=3:
                    self.error(f"push: expected 2 argument(s), got {len(e.children)-1}")
                    return "Unknown"
                list_type=self.infer(e.children[1],env,allow_result,allow_old)
                value_type=self.infer(e.children[2],env,allow_result,allow_old)
                parsed_list=split_generic_type(list_type or "")
                if parsed_list is None or parsed_list[0]!="List" or len(parsed_list[1])!=1:
                    self.error(f"push: first argument must be List<T>, got {list_type}")
                    return "Unknown"
                element_type=parsed_list[1][0]
                if value_type and not compatible(value_type,element_type):
                    self.error(f"push: element type mismatch; List<{element_type}> cannot append {value_type}")
                return list_type
            if target.kind=="ident" and target.value in ("byte_at","slice","text_from_byte"):
                name=target.value
                arity={"byte_at":2,"slice":3,"text_from_byte":1}[name]
                if len(e.children)-1!=arity:
                    self.error(f"{name}: expected {arity} argument(s), got {len(e.children)-1}")
                    return "Unknown"
                expected=("Text","Int") if name=="byte_at" else (("Text","Int","Int") if name=="slice" else ("Int",))
                for index,(arg,want) in enumerate(zip(e.children[1:],expected),1):
                    actual=self.infer(arg,env,allow_result,allow_old)
                    if actual and not compatible(actual,want):
                        self.error(f"{name}: argument {index} expected {want}, got {actual}")
                return "Int" if name=="byte_at" else "Text"
            if target.kind=="ident" and target.value in ("__shc_entry_path","__shc_file_exists","__shc_read_file"):
                name=target.value
                if self.p.realm != "selfhost.shc":
                    self.error(f"{name} is a private compiler intrinsic")
                    return "Unknown"
                arity=0 if name=="__shc_entry_path" else 1
                if len(e.children)-1!=arity:
                    self.error(f"{name}: expected {arity} argument(s), got {len(e.children)-1}")
                    return "Unknown"
                if arity:
                    actual=self.infer(e.children[1],env,allow_result,allow_old)
                    if actual and not compatible(actual,"Text"):
                        self.error(f"{name}: argument 1 expected Text, got {actual}")
                        return "Unknown"
                return "Bool" if name=="__shc_file_exists" else "Text"
            if target.kind=="member" and target.value=="contains":
                if len(e.children)!=2:
                    self.error("Text.contains expects exactly one Text argument")
                    return "Unknown"
                receiver_type=self.infer(target.children[0],env,allow_result,allow_old)
                argument_type=self.infer(e.children[1],env,allow_result,allow_old)
                if receiver_type!="Text":
                    self.error(f"contains receiver must be Text, got {receiver_type}")
                if argument_type!="Text":
                    self.error(f"Text.contains argument must be Text, got {argument_type}")
                return "Bool"
            if target.kind=="ident" and target.value in ("OptionSome","ResultOk","ResultErr"):
                if len(e.children)!=2:
                    self.error(f"{target.value}: expected exactly one payload argument")
                    return "Unknown"
                payload_type=self.infer(e.children[1],env,allow_result,allow_old)
                if target.value=="OptionSome": return f"Option<{payload_type or 'Unknown'}>"
                if target.value=="ResultOk": return f"Result<{payload_type or 'Unknown'},Unknown>"
                return f"Result<Unknown,{payload_type or 'Unknown'}>"
            if target.kind=="ident" and target.value=="map":
                if len(e.children)!=3:
                    self.error("map: expected Option<T> and a named total primitive callback")
                    return "Unknown"
                option_expr=e.children[1]
                option_type=self.infer(option_expr,env,allow_result,allow_old)
                parsed=split_generic_type(option_type or "")
                if parsed is None or parsed[0]!="Option" or len(parsed[1])!=1:
                    self.error(f"map requires Option<T>, got {option_type}")
                    return "Unknown"
                item_type=parsed[1][0]
                none_literal=option_expr.kind=="ident" and option_expr.value=="OptionNone"
                if item_type not in ("Int","Text","Bool") and not (item_type=="Unknown" and none_literal):
                    self.error(f"map supports Option<Int>, Option<Text>, or Option<Bool>, got {option_type}")
                    return "Unknown"
                callback_expr=e.children[2]
                if callback_expr.kind!="ident" or callback_expr.value not in self.acts or callback_expr.value in env:
                    self.error("map callback must be an unshadowed act name")
                    return "Unknown"
                callback=self.acts[callback_expr.value]
                callback_type=str(callback.params[0].type)
                if not self._is_total_primitive_callback(callback):
                    self.error(f"map callback must be a total pure {callback_type} -> {callback_type} act")
                    return "Unknown"
                if item_type=="Unknown" and none_literal:
                    item_type=callback_type
                if item_type not in ("Int","Text","Bool") or callback_type!=item_type:
                    self.error(f"map callback must be a total pure {item_type} -> {item_type} act")
                    return "Unknown"
                return f"Option<{item_type}>"
            if target.kind=="ident" and target.value=="unwrap_or":
                if len(e.children)!=3:
                    self.error("unwrap_or: expected an Option and a default value")
                    return "Unknown"
                option_type=self.infer(e.children[1],env,allow_result,allow_old)
                default_type=self.infer(e.children[2],env,allow_result,allow_old)
                parsed=split_generic_type(option_type or "")
                if parsed is None or parsed[0]!="Option" or len(parsed[1])!=1:
                    self.error(f"unwrap_or requires Option<T>, got {option_type}")
                    return "Unknown"
                inner=default_type if parsed[1][0]=="Unknown" else parsed[1][0]
                if default_type and inner and not compatible(default_type,inner):
                    self.error(f"unwrap_or default expected {inner}, got {default_type}")
                return inner
            if target.kind=="ident" and target.value in self.variant_owners:
                shape_name=self.variant_owners[target.value]
                fields=list(self.shapes[shape_name][target.value].items())
                args=e.children[1:]
                if len(args)!=len(fields):
                    self.error(
                        f"{target.value}: expected {len(fields)} payload argument(s), got {len(args)}"
                    )
                for arg,(field_name,expected_type) in zip(args,fields):
                    actual=self.infer(arg,env,allow_result,allow_old)
                    if actual and not compatible(actual,expected_type):
                        self.error(
                            f"{target.value}.{field_name}: expected {expected_type}, got {actual}"
                        )
                return shape_name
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
            if e.value in self.capability_bonds:
                self.error(f"E-CAP-002: capability bond {e.value} cannot be constructed in source code; it is host-minted")
                return e.value
            if e.value not in self.forms: self.error(f"unknown form {e.value}"); return "Unknown"
            fields=self.forms[e.value]
            provided=set()
            for x in e.children:
                if x.value in provided:
                    self.error(f"{e.value}: duplicate field initializer {x.value}")
                    continue
                provided.add(x.value)
                if x.value not in fields: self.error(f"unknown field {x.value} on {e.value}")
                else:
                    t=self.infer(x.children[0],env,allow_result,allow_old)
                    if t and not compatible(t,fields[x.value]): self.error(f"{e.value}.{x.value}: expected {fields[x.value]}, got {t}")
            missing=sorted(set(fields)-provided)
            if missing:
                self.error(f"{e.value}: missing required field(s): {', '.join(missing)}")
            return e.value
        return "Unknown"
    def is_weak(self,e):
        return (e.kind=="bool" and e.value is True) or (e.kind=="ident" and e.value=="true")

def check(program, policy=None): return Checker(program, policy=policy).check()
