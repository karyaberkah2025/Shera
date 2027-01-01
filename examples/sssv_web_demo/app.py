from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from wsgiref.simple_server import make_server

from src.host.sssv_adapter import SSSVHostValidator, TrustBootError
from src.ledger.native_auth import NativeAuthenticationError


def handle_validate_request(body: bytes, validator: SSSVHostValidator, state: dict):
    """Pure request/decision handler; returns HTTP status, payload and proposed state."""
    proposed_state = dict(state)
    try:
        request = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return (
            HTTPStatus.BAD_REQUEST,
            {
                "status": "REJECTED_HOST",
                "reason": "request body must be UTF-8 JSON",
                "state": proposed_state,
            },
            proposed_state,
        )

    if not isinstance(request, dict):
        return (
            HTTPStatus.BAD_REQUEST,
            {
                "status": "REJECTED_HOST",
                "reason": "request body must be a JSON object",
                "state": proposed_state,
            },
            proposed_state,
        )

    outcome = validator.validate(
        request.get("raw_balance"),
        request.get("raw_permitted"),
    )
    if outcome["status"] == "REJECTED_HOST":
        status_code = HTTPStatus.BAD_REQUEST
    elif outcome["status"] == "QUARANTINED":
        status_code = HTTPStatus.UNPROCESSABLE_ENTITY
    elif outcome["status"] == "VALIDATED":
        status_code = HTTPStatus.OK
        result = outcome["result"]
        if result["tag"] == "ResultOk":
            proposed_state["balance"] = result["values"][0]
    else:
        raise ValueError(f"unknown SSSV host outcome: {outcome!r}")

    response = dict(outcome)
    response["state"] = proposed_state
    return status_code, response, proposed_state


def make_application(validator: SSSVHostValidator, state: dict | None = None):
    """Create a WSGI app only from a validator that completed Trust Boot."""
    trust_status = getattr(validator, "trust_status", None)
    if trust_status not in ("verified", "deep-verified"):
        raise TrustBootError("WSGI application requires a successful Trust Boot")
    committed_state = state if state is not None else {"balance": 417}

    def application(environ, start_response):
        method = environ.get("REQUEST_METHOD", "")
        path = environ.get("PATH_INFO", "")
        if path == "/healthz":
            if method != "GET":
                status = HTTPStatus.METHOD_NOT_ALLOWED
                payload = {"error": "GET required"}
            else:
                status = HTTPStatus.OK
                payload = {"status": "ok", "trust": trust_status}
        elif path == "/validate":
            if method != "POST":
                status = HTTPStatus.METHOD_NOT_ALLOWED
                payload = {"error": "POST required"}
            else:
                try:
                    length = int(environ.get("CONTENT_LENGTH") or "0")
                    if length < 0 or length > 65536:
                        raise ValueError("invalid content length")
                    body = environ["wsgi.input"].read(length)
                    status, payload, proposed_state = handle_validate_request(
                        body, validator, committed_state
                    )
                    if status == HTTPStatus.OK and payload.get("status") == "VALIDATED":
                        committed_state.clear()
                        committed_state.update(proposed_state)
                except NativeAuthenticationError:
                    status = HTTPStatus.INTERNAL_SERVER_ERROR
                    payload = {"error": "WASM artifact authentication failed"}
                except (KeyError, TypeError, ValueError):
                    status = HTTPStatus.BAD_REQUEST
                    payload = {
                        "status": "REJECTED_HOST",
                        "reason": "invalid HTTP request framing",
                        "state": dict(committed_state),
                    }
        else:
            status = HTTPStatus.NOT_FOUND
            payload = {"error": "not found"}

        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        start_response(
            f"{int(status)} {status.phrase}",
            [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(encoded))),
                ("Cache-Control", "no-store"),
            ],
        )
        return [encoded]

    return application


def main(argv=None):
    parser = argparse.ArgumentParser(description="SSSV reference web demo (stdlib WSGI)")
    parser.add_argument("--artifact", required=True, help="signed WASM module emitted by shera build-native")
    parser.add_argument("--trust-key", required=True, help="external Ed25519 public trust key")
    parser.add_argument("--act", default="main")
    parser.add_argument(
        "--deep-recheck", action="store_true",
        help="re-solve signed PROVEN obligations during startup (8 second budget)",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--initial-balance", type=int, default=417)
    args = parser.parse_args(argv)

    # Trust Boot runs before the WSGI app or listening socket is created.
    validator = SSSVHostValidator(
        args.artifact, args.trust_key, act_name=args.act,
        deep_recheck=args.deep_recheck,
    )
    state = {"balance": args.initial_balance}
    application = make_application(validator, state)
    with make_server(args.host, args.port, application) as server:
        print(f"SSSV reference demo listening at http://{args.host}:{args.port}/healthz")
        server.serve_forever()


if __name__ == "__main__":
    main()
