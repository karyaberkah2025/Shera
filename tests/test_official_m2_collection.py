import json, shutil, tempfile, unittest
from pathlib import Path
from bench.m2.official import collector
from bench.sheraBench import official_m2

class OfficialM2CollectionTests(unittest.TestCase):
    def test_missing_task_rejected(self):
        with self.assertRaises(collector.InvalidEvidence):
            collector.split_batch("# task: max2\npact\n    vow true\n",["max2","min2"])
    def test_duplicate_task_rejected(self):
        with self.assertRaises(collector.InvalidEvidence):
            collector.split_batch("# task: max2\npact\n# task: max2\npact\n",["max2"])
    def test_extra_task_rejected(self):
        with self.assertRaises(collector.InvalidEvidence):
            collector.split_batch("# task: max2\npact\n# task: surprise\npact\n",["max2"])
    def test_only_four_baseline_substitutions(self):
        got=collector.transpile_baseline("requires x >= 0\nensures r >= 0 && r ==> r")
        self.assertEqual(got,"pact\nask x >= 0\nvow result >= 0 && result implies result")
    def test_and_or_are_not_repaired_and_parse_fails(self):
        got=collector.transpile_baseline("requires x >= 0\nensures r > 0 and r < 10 or r == 0")
        self.assertIn("and",got); self.assertIn("or",got)
        task=next(t for t in official_m2.load_pack()[0]["tasks"] if t["id"]=="max2")
        row=collector.score_one(task,got)
        self.assertFalse(row["qualified"]); self.assertEqual(row["parse"],"FAIL")
    def test_wrong_return_name_is_not_repaired(self):
        got=collector.transpile_baseline("ensures returned >= 0")
        self.assertIn("returned",got)
        task=next(t for t in official_m2.load_pack()[0]["tasks"] if t["id"]=="max2")
        self.assertFalse(collector.score_one(task,got)["qualified"])
    def test_no_raw_is_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(collector.evaluate_collection(directory)["status"],"NOT_RUN")
    def test_tie_is_measured_fail(self):
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"bench/sheraBench").mkdir(parents=True)
            shutil.copy(repo/"bench/sheraBench/tasks.json",root/"bench/sheraBench/tasks.json")
            (root/"bench/sheraBench/official_m2").mkdir(parents=True)
            shutil.copy(repo/"bench/sheraBench/official_m2/manifest.json",root/"bench/sheraBench/official_m2/manifest.json")
            (root/"bench/m2/official/prompts").mkdir(parents=True)
            for arm in collector.ARMS:
                shutil.copy(repo/"bench/m2/official/prompts"/f"{arm}.txt",root/"bench/m2/official/prompts"/f"{arm}.txt")
            pack=json.loads((root/"bench/sheraBench/tasks.json").read_text())
            for provider in collector.PROVIDERS:
                folder=root/"bench/m2/official/raw"/provider; folder.mkdir(parents=True)
                for arm in collector.ARMS:
                    parts=[]
                    for task in pack["tasks"]:
                        pact=task["golden_strong"]
                        if arm=="baseline":
                            lines=[]
                            for line in pact.splitlines()[1:]:
                                if line.startswith("    ask "): line=line.replace("    ask ","    requires ",1)
                                elif line.startswith("    vow "): line=line.replace("    vow ","    ensures ",1)
                                lines.append(line.replace("result","r").replace(" implies "," ==> "))
                            section="\n".join(lines)
                        else: section=pact
                        parts.extend([f"# task: {task['id']}",section])
                    (folder/f"{arm}.txt").write_text("\n".join(parts)+"\n",encoding="utf-8")
            report=collector.evaluate_collection(root)
            self.assertEqual(report["status"],"MEASURED")
            self.assertEqual(report["gate"],"FAIL")
            self.assertEqual(report["shera_rate"],report["baseline_rate"])
            self.assertEqual(len(report["per_task"]),10)

if __name__=="__main__": unittest.main()
