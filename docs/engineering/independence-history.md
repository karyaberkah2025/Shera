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

**Status:** IMPLEMENTED; final CI GREEN; PR open pending explicit merge authorization.

- PR: [#85](https://github.com/karyaberkah2025/Shera/pull/85).
- Final head commit: `87833365b333bbb2e108163b9bcebfdab6e34bb8`.
- Runner #953: [GitHub Actions](https://github.com/karyaberkah2025/Shera/actions/runs/53270415571), run ID `53270415571`, `status=completed`, `conclusion=success`, matching `head_sha=87833365b333bbb2e108163b9bcebfdab6e34bb8`.
- Both required jobs completed successfully; no failed steps.
- Native parser unit acceptance: 7 assertion groups passed, including precedence, associativity, unary operators, lists, member access, bracket calls/indexing, old-state references, malformed input, and nesting-limit rejection.
- Unified v0.1.1: 660 tests passed.
- B7 standalone static native build passed; the standalone binary-only acceptance (Python and compiler unavailable in PATH) passed positive and negative `shera expr` cases.
- F3 authenticity, F4 hygiene, all existing validation gates, and the advisory M2 archival job completed successfully.
- Parser input is capped at 1 MiB and recursive expression nesting at 256 levels. Fixtures use `.expr`, not `.sx`, so repository-wide Shera source validation remains strict.

### SIP-1B boundary retained
This is an expression parser, not a complete program parser. Declarations, statements, flow/channel constructs, match patterns, full AST/source-span parity, Unicode lexer parity, and decoded string-escape parity remain unimplemented. The Python program parser remains in place.
