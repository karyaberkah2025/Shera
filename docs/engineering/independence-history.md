# Shera Independence Program — Engineering History

This log is append-only. Entries record repository changes and evidence, not aspirations. A milestone is not marked complete merely because its design or documentation exists.

## 2027-01-02 — SIP-0 baseline inspection and program charter

**Status:** DOCUMENTATION BASELINE RECORDED; implementation not started.

### Repository evidence inspected

- `README.md`: identifies the project as Shera and documents Python 3.11+ / Z3 requirements for the current quick start.
- `pyproject.toml`: project script maps `shera` to `src.cli.main:main`; package dependency includes `cryptography`.
- `src/lexer/lexer.py` and `src/parser/parser.py`: lexer and recursive-descent parser are implemented in Python.
- `src/dsa/solver.py`: Z3 is loaded via Python `ctypes`; proof orchestration is Python.
- `native/build.sh`: standalone native toolchain binary is built with a host C compiler, pinned system OpenSSL 3.5.5 static archive, and system libraries.
- `docs/TOOLCHAIN-STATUS.md` and `docs/engineering/implementation-status.md`: current docs explicitly state that general compiler/CLI orchestration, parser, checker, DSA/proof, and lowering are not self-hosted.
- `docs/PROGRESS-PACKAGE-MANAGER.md`: native package-verification work does not make the overall toolchain zero-Python or self-hosting.

### Result

- Created the single-program roadmap and explicit definitions for runtime independence, compiler independence, self-hosting, and bootstrap independence.
- Established Linux x86-64 as the initial reference target, subject to architecture review.
- Established non-negotiable DSA fail-closed, semantic compatibility, differential testing, dependency inventory, and exact Runner/head-SHA evidence rules.
- Identified SIP-1 native lexer/parser foundation as the first implementation target, pending reconciliation of the current mainline and outstanding PR state.

### Evidence boundary

This entry records source inspection and planning only. No compiler, parser, runtime, verifier, CLI, standard-library, or bootstrap capability was implemented or newly tested by SIP-0. No GREEN is claimed.

### Next

Reconcile pending work with the current main branch, inventory the canonical grammar and parser/AST acceptance corpus, then propose the smallest SIP-1 native front-end slice with measurable parity gates.


## 2027-01-02 — SIP-1A native lexer first implementation slice

**Status:** IMPLEMENTED IN BRANCH; awaiting CI and differential review. Not a completed SIP-1 milestone.

### Implementation
- Added a C lexer API in `native/shera_lexer.h` and implementation in `native/shera_lexer.c`.
- Added the native `shera lex <source.sx>` command to the standalone binary entry point.
- Added native lexer unit acceptance at `native/tests/test_lexer.c`, covering keywords, token positions, comments, string tokens, invalid characters, unterminated strings, and unterminated block comments.
- Added the native lexer source to the standalone binary build and a dedicated CI step.

### Explicit compatibility boundary
- This is a first bounded ASCII-identifier lexer slice, not full parity with the Python lexer.
- The Python lexer currently uses Unicode-aware `isalpha/is alnum` behavior. This native slice accepts ASCII identifiers only; Unicode identifier parity remains OPEN.
- String token payloads preserve their escaped source bytes; Python lexer token values decode escapes. Escape-decoding parity remains OPEN.
- Native token columns count source bytes. Unicode code-point column parity remains OPEN.
- The lexer does not yet establish full source UTF-8 validation or complete grammar parity.
- No parser, checker, DSA, or self-hosted compiler capability is claimed.

### Evidence
- Implementation commit: `f98ac36b6220e9abea5ba2cbec5b225ae50e076f` (initial PR head; corrective commit pending).
- GitHub Actions Runner: #946 — FAILED in the unified acceptance pack; lexer-specific gate passed.
- Unit assertions: lexer-specific CI step passed; two downstream integration regressions identified (F3-CD manifest hash expectation and F4 C-source domain placement).
- This history entry is intentionally not marked GREEN until Runner API confirms a successful run whose `head_sha` matches the final commit.


### CI diagnosis and corrective work — 2027-01-02
- Runner #946 completed with `conclusion=failure`; the native lexer acceptance step itself passed.
- F3-CD exposed a stale assertion: adding `native/shera_lexer.h` correctly caused its digest to enter `header_hashes` and the aggregate signed `source_files_hash`. The test is being corrected to verify the aggregate hash formula and the exact lexer-header digest, rather than incorrectly requiring aggregate and Shera-source-only hashes to be identical.
- F4 hygiene exposed that a C test fixture was placed under `tests/`, outside the repository's permitted native implementation domains. The fixture is moved under `native/tests/`; the test policy itself is not weakened.
- This correction preserves the trust boundary: native headers remain included in signed provenance, and the F4 source-domain restriction remains intact.


## 2027-01-02 — SIP-1A native lexer merged and verified

**Status:** MERGED; bounded lexer slice accepted.

- PR: [#84](https://github.com/karyaberkah2025/Shera/pull/84).
- Final implementation commit before merge: `48ab1b8868803ceae2fdaba638c98a010b097e11`.
- Squash merge commit: `334cc1b735f2b8b96fe05934719a36e29c2c9da0`.
- Runner #947: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53269278473), run ID `53269278473`, `status=completed`, `conclusion=success`, matching `head_sha=48ab1b8868803ceae2fdaba638c98a010b097e11`.
- Both required jobs completed successfully. The native lexer acceptance, B8/B9 gates, unified acceptance, F3 provenance, F4 hygiene, and remaining validation steps passed.
- The corrective change retained native header provenance in the signed aggregate source hash and moved the C test fixture into `native/tests/`; F4's source-domain policy was not weakened.

### SIP-1A boundary retained
ASCII identifiers only; no decoded escape parity, full UTF-8 validation, Unicode code-point column parity, parser, checker, DSA, or self-hosted compiler is claimed.

### Next
SIP-1B native expression parser and AST for a declared subset of Shera expressions, with positive precedence/associativity cases and malformed/trailing-token negative controls. The Python parser remains the compatibility reference, not a runtime dependency for the native expression parser.


## 2027-01-02 — SIP-1B native expression parser and AST CI-verified

**Status:** MERGED; bounded native expression parser/AST accepted.

- PR: [#85](https://github.com/karyaberkah2025/Shera/pull/85).
- Final implementation head: `2186962ecf741fa649f04652b796d52a8f03346c`.
- Squash merge commit: `11857c181961ca17999484470166ad3c5d47f010`.
- Runner #956: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53271243277), run ID `53271243277`, `status=completed`, `conclusion=success`, matching `head_sha=2186962ecf741fa649f04652b796d52a8f03346c`.
- Both required jobs completed successfully; no failed steps.
- Native parser acceptance: 8 assertion groups passed, including precedence, associativity, unary operators, lists, member access, bracket calls/indexing, old-state references, malformed input, nesting-limit and 1 MiB rejection.
- Unified v0.1.1: 660 tests passed.
- B7 standalone static binary-only acceptance passed positive/negative `shera expr` cases and the 1 MiB CLI guard with Python/compiler unavailable in PATH.
- F3 authenticity, F4 hygiene, existing validation gates, and the advisory M2 archival job completed successfully.

### SIP-1B boundary retained
This is an expression parser, not a complete program parser. Declarations, statements, flow/channel constructs, match patterns, full AST/source-span parity, Unicode lexer parity, and decoded string-escape parity remain unimplemented. The Python program parser remains in place.


## 2027-01-02 — SIP-1C native program declaration parser and AST

**Status:** IMPLEMENTED IN BRANCH; awaiting native acceptance, full CI, and audit. Not a completed milestone.

### Pre-implementation contract
- Branch: `feat/sip1c-native-program-parser`, based on merged SIP-1B commit `11857c181961ca17999484470166ad3c5d47f010`.
- Canonical grammar inspected directly: `grammar/shera.ebnf`; compatibility parser and AST inspected: `src/parser/parser.py`, `src/ast/nodes.py`.
- Scope: parse the compilation unit header and top-level `realm`, `bring`, `form`, `bond`, `shape`, `seal`, and `act` declarations. Build owned native AST nodes for names, imports, generic types, record fields, shape variants, seal expressions, generic parameters, act parameters, and return types.
- Act bodies are preserved as copied source spans only after balanced-brace validation. They are deliberately not represented as statement ASTs in SIP-1C.
- CLI: `shera parse <program.sx>`; standalone native build includes the new parser.
- Resource limits: 1 MiB source, 65,536 tokens, and 256 nested type/block levels.
- Acceptance: positive and malformed declaration corpus, nested generic type and declaration AST assertions, full CI, standalone positive/negative CLI checks, and existing F3/F4 trust gates.
- Non-goals: statement/flow/match AST, semantic/type checking, full Python AST parity, Unicode lexer parity, and removal of the Python compiler path.

### Implementation
- Added `native/shera_program_parser.h/.c` and `native/tests/test_program_parser.c`.
- Added `tests/native_program_parser/run.sh` and positive/negative `.program` fixtures.
- Integrated `shera parse` into `native/shera_main.c` and `native/build.sh`.
- Added dedicated CI and binary-only standalone acceptance.

**Evidence pending:** this entry will be extended only after the final Runner API reports completed/success with a matching final branch head SHA.


### SIP-1C implementation and verification result

**Status:** IMPLEMENTED; full CI GREEN at the recorded final implementation head. PR #86 remains open pending merge authorization.

- PR: [#86](https://github.com/karyaberkah2025/Shera/pull/86).
- Final implementation commit: `142643245c2dbf26ca806022811669632e6c1616`.
- Runner #961: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53273143840), run ID `53273143840`, `status=completed`, `conclusion=success`, matching `head_sha=142643245c2dbf26ca806022811669632e6c1616`.
- Both `validate` and the non-blocking M2 archival job completed successfully; no failed steps.
- Native program parser acceptance: 10 assertion groups passed. The positive case checks realm paths containing reserved path components, selective imports, record fields, shape variants, seal expression AST, bounded generic act parameters, contract/bounds/touch/foreign metadata handling, return type, and copied act body source.
- Negative controls reject empty/missing realm, unknown top-level declaration, malformed fields/types, missing act body, malformed seal expression, unterminated act body, and source above 1 MiB.
- Unified v0.1.1 acceptance: 660 tests passed.
- Standalone static binary-only acceptance passed `shera parse examples/hello.sx` and rejected the malformed act-body fixture. Python and compiler were unavailable in the restricted PATH.
- SIP-1A, SIP-1B, F3 authenticity, F4 hygiene, all other required validation gates, and the advisory M2 job completed successfully.

### SIP-1C boundary retained
The parser constructs owned ASTs for the compilation unit and declared top-level declaration structures. Act bodies are copied as opaque source spans after balanced-brace validation; statement expressions, flow/match statements, and inner body delimiters are not parsed. The parser does not type-check, prove, lower, or claim full grammar/AST parity. Source size is capped at 1 MiB, token count at 65,536, and nested types/braces at 256.

### Next
SIP-1D: parse native act-body statements into a structured statement AST, beginning with hold/assignment/give/assumed/proof and expression statements, then add flow/loop/iter/match in a separate bounded slice with differential tests against the Python parser. Do not route build/check/verify through the native parser until the required syntax and semantic parity gates pass.


## 2027-01-02 — SIP-1A-P canonical lexical contract and differential gate

**Status:** IMPLEMENTED; acceptance is conditional on the matching-head GitHub Actions run recorded by this change.

### Locked contract — spec §5
- UTF-8 input is validated strictly; malformed UTF-8 fails closed.
- Identifiers are ASCII `[A-Za-z_][A-Za-z0-9_]*`; decimal digits are ASCII `[0-9]` only.
- Text token values are decoded. The only accepted escapes are `\\n`, `\\r`, `\\t`, `\\"`, and `\\\\`; raw LF/CR inside text is rejected.
- Token positions are 1-based and columns count Unicode code points, not UTF-8 bytes.
- Documentation comments `///` and `##`, line comments `--`, and block comments `--[[ ... ]]` are all valid and discarded.

### Implementation changes
- Python lexer now enforces ASCII identifiers and decimal digits, rejects raw newlines in text, and enforces strict UTF-8 scalar/1 MiB input bounds.
- Native C lexer validates UTF-8 before scanning, reports the invalid-UTF-8 category, counts columns by code point, decodes the five permitted text escapes before emitting `TEXT`, rejects raw LF/CR, and preserves the 1 MiB limit.
- Native TSV serialization remains lossless: decoded backslash, TAB, LF, and CR are escaped in the transport representation and can be reconstructed without ambiguity.
- CI runs the differential harness after the standalone binary build against every repository `.sx` file and 84 deterministic adversarial cases (fixed seed `0x51A1C0DE`), comparing token kind, decoded value, line, and code-point column. Rejection parity is checked for malformed input.

### Framing correction
The earlier SIP-1A history described ASCII-only identifiers as a native limitation and Unicode acceptance as a Python feature gap. That framing is corrected: **ASCII-only identifiers and ASCII decimal digits are the canonical spec rule; C was already aligned on those rules, while Python was over-accepting Unicode.** This entry does not claim complete parser/AST parity, does not route build/check/verify through native parsing, and does not advance SIP-1D.

### Evidence
The differential case count, full regression result, B8 budget result, and SIP-1A/1B/1C gate status are recorded only from the GitHub Actions run whose `head_sha` matches the final commit for this entry.


## 2027-01-02 — SIP-1A-P implementation verification evidence

- Verified implementation head: `103b6b197b16ff9a7867398a897fdd563eba8fc5`.
- Runner #965: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53276429070), run ID `53276429070`, `status=completed`, `conclusion=success`, exact matching `head_sha=103b6b197b16ff9a7867398a897fdd563eba8fc5`.
- Differential gate: 169 cases = 85 repository `.sx` files + 84 seeded adversarial cases (`0x51A1C0DE)); **0 divergences**. No existing repository `.sx` file was reported as a lexical contract violation; no fixture was changed.
- Native lexer acceptance: 8 assertion groups passed. Unified regression: 660 tests passed. The full suite's later repeated invocation also reported 660 tests passed.
- Same Runner: B8 hard gate passed (F1/F2 executable ceilings 17,408 bytes; WASM ceilings 2,048 bytes; measured executable 14,376 bytes each, WASM 294/323 bytes); SIP-1A native, SIP-1B expression parser, SIP-1C program declaration parser, and the remaining validation jobs all completed successfully.
- The runner validates the implementation commit above. A documentation-only follow-up commit is separately subjected to the same required workflow before this mission is declared complete.


## 2027-01-02 — B10 bounded List building and recursive runtime aggregates

**Status:** Implementation slice recorded; acceptance is determined by the matching-head CI run.

- Adds `empty_list[]` and `push[l, v]` for bounded `List<Int>` values with capacity 1024.
- List values are immutable by observation: interpreter append returns a fresh list; native/WASM lowering clones into bounded owned value storage before append and does not mutate source or aliases.
- Adds interpreter/native/WASM List<Int> indexing and iteration parity for the bounded subset. Native capacity and index breaches use exit code 6; WASM uses a trap.
- DSA models List<Int> length and array updates. The push-length obligation requires the explicit `ask l.len < 1024`; non-Int List instantiations remain outside the DSA fragment.
- Finite recursive form/shape values are runtime-accepted. Recursive DSA obligations return UNKNOWN and retain runtime pact guards.
- No DSA/lowering/Text-lowering semantic identifier is bumped. B8 artifact ceilings are unchanged.
- B10 is a foundation for compiler representation work; it does not claim self-hosting or complete List<T>/recursive DSA support.


## 2027-01-02 — B10 generic List<T> accumulation and B11 Shera lexer foundation

**Status:** Implementation and acceptance are determined by the matching-head CI run.

- Extends B10 checker/interpreter collection accumulation to List<T> using explicit empty_list_of[T] and element-compatible immutable push[list, value].
- Generic interpreter append recursively validates and copies the source and appended value; the 1024-element capacity and alias immutability contract remain enforced.
- DSA remains List<Int>-only. Non-Int List instantiations, including List<Token>, return UNKNOWN with an explicit unsupported-fragment explanation; ask/vow guards remain retained.
- Adds form Token and a pure-Shera lexer in examples/compiler/lexer.sx. The lexer uses B9 byte/slice operations, codepoint-based columns, flow/hold state and generic List<Token> append. The Python test is a harness only.
- Adds positive sample-token assertions, invalid numeric-identifier and unterminated-string controls, UTF-8 codepoint-column coverage, generic List<T> alias tests, and a DSA UNKNOWN/guard-retention test.
- No DSA/lowering/Text-lowering semantic identifier is bumped; B8 hard budgets remain unchanged. Native/WASM generic List lowering and full self-hosting remain OPEN.


## 2027-01-02 — B12 Shera-authored compiler substrate; self-hosting litmus blocked

**Status:** B12 W1-W3 subset accepted only when matching-head CI confirms it. Self-hosting is NOT achieved.

- Adds recursive tagged AST shapes for IntLit, TextLit, Ident, Binary, Hold, and Give, with forms for Act, Program, and parser cursor results. Act.params is List<Text>; the current parser subset accepts Int parameters.
- Adds a Shera recursive-descent parser for a deliberately bounded grammar and a Shera C text lowerer.
- Adds a compiler module graph bringing together the B11 lexer, AST, parser, and lowerer.
- Python harness code invokes Shera acts, runs cc on generated C, and executes the resulting test program; it does not implement parser or lowering logic.
- The positive integration fixture parses and lowers a two-parameter add act and verifies generated native code returns 42.
- The ultimate compiler_v1 -> compiler.sx -> compiler_v2 litmus is BLOCKED: parse_program cannot yet parse helper-call/control-flow syntax in compiler.sx. No self-hosting or Python-removal claim is made.
- No DSA/lowering/Text-lowering semantic identifier is bumped; B8 hard ceilings remain unchanged.


### B12 W1-W3 CI verification evidence

- Final implementation head: `9d0283ed2937b916be871fcf10bdd29292d27c81`.
- Runner #983: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53288287387), run ID `53288287387`, `status=completed`, `conclusion=success`, exact matching `head_sha=9d0283ed2937b916be871fcf10bdd29292d27c81`.
- Unified regression pack: 673 tests, `OK`; repeat full discovery under E6: 673 tests, `OK`.
- B8 hard gate: PASS; F1/F2 executable budgets 17,408 bytes, WASM budgets 2,048 bytes.
- Dedicated B12 gate: Shera lexer -> Shera parser -> Shera lowerer emitted C for an add act; `cc` compiled it and the generated program returned 42.
- The separate self-hosting litmus explicitly reported BLOCKED: the current parser cannot yet parse `compiler.sx` helper-call/control-flow syntax. No v1/v2 self-recompile or Python-removal claim is made.
- PR #90 remains open and unmerged at the time of this record.


## 2027-01-02 — SIP self-host core compiler: Alpine no-Python fixed point verified

**Status:** VERIFIED for the documented core subset only. This is not a claim that the complete Shera toolchain is self-hosted.

### Implementation
- Adds `selfhost/shc.sx`, a Shera-authored single-file Shera-to-C compiler, with its C bootstrap seed and minimal runtime under `native/selfhost/`.
- The normal build path inflates the deterministic committed seed, compiles stage 1, has stage 1 compile `shc.sx` to stage 2 C, compiles stage 2, then repeats to stage 3. The resulting stage-3 compiler recompiles `shc.sx` to stage-4 C; the build requires stage 3 and stage 4 to be byte-identical and verifies the committed seed is current.
- The CI independence job runs in Alpine 3.20, installs only GCC, musl headers, and gzip, asserts that neither `python` nor `python3` is available, and executes the bootstrap and behavioral/negative tests.
- A separate, non-independence audit job uses the existing Python reference interpreter to regenerate the seed and compare it byte-for-byte with the committed compressed seed. This audit does not participate in the Alpine build path.

### GitHub evidence
- PR: [#91](https://github.com/karyaberkah2025/Shera/pull/91).
- Verified implementation head: `d2f62899455b8a853a37725b173b272642fed329`.
- GitHub Actions run #3: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53311147531), run ID `53311147531`, event `pull_request`, `status=completed`, `conclusion=success`, exact matching `head_sha=d2f62899455b8a853a37725b173b272642fed329`.
- The Alpine `no-python` job passed all stages: Python absence assertion, compiler bootstrap/fixed-point check, and behavioral/negative test pack.
- The behavioral pack passed shape construction/matching, List and loop behavior, pact ask/vow guards, overflow and bounds guards, plus rejection of type mismatch, unknown name, duplicate binding, untyped hold, unsupported touch/bond/bring declarations, and unterminated blocks.
- The separate seed audit passed: the Python reference implementation regenerated `seed.c`, and the result matched the committed compressed seed after decompression.
- First-run diagnosis was corrected before acceptance: the initial runtime header uploaded to the branch was not the ZIP header and did not match the generated C ABI or musl portability requirements. The final verified head contains the exact portable runtime header from the package.

### Capability boundary
- This establishes a reproducible self-hosting fixed point for the compiler subset implemented in `selfhost/shc.sx`, not for the complete Shera language/compiler pipeline.
- The subset has no DSA/Z3 static verification and no linear-ownership checking. The C compiler, libc, minimal `shera_rt.h`, and committed C seed remain trusted bootstrap components.
- Imports, bonds/linear ownership, seals, effects/touch, generics, Option/Result, fixed-width integer families, concurrency, and FFI are explicitly unsupported and rejected. The broader Shera CLI, parser/checker/DSA/lowering/toolchain remains separate and is not replaced by this milestone.


## 2027-01-02 — SIP-6A shc multi-file bring implementation

**Status:** IMPLEMENTED IN BRANCH; pending required command execution, full CI, seed fixed-point verification, and final Runner evidence.

### Scope and compatibility contract
- Queue item: implement multi-file `bring` in the Shera-authored `selfhost/shc.sx`, with `file:line:column` diagnostics.
- Preserve `bring realm` (whole-module import) and `bring realm.{symbol}` (selective import), including transitive imports.
- Resolve ordinary realms from `realm/path.sx` and standard-library realms from `stdlib/path.sx`; require each imported source's declared realm to match its path.
- Reject missing modules, missing selected exports, duplicate/ambiguous symbols, cycles, stdin imports without a project root, unsafe paths, and unsupported declarations. Keep imports and compiler decisions in Shera; C runtime changes are limited to bounded, root-confined file access and entry-path discovery.
- Positive and negative shell acceptance cases are added to `selfhost/test.sh`; the Python suite remains a separate required regression gate.

### Evidence boundary
No GREEN or completion claim is recorded until the bootstrap seed is regenerated and reviewed, `sh selfhost/build.sh && sh selfhost/test.sh` passes, `python -m unittest discover -s tests` passes, and GitHub Actions reports success for the exact final PR head SHA.
