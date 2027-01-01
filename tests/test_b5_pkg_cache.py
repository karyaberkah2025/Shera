import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import src.cli.main as cli


class NativePackageVerifierCacheTests(unittest.TestCase):
    def test_second_pkg_verify_call_does_not_recompile(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "native" / "shera_pkg_verify.c"
            source.parent.mkdir(parents=True)
            source.write_text("/* test verifier source */\n", encoding="utf-8")
            cli_file = root / "src" / "cli" / "main.py"
            cli_file.parent.mkdir(parents=True)
            cli_file.write_text("# module root marker\n", encoding="utf-8")
            manifest = root / "manifest.json"
            public_key = root / "public.pem"
            manifest.write_text("{}", encoding="utf-8")
            public_key.write_text("test key", encoding="utf-8")
            original_file = cli.__file__
            calls = []

            def fake_run(command, **kwargs):
                calls.append(command)
                if "-o" in command:
                    binary = Path(command[command.index("-o") + 1])
                    binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                    binary.chmod(0o755)
                return types.SimpleNamespace(returncode=0, stdout="", stderr="")

            args = types.SimpleNamespace(
                manifest=str(manifest), public_key=str(public_key), source=None
            )
            try:
                with patch.object(cli, "__file__", str(cli_file)), patch.object(
                    cli.subprocess, "run", side_effect=fake_run
                ):
                    self.assertEqual(cli.cmd_pkg_verify(args), 0)
                    self.assertEqual(cli.cmd_pkg_verify(args), 0)
            finally:
                cli.__file__ = original_file
            self.assertEqual(len([call for call in calls if "-o" in call]), 1, calls)
            self.assertEqual(len([call for call in calls if "-o" not in call]), 2, calls)
            cache = root / ".shera" / "cache" / "native"
            self.assertEqual(len(list(cache.glob("shera-pkg-verify-*"))), 1)


if __name__ == "__main__":
    unittest.main()
