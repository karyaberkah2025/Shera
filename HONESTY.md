

## E3 SSSV Phase 1 — bounded prototype (implementation in progress)

The initial Shera Secure State Validator prototype is limited to a three-field UTF-8 key/value fixture format (gold, inventory, player_name). It is not a general JSON parser and is not a production-ready ingestion service. The SaveState form and validate_state pact express non-negative gold, inventory length at most 32, and player-name UTF-8 byte length from 1 through 64. The host uses the existing FileReadCap/FileWriteCap brokers, a bounded parser behind explicit foreign bindings, per-input Z3 proof specialization, and quarantine records. Strict source authentication and build-pinned fixture hashes are distinct checks; the strict loader does not directly hash arbitrary data files. E3 Phase 1 is not CLOSED until the same-commit E2E suite and full Runner acceptance are GREEN.
