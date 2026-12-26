# M1 — Contract mutation harness

Run `python -m src.cli.main mutate --suggest tests/golden/clamp_weak.sx` and the matching strong fixture. The corpus and operator policy are implemented in `src/mutate/mutate.py`; results are recomputed from the current source and Z3 bridge. No score is hard-coded here.
