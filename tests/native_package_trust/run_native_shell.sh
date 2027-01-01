#!/usr/bin/env bash
set -euo pipefail
VERIFIER="$(realpath "$1")"
MODE="${2:-legacy}"
run_verify() {
    if [[ "$MODE" == "standalone" ]]; then
        "$VERIFIER" pkg verify "$@"
    else
        "$VERIFIER" "$@"
    fi
}
run_canonicalize() {
    if [[ "$MODE" == "standalone" ]]; then
        "$VERIFIER" pkg canonicalize "$1"
    else
        "$VERIFIER" --canonicalize "$1"
    fi
}
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
PRIVATE="$WORK/private.pem"
PUBLIC="$WORK/public.pem"
SOURCE="$WORK/dependency.sx"
printf 'realm demo.dependency\nact run() -> Int { give 1 }\n' > "$SOURCE"
SOURCE_HASH="$(sha256sum "$SOURCE" | cut -d ' ' -f1)"
openssl genpkey -algorithm ED25519 -out "$PRIVATE" >/dev/null 2>&1
openssl pkey -in "$PRIVATE" -pubout -out "$PUBLIC" >/dev/null 2>&1
KEY_ID="$(openssl pkey -in "$PRIVATE" -pubout -outform DER | tail -c 32 | sha256sum | cut -d ' ' -f1)"
sign_fixture() {
    local input="$1" output="$2" source_hash="$3" score="$4"
    jq --arg hash "$source_hash" --argjson score "$score" \
      '.source_hash = $hash | .mutation_score = $score | del(.signature)' \
      "$input" > "$WORK/unsigned.json"
    run_canonicalize "$WORK/unsigned.json" > "$WORK/payload.json"
    openssl pkeyutl -sign -rawin -inkey "$PRIVATE" -in "$WORK/payload.json" -out "$WORK/signature.bin"
    openssl pkeyutl -verify -pubin -inkey "$PUBLIC" -rawin -in "$WORK/payload.json" \
      -sigfile "$WORK/signature.bin" >/dev/null 2>&1
    local encoded
    encoded="$(base64 -w0 "$WORK/signature.bin")"
    jq -S -c --arg key_id "$KEY_ID" --arg signature "$encoded" \
      '. + {signature:{algorithm:"Ed25519",key_id:$key_id,value:$signature}}' \
      "$WORK/payload.json" > "$output"
    test "$(jq -r '.signature.key_id' "$output")" = "$KEY_ID"
}
expect_ok() {
    local manifest="$1" output
    output="$(run_verify "$manifest" "$PUBLIC" "$SOURCE" 2>&1)" || {
        printf 'FAIL expected acceptance: %s\n%s\n' "$manifest" "$output" >&2
        exit 1
    }
    printf '%s\n' "$output" | grep -Fq 'TRUST ACCEPTED'
    printf 'PASS direct-native %s exit=0\n' "$(basename "$manifest")"
}
expect_reject() {
    local manifest="$1" expected="$2" output status
    set +e
    output="$(run_verify "$manifest" "$PUBLIC" "$SOURCE" 2>&1)"
    status=$?
    set -e
    if [[ "$status" -eq 0 ]] || ! printf '%s\n' "$output" | grep -Fq "$expected"; then
        printf 'FAIL expected rejection: %s exit=%s\n%s\n' "$manifest" "$status" "$output" >&2
        exit 1
    fi
    printf 'PASS direct-native %s exit=%s (%s)\n' "$(basename "$manifest")" "$status" "$expected"
}
FIXTURES="tests/native_package_trust/fixtures"
CANONICAL="tests/fixtures/canonical_json"
if ! run_canonicalize "$CANONICAL/cases.input.json" > "$WORK/canonical.actual.json"; then
    echo "FAIL native canonicalize rejected canonical corpus" >&2
    exit 1
fi
if ! cmp -s "$CANONICAL/cases.expected.json" "$WORK/canonical.actual.json"; then
    echo "FAIL native canonical bytes differ from Python expected bytes" >&2
    diff -u "$CANONICAL/cases.expected.json" "$WORK/canonical.actual.json" >&2 || true
    exit 1
fi
if ! (cd "$CANONICAL" && sha256sum -c cases.expected.sha256); then
    echo "FAIL canonical corpus SHA-256 check" >&2
    exit 1
fi
printf 'PASS native canonical corpus byte-identical (numeric edges, escape, Unicode, nested, key order)\\n'

sign_fixture "$FIXTURES/valid.json" "$WORK/valid.json" "$SOURCE_HASH" 1
sign_fixture "$FIXTURES/low_mutation.json" "$WORK/low-mutation.json" "$SOURCE_HASH" 0
sign_fixture "$FIXTURES/valid.json" "$WORK/source-mismatch.json" "$(printf '0%.0s' {1..64})" 1
sign_fixture "$FIXTURES/valid.json" "$WORK/tampered.json" "$SOURCE_HASH" 1
jq -S -c '.mutation_score = 0' "$WORK/tampered.json" > "$WORK/tampered.tmp"
mv "$WORK/tampered.tmp" "$WORK/tampered.json"
sed 's/"mutation_score":1/"mutation_score":1,"mutation_score":1/' \
  "$WORK/valid.json" > "$WORK/duplicate-key.json"
expect_ok "$WORK/valid.json"
expect_reject "$WORK/duplicate-key.json" 'TRUST REJECTED: duplicate keys in manifest'
expect_reject "$WORK/low-mutation.json" 'mutation_score'
expect_reject "$WORK/tampered.json" 'TRUST REJECTED: invalid signature'
expect_reject "$WORK/source-mismatch.json" 'TRUST REJECTED: source_hash mismatch'
# A signature over integer 1 must not authenticate floating-point 1.0.
jq '.mutation_score = 1' "$FIXTURES/valid.json" > "$WORK/int-one.json"
run_canonicalize "$WORK/int-one.json" > "$WORK/int-one.payload"
openssl pkeyutl -sign -rawin -inkey "$PRIVATE" -in "$WORK/int-one.payload" -out "$WORK/int-one.sig"
INT_SIG="$(base64 -w0 "$WORK/int-one.sig")"
jq --arg key_id "$KEY_ID" --arg signature "$INT_SIG" \
  '. + {signature:{algorithm:"Ed25519",key_id:$key_id,value:$signature}}' \
  "$WORK/int-one.json" > "$WORK/int-signed.json"
jq '.mutation_score = 1.0' "$WORK/int-signed.json" > "$WORK/float-one-mutated.json"
expect_reject "$WORK/float-one-mutated.json" 'TRUST REJECTED: Ed25519 signature mismatch'
printf 'PASS collision int 1 vs float 1.0: distinct canonical bytes; signature non-transferable\\n'
printf 'B5/B6 native package verification: package cases, canonical corpus and collision passed\\n'
