# F3-A1 — Bounded Scalar Native Lowering

Status: implementation gate in progress. This document defines F3-A1 only.
Baseline: F3-A1 starts from main commit 7fbf400db5c53e5c0119e2ee86a7ae3fa9b8d3e2.
Package A–D and F2 remain closed. This document does not authorize F3-B/C/D or F4.

## 1. Objective and boundary

F3-A1 adds a separate native C lowering path for a deliberately small scalar subset.
The existing shera build behavior is unchanged. The future CLI entry point is
shera build-native.

The implementation must not silently translate unsupported constructs, silently
narrow mathematical integers, or remove runtime checks without a matching proof.
Unsupported acts are rejected explicitly; they are not replaced by placeholders.

F3-A1 is not a claim of compiler correctness. Differential acceptance establishes
agreement only for the named fixtures and supported input domain.

## 2. Semantic proof and native equivalence are distinct

Two independent conditions are required:

1. **Semantic proof:** the actual DSA verifies the source act and reports its verdict
   and tier. A hand-authored or fabricated proof record is not DSA evidence.
2. **Native equivalence:** the emitted C representation preserves the interpreter's
   semantics for every construct admitted by the native subset. This is established
   through explicit lowering rules, boundary tests, runtime-guard tests, and
   interpreter/native differential acceptance.

A DSA PROVEN verdict does not, by itself, establish that C lowering is correct.
Conversely, matching a few interpreter examples does not establish a contract proof.

## 3. Initial native subset

### 3.1 Types

Supported scalar types:

- Bool
- Int8, Int16, Int32, and Int64
- Int only when DSA supplies a current, identity-bound range proof establishing
  that every relevant value and intermediate expression fits signed 64-bit range.

Int is mathematical/unbounded in Shera. It must never be silently mapped to
int64_t. Missing, UNKNOWN, stale, or incomplete range evidence rejects the act.

### 3.2 Statements and expressions

Initial statement subset:

- hold
- assignment to an already-held local
- give

Supported expression subset:

- scalar literals and local/parameter identifiers
- unary negation and Boolean negation
- scalar arithmetic: +, -, *, /, %
- scalar comparisons and Boolean operators
- expression-level flow ... then ... else ..., only when its condition is Bool
  and both branches have the same supported native type and are independently
  lowerable.

The first gate excludes loops, match, iterators, List, Option, Result, forms, bonds,
foreign acts, host capabilities, and unsupported expression/statement kinds.
An unsupported construct rejects that act. It must not be skipped or stubbed.

## 4. Integer semantics

For IntN arithmetic, C signed-overflow undefined behavior is forbidden.

- Addition, subtraction, multiplication, and negation operate on the corresponding
  unsigned N-bit representation, then convert the bit pattern to the Shera signed
  two's-complement value using an explicit conversion routine.
- Signed comparisons use Shera signed interpretation.
- Division and remainder truncate toward zero.
- Division or remainder by zero raises the same deterministic runtime failure
  category as the interpreter.
- For signed MIN divided by -1, Shera's pinned interpreter behavior is MIN; the
  corresponding remainder is zero. C's undefined behavior must not be invoked.
- The lowering target must assert the required integer widths and two's-complement
  representation assumptions. A target that does not satisfy them is rejected.

For Int, signed 64-bit lowering is allowed only with a range proof for all inputs,
locals, and intermediate expressions in that act. The proof must be PROVEN and bind
the exact source hash, current DSA semantics, and current lowering semantics.

## 5. Verdict and guard policy

| DSA verdict | Native artifact | Guard behavior |
|---|---|---|
| BREACH | Never emit an artifact, under any policy. | No override is permitted. |
| UNKNOWN | May be emitted only in non-strict mode if every unresolved runtime-checkable obligation has an equivalent retained guard. Strict mode rejects. | Retain guard and record UNKNOWN in the ledger/sidecar. |
| PROVEN | May be emitted. | A guard may be elided only when source hash, DSA semantics, lowering semantics, obligation identity, verdict, and tier all match the exact build. Otherwise retain it. |

A missing or stale proof is never PROVEN. If an unresolved obligation cannot be
represented by an equivalent native runtime guard, reject the act.

## 6. Proof and lowering identity

The range-proof and guard-elision decisions bind at least:

- canonical source_files_hash;
- dsa_semantics;
- lowering_semantics;
- act and obligation identity;
- DSA verdict and tier.

The lowering semantics identifier is versioned. A semantic change to generated C,
runtime guards, or supported AST rules requires a new identifier. Proof evidence
from a different identifier is stale and cannot authorize guard removal.

The final sidecar for F3-A1 is intentionally minimal and contains:

- source_files_hash;
- per-act verdict and tier;
- lowering_semantics;
- toolchain identity and exact compiler flags.

The sidecar hash must be checked against the exact native artifact. This gate does
not claim a signed manifest, Ed25519 trust anchor, or fd-safe execution; those are
outside F3-A1.

## 7. Native build behavior

The future shera build-native command is separate from shera build and must:

1. Parse and type-check the project source set.
2. Compute the canonical source-file hash.
3. Invoke the real DSA verifier for every native act; record its actual verdict and
   tier, not a caller-supplied assertion.
4. Reject the entire native artifact if any included act is BREACH.
5. Reject acts outside the supported native subset and record the precise reason.
6. Require a valid range proof before lowering any mathematical Int.
7. Apply UNKNOWN policy exactly as specified in Section 5.
8. Emit C only for admitted acts, compile with explicit toolchain and flags, and
   write the minimal sidecar.
9. Build in a temporary directory and remove publishable outputs on any failure.

The existing shera build command and its output contract remain unchanged.

## 8. F3-A1 acceptance matrix

| ID | Class | Scenario | Required result |
|---|---|---|---|
| A1-P1 | Positive | Supported IntN straight-line scalar act | C lowering succeeds, emits a native shared object (.so), and its verified function call matches the interpreter. |
| A1-P2 | Positive | Expression-level flow with proven Bool condition and lowerable same-type branches | Correct C conditional expression; interpreter/native results agree. |
| A1-N1 | Negative | Mathematical Int without a complete DSA range proof | Act rejected; no native artifact. |
| A1-N2 | Negative | Any act/obligation has DSA verdict BREACH | No artifact under any policy. |
| A1-N3 | Negative | Unsupported type, statement, expression, foreign boundary, or unrepresentable Int | Explicit act rejection and reason in the ledger. |
| A1-X1 | Adversarial | Proof source hash, DSA semantics, or lowering semantics is stale | Proof rejected; guard is not elided. |
| A1-X2 | Adversarial | IntN MIN/MAX and wraparound arithmetic for every supported width | Native output exactly matches interpreter semantics without C signed-overflow UB. |
| A1-X3 | Adversarial | Division/remainder by zero and MIN/-1 | Same deterministic failure/result category as interpreter; no C UB. |
| A1-D1 | Differential | Same supported scalar fixtures and inputs executed by interpreter and native binary | Values and failure categories match for the recorded corpus. |

The initial unit tests lock A1-P1, A1-N1, and stale-proof rejection in A1-X1.
They do not constitute completion of the entire A1 matrix. The native output
described by this design is a shared object (.so) exporting verified functions;
it is loaded through /proc/self/fd and invoked as a verified function call. It
is not a standalone native executable with a program entry point (main()).

## 9. F3-A1 stop rule

F3-A1 is complete only when GitHub Actions runs on the exact main commit and every
acceptance item A1-P1 through A1-D1 passes. A subset of unit tests passing, a
successful C source-generation test, or a GREEN run that does not execute the
complete matrix is not F3-A1 completion.

Do not open F3-B, F3-C, F3-D, or F4 from this document. Do not modify EBNF.
Preserve all previous RED and GREEN Runner history.


## 10. File Domain Rules

The file extension is a trust-domain boundary, not a naming preference.

- `.sx` is Shera source. It is the only file type accepted by the Shera parser and by project/module source loading.
- `.c` and `.h` are hand-written native implementation files. They belong under the repository `native/` directory and may be linked only to satisfy a declared `foreign` boundary. A demo implementation uses the `<name>_impl.c` naming form.
- `.gen.c` is compiler-generated C. It is written only inside the native build output directory, is never accepted as a hand-written link source, and must never be committed.
- A directory must not contain both `<name>.sx` and `<name>.c`. The same basename in the same directory would blur the verified-source and assumed-implementation domains and is forbidden.
- `build-native` sends only `.sx` paths through Shera source loading and sends only generated `.gen.c` plus explicitly declared `native/*.c` implementation files to the C compiler. Hand-written headers remain in `native/` and are recorded as native implementation inputs.
- The native manifest and ledger record parser inputs, verified Shera sources, hand-written C sources and headers, generated C sources, and compiler input groups separately. A C implementation and its foreign `vow` remain assumptions; the `vow` is a runtime assertion after the external call, never a DSA proof.


### 10.1 Negative parser fixture invariant

The malformed parser fixture is stored as
`tests/parser/fixtures/g1_neg_syntax.sx.invalid`, outside the tracked `.sx`
source domain. The acceptance script MUST materialize a temporary file with a
`.sx` suffix before invoking `shera parse`. The malformed fixture MUST remain tracked as `.sx.invalid`, outside the
Shera-source domain. The acceptance script MUST copy/materialize it to a
temporary path whose suffix is exactly `.sx` before invoking `shera parse`.
The syntax-negative assertion MUST require the exact CLI syntax exit code
`2`; accepting any other non-zero exit would allow the file-domain gate to
make the parser test vacuous. A valid `.sx` positive control MUST pass through
the same temporary-file path and return exit code `0`.


## 11. F3-C — Authenticated native sidecar and fd-safe execution

A native build may be signed with an Ed25519 private key supplied outside the
repository through `SHERA_NATIVE_SIGNING_KEY` or `build-native --signing-key`.
The sidecar signature covers the canonical JSON payload, including:

- the SHA-256 digest for every native artifact;
- the canonical `.sx` source-set hash;
- the actual DSA verdict and tier for each act;
- DSA and lowering semantics identifiers;
- compiler identity, compiler binary digest, and exact flags;
- the hand-written native C source and header paths and hashes;
- generated-C/compiler input domain records and the act ABI metadata.

The signature envelope identifies the Ed25519 public key by its SHA-256
fingerprint. The trusted public key is supplied independently from outside the
repository through `SHERA_NATIVE_TRUST_PUBLIC_KEY` or
`exec-native --trust-key`. A key embedded in the manifest is not a trust
anchor. PKI, certificate authorities, rotation, transparency logs, and SLSA are
not part of this scope.

The native artifact is a shared object (`.so`) that exports callable native
functions. It is not a standalone executable and does not provide its own
program entry point (`main()`). The supported operation is a verified function
call into that shared object.

Strict execution opens the requested shared object once with no-follow
semantics, hashes bytes from that open descriptor, verifies the signed sidecar
against that digest and the external public key, then loads the library through
`/proc/self/fd/<fd>` while the original descriptor remains open. The verified
function is invoked from that loaded object; the original artifact pathname is
not reopened after verification. Platforms without this fd-loading mechanism
fail closed.

## 12. F3-D — Same-environment reproducibility

Native builds use sorted source paths, sorted act/symbol emission, sorted
hand-written C inputs, relative compiler input paths, pinned compiler identity,
and recorded flags. The build passes a deterministic `SOURCE_DATE_EPOCH` to
the compiler and disables non-deterministic linker build IDs.

The reproducibility claim is intentionally limited to **same-environment
reproducibility**: repeated builds with identical source bytes, relative paths,
compiler binary/toolchain, flags, and `SOURCE_DATE_EPOCH` must produce
identical artifact hashes. This is **not cross-environment reproducibility**.
Different operating systems, architectures, compiler/linker builds, system
libraries, or toolchain versions are outside the claim.
