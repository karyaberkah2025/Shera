from __future__ import annotations

import ctypes
import json
import subprocess
import time
import unittest
from pathlib import Path

from src.dsa.solver import verify_program
from src.interp.interpreter import Interpreter
from src.parser.parser import parse


EXAMPLE = Path("examples/native_exe/verified_algorithm.sx")
OUTPUT = Path(".shera/native")


class F3BDifferentialZeroCostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.program = parse(EXAMPLE.read_text(encoding="utf-8"))
        cls.act = cls.program.acts[0]
        build = subprocess.run(
            ["shera", "build-native", str(EXAMPLE)],
            capture_output=True, text=True, check=False,
        )
        if build.returncode != 0:
            raise AssertionError(f"shera build-native failed ({build.returncode}): {build.stderr}")
        cls.reports = verify_program(cls.program, tier=2)
        cls.native_report = next(report for report in cls.reports if report.act == "checksum")
        cls.manifest = json.loads((OUTPUT / "manifest.json").read_text(encoding="utf-8"))
        cls.ledger = json.loads((OUTPUT / "ledger.json").read_text(encoding="utf-8"))
        cls.entry = next(item for item in cls.ledger["acts"] if item["act"] == "checksum")
        cls.library_path = OUTPUT / cls.entry["binary"]
        cls.library = ctypes.CDLL(str(cls.library_path))
        cls.function = cls.library.shera_checksum
        cls.function.argtypes = [ctypes.c_int32]
        cls.function.restype = ctypes.c_int32
        cls.interpreter = Interpreter(cls.program)

    def test_tier2_dsa_proves_exact_algorithm_contract(self):
        self.assertEqual(self.native_report.verdict, "PROVEN", self.native_report.explanation)
        self.assertEqual(self.native_report.tier, 2)

    def test_native_sidecar_confirms_proof_bound_zero_cost_guard_elision(self):
        self.assertEqual(self.ledger["status"], "BUILT")
        self.assertTrue(self.ledger["artifact_emitted"])
        self.assertEqual(self.entry["verdict"], "PROVEN")
        self.assertEqual(self.entry["tier"], 2)
        self.assertEqual(self.entry["semantic_proof"], "PROVEN")
        self.assertEqual(self.entry["guard_decision"], "removed")
        self.assertTrue(self.entry["guards_removed"])
        self.assertFalse(self.entry["guards_retained"])
        self.assertEqual(self.entry["lowering_semantics"], "f3-a2-dsa-parity-c-v3")
        self.assertEqual(len(self.entry["binary_sha256"]), 64)
        import hashlib
        self.assertEqual(
            hashlib.sha256(self.library_path.read_bytes()).hexdigest(),
            self.entry["binary_sha256"],
        )
        self.assertTrue((OUTPUT / self.entry["binary"].replace(".so", ".gen.c")).is_file())

    def test_generated_native_act_retains_ask_and_elides_proven_vow_guards(self):
        c_path = OUTPUT / self.entry["binary"].replace(".so", ".gen.c")
        source = c_path.read_text(encoding="utf-8")
        start = source.index("int32_t shera_checksum(")
        body = source[start:source.index("\n}", start) + 2]
        guard_lines = [
            line for line in body.splitlines()
            if "shera_native_panic();" in line
        ]
        self.assertEqual(len(guard_lines), 1, body)
        self.assertRegex(guard_lines[0], r"\(value\)\s*>=\s*\(0\)")
        self.assertRegex(guard_lines[0], r"\(value\)\s*<=\s*\(1000\)")
        self.assertNotIn("shera_result", guard_lines[0])

    def test_shera_run_and_native_binary_return_identical_values(self):
        for value in (0, 1, 7, 31, 127, 255, 500, 999, 1000):
            interpreted = subprocess.run(
                [
                    "shera", "run", str(EXAMPLE), "--act", "checksum",
                    "--args", json.dumps([value]), "--tier", "1",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(interpreted.returncode, 0, interpreted.stderr)
            interpreted_value = json.loads(interpreted.stdout)["result"]
            native_value = self.function(value)
            self.assertEqual(native_value, interpreted_value, f"input={value}")

    def test_full_bounded_domain_differential_and_execution_timing(self):
        samples = range(1001)
        start = time.perf_counter_ns()
        interpreted_values = [self.interpreter.call("checksum", [value]) for value in samples]
        interpreter_ns = time.perf_counter_ns() - start

        start = time.perf_counter_ns()
        native_values = [self.function(value) for value in range(1001)]
        native_ns = time.perf_counter_ns() - start

        self.assertEqual(native_values, interpreted_values)
        self.assertLess(native_ns, interpreter_ns, (
            f"native path was not faster in this run: native={native_ns}ns "
            f"interpreter={interpreter_ns}ns"
        ))
        result = {
            "act": "checksum",
            "input_domain": [0, 1000],
            "differential_cases": len(samples),
            "mismatches": 0,
            "runtime_guard_triggers": 0,
            "interpreter_elapsed_ns": interpreter_ns,
            "native_elapsed_ns": native_ns,
            "speedup": round(interpreter_ns / max(native_ns, 1), 2),
            "semantic_verdict": self.entry["verdict"],
            "tier": self.entry["tier"],
            "guard_decision": self.entry["guard_decision"],
        }
        OUTPUT.mkdir(parents=True, exist_ok=True)
        (OUTPUT / "differential.json").write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
