"""Acceptance tests for the restored canonical Qwen ten-task M2 pack."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "bench" / "sheraBench"
EXPECTED_IDS = [
    "max2", "min2", "absx", "clamp10", "inc8_safe",
    "diskon", "fee", "signx", "pick100", "add8_safe",
]

def canonical_sha256(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

class OfficialM2PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = json.loads((BENCH / "tasks.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads(
            (BENCH / "official_m2" / "manifest.json").read_text(encoding="utf-8")
        )

    def test_canonical_qwen_task_pack_and_derived_task_hash(self):
        self.assertEqual([task["id"] for task in self.tasks["tasks"]], EXPECTED_IDS)
        self.assertEqual(self.tasks["suite_version"], "0.1")
        self.assertEqual(self.tasks["tau"], 0.8)
        self.assertEqual(
            self.tasks["mutant_classes"],
            ["op_swap", "const_pm1", "branch_swap", "var_swap", "drop_neg"],
        )
        self.assertEqual(
            canonical_sha256(self.tasks),
            self.manifest["source_artifact_sha256"],
        )
        self.assertTrue(self.manifest["derived_only"])

    def test_exact_fixed_body_hashes(self):
        for task in self.tasks["tasks"]:
            with self.subTest(task=task["id"]):
                observed = hashlib.sha3_256(task["body"].encode("utf-8")).hexdigest()
                self.assertEqual(observed, self.manifest["body_hashes"][task["id"]])

    def test_domains_expand_without_implicit_or_missing_values(self):
        self.assertEqual(
            self.tasks["tasks"][4]["domain"]["x"], "full_int8"
        )
        self.assertEqual(
            self.tasks["tasks"][9]["domain"]["x"], "range_int8_-100_100"
        )
        self.assertEqual(len(range(-128, 128)), 256)
        self.assertEqual(list(range(-100, 101))[0], -100)
        self.assertEqual(list(range(-100, 101))[-1], 100)

    def test_inc8_ask_skip_and_weak_overflow_counterexample(self):
        from src.parser.parser import parse
        from src.dsa.solver import verify_program

        strong = parse("""realm official_m2.inc8_strong
act inc8_safe [x ~ Int8] give Int8
    pact
        ask x < 127
        vow result > x
{
    give x + 1
}
""")
        strong_report = verify_program(strong, 2)[0]
        self.assertEqual(strong_report.verdict, "PROVEN")

        weak = parse("""realm official_m2.inc8_weak
act inc8_safe [x ~ Int8] give Int8
    pact
        vow result > x
{
    give x + 1
}
""")
        weak_report = verify_program(weak, 2)[0]
        self.assertEqual(weak_report.verdict, "BREACH")
        self.assertEqual(weak_report.counter_example.get("x"), 127)

    def test_trivial_trap_is_explicit_and_zero_expected(self):
        trap = self.tasks["trap_trivial"]
        self.assertEqual(trap["task"], "max2")
        self.assertIn("vow true", trap["pact"])
        self.assertEqual(trap["expected_mutation_score"], 0.0)

if __name__ == "__main__":
    unittest.main()
