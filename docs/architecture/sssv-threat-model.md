# Shera Secure State Validator (SSSV) — Threat Model and Invariants

**Status:** E3 Phase 1 bounded prototype. This is not a general-purpose JSON validator or a production-ready ingestion service.

## 1. Scope and threat model

SSSV accepts one deliberately small UTF-8 key/value format:

    gold=120
    inventory=1,2,3
    player_name=Ada

The input is untrusted. The prototype treats the following as hostile:

- **Manipulation:** negative gold, oversized inventory, empty or overlong player name, and post-build edits to a pinned fixture.
- **Corruption:** invalid UTF-8, missing or duplicate fields, malformed integers, NUL/CR control characters, excessive input size, and malformed inventory tokens.
- **Injection / parser abuse:** unknown keys, duplicate keys, extra fields, non-canonical integers, oversized lists, and path traversal attempts.
- **Filesystem attacks:** symlink/path escapes and attempts to write outside the project root.

The host filesystem is not trusted as an authority. The only admitted filesystem operations are read_text under a host-minted FileReadCap and atomic write_text under a host-minted FileWriteCap. The capabilities are bootstrapped by the SSSV host and passed to the Shera entry act; no other filesystem API is registered.

The parser is intentionally bounded, not a JSON parser. It accepts exactly three fields (gold, inventory, player_name), at most 4096 UTF-8 bytes, and at most 128 inventory integers. This phase does not claim support for nested JSON, escapes, arbitrary schemas, or general untrusted document parsing.

## 2. Invariants

The Shera form SaveState declares the data shape. validate_state carries a pact whose postcondition is the exact validation predicate:

- gold >= 0
- inventory.len <= 32
- player_name.len > 0
- player_name.len <= 64

Text length is Shera's UTF-8 byte length, consistent with E1-A/E1-C. The validator body returns the same predicate as its pact, and the E3 host acceptance requires the validator pact to be PROVEN.

For each fixture, the host specializes the invariant to the parsed concrete values and asks Z3 to prove the constant obligations. A valid fixture must produce PROVEN; an invalid fixture must produce BREACH with the concrete input witness and the solver's counterexample/report attached. If the solver cannot establish either result, the input is quarantined as UNKNOWN, never accepted.

## 3. Quarantine policy

No invalid or unproven input is emitted as validated output.

- PROVEN plus a passing Shera predicate: atomically write examples/sssv/validated_save.txt.
- BREACH: atomically write <input-path>.quarantined, return exit code 4.
- UNKNOWN: atomically quarantine, return exit code 5.
- Parse, runtime, or UTF-8 failures: quarantine with the failure reason; if the text capability could not decode the input, the digest is recorded as unavailable rather than bypassing the capability to read raw bytes.

Each quarantine record contains a UTC timestamp, compiler version, input path, SHA-256 when text was safely read, input witness when parsed, status, reason, integrity decision, and Z3 counterexample/report when a proof was run.

The two sample fixture digests are pinned as seals in state_schema.sx. That schema source is covered by the strict build artifact. The strict loader authenticates the Shera source set; SSSV then compares the text read through FileReadCap with the build-pinned fixture digest. These are separate checks: the strict loader does not itself hash arbitrary data files.

## 4. Capability flow

    SSSV host bootstrap
      ├─ FilesystemReadBroker.mint()  -> FileReadCap ─┐
      └─ FilesystemWriteBroker.mint() -> FileWriteCap ├─> main.sx
                                                       ├─ read_text[FileReadCap, path]
                                                       ├─ parse bounded key/value Text
                                                       ├─ validate_state[...] (Shera pact)
                                                       └─ write_text[FileWriteCap, output/quarantine]

Both capability parameters form the required leading prefix of main. The host registry exposes only fs.read_text, fs.write_text, and the three bounded parser/proof host bindings. The parser bindings do not receive a filesystem capability and cannot open files.

## 5. Known limitations and residual risk

- Only the two build-pinned sample input paths are admitted in this phase.
- The host parser is Python code behind explicit foreign boundaries; this phase demonstrates Shera's pacts and capability flow, not a native Shera JSON parser.
- Invalid UTF-8 is rejected by the read capability. The quarantine record explicitly marks the digest unavailable because the current FileReadCap exposes UTF-8 Text, not raw bytes.
- The strict loader authenticates the compiled Shera source set. Data-file integrity is checked separately against digests sealed in the authenticated schema source.
- The prototype has no nested records, schema migration, signature verification of external save producers, streaming, or production deployment hardening.
