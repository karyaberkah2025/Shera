from __future__ import annotations

import re
from pathlib import Path

from src.interp.interpreter import RuntimeGuardError
from src.ledger.native_auth import NativeAuthenticationError
from src.runtime.text_abi import TextABIError
from src.runtime.wasm_host import execute_authenticated_wasm_fd


def parse_host_integer(raw: str) -> int:
    """Normalize an untrusted host value using the established Phase 3 contract."""
    if not isinstance(raw, str):
        raise ValueError("host integer input must be text")
    normalized = raw.strip(" \t\r\n")
    if not re.fullmatch(r"[+-]?[0-9]+", normalized):
        raise ValueError("host integer must be ASCII decimal")
    value = int(normalized, 10)
    if not -(1 << 63) <= value < (1 << 63):
        raise ValueError("host Int is outside signed Int64")
    return value


def parse_host_boolean(raw: str) -> bool:
    """Accept only the two canonical ASCII boolean tokens used by this adapter."""
    if not isinstance(raw, str):
        raise ValueError("host boolean input must be text")
    normalized = raw.strip(" \t\r\n")
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise ValueError("host boolean must be ASCII true or false")


class SSSVHostValidator:
    """Host boundary for the signed SSSV Phase 3 WASM validator.

    The adapter accepts an already-built artifact directory (WASM module,
    sibling manifest.json, and external Ed25519 trust key). Every invocation
    uses Shera's existing authenticated open-fd executor; authentication or
    ABI failures propagate as errors and never fall back to an interpreter.
    """

    def __init__(
        self,
        artifact_path: str | Path,
        trust_key_path: str | Path,
        *,
        act_name: str = "main",
    ):
        self.artifact_path = Path(artifact_path)
        self.trust_key_path = Path(trust_key_path)
        self.act_name = act_name
        if not isinstance(act_name, str) or not act_name:
            raise ValueError("SSSV act name must be non-empty text")

    @staticmethod
    def _validated_result(value):
        if not isinstance(value, dict):
            raise ValueError("authenticated SSSV WASM returned a malformed Result")
        tag = value.get("tag")
        values = value.get("values")
        if (
            tag not in ("ResultOk", "ResultErr")
            or not isinstance(values, list)
            or len(values) != 1
            or isinstance(values[0], bool)
            or not isinstance(values[0], int)
        ):
            raise ValueError("authenticated SSSV WASM returned a malformed Result<Int,Int>")
        return {"tag": tag, "values": [values[0]]}

    def validate(self, raw_balance: str, raw_permitted: str) -> dict:
        """Normalize host text, then validate it using authenticated Shera WASM."""
        try:
            balance = parse_host_integer(raw_balance)
            permitted = parse_host_boolean(raw_permitted)
        except ValueError as exc:
            return {"status": "REJECTED_HOST", "reason": str(exc)}

        try:
            execution = execute_authenticated_wasm_fd(
                self.artifact_path,
                [balance, permitted],
                self.trust_key_path,
                act_name=self.act_name,
            )
            result = self._validated_result(execution.get("result"))
            return {"status": "VALIDATED", "result": result}
        except NativeAuthenticationError:
            # Authentication is an error, never a host rejection or fallback.
            raise
        except RuntimeGuardError as exc:
            return {"status": "QUARANTINED", "reason": str(exc)}
        except TextABIError as exc:
            return {"status": "QUARANTINED", "reason": exc.category}
        except Exception as exc:
            try:
                import wasmtime
            except ImportError:
                wasmtime = None
            if wasmtime is not None and isinstance(exc, wasmtime.Trap):
                return {"status": "QUARANTINED", "reason": str(exc) or "WASM runtime trap"}
            raise
