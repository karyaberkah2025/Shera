

## E3 SSSV Phase 1 bounded prototype

- Added the Shera Secure State Validator example with a canonical three-field key/value input format, a Shera SaveState form, and a PROVEN validator pact for gold, inventory length, and player-name UTF-8 byte length.
- Added a host bootstrap that injects only scoped FileReadCap/FileWriteCap brokers, runs a per-input Z3 proof, writes validated output only for PROVEN inputs, and quarantines BREACH/UNKNOWN or integrity-mismatched inputs.
- Added strict source-artifact verification and build-pinned fixture SHA-256 checks. The strict loader authenticates .sx source; the data fixture digest is checked separately against seals in the authenticated schema.
- Added E2E coverage for valid PROVEN output, invalid BREACH quarantine, post-build data tampering, and strict-loader rejection of post-build source tampering.
