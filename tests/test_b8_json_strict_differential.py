from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INVALID_JSON = {
    "trailing-comma": '{"a":1,}',
    "comment": '{"a":1} /*comment*/',
    "leading-dot-fraction": ".5",
    "trailing-dot-fraction": "1.",
    "leading-plus": "+1",
    "nan": "NaN",
    "infinity": "Infinity",
    "trailing-garbage": '{"a":1}garbage',
}


class NativeJsonStrictDifferentialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("native C compiler is required")
        cls.temp = tempfile.TemporaryDirectory(prefix="shera-b8-json-")
        cls.root = Path(cls.temp.name)
        cls.binary = cls.root / "shera-pkg-verify"
        built = subprocess.run(
            [
                compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                str(ROOT / "native/shera_pkg_verify_compat_main.c"),
                str(ROOT / "native/shera_pkg_verify.c"),
                "-o", str(cls.binary), "-ljson-c", "-lcrypto", "-lm",
            ],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if built.returncode:
            raise AssertionError(built.stdout + built.stderr)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temp"):
            cls.temp.cleanup()

    def test_canonicalize_and_verify_reject_identical_invalid_json_classes(self):
        for name, raw in INVALID_JSON.items():
            with self.subTest(invalid_class=name):
                manifest = self.root / f"{name}.json"
                manifest.write_text(raw, encoding="utf-8")

                canonicalize = subprocess.run(
                    [str(self.binary), "--canonicalize", str(manifest)],
                    capture_output=True, text=True, check=False,
                )
                verify = subprocess.run(
                    [str(self.binary), str(manifest), str(self.root / "unused-public.pem")],
                    capture_output=True, text=True, check=False,
                )

                self.assertNotEqual(
                    canonicalize.returncode, 0,
                    f"canonicalize accepted {name}: {canonicalize.stdout!r}",
                )
                self.assertNotEqual(
                    verify.returncode, 0,
                    f"verify accepted {name}: {verify.stdout!r}",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
