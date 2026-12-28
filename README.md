# Shera v0.1.1

Shera is a semantic-contract programming language for critical logic written with AI assistance and subject to machine checking. Each `act` states a pact; the compiler either establishes the supported obligations, reports a counter-example, or returns `UNKNOWN`.

The v0.1 niche is limited to critical logic layers: validation rules, money/price mathematics, access policies, protocol state machines, and save-state integrity.

## Current toolchain

The repository contains a UTF-8 lexer, handwritten recursive-descent parser aligned with the checked-in EBNF, static checker, Z3-backed DSA fragment, structural Essence Hash, tier-aware proof cache, mutation engine, trust ledger and audit gate, SGR JSON emitter, tier lowering metadata, a tree-walking interpreter, CLI, tests, and benchmark harnesses. Implementation status and limitations are recorded in [HONESTY.md](HONESTY.md) and [IMPLEMENTATION.md](IMPLEMENTATION.md).

## CLI

```sh
shera parse examples/hello.sx
shera check examples/hello.sx
shera verify --tier=2 examples/max.sx
shera build --tier=2
shera run examples/hello.sx
shera run examples/shape_match.sx
shera mutate --suggest
shera audit --policy=production
shera sgr examples/max.sx
shera bench
```

Tier labels are explicit: Tier 1 artifacts are `unverified`; Tier 2 artifacts are `verified-partial`; Tier 3 proof certificates are not yet implemented, so the current toolchain fails closed as `UNKNOWN` instead of claiming `verified`. `UNKNOWN` is never treated as `PROVEN`. Budget bounds are runtime monitored and are labeled `RUNTIME-MONITORED`.

## Bab 28 — intended meaning

The human-readable meaning specified for the complete example is:

- “Kita bekerja di wilayah `money.pricing`.”
- “Segel dua konstanta: ambang 1000, potongan 100.”
- “Tindakan `diskon` menerima harga `x`, berjanji hasilnya tidak negatif dan tidak melebihi harga, dan bila harga di atas ambang maka hasilnya tepat harga dikurangi potongan. Tidak menyentuh dunia luar, tidak mengalokasikan memori.”
- “Tindakan `total_belanja` menjumlahkan harga setelah diskon, berjanji hasilnya tidak negatif, dengan batas langkah sebanyak jumlah item dan tanpa alokasi.”

This is an intent summary, not a claim that the entire Bab 28 source has a dedicated end-to-end acceptance fixture. The v0.1.1 grammar now includes assignment statements and comparison operators in proof/budget bounds; historical mismatches and their resolution are recorded in [CHANGELOG-SPEC.md](CHANGELOG-SPEC.md).

## Non-goals of v0.1

- Not an end-to-end verified backend.
- Not a replacement for Python, JavaScript, or Rust.
- Not a web framework or game engine.
- No Float type.
- No `forall` / `exists` quantifiers.
- No energy bounds.
- No self-hosting.
- No claim that Shera is safer or faster than Rust.
- No LLVM or native backend; v0.1 uses a tree-walking interpreter.

## Prior art and novelty

Shera adapts Hoare logic, linear/affine resource ideas, effect systems, SMT solving, content-addressed code, incremental proof caching, proof-carrying code, unsafe-surface measurement, and mutation testing. The project claim is a synthesis at the architecture, vocabulary, and integration-policy levels. Its mathematical primitives are not new, and it does not claim that no one has built comparable ideas.

## Build and test

Python 3.11+ and Z3 4.x (`libz3`) are required for static DSA. Without Z3, unsupported verification fails closed as `UNKNOWN`.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

No performance number is published here; benchmark outputs must come from `shera bench`. M2 requires independent LLM submissions. The M3 fixture is explicitly synthetic and is not evidence of real incremental rework performance.
