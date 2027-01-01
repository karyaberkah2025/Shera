# Build and run your first Shera program

This tutorial follows the current CLI and the accepted implementation boundary. It takes you from installation to a pact-checked run and a signed standalone native executable.

## 1. Install Shera

Requirements: Python 3.11+, Git, native Z3 4.x runtime (`libz3`) for static DSA verification, a C compiler such as GCC or Clang for native artifacts, and OpenSSL for the example Ed25519 key pair.

On Debian or Ubuntu:

```sh
sudo apt-get update
sudo apt-get install -y git python3 python3-venv python3-pip libz3-4 build-essential openssl
git clone https://github.com/karyaberkah2025/Shera.git
cd Shera
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
shera --help
```

The editable install exposes the `shera` command from this checkout. Keep the virtual environment active when using the CLI.

## 2. Understand an act and its pact

A Shera program declares a `realm`. An `act` declares its inputs and result type. Its `pact` contains assumptions (`ask`) and guarantees (`vow`).

The existing `examples/max.sx` is a small complete example:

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

The two inputs are unconstrained, so the act must return one of them and that value must be at least as large as both inputs. The pact describes the contract; the body implements it.

## 3. Run the act

Run the interpreter with runtime pact guards:

```sh
shera run --tier=1 examples/max.sx --act max --args '[8, 3]'
```

The JSON output contains `"result": 8` and `"runtime_guards": "ACTIVE"`. Tier 1 means static DSA verification is not run; runtime pact guards remain active.

## 4. Verify the pact

Ask Shera to check the supported DSA fragment:

```sh
shera verify --tier=2 examples/max.sx
```

A `PROVEN` result means the reported obligation was discharged in the supported DSA model. It is not a blanket proof of unsupported language features, foreign code, or all possible runtime behavior.

For the bounded automatic policy, use:

```sh
shera verify --tier=auto examples/max.sx
```

Auto-Tier starts at Tier 2 and escalates only solver-resolvable `UNKNOWN` obligations to Tier 3. It does not turn unsupported semantics into proofs. `shera build --tier=auto` applies to the whole project (all discovered `.sx` sources), not to one file; run it from your own project directory after removing or isolating deliberate negative fixtures such as `inc_overflow.sx`.

## 5. Anatomy of a BREACH

A `BREACH` means the solver found a concrete input/state that satisfies the act's assumptions but violates a `vow`. It is a counterexample to the contract, not a generic parser error.

Run the intentionally unsafe Int8 fixture:

```sh
shera verify --tier=2 --format=text tests/golden/inc_overflow.sx
```

The report identifies a counterexample at the signed Int8 upper boundary:

```text
BREACH ... counterexample x = 127; result = -128; ...
```

Read the witness as follows:

1. `x = 127` is an input allowed by the act's assumptions (there is no precondition excluding it).
2. `result = -128` is the wrapped signed Int8 result after evaluating `x + 1`.
3. The vow `result > x` is false for this input, so the solver reports `BREACH`.
4. The command exits with status **4**. This non-zero status is the expected negative-control result.

Fix the implementation or state a correct precondition, then rerun the same verification. Do not weaken or delete a meaningful vow merely to hide the counterexample.

Other useful statuses:

- `PROVEN`: every reported obligation was proven in the supported model.
- `BREACH`: a concrete counterexample was found (exit 4).
- `UNKNOWN`: the obligation is outside the supported fragment, undecided, or timed out (exit 5). It is never equivalent to success.
- `NOT_RUN`: static verification was not requested (for example, Tier 1).

## 6. Testing in Shera

Shera test programs are written in .sx. Their pact is the assertion mechanism: ask constrains the test input, and vow states the required behavior. The test toolchain is currently implemented in Python, but the test cases themselves are Shera programs; E2-A does not claim a self-hosted compiler.

Create a suite directory containing suite.json and its .sx tests. The manifest is declarative: it selects an act and states which outcome the suite expects.

Example suite.json:

~~~json
{
  "version": 1,
  "tests": [
    {
      "id": "max-is-proven",
      "file": "max.sx",
      "act": "max",
      "mode": "prove"
    },
    {
      "id": "max-runtime",
      "file": "max.sx",
      "act": "max",
      "mode": "run",
      "args": [8, 3],
      "expected": 8
    }
  ]
}
~~~

Run the suite:

~~~sh
shera test suite
~~~

The four modes have distinct meanings:

| Mode | Passing condition |
|---|---|
| run | The act executes with runtime ask/vow guards active; if expected is present, the result matches it. args is a concrete JSON array (use [] for no arguments). |
| prove | Tier 2 DSA returns PROVEN. |
| breach | Tier 2 DSA returns BREACH and supplies a concrete counterexample. This is a passing negative test, not a command failure. |
| unknown | Tier 2 DSA returns UNKNOWN. This is reserved for explicit fail-closed boundary tests; UNKNOWN is not treated as proof. |

The command prints a human-readable result for every manifest entry and writes .shera-test-report.json inside the suite directory by default. Use --report path/to/report.json to choose another destination. Any failed test returns exit code **10**; an invalid manifest or unsafe source path returns exit code **2**. A suite must reference every .sx file below its directory, and source paths cannot escape that directory.

The repository's suite/ directory is the first pure-Shera test pack. It migrates five existing golden programs and the five E1-A scenarios, including ASCII and multi-byte UTF-8 parity. The deliberately failing runner control is kept outside the default suite under tests/fixtures/shera_test_negative/; the Python runner regression test invokes it and verifies that shera test exits non-zero. Python tests remain in use for compiler/toolchain internals such as parsing, type checking, signature verification, CLI behavior, and the test runner itself. They are tests of the toolchain, not test programs written in Shera.

## 7. Build a standalone native executable

The executable example `examples/native_exe/verified_algorithm.sx` has a scalar `Int32` parameter and return value, which fit the currently admitted executable ABI.

First, create a signing key and a separate public trust key. Keep the private key outside source control:

```sh
mkdir -p .shera/keys
openssl genpkey -algorithm ED25519 -out .shera/keys/native-private.pem
openssl pkey -in .shera/keys/native-private.pem -pubout -out .shera/keys/native-public.pem
```

Run the same act through the interpreter:

```sh
shera run --tier=1 examples/native_exe/verified_algorithm.sx --act checksum --args '[15]'
```

Its result is `472` (`15 * 31 + 7`).

Build the executable:

```sh
shera build-native examples/native_exe/verified_algorithm.sx \
  --exe \
  --output .shera/native \
  --signing-key .shera/keys/native-private.pem
```

Shera writes the generated executable, `manifest.json`, and `ledger.json` under `.shera/native/`. Resolve the exact executable filename from the manifest rather than guessing its generated name:

```sh
artifact="$(python -c 'import json; from pathlib import Path; m=json.loads(Path(".shera/native/manifest.json").read_text()); print(next(x["binary"] for x in m["artifacts"] if x["kind"] == "standalone-executable"))')"
```

Execute it through Shera's strict authenticated launcher:

```sh
shera exec-native ".shera/native/$artifact" \
  --policy strict \
  --trust-key .shera/keys/native-public.pem \
  --args '[15]'
```

The output is JSON containing `"result": 472`. The launcher verifies the Ed25519 manifest and executable digest, then executes the already-open file descriptor. Do not put the private signing key or public trust anchor inside the repository.

### Two-phase native builds for projects using `bring`

A strict native build validates every imported module in the transitive `bring` graph. The first phase creates module evidence with the actual mutation engine; the second phase re-runs that engine and validates the saved evidence against current source, spec, essence, engine version, and mutation corpus hashes.

Development phase (repeat it whenever an imported `.sx` source or the canonical spec changes):

```sh
shera build-native app/main.sx \
  --policy development \
  --policy-file strict.policy \
  --output .shera/native-dev
```

Strict native phase:

```sh
shera build-native app/main.sx \
  --policy strict \
  --policy-file strict.policy \
  --signing-key /secure/path/native-private.pem \
  --output .shera/native-strict
```

A missing, stale, tampered, unresolved, or below-threshold imported-module ledger is rejected with exit code 8 before native output is created. The signed native manifest and its ledger both embed the validated module snapshots and import chains. Development native outputs are always labelled `verified-partial` (or `unverified` at Tier 1), never `verified`.

### What `--exe` currently accepts

Standalone executable output currently accepts scalar parameters and a scalar return type: `Bool`, `Int8`, `Int16`, `Int32`, `Int64`, and mathematical `Int` only when an actual DSA range proof establishes signed-Int64 representability. Runtime pact guards remain active in the executable.

The current executable ABI rejects aggregate/shape parameters or returns and foreign acts. It also relies on Linux `/proc/self/fd` for strict descriptor-based execution; cross-platform executable portability is not claimed. Use the shared-object native path for the currently supported foreign C integration.

## 8. Native shared objects and FFI

Without `--exe`, `shera build-native` builds shared objects by default. Foreign acts require an existing hand-written C implementation under `native/`, supplied with `--link-source`. For example, the repository acceptance workflow builds `examples/shared_object/ffi_demo.sx` with `native/ffi_impl.c`.

```sh
shera build-native examples/shared_object/ffi_demo.sx \
  --link-source native/ffi_impl.c \
  --output .shera/ffi
```

A foreign implementation is an explicit trust boundary: its behavior is not proven by Shera's DSA solver. The act's `ask`/`vow` boundary guards and the external-code assumption must remain visible in the generated trust metadata. Foreign acts are not admitted by the current standalone `--exe` ABI.

## 9. Examples and implementation boundaries

The repository's examples demonstrate different capabilities and are not all valid inputs to every backend:

- Scalar examples such as `verified_algorithm.sx` are candidates for `build-native --exe`.
- `state_machine.sx` uses a shape-typed parameter and a match; its aggregate ABI is outside the current standalone executable subset.
- `ffi_demo.sx` is a foreign act and is intentionally built through the shared-object FFI path, not `--exe`.
- Multi-realm examples such as `real_world_demo/` and `access_control/` exercise module linking and interpreter behavior; their imported or aggregate constructs must be checked against the native lowerer's admitted subset before requesting native output.

CI runs the repository's unit, differential, native-authentication, FFI, and example parser/check acceptance. A successful check of an example is not, by itself, proof that it is executable through every backend.

### Example folders and backend selection

Choose the example folder according to the backend:

- `examples/native_exe/` contains examples admitted by the current standalone scalar ABI. Build these with `shera build-native --exe`.
- `examples/interpreter/` contains interpreter-first programs, including custom shapes and state-machine matches. Run and verify them; do not pass them to `--exe`.
- `examples/shared_object/` contains foreign/native integration examples. Build them as shared objects with `shera build-native` and the required `--link-source`; foreign acts are not accepted by `--exe`.

**Only examples in `native_exe/` are declared compatible with standalone `.exe` output. Examples in the other folders are intended for the interpreter or shared-object backend and are rejected by `--exe` when their ABI is non-scalar or they contain foreign acts.** CI requests Tier 2 verification for every source file and runs interpreter smoke tests for runnable acts. Declaration-only modules are tested through importing programs. A foreign act needs a registered interpreter host binding; without one, its interpreter run correctly ends in a runtime guard failure, while the linked C implementation is tested via `.so`.

## 10. Exit codes and further references

| Code | Meaning |
|---:|---|
| 0 | Command succeeded |
| 2 | Syntax/parse error |
| 3 | Type-check or unsupported native-lowering rejection |
| 4 | DSA `BREACH` |
| 5 | DSA `UNKNOWN` |
| 6 | Runtime pact guard failure |
| 8 | Trust/policy rejection |
| 9 | Module resolution error |
| 10 | shera test: one or more suite expectations failed |

Before depending on a feature, consult:

- [HONESTY.md](../../HONESTY.md) — current capabilities and explicit non-goals.
- [IMPLEMENTATION.md](../engineering/implementation-status.md) — implementation inventory.
- [The canonical v0.1.2 specification](../../spec/SHERA-SPEC-v0.1.2.md) — language contract.
- [Standard-library readiness](../../stdlib/README.md) — current `Option`/`Result` boundaries.


## 10. Direct Text ABI and borrowed return lifetime (E1-C)

The direct Text ABI uses a pointer plus an explicit UTF-8 byte length. The length is authoritative: it is not a C-string length and does not count Unicode characters. The native/WASM boundary validates UTF-8 and rejects malformed pointer/length ranges before evaluating an act.

For safety and controlled C interoperability, every Text byte sequence materialized in the per-instance arena reserves **length + 1** bytes. Shera copies the payload and writes a trailing zero byte at offset `len`. That sentinel is outside the logical Text value: it is excluded from length, equality, concatenation, and containment. Code must continue to use the explicit length. A C API that scans until NUL must not receive arbitrary Shera Text containing an embedded NUL unless truncation is explicitly intended; prefer length-aware C APIs.

Each loaded native library has an isolated 1 MiB thread-local arena for each calling thread; each WASM module instance has its own 1 MiB arena. The arena is reset at the start of the next act invocation on that same instance. Therefore, a returned Text is a borrowed view valid only until the next call on its owning instance. The host must copy the returned `len` bytes into host-owned memory before invoking that instance again. A host copy remains valid after later calls; the borrowed pointer does not. Calls on a different instance do not invalidate it.

This is an FFI lifetime contract, not a general ownership or garbage-collection guarantee. Text nested in aggregates and unsupported ABI shapes remain outside E1-C. The implementation and exact acceptance status are tracked in `docs/E1C-TEXT-ABI.md` and `HONESTY.md`.


## Building a Secure Validator

The bounded SSSV example demonstrates how a Shera program can validate untrusted state before emitting an accepted copy. It intentionally uses a small UTF-8 key/value format, not JSON.

The input fields are:

- gold: a canonical signed decimal integer.
- inventory: a comma-separated list of canonical signed decimal integers.
- player_name: UTF-8 text.

The Shera SaveState form and validate_state pact enforce non-negative gold, at most 32 inventory items, and a player name between 1 and 64 UTF-8 bytes. The parser itself is deliberately bounded to 4096 input bytes and 128 parsed inventory items.

From the repository root, create the development trust artifact and ledger, then run the strict host bootstrap:

    shera build --tier=2 --policy=development --policy-file=examples/sssv/sssv.policy
    python -m examples.sssv.host examples/sssv/valid_save.txt

A valid, build-pinned input produces PROVEN and is atomically copied to examples/sssv/validated_save.txt. The invalid fixture produces BREACH, writes invalid_save.txt.quarantined, and exits with code 4. UNKNOWN is quarantined and exits with code 5.

The host bootstraps only FileReadCap and FileWriteCap. Shera main reads the input using std.io.read_text, calls the bounded parser and validator, and writes either validated output or quarantine evidence using std.io.write_text. The strict loader authenticates the Shera source set. Fixture data integrity is a separate SHA-256 check against values sealed in the authenticated state_schema.sx; the strict loader does not directly hash arbitrary data files.

See docs/architecture/sssv-threat-model.md for the threat model, proof boundary, quarantine record fields, capability flow, and explicit limitations. This is a Phase 1 bounded prototype, not a general JSON parser or a production ingestion service.


## Safe Generics (E4 — implementation in progress)

Shera's E4 design uses bounded monomorphization with proof-carrying traits, not runtime type erasure or dynamic dispatch. The intended declaration form is:

```shera
act same[T ~ Eq] [left ~ T, right ~ T] give Bool {
    give left == right
}
```

The initial trait set is deliberately limited to `Eq` (`==`, `!=`) and `Ord` (`<`, `>`, `<=`, `>=`). The intended concrete argument set is `Int`, `Bool`, and `Text`, with no more than eight concrete instantiations per generic act. Custom forms and nested generic types are excluded.

**Important:** this syntax is an implementation-in-progress feature, not a production-supported generic-call or backend capability yet. Do not rely on generic instantiation, C/WASM monomorphization, or per-specialization DSA until the E4 acceptance gate in [docs/E4-BOUNDED-GENERICS.md](../tooling/bounded-generics.md) is GREEN on one exact Runner commit.
