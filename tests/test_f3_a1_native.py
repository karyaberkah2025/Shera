import unittest

from src.ast.nodes import ActDecl, Expr, Param, Program, Stmt, TypeRef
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

if __name__ == "__main__":
    unittest.main()
