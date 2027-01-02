from __future__ import annotations
import time
from src.ast.nodes import *
from src.runtime.channels import ChannelError, ChannelStatus, SPSCChannel
from src.runtime.scheduler import Scheduler, SchedulerDeadlock
from src.runtime.capabilities import HostFunctionRegistry
from src.runtime.filesystem import FileReadCapability, FileWriteCapability
from src.runtime.text_abi import TextArena, TextABIError

LIST_CAPACITY = 1024

def split_generic_type(type_name):
    if not isinstance(type_name,str) or "<" not in type_name or not type_name.endswith(">"):
        return None
    name,body=type_name.split("<",1); body=body[:-1]
    args=[]; depth=0; start=0
    for index,char in enumerate(body):
        if char=="<": depth+=1
        elif char==">": depth-=1
        elif char=="," and depth==0:
            args.append(body[start:index].strip()); start=index+1
    args.append(body[start:].strip())
    return name,args


def runtime_type_ref(type_name):
    parsed=split_generic_type(type_name)
    if parsed is None:
        return TypeRef(type_name)
    name,args=parsed
    return TypeRef(name,[runtime_type_ref(item) for item in args])


def builtin_variants(type_name):
    parsed=split_generic_type(type_name)
    if parsed is None: return None
    name,args=parsed
    if name=="Option" and len(args)==1:
        return {"OptionNone":[], "OptionSome":[("value",args[0])]}
    if name=="Result" and len(args)==2:
        return {"ResultOk":[("value",args[0])], "ResultErr":[("error",args[1])]}
    return None


class RuntimeGuardError(RuntimeError): pass
class ReturnSignal(Exception):
    def __init__(self,value): self.value=value

class Interpreter:
    def __init__(self,program:Program,max_steps=100000,host_functions=None):
        self.program=program; self.max_steps=max_steps; self.steps=0
        self.host_functions=host_functions or HostFunctionRegistry()
        self.call_stack=[]
        self.scheduler=Scheduler(max_steps=max_steps)
        self.actor_stack=[0]
        self.text_arena=TextArena()
        self.acts={a.name:a for a in program.acts}
        self.forms={f.name:{x.name:str(x.type) for x in f.fields} for f in program.forms}
        self.form_type_refs={f.name:{x.name:x.type for x in f.fields} for f in program.forms}
        self.bonds={b.name:{x.name:str(x.type) for x in b.fields} for b in program.bonds}
        self.bond_type_refs={b.name:{x.name:x.type for x in b.fields} for b in program.bonds}
        self.shape_type_refs={
            shape.name:{
                variant_name:[(field.name,field.type) for field in fields]
                for variant_name,fields in shape.variants
            }
            for shape in program.shapes
        }
        self.shapes={
            shape.name:{
                variant_name:[(field.name,str(field.type)) for field in fields]
                for variant_name,fields in shape.variants
            }
            for shape in program.shapes
        }
        self.variant_owners={}
        for shape_name,variants in self.shapes.items():
            for variant_name in variants:
                self.variant_owners[variant_name]=shape_name
        self.seal_types={s.name:str(s.type) for s in program.seals}
        # Calls made while evaluating seal initializers may enter an act that
        # reads the seal environment. Seed it before evaluating any initializer.
        self.seals={}
        for seal in program.seals:
            value=self.eval_expr(seal.value,{},self.seal_types,str(seal.type))
            self.seals[seal.name]=self.wrap(value,str(seal.type))

    def _variants_for_type(self,type_name):
        variants=builtin_variants(type_name)
        return variants if variants is not None else self.shapes.get(type_name,{})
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
    def tick(self):
        self.steps+=1
        if self.steps>self.max_steps: raise RuntimeGuardError("runtime guard: step limit exceeded")

    def invoke_host_callback(self,name,args):
        """Run a host-initiated callback under its declaring foreign act's effects."""
        if not self.call_stack:
            return self.call(name,args)
        previous_stack=list(self.call_stack)
        previous_steps=self.steps
        parent_name=self.call_stack[-1]
        self.call_stack[:]=[parent_name]
        self.steps=0
        try:
            return self.call(name,args)
        finally:
            self.call_stack[:]=previous_stack
            self.steps=previous_steps

    @staticmethod
    def wrap(value,typ):
        if typ and typ.startswith("Int") and typ!="Int":
            bits=int(typ[3:]); modulus=1<<bits; value%=modulus
            if value >= 1<<(bits-1): value-=modulus
        return value

    def validate_runtime_value(self,value,type_ref,context):
        """Validate values crossing the interpreter's call boundary."""
        if not isinstance(type_ref,TypeRef):
            raise RuntimeGuardError(f"{context}: invalid runtime type descriptor")
        name=type_ref.name
        if name=="channel":
            if (
                not isinstance(value,SPSCChannel)
                or len(type_ref.args)!=1
                or value.payload_type!=str(type_ref.args[0])
            ):
                expected=str(type_ref.args[0]) if type_ref.args else "Unknown"
                raise RuntimeGuardError(f"{context}: expected channel<{expected}>")
            return value
        if name=="FileReadCap":
            if not isinstance(value, FileReadCapability):
                raise RuntimeGuardError(f"{context}: FileReadCap must be host-minted")
            return value
        if name=="FileWriteCap":
            if not isinstance(value, FileWriteCapability):
                raise RuntimeGuardError(f"{context}: FileWriteCap must be host-minted")
            return value
        if name=="Bool":
            if not isinstance(value,bool):
                raise RuntimeGuardError(f"{context}: expected Bool")
            return value
        if name=="Text":
            if not isinstance(value,str):
                raise RuntimeGuardError(f"{context}: expected Text")
            try:
                return self.text_arena.copy_text(value)
            except TextABIError as exc:
                raise RuntimeGuardError(f"{context}: {exc}") from exc
        if name in ("Int","Int8","Int16","Int32","Int64"):
            if isinstance(value,bool) or not isinstance(value,int):
                raise RuntimeGuardError(f"{context}: expected {name}")
            return self.wrap(value,name)
        if name=="List":
            if len(type_ref.args)!=1:
                raise RuntimeGuardError(f"{context}: invalid List type arity")
            if not isinstance(value,list):
                raise RuntimeGuardError(f"{context}: expected {name} value")
            if len(value)>LIST_CAPACITY:
                raise RuntimeGuardError(
                    f"PACT_GUARD_BREACH: List capacity {LIST_CAPACITY} exceeded"
                )
            return [
                self.validate_runtime_value(item,type_ref.args[0],f"{context}[{index}]")
                for index,item in enumerate(value)
            ]
        if name=="Option":
            if len(type_ref.args)!=1:
                raise RuntimeGuardError(f"{context}: invalid Option type arity")
            if not isinstance(value,dict) or set(value)!={"tag","values"}:
                raise RuntimeGuardError(f"{context}: expected tagged Option value")
            tag=value.get("tag"); payload=value.get("values")
            if tag=="OptionNone" and payload==[]:
                return {"tag":"OptionNone","values":[]}
            if tag=="OptionSome" and isinstance(payload,list) and len(payload)==1:
                return {"tag":"OptionSome","values":[
                    self.validate_runtime_value(payload[0],type_ref.args[0],f"{context}.Some")
                ]}
            if tag not in ("OptionNone","OptionSome"):
                raise RuntimeGuardError(f"{context}: unknown Option variant {tag!r}")
            raise RuntimeGuardError(f"{context}: malformed Option variant {tag!r}")
        if name=="Result":
            if len(type_ref.args)!=2:
                raise RuntimeGuardError(f"{context}: invalid Result type arity")
            if not isinstance(value,dict) or set(value)!={"tag","values"}:
                raise RuntimeGuardError(f"{context}: expected tagged Result value")
            tag=value.get("tag"); payload=value.get("values")
            if tag in ("ResultOk","ResultErr") and isinstance(payload,list) and len(payload)==1:
                payload_type=type_ref.args[0] if tag=="ResultOk" else type_ref.args[1]
                return {"tag":tag,"values":[
                    self.validate_runtime_value(payload[0],payload_type,f"{context}.{tag}")
                ]}
            if tag not in ("ResultOk","ResultErr"):
                raise RuntimeGuardError(f"{context}: unknown Result variant {tag!r}")
            raise RuntimeGuardError(f"{context}: malformed Result variant {tag!r}")
        if name in self.form_type_refs or name in self.bond_type_refs:
            fields=(
                self.form_type_refs.get(name)
                if name in self.form_type_refs else self.bond_type_refs[name]
            )
            if not isinstance(value,dict):
                raise RuntimeGuardError(f"{context}: expected {name} record")
            missing=set(fields)-set(value)
            extra=set(value)-set(fields)
            if missing or extra:
                raise RuntimeGuardError(
                    f"{context}: invalid {name} fields; missing={sorted(missing)}, extra={sorted(extra)}"
                )
            return {
                field_name:self.validate_runtime_value(
                    value[field_name],field_type,f"{context}.{field_name}"
                )
                for field_name,field_type in fields.items()
            }
        if name in self.shape_type_refs:
            if not isinstance(value,dict) or set(value)!={"tag","values"}:
                raise RuntimeGuardError(f"{context}: expected tagged {name} value")
            tag=value.get("tag")
            variants=self.shape_type_refs[name]
            if not isinstance(tag,str) or tag not in variants:
                raise RuntimeGuardError(f"{context}: unknown {name} variant {tag!r}")
            fields=variants[tag]
            payload=value.get("values")
            if not isinstance(payload,list) or len(payload)!=len(fields):
                raise RuntimeGuardError(
                    f"{context}: variant {tag} expects {len(fields)} payload value(s)"
                )
            checked=[
                self.validate_runtime_value(
                    item,field_type,f"{context}.{tag}.{field_name}"
                )
                for item,(field_name,field_type) in zip(payload,fields)
            ]
            return {"tag":tag,"values":checked}
        raise RuntimeGuardError(f"{context}: unknown runtime type {name}")

    def expr_type(self,e,types,hint=None):
        """Infer only the runtime type information needed for IntN semantics."""
        if e is None: return hint or "Unknown"
        if e.kind=="number": return hint or "Int"
        if e.kind=="text": return "Text"
        if e.kind=="bool": return "Bool"
        if e.kind=="channel": return f"channel<{e.value}>"
        if e.kind=="send": return "Bool"
        if e.kind=="receive":
            channel_type=self.expr_type(e.children[0],types) if e.children else "Unknown"
            parsed=split_generic_type(channel_type or "")
            return parsed[1][0] if parsed and parsed[0]=="channel" and len(parsed[1])==1 else "Unknown"
        if e.kind=="await":
            return self.expr_type(e.children[0],types,hint) if e.children else (hint or "Unknown")
        if e.kind=="ident":
            if e.value in types: return types[e.value]
            if e.value=="OptionNone": return "Option<Unknown>"
            if e.value in self.variant_owners: return self.variant_owners[e.value]
        if e.kind=="old": return types.get("old_"+e.value,types.get(e.value,"Unknown"))
        if e.kind=="result": return types.get("result",hint or "Unknown")
        if e.kind=="unary": return "Bool" if e.value=="!" else self.expr_type(e.children[0],types,hint)
        if e.kind=="binary":
            if e.value in ("&&","||","implies","==","!=","<","<=",">",">="): return "Bool"
            return self.numeric_operand_type(e.children[0],e.children[1],types,hint)
        if e.kind=="ite":
            return self.numeric_operand_type(e.children[1],e.children[2],types,hint)
        if e.kind=="form": return e.value
        if e.kind=="call":
            target=e.children[0]
            if target.kind=="ident" and target.value=="empty_list" and len(e.children)==1:
                return "List<Int>"
            if target.kind=="ident" and target.value=="empty_list_of" and len(e.children)==2 and e.children[1].kind=="ident":
                return f"List<{e.children[1].value}>"
            if target.kind=="ident" and target.value=="push" and len(e.children)==3:
                source_type=self.expr_type(e.children[1],types)
                parsed=split_generic_type(source_type or "")
                return source_type if parsed and parsed[0]=="List" and len(parsed[1])==1 else "Unknown"
            if target.kind=="ident" and target.value=="byte_at" and len(e.children)==3: return "Int"
            if target.kind=="ident" and target.value in ("slice","text_from_byte"): return "Text"
            if target.kind=="member" and target.value=="contains" and len(e.children)==2:
                return "Bool"
            if target.kind=="ident" and target.value=="OptionSome" and len(e.children)==2:
                return f"Option<{self.expr_type(e.children[1],types) or 'Unknown'}>"
            if target.kind=="ident" and target.value=="ResultOk" and len(e.children)==2:
                return f"Result<{self.expr_type(e.children[1],types) or 'Unknown'},Unknown>"
            if target.kind=="ident" and target.value=="ResultErr" and len(e.children)==2:
                return f"Result<Unknown,{self.expr_type(e.children[1],types) or 'Unknown'}>"
            if target.kind=="ident" and target.value=="map" and len(e.children)==3:
                option_type=self.expr_type(e.children[1],types)
                return option_type if option_type.startswith("Option<") else "Unknown"
            if target.kind=="ident" and target.value=="unwrap_or" and len(e.children)==3:
                parsed=split_generic_type(self.expr_type(e.children[1],types) or "")
                if parsed and parsed[0]=="Option" and len(parsed[1])==1:
                    return parsed[1][0]
            if target.kind=="ident" and target.value in self.variant_owners:
                return self.variant_owners[target.value]
            if target.kind=="ident" and target.value in self.acts:
                return str(self.acts[target.value].return_type)
        if e.kind=="list":
            item=self.expr_type(e.children[0],types) if e.children else "Unknown"
            return f"List<{item}>"
        if e.kind=="member" and e.value=="len": return "Int"
        return hint or "Unknown"

    @staticmethod
    def is_integer_literal(expr):
        return expr.kind=="number" or (
            expr.kind=="unary" and expr.value=="-" and len(expr.children)==1
            and expr.children[0].kind=="number"
        )

    def numeric_operand_type(self,left,right,types,hint=None):
        left_is_literal=self.is_integer_literal(left)
        right_is_literal=self.is_integer_literal(right)
        if left_is_literal and not right_is_literal:
            return self.expr_type(right,types,hint)
        if right_is_literal and not left_is_literal:
            return self.expr_type(left,types,hint)
        lt=self.expr_type(left,types,hint)
        if lt not in ("Unknown",None): return lt
        rt=self.expr_type(right,types,hint)
        return rt if rt not in ("Unknown",None) else (hint or "Int")

    def _invoke_foreign(self,name,act,args):
        binding=self.host_functions.resolve(act.foreign)
        if binding is None:
            raise RuntimeGuardError(
                f"{name}: foreign host binding {act.foreign!r} is not registered"
            )
        declared=set(act.touch or [])
        missing=sorted(binding.effects-declared)
        if missing:
            raise RuntimeGuardError(
                f"{name}: foreign binding {act.foreign!r} requires declared touch effect(s): "
                + ", ".join(missing)
            )
        try:
            result=binding.handler(tuple(args),self)
        except RuntimeGuardError:
            raise
        except Exception as exc:
            raise RuntimeGuardError(
                f"{name}: host capability {act.foreign!r} failed: {exc}"
            ) from exc
        return self.validate_runtime_value(result,act.return_type,f"{name} foreign return")

    def call(self,name,args):
        if name not in self.acts: raise RuntimeGuardError(f"unknown act {name}")
        act=self.acts[name]
        if len(args)!=len(act.params): raise RuntimeGuardError(f"{name}: wrong argument count")
        if self.call_stack:
            caller=self.acts[self.call_stack[-1]]
            caller_effects=set(caller.touch or [])
            missing=sorted(set(act.touch or [])-caller_effects)
            if missing:
                raise RuntimeGuardError(
                    f"{caller.name}: calling {name} requires propagated touch effect(s): "
                    + ", ".join(missing)
                )
        if not self.call_stack:
            self.text_arena.reset()
            self.scheduler.reset()
            self.actor_stack[:]=[0]
        self.call_stack.append(name)
        try:
            env=dict(self.seals); types=dict(self.seal_types)
            for p,v in zip(act.params,args):
                typ=str(p.type)
                env[p.name]=self.validate_runtime_value(v,p.type,f"{name} parameter {p.name}")
                types[p.name]=typ
                env["old_"+p.name]=env[p.name]; types["old_"+p.name]=typ
            start=time.monotonic()
            for ask in act.asks:
                if not self.eval_expr(ask,env,types,"Bool"):
                    raise RuntimeGuardError(f"ask guard failed in {name}: {ask.kind}")
            if act.foreign:
                value=self._invoke_foreign(name,act,[env[p.name] for p in act.params])
            else:
                try:
                    self.exec_block(act.body,env,types)
                except ReturnSignal as ret:
                    if act.return_type.name == "Text" and not act.foreign:
                        if not isinstance(ret.value, str):
                            raise RuntimeGuardError(f"{name} return: expected Text")
                        try:
                            ret.value.encode("utf-8", errors="strict")
                        except UnicodeEncodeError as exc:
                            raise RuntimeGuardError(f"{name} return: TEXT_INVALID_UTF8: Text must be valid UTF-8") from exc
                        value = ret.value
                    else:
                        value=self.validate_runtime_value(ret.value,act.return_type,f"{name} return")
                else:
                    raise RuntimeGuardError(f"{name}: missing return")
            postenv=dict(env); posttypes=dict(types)
            postenv["result"]=value; posttypes["result"]=str(act.return_type)
            for vow in act.vows:
                if not self.eval_expr(vow,postenv,posttypes,"Bool"):
                    raise RuntimeGuardError(f"vow guard failed in {name}")
            for b in act.budget_bounds:
                if b.name in ("millis","ms"):
                    limit=self.eval_expr(b.expr,env,types,"Int")
                    elapsed=(time.monotonic()-start)*1000
                    if elapsed>limit: raise RuntimeGuardError(f"RUNTIME-MONITORED budget {b.name} exceeded")
            return value
        finally:
            self.call_stack.pop()

    def eval_expr(self,e,env,types=None,hint=None):
        self.tick(); types=types or {}
        k=e.kind
        if k=="number": return self.wrap(e.value,hint or "Int")
        if k=="text":
            try:
                return self.text_arena.copy_text(e.value)
            except TextABIError as exc:
                raise RuntimeGuardError(str(exc)) from exc
        if k=="bool": return e.value
        if k=="channel":
            try:
                return self.scheduler.create_channel(str(e.value))
            except (TypeError,ValueError) as exc:
                raise RuntimeGuardError(str(exc)) from exc
        if k=="send":
            if len(e.children)!=2:
                raise RuntimeGuardError("send expects channel and payload")
            channel=self.eval_expr(e.children[0],env,types)
            if not isinstance(channel,SPSCChannel):
                raise RuntimeGuardError("send requires a channel endpoint")
            payload_type=channel.payload_type
            value_expr=e.children[1]
            is_bond=payload_type in self.bonds
            if is_bond:
                if value_expr.kind!="ident" or value_expr.value not in env or types.get(value_expr.value)!=payload_type:
                    raise RuntimeGuardError("bond channel send requires a direct owned binding")
                value=env[value_expr.value]
            else:
                value=self.eval_expr(value_expr,env,types,payload_type)
            try:
                status=channel.send(value,actor_id=self.actor_stack[-1])
            except ChannelError as exc:
                raise RuntimeGuardError(str(exc)) from exc
            if status is ChannelStatus.PENDING:
                raise RuntimeGuardError("bounded channel is full; send did not transfer ownership")
            if is_bond:
                del env[value_expr.value]
                types.pop(value_expr.value,None)
            return True
        if k=="receive":
            if len(e.children)!=1:
                raise RuntimeGuardError("receive expects one channel endpoint")
            channel=self.eval_expr(e.children[0],env,types)
            if not isinstance(channel,SPSCChannel):
                raise RuntimeGuardError("receive requires a channel endpoint")
            try:
                result=channel.receive(actor_id=self.actor_stack[-1])
            except ChannelError as exc:
                raise RuntimeGuardError(str(exc)) from exc
            if result.status is ChannelStatus.PENDING:
                raise RuntimeGuardError("receive is pending; use await receive[channel]")
            return result.value
        if k=="await":
            if len(e.children)!=1:
                raise RuntimeGuardError("await expects one operation")
            operation=e.children[0]
            if operation.kind=="receive" and len(operation.children)==1:
                channel=self.eval_expr(operation.children[0],env,types)
                if not isinstance(channel,SPSCChannel):
                    raise RuntimeGuardError("await receive requires a channel endpoint")
                try:
                    return self.scheduler.await_receive(channel,self.actor_stack[-1])
                except (ChannelError,SchedulerDeadlock) as exc:
                    raise RuntimeGuardError(str(exc)) from exc
            return self.eval_expr(operation,env,types,hint)
        if k=="ident":
            if e.value in env: return env[e.value]
            if e.value=="OptionNone": return {"tag":"OptionNone","values":[]}
            if e.value in ("OptionSome","ResultOk","ResultErr"):
                raise RuntimeGuardError(f"variant {e.value} requires one payload argument")
            if e.value in self.variant_owners:
                shape_name=self.variant_owners[e.value]
                if self.shapes[shape_name][e.value]:
                    raise RuntimeGuardError(f"variant {e.value} requires payload arguments")
                return {"tag":e.value,"values":[]}
            raise RuntimeGuardError(f"unbound name {e.value}")
        if k=="result":
            if "result" not in env: raise RuntimeGuardError("result is only available in vow")
            return env["result"]
        if k=="old":
            key="old_"+e.value
            if key not in env: raise RuntimeGuardError(f"old({e.value}) is unavailable")
            return env[key]
        if k=="unary":
            operand_type=self.expr_type(e.children[0],types,hint)
            value=self.eval_expr(e.children[0],env,types,operand_type)
            return not value if e.value=="!" else self.wrap(-value,operand_type)
        if k=="binary":
            op=e.value
            if op in ("&&","||","implies"):
                left=self.eval_expr(e.children[0],env,types,"Bool")
                if op=="&&" and not left: return False
                if op=="||" and left: return True
                right=self.eval_expr(e.children[1],env,types,"Bool")
                if op=="&&": return bool(left and right)
                if op=="||": return bool(left or right)
                return (not left) or bool(right)
            operand_type=self.numeric_operand_type(e.children[0],e.children[1],types,hint)
            a=self.eval_expr(e.children[0],env,types,operand_type)
            b=self.eval_expr(e.children[1],env,types,operand_type)
            if op=="+":
                if operand_type=="Text":
                    try:
                        return self.text_arena.copy_text(a+b)
                    except TextABIError as exc:
                        raise RuntimeGuardError(str(exc)) from exc
                return self.wrap(a+b,operand_type)
            if op=="-": return self.wrap(a-b,operand_type)
            if op=="*": return self.wrap(a*b,operand_type)
            if op=="/":
                if b==0: raise RuntimeGuardError("division by zero")
                q=abs(a)//abs(b); value=-q if (a<0)!=(b<0) else q
                return self.wrap(value,operand_type)
            if op=="%":
                if b==0: raise RuntimeGuardError("modulo by zero")
                q=abs(a)//abs(b); q=-q if (a<0)!=(b<0) else q
                return self.wrap(a-q*b,operand_type)
            if op=="==": return a==b
            if op=="!=": return a!=b
            if op=="<": return a<b
            if op=="<=": return a<=b
            if op==">": return a>b
            if op==">=": return a>=b
        if k=="ite":
            branch_type=self.numeric_operand_type(e.children[1],e.children[2],types,hint)
            condition=self.eval_expr(e.children[0],env,types,"Bool")
            branch=e.children[1] if condition else e.children[2]
            return self.eval_expr(branch,env,types,branch_type)
        if k=="list":
            values=[self.eval_expr(x,env,types,"Int") for x in e.children]
            if len(values)>LIST_CAPACITY:
                raise RuntimeGuardError(
                    f"PACT_GUARD_BREACH: List capacity {LIST_CAPACITY} exceeded"
                )
            if any(isinstance(value,bool) or not isinstance(value,int) for value in values):
                raise RuntimeGuardError("List<Int> literal requires Int elements")
            return values
        if k=="member":
            obj=self.eval_expr(e.children[0],env,types)
            if e.value=="len":
                return len(obj.encode("utf-8")) if isinstance(obj,str) else len(obj)
            if isinstance(obj,dict): return obj[e.value]
            raise RuntimeGuardError(f"member {e.value} not available")
        if k=="call":
            target=e.children[0]
            if target.kind=="ident" and target.value=="empty_list":
                if len(e.children)!=1:
                    raise RuntimeGuardError("empty_list expects no arguments")
                return []
            if target.kind=="ident" and target.value=="empty_list_of":
                if len(e.children)!=2 or e.children[1].kind!="ident":
                    raise RuntimeGuardError("empty_list_of expects exactly one type name")
                return []
            if target.kind=="ident" and target.value=="push":
                if len(e.children)!=3:
                    raise RuntimeGuardError("push expects List<T> and one element")
                source_type=self.expr_type(e.children[1],types,hint)
                parsed_source=split_generic_type(source_type or "")
                if parsed_source is None or parsed_source[0]!="List" or len(parsed_source[1])!=1:
                    raise RuntimeGuardError(f"push requires List<T>, got {source_type}")
                source_ref=runtime_type_ref(source_type)
                element_ref=source_ref.args[0]
                element_type=str(element_ref)
                source=self.eval_expr(e.children[1],env,types,source_type)
                source=self.validate_runtime_value(source,source_ref,"push source")
                if len(source)>=LIST_CAPACITY:
                    raise RuntimeGuardError(
                        f"PACT_GUARD_BREACH: {source_type} capacity {LIST_CAPACITY} exceeded"
                    )
                value=self.eval_expr(e.children[2],env,types,element_type)
                value=self.validate_runtime_value(value,element_ref,"push element")
                # Deep validation returns a fresh List<T>; append never mutates source aliases.
                result=list(source)
                result.append(value)
                return result
            if target.kind=="ident" and target.value in ("byte_at","slice","text_from_byte"):
                name=target.value
                arity={"byte_at":2,"slice":3,"text_from_byte":1}[name]
                if len(e.children)-1!=arity:
                    raise RuntimeGuardError(f"{name} expects {arity} argument(s)")
                try:
                    if name=="byte_at":
                        value=self.eval_expr(e.children[1],env,types,"Text")
                        index=self.eval_expr(e.children[2],env,types,"Int")
                        if not isinstance(value,str) or isinstance(index,bool) or not isinstance(index,int):
                            raise RuntimeGuardError("byte_at requires Text and Int")
                        raw=value.encode("utf-8",errors="strict")
                        if index<0 or index>=len(raw):
                            raise RuntimeGuardError("PACT_GUARD_BREACH: byte_at index out of bounds")
                        return raw[index]
                    if name=="slice":
                        value=self.eval_expr(e.children[1],env,types,"Text")
                        start=self.eval_expr(e.children[2],env,types,"Int")
                        end=self.eval_expr(e.children[3],env,types,"Int")
                        if not isinstance(value,str) or any(isinstance(x,bool) or not isinstance(x,int) for x in (start,end)):
                            raise RuntimeGuardError("slice requires Text and Int bounds")
                        raw=value.encode("utf-8",errors="strict")
                        if start<0 or end<start or end>len(raw):
                            raise RuntimeGuardError("PACT_GUARD_BREACH: slice bounds out of range")
                        try:
                            result=raw[start:end].decode("utf-8",errors="strict")
                            return self.text_arena.copy_text(result)
                        except UnicodeDecodeError as exc:
                            raise RuntimeGuardError("TEXT_INVALID_UTF8: slice splits a UTF-8 code point") from exc
                    value=self.eval_expr(e.children[1],env,types,"Int")
                    if isinstance(value,bool) or not isinstance(value,int) or value<0 or value>127:
                        raise RuntimeGuardError("PACT_GUARD_BREACH: text_from_byte requires ASCII byte 0..127")
                    return self.text_arena.copy_text(bytes((value,)).decode("ascii"))
                except TextABIError as exc:
                    raise RuntimeGuardError(str(exc)) from exc
            if target.kind=="member" and target.value=="contains":
                if len(e.children)!=2:
                    raise RuntimeGuardError("Text.contains expects exactly one Text argument")
                haystack=self.eval_expr(target.children[0],env,types,"Text")
                needle=self.eval_expr(e.children[1],env,types,"Text")
                if not isinstance(haystack,str) or not isinstance(needle,str):
                    raise RuntimeGuardError("Text.contains requires Text operands")
                try:
                    return needle.encode("utf-8") in haystack.encode("utf-8")
                except UnicodeEncodeError as exc:
                    raise RuntimeGuardError("Text.contains requires valid UTF-8 operands") from exc
            if target.kind=="ident" and target.value in ("OptionSome","ResultOk","ResultErr"):
                if len(e.children)!=2:
                    raise RuntimeGuardError(f"variant {target.value} expects one payload argument")
                payload=self.eval_expr(e.children[1],env,types)
                return {"tag":target.value,"values":[payload]}
            if target.kind=="ident" and target.value=="map":
                if len(e.children)!=3:
                    raise RuntimeGuardError("map expects Option<T> and a named total primitive callback")
                option=self.eval_expr(e.children[1],env,types)
                callback_expr=e.children[2]
                if callback_expr.kind!="ident" or callback_expr.value not in self.acts or callback_expr.value in env:
                    raise RuntimeGuardError("map callback must be an unshadowed act name")
                callback=self.acts[callback_expr.value]
                if not self._is_total_primitive_callback(callback):
                    raise RuntimeGuardError("map callback is outside the total primitive callback whitelist")
                if isinstance(option,dict) and option.get("tag")=="OptionNone" and option.get("values")==[]:
                    return {"tag":"OptionNone","values":[]}
                if isinstance(option,dict) and option.get("tag")=="OptionSome" and len(option.get("values",[]))==1:
                    mapped=self.call(callback_expr.value,[option["values"][0]])
                    return {"tag":"OptionSome","values":[mapped]}
                raise RuntimeGuardError("map received a malformed Option value")
            if target.kind=="ident" and target.value=="unwrap_or":
                if len(e.children)!=3:
                    raise RuntimeGuardError("unwrap_or expects an Option and a default value")
                option=self.eval_expr(e.children[1],env,types)
                default=self.eval_expr(e.children[2],env,types)
                if isinstance(option,dict) and option.get("tag")=="OptionSome" and len(option.get("values",[]))==1:
                    return option["values"][0]
                if isinstance(option,dict) and option.get("tag")=="OptionNone" and option.get("values")==[]:
                    return default
                raise RuntimeGuardError("unwrap_or received a malformed Option value")
            if target.kind=="ident" and target.value in self.variant_owners:
                shape_name=self.variant_owners[target.value]
                fields=self.shapes[shape_name][target.value]
                args=e.children[1:]
                if len(args)!=len(fields):
                    raise RuntimeGuardError(
                        f"variant {target.value} expects {len(fields)} payload argument(s), got {len(args)}"
                    )
                values=[
                    self.eval_expr(arg,env,types,field_type)
                    for arg,(_,field_type) in zip(args,fields)
                ]
                return {"tag":target.value,"values":values}
            if target.kind=="ident" and target.value in self.acts:
                act=self.acts[target.value]
                args=[self.eval_expr(x,env,types,str(p.type)) for x,p in zip(e.children[1:],act.params)]
                return self.call(target.value,args)
            args=[self.eval_expr(x,env,types,"Int") for x in e.children[1:]]
            value=self.eval_expr(target,env,types)
            if len(args)==1 and isinstance(value,list):
                idx=args[0]
                if idx<0 or idx>=len(value): raise RuntimeGuardError("list index out of bounds")
                return value[idx]
        if k=="form": return {x.value:self.eval_expr(x.children[0],env,types) for x in e.children}
        if k=="variant": return {"tag":e.value,"values":[self.eval_expr(x,env,types) for x in e.children]}
        raise RuntimeGuardError(f"unsupported expression {k}")

    def exec_block(self,body,env,types):
        for s in body:
            self.tick()
            if s.kind=="hold":
                if s.name in env: raise RuntimeGuardError(f"duplicate binding {s.name}")
                typ=str(s.type) if s.type else self.expr_type(s.expr,types)
                env[s.name]=self.wrap(self.eval_expr(s.expr,env,types,typ),typ); types[s.name]=typ
            elif s.kind=="assign":
                if s.name not in env: raise RuntimeGuardError(f"assignment to unknown binding {s.name}")
                typ=types.get(s.name,"Unknown")
                env[s.name]=self.wrap(self.eval_expr(s.expr,env,types,typ),typ)
            elif s.kind=="give": raise ReturnSignal(self.eval_expr(s.expr,env,types))
            elif s.kind=="proof":
                for q in s.body:
                    if not self.eval_expr(q.expr,env,types,"Bool"): raise RuntimeGuardError("proof assertion failed")
            elif s.kind=="assumed": continue
            elif s.kind=="spawn":
                child_env={}
                child_types={}
                for name,value_type in types.items():
                    if name not in env:
                        continue
                    if (
                        value_type.startswith("channel<")
                        or value_type in ("Bool","Text","Int","Int8","Int16","Int32","Int64")
                    ):
                        child_env[name]=env[name]
                        child_types[name]=value_type
                for moved_name in s.moves:
                    if moved_name not in env or moved_name not in types:
                        raise RuntimeGuardError(f"spawn move {moved_name} is not owned by the parent actor")
                    child_env[moved_name]=env.pop(moved_name)
                    child_types[moved_name]=types.pop(moved_name)
                def run_child(actor_id, body=s.body, actor_env=child_env, actor_types=child_types):
                    self.actor_stack.append(actor_id)
                    try:
                        self.exec_block(body,actor_env,actor_types)
                    except ReturnSignal as ret:
                        self.scheduler.results[actor_id]=ret.value
                    finally:
                        self.actor_stack.pop()
                self.scheduler.spawn(run_child,name=s.name or "actor")
            elif s.kind=="loop":
                while self.eval_expr(s.expr,env,types,"Bool"):
                    nested=dict(env); nested_types=dict(types)
                    self.exec_block(s.body,nested,nested_types)
                    for name in env:
                        if name in nested: env[name]=nested[name]
            elif s.kind=="iter":
                collection_type=self.expr_type(s.expr,types)
                item_type=collection_type[5:-1] if collection_type.startswith("List<") else "Unknown"
                for item in self.eval_expr(s.expr,env,types):
                    nested=dict(env); nested_types=dict(types)
                    nested[s.name]=item; nested_types[s.name]=item_type
                    self.exec_block(s.body,nested,nested_types)
                    # Persist writes to outer bindings, but keep the iteration binder local.
                    for name in env:
                        if name in nested: env[name]=nested[name]
                    for name in types:
                        if name in nested_types: types[name]=nested_types[name]
            elif s.kind=="match":
                value=self.eval_expr(s.expr,env,types)
                scrutinee_type=self.expr_type(s.expr,types)
                matched=False
                for pattern,arm in s.arms:
                    nested=dict(env); nested_types=dict(types)
                    if self.match_pattern(pattern,value,nested,nested_types,scrutinee_type):
                        matched=True
                        if isinstance(arm,list): self.exec_block(arm,nested,nested_types)
                        else: self.eval_expr(arm,nested,nested_types)
                        # Persist writes to outer bindings; pattern binders remain arm-local.
                        for name in env:
                            if name in nested: env[name]=nested[name]
                        for name in types:
                            if name in nested_types: types[name]=nested_types[name]
                        break
                if not matched:
                    raise RuntimeGuardError(f"non-exhaustive match at runtime for {scrutinee_type}")
            elif s.kind in ("expr","flow_expr") and s.expr:
                self.eval_expr(s.expr,env,types)

    def match_pattern(self,pattern,value,env,types,scrutinee_type="Unknown"):
        if pattern=="_":
            return True
        if not isinstance(pattern,Expr):
            return False
        if pattern.kind=="binding":
            variants=self._variants_for_type(scrutinee_type)
            if pattern.value in variants:
                return (
                    not variants[pattern.value]
                    and isinstance(value,dict)
                    and value.get("tag")==pattern.value
                )
            env[pattern.value]=value
            types[pattern.value]=scrutinee_type
            return True
        if pattern.kind=="variant":
            variants=self._variants_for_type(scrutinee_type)
            fields=variants.get(pattern.value)
            if fields is None or not isinstance(value,dict) or value.get("tag")!=pattern.value:
                return False
            payload=value.get("values",[])
            if len(payload)!=len(fields) or len(pattern.children)!=len(fields):
                return False
            for child,field_value,(_,field_type) in zip(pattern.children,payload,fields):
                if not self.match_pattern(child,field_value,env,types,field_type):
                    return False
            return True
        if pattern.kind in ("number","text","bool"):
            return self.eval_expr(pattern,env,types)==value
        return False

def run_program(program,act_name=None,args=None,host_functions=None):
    interpreter=Interpreter(program,host_functions=host_functions)
    candidates=[a for a in program.acts if len(a.params)==0]
    name=act_name or ("main" if "main" in interpreter.acts else candidates[0].name if candidates else None)
    if name is None: raise RuntimeGuardError("no zero-argument entry act; specify --act and --args")
    return interpreter.call(name,args or [])
