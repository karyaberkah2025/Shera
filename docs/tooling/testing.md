# Shera test runner

shera test [directory] executes the manifest-driven .sx suite in suite.json. Existing modes remain:

- run: type-check and execute through the Python interpreter, optionally checking an exact result.
- prove, breach, unknown: check the corresponding verifier verdict and evidence.

## Native mode

A native case uses mode "native", a JSON args array, and expected_exit:

- expected_exit: 0 requires an exact JSON expected scalar result.
- expected_exit: 6 expects a runtime guard failure and requires the native diagnostic "runtime guard failure".
- Other expected exit codes are not accepted by the manifest.

For each source/act pair, the runner creates a temporary Ed25519 private key, calls shera build-native FILE --exe --signing-key KEY --output DIR, reads the emitted artifact name from its manifest, and executes that exact binary. Native builds and executions use bounded timeouts and shell=False. Temporary key material, manifests, and binaries are removed after the suite completes.

Example E4 generic integer specialization:

    {
      "id": "e4.native.max_int.pass",
      "file": "native_e4_max.sx",
      "act": "max_Int",
      "mode": "native",
      "args": [7, 3],
      "expected": 7,
      "expected_exit": 0
    }

An expected guard failure is an intentional negative control, not a successful program result:

    {
      "id": "e4.native.guard.fail",
      "file": "native_e4_max.sx",
      "act": "positive_guard",
      "mode": "native",
      "args": [0],
      "expected_exit": 6
    }

### Important verification boundary

The native build is fail-closed: a statically established BREACH in a vow is rejected before an executable is emitted (exit 4). Therefore the current native negative control exercises a runtime ask guard after a successful build; it does not claim to demonstrate a statically known vow violation at runtime. A runtime vow-failure test requires a deterministic UNKNOWN obligation whose expression remains inside the native lowering subset. No compiler, DSA, or verifier logic is bypassed to manufacture such a case.

The standalone executable argv wrapper currently supports scalar Bool and integer arguments, and scalar Bool/integer or certified Result<Int,Int> returns. Text generic specialization remains covered by the existing WASM/interpreter acceptance path; the standalone executable wrapper does not claim Text ABI support. Compiler-internal and verifier tests remain Python-based.
