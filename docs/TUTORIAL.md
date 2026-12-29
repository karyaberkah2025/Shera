# Shera in 5 minutes

This guide uses the current Shera CLI and repository examples. It does not imply that every language feature or type is implemented.

## 1. Install

Requirements:

- Python 3.11 or newer.
- Native Z3 4.x runtime (`libz3`) for static verification.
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
shera --help
```

## 2. Run your first act

`examples/hello.sx`:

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

Tier 1 executes with interpreter runtime pact guards. Tier 2 additionally attempts static verification for the supported DSA fragment. Unsupported obligations remain `UNKNOWN`; they are not silently treated as safe.

## 3. Add a pact and verify it

`examples/max.sx`:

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

Verify:

```sh
shera verify --tier=2 examples/max.sx
```

A `PROVEN` result means the reported obligations were discharged in the supported DSA model. It is not a blanket proof of unsupported effects, external code, or runtime behavior outside that model.

## 4. Use concrete safe primitives

`stdlib/safe_primitives.sx` provides two integer division acts:

- `safe_div`: requires a non-zero divisor and specifies truncating integer division.
- `safe_div_exact`: additionally requires the dividend to be divisible by the divisor.

Check their contracts:

```sh
shera verify --tier=2 stdlib/safe_primitives.sx
```

Both acts target the current scalar Int DSA fragment. Runtime pact guards remain active. These examples do not prove list indexing safety: DSA does not currently model `List.len` or symbolic list indexing.

## 5. Three-file access-control dogfooding

The access-control example exercises the module loader using three realms:

- `examples/access_control/types.sx`: declares `Role` with `User` and `Admin`.
- `logic.sx`: matches on the role; User is denied and Admin is allowed.
- `main.sx`: imports the policy and attempts access as `User`.

Run the entry program:

```sh
shera check examples/access_control/main.sx
shera run examples/access_control/main.sx
```

The result is `false`. The logic module also contains a separate negative-control act, `claim_every_role_is_admin`, with the deliberately false claim `vow result == true`. Verify the logic module:

```sh
shera verify --tier=2 examples/access_control/logic.sx
```

The expected command status is 4 (`BREACH`); the report identifies `Role.User` as the counterexample. The negative-control act is not executed by the application entry point, so its deliberately false vow does not disable or bypass runtime guards. This demonstrates rejection of a false universal authorization claim. It does not claim interprocedural proof across the imported act call.

## 6. Anatomy of a BREACH

A `BREACH` is not a generic compiler error. It means the solver found an input/state satisfying the act's assumptions while falsifying a vow.

Run the intentionally unsafe Int8 fixture:

```sh
shera verify --tier=2 --format=text tests/golden/inc_overflow.sx
```

The human-readable output includes a counterexample like:

```text
BREACH pada ...: counterexample x = 127; result = -128; ...
```

Read it as a reproducible failing case:

1. `x = 127` is an input allowed by the act's assumptions.
2. `result = -128` is the computed signed Int8 result after overflow.
3. The reported vow is false for that concrete input.

The counterexample tells the developer where the contract and implementation disagree. Fix the arithmetic or strengthen the precondition, then rerun the same verification command. Do not simply weaken the vow to silence the report.

## 7. Read verification states and exit codes

For human-readable output:

```sh
shera verify --tier=2 --format=text examples/max.sx
```

- **PROVEN** — every reported obligation was proven in the supported model.
- **BREACH** — the solver found a counterexample to a contract.
- **UNKNOWN** — the obligation could not be proven in the supported fragment. UNKNOWN is not BREACH and is never success.
- **NOT_RUN** — static verification was not run at that tier.

Useful CLI exit codes:

| Code | Meaning |
|---:|---|
| 0 | Command succeeded; no BREACH/UNKNOWN result |
| 2 | Syntax/parse error |
| 3 | Type-check error |
| 4 | BREACH counterexample |
| 5 | UNKNOWN verification result |
| 6 | Runtime pact guard failure |
| 8 | Strict audit/policy rejection |
| 9 | Module resolution error |

Do not interpret UNKNOWN as safe. If a type or expression is outside the DSA fragment, Shera must report UNKNOWN rather than inventing a proof.

## Current standard-library and DSA boundaries

The current `stdlib/option.sx` and `stdlib/result.sx` files declare concrete tagged shapes (`MaybeInt` and `Outcome`). They are not generic executable `Option<T>` / `Result<T,E>` types; generic wrapper runtime use fails closed. DSA supports a bounded subset of scalar expressions and one top-level match over a closed shape with supported payloads. It does not currently model general lists, `List.len`, symbolic list indexing, nested matches, or interprocedural act calls. See [standard-library readiness](../stdlib/README.md), [implementation boundaries](../IMPLEMENTATION.md), and [HONESTY](../HONESTY.md) before relying on a feature.
