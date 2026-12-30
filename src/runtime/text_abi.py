from __future__ import annotations


TEXT_ARENA_BUDGET = 1024 * 1024


class TextABIError(ValueError):
    """Stable Text ABI failure category carried across runtime boundaries."""

    def __init__(self, category: str, message: str):
        super().__init__(f"{category}: {message}")
        self.category = category


class TextArena:
    """Per-instance byte arena implementing the E1-C Text allocation contract.

    Every allocation reserves payload length plus one NUL sentinel. The
    sentinel is not part of the logical Text length. reset() invalidates all
    borrowed views by advancing the generation.
    """

    def __init__(self, budget: int = TEXT_ARENA_BUDGET):
        if isinstance(budget, bool) or not isinstance(budget, int) or budget < 1:
            raise ValueError("Text arena budget must be a positive integer")
        self.budget = budget
        self._storage = bytearray(budget)
        self.used = 0
        self.generation = 0

    def reset(self) -> None:
        self.used = 0
        self.generation += 1

    def allocate(self, payload: bytes) -> tuple[int, int]:
        if not isinstance(payload, bytes):
            raise TextABIError("TEXT_ABI_INVALID", "Text payload must be bytes")
        try:
            payload.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise TextABIError("TEXT_INVALID_UTF8", "Text payload is not valid UTF-8") from exc
        if len(payload) > 0xFFFFFFFF:
            raise TextABIError("TEXT_ABI_INVALID", "Text length exceeds uint32 ABI")
        required = len(payload) + 1
        if required > self.budget - self.used:
            raise TextABIError("TEXT_ARENA_EXHAUSTED", "per-act Text arena budget exceeded")
        offset = self.used
        end = offset + len(payload)
        self._storage[offset:end] = payload
        self._storage[end] = 0
        self.used += required
        return offset, len(payload)

    def copy_text(self, value: str) -> str:
        if not isinstance(value, str):
            raise TextABIError("TEXT_ABI_INVALID", "Text value must be a string")
        try:
            payload = value.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise TextABIError("TEXT_INVALID_UTF8", "Text value is not valid UTF-8") from exc
        offset, length = self.allocate(payload)
        return bytes(self._storage[offset:offset + length]).decode("utf-8")

    def borrowed_view(self, offset: int, length: int) -> "BorrowedTextView":
        if (isinstance(offset, bool) or isinstance(length, bool)
                or not isinstance(offset, int) or not isinstance(length, int)
                or offset < 0 or length < 0 or offset + length >= self.used
                or self._storage[offset + length] != 0):
            raise TextABIError("TEXT_ABI_INVALID", "invalid Text arena view")
        return BorrowedTextView(self, offset, length, self.generation)


class BorrowedTextView:
    """A view valid only until its owning arena is reset."""

    def __init__(self, arena: TextArena, offset: int, length: int, generation: int):
        self._arena = arena
        self.offset = offset
        self.length = length
        self._generation = generation

    def copy_bytes(self) -> bytes:
        if self._generation != self._arena.generation:
            raise TextABIError("TEXT_ABI_INVALID", "borrowed Text view expired at next invocation")
        return bytes(self._arena._storage[self.offset:self.offset + self.length])


def read_wasm_text(memory_bytes: bytes, pointer: int, length: int) -> str:
    """Validate wasm32 ptr+len against a snapshot of linear memory."""
    if (isinstance(pointer, bool) or isinstance(length, bool)
            or not isinstance(pointer, int) or not isinstance(length, int)
            or pointer < 0 or length < 0 or pointer > 0xFFFFFFFF
            or length > 0xFFFFFFFF or pointer + length > len(memory_bytes)):
        raise TextABIError("TEXT_ABI_INVALID", "WASM Text pointer/length is outside linear memory")
    try:
        return memory_bytes[pointer:pointer + length].decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise TextABIError("TEXT_INVALID_UTF8", "WASM Text payload is not valid UTF-8") from exc
