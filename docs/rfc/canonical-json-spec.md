# Shera Canonical JSON Contract

**Status:** implementation contract for signed native package manifests.

## Authority and byte contract

The Python producer `canonical_native_json` in `src/ledger/native_auth.py` is the authoritative producer. Its bytes are exactly the UTF-8 encoding of:

```python
json.dumps(value, ensure_ascii=False, sort_keys=True,
           separators=(",", ":"), allow_nan=False).encode("utf-8")
```

The native C implementation is a verifier and must reproduce those bytes exactly. It must not define a competing serialization profile. Object keys are sorted lexicographically by their decoded UTF-8 strings; arrays retain order; strings use JSON escaping with non-ASCII characters emitted as raw UTF-8; separators contain no spaces. NaN and infinities are rejected. The signature member is excluded from the signed payload.

Python's float formatting is part of this contract. In particular, integer JSON tokens and floating-point values are distinct: `1` and `1.0` have different canonical bytes. The C implementation preserves integer tokens through json-c's integer path and formats doubles using shortest-roundtrip decimal digits with Python's notation boundary: scientific notation when the decimal-point position is at most -4 or greater than 16. Positive and negative zero are emitted as `0.0` and `-0.0`.

## Required byte vectors

The following are literal value-to-token vectors emitted by the Python producer:

| Python value | Canonical token |
|---|---|
| `1.0` | `1.0` |
| `2.0` | `2.0` |
| `0.5` | `0.5` |
| `0.0` | `0.0` |
| `-0.0` | `-0.0` |
| `100.0` | `100.0` |
| `123.0` | `123.0` |
| `0.9` | `0.9` |
| `1e15` | `1000000000000000.0` |
| `1e16` | `1e+16` |
| `1e-6` | `1e-06` |
| smallest positive subnormal (`5e-324`) | `5e-324` |
| `sys.float_info.max` | `1.7976931348623157e+308` |
| `None` (JSON null) | `null` |

The corpus places JSON null in both an object member and an array element, including nested containers. The expected file stores the complete canonical UTF-8 bytes; its adjacent SHA-256 file verifies the byte sequence.\n\nThe conformance corpus under `tests/fixtures/canonical_json/` is the executable source of expected full-object bytes and SHA-256 digests. It includes numeric edge classes, escaping, Unicode, nested containers, and key-order permutations. Python and native tests compare byte-for-byte, not parsed-object equivalence.

## Failure policy

A non-finite number, unsupported value, invalid UTF-8, duplicate decoded object key, serialization failure, or inability to produce a round-tripping decimal representation fails closed. A mismatch between producer and verifier is a release-blocking defect; tests must not be weakened to accommodate a mismatch.

## Signature collision invariant

The canonical payload for integer `1` is `{"value":1}`; the canonical payload for floating-point `1.0` is `{"value":1.0}`. They must have different bytes and SHA-256 digests. An Ed25519 signature over either payload must not authenticate the other.
