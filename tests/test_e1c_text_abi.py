import unittest

from src.runtime.text_abi import (
    BorrowedTextView, TextABIError, TextArena, read_wasm_text,
)


class TextArenaContractTests(unittest.TestCase):
    def test_allocates_len_plus_one_and_writes_terminator(self):
        arena = TextArena(32)
        offset, length = arena.allocate("é🙂".encode("utf-8"))
        self.assertEqual(length, 6)
        self.assertEqual(arena._storage[offset:offset + length], "é🙂".encode("utf-8"))
        self.assertEqual(arena._storage[offset + length], 0)
        self.assertEqual(arena.used, 7)

    def test_arena_overflow_has_stable_category(self):
        arena = TextArena(4)
        arena.allocate(b"abc")
        with self.assertRaises(TextABIError) as caught:
            arena.allocate(b"")
        self.assertEqual(caught.exception.category, "TEXT_ARENA_EXHAUSTED")

    def test_invalid_utf8_has_stable_category(self):
        with self.assertRaises(TextABIError) as caught:
            TextArena().allocate(b"\xc0\xaf")
        self.assertEqual(caught.exception.category, "TEXT_INVALID_UTF8")

    def test_host_copy_survives_next_call_but_borrowed_view_expires(self):
        arena = TextArena(64)
        offset, length = arena.allocate("पहला🙂".encode("utf-8"))
        view = arena.borrowed_view(offset, length)
        host_copy = view.copy_bytes()
        arena.reset()
        arena.allocate("दूसरा".encode("utf-8"))
        self.assertEqual(host_copy.decode("utf-8"), "पहला🙂")
        with self.assertRaises(TextABIError) as caught:
            view.copy_bytes()
        self.assertEqual(caught.exception.category, "TEXT_ABI_INVALID")

    def test_wasm_pointer_range_and_utf8_are_checked(self):
        memory = b"prefixé🙂suffix"
        self.assertEqual(read_wasm_text(memory, 6, len("é🙂".encode("utf-8"))), "é🙂")
        with self.assertRaises(TextABIError) as caught:
            read_wasm_text(memory, len(memory) - 1, 9)
        self.assertEqual(caught.exception.category, "TEXT_ABI_INVALID")
        with self.assertRaises(TextABIError) as caught:
            read_wasm_text(b"\xff", 0, 1)
        self.assertEqual(caught.exception.category, "TEXT_INVALID_UTF8")


if __name__ == "__main__":
    unittest.main()
