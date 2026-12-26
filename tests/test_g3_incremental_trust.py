import json, sys, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from src.parser.parser import parse
from src.cache.essence import act_context_hash
from src.cli.main import verify_with_cache
from src.cache.proof_cache import ProofCache
from src.ledger.ledger import Ledger


BASE="""realm research.alpha
seal LIMIT ~ Int = 10
act identity [x ~ Int] give Int
    pact
        vow result == x
{
    give x
}
"""


class G3ProgramContextTests(unittest.TestCase):
    def test_source_locations_do_not_change_context_fingerprint(self):
        first=parse(BASE)
        shifted=parse("\n\n"+BASE)
        self.assertEqual(act_context_hash(first,first.acts[0]),act_context_hash(shifted,shifted.acts[0]))

    def test_realm_changes_context_fingerprint(self):
        first=parse(BASE)
        second=parse(BASE.replace("research.alpha","research.beta"))
        self.assertNotEqual(act_context_hash(first,first.acts[0]),act_context_hash(second,second.acts[0]))

    def test_seal_value_changes_context_fingerprint(self):
        first=parse(BASE)
        second=parse(BASE.replace("= 10","= 11"))
        self.assertNotEqual(act_context_hash(first,first.acts[0]),act_context_hash(second,second.acts[0]))

    def test_import_changes_context_fingerprint(self):
        first=parse(BASE)
        second=parse(BASE.replace("realm research.alpha","realm research.alpha\nbring std.math"))
        self.assertNotEqual(act_context_hash(first,first.acts[0]),act_context_hash(second,second.acts[0]))

    def test_alpha_renaming_preserves_context_fingerprint(self):
        renamed=BASE.replace("identity","renamed").replace("[x ~ Int]","[y ~ Int]").replace("result == x","result == y").replace("give x","give y")
        self.assertEqual(act_context_hash(parse(BASE),parse(BASE).acts[0]),act_context_hash(parse(renamed),parse(renamed).acts[0]))

    def test_alpha_renaming_reuses_cache_within_same_realm(self):
        import tempfile
        renamed=BASE.replace("identity","renamed").replace("[x ~ Int]","[y ~ Int]").replace("result == x","result == y").replace("give x","give y")
        with tempfile.TemporaryDirectory() as tmp:
            cache=ProofCache(Path(tmp))
            verify_with_cache(parse(BASE),2,cache)
            reports,hits=verify_with_cache(parse(renamed),2,cache)
        self.assertEqual(hits,1)
        self.assertEqual(reports[0]["act"],"renamed")

    def test_unrelated_act_edit_does_not_invalidate_this_act(self):
        extended=BASE+"""
act unrelated [n ~ Int] give Int
    pact
        vow result == n
{
    give n
}
"""
        first=parse(BASE)
        second=parse(extended)
        self.assertEqual(act_context_hash(first,first.acts[0]),act_context_hash(second,second.acts[0]))

    def test_proof_cache_key_is_scoped_to_program_context(self):
        class HitCache:
            def __init__(self): self.keys=[]
            def key(self,*args): return ProofCache.key(*args)
            def get(self,key):
                self.keys.append(key)
                return {"verdict":"PROVEN","act":"identity","realm":"cached","tier":2}
            def put(self,key,value): pass
        cache=HitCache()
        first=parse(BASE)
        second=parse(BASE.replace("research.alpha","research.beta"))
        verify_with_cache(first,2,cache)
        verify_with_cache(second,2,cache)
        self.assertEqual(len(cache.keys),2)
        self.assertNotEqual(cache.keys[0],cache.keys[1])


class G3LedgerIntegrityTests(unittest.TestCase):
    def test_written_ledger_passes_integrity_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/"ledger.json")
            payload=ledger.write([{"kind":"unknown","realm":"app","act":"f"}])
            self.assertEqual(payload["schema_version"],2)
            self.assertEqual(payload["spec_version"],"0.1.1")
            self.assertEqual(ledger.audit("development")["verdict"],"PASS")

    def test_modified_entry_fails_integrity_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"ledger.json"
            ledger=Ledger(path)
            ledger.write([{"kind":"unknown","realm":"app","act":"f"}])
            payload=json.loads(path.read_text())
            payload["entries"][0]["act"]="forged"
            path.write_text(json.dumps(payload))
            report=ledger.audit("development")
            self.assertEqual(report["verdict"],"FAIL")
            self.assertIn("ledger integrity checksum mismatch",report["failures"])

    def test_legacy_ledger_without_integrity_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"ledger.json"
            path.write_text(json.dumps({"project":"shera","spec_version":"0.1.0","entries":[]}))
            report=Ledger(path).audit("development")
            self.assertEqual(report["verdict"],"FAIL")
            self.assertTrue(any("integrity metadata" in item or "schema" in item for item in report["failures"]))

    def test_malformed_ledger_root_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"ledger.json"
            path.write_text("[]")
            self.assertEqual(Ledger(path).audit("development")["verdict"],"FAIL")


if __name__=="__main__":
    unittest.main()
