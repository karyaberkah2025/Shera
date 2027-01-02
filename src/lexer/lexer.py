from __future__ import annotations
from dataclasses import dataclass

KEYWORDS = {
    "realm", "bring", "form", "shape", "act", "hold", "give", "flow",
    "then", "else", "pact", "ask", "vow", "bond", "touch", "seal",
    "proof", "budget", "bounds", "assumed", "foreign", "assert", "implies",
    "spawn", "channel", "send", "receive", "await", "move", "on_cancel",
    "true", "false", "result", "old",
}

MAX_SOURCE_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


class LexError(ValueError):
    pass


class Lexer:
    def __init__(self, source: str):
        try:
            source_bytes = source.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise LexError("invalid UTF-8 input: invalid Unicode scalar") from exc
        if len(source_bytes) > MAX_SOURCE_BYTES:
            raise LexError("source exceeds 1 MiB")
        self.source = source
        self.i = 0
        self.line = 1
        self.col = 1
        self.tokens: list[Token] = []

    def _peek(self, n=0):
        p = self.i + n
        return self.source[p] if p < len(self.source) else ""

    def _advance(self):
        c = self._peek()
        if c:
            self.i += 1
            if c == "\n":
                self.line, self.col = self.line + 1, 1
            else:
                self.col += 1
        return c

    def _emit(self, kind, value, line=None, col=None):
        self.tokens.append(Token(kind, value, line or self.line, col or self.col))

    @staticmethod
    def _ascii_alpha(c: str) -> bool:
        return "A" <= c <= "Z" or "a" <= c <= "z" or c == "_"

    @staticmethod
    def _ascii_digit(c: str) -> bool:
        return "0" <= c <= "9"

    def tokenize(self):
        while self.i < len(self.source):
            c = self._peek()
            if c in " \t\r":
                self._advance()
                continue
            if c == "\n":
                ln, cl = self.line, self.col
                self._advance()
                self._emit("NEWLINE", "\n", ln, cl)
                continue
            # Documentation comments and ordinary comments are all discarded
            # by the lexer; their source spelling is defined in spec §5.
            if c == "/" and self._peek(1) == "/" and self._peek(2) == "/":
                while self.i < len(self.source) and self._peek() != "\n":
                    self._advance()
                continue
            if c == "#" and self._peek(1) == "#":
                while self.i < len(self.source) and self._peek() != "\n":
                    self._advance()
                continue
            if c == "-" and self._peek(1) == "-":
                self._advance()
                self._advance()
                if self._peek() == "[" and self._peek(1) == "[":
                    self._advance()
                    self._advance()
                    while self.i < len(self.source) and not (
                        self._peek() == "]" and self._peek(1) == "]"
                    ):
                        self._advance()
                    if self.i >= len(self.source):
                        raise LexError(
                            f"unterminated block comment at {self.line}:{self.col}"
                        )
                    self._advance()
                    self._advance()
                else:
                    while self.i < len(self.source) and self._peek() != "\n":
                        self._advance()
                continue

            ln, cl = self.line, self.col
            if c == '"':
                self._advance()
                out = []
                mapping = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}
                while self.i < len(self.source) and self._peek() != '"':
                    ch = self._advance()
                    if ch in ("\n", "\r"):
                        raise LexError(f"raw newline in string literal at {ln}:{cl}")
                    if ch == "\\":
                        esc = self._advance()
                        if esc not in mapping:
                            raise LexError(
                                f"invalid escape \\{esc} at {self.line}:{self.col}"
                            )
                        out.append(mapping[esc])
                    else:
                        out.append(ch)
                if self._peek() != '"':
                    raise LexError(f"unterminated string at {ln}:{cl}")
                self._advance()
                self._emit("TEXT", "".join(out), ln, cl)
                continue

            if self._ascii_digit(c):
                s = self.i
                while self._ascii_digit(self._peek()):
                    self._advance()
                self._emit("NUMBER", self.source[s:self.i], ln, cl)
                continue

            if self._ascii_alpha(c):
                s = self.i
                while self._ascii_alpha(self._peek()) or self._ascii_digit(self._peek()):
                    self._advance()
                value = self.source[s:self.i]
                self._emit(value.upper() if value in KEYWORDS else "IDENT", value, ln, cl)
                continue

            two = c + self._peek(1)
            if two in ("->", "==", "!=", "<=", ">=", "&&", "||"):
                self._advance()
                self._advance()
                self._emit(two, two, ln, cl)
                continue
            if c in "{}[](),;~.=+-*/%<>!|":
                self._advance()
                self._emit(c, c, ln, cl)
                continue
            raise LexError(f"unexpected character {c!r} at {ln}:{cl}")

        self.tokens.append(Token("EOF", "", self.line, self.col))
        return self.tokens
