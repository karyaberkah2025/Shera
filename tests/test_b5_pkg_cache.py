import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import src.cli.main as cli


class NativePackageVerifierCacheTests(unittest.TestCase):
    def test_second_pkg_verify_call_reuses_built_standalone_binary(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build_script = root / "native" / "build.sh"
            build_script.parent.mkdir(parents=True)
            build_script.write_text("#!/bin/sh\n", encoding="utf-8")
            cli_file = root / "src" / "cli" / "main.py"
            cli_file.parent.mkdir(parents=True)
            cli_file.write_text("# module root marker\n", encoding="utf-8")
            manifest = root / "manifest.json"
            public_key = root / "public.pem"
            manifest.write_text("{}", encoding="utf-8")
            public_key.write_text("test key", encoding="utf-8")
            binary = root / ".shera" / "cache" / "shera"
            original_file = cli.__file__
            calls = []

            def fake_run(command, **kwargs):
                calls.append(command)
                if command[0] == "bash":
                    self.assertEqual(command[1], str(build_script))
                    output = Path(command[2])
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                    output.chmod(0o755)
                else:
                    self.assertEqual(command[0], str(binary))
                    self.assertEqual(command[1:3], ["pkg", "verify"])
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

            self.assertEqual(sum(call[0] == "bash" for call in calls), 1, calls)
            self.assertEqual(sum(call[0] == str(binary) for call in calls), 2, calls)
            self.assertTrue(binary.is_file())
            self.assertTrue(binary.stat().st_mode & 0o111)


if __name__ == "__main__":
    unittest.main()
