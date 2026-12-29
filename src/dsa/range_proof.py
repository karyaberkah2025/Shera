from __future__ import annotations

import time

from src.ast.nodes import ActDecl, Program
from src.dsa.solver import DSA_SEMANTICS, SMTEncoder, SolverUnavailable, UnsupportedFragment, VerificationReport
from src.lower.lower import LOWERING_SEMANTICS, _issue_range_proof


INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1


def verify_int_range(program: Program, act: ActDecl, source_files_hash: str, tier: int = 3):
    """Prove every mathematical-Int input, local, expression intermediate and result fits int64.

    The proof is deliberately limited to straight-line hold/assign/give statements and
    expression-level flow (ite). Unsupported syntax fails closed as UNKNOWN.
    """
    started = time.perf_counter()
    enc = None
    try:
        from src.checker.checker import check
        checked = check(program)
        if checked.errors:
            return VerificationReport(
                "UNKNOWN", act.name, program.realm, tier,
                explanation="type-check failed before range proof: " + "; ".join(checked.errors),
                solver="checker-gate"
            ), None
        if act.foreign:
            return VerificationReport(
                "UNKNOWN", act.name, program.realm, tier,
                explanation="foreign act has no inspectable body for range proof",
                solver="foreign-boundary"
            ), None

        enc = SMTEncoder(
            act, {seal.name: seal.value for seal in program.seals},
            timeout_ms=30000, forms=program.forms, shapes=program.shapes, acts=program.acts
        )
        types = {param.name: str(param.type) for param in act.params}
        terms = {
            param.name: enc.symbolic_value(param.name, str(param.type), strict=True)
            for param in act.params
        }
        old_terms = dict(terms)
        typed_inputs = []
        candidates = []
        for param in act.params:
            if str(param.type) == "Int":
                candidates.append((f"parameter:{param.name}", terms[param.name]))
            typed_inputs.extend(enc.typed_symbols(param.name, terms[param.name]))

        assumptions = list(enc.list_domain_constraints)
        for ask in act.asks:
            assumptions.append(enc.translate(ask, types, "Bool", terms, old_terms))

        def collect_intermediates(expr, env_types, env_terms):
            for node in enc._walk_expr(expr):
                node_type = enc.expr_type(node, env_types, "Int")
                if node_type == "Int":
                    value = enc.translate(node, env_types, "Int", env_terms, old_terms)
                    candidates.append((f"intermediate:{node.kind}:{node.value}", value))

        gave = False
        for index, stmt in enumerate(act.body):
            if gave:
                raise UnsupportedFragment("statement after give is outside the range-proof fragment")
            if stmt.kind == "hold":
                if stmt.name in terms or stmt.expr is None:
                    raise UnsupportedFragment("invalid or duplicate hold in range-proof fragment")
                collect_intermediates(stmt.expr, types, terms)
                typ = str(stmt.type) if stmt.type else enc.expr_type(stmt.expr, types, "Int")
                value = enc.translate(stmt.expr, types, typ, terms, old_terms)
                types[stmt.name] = typ
                terms[stmt.name] = value
                if typ == "Int":
                    candidates.append((f"local:{stmt.name}", value))
            elif stmt.kind == "assign":
                if stmt.name not in terms or stmt.name not in types or stmt.expr is None:
                    raise UnsupportedFragment("assignment target is not a known local")
                collect_intermediates(stmt.expr, types, terms)
                typ = types[stmt.name]
                terms[stmt.name] = enc.translate(stmt.expr, types, typ, terms, old_terms)
                if typ == "Int":
                    candidates.append((f"local:{stmt.name}:assigned", terms[stmt.name]))
            elif stmt.kind == "give":
                if stmt.expr is None:
                    raise UnsupportedFragment("give requires an expression")
                collect_intermediates(stmt.expr, types, terms)
                typ = str(act.return_type)
                result = enc.translate(stmt.expr, types, typ, terms, old_terms)
                if typ == "Int":
                    candidates.append(("return", result))
                gave = True
            else:
                raise UnsupportedFragment(f"statement {stmt.kind} is outside the straight-line range-proof fragment")
        if not gave:
            raise UnsupportedFragment("range proof requires a reachable give")
        if not candidates:
            return VerificationReport(
                "NOT_REQUIRED", act.name, program.realm, tier,
                explanation="act has no mathematical Int values requiring int64 range proof",
                solver="dsa-range-z3"
            ), None

        lower = enc.num(INT64_MIN, "Int")
        upper = enc.num(INT64_MAX, "Int")
        obligations = []
        for _, value in candidates:
            obligations.append(enc.backend.mk_ge(enc.ctx, value, lower))
            obligations.append(enc.backend.mk_le(enc.ctx, value, upper))
        in_range = enc.args(enc.backend.mk_and, obligations)
        solver = enc.backend.mk_solver(enc.ctx)
        enc.backend.solver_inc(enc.ctx, solver)
        try:
            enc.backend.set_timeout(enc.ctx, solver, 30000)
            verdict, counterexample, version = enc.backend.check(
                enc.ctx, solver, assumptions,
                enc.backend.mk_not(enc.ctx, in_range), typed_inputs
            )
        finally:
            enc.backend.solver_dec(enc.ctx, solver)

        report = VerificationReport(
            verdict, act.name, program.realm, tier,
            obligation="all mathematical Int inputs, locals, intermediates and result fit signed int64",
            counter_example=counterexample or None,
            explanation=(
                "DSA proved every mathematical Int value and intermediate is within signed int64"
                if verdict == "PROVEN" else
                "DSA found a value or intermediate outside signed int64"
                if verdict == "BREACH" else
                "DSA could not prove the complete int64 range obligation"
            ),
            solver=version
        )
        if verdict == "PROVEN":
            proof = _issue_range_proof(
                verdict="PROVEN",
                source_files_hash=source_files_hash,
                dsa_semantics=DSA_SEMANTICS,
                lowering_semantics=LOWERING_SEMANTICS,
                all_values_and_intermediates_in_range=True,
                act_name=act.name,
            )
        else:
            proof = None
        report.elapsed_ms = round((time.perf_counter() - started) * 1000)
        report.timeout_ms = 30000
        return report, proof
    except (SolverUnavailable, UnsupportedFragment, AttributeError, TypeError, ValueError) as exc:
        report = VerificationReport(
            "UNKNOWN", act.name, program.realm, tier,
            explanation=str(exc), solver="unavailable-or-unsupported"
        )
        report.elapsed_ms = round((time.perf_counter() - started) * 1000)
        report.timeout_ms = 30000
        return report, None
    finally:
        if enc is not None:
            enc.close()
