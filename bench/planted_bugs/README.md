# M4 — Planted bug harness

Golden bug fixtures: `tests/golden/max_bug.sx`, `tests/golden/inc_overflow.sx`, `tests/golden/safe_div.sx`, and `tests/golden/div_zero_unchecked.sx`. The bench runner independently verifies each fixture at Tier 2 and counts only explicit `BREACH` verdicts as caught.
