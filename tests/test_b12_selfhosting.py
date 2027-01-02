from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from src.checker.checker import check
from src.interp.interpreter import Interpreter, RuntimeGuardError
from src.modules.loader import load_linked_project


ROOT = Path(__file__).resolve().parents[1]
COMPILER = ROOT / "examples" / "compiler" / "compiler.sx"
ADD_SOURCE = "realm bootstrap.sample\nact add[a ~ Int, b ~ Int] give Int { give a + b }"


class B12PureSheraBootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        linked = load_linked_project(COMPILER)
        cls.program = linked.program
        report = check(cls.program)
        if report.errors:
            raise AssertionError("B12 module graph must type-check: " + "; ".join(report.errors))

    def shera_compile(self, source: str) -> str:
        runtime = Interpreter(self.program)
        tokens = runtime.call("tokenize", [source])
        parsed = runtime.call("parse_program", [tokens])
        return runtime.call("lower_to_c", [parsed])

    def test_b12_shera_lexer_parser_and_lowerer_emit_compilable_c(self):
        generated = self.shera_compile(ADD_SOURCE)
        expected = (
            "#include <stdint.h>\n"
            "int64_t shera_act_add(int64_t a, int64_t b) {\n"
            "return (a + b);\n"
            "}\n"
        )
        self.assertEqual(generated, expected)
        print("B12 SHERA PIPELINE: B11 Lexer -> W2 Parser -> W3 Lowering PASS")
        print("B12 GENERATED C:")
        print(generated, end="")

        driver = (
            "#include <stdint.h>\n"
            "#include <stdio.h>\n"
            "int64_t shera_act_add(int64_t a, int64_t b);\n"
            "int main(void) { printf(\"%lld\\n\", (long long)shera_act_add(20, 22)); return 0; }\n"
        )
        with tempfile.TemporaryDirectory(prefix="shera-b12-") as tmp:
            root = Path(tmp)
            source = root / "program.c"
            main = root / "driver.c"
            binary = root / "program"
            source.write_text(generated, encoding="utf-8")
            main.write_text(driver, encoding="utf-8")
            subprocess.run(
                ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(source), str(main), "-o", str(binary)],
                check=True,
                capture_output=True,
                text=True,
            )
            output = subprocess.run(
                [str(binary)], check=True, capture_output=True, text=True
            ).stdout.strip()
        self.assertEqual(output, "42")
        print("B12 GENERATED C EXECUTION: 20 + 22 = 42 PASS")

    def test_b12_parser_rejects_unsupported_compiler_self_source(self):
        source = COMPILER.read_text(encoding="utf-8")
        runtime = Interpreter(self.program)
        tokens = runtime.call("tokenize", [source])
        with self.assertRaises(RuntimeGuardError):
            runtime.call("parse_program", [tokens])
        print(
            "B12 SELF-HOSTING LITMUS: BLOCKED (W2 grammar does not yet parse "
            "compiler.sx helper calls/control-flow; no self-hosting claim)"
        )


if __name__ == "__main__":
    unittest.main()
