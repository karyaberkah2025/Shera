"""Bounded deterministic monomorphization for explicitly applied generic act calls.

The existing parser represents f[T][args] as a call whose callee is itself
the f[T] call. This resolves that AST shape without changing parser grammar.
"""
from __future__ import annotations

from copy import deepcopy
from src.ast.nodes import Expr, Program, Stmt, TypeRef

MAX_GENERIC_INSTANTIATIONS = 8


class GenericInstantiationError(ValueError):
    """A generic call cannot be resolved within the bounded E4 subset."""


def _substitute_type(type_ref: TypeRef, substitutions: dict[str, TypeRef]) -> TypeRef:
    replacement = substitutions.get(type_ref.name)
    if replacement is not None:
        if type_ref.args:
            raise GenericInstantiationError(
                f"generic type variable {type_ref.name} cannot take type arguments"
            )
        return deepcopy(replacement)
    return TypeRef(type_ref.name, [_substitute_type(arg, substitutions) for arg in type_ref.args])


def _expr_type(expr: Expr, env: dict[str, str]) -> str:
    if expr.kind == "number":
        return "Int"
    if expr.kind == "text":
        return "Text"
    if expr.kind == "bool":
        return "Bool"
    if expr.kind == "form":
        return expr.value
    if expr.kind == "ident":
        try:
            return env[expr.value]
        except KeyError as exc:
            raise GenericInstantiationError(
                f"cannot resolve generic argument type for identifier {expr.value}"
            ) from exc
    if expr.kind == "binary":
        left, right = (_expr_type(child, env) for child in expr.children)
        if left != right:
            raise GenericInstantiationError(
                f"generic call operands have conflicting types: {left} and {right}"
            )
        return "Bool" if expr.value in ("==", "!=", "<", "<=", ">", ">=") else left
    if expr.kind == "ite":
        if _expr_type(expr.children[0], env) != "Bool":
            raise GenericInstantiationError("generic call flow condition must be Bool")
        left, right = (_expr_type(child, env) for child in expr.children[1:])
        if left != right:
            raise GenericInstantiationError(
                f"generic call flow branches have conflicting types: {left} and {right}"
            )
        return left
    raise GenericInstantiationError(
        f"cannot infer concrete generic argument type from {expr.kind} expression"
    )


def _specialization_name(act_name: str, type_name: str) -> str:
    safe_type = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in type_name)
    if not safe_type or safe_type[0].isdigit():
        safe_type = "T_" + safe_type
    return f"{act_name}_{safe_type}"


def monomorphize_program(program: Program) -> Program:
    """Clone a Program with bounded concrete instances of explicitly called generic acts."""
    result = deepcopy(program)
    generic_acts = {
        act.name: act for act in result.acts if getattr(act, "generic_params", [])
    }
    if not generic_acts:
        return result

    instances = {}
    per_act = {name: set() for name in generic_acts}

    def rewrite_expr(expr: Expr, env: dict[str, str]) -> Expr:
        # Existing parser shape for max[Int][a,b]:
        # call(call(ident("max"), ident("Int")), a, b)
        if expr.kind == "call" and expr.children:
            generic_callee = expr.children[0]
            if (
                generic_callee.kind == "call"
                and generic_callee.children
                and generic_callee.children[0].kind == "ident"
                and generic_callee.children[0].value in generic_acts
            ):
                generic_name = generic_callee.children[0].value
                declaration = generic_acts[generic_name]
                generic_params = declaration.generic_params
                if len(generic_params) != 1 or len(generic_callee.children) != 2:
                    raise GenericInstantiationError(
                        f"{generic_name}: only one explicit generic type argument is supported"
                    )
                type_expr = generic_callee.children[1]
                if type_expr.kind != "ident":
                    raise GenericInstantiationError(
                        f"{generic_name}: generic type argument must be a named type"
                    )
                concrete_type = type_expr.value
                if len(expr.children) - 1 != len(declaration.params):
                    raise GenericInstantiationError(
                        f"{generic_name}: expected {len(declaration.params)} arguments, "
                        f"got {len(expr.children) - 1}"
                    )
                actual_types = [_expr_type(argument, env) for argument in expr.children[1:]]
                if not actual_types or any(item != concrete_type for item in actual_types):
                    raise GenericInstantiationError(
                        f"{generic_name}[{concrete_type}]: argument types {actual_types} "
                        "do not match the explicit type argument"
                    )
                key = (generic_name, concrete_type)
                if concrete_type not in per_act[generic_name]:
                    if len(per_act[generic_name]) >= MAX_GENERIC_INSTANTIATIONS:
                        raise GenericInstantiationError(
                            f"{generic_name}: generic instantiation limit exceeded "
                            f"(maximum {MAX_GENERIC_INSTANTIATIONS})"
                        )
                    per_act[generic_name].add(concrete_type)
                if key not in instances:
                    concrete = deepcopy(declaration)
                    concrete.name = _specialization_name(generic_name, concrete_type)
                    substitutions = {generic_params[0].name: TypeRef(concrete_type)}
                    concrete.params = [
                        type(param)(param.name, _substitute_type(param.type, substitutions))
                        for param in concrete.params
                    ]
                    concrete.return_type = _substitute_type(concrete.return_type, substitutions)
                    concrete.generic_params = []
                    concrete_env = {param.name: str(param.type) for param in concrete.params}
                    concrete.asks = [rewrite_expr(item, concrete_env) for item in concrete.asks]
                    concrete.vows = [rewrite_expr(item, concrete_env) for item in concrete.vows]
                    concrete.body = [rewrite_stmt(item, concrete_env) for item in concrete.body]
                    instances[key] = concrete
                rewritten_args = [rewrite_expr(argument, env) for argument in expr.children[1:]]
                return Expr(
                    "call", None,
                    [Expr("ident", instances[key].name), *rewritten_args],
                    expr.line, expr.column,
                )
        return Expr(
            expr.kind, expr.value,
            [rewrite_expr(child, env) for child in expr.children],
            expr.line, expr.column,
        )

    def rewrite_stmt(stmt: Stmt, env: dict[str, str]) -> Stmt:
        clone = deepcopy(stmt)
        if clone.expr is not None:
            clone.expr = rewrite_expr(clone.expr, env)
        clone.body = [rewrite_stmt(item, env) for item in clone.body]
        arms = []
        for pattern, arm in clone.arms:
            if isinstance(arm, Expr):
                arm = rewrite_expr(arm, env)
            elif isinstance(arm, list):
                arm = [rewrite_stmt(item, env) for item in arm]
            arms.append((pattern, arm))
        clone.arms = arms
        return clone

    rewritten_acts = []
    for act in result.acts:
        if act.generic_params:
            # Keep an unused generic declaration available to the checker. Once
            # specialized, only concrete acts enter downstream compiler stages.
            if not any(key[0] == act.name for key in instances):
                rewritten_acts.append(act)
            continue
        env = {param.name: str(param.type) for param in act.params}
        clone = deepcopy(act)
        clone.asks = [rewrite_expr(item, env) for item in clone.asks]
        clone.vows = [rewrite_expr(item, env) for item in clone.vows]
        clone.body = [rewrite_stmt(item, env) for item in clone.body]
        rewritten_acts.append(clone)

    for seal in result.seals:
        seal.value = rewrite_expr(seal.value, {})

    specialized_names = {key[0] for key in instances}
    result.acts = [
        act for act in rewritten_acts
        if not (act.generic_params and act.name in specialized_names)
    ] + [instances[key] for key in sorted(instances)]
    return result
