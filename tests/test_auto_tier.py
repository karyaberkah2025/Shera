import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.cache.proof_cache import ProofCache
from src.cli.main import main, verify_with_auto_tier, verify_with_cache
from src.dsa.solver import VerificationReport
from src.parser.parser import parse


SOURCE = """realm auto.test
act identity [x ~ Int] give Int
    pact
        vow result == x
        vow result >= x
{
    give x
}
"""


class MemoryCache:
    def __init__(self):
        self.data={}
        self.key_options=[]
        self.returned_keys=[]
    def key(self,essence,tier,solver,spec,options=None):
        options=dict(options or {})
        self.key_options.append(options)
        key=ProofCache.key(essence,tier,solver,spec,options)
        self.returned_keys.append(key)
        return key
    def get(self,key): return self.data.get(key)
    def put(self,key,value): self.data[key]=value


def fake_report(act,realm,tier,verdict,solver="4.13.3.0",explanation=None):
    return VerificationReport(
        verdict,act.name,realm,tier,
        counter_example={"x":7,"result":8} if verdict=="BREACH" else None,
        explanation=explanation or verdict.lower(),essence="fixture",
        solver=solver,elapsed_ms=2,timeout_ms=5000 if tier==2 else 30000,
    )


class AutomaticTierTests(unittest.TestCase):
    def setUp(self): self.program=parse(SOURCE)

    def test_tier2_breach_is_not_retried_at_tier3(self):
        calls=[]
        def verify(program,act,tier,essence=None,_validated=False):
            calls.append(tier)
            return fake_report(act,program.realm,tier,"BREACH")
        with patch("src.dsa.solver.verify_act",side_effect=verify):
            reports,_=verify_with_auto_tier(self.program,MemoryCache())
        self.assertEqual(calls,[2,2])
        self.assertEqual(reports[0]["verdict"],"BREACH")
        self.assertEqual([x["tier_used"] for x in reports[0]["obligations"]],[2,2])
        self.assertTrue(all(x["tiers_attempted"]==[2] for x in reports[0]["obligations"]))

    def test_unknown_escalates_to_tier3_and_all_proven_gets_verified_label(self):
        calls=[]
        def verify(program,act,tier,essence=None,_validated=False):
            calls.append(tier)
            return fake_report(act,program.realm,tier,"UNKNOWN" if tier==2 else "PROVEN")
        with patch("src.dsa.solver.verify_act",side_effect=verify):
            reports,_=verify_with_auto_tier(self.program,MemoryCache())
        self.assertEqual(calls,[2,3,2,3])
        self.assertEqual(reports[0]["verdict"],"PROVEN")
        self.assertEqual(reports[0]["tier_used"],3)
        self.assertTrue(all(x["tiers_attempted"]==[2,3] for x in reports[0]["obligations"]))

    def test_escalation_is_per_vow_and_never_repairs_a_breach(self):
        calls=[]
        def verify(program,act,tier,essence=None,_validated=False):
            value=act.vows[0].value
            calls.append((tier,value))
            if value=="==": return fake_report(act,program.realm,tier,"BREACH")
            return fake_report(act,program.realm,tier,"UNKNOWN" if tier==2 else "PROVEN")
        with patch("src.dsa.solver.verify_act",side_effect=verify):
            reports,_=verify_with_auto_tier(self.program,MemoryCache())
        self.assertEqual([tier for tier,_ in calls],[2,2,3])
        self.assertEqual(reports[0]["verdict"],"BREACH")
        self.assertEqual([x["tiers_attempted"] for x in reports[0]["obligations"]],[[2],[2,3]])

    def test_non_solver_unknown_is_not_wasted_on_tier3(self):
        calls=[]
        def verify(program,act,tier,essence=None,_validated=False):
            calls.append(tier)
            return fake_report(act,program.realm,tier,"UNKNOWN",
                               solver="unavailable-or-unsupported",
                               explanation="loop fragment not yet supported")
        with patch("src.dsa.solver.verify_act",side_effect=verify):
            reports,_=verify_with_auto_tier(self.program,MemoryCache())
        self.assertEqual(calls,[2,2])
        self.assertEqual(reports[0]["verdict"],"UNKNOWN")
        self.assertTrue(all(x["tiers_attempted"]==[2] for x in reports[0]["obligations"]))

    def test_manual_and_auto_cache_namespaces_are_disjoint(self):
        cache=MemoryCache()
        def verify(program,act,tier,essence=None,_validated=False):
            return fake_report(act,program.realm,tier,"PROVEN")
        with patch("src.dsa.solver.verify_act",side_effect=verify):
            verify_with_cache(self.program,2,cache)
            verify_with_auto_tier(self.program,cache)
        policies={item["tier_policy"] for item in cache.key_options}
        self.assertEqual(policies,{"manual-v1","auto-v1"})
        self.assertEqual(len(set(cache.returned_keys)),len(cache.returned_keys))

    def make_build_project(self,root):
        path=root/"main.sx"
        path.write_text(SOURCE,encoding="utf-8")
        return path

    def unknown_build_report(self,program):
        act=program.acts[0]; obligations=[]
        for index,_ in enumerate(act.vows,1):
            obligations.append({
                "obligation_id":f"{program.realm}::{act.name}::vow:{index}",
                "obligation_expression":f"vow-{index}","verdict":"UNKNOWN",
                "tier_used":3,"tiers_attempted":[2,3],"solver":"4.13.3.0",
                "counter_example":None,"elapsed_ms":30001,"timeout_ms":30000,
                "guard_decision":"retained",
            })
        return [{
            "verdict":"UNKNOWN","act":act.name,"realm":program.realm,
            "tier":3,"tier_used":3,"tier_policy":"auto-v1",
            "tiers_attempted":[2,3],"obligation":"vow-1","counter_example":None,
            "explanation":"remains unknown","solver":"4.13.3.0",
            "elapsed_ms":60002,"timeout_ms":30000,"essence":"fixture",
            "obligations":obligations,
        }]

    def test_non_strict_build_retains_guards_and_records_unknown_in_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); self.make_build_project(root); previous=os.getcwd()
            try:
                os.chdir(root)
                with patch("src.cli.main.project_files",return_value=[Path("main.sx")]), \
                     patch("src.cli.main.verify_with_auto_tier",
                           side_effect=lambda program:(self.unknown_build_report(program),0)):
                    stdout=io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        code=main(["build","--tier=auto"])
                self.assertEqual(code,0,stdout.getvalue())
                manifest=json.loads((root/".shera/build/manifest.json").read_text())
                ledger=json.loads((root/".shera/ledger.json").read_text())
                built=manifest["builds"][0]
                self.assertEqual(manifest["tier_policy"],"auto-v1")
                self.assertEqual(manifest["binary_label"],"verified-partial")
                self.assertTrue(built["acts"][0]["guards"])
                self.assertEqual(len(manifest["verification_obligations"]),2)
                self.assertEqual(manifest["verification_obligations"][0]["tier_used"],3)
                self.assertTrue(any(entry["kind"]=="unknown" for entry in ledger["entries"]))
            finally:
                os.chdir(previous)

    def test_auto_build_is_verified_only_when_every_obligation_is_proven(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            self.make_build_project(root)
            previous=os.getcwd()
            try:
                os.chdir(root)
                with patch("src.cli.main.project_files",return_value=[Path("main.sx")]):
                    stdout=io.StringIO()
                    with contextlib.redirect_stdout(stdout):
                        code=main(["build","--tier=auto"])
                self.assertEqual(code,0,stdout.getvalue())
                manifest=json.loads((root/".shera/build/manifest.json").read_text())
                self.assertEqual(manifest["binary_label"],"verified-partial")
                obligations=manifest["verification_obligations"]
                self.assertEqual(len(obligations),2)
                self.assertTrue(all(item["verdict"]=="PROVEN" for item in obligations))
                self.assertTrue(all(item["tier_used"] in (2,3) for item in obligations))
                self.assertEqual(manifest["builds"][0]["acts"][0]["guards"],[])
            finally:
                os.chdir(previous)

    def test_strict_build_rejects_remaining_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); self.make_build_project(root); previous=os.getcwd()
            try:
                os.chdir(root)
                with patch("src.cli.main.project_files",return_value=[Path("main.sx")]), \
                     patch("src.cli.main.verify_with_auto_tier",
                           side_effect=lambda program:(self.unknown_build_report(program),0)):
                    code=main(["build","--tier=auto","--strict"])
                self.assertEqual(code,5)
                self.assertFalse((root/".shera/build/manifest.json").exists())
            finally:
                os.chdir(previous)


if __name__=="__main__": unittest.main()
