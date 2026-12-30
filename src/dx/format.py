from __future__ import annotations
from src.ast.nodes import Program, Expr, Stmt
from src.parser.parser import parse

def _expr(node, parent=0):
    if node is None: return ""
    k=node.kind
    if k=="number": return str(node.value)
    if k=="text":
        import json
        return json.dumps(node.value, ensure_ascii=False)
    if k=="bool": return "true" if node.value else "false"
    if k in ("ident","binding"): return str(node.value)
    if k=="result": return "result"
    if k=="old": return f"old({node.value})"
    if k=="list": return "["+", ".join(_expr(x) for x in node.children)+"]"
    if k=="form": return str(node.value)+"{"+", ".join(f"{x.value} = {_expr(x.children[0])}" for x in node.children)+"}"
    if k=="member": return _expr(node.children[0],8)+"."+str(node.value)
    if k=="call": return _expr(node.children[0],8)+"["+", ".join(_expr(x) for x in node.children[1:])+"]"
    if k=="unary":
        value=str(node.value)+_expr(node.children[0],7)
        return "("+value+")" if parent>7 else value
    if k=="ite":
        value=f"flow {_expr(node.children[0])} then {_expr(node.children[1])} else {_expr(node.children[2])}"
        return "("+value+")" if parent>1 else value
    if k=="variant": return str(node.value)+"["+", ".join(_expr(x) for x in node.children)+"]"
    if k=="binary":
        prec={"implies":1,"||":2,"&&":3,"==":4,"!=":4,"<":4,"<=":4,">":4,">=":4,"+":5,"-":5,"*":6,"/":6,"%":6}.get(node.value,0)
        right=prec if node.value=="implies" else prec+1
        value=f"{_expr(node.children[0],prec)} {node.value} {_expr(node.children[1],right)}"
        return "("+value+")" if prec<parent else value
    return str(node.value) if node.value is not None else k

def _block_fields(fields):
    if not fields: return "{}"
    return "{\n"+",\n".join("  "+x.name+" ~ "+str(x.type) for x in fields)+"\n}"

def _stmt(s, indent):
    p=" "*indent
    if s.kind=="hold": return [p+"hold "+s.name+(" ~ "+str(s.type) if s.type else "")+" = "+_expr(s.expr)]
    if s.kind=="assign": return [p+s.name+" = "+_expr(s.expr)]
    if s.kind=="give": return [p+"give "+_expr(s.expr)]
    if s.kind=="assumed": return [p+"assumed "+_expr(s.expr)]
    if s.kind=="expr": return [p+_expr(s.expr)]
    if s.kind=="proof":
        out=[p+"proof {"]
        out += [p+"  assert "+_expr(x.expr) for x in s.body]
        return out+[p+"}"]
    if s.kind=="flow_expr": return [p+_expr(s.expr)]
    if s.kind in ("loop","iter"):
        head="flow "+_expr(s.expr)
        if s.kind=="iter": head+=" |"+s.name+"|"
        out=[p+head+" {"]
        for x in s.body: out.extend(_stmt(x,indent+2))
        return out+[p+"}"]
    if s.kind=="match":
        out=[p+"flow "+_expr(s.expr)]
        for pattern,value in s.arms:
            pat=_expr(pattern) if isinstance(pattern,Expr) else str(pattern)
            if isinstance(value,list):
                out.append(p+"| "+pat+" -> {")
                for x in value: out.extend(_stmt(x,indent+2))
                out.append(p+"}")
            else: out.append(p+"| "+pat+" -> "+_expr(value))
        return out
    return [p+"-- unsupported statement: "+s.kind]

def format_program(program):
    lines=["realm "+program.realm]
    lines += ["bring "+x for x in program.brings]
    for form in program.forms:
        lines.append("")
        if getattr(form,"doc_string",""):
            lines += ["/// "+line for line in form.doc_string.splitlines()]
        lines.append("form "+form.name+" "+_block_fields(form.fields))
    for bond in program.bonds: lines += ["", "bond "+bond.name+" "+_block_fields(bond.fields)]
    for shape in program.shapes:
        lines += ["", "shape "+shape.name+" {"]
        for i,(name,fields) in enumerate(shape.variants):
            suffix=" ["+", ".join(x.name+" ~ "+str(x.type) for x in fields)+"]" if fields else ""
            lines.append("  "+name+suffix+("," if i<len(shape.variants)-1 else ""))
        lines.append("}")
    for seal in program.seals: lines += ["", f"seal {seal.name} ~ {seal.type} = {_expr(seal.value)}"]
    for act in program.acts:
        lines.append("")
        if getattr(act,"doc_string",""):
            lines += ["/// "+line for line in act.doc_string.splitlines()]
        generic="["+ ", ".join(x.name+" ~ "+x.trait for x in act.generic_params)+"]" if act.generic_params else ""
        params=", ".join(x.name+" ~ "+str(x.type) for x in act.params)
        lines.append(f"act {act.name}{generic}[{params}] give {act.return_type}")
        if act.asks or act.vows:
            lines.append("pact")
            lines += ["  ask "+_expr(x) for x in act.asks]
            lines += ["  vow "+_expr(x) for x in act.vows]
        if act.touch is not None: lines.append("touch ["+", ".join(act.touch)+"]")
        for label,bounds in (("proof",act.proof_bounds),("budget",act.budget_bounds)):
            if bounds:
                lines.append(label+" bounds {")
                lines += ["  "+b.name+" "+b.op+" "+_expr(b.expr) for b in bounds]
                lines.append("}")
        if act.foreign is not None:
            import json
            lines.append("foreign "+json.dumps(act.foreign,ensure_ascii=False))
        lines.append("{")
        for stmt in act.body: lines.extend(_stmt(stmt,2))
        lines.append("}")
    return "\n".join(lines).rstrip()+"\n"

def format_source(source):
    return format_program(parse(source))
