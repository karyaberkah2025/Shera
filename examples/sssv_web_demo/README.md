# SSSV Reference Web Demo

This is a minimal end-to-end reference application for the checked-in SSSV Phase 3 Shera fixture. The web layer uses only Python's standard library (`wsgiref`, `json`, and `argparse`); it adds no web-framework dependency.

## 1. Build a signed WASM artifact

Generate the signing key outside the repository. Keep the private key offline and do not commit either key.

```bash
KEY_DIR="$(mktemp -d)"
openssl genpkey -algorithm ED25519 -out "$KEY_DIR/sssv-private.pem"
openssl pkey -in "$KEY_DIR/sssv-private.pem" -pubout -out "$KEY_DIR/sssv-public.pem"

OUT=".shera/sssv-web-demo"
shera build-native examples/sssv_phase3/main.sx \
  --target wasm32 \
  --policy strict \
  --policy-file examples/sssv_phase3/sssv.policy \
  --signing-key "$KEY_DIR/sssv-private.pem" \
  --output "$OUT"

WASM_NAME="$(python -c 'import json,sys; m=json.load(open(sys.argv[1])); print(next(x["binary"] for x in m["artifacts"] if x["kind"] == "wasm-module" and x["act"] == "main"))' "$OUT/manifest.json")"
```

## 2. Start the reference host

```bash
python -m examples.sssv_web_demo.app \
  --artifact "$OUT/$WASM_NAME" \
  --trust-key "$KEY_DIR/sssv-public.pem" \
  --host 127.0.0.1 --port 8080
```

## 3. Send a request

```bash
curl -sS -X POST http://127.0.0.1:8080/validate \
  -H 'Content-Type: application/json' \
  -d '{"raw_balance":"417","raw_permitted":"true"}'
```

The request fields are strings because parsing belongs to the host boundary. ASCII decimal input such as `" 417\n"` is normalized before Shera is called. Non-ASCII digits, malformed values, and signed-Int64 overflow are rejected before dispatch.

## HTTP and state behavior

- `REJECTED_HOST` maps to HTTP 400. Shera is not invoked.
- `QUARANTINED` maps to HTTP 422. The proposed state is discarded; the in-memory balance is not changed.
- `VALIDATED` maps to HTTP 200. A `ResultOk` commits its value to the demo's in-memory balance; `ResultErr` is a valid Shera result but does not change the balance.
- Artifact authentication failures are errors (HTTP 500 in the WSGI wrapper). There is no interpreter, unsigned-module, or other fallback.

## Honest limits

This is a **reference demo**, not a production-readiness certificate. The WSGI server is single-threaded and the state store is process-local memory. Durable transactions, multi-process concurrency, request authentication/authorization, operational key management, garbage-collection/lifetime stress, and deployment hardening are outside this demo. Concurrency and GC/lifetime stress remain OPEN in the SSSV trust program.

The adapter reuses Shera's existing authenticated WASM open-fd execution function. It does not create a second WASM executor. The loader verifies the signed manifest and the exact artifact bytes before Wasmtime module construction.
