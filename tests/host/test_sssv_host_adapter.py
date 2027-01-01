from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import wasmtime
except ImportError:
    wasmtime = None

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from examples.sssv_web_demo.app import handle_validate_request, make_application
from src.host.sssv_adapter import SSSVHostValidator, TrustBootError, parse_host_integer
from src.ledger.native_auth import NativeAuthenticationError
from tests.sssv_phase3.host_integer_corpus import malformed_host_integer_corpus
from tests.sssv_phase3.test_sssv_p1a_3backend_parity import PARITY_VECTORS


ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("examples/sssv_phase3/main.sx")
POLICY = Path("examples/sssv_phase3/sssv.policy")


def cli_prefix():
    command = shutil.which("shera")
    return [command] if command else [sys.executable, "-m", "src.cli.main"]


class SSSVHostAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if wasmtime is None:
            raise unittest.SkipTest("P5 requires the pinned wasmtime Python runtime")
        cls.clang = shutil.which("clang-18") or shutil.which("clang")
        if not cls.clang:
            raise unittest.SkipTest("P5 requires clang-18")

        cls.temp = tempfile.TemporaryDirectory(prefix="shera-p5-host-")
        cls.root = Path(cls.temp.name)
        cls.project = cls.root / "project"
        for relative in (
            SOURCE.as_posix(),
            "examples/sssv_phase3/strict_ledger.sx",
            POLICY.as_posix(),
            "spec/SHERA-SPEC-v0.1.2.md",
        ):
            destination = cls.project / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, destination)

        # The SSSV fixture brings strict_ledger. Build the project first so
        # the existing bring-mutation gate has its required module ledger.
        prepared = subprocess.run(
            [
                *cli_prefix(), "build",
                "--tier=2",
                "--policy=development",
                "--policy-file", POLICY.as_posix(),
            ],
            cwd=cls.project, capture_output=True, text=True, check=False,
        )
        if prepared.returncode != 0:
            raise AssertionError(
                f"SSSV project preparation failed ({prepared.returncode})\\n"
                f"stdout:\\n{prepared.stdout}\\nstderr:\\n{prepared.stderr}"
            )

        cls.key = Ed25519PrivateKey.generate()
        cls.private_key = cls.root / "sssv-private.pem"
        cls.public_key = cls.root / "sssv-public.pem"
        cls.private_key.write_bytes(cls.key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ))
        cls.public_key.write_bytes(cls.key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ))

        cls.output = cls.root / "signed-wasm"
        built = subprocess.run(
            [
                *cli_prefix(), "build-native", SOURCE.as_posix(),
                "--target", "wasm32",
                "--cc", cls.clang,
                "--tier", "2",
                "--policy", "strict",
                "--policy-file", POLICY.as_posix(),
                "--signing-key", str(cls.private_key),
                "--output", str(cls.output),
            ],
            cwd=cls.project, capture_output=True, text=True, check=False,
        )
        if built.returncode != 0:
            raise AssertionError(
                f"strict signed WASM build failed ({built.returncode})\n"
                f"stdout:\n{built.stdout}\nstderr:\n{built.stderr}"
            )

        manifest = json.loads(
            (cls.output / "manifest.json").read_text(encoding="utf-8")
        )
        entry = next(
            item for item in manifest["artifacts"]
            if item.get("kind") == "wasm-module" and item.get("act") == "main"
        )
        cls.artifact = cls.output / entry["binary"]

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "temp"):
            cls.temp.cleanup()

    def setUp(self):
        self.validator = SSSVHostValidator(
            self.artifact,
            self.public_key,
            act_name="main",
        )

    def test_malformed_host_corpus_is_rejected_before_wasm_dispatch(self):
        self.assertEqual(parse_host_integer(" 417\n"), 417)
        with patch(
            "src.host.sssv_adapter.execute_authenticated_wasm_fd",
            side_effect=AssertionError("malformed host input reached Shera"),
        ) as execute:
            corpus = malformed_host_integer_corpus()
            self.assertEqual(len(corpus), 100)
            for index, raw in enumerate(corpus):
                with self.subTest(index=index, raw=raw):
                    outcome = self.validator.validate(raw, "true")
                    self.assertEqual(outcome["status"], "REJECTED_HOST")
                    self.assertTrue(outcome["reason"])
            bad_boolean = self.validator.validate("417", "yes")
            self.assertEqual(bad_boolean["status"], "REJECTED_HOST")
            execute.assert_not_called()

    def test_parity_vectors_match_authenticated_wasm_result_tags_and_values(self):
        for balance, permitted, expected in PARITY_VECTORS:
            with self.subTest(balance=balance, permitted=permitted):
                outcome = self.validator.validate(
                    str(balance),
                    "true" if permitted else "false",
                )
                if expected[0] == "GUARD_BREACH":
                    self.assertEqual(outcome["status"], "QUARANTINED")
                    self.assertTrue(outcome["reason"])
                else:
                    self.assertEqual(outcome["status"], "VALIDATED")
                    expected_tag = "ResultOk" if expected[1] == 0 else "ResultErr"
                    self.assertEqual(
                        outcome["result"],
                        {"tag": expected_tag, "values": [expected[2]]},
                    )

    def test_tampered_signed_wasm_is_rejected_before_wasmtime_module_creation(self):
        damaged_dir = self.root / "tampered"
        shutil.copytree(self.output, damaged_dir)
        damaged_artifact = damaged_dir / self.artifact.name
        damaged = bytearray(damaged_artifact.read_bytes())
        damaged[-1] ^= 0x01
        damaged_artifact.write_bytes(damaged)

        with patch("wasmtime.Module") as module_constructor:
            # P6 moves authentication to construction: startup must fail before
            # any validator can be handed to the WSGI application.
            with self.assertRaises(TrustBootError):
                SSSVHostValidator(
                    damaged_artifact,
                    self.public_key,
                    act_name="main",
                )
            module_constructor.assert_not_called()

    def test_http_handler_maps_400_422_200_without_socket_and_commits_only_validated(self):
        initial_state = {"balance": 417}

        status, rejected, rejected_state = handle_validate_request(
            json.dumps({
                "raw_balance": "١٢٣",
                "raw_permitted": "true",
            }).encode("utf-8"),
            self.validator,
            initial_state,
        )
        self.assertEqual(int(status), 400)
        self.assertEqual(rejected["status"], "REJECTED_HOST")
        self.assertEqual(rejected_state, initial_state)
        self.assertEqual(initial_state, {"balance": 417})

        status, quarantined, quarantined_state = handle_validate_request(
            json.dumps({
                "raw_balance": "1000",
                "raw_permitted": "true",
            }).encode("utf-8"),
            self.validator,
            initial_state,
        )
        self.assertEqual(int(status), 422)
        self.assertEqual(quarantined["status"], "QUARANTINED")
        self.assertEqual(quarantined_state, initial_state)
        self.assertEqual(initial_state, {"balance": 417})

        status, validated, proposed_state = handle_validate_request(
            json.dumps({
                "raw_balance": "417",
                "raw_permitted": "true",
            }).encode("utf-8"),
            self.validator,
            initial_state,
        )
        self.assertEqual(int(status), 200)
        self.assertEqual(validated["status"], "VALIDATED")
        self.assertEqual(
            validated["result"],
            {"tag": "ResultOk", "values": [418]},
        )
        self.assertEqual(proposed_state, {"balance": 418})
        # The pure handler proposes state; it does not mutate its input mapping.
        self.assertEqual(initial_state, {"balance": 417})

    def test_wsgi_application_uses_same_http_mapping_without_network(self):
        state = {"balance": 417}
        application = make_application(self.validator, state)

        def invoke(body):
            captured = {}
            environ = {
                "REQUEST_METHOD": "POST",
                "PATH_INFO": "/validate",
                "CONTENT_LENGTH": str(len(body)),
                "wsgi.input": io.BytesIO(body),
            }

            def start_response(status, headers):
                captured["status"] = status
                captured["headers"] = headers

            response = b"".join(application(environ, start_response))
            return captured, json.loads(response.decode("utf-8"))

        captured, response = invoke(
            b'{"raw_balance":"1000","raw_permitted":"true"}'
        )
        self.assertTrue(captured["status"].startswith("422 "))
        self.assertEqual(response["status"], "QUARANTINED")
        self.assertEqual(state, {"balance": 417})

        captured, response = invoke(
            b'{"raw_balance":"417","raw_permitted":"true"}'
        )
        self.assertTrue(captured["status"].startswith("200 "))
        self.assertEqual(response["result"], {"tag": "ResultOk", "values": [418]})
        self.assertEqual(state, {"balance": 418})


if __name__ == "__main__":
    unittest.main(verbosity=2)
