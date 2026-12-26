import hashlib
import tempfile
import unittest
from pathlib import Path

from bench.sheraBench import collect_v2, import_v2, score_v2


PROVIDERS = ["xai", "deepseek", "alibaba", "anthropic", "google"]


def valid_manifest():
    packet = collect_v2.build_packet()
    prompts = {item["task_id"]: item for item in packet["prompts"]}
    task_ids = list(prompts)
    submissions = []
    for index, provider in enumerate(PROVIDERS):
        submissions.append({
            "submission_id": f"submission-{index}",
            "provider": provider,
            "model": f"model-{index}",
            "model_version": "2026-12",
            "collected_at": "2026-12-26T10:00:00Z",
            "raw_response_uri": f"https://evidence.example/{provider}.zip",
            "answers": [
                {
                    "id": task_id,
                    "prompt_sha256": prompts[task_id]["prompt_sha256"],
                    "session_id": f"session-{provider}-{task_id}",
                    "collected_at": f"2026-12-26T10:{task_ids.index(task_id):02d}:00+00:00",
                    "raw_response": f"raw response {provider} {task_id}\n",
                    "source": "",
                }
                for task_id in task_ids
            ],
        })
    baseline_results = [
        {"id": task_id, "correct": index == 0}
        for index, task_id in enumerate(task_ids)
    ]
    return {
        "protocol_version": score_v2.PROTOCOL_VERSION,
        "task_set_sha256": packet["task_set_sha256"],
        "prompt_template_sha256": packet["prompt_template_sha256"],
        "submissions": submissions,
        "baseline": {
            "system": "baseline-system",
            "version": "1.0",
            "method": "same four tasks and rubric",
            "evaluated_by": "independent evaluator",
            "evaluated_at": "2026-12-26T10:00:00Z",
            "evidence_uri": "https://evidence.example/baseline.json",
            "protocol_version": score_v2.PROTOCOL_VERSION,
            "task_set_sha256": packet["task_set_sha256"],
            "task_results": baseline_results,
            "correct": 1,
            "total": 4,
        },
    }


class M2V2EvidenceImporterTests(unittest.TestCase):
    def test_import_preserves_all_twenty_raw_responses_and_validates_bundle(self):
        manifest = valid_manifest()
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "raw"
            bundle, index = import_v2.build_evidence(manifest, archive)
            self.assertEqual(len(bundle["submissions"]), 5)
            self.assertEqual(len(index["files"]), 20)
            self.assertEqual(len(list(archive.glob("*/*.txt"))), 20)
            first = manifest["submissions"][0]["answers"][0]
            saved = archive / "xai" / f'{first["id"]}.txt'
            self.assertEqual(saved.read_bytes(), first["raw_response"].encode("utf-8"))
            record = next(x for x in index["files"] if x["provider"] == "xai" and x["task_id"] == first["id"])
            self.assertEqual(record["sha256"], hashlib.sha256(saved.read_bytes()).hexdigest())
            self.assertEqual(record["session_id"], first["session_id"])
            self.assertEqual(record["collected_at"], first["collected_at"])
            imported_answer = bundle["submissions"][0]["answers"][0]
            self.assertEqual(imported_answer["session_id"], first["session_id"])
            self.assertEqual(imported_answer["collected_at"], first["collected_at"])
            score_v2.validate_bundle(bundle)

    def test_duplicate_task_session_is_rejected(self):
        manifest = valid_manifest()
        answers = manifest["submissions"][0]["answers"]
        answers[1]["session_id"] = answers[0]["session_id"]
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "task sessions must be distinct"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_timezone_naive_task_timestamp_is_rejected(self):
        manifest = valid_manifest()
        manifest["submissions"][0]["answers"][0]["collected_at"] = "2026-12-26T10:00:00"
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "explicit UTC offset"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_wrong_canonical_prompt_hash_is_rejected(self):
        manifest = valid_manifest()
        manifest["submissions"][0]["answers"][0]["prompt_sha256"] = "a" * 64
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "does not match canonical rendered prompt"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_missing_provider_family_is_rejected(self):
        manifest = valid_manifest()
        manifest["submissions"].pop()
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "exactly five provider submissions"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_duplicate_provider_is_rejected(self):
        manifest = valid_manifest()
        manifest["submissions"][4]["provider"] = "xai"
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "duplicate provider"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_missing_raw_response_is_rejected(self):
        manifest = valid_manifest()
        del manifest["submissions"][0]["answers"][0]["raw_response"]
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "raw_response and source"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_source_not_grounded_in_raw_response_is_rejected(self):
        manifest = valid_manifest()
        answer = manifest["submissions"][0]["answers"][0]
        answer["source"] = "act fabricated() -> Int { return 0 }"
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "source is not present verbatim"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_rejected_late_submission_does_not_leave_partial_raw_archive(self):
        manifest = valid_manifest()
        manifest["submissions"][-1]["answers"][0]["source"] = "not in its raw response"
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "raw"
            with self.assertRaisesRegex(ValueError, "source is not present verbatim"):
                import_v2.build_evidence(manifest, archive)
            self.assertFalse(archive.exists())

    def test_timezone_naive_timestamp_is_rejected_even_before_baseline(self):
        manifest = valid_manifest()
        del manifest["baseline"]
        manifest["submissions"][0]["collected_at"] = "2026-12-26T10:00:00"
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "explicit UTC offset"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_missing_archive_uri_is_rejected_even_before_baseline(self):
        manifest = valid_manifest()
        del manifest["baseline"]
        manifest["submissions"][0]["raw_response_uri"] = "file:///tmp/raw.zip"
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "archive URL"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_local_collection_can_be_staged_before_archive_upload(self):
        manifest = valid_manifest()
        del manifest["baseline"]
        for submission in manifest["submissions"]:
            submission.pop("raw_response_uri")
        with tempfile.TemporaryDirectory() as temp:
            record, _ = import_v2.build_evidence(manifest, Path(temp) / "raw")
            self.assertEqual(record["status"], "COLLECTED_PENDING_BASELINE")
            self.assertTrue(all(item["raw_response_uri"] is None for item in record["submissions"]))

    def test_wrong_task_set_digest_is_rejected(self):
        manifest = valid_manifest()
        manifest["task_set_sha256"] = "f" * 64
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "task_set_sha256"):
                import_v2.build_evidence(manifest, Path(temp) / "raw")

    def test_collection_can_finish_without_inventing_a_baseline(self):
        manifest = valid_manifest()
        del manifest["baseline"]
        with tempfile.TemporaryDirectory() as temp:
            record, index = import_v2.build_evidence(manifest, Path(temp) / "raw")
            self.assertEqual(record["status"], "COLLECTED_PENDING_BASELINE")
            self.assertNotIn("baseline", record)
            self.assertEqual(len(index["files"]), 20)


if __name__ == "__main__":
    unittest.main()
