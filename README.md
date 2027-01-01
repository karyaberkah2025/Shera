# Shera

**A Formally Verified Systems Programming Language** — designed to make dependable systems software easier to understand, safer to build, and practical to deploy.

Shera is an independent programming language with its own syntax, type system, module model, contracts, compiler, verifier, and runtime. Its design goals are **easy, fast, very safe, and lightweight**. The active language contract is [SHERA-SPEC v0.1.2](spec/SHERA-SPEC-v0.1.2.md); compiler/package versioning is independent of the language-spec version.

> **Trust as a Verified Resource.** Shera treats trust as something that must be established, recorded, checked, and carried across development, build, distribution, and execution—not as a promise in documentation.

## What distinguishes Shera

Shera brings together a deliberate vocabulary and a connected verification model:

- **`realm`** — named module and verification boundaries.
- **`act`** — explicit units of behavior.
- **`pact`**, with **`ask`** and **`vow`** — preconditions and postconditions attached to behavior.
- **`bond`** — linear resources whose ownership must be consumed or transferred according to checked rules.
- **`touch`** — declared effects and capability requirements.
- **`bring`**, **`form`**, **`shape`**, **`hold`**, and **`give`** — source-level vocabulary for modules, data, bindings, and results.

The individual ideas have precedents in programming-language research and existing languages. Shera's originality claim is the **specific synthesis of its vocabulary, semantics, trust policy, and compiler/toolchain integration**, as described in the canonical specification—not a claim that every underlying concept was invented from scratch.

The proposed concurrency vocabulary extends this model with **`spawn`** and typed **`channel<T>`** message passing. These are specified in the v0.2.0 RFC draft but are **not implemented or part of the active v0.1.2 language contract**.

## Current implementation

The repository contains a working lexer, parser, static checker, bounded DSA verification path, interpreter, CLI, native and WASM backends for explicitly admitted subsets, trust ledger, and test/acceptance tooling. The supported subset and its limits are documented in [implementation status](docs/engineering/implementation-status.md) and [HONESTY.md](HONESTY.md).

Do not infer that every specification or roadmap feature is implemented. In particular, production concurrency, a complete standard library, a package registry, and broad platform support remain open engineering work. `UNKNOWN` is never equivalent to `PROVEN`.

## Quick start

Requirements: Python 3.11+ and Z3 4.x (`libz3`) for the supported static DSA fragment.

```sh
python -m pip install -e .
shera parse examples/hello.sx
shera check examples/hello.sx
shera run --tier=1 examples/hello.sx
python -m unittest discover -s tests -v
```

See the [quick-start tutorial](docs/tutorials/quick-start.md) for installation, pacts, verification outcomes, source tests, and native builds.

## Documentation

- [Architecture overview](docs/architecture/overview.md)
- [Canonical language specification](spec/SHERA-SPEC-v0.1.2.md)
- [Concurrency architecture](docs/concurrency/actor-model.md)
- [Concurrency semantics RFC — v0.2.0 draft](docs/rfc/SHERA-SPEC-v0.2.0-draft.md)
- [Documentation index](docs/README.md)
- [Implementation status](docs/engineering/implementation-status.md)
- [Honesty and capability boundaries](HONESTY.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md) · [Specification changelog](CHANGELOG-SPEC.md)

## Engineering and evidence policy

A design document is not an implementation. A parser acceptance is not a runtime guarantee. A GREEN workflow applies only to the exact commit it tested. RED history is retained alongside corrective evidence. Claims about safety, performance, and production readiness must be backed by reproducible tests and explicit scope.

## Project direction

Shera targets dependable systems software and deployable applications. Its longer-term ambitions include a broader native toolchain and system software written in Shera; those are goals, not current capabilities. Performance comparisons are valid only when workloads, toolchains, hardware, execution modes, and measurement procedures are reproducible and comparable.
