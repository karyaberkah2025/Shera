from __future__ import annotations

import contextlib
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

from src.cache.proof_cache import ProofCache
from src.checker.checker import check
from src.dsa.native_proof import verify_native_semantics
from src.parser.parser import parse
from src.ast.nodes import ActDecl, Expr, Param, Program, Stmt, TypeRef
from src.cli.main import project_files, verify_with_auto_tier, verify_with_cache


ROOT = Path(__file__).resolve().parents[1]
COMMAND = shutil.which("shera") or sys.executable


class F4HygieneTrustTests(unittest.TestCase):
    def test_a1_valid_program_passes_through_temporary_sx_path(self):
        with tempfile.TemporaryDirectory(prefix="shera-positive-sx-") as temp:
            target = Path(temp) / "valid-control.sx"
            target.write_text(
                (ROOT / "examples/hello.sx").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            command = (
                [COMMAND, "parse", str(target)]
                if COMMAND != sys.executable
                else [sys.executable, "-m", "src.cli.main", "parse", str(target)]
            )
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_h1_shera_parse_rejects_handwritten_c_without_traceback(self):
        command = (
            [COMMAND, "parse", "native/ffi_impl.c"]
            if COMMAND != sys.executable
            else [sys.executable, "-m", "src.cli.main", "parse", "native/ffi_impl.c"]
        )
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Shera parser accepts only .sx files", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_h2_repo_file_domains_and_every_sx_source_parse(self):
        listing = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
        )
        paths = [item.decode("utf-8") for item in listing.stdout.split(b"\0") if item]
        self.assertFalse([path for path in paths if path.endswith(".gen.c")])

        native_implementations = [path for path in paths if path.endswith((".c", ".h"))]
        self.assertTrue(
            all(
                path.startswith("native/") or path.startswith("third_party/json-c/")
                for path in native_implementations
            ),
            native_implementations,
        )
        # Historical snapshots preserve old syntax verbatim and are not active compiler inputs.
        sx_files = [
            Path(path) for path in paths
            if path.endswith(".sx") and "history" not in Path(path).parts
        ]
        for source in sx_files:
            with self.subTest(source=source.as_posix()):
                parse(source.read_text(encoding="utf-8"))

        sx_names = {(path.parent.as_posix(), path.stem) for path in sx_files}
        collisions = [
            path for path in native_implementations
            if path.endswith(".c")
            and (Path(path).parent.as_posix(), Path(path).stem) in sx_names
        ]
        self.assertEqual(collisions, [])

    def test_historical_snapshots_are_not_active_project_inputs(self):
        active_sources = project_files(ROOT)
        self.assertFalse(
            [path.as_posix() for path in active_sources if "history" in path.parts]
        )

    def test_h3_manifest_and_actual_compiler_inputs_preserve_file_domains(self):
        from src.cli import main as cli

        with tempfile.TemporaryDirectory(prefix="shera-f4-h3-") as temp:
            output = Path(temp) / "native-build"
            parser_inputs = []
            compiler_calls = []
            real_load_project = cli.load_project
            real_subprocess_run = cli.subprocess.run

            def record_load_project(paths=None):
                selected = list(paths) if paths is not None else None
                parser_inputs.extend(Path(item).as_posix() for item in (selected or []))
                return real_load_project(paths)

            def record_subprocess_run(command, *args, **kwargs):
                if isinstance(command, (list, tuple)) and "-shared" in command:
                    compiler_calls.append([str(item) for item in command])
                return real_subprocess_run(command, *args, **kwargs)

            stdout = io.StringIO()
            with (
                patch.object(cli, "load_project", side_effect=record_load_project),
                patch.object(cli.subprocess, "run", side_effect=record_subprocess_run),
                contextlib.redirect_stdout(stdout),
            ):
                result = cli.main([
                    "build-native", "examples/shared_object/ffi_demo.sx",
                    "--link-source", "native/ffi_impl.c",
                    "--output", str(output),
                ])

            self.assertEqual(result, 0, stdout.getvalue())
            self.assertTrue(parser_inputs)
            self.assertTrue(all(Path(item).suffix == ".sx" for item in parser_inputs))
            self.assertEqual(len(compiler_calls), 1)
            command = compiler_calls[0]
            source_args = command[command.index("-shared") + 1:command.index("-o")]
            source_args = [item for item in source_args if not item.startswith("-")]
            self.assertEqual(len(source_args), 2, command)
            self.assertTrue(source_args[0].endswith(".gen.c"), source_args)
            self.assertTrue(source_args[1].endswith("native/ffi_impl.c"), source_args)
            self.assertFalse(any(Path(item).suffix == ".sx" for item in source_args))
            self.assertNotIn("native/ffi_impl.c", parser_inputs)

            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            domains = manifest["file_domains"]
            self.assertEqual(domains["parser_inputs"], ["examples/shared_object/ffi_demo.sx"])
            self.assertEqual(
                [item["path"] for item in domains["handwritten_c_sources"]],
                ["native/ffi_impl.c"],
            )
            self.assertTrue(all(item.endswith(".gen.c") for item in domains["generated_c_sources"]))
            self.assertTrue(all(Path(item).suffix == ".sx" for item in domains["parser_inputs"]))
            actual_inputs = [
                item for group in domains["compiler_inputs"] for item in group["files"]
            ]
            self.assertFalse(any(Path(item).suffix == ".sx" for item in actual_inputs))
            self.assertTrue(any(item.endswith("native/ffi_impl.c") for item in actual_inputs), actual_inputs)
            self.assertEqual(manifest["acts"][0]["kind"], "foreign")
            self.assertEqual(manifest["acts"][0]["boundary_guards"]["status"], "ACTIVE")

    @staticmethod
    def _foreign_caller_program():
        foreign = ActDecl(
            name="external_hash",
            params=[Param("data", TypeRef("Int32"))],
            return_type=TypeRef("Int32"),
            asks=[Expr("binary", ">", [Expr("ident", "data"), Expr("number", 0)])],
            vows=[Expr("binary", ">=", [Expr("result"), Expr("number", 0)])],
            foreign="ffi_external_hash",
        )
        caller = ActDecl(
            name="safe_wrapper",
            params=[Param("data", TypeRef("Int32"))],
            return_type=TypeRef("Int32"),
            asks=[Expr("binary", ">", [Expr("ident", "data"), Expr("number", 0)])],
            vows=[Expr("binary", ">=", [Expr("result"), Expr("number", 0)])],
            body=[
                Stmt("give", expr=Expr("call", children=[
                    Expr("ident", "external_hash"), Expr("ident", "data")
                ]))
            ],
        )
        return Program("tests.f4_ffi_caller", [], acts=[foreign, caller]), caller

    def test_t1_foreign_vow_is_assumption_not_static_proof(self):
        program, foreign = self._foreign_caller_program()
        report, proof = verify_native_semantics(program, foreign, "a" * 64, tier=2)
        self.assertEqual(report.verdict, "UNKNOWN")
        self.assertIsNone(proof)

    def test_t2_caller_dependency_keeps_guards_at_tier2_and_auto(self):
        program, caller = self._foreign_caller_program()
        self.assertEqual(check(program).errors, [])

        native_report, native_proof = verify_native_semantics(
            program, caller, "b" * 64, tier=2
        )
        self.assertNotEqual(native_report.verdict, "PROVEN")
        self.assertIsNone(native_proof)

        with tempfile.TemporaryDirectory(prefix="shera-f4-t2-") as temp:
            tier2_reports, _ = verify_with_cache(
                program, tier=2, cache=ProofCache(root=Path(temp) / "tier2")
            )
            tier2 = next(item for item in tier2_reports if item["act"] == "safe_wrapper")
            self.assertEqual(tier2["verdict"], "UNKNOWN")
            self.assertEqual(tier2["guard_decision"], "retained")
            self.assertTrue(tier2["foreign_dependency"])

            auto_reports, _ = verify_with_auto_tier(
                program, cache=ProofCache(root=Path(temp) / "auto")
            )
            auto = next(item for item in auto_reports if item["act"] == "safe_wrapper")
            self.assertEqual(auto["verdict"], "UNKNOWN")
            self.assertEqual(auto["guard_decision"], "retained")
            self.assertEqual(auto["solver"], "foreign-boundary-dependency")
            self.assertTrue(all(item["guard_decision"] == "retained" for item in auto["obligations"]))

    def test_t3_strict_rejects_foreign_without_boundary_guards_and_records_assumption(self):
        from src.cli import main as cli

        with tempfile.TemporaryDirectory(prefix="shera-f4-t3-") as temp:
            root = Path(temp)
            (root / "missing_guard.sx").write_text(
                'realm tests.f4_missing_guard\n'
                'act external_hash [data ~ Int32] give Int32\n'
                '    foreign "ffi_external_hash"\n'
                '{\n}\n',
                encoding="utf-8",
            )
            previous = Path.cwd()
            os.chdir(root)
            try:
                output = io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                    result = cli.main([
                        "build-native", "missing_guard.sx",
                        "--policy", "strict", "--output", "strict-output",
                    ])
            finally:
                os.chdir(previous)
            self.assertNotEqual(result, 0)
            ledger = json.loads((root / "strict-output" / "ledger.json").read_text(encoding="utf-8"))
            rejection = ledger["rejection"]
            self.assertEqual(rejection["kind"], "foreign")
            self.assertTrue(rejection["assumption_recorded"])
            self.assertEqual(rejection["boundary_guards"]["status"], "MISSING")
            self.assertEqual(rejection["boundary_guards"]["ask"], "MISSING")
            self.assertEqual(rejection["boundary_guards"]["vow"], "MISSING")
            self.assertFalse(ledger["artifact_emitted"])
            self.assertFalse(list((root / "strict-output").glob("*.so")))


if __name__ == "__main__":
    unittest.main()
