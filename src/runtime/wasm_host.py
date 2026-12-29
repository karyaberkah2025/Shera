from __future__ import annotations

import json
import os
import secrets
import stat
from pathlib import Path


class WasmCapabilityBroker:
    """Host-minted opaque handles for the single admitted scalar operation."""

    def __init__(self):
        self._resources: dict[int, str] = {}
        self.events: list[dict] = []
        self.calls = 0

    def mint(self) -> int:
        while True:
            handle = secrets.randbelow(0x7ffffffe) + 1
            if handle not in self._resources:
                self._resources[handle] = "shera_host_add"
                return handle

    def invoke(self, handle: int, left: int, right: int, wasmtime):
        if isinstance(handle, bool) or handle not in self._resources:
            self.events.append({"operation": "shera_host_add", "status": "DENIED", "reason": "invalid_or_missing_capability_handle"})
            raise wasmtime.Trap("Shera host capability denied")
        if self._resources[handle] != "shera_host_add":
            self.events.append({"operation": "shera_host_add", "status": "DENIED", "reason": "capability_operation_mismatch"})
            raise wasmtime.Trap("Shera host capability operation mismatch")
        if any(isinstance(value, bool) or not isinstance(value, int) or not -(1 << 31) <= value < (1 << 31) for value in (left, right)):
            self.events.append({"operation": "shera_host_add", "status": "DENIED", "reason": "scalar_abi_range_violation"})
            raise wasmtime.Trap("Shera host scalar ABI range violation")
        self.calls += 1
        result = left + right
        if not -(1 << 31) <= result < (1 << 31):
            self.events.append({"operation": "shera_host_add", "status": "RUNTIME_FAILURE", "reason": "Int32_result_overflow", "assumption_recorded": True, "verdict": "UNKNOWN"})
            raise wasmtime.Trap("Shera host result outside Int32")
        self.events.append({"operation": "shera_host_add", "status": "RETURNED", "result": result, "assumption_recorded": True, "verdict": "UNKNOWN"})
        return result


def execute_authenticated_wasm_fd(artifact_path, argv, trust_key_path, act_name=None):
    """Authenticate and instantiate precisely the bytes read once from the opened fd."""
    import hashlib
    import wasmtime
    from src.ledger.native_auth import verify_native_manifest

    path = Path(artifact_path)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0))
    broker = WasmCapabilityBroker()
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("WASM artifact fd is not a regular file")
        chunks = []
        offset = 0
        while True:
            chunk = os.pread(fd, 1024 * 1024, offset)
            if not chunk:
                break
            chunks.append(chunk)
            offset += len(chunk)
        wasm_bytes = b"".join(chunks)
        digest = hashlib.sha256(wasm_bytes).hexdigest()
        manifest = json.loads((path.parent / "manifest.json").read_text(encoding="utf-8"))
        payload = verify_native_manifest(manifest, trust_key_path, path.name, digest)
        if payload.get("artifact_kind") != "wasm-module":
            raise ValueError("exec-wasm refuses a signed artifact that is not a WASM module")
        entries = [item for item in payload["acts"] if item.get("binary") == path.name]
        if act_name is not None:
            entries = [item for item in entries if item.get("act") == act_name]
        if len(entries) != 1:
            raise ValueError("signed manifest does not identify exactly one WASM act")
        entry = entries[0]
        if entry.get("verdict") == "BREACH":
            raise ValueError("strict WASM execution refuses DSA BREACH")
        if entry.get("verdict") == "UNKNOWN" and not entry.get("guards_retained"):
            raise ValueError("strict WASM execution refuses UNKNOWN without retained runtime guards")
        if entry.get("kind") == "foreign":
            if entry.get("foreign_symbol") != "shera_host_add" or not entry.get("assumption_recorded"):
                raise ValueError("WASM foreign import is not an admitted capability operation")
        engine = wasmtime.Engine()
        module = wasmtime.Module(engine, wasm_bytes)
        store = wasmtime.Store(engine)
        linker = wasmtime.Linker(engine)
        if entry.get("kind") == "foreign":
            imports = list(module.imports)
            if len(imports) != 1 or imports[0].module != "env" or imports[0].name != "shera_host_call":
                raise ValueError("WASM module imports exceed the single registered host operation")
            import_type = imports[0].type
            if (len(import_type.params) != 3 or len(import_type.results) != 1
                    or any(str(value) != "i32" for value in import_type.params)
                    or str(import_type.results[0]) != "i32"):
                raise ValueError("shera_host_call import must have the fixed (i32,i32,i32)->i32 ABI")
            linker.define_func("env", "shera_host_call", import_type,
                               lambda handle, left, right: broker.invoke(handle, left, right, wasmtime))
        instance = linker.instantiate(store, module)
        abi = entry.get("native_abi") or {}
        params = abi.get("params") or []
        if not isinstance(argv, list) or len(argv) != len(params):
            raise ValueError(f"{entry.get('act')} expects {len(params)} scalar arguments")
        call_args = []
        for param, value in zip(params, argv):
            typ = param.get("type")
            if typ == "Bool":
                if not isinstance(value, bool):
                    raise ValueError("WASM Bool argument must be boolean")
            elif typ == "Int32":
                if isinstance(value, bool) or not isinstance(value, int) or not -(1 << 31) <= value < (1 << 31):
                    raise ValueError("WASM Int32 argument is outside its ABI range")
            else:
                raise ValueError("WASM execution admits only Bool and Int32 scalar ABI arguments")
            call_args.append(value)
        if entry.get("kind") == "foreign":
            call_args.insert(0, broker.mint())
        function_name = (abi.get("function") or "")
        if not function_name.startswith("shera_"):
            raise ValueError("signed WASM manifest contains an invalid export name")
        try:
            result = instance.exports(store)[function_name](store, *call_args)
        except wasmtime.Trap as exc:
            if broker.calls:
                broker.events.append({"operation": "shera_host_add", "status": "VOW_FAILURE_OR_POST_IMPORT_TRAP", "reason": str(exc), "assumption_recorded": True, "verdict": "UNKNOWN"})
            raise
        if broker.events:
            _append_wasm_runtime_ledger(path.parent / "ledger.json", broker.events)
        return {"result": result, "act": entry["act"], "artifact_sha256": digest,
                "execution": "verified-open-fd-bytes", "signature": "Ed25519",
                "host_events": broker.events}
    except Exception:
        if broker.events:
            _append_wasm_runtime_ledger(path.parent / "ledger.json", broker.events)
        raise
    finally:
        os.close(fd)


def _append_wasm_runtime_ledger(path: Path, events: list[dict]) -> None:
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        ledger = {"schema_version": 1, "status": "RUNTIME_LEDGER_RECOVERED"}
    ledger.setdefault("runtime_events", []).extend(events)
    path.write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")
