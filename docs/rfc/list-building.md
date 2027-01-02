# B10 — Bounded List Building and Recursive Aggregates

**Status:** B10 implementation contract.

## 1. Value model and capacity

Shera List values are values, not mutable references. \`push\` is an immutable append: it returns a distinct \`List<Int>\` value and leaves the input and every alias unchanged. Implementations may use copy-on-write internally, but observable mutation through an alias is forbidden.

The initial bounded capacity is **1024 elements**. Runtime and native/WASM lowerings enforce this capacity. A capacity breach is controlled: the interpreter raises \`RuntimeGuardError\` (the CLI maps it to exit code 6), native execution exits with code 6, and WASM traps. An index outside \`0 <= index < list.len\` remains a controlled runtime breach.

## 2. Built-in contract

\`\`\`shera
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
\`\`\`

\`empty_list[]\` creates an empty \`List<Int>\`. \`push[l, v]\` requires an input list shorter than the capacity and returns a new list with one additional element. The capacity is an implementation bound and the ask is a caller precondition; the runtime still checks it.

## 3. DSA proof fragment

The incremental DSA collection fragment remains **List<Int> only**. It models list length and the immutable array update performed by \`push\`, and can prove the append-length vow when the explicit \`l.len < 1024\` ask is present. Symbolic \`List<Text>\` and other non-Int List instantiations remain outside this fragment: DSA returns **UNKNOWN**, never PROVEN, and runtime ask/vow guards remain in the lowered artifact.

The list length domain is constrained to \`0 <= len <= 1024\`. A caller that does not state the required capacity ask does not receive a static proof for \`push\`.

## 4. Recursive form and shape

Finite recursive form/shape values are permitted at runtime. For example, an AST node can contain a list of child nodes of its own type. Runtime validation recursively checks each supplied value and its fields/payloads.

Recursive form/shape graphs are outside the current symbolic DSA record/match encoding. When DSA detects a recursive type, it returns **UNKNOWN** with an explicit recursive-type explanation. It does not coerce the result to PROVEN; ask/vow guards remain active. This is the intended fail-closed boundary until a finite-depth or inductive proof model is designed.

## 5. Backend boundary and OPEN work

B10 adds bounded List building and List<Int> parity for the interpreter, native and WASM paths, including indexing and iteration over List<Int>. It does not add arbitrary \`List<T>\` symbolic proofs, unbounded collections, mutable aliases, native List-valued function-return ABI, recursive aggregate DSA proofs, or self-hosting.

**OPEN:** DSA support for \`List<T>\` beyond \`List<Int>\`; proof/ABI support for List-valued act returns; resource-accounted dynamic storage for larger collections; inductive/recursive aggregate proofs; and the compiler modules required for B11 and subsequent self-hosting work.
