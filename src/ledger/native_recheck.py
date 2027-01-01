from __future__ import annotations

import time


def recheck_authenticated_obligations(\n    payload: dict, *, budget_ms: int = 8000, deadline: float | None = None\n) -> dict:
    """Re-solve signed PROVEN obligation queries without loading or executing an artifact.

    Returns an exit label, an optional JSON-compatible stdout payload, and an
    optional stderr message. The CLI maps the exit label to its established
    exit-code table; startup callers can fail closed on every non-ok result.
    """
    from src.dsa.solver import Z3Ctypes, SolverUnavailable

    try:
        if deadline is None:\n            deadline = time.monotonic() + (budget_ms / 1000.0)
        audit_chain = payload.get("audit_chain")
        obligations = audit_chain.get("obligations") if isinstance(audit_chain, dict) else None
        queries = payload.get("obligation_queries")
        if not isinstance(obligations, list) or not isinstance(queries, list):
            raise ValueError("manifest has no re-checkable obligation evidence")

        obligation_index = {}
        for obligation in obligations:
            if not isinstance(obligation, dict):
                raise ValueError("audit-chain obligation is malformed")
            identity = (obligation.get("id"), obligation.get("realm"), obligation.get("act"))
            if any(not isinstance(part, str) or not part for part in identity):
                raise ValueError("audit-chain obligation identity is malformed")
            if identity in obligation_index:
                raise ValueError("duplicate audit-chain obligation identity")
            if obligation.get("verdict") not in ("PROVEN", "UNKNOWN", "BREACH", "NOT_RUN"):
                raise ValueError("audit-chain obligation verdict is invalid")
            obligation_index[identity] = obligation

        query_index = {}
        for query in queries:
            identity = (query["id"], query["realm"], query["act"])
            if identity not in obligation_index:
                raise ValueError("orphan obligation query is not bound to audit_chain")
            query_index[identity] = query

        proven = [
            (identity, obligation)
            for identity, obligation in obligation_index.items()
            if obligation.get("verdict") == "PROVEN"
        ]
        for identity, _ in proven:
            query = query_index.get(identity)
            if query is None:
                raise ValueError(f"PROVEN obligation has no embedded query: {identity[0]}")
            settings = query.get("solver_settings")
            if (
                not isinstance(query.get("smt2"), str) or not query["smt2"].strip()
                or not isinstance(settings, dict)
                or settings.get("engine") != "Z3"
                or settings.get("expected") != "UNSAT"
                or type(settings.get("timeout_ms")) is not int
                or not 1 <= settings["timeout_ms"] <= 30000
                or settings.get("format") != "SMT-LIB2"
                or settings.get("dsa_semantics") != payload.get("dsa_semantics")
                or settings.get("producer_verdict") not in ("PROVEN", "UNKNOWN")
                or not isinstance(settings.get("solver_version"), str)
                or not settings["solver_version"]
            ):
                raise ValueError(f"PROVEN obligation query/settings are malformed: {identity[0]}")

        solver = Z3Ctypes() if proven else None
        checked = []
        for identity, _ in proven:
            remaining_ms = int((deadline - time.monotonic()) * 1000)
            if remaining_ms <= 0:
                return {
                    "exit": "unknown",
                    "stdout": {
                        "status": "UNKNOWN", "reason": "recheck wall-clock budget exhausted",
                        "rechecked": len(checked), "budget_ms": budget_ms,
                        "execution": "NOT_PERFORMED",
                    },
                    "stderr": None,
                }
            query = query_index[identity]
            timeout_ms = min(query["solver_settings"]["timeout_ms"], remaining_ms)
            verdict, counterexample = solver.recheck_smt2(query["smt2"], timeout_ms)
            if verdict == "SAT":
                return {
                    "exit": "breach",
                    "stdout": {
                        "status": "BREACH", "obligation_id": identity[0],
                        "counterexample": counterexample, "rechecked": len(checked) + 1,
                        "execution": "NOT_PERFORMED",
                    },
                    "stderr": None,
                }
            if verdict == "UNKNOWN":
                return {
                    "exit": "unknown",
                    "stdout": {
                        "status": "UNKNOWN", "obligation_id": identity[0],
                        "rechecked": len(checked), "execution": "NOT_PERFORMED",
                    },
                    "stderr": None,
                }
            if query["solver_settings"]["producer_verdict"] != "PROVEN":
                return {
                    "exit": "unknown",
                    "stdout": {
                        "status": "UNKNOWN", "obligation_id": identity[0],
                        "reason": "original producer verdict was UNKNOWN; recheck cannot promote it",
                        "rechecked": len(checked), "execution": "NOT_PERFORMED",
                    },
                    "stderr": None,
                }
            checked.append(identity[0])

        unknown_count = sum(1 for item in obligations if item.get("verdict") == "UNKNOWN")
        return {
            "exit": "unknown" if unknown_count else "ok",
            "stdout": {
                "status": "UNKNOWN" if unknown_count else "RECHECKED",
                "rechecked": len(checked), "unknown_preserved": unknown_count,
                "execution": "NOT_PERFORMED", "budget_ms": budget_ms,
            },
            "stderr": None,
        }
    except SolverUnavailable as exc:
        return {
            "exit": "unknown", "stdout": None,
            "stderr": f"artifact re-check solver unavailable: {exc}",
        }
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        return {
            "exit": "audit", "stdout": None,
            "stderr": f"artifact re-check error: {exc}",
        }
