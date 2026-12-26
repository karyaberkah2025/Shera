import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.parser.parser import parse
from src.cache.essence import essence_hash
from src.mutate.mutate import mutation_report

class CacheMutationTests(unittest.TestCase):
    def parse_golden(self,n): return parse((ROOT/'tests/golden'/n).read_text())
    def test_alpha_renaming_preserves_essence(self):
        a=self.parse_golden('max_ok.sx').acts[0]
        b=self.parse_golden('max_renamed.sx').acts[0]
        self.assertEqual(essence_hash(a),essence_hash(b))
    def test_commutative_operands_normalized(self):
        a=parse('realm x\nact f [a ~ Int,b ~ Int] give Int { give a + b }').acts[0]
        b=parse('realm x\nact f [x ~ Int,y ~ Int] give Int { give y + x }').acts[0]
        self.assertEqual(essence_hash(a),essence_hash(b))
    def test_seal_change_invalidates_essence(self):
        p1=self.parse_golden('diskon_weak.sx'); p2=self.parse_golden('diskon_weak.sx')
        p2.seals[0].value.value += 1
        self.assertNotEqual(essence_hash(p1.acts[0],{s.name:s for s in p1.seals}),essence_hash(p2.acts[0],{s.name:s for s in p2.seals}))
    def test_clamp_strengthening_increases_mutation_score(self):
        weak=self.parse_golden('clamp_weak.sx'); strong=self.parse_golden('clamp_strong.sx')
        rw=mutation_report(weak,weak.acts[0]); rs=mutation_report(strong,strong.acts[0])
        self.assertGreater(rs['score'],rw['score'])
    def test_diskon_expected_mutation_scores(self):
        weak=self.parse_golden('diskon_weak.sx'); strong=self.parse_golden('diskon_strong.sx')
        rw=mutation_report(weak,weak.acts[0]); rs=mutation_report(strong,strong.acts[0])
        self.assertEqual((rw['killed'],rw['survived_spec_gap']),(2,5))
        self.assertEqual((rs['killed'],rs['survived_spec_gap']),(5,2))
        self.assertAlmostEqual(rw['score'],2/7)
        self.assertAlmostEqual(rs['score'],5/7)

    def test_empty_mutation_surface_is_not_a_perfect_score(self):
        from src.ast.nodes import ActDecl, Program, TypeRef
        from src.mutate.mutate import mutation_report
        empty=ActDecl("noop",[],TypeRef("Int"),body=[])
        self.assertIsNone(mutation_report(Program("test",[]),empty,2)["score"])

    def test_cache_rebinds_act_identity_on_essence_hit(self):
        import tempfile
        from src.cli.main import verify_with_cache
        from src.cache.proof_cache import ProofCache
        first=parse('realm first\nact alpha [x ~ Int] give Int pact vow result == x + 1 { give x + 1 }')
        second=parse('realm second\nact beta [y ~ Int] give Int pact vow result == y + 1 { give y + 1 }')
        with tempfile.TemporaryDirectory() as directory:
            cache=ProofCache(Path(directory)/"cache.json")
            verify_with_cache(first,2,cache)
            reports,hits=verify_with_cache(second,2,cache)
        self.assertEqual(hits,1)
        self.assertEqual(reports[0]["act"],"beta")
        self.assertEqual(reports[0]["realm"],"second")

if __name__=='__main__': unittest.main()
