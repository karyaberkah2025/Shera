import hashlib
import unittest

from bench.sheraBench import collect_v2


class M2V2CollectionPacketTests(unittest.TestCase):
    def test_packet_contains_every_v2_task_once(self):
        packet = collect_v2.build_packet()
        self.assertEqual(packet["protocol_version"], "sherabench-m2-v2")
        self.assertEqual(packet["task_set_sha256"], collect_v2.score_v2.task_set_sha256())
        self.assertEqual(packet["task_count"], len(collect_v2.score_v2.TASKS))
        self.assertEqual(
            [item["task_id"] for item in packet["prompts"]],
            [task["id"] for task in collect_v2.score_v2.TASKS],
        )

    def test_prompt_template_digest_matches_exact_bytes(self):
        packet = collect_v2.build_packet()
        raw = collect_v2.TEMPLATE_PATH.read_bytes()
        self.assertEqual(packet["prompt_template_sha256"], hashlib.sha256(raw).hexdigest())

    def test_prompt_hash_matches_exact_rendered_prompt_bytes(self):
        packet = collect_v2.build_packet()
        rendered_hashes = set()
        for item in packet["prompts"]:
            self.assertNotIn("{task", item["prompt"])
            self.assertIn(item["task_id"], item["prompt"])
            self.assertIn(packet["task_set_sha256"], item["prompt"])
            expected = hashlib.sha256(item["prompt"].encode("utf-8")).hexdigest()
            self.assertEqual(item["prompt_sha256"], expected)
            rendered_hashes.add(expected)
        self.assertEqual(len(rendered_hashes), packet["task_count"])

    def test_packet_does_not_contain_solutions_or_synthetic_submissions(self):
        packet = collect_v2.build_packet()
        self.assertNotIn("submissions", packet)
        self.assertNotIn("baseline", packet)
        for item in packet["prompts"]:
            self.assertNotIn('"source":', item["prompt"])


if __name__ == "__main__":
    unittest.main()
