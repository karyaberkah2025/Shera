from __future__ import annotations
from src.ast.nodes import *

def serialize_guard_expr(expr):
    """Preserve the complete contract expression as structured AST data."""
    return {
        "kind": expr.kind,
        "value": expr.value,
        "children": [serialize_guard_expr(child) for child in getattr(expr, "children", ())],
    }

def lower_act(act,tier,report=None,tier_policy=None):
    # A static guard is removable only when the selected verifier returns PROVEN.
    verified=bool(tier in (2,3) and report and report.get("verdict")=="PROVEN")
    if tier_policy=="auto-v1":
        label="verified" if verified else "unknown"
    else:
        label={1:"unverified",2:"verified-partial",3:"verified" if verified else "unknown"}[tier]
    guards=[]
    if tier==1 or not verified:
        guards.extend([{"kind":"ask","expr":serialize_guard_expr(expr)} for expr in act.asks])
        guards.extend([{"kind":"vow","expr":serialize_guard_expr(expr)} for expr in act.vows])
    lowered={"act":act.name,"tier":tier,"binary_label":label,"guards":guards,
            "runtime_monitored":[{"name":b.name,"label":"RUNTIME-MONITORED"} for b in act.budget_bounds],
            "proof_bounds":{"status":"ignored-and-recorded" if tier==1 else "requires-static-proof","items":[b.name for b in act.proof_bounds]}}
    if tier_policy: lowered["tier_policy"]=tier_policy
    return lowered
