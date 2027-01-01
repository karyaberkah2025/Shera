# Contributing to Shera

Thank you for helping improve Shera. Contributions must preserve the language contract, fail-closed verification behavior, and evidence trail.

## Before changing code or semantics

1. Read [the canonical specification](spec/SHERA-SPEC-v0.1.2.md) and [HONESTY.md](HONESTY.md).
2. Identify whether the change affects language semantics, compiler/runtime behavior, documentation, tests, or CI.
3. For a proposed language feature, write or update a design/RFC first. Do not treat a design draft as implemented syntax.
4. Keep changes scoped. Do not modify CI logic as a shortcut for an acceptance failure.

## Development setup

Requirements: Python 3.11+ and Z3 4.x (`libz3`) for the supported DSA fragment.

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

Run focused tests while developing, then run the full regression suite before submitting. The exact CI workflow on the exact commit remains the authoritative integration result.

## Engineering standards

- Preserve fail-closed behavior: unsupported or undecided obligations remain `UNKNOWN`, never `PROVEN`.
- Do not weaken meaningful `ask`/`vow` contracts merely to make tests pass.
- Treat `bond` ownership and host capabilities as security boundaries.
- Do not claim concurrency, backend, platform, or production guarantees before implementation and adversarial acceptance prove them.
- Keep tests for supported behavior and negative cases.
- Update the relevant documentation, `CHANGELOG.md` or `CHANGELOG-SPEC.md`, and `HONESTY.md` when the actual capability boundary changes.
- Preserve historical RED results and record the diagnosis and corrective commit; a later GREEN does not erase a failure.

## Pull requests

A good pull request states its scope, motivation, files changed, tests run, known limitations, and whether it changes the canonical language contract. Documentation-only changes must remain documentation-only. Compiler/runtime changes require focused tests and full regression evidence.

Do not report a workflow as GREEN until the GitHub Actions API reports the exact commit's run as completed with conclusion `success`.
