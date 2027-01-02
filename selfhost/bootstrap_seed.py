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

    def eval_expr(self, expression, env, types=None, hint=None):
        if expression.kind == "call" and expression.children:
            target = expression.children[0]
            if target.kind == "ident" and target.value in (
                "__shc_entry_path", "__shc_file_exists", "__shc_read_file"
            ):
                name = target.value
                arity = 0 if name == "__shc_entry_path" else 1
                if len(expression.children) - 1 != arity:
                    raise RuntimeError(f"{name}: invalid bootstrap intrinsic arity")
                if name == "__shc_entry_path":
                    return ""
                path = self.eval_expr(expression.children[1], env, types, "Text")
                candidate = Path(path)
                try:
                    resolved = candidate.resolve(strict=(name == "__shc_read_file"))
                    resolved.relative_to(Path.cwd().resolve())
                    if name == "__shc_file_exists":
                        return resolved.is_file()
                    if not resolved.is_file() or resolved.stat().st_size > (1 << 20):
                        raise RuntimeError("unsafe or oversized compiler module")
                    return resolved.read_text(encoding="utf-8")
                except (OSError, ValueError) as exc:
                    if name == "__shc_file_exists":
                        return False
                    raise RuntimeError("cannot read compiler module") from exc
        return super().eval_expr(expression, env, types, hint)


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
    failures = []

    def worker_main():
        try:
            box.append(compile_with_python(source))
        except BaseException as exc:
            failures.append(exc)

    worker = threading.Thread(target=worker_main)
    worker.start()
    worker.join()
    if failures:
        raise SystemExit(f"stage-0 bootstrap failed: {failures[0]}")
    if not box:
        raise SystemExit("stage-0 bootstrap produced no output")
    sys.stdout.write(box[0])
