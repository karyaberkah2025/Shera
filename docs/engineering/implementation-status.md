# Shera implementation status — compiler, verifier, runtime, and backends

Shera is in early core implementation (package/compiler version 0.3.1) governed by the canonical language contract [SHERA-SPEC v0.1.2](../../spec/SHERA-SPEC-v0.1.2.md). The specification version identifies the language contract; it is independent of the package/compiler implementation version.

## Compiler and front end

The installable CLI and compiler toolchain are implemented in Python 3.11+. The repository contains a UTF-8 lexer, recursive-descent parser aligned with the checked-in EBNF, AST, static checker, module loader, interpreter, DSA integration, lowering, mutation tooling, trust ledger, and CLI. The module loader resolves the entry module's bring graph, links transitive dependencies before importers, and rejects missing realms/symbols, realm/path mismatches, cycles, duplicate symbols, and ambiguous imported names. This is source-module linking, not a package manager or public registry.

## Shera source testing (E2-A — CLOSED)

The accepted `shera test [directory]` command reads a version-1 `suite.json` manifest and runs Shera `.sx` test programs in four modes: `run` (interpreter with active runtime pact guards and an optional expected result), `prove` (Tier 2 `PROVEN`), `breach` (`BREACH` with a concrete counterexample), and `unknown` (an explicit `UNKNOWN` expectation). It emits per-test human-readable results and a JSON report. A failed expectation returns exit 10; invalid manifests, unsafe source paths, and unlisted `.sx` files return syntax exit 2.

The default suite contains 19 cases: five golden fixtures copied byte-for-byte from the existing golden tests, E1-A Text length/equality/BREACH/UNKNOWN cases, and interpreter-vs-Z3 UTF-8 byte-length parity for ASCII, accented, emoji, CJK, and mixed strings. A separate deliberately failing Shera program is exercised as a negative control and must make the command return non-zero. The suite runner is part of the Python CLI/toolchain; this is pure-Shera test content, not a self-hosted compiler or Python-free toolchain. Python tests remain appropriate for parser, checker, CLI, signature, manifest/path-security, and runner internals.

Acceptance evidence: exact PR head `cbc9425eec82a319725001418b04b62790db7ea7` passed [Runner #511](https://github.com/karyaberkah2025/Shera/actions/runs/52710428325), **SUCCESS, 53/53 steps**. The two dedicated E2-A CI steps passed, as did the full regression suite and backend/trust acceptance. The identical Git tree was merged to `main` as `54a945ce997d28b5f1c32a146bca40bddc1a2c13` through PR #30.

## Deterministic verification (DSA)

The accepted semantic analyzer uses the Z3 C API through a narrow ctypes bridge for Bool, mathematical Int, signed Int8/16/32/64, direct UTF-8 byte-sequence Text operations, selected List<Int> obligations, Option<Int>, Result<Int,Int>, and a bounded top-level closed-shape match fragment. E1-A is CLOSED for direct Text values on commit `2f8a5ce23b20e8f328d3db64b556fd2eabe107db`, validated by [Runner #504](https://github.com/karyaberkah2025/Shera/actions/runs/52705487829): 11 dedicated Text acceptance tests and all 51 CI steps passed. Text is encoded as Z3 `Seq(BitVec(8))` with byte length, equality/inequality, concatenation, and contains. Text in forms/shapes and collections is deferred to E4. Unsupported Text operations, regex, normalization, indexing, and solver timeouts remain fail-closed as UNKNOWN; unconstrained Text counterexamples are not surfaced as BREACH until the symbolic domain excludes invalid UTF-8 sequences.

Tier 3 in the current v0.3 phase is the highest-effort Z3 tier with a 30,000 ms solver timeout (Tier 2: 5,000 ms). Tier 3 rejects UNKNOWN and only labels all-PROVEN builds verified. An independent proof-certificate checker is future research for v1.0+, not a current Tier 3 acceptance requirement. CVC5 fallback and the separate internal linear-arithmetic verifier are not implemented.

## Contracts, mutation, and module trust

The interpreter enforces runtime ask/vow guards. The mutation engine evaluates contract strength and supports mutation-gap suggestions. Strict module build flows can require transitive bring module evidence with a mutation score threshold; module ledgers bind source/spec/compiler/DSA/mutation evidence. A weak module can be PROVEN by DSA yet still be rejected by strict policy when contract mutation evidence is insufficient. This is the Packages-as-Proofs boundary: module trust is not inferred from syntax or DSA verdict alone.

## Capabilities and I/O

B1 static capability checking and B1-G2 runtime FileReadCap are CLOSED. The accepted read operation remains UTF-8 `read_text`, scoped to the project root and explicitly forwarded from entry act `main`. E1-B adds a distinct host-minted FileWriteCap and a bounded UTF-8 `write_text` operation. Static capability authorization maps FileReadCap to `fs.read_text` and FileWriteCap to `fs.write_text`, allowing both operations to share the IO effect without cross-requiring the other capability. The write broker uses no-follow directory handles, rejects traversal and symlink components/targets, permits only existing parent directories and regular-file replacement, and commits via same-directory temporary file plus atomic replace. The policy bounds writes to at most 1 MiB. The CLI injects the requested read/write capability prefix only into entry act `main`; JSON-shaped forgery and non-entry bootstrap are denied. No delete, directory-create, general filesystem, or unrestricted host I/O API is added. E1-B is CLOSED for this bounded write_text scope on commit `3eb87a031b97209e3511be218003181faca888ed`, validated by [Runner #521](https://github.com/karyaberkah2025/Shera/actions/runs/52716202565). The dedicated E1-B suite passed all 12 tests, and the full CI workflow passed.

## Runtime types and standard library

The checker/interpreter validate UTF-8 Text values, count Text.len in bytes, and implement byte-subsequence contains and byte-preserving concatenation. Direct Text DSA is accepted under E1-A; Text nested in aggregate parameters remains deferred to E4. No normalization, grapheme indexing, regex, or general Unicode collation is claimed. Bounded F2-C map for Option/Result is implemented and accepted in the interpreter/DSA fragment; it does not imply first-class function values, lambdas, general higher-order programming, or native aggregate lowering. The standard library remains incomplete. General networking, full filesystem operations, production concurrency, and a package/registry ecosystem are not implemented.

## Native backends

- **Shared object (.so):** implemented through native C lowering; foreign C integration is an explicit trust boundary.
- **Standalone executable (.exe):** implemented for a restricted scalar CLI ABI. The compiler emits a real main entry point, signs the executable digest in an Ed25519 manifest, and strict execution authenticates the already-open descriptor before launching through Linux /proc/self/fd. Aggregate CLI parameters/returns, foreign acts, and non-Linux portability are excluded.
- **WASM:** B3 is CLOSED for the accepted scope. build-native --target=wasm32 reuses the scalar C emitter and pinned Clang 18.1.8 to produce freestanding wasm32-unknown-unknown modules without WASI/libc. Pact failures trap. One capability-gated foreign operation, shera_host_add, is admitted through env.shera_host_call(i32,i32,i32)->i32; the opaque handle is host-minted and broker-checked. The host result remains an UNKNOWN assumption, never DSA-PROVEN. Strict exec-wasm authenticates bytes read from the same open file descriptor passed to Wasmtime. Other imports, non-empty touch effects, aggregate/F3-A2 lowering, unsupported mathematical Int ranges, WASI, and arbitrary host APIs are rejected.

## Trust and artifact integrity

Trust Ledger records source, toolchain, verification, lowering semantics, and artifact digests. Native and WASM artifacts use Ed25519-signed manifests when signed builds are requested. Strict loaders validate the manifest and exact artifact bytes before execution. A foreign host result remains an explicit assumption and is recorded as UNKNOWN when a post-import trap/vow failure occurs.

## Explicitly incomplete capabilities

Not implemented: generic user-defined types; complete ownership and borrowing/resource lifetime model; Text DSA for direct values is implemented and accepted under E1-A; aggregate Text DSA remains deferred to E4, while regex, normalization, and indexing remain outside the bounded fragment; general record-value DSA; general symbolic flow control and interprocedural contracts; aggregate native/WASM ABI; complete standard library; production concurrency; package manager/registry; broad cross-platform portability; CVC5 fallback; independent Tier-3 proof-certificate checker (v1.0+ research); end-to-end ABDR patch generation and re-verification; bootable OS/kernel. Unsupported backend or verifier constructs are rejected or return UNKNOWN rather than silently approximated.

## Reproducible checks

CI runs acceptance suites for WASM B3, B1 static/runtime capabilities, F2-C and F2-D, trust ledger, native executable, module mutation gates, and remaining compiler/test suites. Refer to [HONESTY.md](../../HONESTY.md) for current capability boundaries and supported acceptance scope. GREEN validates the exact commit/tree under test; it does not mean every roadmap capability is complete.
