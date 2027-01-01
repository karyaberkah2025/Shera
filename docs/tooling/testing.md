# Shera test runner

\`shera test [directory]\` executes the manifest-driven \`.sx\` suite in \`suite.json\`. Existing modes remain:

- \`run\`: type-check and execute through the Python interpreter, optionally checking an exact result.
- \`prove\`, \`breach\`, \`unknown\`: check the corresponding verifier verdict and evidence.

## Native mode

A native case uses \`"mode": "native"\`, a JSON \`args\` array, and \`expected_exit\`:

- \`expected_exit: 0\` requires an exact JSON \`expected\` scalar result.
- \`expected_exit: 6\` expects a runtime guard failure and requires the native diagnostic \`runtime guard failure\`.
- Other expected exit codes are not accepted by the manifest.

For each source/act pair, the runner creates a temporary Ed25519 private key, calls \`shera build-native FILE --exe --signing-key KEY --output DIR\`, reads the emitted artifact name from its manifest, and executes that exact binary. Native builds and executions use bounded timeouts and \`shell=False\`. Temporary key material, manifests, and binaries are removed after the suite completes.

Example:

\`\`\`json
{
  "id": "e4.native.max_int.pass",
  "file": "native_e4_max.sx",
  "act": "max_int_test",
  "mode": "native",
  "args": [7, 3],
  "expected": 7,
  "expected_exit": 0
}
\`\`\`

An expected guard failure is an intentional negative control, not a successful program result:

\`\`\`json
{
  "id": "e4.native.vow_guard.fail",
  "file": "native_e4_max.sx",
  "act": "increment_guard",
  "mode": "native",
  "args": [127],
  "expected_exit": 6
}
\`\`\`

The current standalone executable argv wrapper supports scalar Bool and integer arguments, and scalar Bool/integer or certified \`Result<Int,Int>\` returns. Text ABI remains covered by the WASM/interpreter acceptance path and is not claimed as standalone-executable support. Compiler-internal unit tests remain in Python.
