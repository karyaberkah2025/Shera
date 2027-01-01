from __future__ import annotations

import random


DEFAULT_HOST_INTEGER_SEED = 20270101


def malformed_host_integer_corpus(seed: int = DEFAULT_HOST_INTEGER_SEED) -> tuple[str, ...]:
    """Return the exact deterministic 100-case malformed Phase 4-D corpus."""
    rng = random.Random(seed)
    malformed = [
        "", "abc", "12.5", "١٢٣", "9" * 40, "+", "0x1A",
        "\u2003417", "417\u2003", "\u00a0417",
    ]
    malformed.extend(
        "".join(rng.choice("abcXYZ!?") for _ in range(rng.randint(1, 24)))
        for _ in range(90)
    )
    return tuple(malformed)
