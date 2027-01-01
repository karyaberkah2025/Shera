# Shera Package Manifest Specification

**Status:** B1 design contract  
**Schema:** Shera.pkg.json, schema_version: 1  
**Scope:** local manifest identity and trust-budget verification only. No registry, download, dependency resolution, or network transport is defined here.

## 1. Security contract

A package is accepted for a policy-governed build only after its manifest has been authenticated with a trusted Ed25519 public key and its proof/mutation evidence satisfies the active trust budget. A manifest is not proof merely because it exists or carries a signature-shaped string.

The verification order is fail-closed:

1. Parse the manifest as UTF-8 JSON and reject duplicate keys, non-finite numbers, unknown schema versions, missing fields, and wrong field types.
2. Authenticate the signature against an out-of-band trusted Ed25519 key. The trust key must not be taken from the package being verified.
3. Validate the schema and canonical package identity.
4. Enforce mutation and obligation budgets.
5. Permit package build only after every preceding stage succeeds.

A policy rejection must happen before package build output is emitted. Registry/download and dependency-fetch behavior are explicitly out of scope.

## 2. Canonical manifest

The schema-v1 manifest contains exactly these top-level fields:

    {
      "schema_version": 1,
      "name": "acme.safe-math",
      "version": "1.2.3",
      "source_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "mutation_score": 0.90,
      "mutation_unknown_count": 0,
      "obligations_summary": {
        "total": 3,
        "by_verdict": {
          "PROVEN": 3,
          "UNKNOWN": 0,
          "BREACH": 0,
          "NOT_RUN": 0
        },
        "realms": [
          {
            "realm": "acme.safe_math",
            "by_verdict": {
              "PROVEN": 3,
              "UNKNOWN": 0,
              "BREACH": 0,
              "NOT_RUN": 0
            }
          }
        ]
      },
      "signature": {
        "algorithm": "Ed25519",
        "key_id": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        "value": "<base64-encoded 64-byte Ed25519 signature>"
      }
    }

| Field | Contract |
|---|---|
| schema_version | Integer 1; other versions fail closed. |
| name | Lowercase dotted package identifier. Each segment contains lowercase ASCII letters, digits, or hyphens and cannot begin/end with a hyphen. |
| version | Semantic Versioning 2.0.0 string. |
| source_hash | Lowercase SHA-256 digest of the canonical package source map. |
| mutation_score | Finite JSON number in [0, 1]; no NaN or infinity. |
| mutation_unknown_count | Non-negative integer counting mutation outcomes that remain UNKNOWN. |
| obligations_summary | Complete aggregate and per-realm DSA verdict counts. Every count is a non-negative integer. |
| signature | Ed25519 envelope with algorithm, key_id, and canonical base64 value. |

The schema is closed: schema-v1 manifests with missing or additional top-level fields are rejected. Verdict-count objects contain exactly PROVEN, UNKNOWN, BREACH, and NOT_RUN. The sum of the four aggregate counts must equal total; the per-realm sums must exactly equal the aggregate counts. Duplicate realm entries are rejected.

## 3. Source hash

The package source map is a sorted mapping from normalized, package-relative POSIX paths to each source file's lowercase SHA-256 digest. Absolute paths, parent traversal (..), duplicate normalized paths, and non-.sx source entries are rejected.

source_hash is:

    SHA256(SheraCanonicalJSON(sorted_path_to_file_sha256_map))

The source hash is a content identity, not a claim that a downloaded archive or an external registry has already been checked. The package manager must recompute it from the local source tree before trusting or building that tree.

## 4. Canonical JSON and Ed25519

The signature covers the complete manifest object with only the signature member removed. The canonical byte representation reuses Shera's existing native-manifest contract:

- UTF-8 output, with Unicode characters emitted directly (ensure_ascii=False);
- object keys sorted lexicographically;
- no insignificant whitespace ((",", ":") separators);
- non-finite numeric values forbidden (allow_nan=False).

The Ed25519 envelope is:

- algorithm: exactly Ed25519;
- key_id: lowercase SHA-256 of the 32-byte raw public key;
- value: canonical RFC 4648 base64 encoding of the 64-byte signature.

The public key is an external trust anchor. A package cannot authorize itself by embedding a new public key. Signature authentication precedes policy evaluation; a structurally valid envelope is not equivalent to a valid signature.

## 5. Trust policy

A policy has these fields:

    {
      "min_mutation_score": 0.80,
      "critical_realms": ["acme.core", "acme.auth"],
      "allow_unknown": false,
      "max_mutation_unknown_count": 0
    }

- min_mutation_score is a finite number in [0, 1].
- critical_realms is a unique array of realm roots. A realm is critical when it equals a configured root or is nested below it (root.child).
- allow_unknown defaults to false. It only relaxes the UNKNOWN verdict gate for critical realms; it never accepts BREACH or NOT_RUN.
- max_mutation_unknown_count is optional. When present, it caps the manifest's mutation UNKNOWN count.

The package is rejected when any of the following is true:

1. mutation_score < min_mutation_score;
2. a critical realm contains UNKNOWN obligations and allow_unknown == false;
3. a critical realm contains any NOT_RUN obligation;
4. any realm contains a BREACH obligation;
5. an optional mutation-UNKNOWN cap is exceeded;
6. any manifest/policy shape, count, identity, or digest field is malformed or inconsistent.

The required critical-UNKNOWN rule is literal: UNKNOWN in a critical realm raises TrustBudgetError unless the policy explicitly sets allow_unknown: true. BREACH is never waived. NOT_RUN is never treated as a proof.

## 6. Mutation score definition

The score uses the Shera mutation engine's qualified outcomes:

    mutation_score = killed / (killed + survived_spec_gap)

Equivalent mutants are excluded from the denominator; UNKNOWN mutants are recorded separately in mutation_unknown_count. A missing denominator is not silently converted into a perfect score: the producer must reject an undefined score or emit a schema-invalid manifest.

## 7. Implementation boundary in B1

src/ledger/package_trust.py is the dependency-free reference policy gate. It validates the package identity, summary consistency, Ed25519 envelope shape, and trust-budget rules. Its precondition is that the caller has already authenticated the Ed25519 signature against an external trusted key. It does not claim to perform cryptographic verification itself.

The repository already has Ed25519 authentication for native artifact manifests in src/ledger/native_auth.py; B1 does not silently repurpose its native-artifact schema as a package schema. The package-specific manifest/signature integration and the shera pkg verify CLI/build choke-point remain separate implementation work. Until that integration exists, this document and reference function do not claim that every shera build is already package-gated.

## 8. Scope exclusions

B1 does not add a registry, HTTP client, package download, remote dependency resolution, package publishing, or a package archive format. It does not modify the DSA solver, proof semantics, mutation engine, parser, or checker.
