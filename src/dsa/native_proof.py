from __future__ import annotations

from src.cache.essence import essence_hash
from src.dsa.solver import DSA_SEMANTICS, verify_act
from src.lower.lower import LOWERING_SEMANTICS, NativeSemanticProof, _issue_semantic_proof


def act_calls_foreign(program, act) -> bool:
    """Detect direct and transitive dependencies on external implementations."""
    acts = {item.name: item for item in program.acts}

    def walk_expr(expr):
        if expr is None:
            return
        yield expr
        for child in getattr(expr, "children", ()):
            yield from walk_expr(child)

    def expressions(current):
        for expr in [*current.asks, *current.vows]:
            yield from walk_expr(expr)

        def block(statements):
            for stmt in statements:
                if stmt.expr is not None:
                    yield from walk_expr(stmt.expr)
                if stmt.body:
                    yield from block(stmt.body)
                for pattern, arm in stmt.arms:
                    if not isinstance(pattern, str):
                        yield from walk_expr(pattern)
                    if isinstance(arm, list):
                        yield from block(arm)
                    else:
                        yield from walk_expr(arm)

        yield from block(current.body)

    def visit(current, seen):
        if current.name in seen:
            return False
        seen.add(current.name)
        for node in expressions(current):
            if node.kind == "call" and node.children:
                target = node.children[0]
                if target.kind == "ident" and target.value in acts:
                    callee = acts[target.value]
                    if callee.foreign or visit(callee, seen):
                        return True
        return False

    return visit(act, set())


def verify_native_semantics(program, act, source_files_hash: str, tier: int = 2):
    """Run the real DSA verifier and issue an identity-bound native proof only on PROVEN."""
    constants = {seal.name: seal for seal in program.seals}
    act_essence = essence_hash(act, constants)
    report = verify_act(program, act, tier, act_essence, _validated=True)
    proof = None
    if act_calls_foreign(program, act) and report.verdict != "BREACH":
        report.verdict = "UNKNOWN"
        report.solver = "foreign-boundary-dependency"
        report.explanation = "act depends on a foreign boundary; dependent obligations cannot authorize guard elision"
        return report, None
    if report.verdict == "PROVEN" and tier == 2 and act_essence == essence_hash(act, constants):
        # The source hash binds the constants and declarations outside this act;
        # the canonical act essence independently binds this exact obligation.
        proof = _issue_semantic_proof(
            verdict="PROVEN",
            source_files_hash=source_files_hash,
            dsa_semantics=DSA_SEMANTICS,
            lowering_semantics=LOWERING_SEMANTICS,
            act_name=act.name,
            act_essence=essence_hash(act, {}),
            tier=tier,
        )
    return report, proof
