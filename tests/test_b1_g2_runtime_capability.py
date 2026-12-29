from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from src.cli.main import main
from src.runtime.filesystem import FilesystemReadBroker
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.parser.parser import parse


class B1G2RuntimeCapabilityTests(unittest.TestCase):
    def test_broker_reads_distinct_files_under_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.txt").write_text("first", encoding="utf-8")
            (root / "two.txt").write_text("second", encoding="utf-8")
            broker = FilesystemReadBroker(root)
            cap = broker.mint()
            self.assertEqual(broker.read_text(cap, "one.txt"), "first")
            self.assertEqual(broker.read_text(cap, "two.txt"), "second")

    def test_broker_rejects_parent_traversal(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            (Path(outside) / "secret.txt").write_text("secret", encoding="utf-8")
            broker = FilesystemReadBroker(root)
            with self.assertRaisesRegex(PermissionError, "scope escape"):
                broker.read_text(broker.mint(), "../" + Path(outside).name + "/secret.txt")

    def test_broker_rejects_symlink_escape(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            secret = Path(outside) / "secret.txt"
            secret.write_text("secret", encoding="utf-8")
            (root / "escape.txt").symlink_to(secret)
            broker = FilesystemReadBroker(root)
            with self.assertRaisesRegex(PermissionError, "scope escape"):
                broker.read_text(broker.mint(), "escape.txt")

    def test_runtime_rejects_json_shaped_capability(self):
        program = parse("""realm tests.cap_runtime
bond FileReadCap { root ~ Text }
act main [cap ~ FileReadCap] give Text {
    give "no"
}
""")
        with self.assertRaisesRegex(RuntimeGuardError, "FileReadCap must be host-minted"):
            Interpreter(program).call("main", [{"root": "."}])

    def _run_cli(self, root: Path, extra: list[str] | None = None):
        args = ["run", "main.sx", "--tier=1", "--policy-file=capabilities.policy"]
        args.extend(extra or [])
        stdout, stderr = io.StringIO(), io.StringIO()
        previous = os.getcwd()
        try:
            os.chdir(root)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                try:
                    code = main(args)
                except SystemExit as exc:
                    code = int(exc.code or 0)
        finally:
            os.chdir(previous)
        return code, stdout.getvalue(), stderr.getvalue()

    def _project(self, root: Path, source: str):
        (root / "stdlib").mkdir()
        (root / "stdlib" / "io.sx").write_text(
            Path(__file__).resolve().parents[1].joinpath("stdlib", "io.sx").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (root / "main.sx").write_text(source, encoding="utf-8")
        (root / "one.txt").write_text("first", encoding="utf-8")
        (root / "two.txt").write_text("second", encoding="utf-8")

    def test_cli_bootstraps_main_and_reads_two_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._project(root, """realm main
bring std.io
act helper [cap ~ FileReadCap] give Text
    touch [IO]
{
    give read_text[cap, "two.txt"]
}
act main [cap ~ FileReadCap] give Text
    touch [IO]
{
    read_text[cap, "one.txt"]
    give helper[cap]
}
""")
            code, stdout, stderr = self._run_cli(root)
            self.assertEqual(code, 0, stderr)
            self.assertEqual(json.loads(stdout)["result"], "second")

    def test_cli_rejects_traversal_with_runtime_exit_six(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            self._project(root, """realm main
bring std.io
act main [cap ~ FileReadCap] give Text
    touch [IO]
{
    give read_text[cap, "../" + "outside.txt"]
}
""".replace('"../" + "outside.txt"', '"../' + Path(outside).name + '/secret.txt"'))
            (Path(outside) / "secret.txt").write_text("secret", encoding="utf-8")
            code, _, stderr = self._run_cli(root)
            self.assertEqual(code, 6, stderr)
            self.assertIn("scope escape", stderr)

    def test_cli_rejects_symlink_escape_with_runtime_exit_six(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            self._project(root, """realm main
bring std.io
act main [cap ~ FileReadCap] give Text
    touch [IO]
{
    give read_text[cap, "escape.txt"]
}
""")
            (Path(outside) / "secret.txt").write_text("secret", encoding="utf-8")
            (root / "escape.txt").symlink_to(Path(outside) / "secret.txt")
            code, _, stderr = self._run_cli(root)
            self.assertEqual(code, 6, stderr)
            self.assertIn("scope escape", stderr)

    def test_cli_does_not_inject_when_main_has_no_capability_parameter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._project(root, """realm main
act main [] give Text {
    give "plain"
}
""")
            code, stdout, stderr = self._run_cli(root)
            self.assertEqual(code, 0, stderr)
            self.assertEqual(json.loads(stdout)["result"], "plain")

    def test_cli_rejects_json_forgery_for_main_capability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._project(root, """realm main
bring std.io
act main [cap ~ FileReadCap] give Text
    touch [IO]
{
    give "no"
}
""")
            code, _, stderr = self._run_cli(root, ["--args", '[{"root":"."}]'])
            self.assertEqual(code, 6, stderr)
            self.assertIn("JSON argument forgery denied", stderr)

    def test_cli_rejects_json_forgery_for_non_entry_act(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._project(root, """realm main
bring std.io
act main [] give Text {
    give "entry"
}
act worker [cap ~ FileReadCap] give Text {
    give "no"
}
""")
            code, _, stderr = self._run_cli(root, ["--act", "worker", "--args", '[{"root":"."}]'])
            self.assertEqual(code, 6, stderr)
            self.assertIn("non-entry act", stderr)


if __name__ == "__main__":
    unittest.main()
