# Shera implementation status — compiler, verifier, runtime, and backends

Shera is in early core implementation (package/compiler version 0.3.0) governed by the canonical language contract [SHERA-SPEC v0.1.2](spec/SHERA-SPEC-v0.1.2.md). The specification version identifies the language contract; it is independent of the package/compiler implementation version.

## Compiler and front end

The installable CLI and compiler toolchain are implemented in Python 3.11+. The repository contains a UTF-8 lexer, recursive-descent parser aligned with the checked-in EBNF, AST, static checker, module loader, interpreter, DSA integration, lowering, mutation tooling, trust ledger, and CLI. The module loader resolves the entry module's bring graph, links transitive dependencies before importers, and rejects missing realms/symbols, realm/path mismatches, cycles, duplicate symbols, and ambiguous imported names. This is source-module linking, not a package manager or public registry.

## Deterministic verification (DSA)

The accepted semantic analyzer uses the Z3 C API through a narrow ctypes bridge for Bool, mathematical Int, signed Int8/16/32/64, selected List<Int> obligations, Option<Int>, Result<Int,Int>, and a bounded top-level closed-shape match fragment. The E1-A branch candidate extends this fragment for direct Text values with UTF-8 byte-sequence operations using Z3 Seq(BitVec(8)): byte length, equality/inequality, concatenation, and contains. Text nested in forms/shapes or collections is deferred to E4. Its dedicated acceptance is pending; these Text additions must not be treated as accepted until the exact-commit Runner is GREEN. Unsupported Text operations, regex, normalization, indexing, and solver timeouts remain fail-closed as UNKNOWN.

Tier 3 in the current v0.3 phase is the highest-effort Z3 tier with a 30,000 ms solver timeout (Tier 2: 5,000 ms). Tier 3 rejects UNKNOWN and only labels all-PROVEN builds verified. An independent proof-certificate checker is future research for v1.0+, not a current Tier 3 acceptance requirement. CVC5 fallback and the separate internal linear-arithmetic verifier are not implemented.

## Contracts, mutation, and module trust

The interpreter enforces runtime ask/vow guards. The mutation engine evaluates contract strength and supports mutation-gap suggestions. Strict module build flows can require transitive bring module evidence with a mutation score threshold; module ledgers bind source/spec/compiler/DSA/mutation evidence. A weak module can be PROVEN by DSA yet still be rejected by strict policy when contract mutation evidence is insufficient. This is the Packages-as-Proofs boundary: module trust is not inferred from syntax or DSA verdict alone.

## Capabilities and I/O

B1 static capability checking is CLOSED. B1-G2 runtime filesystem capability is also CLOSED for its bounded scope. stdlib/io.sx declares std.io.read_text with a FileReadCap parameter and IO effect. The CLI mints a capability scoped to the project root only for entry act main when its first parameter requests FileReadCap; downstream acts must receive it through explicit forwarding. The broker resolves paths and rejects traversal/symlink escapes, non-files, and invalid capability values. The only admitted filesystem operation is UTF-8 text reading; there is no general filesystem API, write access, or unrestricted host I/O.

## Runtime types and standard library

The checker/interpreter branch candidate validates UTF-8 Text values, counts Text.len in bytes, and implements byte-subsequence contains and byte-preserving concatenation. DSA intentionally rejects Text nested in aggregate parameters until E4. The corresponding E1-A DSA proof operations remain acceptance-pending; do not report them as closed until the designated Runner passes. No normalization, grapheme indexing, regex, or general Unicode collation is claimed. Bounded F2-C map for Option/Result is implemented and accepted in the interpreter/DSA fragment; it does not imply first-class function values, lambdas, general higher-order programming, or native aggregate lowering. The standard library remains incomplete. General networking, full filesystem operations, production concurrency, and a package/registry ecosystem are not implemented.

## Native backends

- **Shared object (.so):** implemented through native C lowering; foreign C integration is an explicit trust boundary.
- **Standalone executable (.exe):** implemented for a restricted scalar CLI ABI. The compiler emits a real main entry point, signs the executable digest in an Ed25519 manifest, and strict execution authenticates the already-open descriptor before launching through Linux /proc/self/fd. Aggregate CLI parameters/returns, foreign acts, and non-Linux portability are excluded.
- **WASM:** B3 is CLOSED for the accepted scope. build-native --target=wasm32 reuses the scalar C emitter and pinned Clang 18.1.8 to produce freestanding wasm32-unknown-unknown modules without WASI/libc. Pact failures trap. One capability-gated foreign operation, shera_host_add, is admitted through env.shera_host_call(i32,i32,i32)->i32; the opaque handle is host-minted and broker-checked. The host result remains an UNKNOWN assumption, never DSA-PROVEN. Strict exec-wasm authenticates bytes read from the same open file descriptor passed to Wasmtime. Other imports, non-empty touch effects, aggregate/F3-A2 lowering, unsupported mathematical Int ranges, WASI, and arbitrary host APIs are rejected.

## Trust and artifact integrity

Trust Ledger records source, toolchain, verification, lowering semantics, and artifact digests. Native and WASM artifacts use Ed25519-signed manifests when signed builds are requested. Strict loaders validate the manifest and exact artifact bytes before execution. A foreign host result remains an explicit assumption and is recorded as UNKNOWN when a post-import trap/vow failure occurs.

## Explicitly incomplete capabilities

Not implemented: generic user-defined types; complete ownership and borrowing/resource lifetime model; Text DSA including E1-A remains acceptance-pending; after E1-A acceptance, regex, normalization, and indexing remain outside the bounded fragment; general record-value DSA; general symbolic flow control and interprocedural contracts; aggregate native/WASM ABI; complete standard library; production concurrency; package manager/registry; broad cross-platform portability; CVC5 fallback; independent Tier-3 proof-certificate checker (v1.0+ research); end-to-end ABDR patch generation and re-verification; bootable OS/kernel. Unsupported backend or verifier constructs are rejected or return UNKNOWN rather than silently approximated.

## Reproducible checks

CI runs acceptance suites for WASM B3, B1 static/runtime capabilities, F2-C and F2-D, trust ledger, native executable, module mutation gates, and remaining compiler/test suites. Refer to [HONESTY.md](HONESTY.md) for exact gate evidence and historical failures. GREEN validates the exact commit/tree under test; it does not mean every roadmap capability is complete.
