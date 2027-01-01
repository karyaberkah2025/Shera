from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from src.interp.interpreter import RuntimeGuardError
from src.ledger.native_auth import NativeAuthenticationError, verify_native_manifest
from src.ledger.native_recheck import recheck_authenticated_obligations
from src.runtime.text_abi import TextABIError
from src.runtime.wasm_host import execute_authenticated_wasm_fd


class TrustBootError(RuntimeError):
    """Startup trust failure; the application must not begin serving requests."""


def _read_regular_file_bytes(path: str | Path, label: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{label} fd is not a regular file")
        chunks = []
        offset = 0
        while True:
            chunk = os.pread(fd, 1024 * 1024, offset)
            if not chunk:
                break
            chunks.append(chunk)
            offset += len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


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

    Construction performs Trust Boot before the instance can be used by an
    application. Every request still uses Shera's authenticated open-fd
    executor, so replacement after boot is detected again at request time.
    """

    def __init__(
        self,
        artifact_path: str | Path,
        trust_key_path: str | Path,
        *,
        act_name: str = "main",
        deep_recheck: bool = False,
    ):
        self.artifact_path = Path(artifact_path)
        self.trust_key_path = Path(trust_key_path)
        self.act_name = act_name
        if not isinstance(act_name, str) or not act_name:
            raise ValueError("SSSV act name must be non-empty text")
        if type(deep_recheck) is not bool:
            raise ValueError("deep_recheck must be a boolean")
        self.deep_recheck = deep_recheck
        self.trust_status = self._trust_boot()

    def _trust_boot(self) -> str:
        try:
            artifact_bytes = _read_regular_file_bytes(self.artifact_path, "WASM artifact")
            digest = hashlib.sha256(artifact_bytes).hexdigest()
            manifest_path = self.artifact_path.parent / "manifest.json"
            manifest_bytes = _read_regular_file_bytes(manifest_path, "native manifest")
            manifest = json.loads(manifest_bytes.decode("utf-8"))
            payload = verify_native_manifest(
                manifest, self.trust_key_path, self.artifact_path.name, digest
            )
            if payload.get("artifact_kind") != "wasm-module":
                raise NativeAuthenticationError("Trust Boot requires a signed WASM module")
            entries = [
                item for item in payload.get("acts", [])
                if isinstance(item, dict)
                and item.get("binary") == self.artifact_path.name
                and item.get("act") == self.act_name
            ]
            if len(entries) != 1:
                raise NativeAuthenticationError(
                    "signed manifest does not identify exactly one requested WASM act"
                )
            entry = entries[0]
            if entry.get("verdict") == "BREACH":
                raise NativeAuthenticationError("Trust Boot refuses a signed DSA BREACH")
            if entry.get("verdict") == "UNKNOWN" and not entry.get("guards_retained"):
                raise NativeAuthenticationError(
                    "Trust Boot refuses UNKNOWN without retained runtime guards"
                )

            if self.deep_recheck:
                result = recheck_authenticated_obligations(payload, budget_ms=8000)
                if result.get("exit") != "ok":
                    detail = result.get("stdout") or {}
                    reason = detail.get("status") or result.get("exit") or "recheck failed"
                    raise TrustBootError(f"deep trust recheck did not prove the artifact: {reason}")
                return "deep-verified"
            return "verified"
        except TrustBootError:
            raise
        except Exception as exc:
            # Keep the error useful to startup diagnostics without exposing key
            # material or absolute paths through the web health endpoint.
            raise TrustBootError(f"Trust Boot rejected the signed artifact: {exc}") from exc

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
