from __future__ import annotations

import json
import os
import secrets
import stat
from pathlib import Path
from src.runtime.text_abi import read_wasm_text


class WasmCapabilityBroker:
    """Host-minted, single-use opaque handles for the admitted scalar operation."""

    def __init__(self):
        self._resources: dict[int, str] = {}
        self._consumed_handles: set[int] = set()
        self.events: list[dict] = []
        self.calls = 0

    def mint(self) -> int:
        while True:
            handle = secrets.randbelow(0x7ffffffe) + 1
            if handle not in self._resources and handle not in self._consumed_handles:
                self._resources[handle] = "shera_host_add"
                return handle

    def invoke(self, handle: int, left: int, right: int, wasmtime):
        if isinstance(handle, bool) or not isinstance(handle, int):
            self.events.append({"operation": "shera_host_add", "status": "DENIED", "reason": "invalid_or_missing_capability_handle"})
            raise wasmtime.Trap("Shera host capability denied")

        # Consume authority before validating the request: failed attempts cannot
        # be retried, and a successful token cannot be replayed.
        operation = self._resources.pop(handle, None)
        if operation is None:
            reason = "invalid_or_consumed_capability_handle" if handle in self._consumed_handles else "invalid_or_missing_capability_handle"
            self.events.append({"operation": "shera_host_add", "status": "DENIED", "reason": reason})
            raise wasmtime.Trap("Shera host capability denied")
        self._consumed_handles.add(handle)
        if operation != "shera_host_add":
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
            raise ValueError(f"{entry.get('act')} expects {len(params)} arguments")
        function_name = (abi.get("function") or "")
        if not function_name.startswith("shera_"):
            raise ValueError("signed WASM manifest contains an invalid export name")
        exports = instance.exports(store)
        if abi.get("text_abi"):
            try:
                memory = exports["memory"]
            except KeyError:
                memory = None
            if memory is None:
                raise ValueError("TEXT_ABI_INVALID: WASM module does not export linear memory")
            scratch = bytearray()
            call_args = []
            for param, value in zip(params, argv):
                typ = param.get("type")
                if typ == "Text":
                    if not isinstance(value, str):
                        raise ValueError("TEXT_ABI_INVALID: WASM Text argument must be a string")
                    try:
                        payload = value.encode("utf-8", errors="strict")
                    except UnicodeEncodeError as exc:
                        raise ValueError("TEXT_INVALID_UTF8: WASM Text argument is not valid UTF-8") from exc
                    pointer = memory.data_len(store) + len(scratch)
                    scratch.extend(payload)
                    scratch.append(0)
                    call_args.extend([pointer, len(payload)])
                elif typ == "Bool":
                    if not isinstance(value, bool):
                        raise ValueError("WASM Bool argument must be boolean")
                    call_args.append(value)
                elif typ == "Int32":
                    if isinstance(value, bool) or not isinstance(value, int) or not -(1 << 31) <= value < (1 << 31):
                        raise ValueError("WASM Int32 argument is outside its ABI range")
                    call_args.append(value)
                else:
                    raise ValueError(f"TEXT_ABI_INVALID: unsupported WASM Text ABI parameter {typ!r}")
            # C out-parameters may be uint32_t* or uint64_t*; keep scratch
            # slots naturally aligned even when UTF-8 inputs have odd lengths.
            scratch.extend(b"\0" * ((-len(scratch)) % 8))
            return_type = abi.get("return_type")
            if return_type == "Text":
                out_ptr_slot = memory.data_len(store) + len(scratch)
                scratch.extend(b"\0" * 8)
                out_len_slot = out_ptr_slot + 4
                call_args.extend([out_ptr_slot, out_len_slot])
            elif return_type == "Bool":
                out_value_slot = memory.data_len(store) + len(scratch)
                scratch.extend(b"\0")
                call_args.append(out_value_slot)
            elif return_type == "Int":
                out_value_slot = memory.data_len(store) + len(scratch)
                scratch.extend(b"\0" * 8)
                call_args.append(out_value_slot)
            else:
                raise ValueError("TEXT_ABI_INVALID: unsupported WASM Text ABI return type")
            base = memory.data_len(store)
            required = len(scratch)
            pages = (required + 65535) // 65536
            if pages:
                try:
                    memory.grow(store, pages)
                except Exception as exc:
                    raise ValueError("TEXT_ABI_INVALID: unable to reserve WASM host scratch memory") from exc
            if scratch:
                memory.write(store, bytes(scratch), base)
            try:
                status = int(exports[function_name](store, *call_args))
            except wasmtime.Trap:
                raise
            categories = {
                1: "TEXT_ARENA_EXHAUSTED",
                2: "TEXT_INVALID_UTF8",
                3: "TEXT_ABI_INVALID",
                4: "PACT_GUARD_BREACH",
            }
            if status:
                raise ValueError(f"{categories.get(status, 'TEXT_ABI_INVALID')}: WASM Text ABI invocation failed")
            if return_type == "Text":
                raw_ptr = memory.read(store, out_ptr_slot, out_ptr_slot + 4)
                raw_len = memory.read(store, out_len_slot, out_len_slot + 4)
                result_ptr = int.from_bytes(raw_ptr, "little", signed=False)
                result_len = int.from_bytes(raw_len, "little", signed=False)
                arena_base = int(exports["shera_text_arena_base"](store))
                arena_capacity = int(exports["shera_text_arena_capacity"](store))
                if result_ptr < arena_base or result_ptr + result_len + 1 > arena_base + arena_capacity:
                    raise ValueError("TEXT_ABI_INVALID: WASM Text result is outside its instance arena")
                memory_snapshot = bytes(memory.read(store, 0, memory.data_len(store)))
                result = read_wasm_text(memory_snapshot, result_ptr, result_len)
                # The returned Python string is the host-owned copy. No borrowed
                # pointer is retained across the next invocation on this instance.
            elif return_type == "Bool":
                result = bool(memory.read(store, out_value_slot, out_value_slot + 1)[0])
            else:
                result = int.from_bytes(memory.read(store, out_value_slot, out_value_slot + 8), "little", signed=True)
        else:
            call_args = []
            for param, value in zip(params, argv):
                typ = param.get("type")
                if typ == "Bool":
                    if not isinstance(value, bool):
                        raise ValueError("WASM Bool argument must be boolean")
                elif typ in ("Int", "Int8", "Int16", "Int32", "Int64"):
                    if isinstance(value, bool) or not isinstance(value, int):
                        raise ValueError(f"WASM {typ} argument must be an integer")
                    bits = 64 if typ in ("Int", "Int64") else int(typ[3:])
                    if not -(1 << (bits - 1)) <= value < (1 << (bits - 1)):
                        raise ValueError(f"WASM {typ} argument is outside its ABI range")
                else:
                    raise ValueError("WASM execution admits only Bool and signed integer scalar ABI arguments")
                call_args.append(value)
            if entry.get("kind") == "foreign":
                call_args.insert(0, broker.mint())

            return_type = abi.get("return_type")
            if return_type == "Result<Int,Int>":
                function_type = exports[function_name].type(store)
                wasm_params = [str(item) for item in function_type.params]
                wasm_results = [str(item) for item in function_type.results]
                source_param_types = [
                    "i32" if item.get("type") in ("Bool", "Int8", "Int16", "Int32") else "i64"
                    for item in params
                ]
                if entry.get("kind") == "foreign":
                    source_param_types.insert(0, "i32")
                if wasm_params == ["i32", *source_param_types] and not wasm_results:
                    # The pinned C/WASM sret ABI returns the 16-byte
                    # Result<Int,Int> object through an explicit pointer.
                    try:
                        memory = exports["memory"]
                    except KeyError as exc:
                        raise ValueError("WASM Result sret ABI requires exported linear memory") from exc
                    base = memory.data_len(store)
                    required_end = base + 16
                    current_size = memory.data_len(store)
                    pages = (required_end - current_size + 65535) // 65536
                    if pages:
                        memory.grow(store, pages)
                    memory.write(store, bytes(16), base)
                    exports[function_name](store, base, *call_args)
                    tag = int.from_bytes(memory.read(store, base, base + 4), "little", signed=True)
                    value = int.from_bytes(memory.read(store, base + 8, base + 16), "little", signed=True)
                elif wasm_params == source_param_types and wasm_results == ["i32", "i64"]:
                    # The alternate WASM multi-value ABI returns {tag, payload}.
                    returned = exports[function_name](store, *call_args)
                    if not isinstance(returned, (tuple, list)) or len(returned) != 2:
                        raise ValueError(f"unexpected WASM Result<Int,Int> multi-value return: {returned!r}")
                    tag, value = int(returned[0]), int(returned[1])
                else:
                    raise ValueError(
                        "WASM Result<Int,Int> export does not match the certified sret "
                        f"or multi-value ABI: params={wasm_params}, results={wasm_results}"
                    )
                if tag not in (0, 1):
                    raise ValueError(f"WASM Result<Int,Int> contains invalid tag {tag}")
                result = {
                    "tag": "ResultOk" if tag == 0 else "ResultErr",
                    "values": [value],
                }
            else:
                try:
                    result = exports[function_name](store, *call_args)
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
