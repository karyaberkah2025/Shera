from __future__ import annotations

import ctypes
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.dsa.native_proof import verify_native_semantics
from src.dsa.range_proof import verify_int_range
from src.dsa.solver import DSA_SEMANTICS
from src.interp.interpreter import Interpreter
from src.lower.lower import LOWERING_SEMANTICS, NativeLoweringError, lower_native_act
from src.parser.parser import parse


class F3A2NativeParityTests(unittest.TestCase):
    def compile_source(self, source, act_name, range_required=False):
        program = parse(source)
        act = next(item for item in program.acts if item.name == act_name)
        semantic_report, semantic_proof = verify_native_semantics(
            program, act, "f3-a2-test-source-hash", tier=2
        )
        self.assertEqual(semantic_report.verdict, "PROVEN", semantic_report.explanation)
        range_proof = None
        if range_required:
            range_report, range_proof = verify_int_range(
                program, act, "f3-a2-test-source-hash", tier=3
            )
            self.assertEqual(range_report.verdict, "PROVEN", range_report.explanation)
            self.assertIsNotNone(range_proof)
        generated = lower_native_act(
            act,
            source_files_hash="f3-a2-test-source-hash",
            dsa_semantics=DSA_SEMANTICS,
            range_proof=range_proof,
            semantic_proof=semantic_proof,
            elide_guards=True,
            program=program,
        )
        self.assertIn(LOWERING_SEMANTICS, generated)
        directory = tempfile.TemporaryDirectory()
        root = Path(directory.name)
        source_path = root / "parity.gen.c"
        library_path = root / "parity.so"
        source_path.write_text(generated, encoding="utf-8")
        compiler = shutil.which("cc")
        if not compiler:
            directory.cleanup()
            self.skipTest("C compiler is unavailable")
        built = subprocess.run(
            [compiler, "-std=c11", "-O2", "-fPIC", "-shared",
             str(source_path), "-o", str(library_path)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        return directory, program, act, ctypes.CDLL(str(library_path))

    def test_list_int_literal_len_index_native_matches_interpreter(self):
        source = """realm tests.f3a2.list_literal
act list_value [] give Int
    pact
        vow result == 10
{
    hold values ~ List<Int> = [4, 7, 9]
    give values[1] + values.len
}
"""
        directory, program, act, library = self.compile_source(
            source, "list_value", range_required=True
        )
        try:
            function = library.shera_list_value
            function.argtypes = []
            function.restype = ctypes.c_int64
            actual = function()
            expected = Interpreter(program).call("list_value", [])
            self.assertEqual(actual, expected)
            self.assertEqual(actual, 10)
        finally:
            directory.cleanup()

    def test_closed_shape_match_binds_payload_and_matches_interpreter(self):
        source = """realm tests.f3a2.closed_shape
shape Number { Empty, Some[value ~ Int8] }
act read [item ~ Number] give Int8
    pact
        vow result == result
{
    hold answer ~ Int8 = 0
    flow item
        | Empty -> { answer = 0 }
        | Some[value] -> { answer = value }
    give answer
}
"""
        directory, program, act, library = self.compile_source(
            source, "read", range_required=False
        )
        try:
            class SomePayload(ctypes.Structure):
                _fields_ = [("value", ctypes.c_int8)]

            class Payload(ctypes.Union):
                _fields_ = [("v0", ctypes.c_char), ("v1", SomePayload)]

            class Number(ctypes.Structure):
                _fields_ = [("tag", ctypes.c_int), ("payload", Payload)]

            function = library.shera_read
            function.argtypes = [Number]
            function.restype = ctypes.c_int8
            interpreter = Interpreter(program)
            empty = Number()
            empty.tag = 0
            some = Number()
            some.tag = 1
            some.payload.v1.value = 37
            for native_value, runtime_value in (
                (empty, {"tag": "Empty", "values": []}),
                (some, {"tag": "Some", "values": [37]}),
            ):
                self.assertEqual(
                    int(function(native_value)),
                    interpreter.call("read", [runtime_value]),
                )
        finally:
            directory.cleanup()

    def test_loop_and_option_result_map_are_explicitly_excluded(self):
        loop_source = """realm tests.f3a2.loop_excluded
act bounded [] give Int
    pact
        vow result == 3
{
    hold i = 0
    flow i < 3 {
        i = i + 1
    }
    give i
}
"""
        loop_program = parse(loop_source)
        loop_act = loop_program.acts[0]
        with self.assertRaisesRegex(NativeLoweringError, "loop lowering excluded"):
            lower_native_act(
                loop_act, source_files_hash="x", dsa_semantics=DSA_SEMANTICS,
                program=loop_program,
            )

        option_source = """realm tests.f3a2.option_excluded
act echo [value ~ Option<Int>] give Option<Int> {
    give value
}
"""
        option_program = parse(option_source)
        with self.assertRaisesRegex(NativeLoweringError, "Option/Result/map lowering excluded"):
            lower_native_act(
                option_program.acts[0], source_files_hash="x",
                dsa_semantics=DSA_SEMANTICS, program=option_program,
            )

    def test_text_payload_shape_is_rejected_not_stubbed(self):
        source = """realm tests.f3a2.text_shape_excluded
shape Message { TextValue[value ~ Text] }
act echo [message ~ Message] give Message {
    give message
}
"""
        program = parse(source)
        with self.assertRaisesRegex(NativeLoweringError, "unsupported native parameter type|payload outside"):
            lower_native_act(
                program.acts[0], source_files_hash="x",
                dsa_semantics=DSA_SEMANTICS, program=program,
            )


if __name__ == "__main__":
    unittest.main()
