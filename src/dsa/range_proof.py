from __future__ import annotations

import time

from src.ast.nodes import ActDecl, Program
from src.dsa.solver import DSA_SEMANTICS, SMTEncoder, SolverUnavailable, UnsupportedFragment, VerificationReport
from src.lower.lower import LOWERING_SEMANTICS, _issue_range_proof


INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1


def verify_int_range(
    program: Program,
    act: ActDecl,
    source_files_hash: str,
    tier: int = 3,
    *,
    native_abi_inputs: bool = False,
    export_query: bool = False,
):
    """Prove Int-to-int64 safety in source or native-ABI input domain.

    By default Int inputs are mathematical and unbounded. With native_abi_inputs=True,
    parameters are constrained to signed-int64 values crossing the C ABI. Body values and
    vow expressions are checked under successful asks; ask arithmetic is checked before
    asks constrain inputs. Unsupported syntax fails closed as UNKNOWN.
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
            timeout_ms=30000, forms=program.forms, shapes=program.shapes, acts=program.acts,
            capture_queries=export_query,
        )
        types = {param.name: str(param.type) for param in act.params}
        terms = {
            param.name: enc.symbolic_value(param.name, str(param.type), strict=True)
            for param in act.params
        }
        old_terms = dict(terms)
        typed_inputs = []
        body_candidates = []
        ask_candidates = []
        vow_candidates = []
        input_abi_bounds = []

        for param in act.params:
            typed_inputs.extend(enc.typed_symbols(param.name, terms[param.name]))
            if str(param.type) == "Int":
                lower = enc.num(INT64_MIN, "Int")
                upper = enc.num(INT64_MAX, "Int")
                input_abi_bounds.extend([
                    enc.backend.mk_ge(enc.ctx, terms[param.name], lower),
                    enc.backend.mk_le(enc.ctx, terms[param.name], upper),
                ])
                body_candidates.append((f"parameter:{param.name}", terms[param.name]))

        def collect_intermediates(expr, env_types, env_terms, target, prefix):
            for index, node in enumerate(enc._walk_expr(expr)):
                node_type = enc.expr_type(node, env_types, "Int")
                arithmetic = (
                    node.kind == "number"
                    or (node.kind == "binary" and node.value in {"+", "-", "*", "/", "%"})
                    or (node.kind == "unary" and node.value in {"-", "+"})
                )
                if node_type == "Int" and arithmetic:
                    value = enc.translate(node, env_types, "Int", env_terms, old_terms)
                    target.append((f"{prefix}:{index}:{node.kind}:{node.value}", value))

        # Contract asks execute before the body. Only arithmetic/literal nodes are
        # range obligations; comparing an unbounded mathematical Int is itself safe.
        for index, ask in enumerate(act.asks):
            collect_intermediates(ask, types, terms, ask_candidates, f"ask:{index}")

        # ABI bounds are a native-entry assumption only. They never change the
        # source-language mathematical-Int domain.
        assumptions = list(enc.list_domain_constraints)
        if native_abi_inputs:
            assumptions.extend(input_abi_bounds)
        assumptions.extend(
            enc.translate(ask, types, "Bool", terms, old_terms)
            for ask in act.asks
        )

        gave = False
        result_value = None
        for stmt in act.body:
            if gave:
                raise UnsupportedFragment("statement after give is outside the range-proof fragment")
            if stmt.kind == "hold":
                if stmt.name in terms or stmt.expr is None:
                    raise UnsupportedFragment("invalid or duplicate hold in range-proof fragment")
                collect_intermediates(stmt.expr, types, terms, body_candidates, f"hold:{stmt.name}")
                typ = str(stmt.type) if stmt.type else enc.expr_type(stmt.expr, types, "Int")
                value = enc.translate(stmt.expr, types, typ, terms, old_terms)
                types[stmt.name] = typ
                terms[stmt.name] = value
                if typ == "Int":
                    body_candidates.append((f"local:{stmt.name}", value))
            elif stmt.kind == "assign":
                if stmt.name not in terms or stmt.name not in types or stmt.expr is None:
                    raise UnsupportedFragment("assignment target is not a known local")
                collect_intermediates(stmt.expr, types, terms, body_candidates, f"assign:{stmt.name}")
                typ = types[stmt.name]
                terms[stmt.name] = enc.translate(stmt.expr, types, typ, terms, old_terms)
                if typ == "Int":
                    body_candidates.append((f"local:{stmt.name}:assigned", terms[stmt.name]))
            elif stmt.kind == "give":
                if stmt.expr is None:
                    raise UnsupportedFragment("give requires an expression")
                collect_intermediates(stmt.expr, types, terms, body_candidates, "give")
                typ = str(act.return_type)
                result_value = enc.translate(stmt.expr, types, typ, terms, old_terms)
                if typ == "Int":
                    body_candidates.append(("return", result_value))
                elif typ == "Result<Int,Int>":
                    if not isinstance(result_value, dict) or result_value.get("__shape__") != typ:
                        raise UnsupportedFragment("Result<Int,Int> return has no complete symbolic tagged payload")
                    variants = enc.shapes.get(typ, {})
                    payloads = result_value.get("__payloads__", {})
                    if list(variants) != ["ResultOk", "ResultErr"]:
                        raise UnsupportedFragment("Result<Int,Int> canonical variant order is unavailable")
                    for variant_name, fields in variants.items():
                        for field_name, field_type in fields.items():
                            if field_type != "Int":
                                raise UnsupportedFragment(
                                    f"Result payload {variant_name}.{field_name} is not mathematical Int"
                                )
                            payload = payloads.get(variant_name, {}).get(field_name)
                            if payload is None:
                                raise UnsupportedFragment(
                                    f"Result payload {variant_name}.{field_name} is not symbolically available"
                                )
                            body_candidates.append(
                                (f"return-payload:{variant_name}.{field_name}", payload)
                            )
                gave = True
            else:
                raise UnsupportedFragment(
                    f"statement {stmt.kind} is outside the straight-line range-proof fragment"
                )
        if not gave:
            raise UnsupportedFragment("range proof requires a reachable give")

        # Vows execute after a successful ask and body; their C arithmetic is also
        # part of the lowered artifact and must not rely on signed-overflow behavior.
        final_types = dict(types)
        final_terms = dict(terms)
        final_types["result"] = str(act.return_type)
        final_terms["result"] = result_value
        for index, vow in enumerate(act.vows):
            collect_intermediates(vow, final_types, final_terms, vow_candidates, f"vow:{index}")

        if not body_candidates and not ask_candidates and not vow_candidates:
            return VerificationReport(
                "NOT_REQUIRED", act.name, program.realm, tier,
                explanation="act has no mathematical Int values requiring int64 range proof",
                solver="dsa-range-z3"
            ), None

        lower = enc.num(INT64_MIN, "Int")
        upper = enc.num(INT64_MAX, "Int")

        def prove_group(candidates, group_assumptions):
            if not candidates:
                return "PROVEN", {}, enc.backend.version().decode()
            obligations = []
            for _, value in candidates:
                obligations.append(enc.backend.mk_ge(enc.ctx, value, lower))
                obligations.append(enc.backend.mk_le(enc.ctx, value, upper))
            in_range = enc.args(enc.backend.mk_and, obligations)
            solver = enc.backend.mk_solver(enc.ctx)
            enc.backend.solver_inc(enc.ctx, solver)
            try:
                enc.backend.set_timeout(enc.ctx, solver, 30000)
                return enc.backend.check(
                    enc.ctx, solver, group_assumptions,
                    enc.backend.mk_not(enc.ctx, in_range), typed_inputs
                )
            finally:
                enc.backend.solver_dec(enc.ctx, solver)

        # Source-level mathematical Int has no implicit ABI bound. Only the
        # native compilation mode may assume parameters entered through int64.
        ask_assumptions = input_abi_bounds if native_abi_inputs else list(enc.list_domain_constraints)
        ask_verdict, ask_counterexample, ask_version = prove_group(
            ask_candidates, ask_assumptions
        )
        body_verdict, body_counterexample, body_version = prove_group(
            body_candidates, assumptions
        )
        vow_verdict, vow_counterexample, vow_version = prove_group(
            vow_candidates, assumptions
        )
        verdicts = [ask_verdict, body_verdict, vow_verdict]
        verdict = "BREACH" if "BREACH" in verdicts else "UNKNOWN" if "UNKNOWN" in verdicts else "PROVEN"
        counterexample = (
            ask_counterexample if ask_verdict == "BREACH"
            else body_counterexample if body_verdict == "BREACH"
            else vow_counterexample if vow_verdict == "BREACH"
            else {}
        )
        report = VerificationReport(
            verdict, act.name, program.realm, tier,
            obligation=(
                "all native int64-ABI inputs, locals, body/contract arithmetic intermediates and every Result<Int,Int> variant payload fit signed int64"
                if native_abi_inputs and str(act.return_type) == "Result<Int,Int>" else
                "all native int64-ABI inputs, locals, body/contract arithmetic intermediates and result fit signed int64"
                if native_abi_inputs else
                "all mathematical Int inputs, locals, body/contract arithmetic intermediates and every Result<Int,Int> variant payload fit signed int64"
                if str(act.return_type) == "Result<Int,Int>" else
                "all mathematical Int inputs, locals, body/contract arithmetic intermediates and result fit signed int64"
            ),
            counter_example=counterexample or None,
            explanation=(
                (
                    "DSA proved every native int64-ABI input, body value, retained ask/vow arithmetic intermediate, and payload of every Result<Int,Int> variant is within signed int64"
                    if native_abi_inputs and str(act.return_type) == "Result<Int,Int>" else
                    "DSA proved every native int64-ABI input, body value and retained ask/vow arithmetic intermediate is within signed int64"
                    if native_abi_inputs else
                    "DSA proved every mathematical Int input, body value, retained ask/vow arithmetic intermediate, and payload of every Result<Int,Int> variant is within signed int64"
                    if str(act.return_type) == "Result<Int,Int>" else
                    "DSA proved every mathematical Int input, body value and retained ask/vow arithmetic intermediate is within signed int64"
                )
                if verdict == "PROVEN" else
                "DSA found a value or contract/body intermediate outside signed int64"
                if verdict == "BREACH" else
                "DSA could not prove the complete int64 range obligation"
            ),
            solver=",".join(sorted({ask_version, body_version, vow_version}))
        )
        if verdict == "PROVEN":
            proof = _issue_range_proof(
                verdict="PROVEN",
                source_files_hash=source_files_hash,
                dsa_semantics=DSA_SEMANTICS,
                lowering_semantics=LOWERING_SEMANTICS,
                all_values_and_intermediates_in_range=True,
                act_name=act.name,
                input_domain="native-int64-abi" if native_abi_inputs else "mathematical-int",
            )
        else:
            proof = None
        if export_query:
            try:
                report.smt2 = enc.backend.export_counterexample_query(enc.ctx)
            except Exception:
                # Preserve the independently computed range verdict. Strict
                # native builds reject the missing query in their coverage gate.
                report.smt2 = None
        if report.smt2 is not None:
            report.solver_settings = {
                "engine": "Z3", "timeout_ms": 30000, "expected": "UNSAT",
                "dsa_semantics": DSA_SEMANTICS,
                "solver_version": enc.backend.version().decode("utf-8", "replace"),
                "format": "SMT-LIB2", "producer_verdict": report.verdict,
            }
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
