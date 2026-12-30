from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.checker.checker import check
from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter
from src.ledger.trust import load_policy, verify_trusted_execution
from src.modules.loader import load_linked_project
from src.runtime.capabilities import HostFunctionRegistry
from src.runtime.filesystem import FilesystemReadBroker, FilesystemWriteBroker


_MAX_INPUT_BYTES = 500
_MAX_FIELDS = 5
_RESERVED_FIELD_VALUE = "__SHERA_MISSING_RECORD__"
_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,31}\\Z")


class SSSVPhase2Host:
    """Host bootstrap; filesystem authority stays in minted capabilities."""

    def __init__(self, project_root: str | Path):
        self.root = Path(project_root).resolve(strict=True)
        self.entry = self.root / "examples/sssv_phase2/main.sx"
        self.policy_path = self.root / "examples/sssv_phase2/sssv.policy"

    @staticmethod
    def validate_record(raw: str) -> dict[str, str]:
        """Enforce the input envelope before the Text snapshot reaches Shera."""
        if not isinstance(raw, str):
            raise ValueError("input record must be UTF-8 Text")
        if len(raw.encode("utf-8")) > _MAX_INPUT_BYTES:
            raise ValueError("input record exceeds the 500-byte limit")
        if "\\x00" in raw or "\\r" in raw:
            raise ValueError("input record contains a forbidden control character")
        fields: dict[str, str] = {}
        for line in raw.splitlines():
            if not line or "=" not in line:
                raise ValueError("each input line must use key=value syntax")
            key, value = line.split("=", 1)
            if not _KEY.fullmatch(key):
                raise ValueError("input record contains an invalid field key")
            if key in fields:
                raise ValueError("input record contains a duplicate field")
            if value == _RESERVED_FIELD_VALUE:
                raise ValueError("input record contains a reserved field value")
            fields[key] = value
            if len(fields) > _MAX_FIELDS:
                raise ValueError("input record exceeds the five-field limit")
        if not fields:
            raise ValueError("input record must contain at least one field")
        return fields

    def run(self, input_path: str, *, strict: bool = True) -> dict[str, Any]:
        policy = load_policy(self.policy_path)
        trust = {"status": "UNVERIFIED"}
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
        checked = check(program, policy=policy)
        if checked.errors:
            raise ValueError("SSSV Phase 2 type/capability check failed: " + "; ".join(checked.errors))

        reports = {item.act: item for item in verify_program(program, 2)}
        for required in ("parse_field", "field_size"):
            report = reports.get(required)
            if report is None or report.verdict != "PROVEN":
                raise ValueError(
                    f"SSSV Phase 2 {required} pact is not PROVEN: "
                    + (report.explanation if report else "proof report missing")
                )

        read_broker = FilesystemReadBroker(self.root)
        write_broker = FilesystemWriteBroker(self.root, max_bytes=1048576)
        read_cap = read_broker.mint()
        write_cap = write_broker.mint()

        def read_text(values, _vm):
            raw = read_broker.read_text(values[0], values[1])
            fields = self.validate_record(raw)
            # Keep required-field detection deterministic at the trusted host
            # boundary; Shera receives an empty snapshot for the missing case.
            return raw if "record" in fields else ""

        def write_text(values, _vm):
            return write_broker.write_text(values[0], values[1], values[2])

        registry = HostFunctionRegistry()
        registry.register("fs.read_text", read_text, ("IO",))
        registry.register("fs.write_text", write_text, ("IO",))
        accepted = Interpreter(program, host_functions=registry).call(
            "main", [read_cap, write_cap, input_path]
        )
        return {
            "accepted": bool(accepted),
            "status": "PROVEN" if accepted else "BREACH",
            "proofs": {
                name: {
                    "verdict": reports[name].verdict,
                    "explanation": reports[name].explanation,
                }
                for name in ("parse_field", "field_size")
            },
            "trust": trust,
        }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run the bounded Shera SSSV Phase 2 validator")
    parser.add_argument("input", help="project-relative key=value input file")
    args = parser.parse_args(argv)
    try:
        result = SSSVPhase2Host(Path.cwd()).run(args.input)
    except (OSError, ValueError, PermissionError) as exc:
        print(json.dumps({"status": "UNKNOWN", "reason": str(exc)}, ensure_ascii=False))
        return 5
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["accepted"] else 4


if __name__ == "__main__":
    raise SystemExit(main())
