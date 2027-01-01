from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.checker.checker import check
from src.dsa.solver import DSA_SEMANTICS
from src.interp.interpreter import Interpreter
from src.lower.lower import LOWERING_SEMANTICS, lower_native_act
from src.parser.parser import parse


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tests" / "concurrency" / "test_e2e_actor_transfer.sx"


class CooperativeActorRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")
        cls.program = parse(cls.source)
        cls.acts = {act.name: act for act in cls.program.acts}

    def _lower(self, act_name):
        return lower_native_act(
            self.acts[act_name],
            source_files_hash="a4-e2e-test-source",
            dsa_semantics=DSA_SEMANTICS,
            program=self.program,
        )

    def _compile_and_run(self, generated, wrapper):
        compiler = shutil.which("cc") or shutil.which("clang")
        if not compiler:
            self.skipTest("a C compiler is unavailable")
        executable_source = generated + "\n" + wrapper
        with tempfile.TemporaryDirectory(prefix="shera-a4-") as directory:
            root = Path(directory)
            c_file = root / "actor_transfer.c"
            executable = root / "actor_transfer"
            c_file.write_text(executable_source, encoding="utf-8")
            built = subprocess.run(
                [compiler, "-std=c11", "-O2", str(c_file), "-o", str(executable)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            completed = subprocess.run(
                [str(executable)], capture_output=True, text=True, check=False
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            return completed.stdout.strip()

    def test_parser_checker_and_interpreter_complete_scalar_actor_transfer(self):
        checked = check(self.program)
        self.assertEqual(checked.errors, [])
        self.assertEqual(Interpreter(self.program).call("main", []), 42)

    def test_native_lowering_compiles_and_executes_scalar_actor_program(self):
        generated = self._lower("main")
        self.assertIn("a4-cooperative-spsc-c-v1", generated)
        self.assertIn(LOWERING_SEMANTICS, generated)
        output = self._compile_and_run(
            generated,
            """
#include <stdio.h>
int main(void) {
    int32_t result = shera_main();
    printf("%d\\n", (int)result);
    return result == 42 ? 0 : 1;
}
""",
        )
        self.assertEqual(output, "42")

    def test_interpreter_moves_bond_into_actor_and_back_through_channel(self):
        result = Interpreter(self.program).call("main_bond", [{"fd": 17}])
        self.assertEqual(result, {"fd": 17})

    def test_native_lowering_moves_bond_into_actor_and_back_through_channel(self):
        generated = self._lower("main_bond")
        self.assertIn("shera_bond_Handle", generated)
        output = self._compile_and_run(
            generated,
            """
int main(void) {
    shera_bond_Handle original = { .fd = 17 };
    shera_bond_Handle returned = shera_main_bond(original);
    return returned.fd == 17 ? 0 : 1;
}
""",
        )
        self.assertEqual(output, "")


if __name__ == "__main__":
    unittest.main()
