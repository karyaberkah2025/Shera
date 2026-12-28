# Implementation choice

Shera v0.1 tooling is implemented in Python 3.11+ using the Python standard library at runtime. Python was selected for a small, auditable compiler front-end and a portable tree-walking interpreter.

The deterministic semantic analyzer uses the Z3 C API through a narrow `ctypes` bridge. This keeps the SMT engine as the source of proof verdicts while avoiding a Python-package requirement on the compiler runtime. The supported runtime library is Z3 4.x (`libz3`); the bridge fails closed to `UNKNOWN` when the library is absent or an expression is outside the encoded fragment. It does not approximate an SMT proof with random testing. CVC5 fallback and the separate internal linear-arithmetic verifier described in the specification are not implemented.

The v0.1.1 checker/interpreter support closed `shape` values, nullary and positional payload constructors, exhaustive variant matching, recursive payload binding, and arm-local immutable pattern bindings. The checker also resolves every declared type name against local declarations and enforces `List<T>`, `Option<T>`, and `Result<T,E>` generic arities; imported type resolution and generic user-defined types are not implemented. DSA does not encode shape values, so obligations involving them fail closed as `UNKNOWN`.

Current static proof support is limited to `Bool`, unbounded `Int`, and signed wrapping `Int8`/`Int16`/`Int32`/`Int64` values in the encoded expression fragment. The DSA encoder does not model lists, text, user-defined records/variants (including `shape`), full flow control, inter-realm contracts, complete effect checking, or independent Tier 3 proof-certificate checking; obligations requiring those unsupported constructs return `UNKNOWN`. The checker implements a bounded v0.1.1 `bond` ownership subset for direct move/consume, duplicate-transfer, alias/copy, use-after-move, and leak checks. Bond values are rejected when nested in forms, shapes, other bonds, or generic/container types because aggregate ownership propagation is not implemented; borrowing and complete runtime execution across foreign resource boundaries are also not complete. Unsupported DSA obligations return `UNKNOWN`. Each division or remainder operation must also have a nonzero divisor established by division-free `ask` clauses; otherwise DSA reports a divisor-precondition breach rather than relying on SMT total-division behavior.

The interpreter validates runtime arguments and return values against primitive, list, form, bond, and tagged shape types at act boundaries; invalid host-provided JSON values fail with `RuntimeGuardError`. `Option<T>` and `Result<T,E>` have syntax/type-arity recognition but no v0.1.1 runtime representation, so execution fails closed when those wrapper types are used. The test suite is discovered across parser, checker, DSA, ledger, and interpreter directories; CI currently executes 209 unit tests.

The v0.1 interpreter is intentionally not a native backend. There is no LLVM, WASM, JIT, garbage collector, or native executable backend in this release. Runtime host IO/Net integrations are not provided; foreign/effect metadata is accounted for in the trust ledger only.

The current project loader parses each .sx file independently. The parser stores bring paths on the AST, but there is no cross-realm resolver/linker that loads imported declarations or validates public exports. stdlib/io.sx is a placeholder, not an executable I/O implementation. Option<T> and Result<T,E> are recognized by the type parser/checker but intentionally fail at runtime. The current shera build command writes .shera/build/manifest.json with lowering metadata; it does not produce an executable binary or WASM module. There is no HTTP server, network stack, routing runtime, database adapter, browser binding, or end-to-end web application in v0.1.1.

Run locally:

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
shera parse examples/hello.sx
shera check examples/hello.sx
shera verify --tier=2 examples/max.sx
```

The compiler implementation language is not part of Shera source syntax. All checked-in `.sx` source fixtures use Shera syntax. `tests/golden/bond_leak.sx` is a required negative G1 fixture: the v0.1.1 grammar accepts its bond declaration and the checker rejects the program for leaking a linear resource. It is not a parser-negative fixture; the earlier note describing it as an EBNF parser mismatch is superseded by v0.1.1.
