# Shera Toolchain Status

**Snapshot:** 2027-01-02

This inventory distinguishes the statically linked B7 toolchain executable from native program artifacts and from the broader Shera compiler implementation. It records implemented behavior, not the intended end-state.

## Implementation inventory

| Layer | Current implementation | Boundary |
|---|---|---|
| B7 standalone toolchain executable | `dist/shera`, statically linked Linux x86-64 binary | Supports `version`, `pkg verify`, `pkg canonicalize`, native acceptance `test`, `lex`, `expr`, and bounded declaration `parse`; not the complete compiler CLI. |
| Package trust engine | Native C verifier using vendored json-c source and OpenSSL EVP | The B7 executable links system `libcrypto.a` statically; the native trust decisions execute in C. |
| OpenSSL source | System OpenSSL development package, pinned to 3.5.5 | OpenSSL source is not vendored. `third_party/openssl/` contains only `LICENSE.txt`. |
| json-c | Source and headers vendored under `third_party/json-c` | Included in the B7 static executable. |
| General CLI and build orchestration | Python in `src/cli/main.py` | Not zero-Python. |
| Parser | Python compatibility parser; native C lexer, expression parser/AST, and SIP-1C declaration parser/AST with `shera parse` | Native top-level declarations are structured; `act` bodies remain opaque copied source spans after balanced-brace validation. Statement AST, complete grammar parity, and Python parser replacement are not claimed. |
| Type checker | Python | Not self-hosted. |
| DSA / proof solver | Python with Z3 integration | Not a native Shera implementation. |
| Lowering / code generation | Python orchestration emits C for external native compilation | Native program output does not make the compiler implementation self-hosted. |
| Native program `.exe` | Dynamically linked native executable | B8 uses section splitting, linker garbage collection, and post-link strip; SHA-256/manifest generation follows strip. |
| Native program `.so` | Dynamically linked shared object | B8 adds only linker `--strip-debug`; no section GC that could remove exported symbols. |
| WASM program artifact | Existing freestanding WASM backend | Existing `--strip-all` retained; B8 does not claim a WASM optimization. |
| Registry / downloader | Not implemented | OPEN; outside B8. |

## B7 — standalone toolchain binary

**Merge commit:** `67c995c6953adc5dca4a042ad5e1dcdec7a8dcf6` (PR #79).

**Runner #922:** [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53179472043) — run ID `53179472043`, `conclusion=success`, `head_sha=34b82f1d2c574cb7528714580086bacb127feee0`.

CI measured `dist/shera` at **6,751,568 bytes**. `file` identified a stripped ELF 64-bit x86-64 executable that is statically linked; `ldd` returned `not a dynamic executable`. The exact output and BUILD/RUNTIME dependency boundary are recorded in [standalone-binary.md](tooling/standalone-binary.md).

**Crypto dependency correction:** B7 does not vendor OpenSSL 3.0.13. `native/build.sh` resolves the host's `libcrypto.a`, requires OpenSSL **3.5.5**, and statically links that system archive. `third_party/openssl/` contains only `LICENSE.txt`; json-c source is vendored. The B7 static property applies to `dist/shera`, not to arbitrary program `.exe` or `.so` outputs.

## B8 — measured program artifact economy

**Implementation commit:** `6e0123002f6a4382b1bd52a5bc858238d8f385e6`.

**Enforcing Runner #934:** [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53260709293) — run ID `53260709293`, `conclusion=success`, `head_sha=12b14765509ac40ec475b8d70193aa86f6c24e41`.

CI compared the original F1 `max_Int` and F2 `main` fixtures under `-O2` and `-Os`. Both produced 14,376-byte optimized executables at either level; aggregate startup was faster with `-O2`, so B8 retains `-O2`. Executable sizes fell from 16,272 to 14,376 bytes (F1) and from 16,544 to 14,376 bytes (F2). WASM measurements were 294 and 323 bytes. The pinned hard gates are F1/F2 `.exe` 17,408 bytes each and F1/F2 `.wasm` 2,048 bytes each. See [artifact-budget.md](tooling/artifact-budget.md) for the full measurement table, startup averages, flag sets, and gate formula.

F2's `strict_ledger` build uses the P5 sequence: temporary project, development `shera build` to create the module ledger, then strict `build-native --exe`. The strict trust gate is unchanged. The hard CI budget step rebuilds and measures the fixtures and fails if the selected optimization changes or a pinned budget is exceeded.

## B9 — minimal Text primitives

B9 adds `byte_at[t, i]`, `slice[t, a, b]`, and `text_from_byte[v]` as additive builtins. Offsets are UTF-8 byte offsets. Interpreter and native Text results use the existing 1 MiB arena; UTF-8 validity remains a runtime arena invariant, not a DSA vow. The DSA fragment requires explicit range asks and remains fail-closed for unconstrained symbolic Text. Existing DSA/lowering/Text-lowering semantic identifiers and the B8 artifact-budget thresholds are unchanged. B10 later delivered bounded List<Int> and generic List<T> checker/interpreter accumulation; B11 now supplies a Shera-authored lexer foundation. This still does not claim a completed self-hosted compiler or complete native/WASM generic List support.

## B10 generic List<T> accumulation and B11 Shera lexer

B10's follow-up extends checker and interpreter accumulation to bounded List<T>, including List<Token>. empty_list_of[T] provides an explicit empty-list element type, and generic push[list, value] checks compatibility with T and performs recursively validated copy-on-write. The 1024-element capacity and source/alias immutability remain enforced. Native/WASM lowering remains on the original bounded List<Int> subset.

DSA deliberately remains limited to List<Int>; non-Int lists such as List<Token> return UNKNOWN with an explicit unsupported-fragment reason, and runtime pact guards remain retained. B10 generic accumulation is a bootstrap compromise, not a claim of generic static proof or native/WASM ABI support.

B11 implements the lexer algorithm in examples/compiler/lexer.sx, using Shera form Token, B9 Text byte/slice primitives, and generic List<Token> accumulation. The Python harness only invokes the Shera act and asserts its returned token values. B10 diperluas untuk mendukung akumulasi List<T> (runtime/checker), dengan DSA returning UNKNOWN untuk non-Int sebagai kompromi bootstrapping. B11 membuktikan lexer dapat ditulis murni dalam Shera.

See [B10 List building contract](rfc/list-building.md). DSA, lowering, and Text-lowering semantic identifiers and B8 artifact ceilings are unchanged.

## B12 — Shera-authored compiler substrate

B12 adds a pure-Shera recursive tagged AST, a bounded recursive-descent parser, and a C text lowerer. The supported grammar currently covers act declarations with Int parameters stored as List<Text> names, Int/Text literals, identifiers, left-associative + and - expressions, hold, and give. Source modules are examples/compiler/ast.sx, parser.sx, lowering.sx, and the compiler.sx module graph that imports them with the B11 lexer.

**Acceptance evidence:** Runner #983 for implementation head `9d0283ed2937b916be871fcf10bdd29292d27c81` completed with `conclusion=success`. Its B8 hard budget passed, the unified suite reported 673 tests / OK, and the dedicated B10, B11, and B12 gates passed. The B12 integration emitted C for a two-parameter add act, compiled it with `cc`, and executed it to return 42.

The Python harness invokes the current Shera acts through the existing bootstrap module loader/type checker/interpreter, then uses cc to compile and execute the generated C. It does not implement parsing or lowering algorithms, but those host-side bootstrap components are still Python.

**Self-hosting is NOT achieved.** The B12 parser cannot yet parse compiler.sx itself: helper calls and control-flow statements in the compiler source are outside the current parser grammar. The v1 -> compiler.sx -> v2 litmus therefore remains BLOCKED; compiler_v1/compiler_v2 were not built and their outputs were not compared. No Python-removal claim is made. The Python parser/checker/DSA/lowering/CLI remain part of the bootstrap toolchain.

AST recursive variants use `shape` (the language construct for tagged unions) and data records use `form`. Recursive DSA obligations may remain UNKNOWN; runtime guards are not elided. No DSA/lowering/Text-lowering semantic identifier is bumped and B8 budgets are unchanged.

## Path to Self-Hosting

B10 generic List<T>, B11's Shera-authored lexer, and the B12 AST/parser/lowerer are incremental foundations toward compiling Shera in Shera. B12 currently supports only a bounded bootstrap grammar. The v1 -> compiler.sx -> v2 self-hosting litmus has not passed.

**Self-hosting is not complete.** The Python parser/checker/DSA/lowering/CLI remain in the bootstrap loop. B12 does not remove Python from compilation and does not make the toolchain zero-Python. Extending the Shera parser and lowerer to parse and compile their own source is still OPEN. Recursive AST DSA obligations remain UNKNOWN with runtime guards retained.

## OPEN boundaries

- The complete compiler toolchain is **not zero-Python** and **not self-hosting**. Parser, checker, DSA/proof, lowering, and general CLI orchestration remain Python-based.
- `examples/sssv/main.sx` remains OPEN and outside executable scope because it uses Text/List, capabilities, and foreign boundaries. B8 does not force it into `--exe` support.
- No registry, downloader, or dependency resolver is implemented.
- Static `dist/shera` and dynamic program artifacts are separate deliverables with separate linking policies.

## Shera Independence Program

The single-program plan and append-only engineering history are maintained in [Shera Independence Program](engineering/independence-program.md) and [Shera Independence Engineering History](engineering/independence-history.md).

**Current status:** SIP-1A-P locks one canonical lexical contract in spec §5 and gates Python/native lexer token parity over the complete `.sx` corpus plus seeded adversarial inputs. ASCII-only identifiers and decimal digits are the specification rule; the prior Unicode acceptance was an over-acceptance defect in the Python lexer, not a C lexer defect. SIP-1A-P does not claim parser/AST parity: SIP-1B expression parsing and SIP-1C declaration parsing remain bounded native slices; act bodies remain opaque source spans with balanced braces, not statement ASTs. Type checking, DSA/proof orchestration, lowering, and general CLI remain Python-based. The B7 static executable is not evidence of self-hosting.
