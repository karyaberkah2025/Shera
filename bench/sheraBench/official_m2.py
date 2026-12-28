"""Official Qwen M2 fixed-body, pact-only evaluator.

DSA verdicts are unbounded symbolic proofs. Mutation equivalence and mutant
killing are separately evaluated over each task's declared finite domain and
are always labelled BOUNDED. Model responses contain only pact blocks.
"""
from __future__ import annotations
import copy, hashlib, itertools, json
from pathlib import Path
from src.checker.checker import check
from src.dsa.solver import verify_program
from src.parser.parser import parse

ROOT = Path(__file__).resolve().parents[2]
TASK_PATH = ROOT / "bench/sheraBench/tasks.json"
MANIFEST_PATH = ROOT / "bench/sheraBench/official_m2/manifest.json"
MUTANT_CLASSES = ("op_swap", "const_pm1", "branch_swap", "var_swap", "drop_neg")
OP_SWAP = {"+":"-", "-":"+", "*":"/", "/":"*", "%":"/", ">":">=", ">=":">", "<":"<=", "<=":"<", "==":"!=", "!=":"=="}


def load_pack():
    pack = json.loads(TASK_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    raw = json.dumps(pack, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != manifest.get("source_artifact_sha256"):
        raise ValueError("official M2 task-set SHA-256 mismatch")
    if pack.get("mutant_classes") != list(MUTANT_CLASSES):
        raise ValueError("official M2 mutant-class inventory mismatch")
    for task in pack["tasks"]:
        actual = hashlib.sha3_256(task["body"].encode("utf-8")).hexdigest()
        if actual != manifest.get("body_hashes", {}).get(task["id"]):
            raise ValueError(f"{task['id']}: fixed body SHA3-256 mismatch")
    return pack, manifest, digest


def domain(task):
    dimensions = []
    for param in task["params"]:
        values = task["domain"][param["name"]]
        if values == "full_int8": values = range(-128, 128)
        elif values == "range_int8_-100_100": values = range(-100, 101)
        elif not isinstance(values, list): raise ValueError(f"unsupported domain macro: {values!r}")
        dimensions.append((param["name"], tuple(values)))
    return [dict(zip((name for name, _ in dimensions), row))
            for row in itertools.product(*(values for _, values in dimensions))]


def make_source(task, pact):
    if not isinstance(pact, str) or not pact.strip():
        raise ValueError("pact must be non-empty text")
    lines = pact.strip().splitlines()
    if lines[0].strip() != "pact":
        raise ValueError("response must contain only a pact block beginning with 'pact'")
    params = ", ".join(f"{p['name']} ~ {p['type']}" for p in task["params"])
    pact_text = "\n".join("    " + line.strip() for line in lines)
    return (f"realm official_m2.{task['id']}\n"
            f"act {task['id']} [{params}] give {task['return']}\n"
            f"{pact_text}\n{{\n    {task['body']}\n}}\n")


def evaluate(expr, env):
    k = expr.kind
    if k in ("number", "bool"): return expr.value
    if k in ("ident", "old"): return env[expr.value]
    if k == "result": return env["result"]
    if k == "unary":
        value = evaluate(expr.children[0], env)
        if expr.value == "!": return not value
        if expr.value == "-": return -value
    if k == "ite":
        return evaluate(expr.children[1] if evaluate(expr.children[0], env) else expr.children[2], env)
    if k == "binary":
        op = expr.value
        left = evaluate(expr.children[0], env)
        if op == "&&": return bool(left) and bool(evaluate(expr.children[1], env))
        if op == "||": return bool(left) or bool(evaluate(expr.children[1], env))
        right = evaluate(expr.children[1], env)
        if op == "implies": return (not bool(left)) or bool(right)
        if op == "+": return left + right
        if op == "-": return left - right
        if op == "*": return left * right
        if op in ("/", "%"):
            if right == 0: raise ZeroDivisionError
            q = abs(left) // abs(right)
            if (left < 0) != (right < 0): q = -q
            return q if op == "/" else left - q * right
        if op == "==": return left == right
        if op == "!=": return left != right
        if op == "<": return left < right
        if op == "<=": return left <= right
        if op == ">": return left > right
        if op == ">=": return left >= right
    raise ValueError(f"unsupported AST expression {k}:{expr.value}")


def wrap(value, return_type):
    if return_type == "Int8":
        value &= 255
        return value - 256 if value >= 128 else value
    return value


def body_value(expr, point, return_type):
    return wrap(evaluate(expr, dict(point)), return_type)


def return_expr(act):
    if len(act.body) != 1 or act.body[0].kind != "give" or act.body[0].expr is None:
        raise ValueError("fixed task body is outside the single-expression return subset")
    return act.body[0].expr


def walk(expr, path=()):
    yield path, expr
    for i, child in enumerate(expr.children):
        yield from walk(child, path + (i,))


def at_path(root, path):
    node = root
    for i in path: node = node.children[i]
    return node


def replace_path(root, path, replacement):
    if not path: return replacement
    parent = at_path(root, path[:-1])
    parent.children[path[-1]] = replacement
    return root


def mutants(task, original):
    names = [p["name"] for p in task["params"]]
    out = []
    for path, node in walk(original):
        if node.kind == "binary" and node.value in OP_SWAP:
            m = copy.deepcopy(original); target = at_path(m, path)
            old = target.value; target.value = OP_SWAP[old]
            out.append(("op_swap", m, f"{old}->{target.value}"))
        if node.kind == "number":
            m = copy.deepcopy(original); target = at_path(m, path)
            old = target.value
            # One deterministic nearest-zero ±1 mutation per literal. This
            # avoids double-counting two directions as independent mutants.
            target.value = old - 1 if old > 0 else old + 1
            out.append(("const_pm1", m, f"{old}->{target.value}"))
        if node.kind == "ite":
            m = copy.deepcopy(original); target = at_path(m, path)
            target.children[1], target.children[2] = target.children[2], target.children[1]
            out.append(("branch_swap", m, "swap then/else"))
        if node.kind == "ident" and node.value in names:
            for other in names:
                if other != node.value:
                    m = copy.deepcopy(original); at_path(m, path).value = other
                    out.append(("var_swap", m, f"{node.value}->{other}"))
        if node.kind == "unary" and node.value == "-":
            m = copy.deepcopy(original)
            target = at_path(m, path)
            m = replace_path(m, path, copy.deepcopy(target.children[0]))
            out.append(("drop_neg", m, "remove unary minus"))
    unique, seen = [], set()
    for category, expr, detail in out:
        key = repr(expr)
        if key not in seen:
            seen.add(key); unique.append((category, expr, detail))
    return unique


def pact_holds(act, point, result):
    env = dict(point); env["result"] = result
    try:
        for ask in act.asks:
            if not bool(evaluate(ask, env)): return None
        return all(bool(evaluate(vow, env)) for vow in act.vows)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return False


def bounded_mutation_score(task, act):
    original = return_expr(act)
    points = domain(task)
    rows = []
    killed = survived = equivalent = untestable = 0
    for category, mutant, detail in mutants(task, original):
        different = False
        for point in points:
            try:
                if body_value(original, point, task["return"]) != body_value(mutant, point, task["return"]):
                    different = True; break
            except (ArithmeticError, KeyError, TypeError, ValueError):
                different = True; break
        if not different:
            equivalent += 1
            rows.append({"class":category, "mutation":detail, "status":"EQUIVALENT_BOUNDED"})
            continue
        witness = None
        valid = 0
        for point in points:
            try:
                if any(not bool(evaluate(ask, dict(point))) for ask in act.asks):
                    continue
                mutant_result = body_value(mutant, point, task["return"])
            except (ArithmeticError, KeyError, TypeError, ValueError):
                continue
            valid += 1
            if pact_holds(act, point, mutant_result) is False:
                witness = {**point, "result":mutant_result}
                break
        if valid == 0:
            untestable += 1
            rows.append({"class":category, "mutation":detail, "status":"UNTESTABLE_NO_VALID_INPUT"})
        elif witness is not None:
            killed += 1
            rows.append({"class":category, "mutation":detail, "status":"KILLED", "counter_example":witness})
        else:
            survived += 1
            rows.append({"class":category, "mutation":detail, "status":"SURVIVED"})
    denominator = killed + survived
    return {"score":killed/denominator if denominator else None, "killed":killed,
            "survived":survived, "equivalent_bounded":equivalent, "untestable":untestable,
            "candidate_count":len(rows), "domain_label":"BOUNDED", "domain_points":len(points),
            "mutants":rows}


def score_pact(task, pact):
    pack, _, digest = load_pack()
    canonical = next((item for item in pack["tasks"] if item["id"] == task.get("id")), None)
    if canonical is None or canonical != task:
        raise ValueError("task differs from canonical fixed-body Qwen definition")
    program = parse(make_source(task, pact))
    checked = check(program)
    if checked.errors:
        return {"task":task["id"], "parse":"PASS", "typecheck":"FAIL", "verdict":"UNKNOWN",
                "errors":checked.errors, "mutation":None, "qualified":False, "task_set_sha256":digest}
    if len(program.acts) != 1: raise ValueError("expected exactly one fixed act")
    act = program.acts[0]
    proof = verify_program(program, 2)[0]
    mutation = bounded_mutation_score(task, act)
    qualified = (proof.verdict == "PROVEN" and mutation["score"] is not None
                 and mutation["score"] >= pack["tau"] and mutation["untestable"] == 0)
    return {"task":task["id"], "parse":"PASS", "typecheck":"PASS", "verdict":proof.verdict,
            "dsa":proof.to_dict(), "mutation":mutation, "tau":pack["tau"],
            "qualified":qualified, "task_set_sha256":digest}


def calibrate():
    pack, _, digest = load_pack()
    rows = []
    for task in pack["tasks"]:
        rows.append({"task":task["id"],
                     "strong":score_pact(task, task["golden_strong"]),
                     "weak":score_pact(task, task["golden_weak"])})
    trap_task = next(t for t in pack["tasks"] if t["id"] == pack["trap_trivial"]["task"])
    trap = score_pact(trap_task, pack["trap_trivial"]["pact"])
    weak_inc8 = next(x["weak"] for x in rows if x["task"] == "inc8_safe")
    checks = {
        "strong_dsa_proven":all(x["strong"]["verdict"] == "PROVEN" for x in rows),
        "strong_mutation_at_least_tau":all(
            x["strong"].get("mutation") is not None
            and x["strong"]["mutation"].get("score") is not None
            and x["strong"]["mutation"]["score"] >= pack["tau"]
            and x["strong"]["mutation"]["untestable"] == 0 for x in rows),
        "max2_vow_true_zero":(
            trap.get("mutation") is not None and trap["mutation"].get("score") == 0.0
        ),
        "weak_inc8_breach_x127":(
            weak_inc8["verdict"] == "BREACH"
            and isinstance(weak_inc8.get("dsa"), dict)
            and isinstance(weak_inc8["dsa"].get("counter_example"), dict)
            and weak_inc8["dsa"]["counter_example"].get("x") == 127
        ),
    }
    return {"status":"PASS" if all(checks.values()) else "FAIL", "task_set_sha256":digest,
            "tau":pack["tau"], "checks":checks, "tasks":rows, "trap_trivial":trap}


def score_bundle(bundle):
    pack, _, digest = load_pack()
    if not isinstance(bundle, dict) or bundle.get("protocol") != "qwen-official-m2-pact-only-v0.1":
        raise ValueError("unsupported official M2 protocol")
    if bundle.get("task_set_sha256") != digest:
        raise ValueError("official M2 task-set SHA-256 mismatch")
    submissions = bundle.get("submissions")
    if not isinstance(submissions, list) or len(submissions) < 3:
        raise ValueError("at least three independent model submissions required")
    expected = {t["id"] for t in pack["tasks"]}
    identities, reports = set(), []
    for item in submissions:
        fields = ("provider","model","model_version","collected_at","raw_response_uri","prompt_sha256")
        if any(not isinstance(item.get(k), str) or not item[k].strip() for k in fields):
            raise ValueError("submission provenance fields are incomplete")
        identity = tuple(item[k].casefold() for k in ("provider","model","model_version"))
        if identity in identities: raise ValueError("duplicate model identity")
        identities.add(identity)
        if not isinstance(item.get("answers"), dict) or set(item["answers"]) != expected:
            raise ValueError("each submission must contain exactly ten pact-only answers")
        task_rows = [score_pact(t, item["answers"][t["id"]]) for t in pack["tasks"]]
        reports.append({"provider":item["provider"],"model":item["model"],
                        "model_version":item["model_version"],"collected_at":item["collected_at"],
                        "raw_response_uri":item["raw_response_uri"],"prompt_sha256":item["prompt_sha256"],
                        "qualified_tasks":sum(x["qualified"] for x in task_rows),
                        "total_tasks":len(task_rows),"tasks":task_rows})
    return {"protocol":bundle["protocol"],"task_set_sha256":digest,"submission_count":len(reports),
            "model_reports":reports,
            "status":"MEASURED" if all(x["qualified_tasks"] == x["total_tasks"] for x in reports)
                     else "MEASURED_NOT_QUALIFIED"}
