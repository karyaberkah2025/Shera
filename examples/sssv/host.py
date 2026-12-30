from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.checker.checker import check
from src.cli.main import COMPILER_VERSION
from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.ledger.trust import TrustArtifactError, load_policy, verify_trusted_execution
from src.modules.loader import load_linked_project
from src.parser.parser import parse
from src.runtime.capabilities import HostFunctionRegistry
from src.runtime.filesystem import FilesystemReadBroker, FilesystemWriteBroker


_ALLOWED_KEYS = {"gold", "inventory", "player_name"}
_INTEGER = re.compile(r"-?(?:0|[1-9][0-9]*)\Z")
_MAX_INPUT_BYTES = 4096
_MAX_INVENTORY_ITEMS = 128
_MAX_INT = (1 << 63) - 1


@dataclass(frozen=True)
class SSSVRunResult:
    exit_code: int
    accepted: bool
    status: str
    proof_record: dict[str, Any]
    trust: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "accepted": self.accepted,
            "status": self.status,
            "proof_record": self.proof_record,
            "trust": self.trust,
        }


class SSSVHost:
    """Narrow host bootstrap for the Shera SSSV example.

    Filesystem access is exposed only through the existing scoped FileReadCap
    and FileWriteCap brokers. The host parser accepts one canonical key=value
    format and never opens the input path itself.
    """

    def __init__(self, project_root: str | Path):
        self.root = Path(project_root).resolve(strict=True)
        self.entry = self.root / "examples/sssv/main.sx"
        self.policy_path = self.root / "examples/sssv/sssv.policy"

    @staticmethod
    def _parse_fields(raw: str) -> dict[str, str]:
        if not isinstance(raw, str):
            raise ValueError("save payload must be Text")
        if len(raw.encode("utf-8")) > _MAX_INPUT_BYTES:
            raise ValueError("save payload exceeds 4096-byte prototype limit")
        if "\x00" in raw or "\r" in raw:
            raise ValueError("save payload contains a forbidden control character")
        fields: dict[str, str] = {}
        for line in raw.splitlines():
            if not line or "=" not in line:
                raise ValueError("save payload must contain non-empty key=value lines")
            key, value = line.split("=", 1)
            if key not in _ALLOWED_KEYS:
                raise ValueError(f"unknown save field: {key}")
            if key in fields:
                raise ValueError(f"duplicate save field: {key}")
            fields[key] = value
        if set(fields) != _ALLOWED_KEYS:
            missing = sorted(_ALLOWED_KEYS - set(fields))
            raise ValueError("missing save field(s): " + ", ".join(missing))
        return fields

    @staticmethod
    def _parse_integer(value: str, field: str) -> int:
        if not _INTEGER.fullmatch(value):
            raise ValueError(f"{field} must be a canonical base-10 integer")
        parsed = int(value)
        if parsed < -_MAX_INT - 1 or parsed > _MAX_INT:
            raise ValueError(f"{field} exceeds the signed 64-bit prototype bound")
        return parsed

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _expected_hashes(self, program) -> dict[str, str]:
        # Fixture pins live in the imported state_schema realm, not in main's
        # Program object. Parse that authenticated source explicitly.
        schema_path = self.root / "examples/sssv/state_schema.sx"
        schema_program = parse(schema_path.read_text(encoding="utf-8"))
        seals = {
            seal.name: seal.value.value
            for seal in schema_program.seals
            if getattr(seal.value, "kind", None) == "text"
        }
        return {
            "examples/sssv/valid_save.txt": str(seals["VALID_SAVE_SHA256"]),
            "examples/sssv/invalid_save.txt": str(seals["INVALID_SAVE_SHA256"]),
        }

    @staticmethod
    def _concrete_proof(gold: int, inventory_count: int, player_name: str):
        player_name_bytes = len(player_name.encode("utf-8"))
        source = f'''realm examples.sssv.concrete_input
seal INPUT_GOLD ~ Int = {gold}
seal INPUT_INVENTORY_COUNT ~ Int = {inventory_count}
seal INPUT_PLAYER_NAME_BYTES ~ Int = {player_name_bytes}
act prove_input [] give Bool
    pact
        vow INPUT_GOLD >= 0
        vow INPUT_INVENTORY_COUNT <= 32
        vow INPUT_PLAYER_NAME_BYTES > 0
        vow INPUT_PLAYER_NAME_BYTES <= 64
{{
    give true
}}
'''
        reports = verify_program(parse(source), 2)
        if not reports:
            return {"status": "UNKNOWN", "reason": "Z3 produced no proof report"}
        report = reports[0]
        return {
            "status": report.verdict,
            "reason": report.explanation,
            "solver": report.solver,
            "counterexample": report.counter_example,
            "counterexamples": report.counter_examples,
            "obligation": report.obligation,
        }

    def run(self, input_path: str, *, strict: bool = True) -> SSSVRunResult:
        trust: dict[str, Any] = {"status": "UNVERIFIED"}
        if strict:
            trust = verify_trusted_execution(
                self.root / ".shera/build/artifact.json",
                self.root / ".shera/ledger.json",
                self.entry,
                self.policy_path,
                project_root=self.root,
            )

        linked = load_linked_project(self.entry, project_root=self.root)
        program = linked.program
        policy = load_policy(self.policy_path)
        checked = check(program, policy=policy)
        if checked.errors:
            raise ValueError("SSSV Shera type/capability check failed: " + "; ".join(checked.errors))

        reports = verify_program(program, 2)
        validator_report = next((item for item in reports if item.act == "validate_state"), None)
        if validator_report is None or validator_report.verdict != "PROVEN":
            raise ValueError(
                "SSSV validate_state pact is not PROVEN: "
                + (validator_report.explanation if validator_report else "report missing")
            )

        read_broker = FilesystemReadBroker(self.root)
        write_broker = FilesystemWriteBroker(self.root, max_bytes=1048576)
        read_cap = read_broker.mint()
        write_cap = write_broker.mint()
        proof_records: list[dict[str, Any]] = []
        last_raw: list[str] = []

        def parse_fields(raw: str) -> dict[str, str]:
            last_raw[:] = [raw]
            return self._parse_fields(raw)

        def parse_int(values, _vm):
            raw, key = values
            fields = parse_fields(raw)
            if key != "gold":
                raise ValueError("only the gold integer field is admitted")
            return self._parse_integer(fields[key], key)

        def parse_inventory(values, _vm):
            fields = parse_fields(values[0])
            encoded = fields["inventory"]
            if not encoded:
                return []
            tokens = encoded.split(",")
            if len(tokens) > _MAX_INVENTORY_ITEMS:
                raise ValueError("inventory exceeds 128-item parser safety limit")
            return [self._parse_integer(token, "inventory item") for token in tokens]

        def parse_text(values, _vm):
            fields = parse_fields(values[0])
            if values[1] != "player_name":
                raise ValueError("only the player_name Text field is admitted")
            return fields["player_name"]

        def proof_record(values, _vm):
            raw, gold, inventory, player_name, relative_path = values
            last_raw[:] = [raw]
            digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            expected = self._expected_hashes(program).get(Path(relative_path).as_posix())
            common = {
                "timestamp": self._timestamp(),
                "compiler_version": COMPILER_VERSION,
                "input_file": relative_path,
                "input_sha256": digest,
                "input_witness": {
                    "gold": gold,
                    "inventory_count": len(inventory),
                    "player_name_utf8_bytes": len(player_name.encode("utf-8")),
                },
            }
            if expected is None:
                record = {
                    **common,
                    "status": "UNKNOWN",
                    "reason": "input path is not included in the build-pinned SSSV fixture set",
                    "integrity": "UNPINNED",
                    "z3_counterexample": None,
                }
            elif digest != expected:
                record = {
                    **common,
                    "status": "BREACH",
                    "reason": "input SHA-256 differs from the digest pinned in the trusted state_schema.sx build",
                    "integrity": "MISMATCH",
                    "expected_sha256": expected,
                    "z3_counterexample": None,
                }
            else:
                proof = self._concrete_proof(gold, len(inventory), player_name)
                record = {
                    **common,
                    **proof,
                    "integrity": "MATCH",
                    "z3_counterexample": proof.get("counterexample"),
                }
            proof_records[:] = [record]
            return json.dumps(record, ensure_ascii=False, separators=(",", ":"))

        registry = HostFunctionRegistry()
        registry.register(
            "fs.read_text",
            lambda values, _vm: read_broker.read_text(values[0], values[1]),
            ("IO",),
        )
        registry.register(
            "fs.write_text",
            lambda values, _vm: write_broker.write_text(values[0], values[1], values[2]),
            ("IO",),
        )
        registry.register("sssv.parse_int", parse_int)
        registry.register("sssv.parse_inventory", parse_inventory)
        registry.register("sssv.parse_text", parse_text)
        registry.register("sssv.proof_record", proof_record)

        interpreter = Interpreter(program, host_functions=registry)
        try:
            accepted = interpreter.call("main", [read_cap, write_cap, input_path])
        except (RuntimeGuardError, UnicodeError, ValueError) as exc:
            raw = last_raw[0] if last_raw else None
            record = {
                "status": "BREACH",
                "reason": str(exc),
                "timestamp": self._timestamp(),
                "compiler_version": COMPILER_VERSION,
                "input_file": input_path,
                "input_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest() if raw is not None else None,
                "integrity": "UNAVAILABLE" if raw is None else "READ",
                "z3_counterexample": None,
            }
            quarantine_path = input_path + ".quarantined"
            try:
                write_broker.write_text(write_cap, quarantine_path, json.dumps(record, ensure_ascii=False))
            except PermissionError:
                # An unsafe input path cannot be reused as an output path. Keep
                # the diagnostic inside the fixed SSSV quarantine directory.
                write_broker.write_text(
                    write_cap,
                    "examples/sssv/rejected_input.quarantined",
                    json.dumps(record, ensure_ascii=False),
                )
            proof_records[:] = [record]
            accepted = False

        record = proof_records[-1] if proof_records else {
            "status": "UNKNOWN",
            "reason": "SSSV completed without a proof record",
        }
        status = record.get("status", "UNKNOWN")
        exit_code = 0 if accepted and status == "PROVEN" else 4 if status == "BREACH" else 5
        return SSSVRunResult(
            exit_code=exit_code,
            accepted=bool(accepted and status == "PROVEN"),
            status=status,
            proof_record=record,
            trust=trust,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the bounded Shera Secure State Validator example")
    parser.add_argument("input", help="project-relative input path, e.g. examples/sssv/valid_save.txt")
    parser.add_argument("--allow-untrusted", action="store_true", help="development-only: skip strict artifact/source verification")
    args = parser.parse_args(argv)
    try:
        result = SSSVHost(Path.cwd()).run(args.input, strict=not args.allow_untrusted)
    except (OSError, ValueError, TrustArtifactError, RuntimeGuardError) as exc:
        print(json.dumps({"status": "UNKNOWN", "reason": str(exc)}, ensure_ascii=False), flush=True)
        return 5
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
