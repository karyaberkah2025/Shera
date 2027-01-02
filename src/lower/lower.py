from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.ast.nodes import ActDecl, Expr, Stmt, TypeRef


LOWERING_SEMANTICS = "f3-a2-dsa-parity-c-v3"
TEXT_LOWERING_SEMANTICS = "e1c-text-ptr-len-arena-v1"
SUPPORTED_INT_WIDTHS = (8, 16, 32, 64)

_INT_TYPES = {
    "Int8": ("int8_t", "uint8_t", "INT8_MIN", "INT8_MAX", "UINT8_MAX", 8),
    "Int16": ("int16_t", "uint16_t", "INT16_MIN", "INT16_MAX", "UINT16_MAX", 16),
    "Int32": ("int32_t", "uint32_t", "INT32_MIN", "INT32_MAX", "UINT32_MAX", 32),
    "Int64": ("int64_t", "uint64_t", "INT64_MIN", "INT64_MAX", "UINT64_MAX", 64),
}


class NativeLoweringError(ValueError):
    """The act is outside the explicitly supported F3-A1 native subset."""


@dataclass(frozen=True)
class NativeSemanticProof:
    verdict: str
    source_files_hash: str
    dsa_semantics: str
    lowering_semantics: str
    act_name: str
    act_essence: str
    tier: int
    _issuer: object = field(default=None, repr=False, compare=False)


_NATIVE_SEMANTIC_PROOF_ISSUER = object()


def _issue_semantic_proof(**values) -> NativeSemanticProof:
    return NativeSemanticProof(**values, _issuer=_NATIVE_SEMANTIC_PROOF_ISSUER)


def require_native_semantic_proof(
    proof: NativeSemanticProof | None,
    act: ActDecl,
    *,
    source_files_hash: str,
    dsa_semantics: str,
) -> NativeSemanticProof:
    if proof is None or proof._issuer is not _NATIVE_SEMANTIC_PROOF_ISSUER:
        raise NativeLoweringError("guard elision requires a DSA-issued semantic proof")
    from src.cache.essence import essence_hash
    current_essence = essence_hash(act, {})
    expected = {
        "verdict": "PROVEN",
        "source_files_hash": source_files_hash,
        "dsa_semantics": dsa_semantics,
        "lowering_semantics": LOWERING_SEMANTICS,
        "act_name": act.name,
        "act_essence": current_essence,
        "tier": 2,
    }
    for field_name, value in expected.items():
        if getattr(proof, field_name) != value:
            raise NativeLoweringError(f"stale or mismatched semantic proof: {field_name}")
    return proof


@dataclass(frozen=True)
class RangeProof:
    verdict: str
    source_files_hash: str
    dsa_semantics: str
    lowering_semantics: str
    all_values_and_intermediates_in_range: bool
    act_name: str = ""
    input_domain: str = "mathematical-int"
    _issuer: object = field(default=None, repr=False, compare=False)


_RANGE_PROOF_ISSUER = object()


def _issue_range_proof(**values) -> RangeProof:
    """Internal DSA-only issuance path; callers cannot authorize Int by constructing a plain record."""
    return RangeProof(**values, _issuer=_RANGE_PROOF_ISSUER)


def require_int_range_proof(
    proof: RangeProof | None,
    *,
    source_files_hash: str,
    dsa_semantics: str,
    lowering_semantics: str = LOWERING_SEMANTICS,
) -> RangeProof:
    if proof is None:
        raise NativeLoweringError("Int requires a DSA PROVEN range proof; no proof was supplied")
    if proof._issuer is not _RANGE_PROOF_ISSUER:
        raise NativeLoweringError("Int range proof was not issued by the DSA range verifier")
    if proof.verdict != "PROVEN":
        raise NativeLoweringError(f"Int range proof must be PROVEN, got {proof.verdict!r}")
    if not proof.all_values_and_intermediates_in_range:
        raise NativeLoweringError("Int range proof does not cover every value and intermediate")
    if proof.input_domain not in {"mathematical-int", "native-int64-abi"}:
        raise NativeLoweringError("Int range proof has an unsupported input domain")
    expected = {
        "source_files_hash": source_files_hash,
        "dsa_semantics": dsa_semantics,
        "lowering_semantics": lowering_semantics,
    }
    for field, value in expected.items():
        if getattr(proof, field) != value:
            raise NativeLoweringError(
                f"stale Int range proof: {field} mismatch "
                f"(expected {value!r}, got {getattr(proof, field)!r})"
            )
    return proof


def c_type(
    type_ref: TypeRef | str,
    range_proof: RangeProof | None = None,
    *,
    source_files_hash: str | None = None,
    dsa_semantics: str | None = None,
) -> str:
    name = type_ref if isinstance(type_ref, str) else str(type_ref)
    if name == "Bool":
        return "bool"
    if name in _INT_TYPES:
        return _INT_TYPES[name][0]
    if name == "Int":
        if source_files_hash is None or dsa_semantics is None:
            raise NativeLoweringError("Int lowering requires source hash and DSA semantics")
        require_int_range_proof(
            range_proof,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
        return "int64_t"
    raise NativeLoweringError(f"unsupported native type: {name}")


def _safe_c_identifier(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not value or value[0].isdigit():
        value = "shera_" + value
    return value


def _intn_helpers(widths: set[int]) -> str:
    blocks: list[str] = []
    for width in sorted(widths):
        signed, unsigned, min_macro, max_macro, max_unsigned, _ = _INT_TYPES[f"Int{width}"]
        suffix = f"i{width}"
        blocks.append(
            f"""
static {signed} shera_{suffix}_from_bits({unsigned} bits) {{
    if (bits <= ({unsigned}){max_macro}) return ({signed})bits;
    return ({signed})(-1 - ({signed})({max_unsigned} - bits));
}}
static {signed} shera_{suffix}_add({signed} a, {signed} b) {{
    return shera_{suffix}_from_bits(({unsigned})(({unsigned})a + ({unsigned})b));
}}
static {signed} shera_{suffix}_sub({signed} a, {signed} b) {{
    return shera_{suffix}_from_bits(({unsigned})(({unsigned})a - ({unsigned})b));
}}
static {signed} shera_{suffix}_mul({signed} a, {signed} b) {{
    return shera_{suffix}_from_bits(({unsigned})(({unsigned})a * ({unsigned})b));
}}
static {signed} shera_{suffix}_neg({signed} a) {{
    return shera_{suffix}_from_bits(({unsigned})0 - ({unsigned})a);
}}
static {signed} shera_{suffix}_div({signed} a, {signed} b) {{
    if (b == 0) shera_native_panic();
    if (a == {min_macro} && b == -1) return {min_macro};
    return ({signed})(a / b);
}}
static {signed} shera_{suffix}_mod({signed} a, {signed} b) {{
    if (b == 0) shera_native_panic();
    if (a == {min_macro} && b == -1) return 0;
    return ({signed})(a % b);
}}
"""
        )
    return "\n".join(blocks)


def _infer_expr_type(
    expr: Expr,
    env: dict[str, str],
    expected: str | None = None,
) -> str:
    if expr.kind == "number":
        return expected or "Int"
    if expr.kind == "bool":
        return "Bool"
    if expr.kind in ("ident", "old"):
        try:
            return env[expr.value]
        except KeyError as exc:
            raise NativeLoweringError(f"unknown native identifier: {expr.value}") from exc
    if expr.kind == "result":
        if "result" not in env:
            raise NativeLoweringError("result is only available in a vow")
        return env["result"]
    if expr.kind == "unary":
        op = expr.value
        child = _infer_expr_type(expr.children[0], env, expected)
        if op == "!":
            if child != "Bool":
                raise NativeLoweringError("Boolean negation requires Bool")
            return "Bool"
        if op == "-" and child != "Bool":
            return child
        raise NativeLoweringError(f"unsupported unary operator: {op}")
    if expr.kind == "binary":
        op = expr.value
        left = _infer_expr_type(expr.children[0], env, expected)
        right = _infer_expr_type(expr.children[1], env, left)
        if op in ("==", "!=", "<", "<=", ">", ">="):
            if left != right:
                raise NativeLoweringError("comparison operands must have the same scalar type")
            return "Bool"
        if op in ("&&", "||", "implies"):
            if left != "Bool" or right != "Bool":
                raise NativeLoweringError(f"{op} requires Bool operands")
            return "Bool"
        if op in ("+", "-", "*", "/", "%"):
            if left != right or left == "Bool":
                raise NativeLoweringError("arithmetic operands must have the same integer type")
            return left
        raise NativeLoweringError(f"unsupported binary operator: {op}")
    if expr.kind == "ite":
        condition, yes, no = expr.children
        if _infer_expr_type(condition, env, "Bool") != "Bool":
            raise NativeLoweringError("flow condition must be Bool")
        yes_type = _infer_expr_type(yes, env, expected)
        no_type = _infer_expr_type(no, env, yes_type)
        if yes_type != no_type:
            raise NativeLoweringError("flow branches must have the same native type")
        return yes_type
    raise NativeLoweringError(f"unsupported native expression: {expr.kind}")


def _emit_expr(expr: Expr, env: dict[str, str], expected: str) -> str:
    kind = expr.kind
    if kind == "number":
        value = int(expr.value)
        if expected in _INT_TYPES:
            width = _INT_TYPES[expected][5]
            minimum = -(1 << (width - 1))
            maximum = (1 << (width - 1)) - 1
            if not minimum <= value <= maximum:
                raise NativeLoweringError(f"integer literal {value} is outside {expected}")
        elif expected != "Int":
            raise NativeLoweringError("numeric literal cannot be used as Bool")
        return str(value)
    if kind == "bool":
        if expected != "Bool":
            raise NativeLoweringError("Boolean literal used where an integer is required")
        return "true" if expr.value else "false"
    if kind == "ident":
        actual = env.get(expr.value)
        if actual != expected:
            raise NativeLoweringError(f"identifier {expr.value} has type {actual}, expected {expected}")
        return _safe_c_identifier(expr.value)
    if kind == "old":
        actual = env.get(expr.value)
        if actual != expected:
            raise NativeLoweringError(f"old({expr.value}) has type {actual}, expected {expected}")
        return "_old_" + _safe_c_identifier(expr.value)
    if kind == "result":
        if env.get("result") != expected:
            raise NativeLoweringError(f"result has type {env.get('result')}, expected {expected}")
        return "shera_result"
    if kind == "unary":
        op = expr.value
        if op == "!":
            return f"(!{_emit_expr(expr.children[0], env, 'Bool')})"
        if op == "-":
            if expected in _INT_TYPES:
                suffix = f"i{_INT_TYPES[expected][5]}"
                return f"shera_{suffix}_neg({_emit_expr(expr.children[0], env, expected)})"
            return f"(-{_emit_expr(expr.children[0], env, expected)})"
        raise NativeLoweringError(f"unsupported unary operator: {op}")
    if kind == "binary":
        op = expr.value
        if op in ("&&", "||", "implies"):
            left = _emit_expr(expr.children[0], env, "Bool")
            right = _emit_expr(expr.children[1], env, "Bool")
            return f"((!({left})) || ({right}))" if op == "implies" else f"(({left}) {op} ({right}))"
        if op in ("==", "!=", "<", "<=", ">", ">="):
            operand_type = _infer_expr_type(expr.children[0], env)
            left = _emit_expr(expr.children[0], env, operand_type)
            right = _emit_expr(expr.children[1], env, operand_type)
            return f"(({left}) {op} ({right}))"
        left = _emit_expr(expr.children[0], env, expected)
        right = _emit_expr(expr.children[1], env, expected)
        if expected in _INT_TYPES:
            suffix = f"i{_INT_TYPES[expected][5]}"
            helper = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "mod"}[op]
            return f"shera_{suffix}_{helper}(({left}), ({right}))"
        if op == "/":
            return f"shera_int_div(({left}), ({right}))"
        if op == "%":
            return f"shera_int_mod(({left}), ({right}))"
        return f"(({left}) {op} ({right}))"
    if kind == "ite":
        condition, yes, no = expr.children
        cond = _emit_expr(condition, env, "Bool")
        yes_code = _emit_expr(yes, env, expected)
        no_code = _emit_expr(no, env, expected)
        return f"(({cond}) ? ({yes_code}) : ({no_code}))"
    raise NativeLoweringError(f"unsupported native expression: {kind}")


def lower_native_foreign_stub(
    act: ActDecl,
    *,
    source_files_hash: str,
    dsa_semantics: str,
    range_proof: RangeProof | None = None,
) -> str:
    """Lower a foreign declaration to a C boundary stub with mandatory runtime guards.

    External C is outside the Shera DSA model. Consequently, ask/vow checks are
    always emitted and must never be elided on this path.
    """
    if not act.foreign or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", act.foreign):
        raise NativeLoweringError("foreign target must be a valid C function symbol")
    if act.body:
        raise NativeLoweringError("foreign acts must not contain a Shera implementation body")

    env: dict[str, str] = {}
    used_widths: set[int] = set()
    parameters: list[str] = []
    arguments: list[str] = []
    prelude: list[str] = []
    for param in act.params:
        typ = str(param.type)
        c_param_type = c_type(
            param.type, range_proof,
            source_files_hash=source_files_hash, dsa_semantics=dsa_semantics,
        )
        if typ not in ("Bool", "Int", *[f"Int{w}" for w in SUPPORTED_INT_WIDTHS]):
            raise NativeLoweringError(f"unsupported foreign parameter type: {typ}")
        if typ.startswith("Int") and typ != "Int":
            used_widths.add(_INT_TYPES[typ][5])
        name = _safe_c_identifier(param.name)
        parameters.append(f"{c_param_type} {name}")
        arguments.append(name)
        prelude.append(f"    {c_param_type} _old_{name} = {name};")
        env[param.name] = typ

    return_type = str(act.return_type)
    c_return_type = c_type(
        act.return_type, range_proof,
        source_files_hash=source_files_hash, dsa_semantics=dsa_semantics,
    )
    if return_type not in ("Bool", "Int", *[f"Int{w}" for w in SUPPORTED_INT_WIDTHS]):
        raise NativeLoweringError(f"unsupported foreign return type: {return_type}")
    if return_type.startswith("Int") and return_type != "Int":
        used_widths.add(_INT_TYPES[return_type][5])

    body = list(prelude)
    for ask in act.asks:
        if _infer_expr_type(ask, env, "Bool") != "Bool":
            raise NativeLoweringError("ask contract must be Bool")
        body.append(f"    if (!({_emit_expr(ask, env, 'Bool')})) shera_native_panic();")

    signature_args = ", ".join(parameters) if parameters else "void"
    body.append(
        f"    {c_return_type} shera_result = {act.foreign}({', '.join(arguments)});"
    )
    env["result"] = return_type
    for vow in act.vows:
        if _infer_expr_type(vow, env, "Bool") != "Bool":
            raise NativeLoweringError("vow contract must be Bool")
        body.append(f"    if (!({_emit_expr(vow, env, 'Bool')})) shera_native_panic();")
    body.append("    return shera_result;")

    helpers = _intn_helpers(used_widths)
    includes = """#include <stdbool.h>
#include <stdint.h>
#include <limits.h>
#include <stdlib.h>
#include <setjmp.h>

static jmp_buf shera_native_guard_env;
static int shera_native_guard_env_active = 0;
static void shera_native_panic(void) {
    if (shera_native_guard_env_active) longjmp(shera_native_guard_env, 1);
    abort();
}
"""
    int_helpers = """
static int64_t shera_int_div(int64_t a, int64_t b) {
    if (b == 0 || (a == INT64_MIN && b == -1)) shera_native_panic();
    return a / b;
}
static int64_t shera_int_mod(int64_t a, int64_t b) {
    if (b == 0 || (a == INT64_MIN && b == -1)) shera_native_panic();
    return a % b;
}
"""
    checks = [
        f'_Static_assert(sizeof(int{width}_t) * CHAR_BIT == {width}, "Int{width} width");'
        for width in sorted(used_widths)
    ]
    extern_decl = f"extern {c_return_type} {act.foreign}({', '.join(parameters) if parameters else 'void'});"
    function = (
        f"{c_return_type} shera_{_safe_c_identifier(act.name)}({signature_args}) {{\n"
        + "\n".join(body)
        + "\n}\n"
    )
    return (
        f"/* lowering_semantics={LOWERING_SEMANTICS}; ffi_boundary=runtime-guarded; "
        f"source_files_hash={source_files_hash} */\n"
        + includes
        + extern_decl + "\n"
        + "\n".join(checks)
        + int_helpers
        + helpers
        + function
    )



TEXT_ARENA_BUDGET = 1024 * 1024
TEXT_STATUS = {
    "TEXT_ARENA_EXHAUSTED": 1,
    "TEXT_INVALID_UTF8": 2,
    "TEXT_ABI_INVALID": 3,
    "PACT_GUARD_BREACH": 4,
}


def _text_expr_type(expr, env):
    if expr.kind == "text":
        return "Text"
    if expr.kind in ("ident", "old"):
        if expr.value not in env:
            raise NativeLoweringError(f"unknown Text ABI identifier: {expr.value}")
        return env[expr.value]
    if expr.kind == "result":
        if "result" not in env:
            raise NativeLoweringError("result is only available in vow")
        return env["result"]
    if expr.kind == "number":
        return "Int"
    if expr.kind == "bool":
        return "Bool"
    if expr.kind == "ite":
        if _text_expr_type(expr.children[0], env) != "Bool":
            raise NativeLoweringError("Text ABI flow condition must be Bool")
        yes = _text_expr_type(expr.children[1], env)
        no = _text_expr_type(expr.children[2], env)
        if yes != no:
            raise NativeLoweringError("Text ABI flow branches must have the same type")
        return yes
    if expr.kind == "member" and expr.value == "len":
        if _text_expr_type(expr.children[0], env) != "Text":
            raise NativeLoweringError("Text.len requires Text")
        return "Int"
    if expr.kind == "binary":
        left = _text_expr_type(expr.children[0], env)
        right = _text_expr_type(expr.children[1], env)
        op = expr.value
        if op in ("+",) and left == right == "Text":
            return "Text"
        if op in ("+", "-", "*") and left == right == "Int":
            return "Int"
        if op in ("==", "!=") and left == right and left in ("Text", "Bool", "Int"):
            return "Bool"
        if op in ("<", "<=", ">", ">=") and left == right and left in ("Int", "Text"):
            return "Bool"
        if op in ("&&", "||", "implies") and left == right == "Bool":
            return "Bool"
        raise NativeLoweringError(f"unsupported Text ABI binary expression: {left} {op} {right}")
    if expr.kind == "call":
        target = expr.children[0]
        if target.kind == "ident" and target.value == "byte_at" and len(expr.children) == 3:
            if _text_expr_type(expr.children[1], env) != "Text" or _text_expr_type(expr.children[2], env) != "Int":
                raise NativeLoweringError("byte_at requires Text and Int")
            return "Int"
        if target.kind == "ident" and target.value == "slice" and len(expr.children) == 4:
            if _text_expr_type(expr.children[1], env) != "Text" or any(_text_expr_type(x, env) != "Int" for x in expr.children[2:]):
                raise NativeLoweringError("slice requires Text and two Int bounds")
            return "Text"
        if target.kind == "ident" and target.value == "text_from_byte" and len(expr.children) == 2:
            if _text_expr_type(expr.children[1], env) != "Int":
                raise NativeLoweringError("text_from_byte requires Int")
            return "Text"
        if target.kind == "member" and target.value == "contains" and len(expr.children) == 2:
            if _text_expr_type(target.children[0], env) != "Text" or _text_expr_type(expr.children[1], env) != "Text":
                raise NativeLoweringError("Text.contains requires Text operands")
            return "Bool"
    raise NativeLoweringError(f"unsupported Text ABI expression: {expr.kind}")


def _text_c_expr(expr, env, expected, state):
    kind = expr.kind
    if kind == "ite":
        condition = _text_c_expr(expr.children[0], env, "Bool", state)
        yes = _text_c_expr(expr.children[1], env, expected, state)
        no = _text_c_expr(expr.children[2], env, expected, state)
        return f"(({condition}) ? ({yes}) : ({no}))"
    if kind == "text":
        raw = expr.value.encode("utf-8", errors="strict")
        index = state["literal_count"]
        state["literal_count"] += 1
        array = ", ".join(str(byte) for byte in (*raw, 0)) or "0"
        state["declarations"].append(f"    static const uint8_t _shera_lit_{index}[] = {{{array}}};")
        state["prelude"].append(
            f"    shera_text _shera_lit_value_{index};\n"
            f"    int32_t _shera_lit_status_{index} = shera_text_alloc(_shera_lit_{index}, {len(raw)}u, &_shera_lit_value_{index});\n"
            f"    if (_shera_lit_status_{index} != 0) return _shera_lit_status_{index};"
        )
        return f"_shera_lit_value_{index}"
    if kind == "ident":
        if env.get(expr.value) != expected:
            raise NativeLoweringError(f"Text ABI identifier {expr.value} has unexpected type")
        return _safe_c_identifier(expr.value)
    if kind == "old":
        if env.get(expr.value) != expected:
            raise NativeLoweringError(f"Text ABI old({expr.value}) has unexpected type")
        return "_old_" + _safe_c_identifier(expr.value)
    if kind == "result":
        if env.get("result") != expected:
            raise NativeLoweringError("Text ABI result type mismatch")
        return "_shera_result"
    if kind == "number":
        if expected != "Int":
            raise NativeLoweringError("numeric literal requires Int in Text ABI subset")
        value = int(expr.value)
        if not -(1 << 63) <= value < (1 << 63):
            raise NativeLoweringError("Text ABI integer literal is outside Int64")
        return f"INT64_C({value})"
    if kind == "bool":
        if expected != "Bool":
            raise NativeLoweringError("Boolean literal requires Bool")
        return "true" if expr.value else "false"
    if kind == "member" and expr.value == "len":
        base = _text_c_expr(expr.children[0], env, "Text", state)
        return f"((int64_t)({base}).len)"
    if kind == "call":
        target = expr.children[0]
        if target.kind == "ident" and target.value in ("byte_at", "slice", "text_from_byte"):
            name = target.value
            if name == "byte_at":
                text_value = _text_c_expr(expr.children[1], env, "Text", state)
                index_value = _text_c_expr(expr.children[2], env, "Int", state)
                index = state["temp_count"]; state["temp_count"] += 1
                state["prelude"].append(
                    f"    int64_t _shera_byte_{index};\n"
                    f"    int32_t _shera_byte_status_{index} = shera_text_byte_at({text_value}, {index_value}, &_shera_byte_{index});\n"
                    f"    if (_shera_byte_status_{index} != 0) return _shera_byte_status_{index};"
                )
                return f"_shera_byte_{index}"
            index = state["temp_count"]; state["temp_count"] += 1
            if name == "slice":
                text_value = _text_c_expr(expr.children[1], env, "Text", state)
                start_value = _text_c_expr(expr.children[2], env, "Int", state)
                end_value = _text_c_expr(expr.children[3], env, "Int", state)
                helper_call = f"shera_text_slice({text_value}, {start_value}, {end_value}, &_shera_text_{index})"
            else:
                byte_value = _text_c_expr(expr.children[1], env, "Int", state)
                helper_call = f"shera_text_from_byte({byte_value}, &_shera_text_{index})"
            state["prelude"].append(
                f"    shera_text _shera_text_{index};\n"
                f"    int32_t _shera_text_status_{index} = {helper_call};\n"
                f"    if (_shera_text_status_{index} != 0) return _shera_text_status_{index};"
            )
            return f"_shera_text_{index}"
        if target.kind == "member" and target.value == "contains":
            haystack = _text_c_expr(target.children[0], env, "Text", state)
            needle = _text_c_expr(expr.children[1], env, "Text", state)
            return f"shera_text_contains({haystack}, {needle})"
    if kind == "binary":
        op = expr.value
        left_type = _text_expr_type(expr.children[0], env)
        right_type = _text_expr_type(expr.children[1], env)
        if op in ("+", "-", "*") and left_type == right_type == expected == "Int":
            left = _text_c_expr(expr.children[0], env, "Int", state)
            right = _text_c_expr(expr.children[1], env, "Int", state)
            return f"(({left}) {op} ({right}))"
        if op == "+" and left_type == right_type == expected == "Text":
            left = _text_c_expr(expr.children[0], env, "Text", state)
            right = _text_c_expr(expr.children[1], env, "Text", state)
            index = state["temp_count"]
            state["temp_count"] += 1
            state["prelude"].append(
                f"    shera_text _shera_concat_{index};\n"
                f"    int32_t _shera_concat_status_{index} = shera_text_concat({left}, {right}, &_shera_concat_{index});\n"
                f"    if (_shera_concat_status_{index} != 0) return _shera_concat_status_{index};"
            )
            return f"_shera_concat_{index}"
        if op in ("==", "!=") and left_type == right_type == "Text":
            left = _text_c_expr(expr.children[0], env, "Text", state)
            right = _text_c_expr(expr.children[1], env, "Text", state)
            equal = f"shera_text_equal({left}, {right})"
            return equal if op == "==" else f"(!{equal})"
        if op in ("<", "<=", ">", ">=") and left_type == right_type == "Text":
            left = _text_c_expr(expr.children[0], env, "Text", state)
            right = _text_c_expr(expr.children[1], env, "Text", state)
            return f"(shera_text_compare({left}, {right}) {op} 0)"
        if op in ("&&", "||", "implies"):
            left = _text_c_expr(expr.children[0], env, "Bool", state)
            right = _text_c_expr(expr.children[1], env, "Bool", state)
            return f"((!({left})) || ({right}))" if op == "implies" else f"(({left}) {op} ({right}))"
        if op in ("==", "!=", "<", "<=", ">", ">="):
            left = _text_c_expr(expr.children[0], env, left_type, state)
            right = _text_c_expr(expr.children[1], env, right_type, state)
            return f"(({left}) {op} ({right}))"
    raise NativeLoweringError(f"unsupported Text ABI expression node: {kind}")


def _lower_native_text_act(act, *, target, source_files_hash):
    if act.foreign:
        raise NativeLoweringError("Text ABI does not admit foreign acts")
    if act.touch or act.proof_bounds or act.budget_bounds:
        raise NativeLoweringError("E1-C Text subset does not yet admit effects, proof bounds, or runtime budgets")
    if any(str(param.type) not in ("Text", "Int") for param in act.params):
        raise NativeLoweringError("E1-C currently admits direct Text parameters only, with B9 direct Int parameters also supported; aggregates remain excluded")
    return_type = str(act.return_type)
    if return_type not in ("Text", "Bool", "Int"):
        raise NativeLoweringError("E1-C currently admits Text, Bool, or Int direct returns")
    if len(act.body) != 1 or act.body[0].kind != "give" or act.body[0].expr is None:
        raise NativeLoweringError("E1-C Text lowering currently admits a single give expression; holds, loops, and aggregates remain excluded")
    if any(stmt.kind in ("loop", "iter", "match") for stmt in act.body):
        raise NativeLoweringError("E1-C does not admit control-flow or aggregate Text lowering")
    env = {param.name: str(param.type) for param in act.params}
    for param in act.params:
        env["old_" + param.name] = str(param.type)
    state = {"literal_count": 0, "temp_count": 0, "declarations": [], "prelude": []}
    expression = act.body[0].expr
    if _text_expr_type(expression, env) != return_type:
        raise NativeLoweringError("E1-C give expression does not match the declared return type")
    for ask in act.asks:
        if _text_expr_type(ask, env) != "Bool":
            raise NativeLoweringError("E1-C ask must be Bool")
    for vow in act.vows:
        if _text_expr_type(vow, {**env, "result": return_type}) != "Bool":
            raise NativeLoweringError("E1-C vow must be Bool")
    param_decls = []
    arg_names = []
    for param in act.params:
        name = _safe_c_identifier(param.name)
        if str(param.type) == "Text":
            param_decls.extend([f"const uint8_t *{name}_ptr", f"uint32_t {name}_len"])
        else:
            param_decls.append(f"int64_t {name}")
        arg_names.append((name, param.name, str(param.type)))
    if return_type == "Text":
        param_decls.extend(["uint8_t **out_ptr", "uint32_t *out_len"])
    elif return_type == "Bool":
        param_decls.append("bool *out_value")
    else:
        param_decls.append("int64_t *out_value")
    declarations = []
    body = ["    shera_text_arena_used = 0u;"]
    body.append("    if (" + " || ".join(
        ["out_ptr == NULL || out_len == NULL"] if return_type == "Text"
        else ["out_value == NULL"]
    ) + ") return 3;")
    for name, original, parameter_type in arg_names:
        if parameter_type == "Text":
            body.extend([
                f"    shera_text {name};",
                f"    int32_t _shera_input_status_{name} = shera_text_alloc({name}_ptr, {name}_len, &{name});",
                f"    if (_shera_input_status_{name} != 0) return _shera_input_status_{name};",
                f"    shera_text _old_{name} = {name};",
            ])
        else:
            body.append(f"    int64_t _old_{name} = {name};")
    for ask in act.asks:
        state["prelude"] = []
        state["declarations"] = []
        ask_code = _text_c_expr(ask, env, "Bool", state)
        body.extend(state["declarations"])
        body.extend(state["prelude"])
        body.append(f"    if (!({ask_code})) return 4;")
    state["prelude"] = []
    state["declarations"] = []
    value = _text_c_expr(expression, env, return_type, state)
    body.extend(state["declarations"])
    body.extend(state["prelude"])
    body.append(f"    {('shera_text' if return_type == 'Text' else 'bool' if return_type == 'Bool' else 'int64_t')} _shera_result = {value};")
    for vow in act.vows:
        state["prelude"] = []
        state["declarations"] = []
        vow_code = _text_c_expr(vow, {**env, "result": return_type}, "Bool", state)
        body.extend(state["declarations"])
        body.extend(state["prelude"])
        body.append(f"    if (!({vow_code})) return 4;")
    if return_type == "Text":
        body.extend(["    *out_ptr = (uint8_t *)_shera_result.ptr;", "    *out_len = _shera_result.len;"])
    else:
        body.append("    *out_value = _shera_result;")
    body.append("    return 0;")
    arena_decl = ("static _Thread_local uint8_t shera_text_arena[1048576];\nstatic _Thread_local uint32_t shera_text_arena_used = 0u;" if target == "native" else "static uint8_t shera_text_arena[1048576];\nstatic uint32_t shera_text_arena_used = 0u;")
    includes = """
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <limits.h>

typedef struct { const uint8_t *ptr; uint32_t len; } shera_text;
{arena_decl}
const uint8_t *shera_text_arena_base(void) { return shera_text_arena; }
uint32_t shera_text_arena_capacity(void) { return (uint32_t)sizeof(shera_text_arena); }
static void shera_text_bytes_copy(uint8_t *dst, const uint8_t *src, uint32_t n) { for (uint32_t i = 0u; i < n; ++i) dst[i] = src[i]; }
static int32_t shera_text_bytes_equal(const uint8_t *a, const uint8_t *b, uint32_t n) { for (uint32_t i = 0u; i < n; ++i) if (a[i] != b[i]) return 0; return 1; }
static int32_t shera_text_utf8_valid(const uint8_t *s, uint32_t n) {
    uint32_t i = 0u;
    while (i < n) {
        uint8_t a = s[i++];
        if (a <= 0x7fu) continue;
        if (a >= 0xc2u && a <= 0xdfu) {
            if (i >= n || (s[i++] & 0xc0u) != 0x80u) return 0;
        } else if (a >= 0xe0u && a <= 0xefu) {
            if (i + 1u >= n) return 0;
            uint8_t b = s[i++], c = s[i++];
            if ((c & 0xc0u) != 0x80u) return 0;
            if (a == 0xe0u) { if (b < 0xa0u || b > 0xbfu) return 0; }
            else if (a == 0xedu) { if (b < 0x80u || b > 0x9fu) return 0; }
            else if ((b & 0xc0u) != 0x80u) return 0;
        } else if (a >= 0xf0u && a <= 0xf4u) {
            if (i + 2u >= n) return 0;
            uint8_t b = s[i++], c = s[i++], d = s[i++];
            if ((c & 0xc0u) != 0x80u || (d & 0xc0u) != 0x80u) return 0;
            if (a == 0xf0u) { if (b < 0x90u || b > 0xbfu) return 0; }
            else if (a == 0xf4u) { if (b < 0x80u || b > 0x8fu) return 0; }
            else if ((b & 0xc0u) != 0x80u) return 0;
        } else return 0;
    }
    return 1;
}
static int32_t shera_text_alloc(const uint8_t *src, uint32_t len, shera_text *out) {
    if (out == NULL || (src == NULL && len != 0u)) return 3;
    if (!shera_text_utf8_valid(src, len)) return 2;
    if (len == UINT32_MAX || len + 1u > (uint32_t)sizeof(shera_text_arena) - shera_text_arena_used) return 1;
    uint8_t *dst = shera_text_arena + shera_text_arena_used;
    if (len != 0u) shera_text_bytes_copy(dst, src, len);
    dst[len] = 0u;
    shera_text_arena_used += len + 1u;
    out->ptr = dst; out->len = len;
    return 0;
}
static int32_t shera_text_byte_at(shera_text text, int64_t index, int64_t *out) {
    if (out == NULL || index < 0 || (uint64_t)index >= (uint64_t)text.len) return 4;
    *out = (int64_t)text.ptr[(uint32_t)index];
    return 0;
}
static int32_t shera_text_slice(shera_text text, int64_t start, int64_t end, shera_text *out) {
    if (out == NULL || start < 0 || end < start || (uint64_t)end > (uint64_t)text.len) return 4;
    return shera_text_alloc(text.ptr + (uint32_t)start, (uint32_t)(end - start), out);
}
static int32_t shera_text_from_byte(int64_t value, shera_text *out) {
    if (out == NULL || value < 0 || value > 127) return 4;
    uint8_t byte = (uint8_t)value;
    return shera_text_alloc(&byte, 1u, out);
}
static int32_t shera_text_concat(shera_text a, shera_text b, shera_text *out) {
    if (a.len > UINT32_MAX - b.len) return 1;
    uint32_t len = a.len + b.len;
    if (len == UINT32_MAX || len + 1u > (uint32_t)sizeof(shera_text_arena) - shera_text_arena_used) return 1;
    uint8_t *dst = shera_text_arena + shera_text_arena_used;
    if (a.len) shera_text_bytes_copy(dst, a.ptr, a.len);
    if (b.len) shera_text_bytes_copy(dst + a.len, b.ptr, b.len);
    dst[len] = 0u; shera_text_arena_used += len + 1u;
    out->ptr = dst; out->len = len; return 0;
}
static bool shera_text_equal(shera_text a, shera_text b) {
    return a.len == b.len && (a.len == 0u || shera_text_bytes_equal(a.ptr, b.ptr, a.len));
}
static int32_t shera_text_compare(shera_text a, shera_text b) {
    uint32_t n = a.len < b.len ? a.len : b.len;
    for (uint32_t i = 0u; i < n; ++i) {
        if (a.ptr[i] < b.ptr[i]) return -1;
        if (a.ptr[i] > b.ptr[i]) return 1;
    }
    return a.len < b.len ? -1 : (a.len > b.len ? 1 : 0);
}
static bool shera_text_contains(shera_text a, shera_text b) {
    if (b.len == 0u) return true;
    if (b.len > a.len) return false;
    for (uint32_t i = 0u; i <= a.len - b.len; ++i)
        if (shera_text_bytes_equal(a.ptr + i, b.ptr, b.len)) return true;
    return false;
}
"""
    signature = ", ".join(param_decls) if param_decls else "void"
    fn = f"int32_t shera_{_safe_c_identifier(act.name)}({signature}) {{\n" + "\n".join(body) + "\n}\n"
    return (
        f"/* lowering_semantics={TEXT_LOWERING_SEMANTICS}; target={target}; text_abi=ptr-len-v1; source_files_hash={source_files_hash} */\n"
        + includes.replace("{arena_decl}", arena_decl) + "\n" + fn
    )


def lower_native_act(
    act: ActDecl,
    *,
    source_files_hash: str,
    dsa_semantics: str,
    range_proof: RangeProof | None = None,
    semantic_proof: NativeSemanticProof | None = None,
    elide_guards: bool = False,
    program=None,
    target: str = "native",
) -> str:
    """Return C source for one act in the versioned DSA-bounded native subset.

    This function only lowers a supplied AST. It does not invoke DSA and therefore
    does not create authoritative proof evidence. The build orchestration must obtain
    RangeProof from the real verifier before admitting mathematical Int.
    """
    def has_advanced_expr(expr):
        if expr is None:
            return False
        if expr.kind in ("list", "member"):
            return True
        if expr.kind == "call" and expr.children:
            target = expr.children[0]
            if target.kind == "ident" and target.value in {
                "map", "OptionSome", "ResultOk", "ResultErr", "empty_list", "push"
            }:
                return True
        return any(has_advanced_expr(child) for child in expr.children)

    if target not in ("native", "wasm32"):
        raise NativeLoweringError(f"unsupported native target: {target}")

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
        if program is None:
            raise NativeLoweringError("A4 concurrency lowering requires the complete Program context")
        from src.lower.parity import lower_native_parity_act
        return lower_native_parity_act(
            act, program,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
            range_proof=range_proof,
            semantic_proof=semantic_proof,
            elide_guards=elide_guards,
            target=target,
        )

    direct_text = any(str(param.type) == "Text" for param in act.params) or str(act.return_type) == "Text"
    if direct_text:
        if semantic_proof is not None or elide_guards:
            raise NativeLoweringError("E1-C Text ABI guards cannot be elided")
        return _lower_native_text_act(act, target=target, source_files_hash=source_files_hash)

    shape_names = {shape.name for shape in getattr(program, "shapes", [])}
    advanced_types = {"List<Int>", "Option<Int>", "Result<Int,Int>"} | shape_names
    has_advanced = any(
        str(item.type) in advanced_types
        for item in [*act.params]
    ) or str(act.return_type) in advanced_types
    has_advanced = has_advanced or any(
        stmt.kind in ("match", "loop", "iter")
        or (stmt.type is not None and str(stmt.type) in advanced_types)
        or has_advanced_expr(stmt.expr)
        or any(
            (has_advanced_expr(pattern) if isinstance(pattern, Expr) else False) or
            (has_advanced_expr(arm) if isinstance(arm, Expr) else False)
            for pattern, arm in stmt.arms
        )
        or any(has_advanced_expr(item.expr) for item in stmt.body)
        for stmt in act.body
    )
    if has_advanced and program is None:
        needs_program = (
            any(str(item.type) in advanced_types for item in act.params)
            or str(act.return_type) in advanced_types
            or any(
                stmt.kind == "match"
                or (stmt.type is not None and str(stmt.type) in advanced_types)
                or has_advanced_expr(stmt.expr)
                for stmt in act.body
            )
        )
        if needs_program:
            raise NativeLoweringError(
                "F3-A2 aggregate lowering requires the complete Program declaration context"
            )
        # Preserve the A1 explicit unsupported-statement diagnostic for loops
        # when callers use the legacy AST-only lowerer without Program context.
        has_advanced = False
    _SCALAR_WASM_RESULT_PARAMS = {"Bool", "Int"}
    wasm_result_abi_only = (
        target == "wasm32"
        and str(act.return_type) == "Result<Int,Int>"
        and all(str(param.type) in _SCALAR_WASM_RESULT_PARAMS for param in act.params)
        and all(stmt.kind == "give" for stmt in act.body)
    )
    if wasm_result_abi_only:
        def wasm_result_expr_supported(expr):
            if expr is None:
                return True
            if expr.kind in {"ident", "old", "number", "bool", "result", "unary", "binary", "ite"}:
                return all(wasm_result_expr_supported(child) for child in expr.children)
            if expr.kind == "call" and expr.children:
                target_expr = expr.children[0]
                return (
                    target_expr.kind == "ident"
                    and target_expr.value in {"ResultOk", "ResultErr"}
                    and all(wasm_result_expr_supported(child) for child in expr.children[1:])
                )
            return False

        wasm_result_abi_only = (
            all(wasm_result_expr_supported(expr) for expr in [*act.asks, *act.vows])
            and all(wasm_result_expr_supported(stmt.expr) for stmt in act.body)
        )
        if not wasm_result_abi_only:
            raise NativeLoweringError(
                "wasm32 Result<Int,Int> exception admits only scalar Int/Bool parameters, "
                "ResultOk/ResultErr payloads, and straight-line give expressions"
            )
        if range_proof is None:
            raise NativeLoweringError(
                "wasm32 Result<Int,Int> requires a DSA PROVEN payload range certificate"
            )
        require_int_range_proof(
            range_proof,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
        if range_proof.verdict != "PROVEN" or range_proof.input_domain != "native-int64-abi":
            raise NativeLoweringError(
                "wasm32 Result<Int,Int> requires a PROVEN native-int64-abi payload range certificate"
            )
        if range_proof.act_name != act.name:
            raise NativeLoweringError("Int range proof obligation identity does not match this act")
    def wasm_list_building_subset():
        if target != "wasm32":
            return False
        if getattr(program, "forms", []) or getattr(program, "shapes", []):
            return False
        allowed_types={"Bool","Int","Int8","Int16","Int32","Int64","List<Int>"}
        if any(str(param.type) not in allowed_types for param in act.params):
            return False
        if str(act.return_type) not in allowed_types - {"List<Int>"}:
            return False
        found_list_operation=False

        def expression_supported(expr, env):
            nonlocal found_list_operation
            if expr is None:
                return True
            if expr.kind not in {
                "number","bool","ident","old","result","list","member",
                "call","unary","binary","ite"
            }:
                return False
            if expr.kind=="list":
                found_list_operation=True
            if expr.kind=="member" and expr.value!="len":
                return False
            if expr.kind=="call":
                if not expr.children:
                    return False
                target_expr=expr.children[0]
                if target_expr.kind!="ident":
                    return False
                if target_expr.value in ("empty_list","push"):
                    found_list_operation=True
                elif target_expr.value not in env or env[target_expr.value]!="List<Int>":
                    return False
            return all(expression_supported(child,env) for child in expr.children)

        def block_supported(statements, env):
            nonlocal found_list_operation
            local=dict(env)
            for stmt in statements:
                if stmt.kind not in ("hold","assign","give","iter","expr"):
                    return False
                if stmt.type is not None and str(stmt.type) not in allowed_types:
                    return False
                if stmt.kind=="iter":
                    found_list_operation=True
                    if not expression_supported(stmt.expr,local):
                        return False
                    if not stmt.name or stmt.name in local:
                        return False
                    nested=dict(local)
                    nested[stmt.name]="Int"
                    if not block_supported(stmt.body,nested):
                        return False
                    continue
                if not expression_supported(stmt.expr,local):
                    return False
                if stmt.kind=="hold":
                    if stmt.type is None:
                        return False
                    typ=str(stmt.type)
                    if typ not in allowed_types or not stmt.name or stmt.name in local:
                        return False
                    local[stmt.name]=typ
                elif stmt.kind=="assign":
                    if stmt.name not in local:
                        return False
                elif stmt.kind=="give" and str(act.return_type)=="List<Int>":
                    return False
            return True

        env={param.name:str(param.type) for param in act.params}
        return (
            block_supported(act.body,env)
            and all(expression_supported(expr,env) for expr in [*act.asks,*act.vows])
            and found_list_operation
        )

    wasm_list_building=wasm_list_building_subset()
    if (
        target == "wasm32" and has_advanced
        and not wasm_result_abi_only and not wasm_list_building
    ):
        raise NativeLoweringError(
            "wasm32 currently admits only the scalar F3-A1 emitter subset and the bounded B10 List<Int> value subset"
        )
    if has_advanced:
        from src.lower.parity import lower_native_parity_act
        return lower_native_parity_act(
            act, program,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
            range_proof=range_proof,
            semantic_proof=semantic_proof,
            elide_guards=elide_guards,
            target=target,
        )

    if target == "wasm32" and act.foreign:
        if semantic_proof is not None or elide_guards:
            raise NativeLoweringError("WASM host import boundary guards cannot be elided")
        if act.foreign != "shera_host_add":
            raise NativeLoweringError("WASM admits only the registered host operation shera_host_add; other imports fail closed")
        if act.touch:
            raise NativeLoweringError("shera_host_add is registered with no effects; non-empty touch declarations fail closed")
        if [str(p.type) for p in act.params] != ["Int32", "Int32"] or str(act.return_type) != "Int32":
            raise NativeLoweringError("shera_host_add ABI requires exactly two Int32 parameters and an Int32 result")
        if act.body:
            raise NativeLoweringError("foreign acts must not contain a Shera implementation body")
        env = {p.name: str(p.type) for p in act.params}
        lines = [
            "#include <stdint.h>",
            "#include <limits.h>",
            "static void shera_native_panic(void) { __builtin_trap(); }",
            '__attribute__((import_module("env"), import_name("shera_host_call")))',
            "extern int32_t shera_host_call(int32_t capability_handle, int32_t left, int32_t right);",
            "int32_t shera_" + _safe_c_identifier(act.name) + "(int32_t capability_handle, int32_t " + _safe_c_identifier(act.params[0].name) + ", int32_t " + _safe_c_identifier(act.params[1].name) + ") {",
        ]
        for param in act.params:
            pname = _safe_c_identifier(param.name)
            lines.append("    int32_t _old_" + pname + " = " + pname + ";")
        for ask in act.asks:
            if _infer_expr_type(ask, env, "Bool") != "Bool":
                raise NativeLoweringError("ask contract must be Bool")
            lines.append("    if (!(" + _emit_expr(ask, env, "Bool") + ")) shera_native_panic();")
        lines.append("    int32_t shera_result = shera_host_call(capability_handle, " + _safe_c_identifier(act.params[0].name) + ", " + _safe_c_identifier(act.params[1].name) + ");")
        env["result"] = "Int32"
        for vow in act.vows:
            if _infer_expr_type(vow, env, "Bool") != "Bool":
                raise NativeLoweringError("vow contract must be Bool")
            lines.append("    if (!(" + _emit_expr(vow, env, "Bool") + ")) shera_native_panic();")
        lines.extend(["    return shera_result;", "}"])
        return "/* lowering_semantics=" + LOWERING_SEMANTICS + "; target=wasm32; host_import=shera_host_add */" + chr(10) + chr(10).join(lines) + chr(10)

    if act.foreign:
        if semantic_proof is not None or elide_guards:
            raise NativeLoweringError("foreign boundary ask/vow guards cannot be elided")
        return lower_native_foreign_stub(
            act,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
            range_proof=range_proof,
        )
    if elide_guards:
        require_native_semantic_proof(
            semantic_proof, act,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
    elif semantic_proof is not None:
        require_native_semantic_proof(
            semantic_proof, act,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
    if range_proof is not None:
        require_int_range_proof(
            range_proof, source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
        if range_proof.act_name != act.name:
            raise NativeLoweringError("Int range proof obligation identity does not match this act")

    env: dict[str, str] = {}
    used_widths: set[int] = set()
    for param in act.params:
        typ = str(param.type)
        c_type(
            param.type,
            range_proof,
            source_files_hash=source_files_hash,
            dsa_semantics=dsa_semantics,
        )
        if typ not in ("Bool", "Int", *[f"Int{w}" for w in SUPPORTED_INT_WIDTHS]):
            raise NativeLoweringError(f"unsupported parameter type: {typ}")
        if typ.startswith("Int") and typ != "Int":
            used_widths.add(_INT_TYPES[typ][5])
        env[param.name] = typ

    return_type = str(act.return_type)
    c_return_type = c_type(
        act.return_type,
        range_proof,
        source_files_hash=source_files_hash,
        dsa_semantics=dsa_semantics,
    )
    if return_type.startswith("Int") and return_type != "Int":
        used_widths.add(_INT_TYPES[return_type][5])

    body: list[str] = []
    for param in act.params:
        body.append(f"    {c_type(param.type, range_proof, source_files_hash=source_files_hash, dsa_semantics=dsa_semantics)} _old_{_safe_c_identifier(param.name)} = {_safe_c_identifier(param.name)};")
    # ASK is the trust boundary against untrusted host input; never elided.
    for ask in act.asks:
        if _infer_expr_type(ask, env, "Bool") != "Bool":
            raise NativeLoweringError("ask contract must be Bool")
        body.append(f"    if (!({_emit_expr(ask, env, 'Bool')})) shera_native_panic();")
    gave_result = False
    for stmt in act.body:
        if gave_result:
            raise NativeLoweringError("statements after give are not supported")
        if stmt.kind == "hold":
            if not stmt.name or stmt.name in env:
                raise NativeLoweringError("hold must declare a new local identifier")
            inferred = _infer_expr_type(stmt.expr, env, str(stmt.type) if stmt.type else None)
            typ = str(stmt.type) if stmt.type else inferred
            if inferred != typ:
                raise NativeLoweringError(f"hold {stmt.name} type mismatch: {inferred} != {typ}")
            local_c_type = c_type(
                typ,
                range_proof,
                source_files_hash=source_files_hash,
                dsa_semantics=dsa_semantics,
            )
            if typ.startswith("Int") and typ != "Int":
                used_widths.add(_INT_TYPES[typ][5])
            value = _emit_expr(stmt.expr, env, typ)
            body.append(f"    {local_c_type} {_safe_c_identifier(stmt.name)} = {value};")
            env[stmt.name] = typ
        elif stmt.kind == "assign":
            if stmt.name not in env:
                raise NativeLoweringError(f"assignment target is not a held local: {stmt.name}")
            typ = env[stmt.name]
            if _infer_expr_type(stmt.expr, env, typ) != typ:
                raise NativeLoweringError(f"assignment type mismatch: {stmt.name}")
            value = _emit_expr(stmt.expr, env, typ)
            body.append(f"    {_safe_c_identifier(stmt.name)} = {value};")
        elif stmt.kind == "give":
            if stmt.expr is None:
                raise NativeLoweringError("give requires a return expression")
            inferred = _infer_expr_type(stmt.expr, env, return_type)
            if inferred != return_type:
                raise NativeLoweringError(f"give type mismatch: {inferred} != {return_type}")
            value = _emit_expr(stmt.expr, env, return_type)
            body.append(f"    {c_return_type} shera_result = {value};")
            env["result"] = return_type
            # VOW checks may be elided when DSA PROVEN.
            if not elide_guards:
                for vow in act.vows:
                    if _infer_expr_type(vow, env, "Bool") != "Bool":
                        raise NativeLoweringError("vow contract must be Bool")
                    body.append(f"    if (!({_emit_expr(vow, env, 'Bool')})) shera_native_panic();")
            body.append("    return shera_result;")
            gave_result = True
        else:
            raise NativeLoweringError(f"unsupported native statement: {stmt.kind}")

    if not gave_result:
        raise NativeLoweringError("native act must end with give")

    helpers = _intn_helpers(used_widths)
    if target == "wasm32":
        includes = """#include <stdbool.h>
#include <stdint.h>
#include <limits.h>

static void shera_native_panic(void) { __builtin_trap(); }
"""
    else:
        includes = """#include <stdbool.h>
#include <stdint.h>
#include <limits.h>
#include <stdlib.h>
#include <setjmp.h>

static jmp_buf shera_native_guard_env;
static int shera_native_guard_env_active = 0;
static void shera_native_panic(void) {
    if (shera_native_guard_env_active) longjmp(shera_native_guard_env, 1);
    abort();
}
"""
    int_helpers = """
static int64_t shera_int_div(int64_t a, int64_t b) {
    if (b == 0 || (a == INT64_MIN && b == -1)) shera_native_panic();
    return a / b;
}
static int64_t shera_int_mod(int64_t a, int64_t b) {
    if (b == 0 || (a == INT64_MIN && b == -1)) shera_native_panic();
    return a % b;
}
"""
    checks = []
    for width in sorted(used_widths):
        checks.append(
            f'_Static_assert(sizeof(int{width}_t) * CHAR_BIT == {width}, "Int{width} width");'
        )
    signature = ", ".join(
        f"{c_type(p.type, range_proof, source_files_hash=source_files_hash, dsa_semantics=dsa_semantics)} "
        f"{_safe_c_identifier(p.name)}"
        for p in act.params
    ) or "void"
    function = (
        f"{c_return_type} shera_{_safe_c_identifier(act.name)}({signature}) {{\n"
        + "\n".join(body)
        + "\n}\n"
    )
    return (
        f"/* lowering_semantics={LOWERING_SEMANTICS}; target={target}; source_files_hash={source_files_hash} */\n"
        + includes
        + "\n".join(checks)
        + int_helpers
        + helpers
        + function
    )


# Preserve the existing metadata lowerer used by the unchanged shera build command.
def serialize_guard_expr(expr):
    """Preserve the complete contract expression as structured AST data."""
    return {
        "kind": expr.kind,
        "value": expr.value,
        "children": [serialize_guard_expr(child) for child in getattr(expr, "children", ())],
    }


def lower_act(act, tier, report=None, tier_policy=None):
    # A static guard is removable only when the selected verifier returns PROVEN.
    verified = bool(tier in (2, 3) and report and report.get("verdict") == "PROVEN")
    if tier_policy == "auto-v1":
        label = "verified" if verified else "unknown"
    else:
        label = {1: "unverified", 2: "verified-partial", 3: "verified" if verified else "unknown"}[tier]
    guards = []
    if tier == 1 or not verified:
        guards.extend([{"kind": "ask", "expr": serialize_guard_expr(expr)} for expr in act.asks])
        guards.extend([{"kind": "vow", "expr": serialize_guard_expr(expr)} for expr in act.vows])
    lowered = {
        "act": act.name,
        "tier": tier,
        "binary_label": label,
        "guards": guards,
        "runtime_monitored": [{"name": b.name, "label": "RUNTIME-MONITORED"} for b in act.budget_bounds],
        "proof_bounds": {
            "status": "ignored-and-recorded" if tier == 1 else "requires-static-proof",
            "items": [b.name for b in act.proof_bounds],
        },
    }
    if tier_policy:
        lowered["tier_policy"] = tier_policy
    return lowered
