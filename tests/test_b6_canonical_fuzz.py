import json
import math
import random
import struct
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from src.ledger.native_auth import canonical_native_json


class CanonicalDifferentialFuzzTests(unittest.TestCase):
    def test_seeded_numeric_and_parser_differential_under_five_seconds(self):
        started = time.monotonic()
        repo_root = Path(__file__).resolve().parents[1]
        rng = random.Random(0xB6C0FFEE)
        values = {}
        while len(values) < 512:
            value = struct.unpack(">d", rng.getrandbits(64).to_bytes(8, "big"))[0]
            if math.isfinite(value):
                values[f"n{len(values):04d}"] = value
        values.update({
            "one": 1.0, "two": 2.0, "half": 0.5, "nine_tenths": 0.9,
            "forty_two": 0.42, "integer_looking": 123.0, "negative_half": -0.5,
            "positive_zero": 0.0, "negative_zero": -0.0,
            "e15": 1e15, "e16": 1e16, "subnormal": 5e-324,
            "max": float.fromhex("0x1.fffffffffffffp+1023"),
            "null_object": None,
        })
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "shera-pkg-verify"
            compiled = subprocess.run(
                ["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                 str(repo_root / "native" / "shera_pkg_verify_compat_main.c"),
                 str(repo_root / "native" / "shera_pkg_verify.c"),
                 "-o", str(binary), "-ljson-c", "-lcrypto", "-lm"],
                cwd=repo_root, capture_output=True, text=True, timeout=4,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            source = Path(directory) / "numbers.json"
            source.write_text(json.dumps({"values": values}, allow_nan=False), encoding="utf-8")
            actual = subprocess.run(
                [str(binary), "--canonicalize", str(source)],
                check=True, capture_output=True, timeout=4,
            ).stdout.rstrip(b"\n")
            self.assertEqual(actual, canonical_native_json({"values": values}))

            # Syntax agreement: the native command accepts exactly these strict JSON texts.
            syntax = [
                ('{"a":1}', True), (' {\"a\":[1,2,3]} ', True),
                ('{"a": [true, null, "x"]}', True), ('{"a":1,}', False),
                ('{"a":01}', False), ('{"a":"\\q"}', False),
                ('{"a":1} trailing', False), ('{a:1}', False),
                ('{"a":-}', False), ('{"a":1.}', False),
                ('{"a":1e}', False), ('{"a":"\\u0061"}', True),
            ]
            for index, (raw, accepted) in enumerate(syntax):
                path = Path(directory) / f"syntax-{index}.json"
                path.write_text(raw, encoding="utf-8")
                result = subprocess.run(
                    [str(binary), "--canonicalize", str(path)],
                    capture_output=True, timeout=1,
                )
                try:
                    json.loads(raw, parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)))
                    python_accepts = True
                except (json.JSONDecodeError, ValueError):
                    python_accepts = False
                self.assertEqual(python_accepts, accepted, raw)
                self.assertEqual(result.returncode == 0, python_accepts, raw)

            # Canonical JSON permits every JSON value at the document root.
            root_values = [
                ("1.0", 1.0),
                ("null", None),
                ("true", True),
                ("false", False),
                ('"root text"', "root text"),
                ("[]", []),
                ("[null,1.0,{},[true]]", [None, 1.0, {}, [True]]),
            ]
            for index, (raw, value) in enumerate(root_values):
                path = Path(directory) / f"root-{index}.json"
                path.write_text(raw, encoding="utf-8")
                result = subprocess.run(
                    [str(binary), "--canonicalize", str(path)],
                    capture_output=True, timeout=1,
                )
                self.assertEqual(result.returncode, 0, (raw, result.stderr))
                self.assertEqual(result.stdout, canonical_native_json(value), raw)

            # Duplicate policy is separate from syntax and compares decoded keys.
            for index, raw in enumerate((
                '{"a":1,"a":2}',
                '{"a":1,"\\u0061":2}',
                '{"outer":{"a":1,"\\u0061":2}}',
            )):
                path = Path(directory) / f"duplicate-{index}.json"
                path.write_text(raw, encoding="utf-8")
                result = subprocess.run(
                    [str(binary), "--canonicalize", str(path)],
                    capture_output=True, timeout=1,
                )
                self.assertNotEqual(result.returncode, 0, raw)
        self.assertLess(time.monotonic() - started, 5.0)


if __name__ == "__main__":
    unittest.main()
