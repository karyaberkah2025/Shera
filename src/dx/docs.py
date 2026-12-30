from __future__ import annotations
import json
from src.ast.nodes import Program
from src.dx.format import _expr

def extract_docs(program: Program):
    entries=[]
    for act in program.acts:
        entries.append({"kind":"act","name":act.name,
          "params":[{"name":p.name,"type":str(p.type)} for p in act.params],
          "return_type":str(act.return_type),
          "pact":{"ask":[_expr(x) for x in act.asks],"vow":[_expr(x) for x in act.vows]},
          "doc_string":getattr(act,"doc_string","")})
    for form in program.forms:
        entries.append({"kind":"form","name":form.name,
          "params":[{"name":f.name,"type":str(f.type)} for f in form.fields],
          "return_type":None,"pact":{"ask":[],"vow":[]},
          "doc_string":getattr(form,"doc_string","")})
    return entries

def render_docs(program, output_format="json"):
    entries=extract_docs(program)
    if output_format=="json": return json.dumps(entries,indent=2,ensure_ascii=False)+"\n"
    lines=["# "+program.realm,""]
    for item in entries:
        lines += ["## "+item["kind"]+" "+item["name"],""]
        if item["doc_string"]: lines += [item["doc_string"],""]
        if item["params"]:
            lines.append("Parameters:")
            lines += ["- "+p["name"]+": "+p["type"] for p in item["params"]]
            lines.append("")
        if item["return_type"]: lines += ["Returns: "+item["return_type"],""]
        for key in ("ask","vow"):
            lines += ["- "+key+": "+x for x in item["pact"][key]]
        lines.append("")
    return "\n".join(lines).rstrip()+"\n"
