import unittest
from dataclasses import replace
import ctypes
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from src.ast.nodes import ActDecl, Expr, Param, Program, Stmt, TypeRef
from src.interp.interpreter import Interpreter
from src.dsa.native_proof import verify_native_semantics
from src.dsa.range_proof import verify_int_range
from src.dsa.solver import DSA_SEMANTICS as CURRENT_DSA_SEMANTICS
from src.parser.parser import parse
from src.lower.lower import (
    LOWERING_SEMANTICS,
    NativeLoweringError,
    RangeProof,
    lower_native_act,
)


class F3A1NativeLoweringTests(unittest.TestCase):
    SOURCE_HASH = "test-source-sha256"
    DSA_SEMANTICS = CURRENT_DSA_SEMANTICS

    def test_proven_elision_always_retains_ask_trust_boundary(self):
        source = """realm tests.f3a1.ask_boundary
act guarded [value ~ Int8] give Int8
    pact
        ask value >= 0
        vow result >= 0
{
    give value
}
"""
        program = parse(source)
        act = next(item for item in program.acts if item.name == "guarded")
        report, proof = verify_native_semantics(
            program, act, self.SOURCE_HASH, tier=2
        )
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        generated = lower_native_act(
            act,
            source_files_hash=self.SOURCE_HASH,
            dsa_semantics=self.DSA_SEMANTICS,
            semantic_proof=proof,
            elide_guards=True,
            program=program,
        )
        start = generated.index("int8_t shera_guarded(")
        body = generated[start:generated.index("\\n}", start) + 2]
        guard_lines = [
            line for line in body.splitlines()
            if "shera_native_panic();" in line
        ]
        self.assertEqual(len(guard_lines), 1, body)
        self.assertRegex(guard_lines[0], r"\(value\)\s*>=\s*\(0\)")
        self.assertNotIn("shera_result", guard_lines[0])

    def test_a1_p1_int8_straight_line_lowers_to_native_c(self):
        act = ActDecl(
            name="increment",
            params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            body=[
                Stmt(
                    "hold",
                    name="next",
                    type=TypeRef("Int8"),
                    expr=Expr("binary", "+", [Expr("ident", "x"), Expr("number", 1)]),
                ),
                Stmt("give", expr=Expr("ident", "next")),
            ],
        )

        generated = lower_native_act(
            act,
            source_files_hash=self.SOURCE_HASH,
            dsa_semantics=self.DSA_SEMANTICS,
        )

        self.assertIn("shera_i8_add", generated)
        self.assertIn("int8_t shera_increment(int8_t x)", generated)
        self.assertIn("return shera_result;", generated)
        self.assertIn(LOWERING_SEMANTICS, generated)

    def test_a1_n1_mathematical_int_without_range_proof_is_rejected(self):
        act = ActDecl(
            name="identity",
            params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"),
            body=[Stmt("give", expr=Expr("ident", "x"))],
        )

        with self.assertRaisesRegex(NativeLoweringError, "requires a DSA PROVEN range proof"):
            lower_native_act(
                act,
                source_files_hash=self.SOURCE_HASH,
                dsa_semantics=self.DSA_SEMANTICS,
            )

    def test_a1_x1_caller_constructed_range_proof_cannot_authorize_int(self):
        act = ActDecl(
            name="identity",
            params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"),
            body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        stale = RangeProof(
            verdict="PROVEN",
            source_files_hash=self.SOURCE_HASH,
            dsa_semantics=self.DSA_SEMANTICS,
            lowering_semantics="f3-a1-scalar-c-predecessor",
            all_values_and_intermediates_in_range=True,
        )

        with self.assertRaisesRegex(NativeLoweringError, "not issued by the DSA range verifier"):
            lower_native_act(
                act,
                source_files_hash=self.SOURCE_HASH,
                dsa_semantics=self.DSA_SEMANTICS,
                range_proof=stale,
            )


    def test_a1_p1_dsa_issues_range_proof_only_after_proving_all_int_values(self):
        act = ActDecl(
            name="bounded_increment",
            params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"),
            asks=[Expr("binary", "&&", [
                Expr("binary", ">=", [Expr("ident", "x"), Expr("number", 0)]),
                Expr("binary", "<=", [Expr("ident", "x"), Expr("number", 100)]),
            ])],
            body=[Stmt("give", expr=Expr("binary", "+", [Expr("ident", "x"), Expr("number", 1)]))],
        )
        program = Program("RangeTest", [], acts=[act])
        report, proof = verify_int_range(program, act, self.SOURCE_HASH)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        self.assertIsNotNone(proof)
        self.assertEqual(proof.dsa_semantics, self.DSA_SEMANTICS)
        self.assertTrue(proof.all_values_and_intermediates_in_range)

    def test_a1_n1_unbounded_int_range_is_not_proven(self):
        act = ActDecl(
            name="identity", params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"), body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        program = Program("RangeTest", [], acts=[act])
        report, proof = verify_int_range(program, act, self.SOURCE_HASH)
        self.assertEqual(report.verdict, "BREACH")
        self.assertIsNone(proof)


    def test_a1_p2_native_abi_range_proof_is_separate_from_mathematical_int(self):
        act = ActDecl(
            name="identity", params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"), body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        program = Program("RangeTest", [], acts=[act])

        source_report, source_proof = verify_int_range(program, act, self.SOURCE_HASH)
        self.assertEqual(source_report.verdict, "BREACH")
        self.assertIsNone(source_proof)

        native_report, native_proof = verify_int_range(
            program, act, self.SOURCE_HASH, native_abi_inputs=True
        )
        self.assertEqual(native_report.verdict, "PROVEN", native_report.explanation)
        self.assertIsNotNone(native_proof)
        self.assertEqual(native_proof.input_domain, "native-int64-abi")


    def _compile_native(self, act, directory):
        generated = lower_native_act(
            act, source_files_hash=self.SOURCE_HASH, dsa_semantics=self.DSA_SEMANTICS
        )
        c_file = Path(directory) / "native.c"
        so_file = Path(directory) / "native.so"
        c_file.write_text(generated, encoding="utf-8")
        compiler = shutil.which("cc")
        if not compiler:
            self.skipTest("C compiler is unavailable")
        built = subprocess.run(
            [compiler, "-std=c11", "-O2", "-fPIC", "-shared", str(c_file), "-o", str(so_file)],
            capture_output=True, text=True,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        return ctypes.CDLL(str(so_file))

    @staticmethod
    def _int8_increment_act():
        return ActDecl(
            name="increment", params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            body=[
                Stmt("hold", name="next", type=TypeRef("Int8"),
                     expr=Expr("binary", "+", [Expr("ident", "x"), Expr("number", 1)])),
                Stmt("give", expr=Expr("ident", "next")),
            ],
        )

    def test_a1_p1_native_c_compiles_and_executes_scalar_subset(self):
        act = self._int8_increment_act()
        with tempfile.TemporaryDirectory() as directory:
            library = self._compile_native(act, directory)
            function = library.shera_increment
            function.argtypes = [ctypes.c_int8]
            function.restype = ctypes.c_int8
            self.assertEqual(function(10), 11)

    def test_a1_p2_flow_expression_lowers_and_matches_interpreter(self):
        condition = Expr("binary", ">=", [Expr("ident", "x"), Expr("number", 0)])
        yes = Expr("binary", "+", [Expr("ident", "x"), Expr("number", 1)])
        no = Expr("binary", "-", [Expr("ident", "x"), Expr("number", 1)])
        act = ActDecl(
            name="choose_step", params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            body=[Stmt("give", expr=Expr("ite", None, [condition, yes, no]))],
        )
        program = Program("NativeFlow", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            library = self._compile_native(act, directory)
            function = library.shera_choose_step
            function.argtypes = [ctypes.c_int8]
            function.restype = ctypes.c_int8
            interpreter = Interpreter(program)
            for value in (-100, -1, 0, 1, 100):
                self.assertEqual(function(value), interpreter.call("choose_step", [value]))

    def test_a1_n3_unsupported_statement_is_rejected(self):
        act = ActDecl(
            name="unsupported", params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            body=[Stmt("loop"), Stmt("give", expr=Expr("ident", "x"))],
        )
        with self.assertRaisesRegex(NativeLoweringError, "unsupported native statement"):
            lower_native_act(act, source_files_hash=self.SOURCE_HASH, dsa_semantics=self.DSA_SEMANTICS)

    def test_a1_x2_int8_wrap_boundaries_match_interpreter(self):
        act = self._int8_increment_act()
        program = Program("NativeWrap", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            library = self._compile_native(act, directory)
            function = library.shera_increment
            function.argtypes = [ctypes.c_int8]
            function.restype = ctypes.c_int8
            interpreter = Interpreter(program)
            for value in (-128, -127, -1, 0, 1, 126, 127):
                self.assertEqual(function(value), interpreter.call("increment", [value]))

    def test_a1_x3_int8_min_div_minus_one_matches_wrapping_semantics(self):
        act = ActDecl(
            name="divide", params=[Param("x", TypeRef("Int8")), Param("y", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            body=[Stmt("give", expr=Expr("binary", "/", [Expr("ident", "x"), Expr("ident", "y")]))],
        )
        program = Program("NativeDiv", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            library = self._compile_native(act, directory)
            function = library.shera_divide
            function.argtypes = [ctypes.c_int8, ctypes.c_int8]
            function.restype = ctypes.c_int8
            expected = Interpreter(program).call("divide", [-128, -1])
            self.assertEqual(function(-128, -1), expected)
            self.assertEqual(expected, -128)

    def test_a1_d1_native_and_interpreter_agree_across_int8_domain_samples(self):
        act = self._int8_increment_act()
        program = Program("NativeDiff", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            library = self._compile_native(act, directory)
            function = library.shera_increment
            function.argtypes = [ctypes.c_int8]
            function.restype = ctypes.c_int8
            interpreter = Interpreter(program)
            for value in range(-128, 128):
                self.assertEqual(function(value), interpreter.call("increment", [value]),
                                 f"differential mismatch at Int8({value})")

    @unittest.skipUnless(shutil.which("cc"), "C compiler is unavailable")
    def test_a1_n2_semantic_breach_emits_no_native_binary(self):
        from argparse import Namespace
        from src.cli.main import cmd_build_native
        import os
        act = ActDecl(
            name="always_breaches", params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"), vows=[Expr("bool", False)],
            body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        program = Program("NativeBreach", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.sx").write_text("realm NativeBreach\n", encoding="utf-8")
            output = root / "native-out"
            previous = os.getcwd()
            os.chdir(root)
            try:
                with patch("src.cli.main.load_project", return_value=[(Path("main.sx"), program)]):
                    result = cmd_build_native(Namespace(cc="cc", output=str(output), strict=False))
            finally:
                os.chdir(previous)
            self.assertEqual(result, 4)
            self.assertFalse(list(output.glob("*.so")))
            ledger = json.loads((output / "ledger.json").read_text(encoding="utf-8"))
            self.assertFalse(ledger["artifact_emitted"])
            self.assertEqual(ledger["status"], "BREACH")


    def test_a1_x1_real_dsa_proof_is_bound_to_exact_act_identity(self):
        act = ActDecl(
            name="bounded", params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"),
            asks=[Expr("binary", "&&", [
                Expr("binary", ">=", [Expr("ident", "x"), Expr("number", 0)]),
                Expr("binary", "<=", [Expr("ident", "x"), Expr("number", 10)]),
            ])],
            body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        program = Program("RangeIdentity", [], acts=[act])
        report, proof = verify_int_range(program, act, self.SOURCE_HASH)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        other = ActDecl(
            name="different_act", params=act.params, return_type=act.return_type,
            asks=act.asks, body=act.body,
        )
        with self.assertRaisesRegex(NativeLoweringError, "obligation identity"):
            lower_native_act(
                other, source_files_hash=self.SOURCE_HASH,
                dsa_semantics=self.DSA_SEMANTICS, range_proof=proof,
            )

    def test_a1_x1_real_dsa_proof_rejects_stale_source_and_semantics(self):
        act = ActDecl(
            name="bounded", params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"),
            asks=[Expr("binary", "&&", [
                Expr("binary", ">=", [Expr("ident", "x"), Expr("number", 0)]),
                Expr("binary", "<=", [Expr("ident", "x"), Expr("number", 10)]),
            ])],
            body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        program = Program("RangeStale", [], acts=[act])
        report, proof = verify_int_range(program, act, self.SOURCE_HASH)
        self.assertEqual(report.verdict, "PROVEN", report.explanation)
        for stale, kwargs, message in [
            (replace(proof, source_files_hash="stale"), {"source_files_hash": self.SOURCE_HASH}, "source_files_hash mismatch"),
            (replace(proof, dsa_semantics="stale-dsa"), {"source_files_hash": self.SOURCE_HASH}, "dsa_semantics mismatch"),
            (replace(proof, lowering_semantics="stale-lowering"), {"source_files_hash": self.SOURCE_HASH}, "lowering_semantics mismatch"),
        ]:
            with self.subTest(message=message):
                with self.assertRaisesRegex(NativeLoweringError, message):
                    lower_native_act(
                        act, source_files_hash=kwargs["source_files_hash"],
                        dsa_semantics=self.DSA_SEMANTICS, range_proof=stale,
                    )

    def test_a1_x2_wrap_boundaries_all_supported_integer_widths(self):
        widths = [
            (8, ctypes.c_int8, -(1 << 7), (1 << 7) - 1),
            (16, ctypes.c_int16, -(1 << 15), (1 << 15) - 1),
            (32, ctypes.c_int32, -(1 << 31), (1 << 31) - 1),
            (64, ctypes.c_int64, -(1 << 63), (1 << 63) - 1),
        ]
        for width, ctype, minimum, maximum in widths:
            with self.subTest(width=width), tempfile.TemporaryDirectory() as directory:
                typ = TypeRef(f"Int{width}")
                act = ActDecl(
                    name=f"wrap{width}", params=[Param("x", typ)], return_type=typ,
                    body=[Stmt("give", expr=Expr("binary", "+", [Expr("ident", "x"), Expr("number", 1)]))],
                )
                program = Program(f"NativeWrap{width}", [], acts=[act])
                library = self._compile_native(act, directory)
                function = getattr(library, f"shera_wrap{width}")
                function.argtypes = [ctype]
                function.restype = ctype
                self.assertEqual(function(maximum), minimum)
                self.assertEqual(function(minimum), Interpreter(program).call(f"wrap{width}", [minimum]))

    def test_a1_x3_division_and_remainder_by_zero_abort_in_native_code(self):
        compiler = shutil.which("cc")
        if not compiler:
            self.skipTest("C compiler is unavailable")
        for operator, name in [("/", "divide_zero"), ("%", "modulo_zero")]:
            with self.subTest(operator=operator), tempfile.TemporaryDirectory() as directory:
                act = ActDecl(
                    name=name, params=[Param("x", TypeRef("Int8")), Param("y", TypeRef("Int8"))],
                    return_type=TypeRef("Int8"),
                    body=[Stmt("give", expr=Expr("binary", operator, [Expr("ident", "x"), Expr("ident", "y")]))],
                )
                generated = lower_native_act(
                    act, source_files_hash=self.SOURCE_HASH, dsa_semantics=self.DSA_SEMANTICS
                )
                c_file = Path(directory) / "panic.c"
                executable = Path(directory) / "panic"
                c_file.write_text(generated + f"\nint main(void) {{ return shera_{name}(7, 0); }}\n", encoding="utf-8")
                built = subprocess.run([compiler, "-std=c11", str(c_file), "-o", str(executable)], capture_output=True, text=True)
                self.assertEqual(built.returncode, 0, built.stderr)
                result = subprocess.run([str(executable)], capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, f"{operator} by zero did not trap")

    @unittest.skipUnless(shutil.which("cc"), "C compiler is unavailable")
    def test_a1_p1_build_native_emits_binary_and_bound_sidecar(self):
        from src.cli.main import main
        import os
        x = Expr("ident", "x")
        plus_one = Expr("binary", "+", [Expr("ident", "x"), Expr("number", 1)])
        act = ActDecl(
            name="bounded_increment", params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"),
            asks=[Expr("binary", "&&", [
                Expr("binary", ">=", [x, Expr("number", 0)]),
                Expr("binary", "<=", [Expr("ident", "x"), Expr("number", 100)]),
            ])],
            vows=[Expr("binary", "==", [Expr("result"), plus_one])],
            body=[Stmt("give", expr=plus_one)],
        )
        program = Program("NativeSidecar", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.sx").write_text("realm NativeSidecar\n", encoding="utf-8")
            previous = os.getcwd()
            os.chdir(root)
            try:
                with patch("src.cli.main.load_project", return_value=[(Path("main.sx"), program)]):
                    result = main(["build-native", "--output", "native-out"])
            finally:
                os.chdir(previous)
            self.assertEqual(result, 0)
            output = root / "native-out"
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            ledger = json.loads((output / "ledger.json").read_text(encoding="utf-8"))
            entry = manifest["acts"][0]
            self.assertEqual(entry["verdict"], "PROVEN")
            self.assertEqual(entry["range_verdict"], "PROVEN")
            self.assertEqual(entry["lowering_semantics"], LOWERING_SEMANTICS)
            self.assertFalse(entry["guards_retained"])
            self.assertTrue(entry["guards_removed"])
            self.assertEqual(entry["guard_decision"], "removed")
            self.assertEqual(len(entry["binary_sha256"]), 64)
            self.assertTrue((output / entry["binary"]).is_file())
            self.assertTrue(ledger["artifact_emitted"])
            library = ctypes.CDLL(str(output / entry["binary"]))
            function = library.shera_bounded_increment
            function.argtypes = [ctypes.c_int64]
            function.restype = ctypes.c_int64
            interpreter = Interpreter(program)
            for value in range(101):
                self.assertEqual(function(value), interpreter.call("bounded_increment", [value]))

    @unittest.skipUnless(shutil.which("cc"), "C compiler is unavailable")
    def test_a1_n3_unused_list_parameter_is_rejected_and_reason_is_ledgered(self):
        from argparse import Namespace
        from src.cli.main import cmd_build_native
        import os
        act = ActDecl(
            name="unsupported_list", params=[Param("xs", TypeRef("List", [TypeRef("Int")]))],
            return_type=TypeRef("Int"), body=[Stmt("give", expr=Expr("number", 1))],
        )
        program = Program("NativeUnsupported", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.sx").write_text("realm NativeUnsupported\n", encoding="utf-8")
            previous = os.getcwd()
            os.chdir(root)
            try:
                with patch("src.cli.main.load_project", return_value=[(Path("main.sx"), program)]):
                    result = cmd_build_native(Namespace(cc="cc", output="native-out", strict=False))
            finally:
                os.chdir(previous)
            self.assertEqual(result, 3)
            ledger = json.loads((root / "native-out" / "ledger.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger["status"], "REJECTED")
            self.assertIn("List<Int> parameter is not used by a DSA-proven len/index operation", ledger["rejection"]["reason"])
            self.assertFalse(list((root / "native-out").glob("*.so")))

    def test_a1_x1_range_proof_checks_contract_ask_intermediates_too(self):
        act = ActDecl(
            name="unsafe_ask", params=[Param("x", TypeRef("Int"))],
            return_type=TypeRef("Int"),
            asks=[Expr("binary", ">", [
                Expr("binary", "+", [Expr("ident", "x"), Expr("number", 1)]),
                Expr("number", 0),
            ])],
            body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        report, proof = verify_int_range(Program("UnsafeAsk", [], acts=[act]), act, self.SOURCE_HASH)
        self.assertEqual(report.verdict, "BREACH")
        self.assertIsNone(proof)
        self.assertIn("contract/body intermediate", report.explanation)

        native_report, native_proof = verify_int_range(
            Program("UnsafeAsk", [], acts=[act]), act, self.SOURCE_HASH,
            native_abi_inputs=True,
        )
        self.assertEqual(native_report.verdict, "BREACH")
        self.assertIsNone(native_proof)


    def test_a1_p1_bool_native_compiles_and_matches_interpreter(self):
        act = ActDecl(
            name="identity_bool", params=[Param("flag", TypeRef("Bool"))],
            return_type=TypeRef("Bool"), body=[Stmt("give", expr=Expr("ident", "flag"))],
        )
        program = Program("NativeBool", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            library = self._compile_native(act, directory)
            function = library.shera_identity_bool
            function.argtypes = [ctypes.c_bool]
            function.restype = ctypes.c_bool
            interpreter = Interpreter(program)
            for value in (False, True):
                self.assertEqual(function(value), interpreter.call("identity_bool", [value]))

    @unittest.skipUnless(shutil.which("cc"), "C compiler is unavailable")
    def test_a1_unknown_non_strict_build_retains_ask_guard_and_ledger(self):
        from src.cli.main import main
        import os
        act = ActDecl(
            name="guarded_identity", params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"),
            asks=[Expr("binary", ">=", [Expr("ident", "x"), Expr("number", 0)])],
            body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        program = Program("NativeUnknown", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.sx").write_text("realm NativeUnknown\n", encoding="utf-8")
            previous = os.getcwd()
            os.chdir(root)
            try:
                with patch("src.cli.main.load_project", return_value=[(Path("main.sx"), program)]):
                    result = main(["build-native", "--output", "native-out"])
            finally:
                os.chdir(previous)
            self.assertEqual(result, 0)
            ledger = json.loads((root / "native-out" / "ledger.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger["acts"][0]["verdict"], "UNKNOWN")
            self.assertTrue(ledger["acts"][0]["guards_retained"])
            self.assertTrue((root / "native-out" / ledger["acts"][0]["binary"]).is_file())

    @unittest.skipUnless(shutil.which("cc"), "C compiler is unavailable")
    def test_a1_unknown_strict_build_rejects_and_emits_no_binary(self):
        from src.cli.main import main
        import os
        act = ActDecl(
            name="unknown_identity", params=[Param("x", TypeRef("Int8"))],
            return_type=TypeRef("Int8"), body=[Stmt("give", expr=Expr("ident", "x"))],
        )
        program = Program("NativeStrictUnknown", [], acts=[act])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.sx").write_text("realm NativeStrictUnknown\n", encoding="utf-8")
            previous = os.getcwd()
            os.chdir(root)
            try:
                with patch("src.cli.main.load_project", return_value=[(Path("main.sx"), program)]):
                    result = main(["build-native", "--strict", "--output", "native-out"])
            finally:
                os.chdir(previous)
            self.assertEqual(result, 5)
            ledger = json.loads((root / "native-out" / "ledger.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger["status"], "UNKNOWN")
            self.assertFalse(ledger["artifact_emitted"])
            self.assertFalse(list((root / "native-out").glob("*.so")))

if __name__ == "__main__":
    unittest.main()
