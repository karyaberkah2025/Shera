# Historical Web Task Manager — provenance

- Source repository: `karyaberkah2025/Shera`
- Source commit: [7b69d3eaa1698aa9541ff6265b1860441229cd6f](https://github.com/karyaberkah2025/Shera/commit/7b69d3eaa1698aa9541ff6265b1860441229cd6f)
- Source commit date: 2026-12-28T16:01:39Z
- Source commit message: `Add first persistent interpreter-hosted Shera web application`
- Source commit signature: unsigned / not verified by GitHub
- Preservation method: original Git blob objects are referenced directly in the archive tree; no file content was regenerated or normalized.
- Byte-identity: each archived path points to the exact original blob SHA listed below. The original commit API file manifest and source tree identify these blob objects.
- Scope: archival evidence only. This directory is not imported by the active CLI, parser, runtime, or CI acceptance path.
- Historical security boundary: this implementation predates B1. The opt-in `--web` flag registered a host-function allow-list; preserve it as historical behavior, not as strict capability implementation.

## Preserved files

| Original path | Original blob SHA |
|---|---|
| `README.md` | `2ed65d47663c1a1aaaa977419a9f9691e7f3c0a4` |
| `docs/WEB_APP_VERTICAL_SLICE_AUDIT.md` | `d97e1c4807756826a87704210a9f8db07e55014c` |
| `examples/web_tasks/main.sx` | `fe92e6e67bd7c9a51d204deafa999e1befced841` |
| `src/cli/main.py` | `428593d2fb411d90018c15a4dab723fef890a6b5` |
| `src/interp/interpreter.py` | `8cdf6ab253e1f078776e1339e0d00ef96825ee94` |
| `src/runtime/web.py` | `9d1039fd4a9b39c5779c9b3da53512c2f52c6b95` |
| `stdlib/html.sx` | `3bfec82875219b76fe2ce483e17e313d61921abf` |
| `stdlib/http.sx` | `b8bc1ca57cd25f50d9df6fa1e2c6597cad4a2ff1` |
| `stdlib/tasks.sx` | `aa48e7fef42c5de94c4694f17ca48532f735bcc4` |
| `stdlib/text.sx` | `e654c01bf38f05fdb3d69c9d48e45912eb153964` |
| `tests/web/__init__.py` | `e69de29bb2d1d6434b8b29ae775ad8c2e48c5391` |
| `tests/web/test_web_runtime.py` | `801f1f19b51832d0e42c051e725c937938575c2d` |

## Interpretation

The source commit contains a Shera-authored web task-manager vertical slice and its Python host adapter/tests. All 12 files changed by that commit are preserved, including contextual README and audit-document updates. This is evidence of the historical implementation, not evidence that the old ambient-host design satisfies current B1/B3 capability constraints or that the archived app is production-ready.

Modern rebuild is deferred until current dependency gates are satisfied; it must use host-minted, explicitly passed capabilities and the current pure-Shera test-pack workflow.