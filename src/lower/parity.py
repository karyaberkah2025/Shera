from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.ast.nodes import ActDecl, Expr, Program, Stmt

LIST_CAPACITY = 1024
from src.lower.lower import (
    LOWERING_SEMANTICS, NativeLoweringError, RangeProof, _INT_TYPES,
    _emit_expr, _infer_expr_type, _safe_c_identifier, _intn_helpers, c_type,
    require_int_range_proof,
)

_SCALAR = {"Bool", "Int8", "Int16", "Int32", "Int64", "Int"}
_INTN = {"Int8", "Int16", "Int32", "Int64"}
_RESULT_INT = "Result<Int,Int>"


@dataclass(frozen=True)
class _BuiltinField:
    name: str
    type: str


def _shape_index(program: Program):
    result = {}
    owners = {}
    for shape in program.shapes:
        variants = {}
        for index, (variant, fields) in enumerate(shape.variants):
            variants[variant] = (index, fields)
            owners[variant] = shape.name
        result[shape.name] = variants
    return result, owners


def _ctype(typ: str, shapes: dict[str, Any], source_hash: str, dsa_semantics: str,
           range_proof: RangeProof | None) -> str:
    if typ in _SCALAR:
        return c_type(typ, range_proof, source_files_hash=source_hash,
                      dsa_semantics=dsa_semantics)
    if typ == _RESULT_INT:
        return "shera_result_int_int"
    if typ == "List<Int>":
        return "shera_list_int"
    if typ in shapes:
        return f"shera_shape_{_safe_c_identifier(typ)}"
    raise NativeLoweringError(f"unsupported F3-A2 native type: {typ}")


def _infer(expr: Expr, env: dict[str, str], shapes: dict[str, Any],
           owners: dict[str, str], expected: str | None = None) -> str:
    if expr.kind in ("number", "bool"):
        return expected or ("Bool" if expr.kind == "bool" else "Int")
    if expr.kind == "ident":
        if expr.value in env:
            return env[expr.value]
        if expr.value in owners:
            owner = owners[expr.value]
            index, fields = shapes[owner][expr.value]
            if fields:
                raise NativeLoweringError(f"variant {expr.value} requires payload arguments")
            return owner
        raise NativeLoweringError(f"unknown native identifier: {expr.value}")
    if expr.kind in ("old", "result"):
        return _infer_expr_type(expr, env, expected)
    if expr.kind == "list":
        if not expr.children:
            if expected != "List<Int>":
                raise NativeLoweringError("empty native list literal requires List<Int> context")
            return "List<Int>"
        if any(_infer(child, env, shapes, owners, "Int") != "Int" for child in expr.children):
            raise NativeLoweringError("native list literals are limited to List<Int>")
        return "List<Int>"
    if expr.kind == "member":
        base = _infer(expr.children[0], env, shapes, owners)
        if base == "List<Int>" and expr.value == "len":
            return "Int"
        raise NativeLoweringError(f"unsupported native member access: {base}.{expr.value}")
    if expr.kind == "call":
        target = expr.children[0]
        if target.kind == "ident" and target.value == "empty_list":
            if len(expr.children) != 1:
                raise NativeLoweringError("empty_list expects no arguments")
            return "List<Int>"
        if target.kind == "ident" and target.value == "push":
            if len(expr.children) != 3:
                raise NativeLoweringError("push expects List<Int> and Int")
            if _infer(expr.children[1], env, shapes, owners) != "List<Int>":
                raise NativeLoweringError("push requires List<Int>")
            if _infer(expr.children[2], env, shapes, owners, "Int") != "Int":
                raise NativeLoweringError("push requires an Int value")
            return "List<Int>"
        if target.kind == "ident" and target.value in owners:
            owner = owners[target.value]
            _, fields = shapes[owner][target.value]
            if len(expr.children) - 1 != len(fields):
                raise NativeLoweringError(
                    f"variant {target.value} expects {len(fields)} payload argument(s)"
                )
            for child, field in zip(expr.children[1:], fields):
                field_type = str(field.type)
                allowed_payload_types = _INTN | {"Bool"} | ({"Int"} if owner == _RESULT_INT else set())
                if field_type not in allowed_payload_types:
                    raise NativeLoweringError(
                        f"native shape payload {owner}.{target.value}.{field.name} "
                        f"has unsupported type {field_type}"
                    )
                if _infer(child, env, shapes, owners, field_type) != field_type:
                    raise NativeLoweringError(f"variant payload type mismatch: {target.value}.{field.name}")
            return owner
        if target.kind == "ident" and target.value in env and env[target.value] == "List<Int>" and len(expr.children) == 2:
            if _infer(expr.children[1], env, shapes, owners, "Int") != "Int":
                raise NativeLoweringError("List<Int> index must be mathematical Int")
            return "Int"
        raise NativeLoweringError("unsupported native call; Option/Result/map callbacks are not admitted by F3-A2")
    if expr.kind == "unary":
        operand = _infer(expr.children[0], env, shapes, owners, expected)
        if expr.value == "!" and operand == "Bool":
            return "Bool"
        if expr.value == "-" and operand in _INTN | {"Int"}:
            return operand
        raise NativeLoweringError(f"unsupported native unary operation {expr.value}")
    if expr.kind == "binary":
        left = _infer(expr.children[0], env, shapes, owners, expected)
        right = _infer(expr.children[1], env, shapes, owners, left)
        if expr.value in ("&&", "||", "implies"):
            if left != "Bool" or right != "Bool":
                raise NativeLoweringError(f"{expr.value} requires Bool operands")
            return "Bool"
        if expr.value in ("==", "!=", "<", "<=", ">", ">="):
            if left != right or (left not in _SCALAR and left != _RESULT_INT):
                raise NativeLoweringError("native comparisons require matching scalar operands or Result<Int,Int> equality")
            if left == _RESULT_INT and expr.value not in ("==", "!="):
                raise NativeLoweringError("Result<Int,Int> supports equality comparisons only")
            return "Bool"
        if expr.value in ("+", "-", "*", "/", "%") and left == right and left in _INTN | {"Int"}:
            return left
        raise NativeLoweringError(f"unsupported native binary operation {expr.value}")
    if expr.kind == "ite":
        condition, yes, no = expr.children
        if _infer(condition, env, shapes, owners, "Bool") != "Bool":
            raise NativeLoweringError("flow condition must be Bool")
        yes_type = _infer(yes, env, shapes, owners, expected)
        no_type = _infer(no, env, shapes, owners, yes_type)
        if yes_type != no_type:
            raise NativeLoweringError("flow branches must have identical native types")
        return yes_type
    raise NativeLoweringError(f"unsupported F3-A2 native expression: {expr.kind}")


def _emit(expr: Expr, env: dict[str, str], expected: str, shapes: dict[str, Any],
          owners: dict[str, str]) -> str:
    if expr.kind == "list":
        values = ", ".join(_emit(child, env, "Int", shapes, owners) for child in expr.children)
        data = f"(const int64_t[]){{{values}}}" if values else "NULL"
        return f"shera_list_from_values({data}, {len(expr.children)}u)"
    if expr.kind == "member" and expr.value == "len":
        base = _emit(expr.children[0], env, "List<Int>", shapes, owners)
        return f"shera_list_len(({base}).len)"
    if expr.kind == "ident" and expr.value in env and env[expr.value] == "List<Int>":
        return _safe_c_identifier(expr.value)
    if expr.kind == "call":
        target = expr.children[0]
        if target.kind == "ident" and target.value == "empty_list":
            if len(expr.children) != 1:
                raise NativeLoweringError("empty_list expects no arguments")
            return "((shera_owned_list_int){.len=0u})"
        if target.kind == "ident" and target.value == "push":
            if len(expr.children) != 3:
                raise NativeLoweringError("push expects List<Int> and Int")
            base = _emit(expr.children[1], env, "List<Int>", shapes, owners)
            value = _emit(expr.children[2], env, "Int", shapes, owners)
            return f"shera_list_push(({base}).data, ({base}).len, ({value}))"
        if target.kind == "ident" and target.value in owners:
            owner = owners[target.value]
            tag, fields = shapes[owner][target.value]
            if owner == _RESULT_INT:
                if len(expr.children) != 2 or len(fields) != 1:
                    raise NativeLoweringError(f"variant {target.value} requires one Int payload")
                payload = _emit(expr.children[1], env, "Int", shapes, owners)
                return f"((shera_result_int_int){{.tag={tag}, .value=({payload})}})"
            c_owner = f"shera_shape_{_safe_c_identifier(owner)}"
            payloads = []
            for child, field in zip(expr.children[1:], fields):
                payloads.append(
                    f".{_safe_c_identifier(field.name)}="
                    f"{_emit(child, env, str(field.type), shapes, owners)}"
                )
            union = (
                f".payload.v{tag}={{" + ", ".join(payloads) + "}"
                if payloads else ""
            )
            return f"(({c_owner}){{.tag={tag}{', ' + union if union else ''}}})"
        if _infer(target, env, shapes, owners) == "List<Int>" and len(expr.children) == 2:
            collection = _emit(target, env, "List<Int>", shapes, owners)
            index = _emit(expr.children[1], env, "Int", shapes, owners)
            return f"shera_list_at(({collection}).data, ({collection}).len, ({index}))"
    if expr.kind == "ident" and expr.value in owners:
        owner = owners[expr.value]
        tag, fields = shapes[owner][expr.value]
        if fields:
            raise NativeLoweringError(f"variant {expr.value} requires payload arguments")
        return f"((shera_shape_{_safe_c_identifier(owner)}){{.tag={tag}}})"
    if expr.kind == "ident" and expr.value in env and env[expr.value] in shapes:
        return _safe_c_identifier(expr.value)
    if expr.kind == "old" and env.get(expr.value) in shapes:
        raise NativeLoweringError("old(shape) is outside the F3-A2 native fragment")
    if expr.kind == "result" and expected in shapes and expected != _RESULT_INT:
        raise NativeLoweringError("shape-valued result references are outside the F3-A2 native fragment")
    if expr.kind == "unary":
        child = _emit(expr.children[0], env, expected if expr.value == "-" else "Bool", shapes, owners)
        if expr.value == "!":
            return f"(!({child}))"
        if expr.value == "-":
            if expected in _INT_TYPES:
                suffix = f"i{_INT_TYPES[expected][5]}"
                return f"shera_{suffix}_neg({child})"
            return f"(-({child}))"
    if expr.kind == "binary":
        op = expr.value
        if op in ("&&", "||", "implies"):
            left = _emit(expr.children[0], env, "Bool", shapes, owners)
            right = _emit(expr.children[1], env, "Bool", shapes, owners)
            return f"((!({left})) || ({right}))" if op == "implies" else f"(({left}) {op} ({right}))"
        if op in ("==", "!=", "<", "<=", ">", ">="):
            operand_type = _infer(expr.children[0], env, shapes, owners)
            left = _emit(expr.children[0], env, operand_type, shapes, owners)
            right = _emit(expr.children[1], env, operand_type, shapes, owners)
            if operand_type == _RESULT_INT:
                equal = f"shera_result_int_int_equal(({left}), ({right}))"
                return equal if op == "==" else f"(!{equal})"
            return f"(({left}) {op} ({right}))"
        left = _emit(expr.children[0], env, expected, shapes, owners)
        right = _emit(expr.children[1], env, expected, shapes, owners)
        if expected in _INT_TYPES:
            suffix = f"i{_INT_TYPES[expected][5]}"
            helper = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod"}[op]
            return f"shera_{suffix}_{helper}(({left}), ({right}))"
        if expected == "Int" and op == "/":
            return f"shera_int_div(({left}), ({right}))"
        if expected == "Int" and op == "%":
            return f"shera_int_mod(({left}), ({right}))"
        return f"(({left}) {op} ({right}))"
    if expr.kind == "ite":
        condition, yes, no = expr.children
        cond = _emit(condition, env, "Bool", shapes, owners)
        yes_code = _emit(yes, env, expected, shapes, owners)
        no_code = _emit(no, env, expected, shapes, owners)
        return f"(({cond}) ? ({yes_code}) : ({no_code}))"
    if expr.kind == "member" or expr.kind == "call":
        raise NativeLoweringError("unsupported aggregate expression in native lowering")
    return _emit_expr(expr, env, expected)


def _shape_declarations(program: Program, shapes: dict[str, Any], used_shapes: set[str]) -> str:
    blocks = []
    for shape in program.shapes:
        if shape.name not in used_shapes:
            continue
        members = []
        for variant, (tag, fields) in shapes[shape.name].items():
            if any(str(field.type) not in _INTN | {"Bool"} for field in fields):
                raise NativeLoweringError(
                    f"shape {shape.name}.{variant} has payload outside Bool/IntN native fragment"
                )
            field_decls = " ".join(
                f"{_ctype(str(field.type), shapes, 'range-not-needed', 'dsa', None)} "
                f"{_safe_c_identifier(field.name)};"
                for field in fields
            ) or "char _unused;"
            members.append(f"struct {{ {field_decls} }} v{tag};")
        union = " union { " + " ".join(members) + " } payload;" if members else ""
        blocks.append(
            f"typedef struct {{ int tag;{union} }} shera_shape_{_safe_c_identifier(shape.name)};"
        )
    return "\n".join(blocks)


def _match_stmt(stmt: Stmt, env: dict[str, str], shapes: dict[str, Any],
                owners: dict[str, str], serial: int, source_hash: str | None,
                dsa_semantics: str, range_proof: RangeProof | None) -> tuple[list[str], int]:
    scrutinee_type = _infer(stmt.expr, env, shapes, owners)
    if scrutinee_type not in shapes:
        raise NativeLoweringError("native match requires a declared closed shape")
    temp = f"_shera_match_{serial}"
    ctype = f"shera_shape_{_safe_c_identifier(scrutinee_type)}"
    code = [f"    {ctype} {temp} = {_emit(stmt.expr, env, scrutinee_type, shapes, owners)};",
            f"    switch ({temp}.tag) {{"]
    selected = set()
    for pattern, arm in stmt.arms:
        if isinstance(pattern, str):
            raise NativeLoweringError("wildcard/string match patterns are not admitted by native closed-shape lowering")
        if pattern.kind == "binding":
            variant = pattern.value
            bindings = []
        elif pattern.kind == "variant":
            variant = pattern.value
            bindings = pattern.children
        else:
            raise NativeLoweringError("unsupported native match pattern kind")
        if variant not in shapes[scrutinee_type]:
            raise NativeLoweringError(f"match references unknown variant {variant}")
        if variant in selected:
            raise NativeLoweringError(f"duplicate match arm for {variant}")
        selected.add(variant)
        tag, fields = shapes[scrutinee_type][variant]
        if len(bindings) != len(fields):
            raise NativeLoweringError(
                f"match arm {variant} binds {len(bindings)} payload(s), expected {len(fields)}"
            )
        branch_env = dict(env)
        code.append(f"    case {tag}: {{")
        for binding, field in zip(bindings, fields):
            if binding.kind != "binding":
                raise NativeLoweringError("nested match payload patterns are outside F3-A2")
            name = binding.value
            if name in branch_env:
                raise NativeLoweringError(f"match payload binding shadows {name}")
            typ = str(field.type)
            branch_env[name] = typ
            code.append(
                f"        {_ctype(typ, shapes, 'range-not-needed', 'dsa', None)} "
                f"{_safe_c_identifier(name)} = {temp}.payload.v{tag}.{_safe_c_identifier(field.name)};"
            )
        if isinstance(arm, Expr):
            _infer(arm, branch_env, shapes, owners, "Int")
            code.append(f"        (void)({_emit(arm, branch_env, 'Int', shapes, owners)});")
        elif isinstance(arm, list):
            nested, _ = _block(arm, branch_env, shapes, owners, "Int", source_hash, serial + 1,
                              allow_give=False, range_proof=range_proof, dsa_semantics=dsa_semantics)
            code.extend("        " + line.strip() for line in nested)
        else:
            raise NativeLoweringError("unsupported native match arm body")
        code.extend(["        break;", "    }"])
    if selected != set(shapes[scrutinee_type]):
        missing = sorted(set(shapes[scrutinee_type]) - selected)
        raise NativeLoweringError(f"native match is not exhaustive; missing {missing}")
    code.extend(["    default: shera_native_panic();", "    }"])
    return code, serial + 1


def _block(statements: list[Stmt], env: dict[str, str], shapes: dict[str, Any],
           owners: dict[str, str], return_type: str, source_hash: str | None,
           serial: int = 0, *, vows=(), elide_guards=False, allow_give=True,
           range_proof: RangeProof | None = None, dsa_semantics: str = "") -> tuple[list[str], int]:
    code = []
    gave = False
    for stmt in statements:
        if gave:
            raise NativeLoweringError("statements after give are not supported")
        if stmt.kind == "hold":
            if not stmt.name or stmt.name in env or stmt.expr is None:
                raise NativeLoweringError("hold must declare a new local")
            typ = str(stmt.type) if stmt.type else _infer(stmt.expr, env, shapes, owners)
            inferred = _infer(stmt.expr, env, shapes, owners, typ)
            if inferred != typ:
                raise NativeLoweringError(f"hold {stmt.name} type mismatch: {inferred} != {typ}")
            ctyp = (
                "shera_owned_list_int" if typ == "List<Int>"
                else _ctype(typ, shapes, source_hash or "", "dsa", None)
            )
            value = _emit(stmt.expr, env, typ, shapes, owners)
            if typ == "List<Int>":
                value = f"shera_list_clone(({value}).data, ({value}).len)"
            code.append(f"    {ctyp} {_safe_c_identifier(stmt.name)} = {value};")
            env[stmt.name] = typ
        elif stmt.kind == "assign":
            if stmt.name not in env:
                raise NativeLoweringError(f"assignment target is not a held local: {stmt.name}")
            typ = env[stmt.name]
            if _infer(stmt.expr, env, shapes, owners, typ) != typ:
                raise NativeLoweringError(f"assignment type mismatch: {stmt.name}")
            value = _emit(stmt.expr, env, typ, shapes, owners)
            if typ == "List<Int>":
                value = f"shera_list_clone(({value}).data, ({value}).len)"
            code.append(f"    {_safe_c_identifier(stmt.name)} = {value};")
        elif stmt.kind == "iter":
            if _infer(stmt.expr, env, shapes, owners) != "List<Int>":
                raise NativeLoweringError("native iteration currently supports only List<Int>")
            if not stmt.name or stmt.name in env:
                raise NativeLoweringError("List iterator binding must be a new identifier")
            collection = f"_shera_iter_list_{serial}"
            index = f"_shera_iter_index_{serial}"
            source = _emit(stmt.expr, env, "List<Int>", shapes, owners)
            code.append(
                f"    shera_owned_list_int {collection} = "
                f"shera_list_clone(({source}).data, ({source}).len);"
            )
            code.append(
                f"    for (size_t {index}=0u; {index}<{collection}.len; ++{index}) {{"
            )
            nested_env = dict(env)
            nested_env[stmt.name] = "Int"
            code.append(
                f"        int64_t {_safe_c_identifier(stmt.name)} = {collection}.data[{index}];"
            )
            nested_code, serial = _block(
                stmt.body, nested_env, shapes, owners, return_type, source_hash,
                serial + 1, vows=vows, elide_guards=elide_guards,
                allow_give=False, range_proof=range_proof,
                dsa_semantics=dsa_semantics,
            )
            code.extend("        " + line.strip() for line in nested_code)
            code.append("    }")
        elif stmt.kind == "match":
            nested, serial = _match_stmt(stmt, env, shapes, owners, serial, source_hash, dsa_semantics, range_proof)
            code.extend(nested)
        elif stmt.kind == "give":
            if not allow_give:
                raise NativeLoweringError("give inside a match arm is outside the DSA-proven native fragment")
            typ = _infer(stmt.expr, env, shapes, owners, return_type)
            if typ != return_type:
                raise NativeLoweringError(f"give type mismatch: {typ} != {return_type}")
            code.append(f"    {_ctype(return_type, shapes, source_hash or '', dsa_semantics, range_proof)} shera_result = {_emit(stmt.expr, env, return_type, shapes, owners)};")
            env["result"] = return_type
            if not elide_guards:
                if return_type not in _SCALAR and return_type != _RESULT_INT and vows:
                    raise NativeLoweringError("aggregate return vows are outside the F3-A2 native fragment")
                for vow in vows:
                    if _infer(vow, env, shapes, owners, "Bool") != "Bool":
                        raise NativeLoweringError("vow contract must be Bool")
                    code.append(f"    if (!({_emit(vow, env, 'Bool', shapes, owners)})) shera_native_panic();")
            code.append("    return shera_result;")
            gave = True
        elif stmt.kind == "expr" and stmt.expr is not None:
            typ = _infer(stmt.expr, env, shapes, owners)
            code.append(f"    (void)({_emit(stmt.expr, env, typ, shapes, owners)});")
        else:
            raise NativeLoweringError(
                f"unsupported F3-A2 native statement {stmt.kind}; loops, iterators, Option, and unsupported Result types remain excluded"
            )
    return code, serial


def lower_native_parity_act(
    act: ActDecl,
    program: Program,
    *,
    source_files_hash: str,
    dsa_semantics: str,
    range_proof: RangeProof | None,
    semantic_proof,
    elide_guards: bool,
    target: str = "native",
) -> str:
    from src.lower.lower import require_native_semantic_proof

    def contains_concurrency_expr(expr):
        if expr is None:
            return False
        return expr.kind in {"channel", "send", "receive", "await"} or any(
            contains_concurrency_expr(child) for child in expr.children
        )

    def contains_concurrency_block(statements):
        for stmt in statements:
            if stmt.kind == "spawn" or contains_concurrency_expr(stmt.expr):
                return True
            if contains_concurrency_block(stmt.body):
                return True
            for _, arm in stmt.arms:
                if isinstance(arm, Expr) and contains_concurrency_expr(arm):
                    return True
                if isinstance(arm, list) and contains_concurrency_block(arm):
                    return True
        return False

    if contains_concurrency_block(act.body):
        from src.lower.concurrency import lower_native_concurrency_act
        return lower_native_concurrency_act(
            act, program,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
            range_proof=range_proof,
            semantic_proof=semantic_proof,
            elide_guards=elide_guards,
            target=target,
        )

    shapes, owners = _shape_index(program)
    if str(act.return_type) == _RESULT_INT:
        shapes[_RESULT_INT] = {
            "ResultOk": (0, [_BuiltinField("value", "Int")]),
            "ResultErr": (1, [_BuiltinField("error", "Int")]),
        }
        owners["ResultOk"] = _RESULT_INT
        owners["ResultErr"] = _RESULT_INT
    if act.foreign:
        raise NativeLoweringError("F3-A2 native parity does not lower foreign acts")
    if any(stmt.kind == "loop" for stmt in act.body):
        raise NativeLoweringError(
            "loop lowering excluded: DSA proves INVARIANT/BOUNDED control flow, but the current Int64 range proof does not yet cover loop-carried values and intermediates"
        )
    if any(
        str(param.type).startswith(("Option<", "Result<"))
        for param in act.params
    ) or str(act.return_type).startswith("Option<") or (
        str(act.return_type).startswith("Result<") and str(act.return_type) != _RESULT_INT
    ):
        raise NativeLoweringError(
            "Option/Result/map lowering excluded: only a DSA-certified Result<Int,Int> return is admitted"
        )
    if elide_guards or semantic_proof is not None:
        require_native_semantic_proof(
            semantic_proof, act, source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
    if str(act.return_type) == _RESULT_INT:
        if range_proof is None:
            raise NativeLoweringError(
                "Result<Int,Int> native lowering requires a DSA PROVEN payload range certificate"
            )
        if range_proof.input_domain != "native-int64-abi":
            raise NativeLoweringError(
                "Result<Int,Int> native lowering requires a native-int64-abi payload range certificate"
            )
    if range_proof is not None:
        require_int_range_proof(
            range_proof, source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
        if range_proof.act_name != act.name:
            raise NativeLoweringError("Int range proof obligation identity does not match this act")

    env = {}
    params = []
    widths = set()
    used_shapes = set()
    list_parameter_names = {param.name for param in act.params if str(param.type) == "List<Int>"}
    def uses_list_parameter(expr):
        if expr is None:
            return False
        if (
            expr.kind == "member" and expr.children
            and expr.children[0].kind == "ident"
            and expr.children[0].value in list_parameter_names
        ):
            return True
        if (
            expr.kind == "call" and expr.children
            and expr.children[0].kind == "ident"
            and expr.children[0].value in list_parameter_names
        ):
            return True
        return any(uses_list_parameter(child) for child in expr.children)
    def list_used_in_block(statements):
        for stmt in statements:
            if uses_list_parameter(stmt.expr) or list_used_in_block(stmt.body):
                return True
            for _, arm in stmt.arms:
                if isinstance(arm, Expr) and uses_list_parameter(arm):
                    return True
                if isinstance(arm, list) and list_used_in_block(arm):
                    return True
        return False
    list_parameter_used = (
        any(uses_list_parameter(expr) for expr in [*act.asks, *act.vows])
        or list_used_in_block(act.body)
    )
    if list_parameter_names and not list_parameter_used:
        raise NativeLoweringError(
            "List<Int> parameter is not used by a DSA-proven len/index operation; native admission is denied"
        )
    for param in act.params:
        typ = str(param.type)
        if typ.startswith(("Option<", "Result<")):
            raise NativeLoweringError("Option/Result/map lowering excluded: concrete DSA Int payloads lack a signed-Int64 aggregate range certificate")
        if typ not in _SCALAR | {"List<Int>"} | set(shapes):
            raise NativeLoweringError(f"unsupported native parameter type: {typ}")
        if typ in shapes:
            used_shapes.add(typ)
        if typ in _INTN:
            widths.add(_INT_TYPES[typ][5])
        if typ == "List<Int>":
            # The list's elements and every indexed value are checked by the real
            # mathematical-Int range proof before the C ABI narrows them to int64_t.
            if range_proof is None:
                raise NativeLoweringError("List<Int> native ABI requires a DSA Int64 range proof")
        params.append(f"{_ctype(typ, shapes, source_files_hash, dsa_semantics, range_proof)} {_safe_c_identifier(param.name)}")
        env[param.name] = typ
    return_type = str(act.return_type)
    if return_type.startswith("Option<") or (
        return_type.startswith("Result<") and return_type != _RESULT_INT
    ):
        raise NativeLoweringError("Option/Result/map lowering excluded: only a DSA-certified Result<Int,Int> return is admitted")
    if return_type not in _SCALAR | {"List<Int>"} | set(shapes):
        raise NativeLoweringError(f"unsupported native return type: {return_type}")
    if return_type in shapes:
        used_shapes.add(return_type)
    if return_type == "List<Int>":
        raise NativeLoweringError("List-valued act returns are outside the DSA F2-B proof fragment")
    if return_type == "Int" and range_proof is None:
        raise NativeLoweringError("Int return requires a DSA PROVEN range proof")
    if return_type == _RESULT_INT and range_proof is None:
        raise NativeLoweringError("Result<Int,Int> return requires a DSA PROVEN payload range proof")
    for shape in program.shapes:
        for _, fields in shape.variants:
            for field in fields:
                if str(field.type) in _INTN:
                    widths.add(_INT_TYPES[str(field.type)][5])

    def scan_expr(expr):
        if expr is None:
            return
        if expr.kind == "call" and expr.children and expr.children[0].kind == "ident":
            owner = owners.get(expr.children[0].value)
            if owner:
                used_shapes.add(owner)
        if expr.kind == "ident" and expr.value in owners:
            used_shapes.add(owners[expr.value])
        for child in expr.children:
            scan_expr(child)
    def scan_block(statements):
        for stmt in statements:
            scan_expr(stmt.expr)
            if stmt.kind == "match":
                scan_expr(stmt.expr)
                for pattern, arm in stmt.arms:
                    if not isinstance(pattern, str):
                        if pattern.kind == "variant":
                            used_shapes.add(owners.get(pattern.value, ""))
                    if isinstance(arm, list):
                        scan_block(arm)
                    elif isinstance(arm, Expr):
                        scan_expr(arm)
            scan_block(stmt.body)
    scan_block(act.body)
    scan_expr_list = [*act.asks, *act.vows]
    for expression in scan_expr_list:
        scan_expr(expression)
    used_shapes.discard("")

    code = []
    for param in act.params:
        if str(param.type) in _SCALAR:
            code.append(f"    {_ctype(str(param.type), shapes, source_files_hash, dsa_semantics, range_proof)} _old_{_safe_c_identifier(param.name)} = {_safe_c_identifier(param.name)};")
    # ASK is the trust boundary against untrusted host input; never elided.
    for ask in act.asks:
        if _infer(ask, env, shapes, owners, "Bool") != "Bool":
            raise NativeLoweringError("ask contract must be Bool")
        code.append(f"    if (!({_emit(ask, env, 'Bool', shapes, owners)})) shera_native_panic();")
    body, _ = _block(act.body, env, shapes, owners, return_type, source_files_hash,
                     vows=act.vows, elide_guards=elide_guards,
                     range_proof=range_proof, dsa_semantics=dsa_semantics)
    code.extend(body)
    if not any(stmt.kind == "give" for stmt in act.body):
        raise NativeLoweringError("native act must end with give")
    if not elide_guards and act.vows:
        # Result<Int,Int> vows use the explicit tag/value equality helper;
        # other aggregate result vows remain outside this native fragment.
        if return_type not in _SCALAR and return_type != _RESULT_INT:
            raise NativeLoweringError("aggregate return vows are outside the F3-A2 native fragment")
    if target == "wasm32":
        includes = """#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <limits.h>
static void shera_native_panic(void) {
    __builtin_trap();
}
static void shera_list_guard_breach(void) {
    __builtin_trap();
}
"""
    else:
        includes = """#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <limits.h>
#include <stdlib.h>
#include <setjmp.h>
static jmp_buf shera_native_guard_env;
static int shera_native_guard_env_active = 0;
static void shera_native_panic(void) {
    if (shera_native_guard_env_active) longjmp(shera_native_guard_env, 1);
    abort();
}
static void shera_list_guard_breach(void) {
    exit(6);
}
"""
    includes += """typedef struct { int32_t tag; int64_t value; } shera_result_int_int;
_Static_assert(sizeof(shera_result_int_int) == 16, "Result ABI size");
_Static_assert(offsetof(shera_result_int_int, value) == 8, "Result ABI value offset");
static bool shera_result_int_int_equal(shera_result_int_int a, shera_result_int_int b) {
    return a.tag == b.tag && a.value == b.value;
}
#define SHERA_LIST_CAPACITY 1024u
typedef struct { const int64_t *data; size_t len; } shera_list_int;
typedef struct { int64_t data[SHERA_LIST_CAPACITY]; size_t len; } shera_owned_list_int;
static void shera_list_check_len(size_t len) {
    if (len > SHERA_LIST_CAPACITY) shera_list_guard_breach();
}
static shera_owned_list_int shera_list_clone(const int64_t *data, size_t len) {
    shera_list_check_len(len);
    if (len && data == NULL) shera_list_guard_breach();
    shera_owned_list_int out = {0};
    for (size_t i=0u; i<len; ++i) out.data[i] = data[i];
    out.len = len;
    return out;
}
static shera_owned_list_int shera_list_from_values(const int64_t *data, size_t len) {
    return shera_list_clone(data, len);
}
static shera_owned_list_int shera_list_push(const int64_t *data, size_t len, int64_t value) {
    shera_list_check_len(len);
    if (len >= SHERA_LIST_CAPACITY) shera_list_guard_breach();
    shera_owned_list_int out = shera_list_clone(data, len);
    out.data[len] = value;
    out.len = len + 1u;
    return out;
}
static int64_t shera_list_at(const int64_t *data, size_t len, int64_t i) {
    shera_list_check_len(len);
    if (i < 0 || (uint64_t)i >= len || data == NULL) shera_list_guard_breach();
    return data[i];
}
static int64_t shera_list_len(size_t len) {
    shera_list_check_len(len);
    if (len > (size_t)INT64_MAX) shera_list_guard_breach();
    return (int64_t)len;
}
"""
    shape_defs = _shape_declarations(program, shapes, used_shapes)
    int_helpers = _intn_helpers(widths)
    mathematical_int_helpers = '''\nstatic int64_t shera_int_div(int64_t a, int64_t b) {\n    if (b == 0 || (a == INT64_MIN && b == -1)) shera_native_panic();\n    return a / b;\n}\nstatic int64_t shera_int_mod(int64_t a, int64_t b) {\n    if (b == 0 || (a == INT64_MIN && b == -1)) shera_native_panic();\n    return a % b;\n}\n'''
    checks = [
        f'_Static_assert(sizeof(int{width}_t) * CHAR_BIT == {width}, "Int{width} width");'
        for width in sorted(widths)
    ]
    signature = ", ".join(params) if params else "void"
    function = (
        f"{_ctype(return_type, shapes, source_files_hash, dsa_semantics, range_proof)} "
        f"shera_{_safe_c_identifier(act.name)}({signature}) {{\n"
        + "\n".join(code) + "\n}\n"
    )
    return (
        f"/* lowering_semantics={LOWERING_SEMANTICS}; source_files_hash={source_files_hash} */\n"
        + includes + shape_defs + "\n" + "\n".join(checks) + "\n"
        + mathematical_int_helpers + int_helpers + function
    )
