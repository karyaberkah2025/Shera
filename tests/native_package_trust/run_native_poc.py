#!/usr/bin/env python3
"""Thin test orchestrator: compile C verifier, then assert its real exit codes."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "native/shera_pkg_verify.c"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def main():
    with tempfile.TemporaryDirectory(prefix="shera-native-pkg-") as temporary:
        binary = Path(temporary) / "shera-pkg-verify"
        compile_result = subprocess.run(
            ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(SOURCE),
             "-o", str(binary), "-ljson-c", "-lm"],
            text=True, capture_output=True, check=False,
        )
        if compile_result.returncode != 0:
            raise SystemExit("NATIVE COMPILE FAILED\n" + compile_result.stderr)
        key = Path(temporary) / "public_key.pem"
        key.write_text("POC-KEY-NOT-CRYPTOGRAPHICALLY-VERIFIED\n", encoding="ascii")

        cases = (
            ("valid.json", 0, "TRUST ACCEPTED"),
            ("low_mutation.json", 1, "mutation_score"),
            ("critical_unknown.json", 1, "UNKNOWN obligation"),
        )
        for fixture, expected, expected_text in cases:
            result = subprocess.run(
                [str(binary), str(FIXTURES / fixture), str(key)],
                text=True, capture_output=True, check=False,
            )
            output = result.stdout + result.stderr
            if result.returncode != expected or expected_text not in output:
                raise SystemExit(
                    f"FAIL {fixture}: expected exit={expected}, got={result.returncode}\n{output}"
                )
            print(f"PASS native binary {fixture}: exit={result.returncode}; {output.strip()}")
        print("NATIVE PACKAGE VERIFY POC: 3/3 executable cases passed")


if __name__ == "__main__":
    main()
