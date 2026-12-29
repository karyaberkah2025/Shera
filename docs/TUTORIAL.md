# Shera in 5 minutes

This guide uses the current Shera CLI and examples in this repository. It does not imply that every language feature or type is implemented.

## 1. Install

Requirements:

- Python 3.11 or newer.
- The native Z3 4.x runtime (`libz3`) for static verification.
- Git.

On Debian/Ubuntu:

```sh
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip libz3-4 git
git clone https://github.com/karyaberkah2025/Shera.git
cd Shera
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Confirm the CLI is available:

```sh
shera --help
```

## 2. Run your first act

Open `examples/hello.sx`:

```shera
realm examples.hello

act main [] give Text {
    give "Hello, Shera!"
}
```

Run it:

```sh
shera run --tier=1 examples/hello.sx
```

Tier 1 executes with interpreter runtime guards. Tier 2 additionally attempts static verification for the supported DSA fragment; unsupported obligations remain UNKNOWN and runtime guards are retained.

## 3. Add a pact and verify it

Open `examples/max.sx`:

```shera
realm examples.max

act max [a ~ Int, b ~ Int] give Int
    pact
        vow result >= a
        vow result >= b
        vow result == a || result == b
{
    give flow a > b then a else b
}
```

Verify the contract:

```sh
shera verify --tier=2 examples/max.sx
```

A `PROVEN` result means the reported obligations were discharged in the supported DSA model. It is not a blanket proof of unsupported effects, external code, or runtime behavior outside that model.

## 4. Run a real three-module example

The discount example demonstrates transitive `bring` resolution:

```sh
shera check examples/real_world_demo/main.sx
shera verify --tier=2 examples/real_world_demo/types.sx
shera verify --tier=2 examples/real_world_demo/logic.sx
shera run --tier=1 examples/real_world_demo/main.sx --act discounted_total --args '[10000,15]'
```

The expected result is `8500`. The entry file imports the logic module, which imports shared bounds from the types module. The two proof-bearing modules are verified separately. The CLI does not claim interprocedural DSA proof across act calls.

## 5. Read verification and error results

For a human-readable summary:

```sh
shera verify --tier=2 --format=text examples/max.sx
```

- **PROVEN** — every reported obligation was proven in the supported model.
- **BREACH** — the solver found a counterexample to a contract. Read the input/state values and the violated vow; this is a concrete falsification, not merely a warning.
- **UNKNOWN** — the obligation could not be proven in the supported fragment. UNKNOWN is not BREACH and is never success. Keep runtime guards; do not weaken the contract just to obtain PROVEN.
- **NOT_RUN** — static verification was not run at that tier.

Useful CLI exit codes:

| Code | Meaning |
|---:|---|
| 0 | Command succeeded; verification had no BREACH/UNKNOWN result |
| 2 | Syntax/parse error |
| 3 | Type-check error |
| 4 | BREACH counterexample |
| 5 | UNKNOWN verification result |
| 6 | Runtime guard failure |
| 8 | Strict audit/policy rejection |
| 9 | Module resolution error |

For example, a BREACH from `inc_overflow.sx` can be read in text mode:

```sh
shera verify --tier=2 --format=text tests/golden/inc_overflow.sx
```

Do not interpret UNKNOWN as safe. If a type or expression is outside the DSA fragment, Shera must say UNKNOWN rather than inventing a proof.

## Current standard-library boundary

The current `stdlib/option.sx` and `stdlib/result.sx` files declare concrete tagged shapes (`MaybeInt` and `Outcome`). They are not yet generic executable `Option<T>` / `Result<T,E>` types. Generic wrapper runtime use fails closed. See [standard-library readiness](../stdlib/README.md) and [implementation boundaries](../IMPLEMENTATION.md) before relying on a feature.
