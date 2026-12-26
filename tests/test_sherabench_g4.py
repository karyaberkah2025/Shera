import sys, unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from bench.sheraBench.score import PROTOCOL_VERSION, score_bundle, task_set_sha256, validate_bundle

def valid_bundle():
    digest=task_set_sha256()
    submissions=[]
    for i in range(3):
        submissions.append({
            "submission_id":f"run-{i+1}","provider":f"provider-{i+1}",
            "model":f"model-{i+1}","model_version":"2026-12",
            "collected_at":"2026-12-26T10:00:00Z","prompt_sha256":("a"*64),
            "raw_response_uri":f"https://evidence.example/run-{i+1}.json",
            "task_set_sha256":digest,"answers":[]
        })
    return {
        "protocol_version":PROTOCOL_VERSION,"task_set_sha256":digest,
        "submissions":submissions,
        "baseline":{
            "system":"Dafny-like baseline","version":"1.0",
            "method":"same four tasks, same correctness rubric, independently executed",
            "correct":2,"total":4,"task_results":[{"id":"M2-001","correct":True},{"id":"M2-002","correct":True},{"id":"M2-003","correct":False},{"id":"M2-004","correct":False}],"evaluated_by":"independent evaluator",
            "evaluated_at":"2026-12-26T11:00:00Z",
            "evidence_uri":"https://evidence.example/baseline.json",
            "protocol_version":PROTOCOL_VERSION,"task_set_sha256":digest
        }
    }

class G4EvidenceProtocolTests(unittest.TestCase):
    def test_valid_bundle_requires_three_distinct_models_and_baseline(self):
        submissions,baseline=validate_bundle(valid_bundle())
        self.assertEqual(len(submissions),3)
        self.assertEqual(baseline["total"],4)

    def test_rejects_fewer_than_three_independent_submissions(self):
        bundle=valid_bundle(); bundle["submissions"]=bundle["submissions"][:2]
        with self.assertRaisesRegex(ValueError,"at least three"):
            validate_bundle(bundle)

    def test_rejects_duplicate_model_identity(self):
        bundle=valid_bundle()
        bundle["submissions"][1]["provider"]=bundle["submissions"][0]["provider"]
        bundle["submissions"][1]["model"]=bundle["submissions"][0]["model"]
        with self.assertRaisesRegex(ValueError,"duplicate"):
            validate_bundle(bundle)

    def test_rejects_task_set_drift(self):
        bundle=valid_bundle(); bundle["baseline"]["task_set_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"identical"):
            validate_bundle(bundle)

    def test_rejects_unverifiable_baseline_scalar(self):
        bundle=valid_bundle(); bundle["baseline"].pop("evidence_uri")
        with self.assertRaisesRegex(ValueError,"evidence_uri"):
            validate_bundle(bundle)

    def test_rejects_non_http_evidence_uri(self):
        bundle=valid_bundle(); bundle["submissions"][0]["raw_response_uri"]="local-file.json"
        with self.assertRaisesRegex(ValueError,"http"):
            validate_bundle(bundle)

    def test_rejects_baseline_without_task_level_results(self):
        bundle=valid_bundle(); bundle["baseline"].pop("task_results")
        with self.assertRaisesRegex(ValueError,"task_results"):
            validate_bundle(bundle)

    def test_rejects_invalid_prompt_digest(self):
        bundle=valid_bundle(); bundle["submissions"][0]["prompt_sha256"]="not-a-hash"
        with self.assertRaisesRegex(ValueError,"SHA-256"):
            validate_bundle(bundle)

    def test_rejects_invalid_collection_timestamp(self):
        bundle=valid_bundle(); bundle["submissions"][0]["collected_at"]="yesterday"
        with self.assertRaisesRegex(ValueError,"ISO-8601"):
            validate_bundle(bundle)

    def test_score_bundle_compares_aggregate_to_measured_baseline(self):
        bundle=valid_bundle()
        with patch("bench.sheraBench.score.score_submission",side_effect=[
            {"correct":4,"total":4,"rate":1.0,"rows":[]},
            {"correct":3,"total":4,"rate":0.75,"rows":[]},
            {"correct":3,"total":4,"rate":0.75,"rows":[]}
        ]):
            report=score_bundle(bundle)
        self.assertEqual(report["aggregate_correct"],10)
        self.assertEqual(report["aggregate_total"],12)
        self.assertAlmostEqual(report["rate"],10/12)
        self.assertTrue(report["above_baseline"])
        self.assertEqual(report["gate"],"PASS")

    def test_score_bundle_fails_when_not_above_baseline(self):
        bundle=valid_bundle()
        with patch("bench.sheraBench.score.score_submission",return_value={
            "correct":2,"total":4,"rate":0.5,"rows":[]
        }):
            report=score_bundle(bundle)
        self.assertFalse(report["above_baseline"])
        self.assertEqual(report["gate"],"FAIL")

if __name__=="__main__":
    unittest.main()
