from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.cli.main import main
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.parser.parser import parse
from src.runtime.filesystem import FileWriteCapability, FilesystemWriteBroker


class E1BWriteTextCapabilityTests(unittest.TestCase):
    def test_broker_creates_and_atomically_replaces_utf8_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "nested").mkdir()
            target = root / "nested" / "note.txt"
            target.write_text("old", encoding="utf-8")
            broker = FilesystemWriteBroker(root)
            cap = broker.mint()

            self.assertTrue(broker.write_text(cap, "nested/note.txt", "baru 🙂 你好"))
            self.assertEqual(target.read_text(encoding="utf-8"), "baru 🙂 你好")
            self.assertTrue(broker.write_text(cap, "nested/new.txt", "created"))
            self.assertEqual((root / "nested" / "new.txt").read_text(encoding="utf-8"), "created")

    def test_broker_rejects_parent_traversal_and_absolute_paths(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            secret = Path(outside) / "secret.txt"
            secret.write_text("untouched", encoding="utf-8")
            broker = FilesystemWriteBroker(root)
            cap = broker.mint()
            for path in ("../secret.txt", "nested/../../secret.txt", str(secret), "C:/secret.txt"):
                with self.subTest(path=path), self.assertRaises(PermissionError):
                    broker.write_text(cap, path, "overwrite")
            self.assertEqual(secret.read_text(encoding="utf-8"), "untouched")

    def test_broker_rejects_symlink_target_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            secret = Path(outside) / "secret.txt"
            secret.write_text("secret", encoding="utf-8")
            (root / "link.txt").symlink_to(secret)
            broker = FilesystemWriteBroker(root)
            with self.assertRaisesRegex(PermissionError, "symlink target"):
                broker.write_text(broker.mint(), "link.txt", "changed")
            self.assertEqual(secret.read_text(encoding="utf-8"), "secret")
            self.assertTrue((root / "link.txt").is_symlink())

    def test_broker_rejects_symlinked_parent_directory(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            outside_path = Path(outside)
            (root / "linked").symlink_to(outside_path, target_is_directory=True)
            broker = FilesystemWriteBroker(root)
            with self.assertRaises(PermissionError):
                broker.write_text(broker.mint(), "linked/owned.txt", "no")
            self.assertFalse((outside_path / "owned.txt").exists())

    def test_broker_rejects_forged_or_cross_broker_capability(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = FilesystemWriteBroker(root)
            second = FilesystemWriteBroker(root)
            with self.assertRaisesRegex(PermissionError, "issuer mismatch"):
                first.write_text(second.mint(), "note.txt", "no")
            forged = FileWriteCapability(root.resolve(), object())
            with self.assertRaisesRegex(PermissionError, "issuer mismatch"):
                first.write_text(forged, "note.txt", "no")

    def test_broker_enforces_byte_limit_before_replacing_existing_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "note.txt"
            target.write_text("keep", encoding="utf-8")
            broker = FilesystemWriteBroker(root, max_bytes=4)
            with self.assertRaisesRegex(PermissionError, "4-byte limit"):
                broker.write_text(broker.mint(), "note.txt", "🙂🙂")
            self.assertEqual(target.read_text(encoding="utf-8"), "keep")

    def test_failed_replace_keeps_old_file_and_cleans_temporary_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "note.txt"
            target.write_text("old", encoding="utf-8")
            broker = FilesystemWriteBroker(root)
            with patch("src.runtime.filesystem.os.replace", side_effect=OSError("replace failed")):
                with self.assertRaisesRegex(PermissionError, "replace failed"):
                    broker.write_text(broker.mint(), "note.txt", "new")
            self.assertEqual(target.read_text(encoding="utf-8"), "old")
            self.assertEqual(list(root.glob(".shera-write-*.tmp")), [])

    def test_broker_rejects_invalid_utf8_and_missing_parent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            broker = FilesystemWriteBroker(root)
            cap = broker.mint()
            with self.assertRaisesRegex(PermissionError, "valid UTF-8"):
                broker.write_text(cap, "bad.txt", "\ud800")
            with self.assertRaises(PermissionError):
                broker.write_text(cap, "missing/file.txt", "no")

    def test_interpreter_rejects_json_shaped_file_write_capability(self):
        program = parse("""realm tests.e1b_forgery
bond FileWriteCap { root ~ Text }
act main [cap ~ FileWriteCap] give Bool {
    give true
}
""")
        with self.assertRaisesRegex(RuntimeGuardError, "FileWriteCap must be host-minted"):
            Interpreter(program).call("main", [{"root": "."}])

    def _project(self, root: Path, source: str) -> None:
        (root / "stdlib").mkdir()
        source_io = Path(__file__).resolve().parents[1] / "stdlib" / "io.sx"
        (root / "stdlib" / "io.sx").write_text(source_io.read_text(encoding="utf-8"), encoding="utf-8")
        (root / "main.sx").write_text(source, encoding="utf-8")
        (root / "one.txt").write_text("source", encoding="utf-8")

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

    def test_cli_mints_read_and_write_caps_and_forwards_both_to_helper(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._project(root, """realm main
bring std.io
act helper [read_cap ~ FileReadCap, write_cap ~ FileWriteCap] give Bool
    touch [IO]
{
    hold source = read_text[read_cap, "one.txt"]
    give write_text[write_cap, "copy.txt", source + " 🙂"]
}
act main [read_cap ~ FileReadCap, write_cap ~ FileWriteCap] give Bool
    touch [IO]
{
    give helper[read_cap, write_cap]
}
""")
            code, stdout, stderr = self._run_cli(root)
            self.assertEqual(code, 0, stderr)
            self.assertTrue(json.loads(stdout)["result"])
            self.assertEqual((root / "copy.txt").read_text(encoding="utf-8"), "source 🙂")

    def test_cli_rejects_json_forgery_for_file_write_capability(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._project(root, """realm main
bring std.io
act main [cap ~ FileWriteCap] give Bool
    touch [IO]
{
    give write_text[cap, "forged.txt", "no"]
}
""")
            code, _, stderr = self._run_cli(root, ["--args", '[{"root":"."}]'])
            self.assertEqual(code, 6, stderr)
            self.assertIn("JSON argument forgery denied", stderr)
            self.assertFalse((root / "forged.txt").exists())

    def test_cli_rejects_capability_bootstrap_for_non_entry_act(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._project(root, """realm main
bring std.io
act main [] give Text {
    give "entry"
}
act worker [cap ~ FileWriteCap] give Bool
    touch [IO]
{
    give write_text[cap, "forged.txt", "no"]
}
""")
            code, _, stderr = self._run_cli(
                root,
                ["--act", "worker", "--args", '[{"root":"."}]'],
            )
            self.assertEqual(code, 6, stderr)
            self.assertIn("non-entry act", stderr)
            self.assertFalse((root / "forged.txt").exists())


if __name__ == "__main__":
    unittest.main()
