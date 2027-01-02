## 2026-12-29 — B1 capability-bond semantics (specification)

- Define capability bonds as policy-registered bond types bound to an effect, an allow-listed operation set, and a host-owned filesystem root scope.
- Add the MINT RULE: capability values are host-minted and injected only into the entry act; source-level construction is rejected.
- Add the READ-USE RULE: repeated forwarding of the same capability parameter is non-moving, while local aliasing, assignment, aggregate storage, and return remain forbidden. Non-capability bonds retain strict linear semantics.
- Specify fail-closed policy validation, E-CAP-001 for missing required IO capability, E-CAP-002 for source forgery, canonical path/symlink containment, and runtime guard exit category 6.
- No EBNF or foreign-act syntax changes. This is a specification revision; implementation and CLI acceptance remain pending.

## 2026-12-29 — v0.2 Phase 1 bounded DX stabilization

- Resmikan strict-policy Rejection Ledger dengan status `POLICY_REJECTED`, failure reasons, candidate artifact digest, non-executable flags, dan SHA3-256 integrity checksum. Rejected build tidak menghasilkan artifact atau manifest baru.
- Tambahkan `shera verify --format=text` untuk ringkasan PROVEN/BREACH/UNKNOWN; JSON tetap default. Strict build rejection JSON menyertakan summary dan diagnostic-ledger path.
- Tambahkan bounded closed-shape DoorState transition-decision example dan negative Tier 2 fixture untuk Locked + unlock.
- Tidak ada perubahan EBNF, inti DSA solver, atau semantik Paket A-D.

## 2026-12-29 — Paket D: Proof-Carrying Trust Ledger (implementation in progress)

Introduces canonical SHA-256 binding between the JSON lowering artifact and trust ledger, a strict policy file, per-obligation audit records, per-act mutation scores, source-file SHA-256 validation, and a strict execution gate. Hash binding is an integrity mechanism, not external signature authentication. Package completion requires CI unit and loader integration acceptance.

## 2026-12-29 — Paket C: fail-closed loop verification

- Added a bounded DSA fragment for one top-level `flow` loop per act. A loop invariant must be the first statement in the loop body as `proof { assert ... }`.
- The invariant path separately checks initiation from entry preconditions, preservation under the invariant and loop guard, and the postcondition under the invariant plus loop-exit condition.
- The invariant result is explicitly **partial correctness**; termination is not proved by the invariant checks.
- The fallback accepts only statically determined literal-counter loops with an `Int` counter and a constant step, and only when the exact trip count is at most eight. Its manifest label is `BOUNDED=N`; this is exact bounded execution, not an unbounded invariant proof.
- Unsupported or ambiguous control flow remains `UNKNOWN`. The EBNF is unchanged. Dedicated acceptance tests and CI evidence are required before claiming Package C complete.

## 2026-12-28 — v0.1.2: automatic bug detection and engineering-evidence separation

- Published `spec/SHERA-SPEC-v0.1.2.md` as the canonical specification, superseding v0.1.1 for new design and implementation work. The v0.1.1 document remains immutable historical specification.
- Added ABDR: Detect, Explain, Propose Repair, and Re-verify. Defined tier semantics, fail-closed verdicts, counterexample replay, repair safety, negative controls, and M6 Repair Validation Rate.
- Corrected the Tier 1 reporting rule: runtime guards mean GUARDED/UNVERIFIED, never PROVEN. Tier 3 remains UNKNOWN until independent proof-certificate checking exists; a longer solver timeout alone is not exhaustive proof.
- Added the owner's diskon/diskon_broken example as a positive/negative acceptance pair. The ABDR end-to-end pipeline remains DESIGN until implementation and dedicated acceptance pass.
- Added a system-capability ledger to record OS and ABDR implementation status without treating design as evidence.
- No claim is made that ABDR has been fully implemented or that the current toolchain supports the planned `shera diagnose` / `shera repair` commands.

## 2026-12-28 — clarify Shera's language identity and v0.1 scope

- Corrected Bab 1.1: Shera is a new programming language designed to be easy to understand and learn for both humans and AI, under the four requirements easy, fast, very safe, and lightweight. Pact and deterministic verification are safety mechanisms within the language, not the language's sole purpose.
- Reframed Bab 1.3: critical-logic domains are the initial v0.1 implementation priorities and test domains, not a permanent DSL niche or ceiling on Shera's language vision.
- Clarified the v0.1 non-goal: Shera does not yet claim to replace Python, JavaScript, or Rust; comparative capability/performance claims require equivalent reproducible benchmarks.
- This is a correction of project identity/scope wording to match the owner's stated vision. It does not silently add language syntax or claim new implementation capabilities.

## 2026-12-29 — retire the web-app/task-manager detour

- Removed the task-manager application, web runtime, app-specific standard-library modules, browser tests, app audit, and web-only CLI/CI setup at the owner's direction.
- Preserved general-purpose realm linking and the explicit host-capability boundary because they are language/runtime mechanisms, not task-manager features.
- Restored the specification's growth path away from a web-app acceptance target. The long-term OS/kernel objective is a design goal; no OS implementation or bootable artifact is claimed.

## 2026-12-29 — make tier selection affect interpreter execution and lowering

- Added `shera run --tier=1|2|3`: Tier 1 executes with runtime pact guards; Tier 2 runs supported Z3 checks before execution and blocks BREACH; Tier 3 fails closed unless proof obligations are certified.
- Added per-tier solver budgets (Tier 2: 5 seconds; Tier 3: 30 seconds). A longer timeout is only a search budget, never an exhaustive proof or certificate.
- Lowering guard entries now contain the actual ask/vow expressions. Only Tier 2 `PROVEN` obligations may omit guards; Tier 3 cannot be labeled verified without an independent certificate checker.
- Added tier behavior tests for positive and negative controls, runtime guard replay, CLI output/exit codes, and lowering behavior.

# Changelog — Shera Specification

## 2026-12-28 — canonical specification reference integrity

- Confirmed `spec/SHERA-SPEC-v0.1.1.md` is the sole live canonical specification; `spec/SHERA-SPEC-v0.1.0.md` returns not found and remains only in Git history.
- Corrected the v0.1.1 document's internal repository-tree path, example ledger spec_version, and end marker, which still referred to v0.1.0.
- No language semantics, grammar, scope, or acceptance requirements were changed.

`spec/SHERA-SPEC-v0.1.1.md` is the sole canonical contract. The superseded v0.1.0 file was removed from the live `spec/` directory on 2026-12-28; its contents remain recoverable from Git history. `grammar/shera.ebnf` is copied exactly from Bab 6 of v0.1.1.

## 2026-12-26 — implementation audit (no scope change)

- Recorded a grammar/specification mismatch without silently extending the EBNF: Bab 8.3 shows a top-level `bond FileHandle { ... }` declaration, but Bab 6 `top_decl` does not include a bond declaration. The required `bond_leak.sx` fixture therefore gets a parser error; mechanical affine/linear checking cannot be implemented without a spec correction.
- Recorded a second grammar/specification mismatch: Bab 11 and Bab 28 use assignment statements (`i = i + 1`, `total = total + ...`), but Bab 6 `stmt` / expression grammar has no assignment production. The Bab 28 example cannot pass the current parser as written.
- Recorded that “public act” is described in Bab 9, but the grammar has no explicit visibility/export declaration. The implementation does not invent one.
- Recorded a third grammar mismatch: Bab 13 and Bab 28 use `steps <= ...` in `proof bounds`, while Bab 6 `bound` accepts only `ident = expr`; no alternate comparison production was added.
- `bring std.result` is used in the examples although `result` is tokenized as a keyword/special pact name rather than a plain identifier. The parser accepts `result` contextually only as an import-path segment to keep the documented standard-library import parseable; other grammar productions remain unchanged.
- These are compatibility blockers for the affected examples/semantics, not approved changes to the specification. Resolving them requires an explicit specification revision and updated golden tests under Bab 26.
- M1 scoring was corrected so an act with zero generated mutants has no score (`null`) and cannot inflate the aggregate.
- M3 now edits and reparses actual `.sx` source fixtures, then runs all 200 acts through the real tier-aware proof cache; it is still a controlled benchmark fixture rather than production workload evidence.
- M5 independently inventories trust events by kind across parseable example, stdlib, golden, and ledger fixture sources. Unparseable `bond_leak.sx` is listed as excluded rather than silently ignored.
- DSA now checks that every `/` and `%` divisor is nonzero under division-free `ask` clauses before relying on SMT arithmetic; an unchecked divisor returns `BREACH` with a zero-divisor counter-example. The regression is included in the M4 planted-bug harness.
- DSA returns `UNKNOWN` for bodies containing statements outside its single-direct-`give` encoding; it no longer skips preceding `hold` statements and risks certifying a body it did not model.
- The checker requires a wildcard arm before a match with block-returning arms can establish total return coverage; a partial match no longer satisfies the one-return-on-all-paths rule.
- Packaged `bench*` modules so the installed `shera bench` console entry point can import the SheraBench scorer outside an in-tree Python invocation.


## 2026-12-26 — SHERA v0.1.1: revisi kontrak grammar

- Menerbitkan `spec/SHERA-SPEC-v0.1.1.md` sebagai kontrak kanonik baru; v0.1.0 dipertahankan tanpa perubahan sebagai rekaman historis.
- Menambahkan `bond_decl` ke `top_decl` dan menetapkan aturan linear: konsumsi tepat sekali, move melalui argumen/return, serta larangan alias/use-after-move/leak pada jalur keluar.
- Menambahkan `assign_stmt`; hanya binding local yang dideklarasikan oleh `hold` mutable. Parameter, seal, dan binding lain immutable. Assignment wajib mempertahankan tipe.
- Memperluas operator proof/budget bounds menjadi `=`, `<`, `<=`, `>`, `>=` dan menetapkan disambiguasi block opener pada posisi flow statement.
- Perubahan dokumen mengotorisasi implementasi parser/checker/interpreter; **tidak** menyatakan fitur runtime sudah selesai atau G1 sudah lulus.

## 2026-12-26 — klarifikasi semantik bond v0.1.1

- Menyelesaikan kontradiksi internal Bab 8.3: transfer kepemilikan antar-act melalui argumen dan return bertipe `bond` adalah bagian dari v0.1.1, konsisten dengan aturan linear yang dinyatakan pada paragraf utama.
- Borrowing/peminjaman tanpa transfer kepemilikan tetap ditunda ke v0.2.
- Klarifikasi ini tidak menyatakan implementasi runtime atau pemeriksaan linear sudah tersedia/lulus; statusnya tetap menunggu implementasi dan regression tests.

## 2026-12-26 — G1 acceptance v0.1.1

- Mengganti blocker G1 statis yang merujuk kontradiksi v0.1.0 dengan acceptance checks terhadap kontrak v0.1.1: bond transfer valid, bond leak ditolak checker, assignment valid, dan bounds comparison valid.
- Memperbarui cache key dan build manifest ke spec version `0.1.1`.
- Runner #29 meluluskan 56 unit tests dan keseluruhan CI validation. G1 PASS; G4/M2 tetap INCOMPLETE, sehingga release keseluruhan tetap BLOCKED.


## 2026-12-26 — G2 DSA semantic integrity

- DSA public entry points now require successful type checking before attempting SMT verification. Whole-program and cached verification validate once; invalid source returns `UNKNOWN` and is rejected before cache lookup.
- Foreign acts are external trust boundaries: DSA returns `UNKNOWN` rather than proving the declaration body, and cached verdicts are bypassed for foreign acts.
- Proof-cache keys now include `dsa_semantics=g2-integrity-1` to invalidate verdicts produced under the previous verifier semantics.
- Checker rejects parameter/seal name collisions and duplicate seal declarations. SMT translation does not let a seal constant override a parameter binding.
- Added adversarial DSA fixtures and an exact-verdict G2 gate in `shera bench` and CI.
- Runner #36: 63 unit tests passed; G2 PASS; M4 planted-bug corpus 4/4 (100%). G4/M2 remains INCOMPLETE; release remains BLOCKED.


## 2026-12-26 — G3 incremental verification & trust integrity

- Proof-cache identity now includes a deterministic SHA3-256 fingerprint per act: realm, `bring` references, type declarations, seals, and that act's alpha-normalized semantics. Source locations and alpha-renamed parameter/local identifiers do not change the fingerprint; unrelated act-body edits do not invalidate this act's cache.
- This is deliberately conservative whole-program invalidation. Imported dependency file contents are not fingerprinted because the current parser/CLI does not resolve external modules; only their declared references are captured.
- Trust ledger schema v2 adds a SHA3-256 integrity checksum over its semantic payload. Audit fails closed for unsupported/legacy schemas, missing metadata, checksum mismatches, and malformed ledger structures.
- The checksum detects edits that are not accompanied by a recomputed digest; it is not a signature, MAC, or authenticity proof. A separate trust anchor is still required against a writer able to recompute the digest.
- Added G3 regression coverage for context invalidation, stable source locations, cache separation across realms, and ledger tampering/legacy/malformed data.

### Runner evidence — G3

- GitHub Actions #52 (`51962647660`) on tested head `c541ef12ff3b2430e6cb70eff7bf09462fd405ea`: SUCCESS; 75 full-suite tests and 12 dedicated G3 tests passed.
- M3 measured 1% rework for 2/200 changed acts and 3% rework for 6/200 changed acts; both below the 5% target. G3 acceptance passed. G4/M2 remains incomplete and release remains blocked.


## 2026-12-26 — G4 independent evidence protocol

- Replaced M2's arbitrary `baseline_rate` input with a structured evidence bundle using protocol `sherabench-m2-v1`.
- Require at least three distinct provider/model/version identities, collection metadata, prompt hash, raw-response evidence URI, complete task answers, and an exact task-set digest.
- Require a measured comparator with system/version, method, evaluator, timestamp, correct/total counts, evidence URI, and the identical protocol/task-set digest.
- Reject incomplete or non-comparable evidence; M2 passes only when aggregate independently collected model submissions strictly outperform the measured comparator.
- Added eight G4 protocol tests, a dedicated CI acceptance step, and collection/reproduction documentation.
- No model submissions or baseline results were fabricated. Until independent collection is performed, M2 remains NOT_RUN, G4 remains INCOMPLETE, and release remains BLOCKED.

### Runner evidence — G4 protocol

- GitHub Actions #58 (51963676345) on head 0d901b67a49316a84e1d6a369851ead8ff68b55b: SUCCESS; 86 full-suite tests and 11 G4-specific tests passed; all CI stages and artifact upload succeeded.
- M2 remains NOT_RUN because no independently collected model submissions or measured comparator were supplied. G4 remains INCOMPLETE and release remains BLOCKED.


## 2026-12-27 — Audit follow-up: reconcile historical grammar notes

The first section dated 2026-12-26 records mismatches found against an earlier specification snapshot. It must not be read as the current v0.1.1 state: the current `grammar/shera.ebnf` and parser now include `bond_decl`, `assign_stmt`, and comparison operators (`=`, `<`, `<=`, `>`, `>=`) for proof/budget bounds. The corresponding v0.1.1 implementation and G1 acceptance evidence supersede those earlier parser-blocker statements.

In particular, `tests/golden/bond_leak.sx` is expected to parse and then fail the checker because ownership is not consumed on every exit path. The unresolved public/export visibility declaration and the contextual handling of `result` in import paths remain separate specification/design questions; this correction does not claim they are solved.


## 2026-12-28 — implementasi semantik shape dan flow matching

- Menutup gap v0.1.1 pada pencocokan pola: nama varian nullary kini dibedakan dari binding generik berdasarkan tipe `shape` scrutinee.
- Menambahkan konstruksi nilai varian nullary (`Paid`) dan ber-payload (`Rejected[...]`) pada ekspresi yang sudah didukung grammar postfix.
- Checker kini memvalidasi nama varian, arity dan tipe payload, scope/immutability binding, arm duplikat, serta exhaustiveness untuk `shape` tertutup.
- Interpreter kini mencocokkan payload secara rekursif dan menolak match runtime tanpa arm yang cocok.
- Memperbaiki propagasi assignment dari arm `match` dan iterasi koleksi ke binding luar, tanpa membocorkan binding lokal arm/iterasi.
- Nama constructor varian dijaga unik terhadap type declaration, `act`, `seal`, parameter, local `hold`, dan pattern binding untuk mencegah ambiguitas resolusi identifier.
- Form declaration/literal kini menolak field duplikat dan literal yang menghilangkan field wajib.
- Checker menolak embedding `bond` dalam aggregate atau generic/container type yang belum bisa dianalisis oleh direct-binding ownership checker.
- Checker kini menolak nama tipe tak terdefinisi, generic user-defined yang belum didukung, serta arity `List`/`Option`/`Result` yang salah.
- Tidak ada perubahan EBNF; sintaks konstruksi memakai produksi postfix call yang sudah ada.

## 2026-12-28 — specification cleanup and audit reconciliation

- Removed `spec/SHERA-SPEC-v0.1.md` from the live specification directory. `spec/SHERA-SPEC-v0.1.1.md` is retained as the single current contract; the removed snapshot remains available through Git history.
- Clarified the existing parser rule for dotted realm/import paths: the first component is an identifier, while subsequent components may be identifiers or the reserved path components `result` and `bond`. This documents existing parser behavior; it does not introduce a new parser feature.
- Clarified that visibility/export syntax does not exist in v0.1.1, so public/private act classification and export-based `touch` enforcement remain unresolved design work.
- Clarified actual solver availability: Z3 4.x via C API is implemented; CVC5 fallback, the lightweight internal verifier, and independent Tier-3 proof-certificate checking are not implemented.
- Corrected the v0.2 roadmap description: v0.1.1 includes move/consume bond ownership checks; borrowing remains deferred.
- Reconciled implementation documentation with the implemented bond-checker subset and added regression coverage for reserved dotted-path components and the single-canonical-spec rule.
- Updated current benchmark status from Runner #126: M1 86.67% (PASS), M3 1%/3% fixture rework (PASS), M4 4/4 (PASS), M5 15/15 trust events with zero skipped files/mismatches (PASS). Official M2 remains NOT_RUN; G4 remains INCOMPLETE; release remains BLOCKED.
- Updated the DeepSeek M2-002 note to use the exact counterexample emitted in Runner #126. The original response remains immutable and failed; the corrected form is only an engineering control.

Historical audit notes above remain as dated records and are superseded where the subsequent v0.1.1 revision or later Runner evidence explicitly resolves them.


## 2026-12-29 — Tier 3 practical completion policy

- Removed the Tier 3 downgrade that converted Z3 `PROVEN` into `UNKNOWN` solely because an independent proof-certificate checker is not implemented.
- Tier 3 now accepts solver `PROVEN` for the supported DSA fragment; preserves `BREACH` with counterexample; and preserves `UNKNOWN` for timeout/unsupported/undecided results.
- Enforced fail-closed Tier 3 CLI behavior: verify/build/run reject any non-`PROVEN` result with a non-zero exit code. Tier 3 lowering labels an artifact `verified` and removes guards only for `PROVEN`; UNKNOWN retains guards and is labeled `unknown`.
- Added tests for the 30-second timeout budget and timeout-to-UNKNOWN behavior, Tier 3 positive proof, counterexample breach, and CLI verify/build/run rejection of UNKNOWN.
- Updated the v0.1.2 Tier semantics and HONESTY.md. Independent certificate checking is future research for v1.0+, not a v0.1/v0.2 blocker.


## 2026-12-29 — reconcile Tier 3 acceptance tests with practical semantics

- Replaced two obsolete tests that expected Tier 3 to downgrade successful Z3 proofs to `UNKNOWN`; the positive fixtures now require `PROVEN` and the 30-second budget.
- Aligned the spec-contract test with the repository's actual single live specification file (v0.1.2); v0.1.1 remains in Git history.
- Preserved the explicit Tier 1 guarded/unverified label rule in the v0.1.2 Tier chapter.


## 2026-12-29 — single canonical specification and Tier 3 truthfulness

- Kept `spec/SHERA-SPEC-v0.1.2.md` as the only active specification in the top-level `spec/` directory.
- Moved the immutable v0.1.1 snapshot to `spec/archive/SHERA-SPEC-v0.1.1.md`; it remains historical evidence and is not a second active contract.
- Updated the spec-contract test to enforce one active canonical document and the presence of the historical archive.
- Corrected the README Tier 3 description to match the implemented policy: supported Z3 `PROVEN` is accepted, `BREACH` preserves its counterexample, and timeout/unsupported/undecided outcomes remain `UNKNOWN` and fail closed. This is bounded solver verification, not exhaustive mathematical certification.


## 2026-12-29 — correct stale Tier 3 paragraph in v0.1.2

- Reconciled §16.5 with the implemented Tier 3 policy and §30: supported Z3 `PROVEN` is accepted; counterexamples remain `BREACH`; timeout, unsupported, and undecided obligations remain `UNKNOWN` and fail closed.
- Clarified that independent proof-certificate checking is future v1.0+ research, not a v0.1/v0.2 Tier 3 prerequisite. This is bounded solver verification, not exhaustive mathematical certainty.
- Added a spec-contract regression assertion to prevent the obsolete statement from returning.


## 2026-12-29 — v0.1.2 A–D specification and source consistency binding

- Extended canonical specification Chapters 11, 15, 16, and 18 with the A–D contracts; Chapter 30 (ABDR) remains unchanged.
- Defined VIR as the JSON lowering audit representation for v0.1.x, not a native executable.
- Added canonical source_files_hash over participating .sx paths and content hashes; strict loader recomputes and validates it before execution.
- Ledger records artifact_hash and compiler_version alongside the source aggregate commitment.
- Added adversarial CLI integration coverage for source mutation while old artifact/ledger bytes remain unchanged.
- Documented the integrity mechanism's non-PKI and non-reproducible-build limits in HONESTY.md.

## 2026-12-29 — B2-G1 native bring mutation parity

- Applied the transitive bring mutation-evidence gate to `build-native --policy=strict` before compiler invocation or native output creation.
- Added the native two-phase workflow: development builds materialize real mutation-engine module sidecars; strict native builds re-run mutation analysis and reject missing, stale, tampered, unresolved, or below-threshold imported-module evidence.
- Bound imported module snapshots and import chains into native `manifest.json` and `ledger.json`; the Ed25519 manifest signature covers these snapshots when signing is enabled.
- Included resolved transitive module source files in the native source aggregate, including selected-entry builds.
- Native development outputs are labelled `verified-partial`, never `verified`.
- Tightened automatic-tier development build labelling: even when all obligations are PROVEN, a development-profile build is `verified-partial`; the `verified` label is reserved for the strict profile. This prevents the build label from overstating the profile's guarantees.
- Recorded remaining native debts: strict builds currently re-run mutation evidence for every dependency without a cache, and per-act mutation-threshold enforcement for native root acts is not yet at parity with `evaluate_policy`. The latter must be addressed before a public package registry.


## 2026-12-29 — B1 capability authority and read-use contract

- Specified policy-registered capability bonds as host-minted values injected only at the entry-act boundary; missing required authority is E-CAP-001 and source-level construction is rejected with E-CAP-002.
- Defined read-use as non-moving direct argument passing for the same registered capability type, while aliasing, assignment, storage, and return remain forbidden.
- Bound capability types to one effect, operation allow-list, and scope in host policy; unregistered bonds retain the v0.1.2 strict linear semantics.
- Specified host-broker path canonicalization and runtime scope-violation exit code 6. No EBNF changes.


## 2027-01-01 — v0.2.0 draft: safe concurrency semantics

- Added `spec/drafts/SHERA-SPEC-v0.2.0-draft.md` as a proposed normative extension over canonical v0.1.2; v0.1.2 remains canonical until explicit review and promotion.
- Audited and quoted the existing `bond`, `touch`, and `realm` contracts before extending them. Clarified that current `bond` checks are sequential ownership checks, `touch` is effect declaration/propagation, and `realm` is a verification boundary—not an actor or runtime memory sandbox.
- Specified proposed `spawn [realm]`, `channel<T>`, FIFO `send`/awaitable `receive`, `await`, and `flow async` semantics; direct bond capture is forbidden and cross-actor bond transfer is channel-only.
- Added flow-sensitive ownership obligations, structured task lifetime, cooperative cancellation with bond cleanup, scheduler-owned host event resumption, FFI restrictions, deterministic event-trace semantics, deadlock/performance limits, EBNF delta, and explicit OPEN items.
- Specification-only: no product code, tests, or CI workflow changes. No concurrency implementation or data-race-freedom claim is made.


## 2027-01-01 — Runner #787 RED preserved (spec-draft placement)

- Exact tested commit: `08b194073fc09022a7b44d480440ebf14430b950`; [Runner #787](https://github.com/karyaberkah2025/Shera/actions/runs/53123285378) failed the full regression step after `Ran 618 tests` with one failure.
- Raw failure: `test_exactly_one_current_canonical_spec_is_declared` found both `SHERA-SPEC-v0.1.2.md` and `SHERA-SPEC-v0.2.0-draft.md` in the top-level `spec/` directory. The repository contract requires exactly one canonical spec at that location.
- Diagnosis: the draft was placed at the canonical-spec root despite being marked draft. Correction: relocate it to `spec/drafts/`; keep v0.1.2 as the sole top-level canonical spec. No product code, test, or CI changes are authorized by this correction.
- RED evidence is retained; the corrected run must validate the exact corrected commit independently.


## 2027-01-02 — v0.1.2 §5 lexical contract clarification

Clarified the existing canonical §5 without creating a second specification: strict UTF-8 validation; ASCII identifier and decimal-digit classes; the five permitted Text escapes and decoded token values; rejection of raw LF/CR inside Text; 1-based Unicode-code-point columns; and the four accepted comment forms (`///`, `##`, `--`, `--[[ ... ]]`). Both Python and native C lexer implementations are required to conform and are checked by a differential CI gate.
