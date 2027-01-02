# B10 — Bounded List Building and Recursive Aggregates

**Status:** B10 runtime/checker generic-list extension and B11 bootstrap contract.

## 1. Value model and capacity

Shera List values are values, not mutable references. The checker and interpreter support bounded List<T> accumulation, including List<Token>. push is an immutable append: it returns a fresh, recursively validated list value and leaves the input and every alias unchanged. Implementations may use copy-on-write internally, but observable mutation through an alias is forbidden. Native/WASM List lowering remains limited to the existing List<Int> subset.

The initial bounded capacity is **1024 elements**. Runtime and native/WASM lowerings enforce this capacity. A capacity breach is controlled: the interpreter raises \`RuntimeGuardError\` (the CLI maps it to exit code 6), native execution exits with code 6, and WASM traps. An index outside \`0 <= index < list.len\` remains a controlled runtime breach.

## 2. Built-in contract

```shera
act empty_list [] give List<Int>
    pact
        vow result.len == 0
{
    give empty_list[]
}

act push [l ~ List<Int>, v ~ Int] give List<Int>
    pact
        ask l.len < 1024
        vow result.len == l.len + 1
{
    give push[l, v]
}

form Token {
    kind ~ Text,
    value ~ Text,
    line ~ Int,
    col ~ Int,
}

act token_accumulator [] give List<Token> {
    hold empty ~ List<Token> = empty_list_of[Token]
    hold token ~ Token = Token { kind = "identifier", value = "x", line = 1, col = 1 }
    give push[empty, token]
}
```

empty_list[] remains the List<Int> shorthand. empty_list_of[T] constructs an empty List<T> with an explicit element type. push[l, v] accepts a List<T> only when the appended value is compatible with T. The 1024-element capacity and immutable append contract apply in the interpreter for every T; the runtime recursively validates and copies nested aggregate values.

## 3. DSA proof fragment

The incremental DSA collection fragment remains **List<Int> only**. It models list length and the immutable array update performed by push, and can prove the append-length vow when the explicit ask l.len < 1024 is present. Symbolic List<T> where T is not Int (including List<Token>) remains outside this fragment: DSA returns **UNKNOWN**, never PROVEN, with an explicit unsupported-fragment explanation, and runtime ask/vow guards remain in the lowered artifact.

The list length domain is constrained to \`0 <= len <= 1024\`. A caller that does not state the required capacity ask does not receive a static proof for \`push\`.

## 4. Recursive form and shape

Finite recursive form/shape values are permitted at runtime. For example, an AST node can contain a list of child nodes of its own type. Runtime validation recursively checks each supplied value and its fields/payloads.

Recursive form/shape graphs are outside the current symbolic DSA record/match encoding. When DSA detects a recursive type, it returns **UNKNOWN** with an explicit recursive-type explanation. It does not coerce the result to PROVEN; ask/vow guards remain active. This is the intended fail-closed boundary until a finite-depth or inductive proof model is designed.

## 5. Backend boundary and OPEN work

B10's generic extension adds List<T> accumulation to the checker and interpreter only. Native/WASM lowering, List-valued act-return ABI, and symbolic proofs remain limited to the existing List<Int> fragment. The generic interpreter path does not add unbounded collections, mutable aliases, recursive aggregate DSA proofs, or self-hosting.

**OPEN:** DSA support for \`List<T>\` beyond \`List<Int>\`; proof/ABI support for List-valued act returns; resource-accounted dynamic storage for larger collections; inductive/recursive aggregate proofs; and the compiler modules required for B11 and subsequent self-hosting work.
