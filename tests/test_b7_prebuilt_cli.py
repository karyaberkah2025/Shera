import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import src.cli.main as cli


class StandalonePrebuiltCliTests(unittest.TestCase):
    def test_pkg_verify_uses_dist_binary_without_invoking_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            binary = root / "dist" / "shera"
            binary.parent.mkdir(parents=True)
            binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            binary.chmod(0o755)
            cli_file = root / "src" / "cli" / "main.py"
            cli_file.parent.mkdir(parents=True)
            cli_file.write_text("# module root marker\n", encoding="utf-8")
            manifest = root / "manifest.json"
            public_key = root / "public.pem"
            source = root / "dep.sx"
            original_file = cli.__file__
            calls = []

            def guarded_run(command, **kwargs):
                executable = Path(command[0]).name
                if executable in {"cc", "gcc", "clang", "clang-18"}:
                    raise AssertionError("prebuilt CLI path attempted to invoke a compiler")
                calls.append(command)
                self.assertEqual(command, [
                    str(binary), "pkg", "verify", str(manifest), str(public_key), str(source)
                ])
                return types.SimpleNamespace(returncode=23)

            args = types.SimpleNamespace(
                manifest=str(manifest), public_key=str(public_key), source=str(source)
            )
            try:
                with patch.object(cli, "__file__", str(cli_file)), patch.object(
                    cli.subprocess, "run", side_effect=guarded_run
                ):
                    self.assertEqual(cli.cmd_pkg_verify(args), 23)
            finally:
                cli.__file__ = original_file

            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0], str(binary))


if __name__ == "__main__":
    unittest.main()
