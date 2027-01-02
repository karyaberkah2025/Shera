#!/usr/bin/env python3
"""Seeded Python/C lexer differential gate for the complete repository .sx corpus."""
from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.lexer.lexer import Lexer, LexError  # noqa: E402

LIMIT = 1024 * 1024


def decode_tsv_value(value: str) -> str:
    out = []
    i = 0
    mapping = {"\\\\": "\\", "\\t": "\t", "\\n": "\n", "\\r": "\r"}
    while i < len(value):
        if value[i] == "\\":
            pair = value[i:i + 2]
            if pair not in mapping:
                raise AssertionError(f"invalid native TSV escape: {pair!r}")
            out.append(mapping[pair])
            i += 2
        else:
            out.append(value[i])
            i += 1
    return "".join(out)


def python_result(data: bytes):
    try:
        source = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return None, "invalid UTF-8 input"
    try:
        tokens = Lexer(source).tokenize()
    except LexError as exc:
        message = str(exc)
        if message.startswith("source exceeds 1 MiB"):
            return None, "source exceeds 1 MiB"
        return None, message.split(" at ", 1)[0]
    return [(t.kind, t.value, t.line, t.column) for t in tokens], None


def native_result(binary: Path, data: bytes):
    with tempfile.NamedTemporaryFile(prefix="shera-lex-", suffix=".sx") as f:
        f.write(data)
        f.flush()
        proc = subprocess.run(
            [str(binary), "lex", f.name], capture_output=True, text=True,
            encoding="utf-8", errors="strict",
        )
    if proc.returncode:
        return None, proc.stderr.strip()
    tokens = []
    for line in proc.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) != 4:
            raise AssertionError(f"malformed native token row: {line!r}")
        tokens.append((fields[0], decode_tsv_value(fields[1]),
                       int(fields[2]), int(fields[3])))
    return tokens, None


def adversarial_cases():
    rng = random.Random(0x51A1C0DE)
    cases = [
        ("ascii-baseline", b"realm x\nact main [] give Int { give 42 }\n"),
        ("unicode-text", 'act f [] give Text { give "é🙂漢" }'.encode()),
        ("unicode-comment", "## café 漢字\nrealm x".encode()),
        ("unicode-identifier", "realm café".encode()),
        ("unicode-digit", "realm x\nact f [] give Int { give ١ }".encode()),
        ("all-valid-escapes", b'"\\n\\r\\t\\\"\\\\' + b'"'),
        ("invalid-escape", b'"\\q"'),
        ("raw-lf-in-text", b'"a\nb"'),
        ("raw-cr-in-text", b'"a\rb"'),
        ("unterminated-text", b'"unterminated'),
        ("unterminated-block-comment", b"--[[unterminated"),
        ("all-comment-forms", b"/// doc\n## doc\n-- line\n--[[ block ]]\nrealm x"),
        ("unicode-column", '"é" realm x'.encode()),
        ("invalid-utf8-overlong", bytes([0xC0, 0xAF])),
        ("invalid-utf8-surrogate", bytes([0xED, 0xA0, 0x80])),
        ("invalid-utf8-truncated", bytes([0xF0, 0x9F, 0x92])),
        ("invalid-utf8-out-of-range", bytes([0xF4, 0x90, 0x80, 0x80])),
        ("nul-byte", b"realm x\x00"),
        ("exact-1mib", b" " * LIMIT),
        ("over-1mib", b" " * (LIMIT + 1)),
    ]
    alphabet = [
        b"realm x", "realm café".encode(), "## unicode λ\n".encode(),
        b'"a\\n"', b'"a\\q"', b'"a\nb"', b"--[[ ok ]]",
        b"--[[ open", bytes([0xFF]), "42".encode(), "١٢".encode(),
    ]
    for i in range(64):
        left = rng.choice(alphabet)
        right = rng.choice(alphabet)
        cases.append((f"seed-51a1c0de-{i:02d}", left + b" " + right))
    return cases


def main():
    binary = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist/shera").resolve()
    if not binary.is_file():
        raise SystemExit(f"native lexer binary missing: {binary}")
    corpus = sorted(p for p in ROOT.rglob("*.sx") if ".git" not in p.parts)
    corpus_inputs = [(f"corpus:{p.relative_to(ROOT)}", p.read_bytes()) for p in corpus]
    corpus_violations = []
    for name, data in corpus_inputs:
        _, error = python_result(data)
        if error:
            corpus_violations.append((name, error))
    if corpus_violations:
        for name, error in corpus_violations:
            print(f"CORPUS CONTRACT VIOLATION: {name}: {error}", file=sys.stderr)
        raise SystemExit(
            f"RED: {len(corpus_violations)} existing .sx files violate spec §5; "
            "review/report this list before changing any fixture"
        )
    cases = list(corpus_inputs)
    cases.extend(adversarial_cases())
    divergences = []
    for name, data in cases:
        py_tokens, py_error = python_result(data)
        c_tokens, c_error = native_result(binary, data)
        if (py_tokens is None) != (c_tokens is None):
            divergences.append((name, f"acceptance mismatch; Python={py_error!r}; C={c_error!r}"))
        elif py_tokens is not None and py_tokens != c_tokens:
            limit = next((i for i, pair in enumerate(zip(py_tokens, c_tokens))
                          if pair[0] != pair[1]), min(len(py_tokens), len(c_tokens)))
            divergences.append((name, f"token mismatch at index {limit}; "
                                f"Python={py_tokens[limit:limit+1]!r}; "
                                f"C={c_tokens[limit:limit+1]!r}"))
        elif py_tokens is None and py_error == "invalid UTF-8 input":
            if "invalid UTF-8 input" not in (c_error or ""):
                divergences.append((name, f"UTF-8 failure category mismatch; C={c_error!r}"))
        elif py_tokens is None and py_error == "source exceeds 1 MiB":
            if "source exceeds 1 MiB" not in (c_error or ""):
                divergences.append((name, f"size failure category mismatch; C={c_error!r}"))
    print(f"SIP-1A-P DIFFERENTIAL: cases={len(cases)} corpus_sx={len(corpus)} "
          f"adversarial={len(cases)-len(corpus)} seed=0x51A1C0DE")
    if divergences:
        for name, detail in divergences:
            print(f"DIVERGENCE: {name}: {detail}", file=sys.stderr)
        raise SystemExit(f"RED: {len(divergences)} lexer divergences")
    print("GREEN: 0 divergences")


if __name__ == "__main__":
    main()
