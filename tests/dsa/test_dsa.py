import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.parser.parser import parse
from src.dsa.solver import verify_program, verify_act

class DSATests(unittest.TestCase):
    def verify(self,name): return verify_program(parse((ROOT/'tests/golden'/name).read_text()),2)[0]
    def test_max_ok_proven(self): self.assertEqual(self.verify('max_ok.sx').verdict,'PROVEN')
    def test_max_bug_breach(self): self.assertEqual(self.verify('max_bug.sx').verdict,'BREACH')
    def test_int8_overflow_counterexample(self):
        r=self.verify('inc_overflow.sx')
        self.assertEqual(r.verdict,'BREACH')
        self.assertEqual(r.counter_example.get('x'),127)
        self.assertEqual(r.counter_example.get('result'),-128)
    def test_int8_safe_increment_proven(self): self.assertEqual(self.verify('inc_safe.sx').verdict,'PROVEN')
    def test_int8_unary_negation_uses_signed_bitvector_semantics(self):
        p=parse('''realm x
act negate_nonnegative [x ~ Int8] give Int8
    pact
        ask x >= 0
        vow result <= 0
{
    give -x
}''')
        self.assertEqual(verify_program(p,2)[0].verdict,'PROVEN')
    def test_safe_div_breach(self): self.assertEqual(self.verify('safe_div.sx').verdict,'BREACH')
    def test_division_without_nonzero_precondition_breaches(self): self.assertEqual(self.verify('div_zero_unchecked.sx').verdict,'BREACH')
    def test_safe_div_fixed_proven(self): self.assertEqual(self.verify('safe_div_fixed.sx').verdict,'PROVEN')
    def test_list_index_without_nonempty_length_precondition_breaches(self):
        report=self.verify('unknown_case.sx')
        self.assertEqual(report.verdict,'BREACH',report.explanation)
        self.assertEqual(report.counter_example.get('list_length'),0)
        self.assertIn('list index',report.obligation)

    def test_tier_three_accepts_proven_for_supported_fragment(self):
        p=parse((ROOT/'tests/golden/max_ok.sx').read_text())
        report=verify_program(p,3)[0]
        self.assertEqual(report.verdict,'PROVEN')
        self.assertEqual(report.timeout_ms,30000)

    def test_dsa_models_preceding_hold_statement(self):
        p=parse("""realm x
act f [x ~ Int] give Int
    pact
        vow result == x + 1
{
    hold y = x + 1
    give y
}""")
        self.assertEqual(verify_program(p,2)[0].verdict,'PROVEN')

    def test_dsa_requires_typechecker_before_proven(self):
        p=parse("""realm invalid.types
act bad [x ~ Bool] give Bool
    pact
        ask x == 1
        vow result == x
{
    give x
}""")
        report=verify_program(p,2)[0]
        self.assertEqual(report.verdict,"UNKNOWN")
        self.assertIn("type-check failed before DSA",report.explanation)
        direct=verify_act(p,p.acts[0],2)
        self.assertEqual(direct.verdict,"UNKNOWN")
        self.assertEqual(direct.solver,"checker-gate")

    def test_foreign_act_is_never_proven_from_its_declaration_body(self):
        p=parse("""realm external.boundary
act native_echo [x ~ Int] give Int
    pact
        vow result == x
    foreign "native.echo"
{
    give x
}""")
        report=verify_program(p,2)[0]
        self.assertEqual(report.verdict,"UNKNOWN")
        self.assertEqual(report.solver,"foreign-boundary")
        self.assertIn("external",report.explanation)

    def test_foreign_act_cannot_reuse_cached_proven_verdict(self):
        from src.cli.main import verify_with_cache
        p=parse("""realm external.cache
act native_echo [x ~ Int] give Int
    pact
        vow result == x
    foreign "native.echo"
{
    give x
}""")
        from src.cache.proof_cache import ProofCache
        class PoisonCache:
            @staticmethod
            def key(*args): return ProofCache.key(*args)
            def get(self,key): raise AssertionError("foreign acts must bypass cached verdicts")
            def put(self,key,value): self.saved=value
        cache=PoisonCache()
        reports,hits=verify_with_cache(p,2,cache)
        self.assertEqual(hits,0)
        self.assertEqual(reports[0]["verdict"],"UNKNOWN")
        self.assertEqual(cache.saved["solver"],"foreign-boundary")

    def test_invalid_program_cannot_reuse_cached_proven_verdict(self):
        from src.cli.main import verify_with_cache
        p=parse("""realm invalid.cache
act bad [x ~ Bool] give Bool
    pact
        ask x == 1
        vow result == x
{
    give x
}""")
        class PoisonCache:
            def get(self,key): return {"verdict":"PROVEN","act":"bad","realm":"invalid.cache","tier":2}
            def put(self,key,value): raise AssertionError("invalid program must not write proof cache")
        reports,hits=verify_with_cache(p,2,PoisonCache())
        self.assertEqual(hits,0)
        self.assertEqual(reports[0]["verdict"],"UNKNOWN")
        self.assertIn("type-check failed before DSA",reports[0]["explanation"])

    def test_parameter_seal_collision_cannot_be_proven(self):
        p=parse("""realm invalid.shadow
seal LIMIT ~ Int = 10
act bad [LIMIT ~ Int] give Int
    pact
        ask LIMIT == 10
        vow result == LIMIT
{
    give LIMIT
}""")
        report=verify_program(p,2)[0]
        self.assertEqual(report.verdict,"UNKNOWN")
        self.assertIn("cannot shadow a seal",report.explanation)

    def test_unsupported_proof_bounds_never_claim_proven(self):
        p=parse('''realm x\nact bounded [x ~ Int] give Int\n    proof bounds { alloc = 0 }\n    pact\n        vow result == x\n{\n    give x\n}''')
        self.assertEqual(verify_program(p,2)[0].verdict,'UNKNOWN')

if __name__=='__main__': unittest.main()
