import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.cli.main import EXIT, main, project_files


ROOT=Path(__file__).resolve().parents[1]


class SheraTestCommandTests(unittest.TestCase):
    def invoke(self,*arguments):
        output=io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code=main(["test",*[str(value) for value in arguments]])
        return code,output.getvalue()

    def test_pure_shera_suite_sources_are_not_project_discovery_inputs(self):
        discovered=project_files(ROOT)
        suite_sources=[path for path in discovered if "suite" in path.parts]
        self.assertEqual(suite_sources,[])

    def test_repository_pure_shera_suite_passes_all_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            report=Path(temporary)/"suite-report.json"
            code,output=self.invoke(ROOT/"suite","--report",report)
            self.assertEqual(code,0,output)
            data=json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["status"],"PASS")
            self.assertEqual(data["total"],21)
            self.assertEqual(data["passed"],21)
            self.assertEqual(data["failed"],0)
            self.assertIn("golden.max_bug",output)
            self.assertIn("counterexample:",output)
            self.assertIn("e1a.utf8.emoji.run",output)

    def test_intentionally_failing_shera_test_makes_command_nonzero(self):
        with tempfile.TemporaryDirectory() as temporary:
            report=Path(temporary)/"negative-report.json"
            code,output=self.invoke(ROOT/"tests/fixtures/shera_test_negative","--report",report)
            self.assertEqual(code,EXIT["test"],output)
            data=json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["status"],"FAIL")
            self.assertEqual(data["passed"],0)
            self.assertEqual(data["failed"],1)
            self.assertFalse(data["tests"][0]["passed"])

    def test_manifest_cannot_escape_suite_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/"suite"
            root.mkdir()
            (Path(temporary)/"outside.sx").write_text(
                "realm outside\nact main [] give Int { give 1 }\n",
                encoding="utf-8",
            )
            (root/"suite.json").write_text(json.dumps({
                "version":1,
                "tests":[{"id":"escape","file":"../outside.sx","act":"main","mode":"prove"}],
            }),encoding="utf-8")
            code,output=self.invoke(root)
            self.assertEqual(code,EXIT["syntax"])
            self.assertIn("suite-local",output)

    def test_every_sx_source_must_be_referenced_by_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/"suite"
            root.mkdir()
            source="realm suite.coverage\nact one [] give Int { give 1 }\n"
            (root/"one.sx").write_text(source,encoding="utf-8")
            (root/"unlisted.sx").write_text(source.replace("one","two"),encoding="utf-8")
            (root/"suite.json").write_text(json.dumps({
                "version":1,
                "tests":[{"id":"one","file":"one.sx","act":"one","mode":"prove"}],
            }),encoding="utf-8")
            code,output=self.invoke(root)
            self.assertEqual(code,EXIT["syntax"])
            self.assertIn("unlisted .sx source",output)

    def test_unknown_mode_is_rejected_before_any_test_executes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/"suite"
            root.mkdir()
            (root/"case.sx").write_text(
                "realm suite.mode\nact one [] give Int { give 1 }\n",
                encoding="utf-8",
            )
            (root/"suite.json").write_text(json.dumps({
                "version":1,
                "tests":[{"id":"bad-mode","file":"case.sx","act":"one","mode":"maybe"}],
            }),encoding="utf-8")
            code,output=self.invoke(root)
            self.assertEqual(code,EXIT["syntax"])
            self.assertIn("mode must be run, prove, breach, unknown, or native",output)


if __name__=="__main__":
    unittest.main()
