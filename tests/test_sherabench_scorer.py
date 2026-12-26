import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from bench.sheraBench.score import score

SOURCES={
"M2-001": '''realm answer.max
act max [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a && result >= b
{
    give flow a > b then a else b
}''',
"M2-002": '''realm answer.div
act safe_div [a ~ Int, b ~ Int] give Int
    pact
        ask b != 0
        ask a % b == 0
        vow result * b == a
{
    give a / b
}''',
"M2-003": '''realm answer.inc
act inc [x ~ Int8] give Int8
    pact
        ask x < 127
        vow result > x
{
    give x + 1
}''',
"M2-004": '''realm answer.clamp
act clamp [x ~ Int] give Int
    pact
        ask x >= 0
        vow result >= 0 && result <= 10
{
    give flow x > 10 then 10 else x
}'''
}

class SheraBenchTests(unittest.TestCase):
    def test_scorer_requires_parse_check_contract_and_proof(self):
        result=score({"answers":[{"id":k,"source":v} for k,v in SOURCES.items()]})
        self.assertEqual((result["correct"],result["total"]),(4,4))
        self.assertIsNone(result["above_baseline"])
    def test_scorer_does_not_accept_missing_contract(self):
        source='''realm answer.max
act max [a ~ Int, b ~ Int] give Int
    pact
        vow true
{
    give a
}'''
        result=score({"answers":[{"id":"M2-001","source":source}]})
        self.assertFalse(result["rows"][0]["correct"])
        self.assertIn("result >= a",result["rows"][0]["missing"])

if __name__=='__main__': unittest.main()
