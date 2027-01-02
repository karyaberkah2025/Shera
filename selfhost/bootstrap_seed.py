"""One-time stage-0: run shc.sx in the Python interpreter to emit seed C.

Not part of the normal build. It lifts the interpreter's sandbox budgets
(steps, list size, text arena, per-call deep copies), which are too small
for a compiler-sized program.
"""
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import src.interp.interpreter as interp
from src.checker.checker import check
from src.parser.parser import parse


class Stage0(interp.Interpreter):
    def validate_runtime_value(self, value, type_ref, context):
        return value


def compile_with_python(source: str) -> str:
    program = parse((ROOT / "selfhost" / "shc.sx").read_text(encoding="utf-8"))
    errors = check(program).errors
    if errors:
        raise SystemExit("shc.sx rejected by reference checker:\n" + "\n".join(errors))
    interp.LIST_CAPACITY = 10**6
    runtime = Stage0(program, max_steps=10**12)
    runtime.text_arena.copy_text = lambda value: value
    return runtime.call("main", [source])


if __name__ == "__main__":
    sys.setrecursionlimit(200000)
    threading.stack_size(512 * 1024 * 1024)
    source = Path(sys.argv[1]).read_text(encoding="utf-8")
    box = []
    worker = threading.Thread(target=lambda: box.append(compile_with_python(source)))
    worker.start()
    worker.join()
    if not box:
        raise SystemExit(1)
    sys.stdout.write(box[0])
