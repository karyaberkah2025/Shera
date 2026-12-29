import unittest
import ctypes
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from src.ast.nodes import ActDecl, Expr, Param, Program, Stmt, TypeRef
from src.interp.interpreter import Interpreter
from src.dsa.range_proof import verify_int_range
from src.dsa.solver import DSA_SEMANTICS
from src.lower.lower import (
    LOWERING_SEMANTICS,
    NativeLoweringError,
    RangeProof,
    lower_native_act,
)


class F3A1NativeLoweringTests(unittest.TestCase):
    SOURCE_HASH = "test-source-sha256"
    DSA_SEMANTICS = "f2-list-option-result-map-1"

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
        self.assertEqual(proof.dsa_semantics, DSA_SEMANTICS)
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

if __name__ == "__main__":
    unittest.main()
