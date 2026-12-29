from __future__ import annotations

from src.cache.essence import essence_hash
from src.dsa.solver import DSA_SEMANTICS, verify_act
from src.lower.lower import LOWERING_SEMANTICS, NativeSemanticProof, _issue_semantic_proof


def verify_native_semantics(program, act, source_files_hash: str, tier: int = 2):
    """Run the real DSA verifier and issue an identity-bound native proof only on PROVEN."""
    constants = {seal.name: seal for seal in program.seals}
    act_essence = essence_hash(act, constants)
    report = verify_act(program, act, tier, act_essence, _validated=True)
    proof = None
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
