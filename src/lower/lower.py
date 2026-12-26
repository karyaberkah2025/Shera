from __future__ import annotations
from src.ast.nodes import *

def lower_act(act,tier,report=None):
    verified=bool(report and report.get("verdict")=="PROVEN")
    label={1:"unverified",2:"verified-partial",3:"verified"}[tier]
    guards=[]
    if tier==1 or not verified:
        guards.extend([{"kind":"ask","expr":str(i)} for i,_ in enumerate(act.asks)])
        guards.extend([{"kind":"vow","expr":str(i)} for i,_ in enumerate(act.vows)])
    return {"act":act.name,"tier":tier,"binary_label":label,"guards":guards,
            "runtime_monitored":[{"name":b.name,"label":"RUNTIME-MONITORED"} for b in act.budget_bounds],
            "proof_bounds":{"status":"ignored-and-recorded" if tier==1 else "requires-static-proof","items":[b.name for b in act.proof_bounds]}}
