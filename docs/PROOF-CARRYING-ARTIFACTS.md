# Proof-Carrying Native Artifacts

## Status and contract

P3 adds a Merkle-backed proof manifest to native and freestanding WASM artifacts. The manifest carries the evidence used to justify each native act and each transitively imported module. The existing Ed25519 signature authenticates the complete manifest; the Merkle root provides a deterministic commitment to the individual proof leaves and permits future inclusion-proof support.

Native manifest schema version is **2**. A strict loader accepts only schema v2 manifests with both \`proof_leaves\` and \`proof_root\`. Schema v1 and any manifest missing either proof field are intentionally rejected. Rebuild and re-sign older artifacts; they are not silently upgraded or treated as proven.

The implementation reuses \`src/ledger/native_auth.py\`, \`canonical_native_json\`, \`sign_native_manifest\`, and the existing \`verify_native_manifest\` choke-point. No parallel signing or serialization format is introduced.

## Canonical serialization

All proof-object serialization uses the existing \`canonical_native_json\` function:

- UTF-8 encoding;
- \`ensure_ascii=False\`;
- \`sort_keys=True\`;
- separators \`(",", ":")\` (no insignificant whitespace);
- \`allow_nan=False\`.

Every proof-object digest is SHA-256 over those canonical bytes. Hashes in the manifest are lowercase hexadecimal strings.

## Proof leaves

The producer builds the project-shaped \`audit_chain\` from the same loaded source programs used by native lowering. Act evidence is joined to the native act record by the exact \`(realm, act)\` identity; the native act record carries its realm explicitly. The producer rejects duplicate identities, missing audit records, and verdict disagreement.

### Act leaf

The canonical act proof object is:

\`\`\`json
{
  "realm": "…",
  "act": "…",
  "verdict": "PROVEN | UNKNOWN | BREACH | NOT_RUN",
  "obligation_digest": "sha256(canonical_native_json({\"obligations\": matching_act_obligations}))",
  "mutation_score": null,
  "mutation_unknown": null,
  "source_files_hash": "…",
  "dsa_semantics": "…",
  "lowering_semantics": "…"
}
\`\`\`

The actual mutation fields are copied from the matching project \`audit_chain.acts\` record; null remains null and is not interpreted as evidence of success. The obligation digest is scoped to obligations with the same realm and act. The source hash and DSA semantics come from the audit chain; lowering semantics comes from the matching native act record.

The leaf key is \`realm.act\`. Its hash is SHA-256 of the canonical act proof object.

### Transitive module leaf

Each embedded module record is a wrapper containing the complete sidecar ledger and import-chain metadata. The proof leaf hashes the **ledger sidecar payload itself**, not merely its filename and not the wrapper:

\`\`\`python
sha256(canonical_native_json(module_record["ledger"]))
\`\`\`

Its key is \`module:realm\`, where realm is read from \`module_record["ledger"]["module"]["realm"]\`. The manifest signature also covers the wrapper and import chains. The verifier checks that the audit-chain module summary agrees with the embedded module records.

## Merkle tree

The producer sorts all leaves lexicographically by their canonical key. Duplicate keys are rejected. Each manifest leaf has exactly this shape:

\`\`\`json
{"key": "realm.act", "hash": "<64 lowercase hex characters>"}
\`\`\`

The Merkle algorithm is SHA-256 over concatenated 32-byte child hashes:

1. Decode each leaf hash from hexadecimal to 32 raw bytes.
2. For each adjacent pair, compute \`SHA256(left_bytes || right_bytes)\`.
3. If a level has an odd number of nodes, duplicate its final node at that level before hashing pairs.
4. Repeat until one 32-byte root remains.
5. The root is stored as a lowercase hexadecimal string in \`proof_root\`.

For an empty leaf list, the defined root is \`SHA256(b"")\`. The leaf list and root are placed in the manifest before \`sign_native_manifest\`; the existing Ed25519 signature therefore covers both, along with the audit chain and embedded module ledgers.

## Loader verification order

\`verify_native_manifest\` is the shared authentication choke-point used by native shared-object execution, standalone executable execution, and authenticated WASM execution.

After the Ed25519 signature is verified, the verifier:

1. Requires schema version 2 and all existing manifest fields plus \`proof_root\`, \`proof_leaves\`, \`audit_chain\`, and \`module_ledgers\`.
2. Checks the audit-chain source hash against \`shera_source_files_hash\`, and its DSA semantics against the native manifest.
3. Checks that the audit-chain transitive-module summary matches the embedded module ledgers.
4. Recomputes all act and module leaves from the embedded evidence, including exact act identity and verdict agreement.
5. Requires the recomputed, canonically sorted leaf list to equal \`proof_leaves\`.
6. Recomputes the Merkle root and requires exact equality with \`proof_root\`.
7. Checks the selected binary digest against the signed artifact digest records.

Any missing field, malformed evidence, identity mismatch, leaf mismatch, root mismatch, signature failure, or binary digest mismatch raises \`NativeAuthenticationError\`. The native loader does not call \`ctypes.CDLL\`, the executable loader does not launch the binary, and the WASM loader does not instantiate \`wasmtime.Module\` until this shared verifier returns successfully.

## Security properties and boundaries

- Changing an embedded module mutation score changes its module proof leaf and invalidates the signed manifest/root relationship.
- Replaying leaves from another source build changes the act leaf because \`source_files_hash\` is part of its canonical proof object.
- Changing an act verdict or a proof leaf/root is rejected by signature verification or proof recomputation.
- A missing proof root is rejected after signature verification and before execution.
- \`UNKNOWN\` remains distinct from \`PROVEN\`; proof-carrying does not promote a verdict or relax mutation thresholds, trust budgets, or strict policy.
- The existing sidecar ledger is embedded in the signed manifest. P3 adds an explicit Merkle commitment; it does not claim that the prior Ed25519 manifest referenced sidecars only by filename.
- SSSV DSA, lowering, emitters, brokers, and fixtures are unchanged.

## Explicit OPEN items

**Per-act inclusion certificates are OPEN and are not implemented.** A verifier currently recomputes the complete proof-leaf set and Merkle root. No claim is made that a single act can yet be independently verified against the root without processing all embedded proof evidence.

Concurrency/GC/lifetime stress and broader platform portability remain outside this P3 scope. Schema-v2 native/WASM artifacts are authenticated by this manifest contract; no broader production-readiness claim is implied.

## Acceptance evidence

The P3 acceptance suite covers deterministic build roots, canonical sidecar leaf hashing, transitive mutation-evidence tampering, proof leaf/root tampering, cross-source leaf replay, and fail-closed rejection of a missing proof root before native loading. The final same-commit validation is recorded in \`HONESTY.md\` with the exact commit and Runner conclusion.
