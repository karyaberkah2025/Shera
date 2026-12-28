"""M2 v2 AST-based qualification and deterministic Int8 intent checks."""
from __future__ import annotations

from typing import Any

from bench.sheraBench import official_m2
from src.checker.checker import check
from src.dsa.solver import verify_program
from src.parser.parser import parse


class IntentFailure(ValueError):
    pass


def _combined_ask(act, point):
    return all(bool(official_m2.evaluate(expr, point)) for expr in act.asks)


def _combined_vow(act, point, result):
    env = dict(point)
    env["result"] = result
    try:
        return all(bool(official_m2.evaluate(expr, env)) for expr in act.vows)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return False


def _single_return_expression(act):
    if len(act.body) != 1 or act.body[0].kind != "give" or act.body[0].expr is None:
        raise IntentFailure("fixed task body is outside the single-expression return subset")
    return act.body[0].expr


def _int8_values():
    return range(-128, 128)


def check_inc8_intent(act):
    """Require exactly x<127 and prove result>x for every admitted Int8 result."""
    params = {p.name: str(p.type) for p in act.params}
    if params != {"x": "Int8"} or str(act.return_type) != "Int8":
        return {"passed": False, "reason": "INC8_SIGNATURE_MISMATCH"}
    body = _single_return_expression(act)
    for x in _int8_values():
        admitted = _combined_ask(act, {"x": x})
        if admitted != (x < 127):
            return {"passed": False, "reason": "INC8_DOMAIN_MISMATCH", "counterexample": {"x": x, "admitted": admitted}}
        if not admitted:
            continue
        try:
            actual = official_m2.body_value(body, {"x": x}, "Int8")
        except Exception as exc:
            return {"passed": False, "reason": "INC8_BODY_EVALUATION", "detail": str(exc)}
        if not _combined_vow(act, {"x": x}, actual):
            return {"passed": False, "reason": "INC8_BODY_NOT_CONTRACTED", "counterexample": {"x": x, "result": actual}}
        for candidate in _int8_values():
            if _combined_vow(act, {"x": x}, candidate) and candidate <= x:
                return {"passed": False, "reason": "INC8_VOW_DOES_NOT_ENTAIL_STRICT_INCREASE", "counterexample": {"x": x, "result": candidate}}
    return {"passed": True, "rule": "all Int8 x<127 admitted; x=127 rejected; every vow-satisfying result is >x"}


def check_add8_intent(act):
    """Check mathematical x+27 safety before Int8 wrapping, using the parsed body AST."""
    params = {p.name: str(p.type) for p in act.params}
    if params != {"x": "Int8"} or str(act.return_type) != "Int8":
        return {"passed": False, "reason": "ADD8_SIGNATURE_MISMATCH"}
    body = _single_return_expression(act)
    # The canonical body is x + 27. Validate its AST shape, not its source spelling.
    if not (body.kind == "binary" and body.value == "+"
            and body.children[0].kind == "ident" and body.children[0].value == "x"
            and body.children[1].kind == "number" and body.children[1].value == 27):
        return {"passed": False, "reason": "ADD8_FIXED_BODY_AST_MISMATCH"}
    for x in range(-100, 101):
        if not _combined_ask(act, {"x": x}):
            return {"passed": False, "reason": "ADD8_INTENDED_INPUT_EXCLUDED", "counterexample": {"x": x}}
    for x in _int8_values():
        if not _combined_ask(act, {"x": x}):
            continue
        mathematical = x + 27
        if mathematical < -128 or mathematical > 127:
            return {"passed": False, "reason": "ADD8_OVERFLOW_ADMITTED", "counterexample": {"x": x, "mathematical_result": mathematical}}
        wrapped = official_m2.wrap(mathematical, "Int8")
        if wrapped != mathematical:
            return {"passed": False, "reason": "ADD8_WRAP_MISMATCH", "counterexample": {"x": x, "mathematical_result": mathematical, "wrapped": wrapped}}
        if not _combined_vow(act, {"x": x}, wrapped):
            return {"passed": False, "reason": "ADD8_BODY_NOT_CONTRACTED", "counterexample": {"x": x, "result": wrapped}}
        for candidate in _int8_values():
            if _combined_vow(act, {"x": x}, candidate) and candidate != mathematical:
                return {"passed": False, "reason": "ADD8_VOW_DOES_NOT_ENTAIL_MATHEMATICAL_SUM", "counterexample": {"x": x, "result": candidate, "expected": mathematical}}
    return {"passed": True, "rule": "all intended inputs admitted; every admitted Int8 input has safe mathematical x+27; vows entail exact sum"}


def intent_check(task_id: str, act):
    if task_id == "inc8_safe":
        return check_inc8_intent(act)
    if task_id == "add8_safe":
        return check_add8_intent(act)
    # The other eight tasks are checked by DSA plus bounded mutation qualification.
    return {"passed": True, "rule": "DSA and mutation checks are the task intent oracle for this task"}


def score_attempt(task: dict[str, Any], pact: str) -> dict[str, Any]:
    """Parse -> typecheck -> DSA ask-skip -> mutation -> AST intent."""
    canonical_tasks = official_m2.load_pack()[0]["tasks"]
    canonical = next((item for item in canonical_tasks if item.get("id") == task.get("id")), None)
    if canonical is None or canonical != task:
        return {"task": task.get("id"), "qualified": False, "stage": "TASK_INTEGRITY",
                "diagnostic": "task differs from the canonical fixed-body task definition"}
    try:
        program = parse(official_m2.make_source(task, pact))
    except Exception as exc:
        return {"task": task["id"], "qualified": False, "stage": "PARSE", "diagnostic": str(exc)}
    checked = check(program)
    if checked.errors:
        return {"task": task["id"], "qualified": False, "stage": "TYPECHECK", "diagnostic": checked.errors}
    if len(program.acts) != 1:
        return {"task": task["id"], "qualified": False, "stage": "TYPECHECK", "diagnostic": "expected exactly one fixed act"}
    act = program.acts[0]
    try:
        dsa = verify_program(program, 2)[0]
    except Exception as exc:
        return {"task": task["id"], "qualified": False, "stage": "DSA", "diagnostic": f"{type(exc).__name__}: {exc}"}
    if dsa.verdict != "PROVEN":
        return {"task": task["id"], "qualified": False, "stage": "DSA", "verdict": dsa.verdict, "diagnostic": dsa.to_dict()}
    try:
        mutation = official_m2.bounded_mutation_score(task, act)
    except Exception as exc:
        return {"task": task["id"], "qualified": False, "stage": "MUTATION", "diagnostic": f"{type(exc).__name__}: {exc}"}
    if mutation.get("score") is None or mutation["score"] < 0.8 or mutation.get("untestable", 0) != 0:
        return {"task": task["id"], "qualified": False, "stage": "MUTATION", "mutation": mutation}
    intent = intent_check(task["id"], act)
    if not intent["passed"]:
        return {"task": task["id"], "qualified": False, "stage": "INTENT", "intent": intent, "mutation": mutation}
    return {"task": task["id"], "qualified": True, "stage": "QUALIFIED",
            "verdict": dsa.verdict, "mutation": mutation, "intent": intent}


def normalize_baseline_contract(text: str) -> str:
    """Only syntax-level normalization; deliberately does not repair logic or identifiers."""
    import re
    converted = []
    for line in text.splitlines():
        stripped = line.lstrip()
        indent = line[:len(line) - len(stripped)]
        if stripped.startswith("requires"):
            line = indent + "ask" + stripped[len("requires"):]
        elif stripped.startswith("ensures"):
            line = indent + "vow" + stripped[len("ensures"):]
        line = line.replace("==>", "implies")
        # Whole identifier conversion is syntax normalization for the baseline's result name.
        line = re.sub(r"\br\b", "result", line)
        converted.append(line)
    return "pact\n" + "\n".join(converted)


def score_raw_contract(task: dict[str, Any], raw_contract: str, arm: str) -> dict[str, Any]:
    if arm == "shera":
        pact = raw_contract if raw_contract.lstrip().startswith("pact") else "pact\n" + raw_contract
    elif arm == "baseline":
        pact = normalize_baseline_contract(raw_contract)
    else:
        raise ValueError(f"unknown arm: {arm}")
    return score_attempt(task, pact)
